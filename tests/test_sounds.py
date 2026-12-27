"""Checks on sound effects: how they sound."""

import unittest

import numpy as np

from yolin import sounds, voice
from yolin.sounds import KINDS, PACKS


class SoundsTest(unittest.TestCase):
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
