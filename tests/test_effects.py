"""Checks on effects: when they happen."""

import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from yolin import YolinError, timeline, voice


class EffectsTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.project = Path(folder.name).resolve()

    def build(self, *effects, component="title", props=None, sentences=({"text": "One two three four."},)):
        scene = {"id": "a", "component": component, "props": props or {"heading": "Some nice words"},
                 "sentences": list(sentences), "effects": list(effects)}
        (self.project / "storyboard.json").write_text(json.dumps({"title": "T", "music": None, "scenes": [scene]}))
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
        ):
            with self.subTest(message), self.assertRaisesRegex(YolinError, message):
                self.build(effect)


if __name__ == "__main__":
    unittest.main()
