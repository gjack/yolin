"""Checks on sound effects: which ones there are, when, and how loud."""

import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
import soundfile as sf

from yolin import sounds, timeline, voice
from yolin.sounds import CLOSEST, KINDS, PACKS, Event


class SoundsTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.project = Path(folder.name).resolve()

    def build(self, scenes, **board):
        scenes = [{"id": f"s{n}", "component": "title", "props": {"heading": "Some nice words"},
                   "sentences": [{"text": "One two three four."}], **scene} for n, scene in enumerate(scenes)]
        (self.project / "storyboard.json").write_text(json.dumps({"title": "T", "music": None, "scenes": scenes, **board}))
        silence = np.zeros(2 * voice.RATE, dtype=np.float32)
        built = timeline.build(self.project, lambda text, name, speed: silence)
        return built["scenes"], sf.read(self.project / "cache/audio.wav")[0]

    def kinds(self, scenes, everything=True):
        return [event.kind for event in sounds.find(self.build(scenes)[0], everything)]

    def test_only_standout_effects_are_heard_unless_asked(self):
        scenes = [{"effects": [{"effect": "typewriter", "on": "heading"}, {"effect": "confetti", "when": "three"}]},
                  {"transition": "slide"}]
        self.assertEqual(self.kinds(scenes, everything=False), ["burst"])
        self.assertEqual(self.kinds(scenes), ["type", "burst", "whoosh"])
        self.assertGreater(np.abs(self.build(scenes)[1]).max(), 0.01)
        self.assertEqual(np.abs(self.build(scenes, sounds=None)[1]).max(), 0)
        scenes[0]["sounds"] = False
        self.assertEqual(self.kinds(scenes), ["whoosh"])

    def test_cues_have_their_sound(self):
        items = [{"text": "a", "status": "done"}, {"text": "b", "status": "blocked"}, {"text": "c", "status": "todo"}]
        sentences = [{"text": "One.", "cue": f"item-{n}"} for n in (1, 2, 3)]
        self.assertEqual(self.kinds([{"component": "status", "props": {"items": items}, "sentences": sentences}]),
                         ["good", "bad", "pop"])

    def test_sounds_come_when_things_happen(self):
        scenes, audio = self.build([{"effects": [{"effect": "confetti", "when": "three"}]}])
        first = np.argmax(np.abs(audio).max(axis=1) > 0.005) / voice.RATE
        self.assertAlmostEqual(first, scenes[0]["effects"][0]["at"], delta=0.08)

    def test_nothing_is_heard_when_the_moment_is_unknown(self):
        scene = {"component": "stat", "props": {"to": 5, "label": "plants", "note": "Wow"},
                 "effects": [{"effect": "pop", "on": "note"}]}
        self.assertEqual(self.kinds([scene]), [])

    def test_close_sounds_are_thinned(self):
        events = [Event(1.0, "type", 2), Event(1.1, "burst"), Event(1.2, "pop"), Event(2.0, "pop")]
        kept = sounds.thin(events)
        self.assertEqual([event.kind for event in kept], ["type", "burst", "pop"])
        self.assertGreaterEqual(kept[2].at - kept[1].at, CLOSEST)

    def test_every_sound_is_clean_and_quieter_than_the_voice(self):
        for pack in PACKS:
            for kind in KINDS:
                with self.subTest(f"{pack} {kind}"):
                    sound, peak = sounds.make(kind, pack, 1.5)
                    self.assertTrue(np.isfinite(sound).all())
                    self.assertLess(sounds.loudest(sound.mean(axis=1)), 1.2)  # speech reaches more than 2
                    self.assertLess(np.abs(sound[[0, -1]]).max(), 0.02)  # no clicks
                    self.assertTrue(0 <= peak < len(sound) / voice.RATE)
                    np.testing.assert_array_equal(sound, sounds.make(kind, pack, 1.5)[0])


if __name__ == "__main__":
    unittest.main()
