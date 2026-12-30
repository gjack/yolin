"""Checks on the user's own name and logo, and the closing screens that show them."""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from yolin import YolinError, brand, cli, media, storyboard, timeline, voice
from yolin.server import Server

SILENCE = np.zeros(voice.RATE, dtype=np.float32)


class BrandTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name).resolve()
        patch = mock.patch.object(brand, "FOLDER", self.folder / "config" / "brand")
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
        self.assertIn("no brand yet", self.run_yolin("brand"))
        out = self.run_yolin("brand", "--name", "Ada Fern", "--logo", self.picture, "--ring", "--links", "ada.example", "@ada",
                             "--message", "Bye", "--theme", "paper")
        self.assertIn("Links: ada.example, @ada", out)
        self.run_yolin("brand", "--message", "", "--no-ring", "--links")
        self.assertEqual(brand.load(), brand.Brand(name="Ada Fern", logo="logo.png", theme="paper"))
        self.picture.unlink()  # there's a copy
        self.assertTrue((brand.FOLDER / "logo.png").is_file())
        brand.save({"logo": ""})
        self.assertIsNone(brand.load().logo)

    def test_mistakes_are_explained(self):
        notes = self.folder / "notes.txt"
        notes.write_text("hi")
        with self.assertRaisesRegex(YolinError, "needs a name first"):
            brand.save({"message": "Bye"})
        brand.save({"name": "Ada Fern"})
        for changes, message in (({"logo": "nothing.png"}, "Can't find"), ({"logo": str(notes)}, "has to be a picture"),
                                 ({"theme": "forest"}, "no theme called"), ({"music": "loud"}, "music"),
                                 ({"links": list("abcd")}, "links"), ({"name": ""}, "name")):
            with self.subTest(changes), self.assertRaisesRegex(YolinError, message):
                brand.save(changes)
        self.assertEqual(brand.load(), brand.Brand(name="Ada Fern"))
        with self.assertRaisesRegex(YolinError, "no logo to put in the corner"):
            self.build({}, corner="top-left")
        brand.file().write_text("{")
        with self.assertRaisesRegex(YolinError, "needs fixing"):
            brand.load()

    def test_a_closing_scene_shows_the_brand(self):
        with self.assertRaisesRegex(YolinError, "yolin brand --name"):
            self.build({})
        brand.save({"name": "Ada Fern", "logo": str(self.picture), "links": ["ada.example"], "message": "Bye"})
        built = self.build({"message": "See you"}, corner="top-right")
        props = built["scenes"][1]["props"]
        self.assertEqual((props["name"], props["message"], props["links"]), ("Ada Fern", "See you", ["ada.example"]))
        self.assertEqual((props["logo"]["width"], built["corner"]["place"]), (300, "top-right"))
        server = Server(self.project)
        self.addCleanup(server.server_close)
        self.assertTrue(server.find(props["logo"]["src"]).is_file())

    def test_one_with_its_own_name_takes_nothing_from_the_brand(self):
        brand.save({"name": "Ada Fern", "logo": str(self.picture), "links": ["ada.example"], "message": "Bye"})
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

        brand.save({"name": "Ada Fern", "logo": str(self.picture), "ring": True, "links": ["ada.example"]})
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
