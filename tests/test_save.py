"""Checks on saving videos from the preview's panel."""

import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import numpy as np

from yolin import presets, save, timeline, voice
from yolin.server import Server


class SaveTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name).resolve()
        patch = mock.patch.object(presets, "FILE", self.folder / "presets.json")
        patch.start()
        self.addCleanup(patch.stop)
        self.project = self.folder / "demo"
        self.project.mkdir()
        (self.project / "storyboard.json").write_text(json.dumps({"title": "Demo", "music": None, "description": "Déjà vu", "scenes": [
            {"id": name, "component": "title", "props": {"heading": name}, "sentences": [{"text": f"{name}."}]} for name in ("one", "two")]}))
        timeline.build(self.project, lambda *_: np.full(voice.RATE, 0.1, np.float32))
        self.server = Server(self.project)
        self.server.saver = self.saver = save.Saver(self.project, self.server.busy)
        self.server.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.addCleanup(self.saver.finish)

    def ask(self, path, body=None, **headers):
        headers = {"Origin": self.server.url, "Content-Type": "application/json", **{k.replace("_", "-"): v for k, v in headers.items()}}
        try:
            with urlopen(Request(self.server.url + path, None if body is None else json.dumps(body).encode(), headers)) as answer:
                return json.loads(answer.read())
        except HTTPError as error:
            error.close()
            return error.code

    def wait(self, until=lambda state: not state["running"]):
        for _ in range(600):
            state = self.ask("/status")["saving"]
            if until(state):
                return state
            time.sleep(0.05)
        self.fail(f"Still {state}")

    def test_other_websites_cannot_save(self):
        for headers in ({"Origin": "https://example.com"}, {"Origin": ""}, {"Content_Type": "text/plain"}, {"Host": "example.com"}):
            with self.subTest(headers):
                self.assertEqual(self.ask("/save", {}, **headers), 403)
        self.assertEqual(self.ask("/save", []), 400)
        self.assertEqual(self.ask("/save", {"a": "b" * 20_000}), 413)
        self.assertEqual(self.ask("/other", {}), 404)
        self.assertFalse(self.saver.state["running"])
        self.server.saver = None  # as while recording
        self.assertEqual(self.ask("/save", {}), 404)

    def test_mistakes_are_explained(self):
        for request, message in (({"choices": {"theme": "../x"}}, "theme: "), ({"choices": {"workers": 90}}, "workers: "),
                                 ({"presets": ["vimeo"]}, "no preset called"), ({"presets": [{}]}, "by their names"),
                                 ({"part": {"scene": "three"}}, "no scene called"), ({"part": {"start": "1"}}, "Choose a scene"),
                                 ({"part": {"start": 2, "end": 1}}, "ends after it starts")):
            with self.subTest(request):
                self.assertIn(message, self.ask("/save", request)["error"])
        self.assertFalse((self.project / "out").exists())

    def test_saving_checking_and_extras(self):
        self.ask("/presets", {"name": "tall", "choices": {"shape": "vertical", "resolution": "540p"}})
        self.ask("/presets", {"name": "tiny", "choices": {"resolution": "540p", "extras": True}})
        self.assertEqual([p["name"] for p in self.ask("/presets")["presets"] if p["yours"]], ["tall", "tiny"])
        self.assertEqual(self.ask("/save", {"presets": ["tiny", "tall"]}), {})
        self.assertIn("Another video", self.ask("/save", {})["error"])
        state = self.wait()
        self.assertIsNone(state["error"])
        tiny, tall, extras = state["results"]
        self.assertEqual([f["path"] for f in tiny["files"]], ["out/demo_midnight_540p_tiny.mp4", "out/demo.srt"])
        self.assertIn("Checked demo_midnight_540p_tiny.mp4", tiny["notes"][0])
        self.assertEqual(tall["name"], "tall")
        self.assertEqual((extras["extras"], len(extras["files"])), (True, 3))
        with urlopen(self.server.url + "/project/out/publish/description.txt") as answer:
            self.assertEqual((answer.read().decode(), answer.headers["Content-Type"]), ("Déjà vu\n", "text/plain; charset=utf-8"))

    def test_stopping_leaves_nothing_half_done(self):
        self.ask("/save", {"choices": {"fps": 60}})
        self.wait(lambda state: state["done"] > 0)
        self.ask("/save/stop", {"stop": True})
        self.assertEqual(self.wait()["error"], "Stopped")
        self.assertEqual(list((self.project / "out").iterdir()), [])
        self.assertFalse(self.server.busy.locked())

    def test_changes_wait_while_saving(self):
        stop, built = threading.Event(), mock.Mock()
        with mock.patch.object(timeline, "build", built), mock.patch("builtins.print"), self.server.busy:
            watcher = threading.Thread(target=self.server.watch, args=(stop,))
            watcher.start()
            time.sleep(0.7)
            built.assert_not_called()
            self.server.busy.release()
            time.sleep(0.8)
            self.server.busy.acquire()
            built.assert_called_once()
            stop.set()
            watcher.join()

    def test_the_panel(self):
        from playwright.sync_api import sync_playwright

        self.server.status["version"] = 1
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            page = browser.new_page(viewport={"width": 1100, "height": 1000})
            problems = []
            page.on("pageerror", problems.append)
            page.goto(self.server.url)
            page.get_by_text("Scene 1: one").wait_for()
            page.select_option("#theme", "paper")
            page.click("#open-save")
            extras = page.get_by_label("Also make a thumbnail")
            page.get_by_text("YouTube", exact=True).click()
            self.assertEqual((extras.is_checked(), page.locator(".fields").is_visible()), (True, False))
            page.get_by_text("YouTube", exact=True).click()
            self.assertEqual((extras.is_checked(), page.locator(".fields").is_visible()), (False, True))
            self.assertEqual(page.get_by_label("Theme").last.input_value(), "paper")
            quality, size, frames = (page.locator(f'#save .field:has(> span:text-is("{name}")) select') for name in ("Quality", "Size", "Frames"))
            look = lambda: (size.input_value(), frames.input_value())
            quality.select_option("draft")  # which has its own size and speed, until others are chosen
            self.assertEqual((look(), size.is_enabled(), frames.is_enabled()), (("720p", "15"), True, True))
            size.select_option("540p")
            self.assertEqual(look(), ("540p", "15"))
            quality.select_option("high")
            self.assertEqual(look(), ("1080p", "30"))
            size.select_option("4k")
            quality.select_option("standard")
            self.assertEqual(look(), ("4k", "30"))
            page.get_by_label("Format").select_option("gif")
            self.assertTrue(page.get_by_label("Quality").is_disabled())
            page.get_by_label("What to save").select_option("scene:two")
            page.get_by_role("button", name="Save", exact=True).click()
            page.get_by_text("All saved.").wait_for(timeout=30_000)
            self.assertEqual(page.locator(".result a").all_text_contents(), ["demo_paper_540p_two.gif"])
            browser.close()
        self.assertEqual(problems, [])


if __name__ == "__main__":
    unittest.main()
