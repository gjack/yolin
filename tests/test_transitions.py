"""Checks on the changes between scenes, in a real browser."""

import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from yolin import timeline, voice
from yolin.frames import looks_different
from yolin.server import Server
from yolin.storyboard import TRANSITIONS

CODE = "for plant in plants:\n    water(plant)"
SCENES = [
    {"component": "title", "props": {"heading": "Same words"}},
    {"component": "checklist", "props": {"heading": "Same words", "items": [{"text": "One"}, {"text": "Two"}]}},
    {"component": "code", "props": {"heading": "Code", "code": CODE}},
    {"component": "code", "props": {"heading": "Code", "code": f"while True:\n    {CODE.replace(chr(10), chr(10) + '    ')}"}},
    {"component": "stat", "props": {"to": 5, "label": "nothing in common"}},
]


class TransitionsTest(unittest.TestCase):
    def setUp(self):
        from playwright.sync_api import sync_playwright

        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.project = Path(folder.name).resolve()
        self.server = Server(self.project)
        self.server.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        playwright = sync_playwright().start()
        self.addCleanup(playwright.stop)
        self.browser = playwright.chromium.launch()
        self.addCleanup(self.browser.close)

    def open(self, kind):
        scenes = [{"id": f"s{n}", "sentences": [{"text": "Hello."}], **scene} for n, scene in enumerate(SCENES)]
        board = {"title": "T", "music": None, "transition": kind, "scenes": scenes}
        (self.project / "storyboard.json").write_text(json.dumps(board))
        silence = np.zeros(2 * voice.RATE, dtype=np.float32)
        self.scenes = timeline.build(self.project, lambda text, name, speed: silence)["scenes"]
        page = self.browser.new_page(viewport={"width": 960, "height": 540})
        self.addCleanup(page.close)
        page.goto(f"{self.server.url}/runtime/stage.html")
        page.evaluate("async () => { window.yolin = await window.yolinReady; }")
        return page

    def seek(self, page, t):
        page.evaluate("t => window.yolin.seek(t)", t)

    def test_every_transition_ends_in_the_same_picture(self):
        def ends(page):
            pictures = []
            for scene in self.scenes:
                self.seek(page, scene["start"] + 0.3)  # leaves nothing behind
                self.seek(page, scene["end"] - 0.05)
                pictures.append(page.screenshot())
            return pictures

        expected = ends(self.open("fade"))
        for kind in TRANSITIONS[1:]:
            for scene, picture, usual in zip(SCENES, ends(self.open(kind)), expected):
                with self.subTest(kind, scene=scene["component"]):
                    self.assertFalse(looks_different(usual, picture))

    def test_changing_the_theme_keeps_the_moment(self):
        page = self.open("fade")
        t = self.scenes[1]["start"] + 0.2
        page.evaluate("async t => { await window.yolin.seek(t); await window.yolin.setTheme('paper'); }", t)
        changed = page.screenshot()
        self.seek(page, t)
        self.assertFalse(looks_different(changed, page.screenshot()))


if __name__ == "__main__":
    unittest.main()
