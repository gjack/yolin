"""Checks on the user's own name and logo, and the closing screens that show them."""

import contextlib
import io
import json
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np

from yolin import YolinError, brand, choose, cli, media, save, storyboard, timeline, voice
from yolin.server import Server

SILENCE = np.zeros(voice.RATE, dtype=np.float32)


class BrandTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name).resolve()
        patch = mock.patch.object(brand, "FOLDER", self.folder / "config" / "brands")
        patch.start()
        self.addCleanup(patch.stop)
        self.project = self.folder / "video"
        (self.project / "inputs").mkdir(parents=True)
        self.picture = self.folder / "fern.png"
        media.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "color=green:s=300x200", "-frames:v", "1", str(self.picture)])

    def write(self, props, closing=None, **settings):
        (self.project / "storyboard.json").write_text(json.dumps({"title": "T", "music": None, **settings, "scenes": [
            {"id": "one", "component": "title", "props": {"heading": "Hello"}, "sentences": [{"text": "Hi."}]},
            {"id": "end", "component": "closing", "props": props, "sentences": [{"text": "Bye.", **(closing or {})}]}]}))

    def build(self, *args, **settings):
        self.write(*args, **settings)
        return timeline.build(self.project, lambda text, name, speed: SILENCE)

    def run_yolin(self, *words):
        out = io.StringIO()
        with mock.patch.object(sys, "argv", ["yolin", *map(str, words)]), contextlib.redirect_stdout(out):
            cli.main()
        return out.getvalue()

    def test_details_are_kept_and_changed_one_by_one(self):
        self.assertIn("no brand yet", self.run_yolin("brands"))
        out = self.run_yolin("brands", "--name", "Ada Fern", "--logo", self.picture, "--ring", "--links", "ada.example", "@ada",
                             "--message", "Bye", "--theme", "paper")
        self.assertIn("Links: ada.example, @ada", out)
        self.run_yolin("brands", "--message", "", "--no-ring", "--links")
        self.assertEqual(brand.names(), ["ada-fern"])
        self.assertEqual(brand.load("ada-fern"), brand.Brand(name="Ada Fern", logo="logo.png", theme="paper"))
        self.picture.unlink()  # there's a copy
        self.assertTrue((brand.FOLDER / "ada-fern" / "logo.png").is_file())
        brand.save(None, {"logo": ""})
        self.assertIsNone(brand.load("ada-fern").logo)

    def test_there_can_be_several(self):
        self.run_yolin("brands", "--name", "Ada Fern")
        self.run_yolin("brands", "club", "--name", "Fern Club", "--logo", self.picture)
        self.assertEqual((brand.names(), brand.usual()), (["ada-fern", "club"], "ada-fern"))
        self.assertEqual(self.build({})["scenes"][1]["props"]["name"], "Ada Fern")
        built = self.build({}, brand="club", corner="top-left")
        self.assertEqual((built["scenes"][1]["props"]["name"], built["corner"]["width"]), ("Fern Club", 300))
        self.assertIn("club (the usual one)", self.run_yolin("brands", "club", "--usual"))
        self.assertEqual(self.build({})["scenes"][1]["props"]["name"], "Fern Club")
        self.run_yolin("brands", "--remove", "club")
        self.assertEqual((brand.names(), brand.usual()), (["ada-fern"], "ada-fern"))
        self.assertFalse((brand.FOLDER / "club").exists())
        with self.assertRaisesRegex(YolinError, "no brand called 'club'"):
            self.build({}, brand="club")

    def test_the_menu(self):
        menu = choose.BrandMenu(self.project, SimpleNamespace(state={"running": False}))
        brand.save("ada", {"name": "Ada Fern"})
        brand.save("club", {"name": "Fern Club"})
        self.write({"name": "Someone"})
        self.assertEqual((menu.listed()["chosen"], menu.listed()["closing"]), ("", False))
        self.write({})
        listed = menu.listed()
        self.assertEqual((listed["chosen"], listed["closing"], [b["id"] for b in listed["brands"]]), ("ada", True, ["ada", "club"]))
        self.assertEqual(menu.choose({"brand": "club"})["chosen"], "club")
        self.assertEqual(storyboard.load(self.project).brand, "club")
        for wrong in ("forest", None, ["club"]):
            with self.subTest(wrong), self.assertRaisesRegex(YolinError, "isn't there"):
                menu.choose({"brand": wrong})

    def test_choosing_in_the_preview(self):
        from playwright.sync_api import sync_playwright

        brand.save("ada", {"name": "Ada Fern"})
        self.build({})  # so the voice isn't needed
        server = Server(self.project)
        server.saver = save.Saver(server.project, server.busy)
        stop = threading.Event()
        watcher = threading.Thread(target=server.watch, args=(stop,), daemon=True)
        server.start()
        watcher.start()
        try:
            with sync_playwright() as playwright:
                page = playwright.chromium.launch().new_page()
                page.goto(server.url)
                name = lambda: page.frame_locator("#stage").locator(".scene-closing h1").text_content()

                def until(check):
                    deadline = time.time() + 15
                    while not check():
                        self.assertLess(time.time(), deadline)
                        page.wait_for_timeout(100)

                until(lambda: page.locator("#message").is_hidden() and name() == "Ada Fern")
                self.assertEqual(page.locator("#brand option").all_inner_texts(), ["None", "Ada Fern", "Create another brand…"])
                brand.save("club", {"name": "Fern Club"})
                until(lambda: page.locator("#brand option").count() == 4)
                page.locator("#brand").select_option(label="Fern Club")
                until(lambda: name() == "Fern Club")
        finally:
            stop.set()
            watcher.join(10)
            server.shutdown()
            server.server_close()

    def test_making_one_in_the_preview(self):
        from playwright.sync_api import sync_playwright

        board = {"title": "T", "music": None, "sounds": None, "scenes": [
            {"id": "one", "component": "title", "props": {"heading": "Hi"}, "sentences": [{"text": "Hi."}]}]}
        path = self.project / "storyboard.json"
        path.write_text(json.dumps(board, indent=4))
        server = Server(self.project)
        server.saver = save.Saver(server.project, server.busy)
        server.start()
        timeline.build(self.project, lambda *_: np.zeros(voice.RATE, np.float32))
        try:
            with sync_playwright() as playwright:
                page = playwright.chromium.launch().new_page()
                problems = []
                page.on("pageerror", lambda error: problems.append(str(error)))
                page.goto(server.url)
                page.locator("#open-brand", has_text="Create a brand").wait_for()
                page.locator("#brand").select_option("+")
                panel = page.locator("#brand-panel")
                panel.get_by_label("Name", exact=True).fill("Ada Fern")
                panel.get_by_label("Up to 3 links").fill("ada.example, @ada")
                panel.get_by_label("Logo", exact=True).set_input_files(self.picture)
                panel.get_by_text("Choose another logo").wait_for()
                panel.get_by_role("button", name="Create and use in this video").click()
                panel.get_by_text("Details of Ada Fern").wait_for()
                self.assertEqual(page.locator("#brand").input_value(), "ada-fern")
                self.assertEqual(brand.load("ada-fern"), brand.Brand(name="Ada Fern", logo="logo.png", links=["ada.example", "@ada"]))
                self.assertEqual([s["component"] for s in json.loads(path.read_text())["scenes"]], ["title", "closing"])
                panel.get_by_label("Logo in the corner").select_option("top-right")
                panel.get_by_label("End with a closing scene").uncheck()
                deadline = time.time() + 10
                while (now := storyboard.load(self.project)).corner != "top-right" or len(now.scenes) > 1:
                    self.assertLess(time.time(), deadline)
                    page.wait_for_timeout(50)
                panel.get_by_label("Message (optional)").fill("Bye")
                panel.get_by_role("button", name="Save changes").click()
                while brand.load("ada-fern").message != "Bye":
                    self.assertLess(time.time(), deadline + 10)
                    page.wait_for_timeout(50)
                self.assertEqual(brand.load("ada-fern").logo, "logo.png")
                self.assertEqual(problems, [])
        finally:
            server.shutdown()
            server.server_close()

    def test_showing_it_in_a_video_that_didnt(self):
        menu = choose.BrandMenu(self.project, SimpleNamespace(state={"running": False}))
        path = self.project / "storyboard.json"
        one = '{"id": "one", "component": "title", "props": {"heading": "Hi"}, "sentences": [{"text": "Hi."}]}'
        with self.assertRaisesRegex(YolinError, "Create a brand first"):
            menu.show({"closing": True})
        brand.save("ada", {"name": "Ada Fern"})
        for text in ('{"title": "T",\n  "scenes": [\n    %s\n  ],\n "music" : null}\n' % one, '{"scenes": [%s], "title": "T"}' % one):
            with self.subTest(text):
                path.write_text(text)
                self.assertEqual(menu.listed()["chosen"], "")
                self.assertEqual(menu.choose({"brand": "ada"})["chosen"], "ada")
                board = json.loads(path.read_text())
                self.assertEqual([s["id"] for s in board["scenes"]], ["one", "closing"])
                # Its words come back when it does
                path.write_text(path.read_text().replace("Thanks for watching.", "See you."))
                self.assertEqual(menu.choose({"brand": ""})["chosen"], "")
                self.assertEqual(json.loads(path.read_text())["scenes"], json.loads(text)["scenes"])
                self.assertIn(one, path.read_text())  # as it was written
                menu.show({"closing": True})
                self.assertIn("See you.", path.read_text())
                (self.project / "cache" / "closing.json").unlink()
        with self.assertRaisesRegex(YolinError, "no logo yet"):
            menu.show({"corner": "top-left"})
        board = json.loads(path.read_text())
        path.write_text(json.dumps({**board, "scenes": board["scenes"][-1:]}))
        with self.assertRaisesRegex(YolinError, "only one"):
            menu.choose({"brand": ""})
        for wrong in ({"name": " "}, {"name": 3}, {"links": "a"}, {"brand": "../x"}, {"logo": "new"}):
            with self.subTest(wrong), self.assertRaises(YolinError):
                menu.save({"brand": None, "name": "B", "message": "", "links": [], "logo": "none", **wrong})
        with self.assertRaisesRegex(YolinError, "has to be a picture"):
            menu.receive(b"x", {"name": "logo.svg"})
        with self.assertRaises(YolinError):
            menu.receive(b"not a picture", {"name": "logo.png"})
        self.assertEqual(brand.names(), ["ada"])

    def test_mistakes_are_explained(self):
        notes = self.folder / "notes.txt"
        notes.write_text("hi")
        with self.assertRaisesRegex(YolinError, "add --name"):
            brand.save("ada", {"message": "Bye"})
        with self.assertRaisesRegex(YolinError, "lowercase"):
            brand.save("../ada", {"name": "Ada Fern"})
        brand.save("ada", {"name": "Ada Fern"})
        for changes, message in (({"logo": "nothing.png"}, "Can't find"), ({"logo": str(notes)}, "has to be a picture"),
                                 ({"theme": "forest"}, "no theme called"), ({"music": "loud"}, "music"),
                                 ({"links": list("abcd")}, "links"), ({"name": ""}, "name")):
            with self.subTest(changes), self.assertRaisesRegex(YolinError, message):
                brand.save("ada", changes)
        self.assertEqual(brand.load("ada"), brand.Brand(name="Ada Fern"))
        with self.assertRaisesRegex(YolinError, "no logo to put in the corner"):
            self.build({}, corner="top-left")
        brand.file("ada").write_text("{")
        with self.assertRaisesRegex(YolinError, "needs fixing"):
            brand.load("ada")

    def test_a_closing_scene_shows_the_brand(self):
        with self.assertRaisesRegex(YolinError, "yolin brands --name"):
            self.build({})
        brand.save(None, {"name": "Ada Fern", "logo": str(self.picture), "links": ["ada.example"], "message": "Bye"})
        built = self.build({"message": "See you"}, corner="top-right")
        props = built["scenes"][1]["props"]
        self.assertEqual((props["name"], props["message"], props["links"]), ("Ada Fern", "See you", ["ada.example"]))
        self.assertEqual((props["logo"]["width"], built["corner"]["place"]), (300, "top-right"))
        server = Server(self.project)
        self.addCleanup(server.server_close)
        self.assertTrue(server.find(props["logo"]["src"]).is_file())

    def test_one_with_its_own_name_takes_nothing_from_the_brand(self):
        brand.save(None, {"name": "Ada Fern", "logo": str(self.picture), "links": ["ada.example"], "message": "Bye"})
        built = self.build({"name": "Fern Club"})
        self.assertNotIn("corner", built)
        self.assertEqual(built["scenes"][1]["props"], {"name": "Fern Club", "logo": None, "message": None, "links": None})
        self.write({"logo": "inputs/a.png"})
        with self.assertRaisesRegex(YolinError, "goes with a name"):
            storyboard.load(self.project)

    def test_it_stays_a_little_longer(self):
        for pause, tail in ((None, timeline.CLOSING_TAIL), (8, 8), (0, timeline.TAIL)):
            built = self.build({"name": "Fern Club"}, {"pause": pause})
            self.assertAlmostEqual(built["duration"], built["scenes"][1]["sentences"][0]["end"] + tail, delta=0.07)

    def test_the_corner_logo_leaves_for_the_closing_scene(self):
        from playwright.sync_api import sync_playwright

        brand.save(None, {"name": "Ada Fern", "logo": str(self.picture), "ring": True, "links": ["ada.example"]})
        built = self.build({}, corner="top-right")
        server = Server(self.project)
        server.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            page = browser.new_page(viewport={"width": 960, "height": 540})
            page.goto(f"{server.url}/runtime/stage.html")
            shown = page.evaluate("""async (times) => {
                const yolin = await window.yolinReady, seen = [];
                for (const t of times) { await yolin.seek(t); seen.push(Number(document.querySelector(".corner").style.opacity)); }
                return seen;
            }""", [0, 1.2, built["duration"] - 0.1])
            text = page.inner_text(".scene-closing")
            browser.close()
        self.assertEqual(shown, [0, 1, 0])
        self.assertEqual(text.split(), ["Ada", "Fern", "ada.example"])


if __name__ == "__main__":
    unittest.main()
