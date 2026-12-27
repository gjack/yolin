"""Checks on effects: when they happen, and how they look in a real browser."""

import json
import shutil
import tempfile
import unittest
from pathlib import Path

import numpy as np

from yolin import YolinError, timeline, voice
from yolin.frames import looks_different, pixels
from yolin.server import Server
from yolin.storyboard import APPEARING, ATTENTION, CAMERA, MOTIONS


ROOT = Path(__file__).parent.parent


class EffectsTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.project = Path(folder.name).resolve()

    def build(self, *effects, component="title", props=None, sentences=({"text": "One two three four."},),
              motion="normal"):
        scene = {"id": "a", "component": component, "props": props or {"heading": "Some nice words"},
                 "sentences": list(sentences), "effects": list(effects)}
        (self.project / "storyboard.json").write_text(json.dumps({"title": "T", "music": None, "motion": motion, "scenes": [scene]}))
        silence = np.zeros(2 * voice.RATE, dtype=np.float32)
        return timeline.build(self.project, lambda text, name, speed: silence)["scenes"][0]

    def test_effects_start_with_their_words(self):
        said = {"text": "Version 2 is out.", "say": "Version two is out."}
        ring = {"effect": "ring", "on": "nice", "when": "One", "until": "two is"}
        fx = self.build(ring, {"effect": "glow", "on": "nice", "when": "THREE"}, {"effect": "pop", "on": "heading"},
                        sentences=({"text": "One two three four."}, said))["effects"]
        self.assertAlmostEqual(fx[0]["at"], 0.7)
        self.assertAlmostEqual(fx[0]["until"], 0.7 + 2 + timeline.SENTENCE_GAP + 2 * 8 / 19, places=3)
        self.assertAlmostEqual(fx[1]["at"], 0.7 + 2 * 8 / 19, places=3)
        self.assertIsNone(fx[2]["at"])

    def test_mistakes_are_explained(self):
        for effect, message in (
            ({"effect": "glow", "on": "nice"}, "needs 'when'"),
            ({"effect": "glow", "on": "nice", "when": "five"}, "says 'five'"),
            ({"effect": "glow", "on": "nice", "when": "hre"}, "says 'hre'"),
            ({"effect": "typewriter", "on": "picture"}, "works on words"),
            ({"effect": "ring", "on": "picture", "when": "One"}, "needs x and y"),
            ({"effect": "glow", "on": "nice", "when": "One", "until": "two"}, "until"),
            ({"effect": "ring", "on": "nice", "when": "three", "until": "two"}, "said after"),
            ({"effect": "glow", "when": "One"}, "needs 'on'"),
            ({"effect": "confetti", "on": "nice", "when": "One"}, "takes no 'on'"),
            ({"effect": "pan", "x": 0.2, "y": 0.2}, "to_x"),
            ({"effect": "drift", "on": "nice"}, "works on a picture"),
            ({"effect": "tilt", "scale": 2}, "scale"),
            ({"effect": "focus", "on": "nice", "x": 0.2, "y": 0.2, "when": "One"}, "x and y"),
        ):
            with self.subTest(message), self.assertRaisesRegex(YolinError, message):
                self.build(effect)

    def test_a_picture_has_one_camera_move(self):
        zoom = {"text": "One two.", "cue": "zoom"}
        with self.assertRaisesRegex(YolinError, "one of drift, pan"):
            self.build({"effect": "drift"}, component="media", props={"media": "a.png"}, sentences=[zoom])

    def open(self, browser, server):
        page = browser.new_page(viewport={"width": 960, "height": 540})
        page.goto(f"{server.url}/runtime/stage.html")
        page.evaluate("async () => { window.yolin = await window.yolinReady; }")
        return page

    def test_effects_in_a_browser(self):
        from playwright.sync_api import Error, sync_playwright

        server = Server(self.project)
        server.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)

        def shots(*times):
            page = self.open(browser, server)
            pictures = []
            for t in times:
                page.evaluate("t => window.yolin.seek(t)", t)
                pictures.append(page.screenshot())
            page.close()
            return pictures

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            self.build()
            usual = shots(0.3, 0.5, 3.9)
            for name in APPEARING:
                with self.subTest(name):
                    self.build({"effect": name, "on": "heading"})
                    early, later, end = shots(0.3, 0.5, 3.9)
                    self.assertTrue(looks_different(usual[1], later) or looks_different(usual[0], early))
                    self.assertFalse(looks_different(usual[2], end))  # nothing has moved
            for name in ATTENTION:
                with self.subTest(name):
                    self.build({"effect": name, "when": "One"} | ({} if name == "confetti" else {"on": "nice"}))
                    plain, during = shots(0.65, 1.2)
                    self.build()
                    self.assertFalse(looks_different(plain, shots(0.65)[0]))  # nothing before its words
                    self.assertTrue(looks_different(during, shots(1.2)[0]))

            shutil.copytree(ROOT / "examples/plant-bot/inputs", self.project / "inputs")
            for media in ("dashboard.png", "watering.gif"):
                show = {"component": "media", "props": {"media": f"inputs/{media}"}}
                self.build(**show)
                usual = shots(1.6, 2.6)
                spot = {"effect": "focus", "on": "picture", "x": 0.25, "y": 0.5, "size": 0.2, "when": "One"}
                for effect in (*({"effect": name} for name in CAMERA), spot):
                    if effect["effect"] == "pan":
                        effect = {**effect, "x": 0, "y": 0, "to_x": 1, "to_y": 1}
                    with self.subTest(f"{effect['effect']} on {media}"):
                        self.build(effect, **show)
                        for before, after in zip(usual, shots(1.6, 2.6)):
                            self.assertTrue(looks_different(before, after))
                # What's in focus hasn't changed at all, and what isn't is blurred but in its place.
                page = self.open(browser, server)
                box = page.evaluate("document.querySelector('.frame').getBoundingClientRect().toJSON()")
                page.close()
                before, after = (pixels(shot).reshape(540, 960, 3) for shot in (usual[1], shots(2.6)[0]))
                y, left = round(box["y"] + box["height"] / 2), round(box["x"] + box["width"] / 4)
                right = round(box["x"] + box["width"] / 2)
                middle = slice(y - 20, y + 20), slice(left - 20, left + 20)
                away = slice(y - 100, y + 100), slice(right, right + 200)
                self.assertLessEqual(abs(before[middle] - after[middle]).max(), 2)
                small = [p[away].mean(axis=2).reshape(20, 10, 20, 10).mean(axis=(1, 3)).ravel() for p in (before, after)]
                self.assertGreater(np.corrcoef(*small)[0, 1], 0.9)

            with self.subTest("motion"):
                pictures = {}
                for motion in MOTIONS:
                    self.build(motion=motion)
                    pictures[motion] = shots(0.4, 3.9)
                for motion in ("calm", "lively"):
                    self.assertTrue(looks_different(pictures["normal"][0], pictures[motion][0]))
                    self.assertFalse(looks_different(pictures["normal"][1], pictures[motion][1]))

            with self.subTest("marks cross colored code"):
                self.build({"effect": "highlight", "on": "water(plant) < 3", "when": "One"},
                           component="code", props={"code": "if water(plant) < 30:", "language": "python"})
                page = self.open(browser, server)
                marked = page.evaluate("[...document.querySelectorAll('.fx-highlight')].map(e => e.textContent).join('')")
                self.assertEqual(marked, "water(plant) < 3")
            with self.subTest("words that aren't there"):
                self.build({"effect": "glow", "on": "missing", "when": "One"})
                with self.assertRaisesRegex(Error, "Scene 'a': the effect 'glow' can't find 'missing'"):
                    self.open(browser, server)
            browser.close()


if __name__ == "__main__":
    unittest.main()
