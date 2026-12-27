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
# Where some words are on the page: the last place they're visible, since scenes overlap
WHERE = """words => {
  const all = [...document.querySelectorAll("h1, h2, .code-content")];
  const el = all.filter((el) => el.textContent.trim() === words && el.checkVisibility({ visibilityProperty: true })).at(-1);
  const box = el.getBoundingClientRect();
  return [box.top + box.height / 2, box.height];
}"""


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

    def test_move_glides_what_two_scenes_share(self):
        page = self.open("move")
        for n, words in ((1, "Same words"), (3, "water(plant)")):
            with self.subTest(words):
                start = self.scenes[n]["start"]
                places = []
                for t in (start - 0.01, start + 0.001, start + 0.45, start + 0.899, start + 1):
                    self.seek(page, t)
                    places.append(page.evaluate(WHERE, words))
                before, first, middle, last, after = places
                np.testing.assert_allclose(first, before, atol=1)
                np.testing.assert_allclose(last, after, atol=1)
                self.assertGreater(abs(after[0] - before[0]), 5)
                self.assertAlmostEqual(middle[0], (before[0] + after[0]) / 2, delta=1.5)

    def test_changing_the_theme_keeps_the_moment(self):
        page = self.open("fade")
        t = self.scenes[1]["start"] + 0.2
        page.evaluate("async t => { await window.yolin.seek(t); await window.yolin.setTheme('paper'); }", t)
        changed = page.screenshot()
        self.seek(page, t)
        self.assertFalse(looks_different(changed, page.screenshot()))

    def test_move_says_when_there_is_nothing_to_move(self):
        notes = self.open("move").evaluate("window.yolin.notes")
        self.assertEqual([note.split("'")[1] for note in notes], ["s2", "s4"])


if __name__ == "__main__":
    unittest.main()
