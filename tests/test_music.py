"""Checks on the music that's composed for each video."""

import unittest

import numpy as np

from yolin import mix, music
from yolin.storyboard import Music
from yolin.voice import RATE


def level(audio):
    return np.sqrt(np.mean(audio**2))


class MusicTest(unittest.TestCase):
    def test_the_first_track_is_the_same_as_ever(self):
        loop = music.calm_loop()
        np.testing.assert_array_equal(music.compose("calm", len(loop) + 500)[len(loop):], loop[:500])

    def test_every_mood_fits_ends_and_stays_under_the_voice(self):
        self.assertEqual(set(music.MOODS), set(Music.model_fields["track"].annotation.__args__))
        for mood in music.MOODS:
            for energy, seconds in (("low", 5), ("medium", 47.3), ("high", 90)):
                with self.subTest(mood=mood, energy=energy):
                    samples = round(seconds * RATE)
                    made = music.compose(mood, samples, energy=energy)
                    self.assertEqual(made.shape, (samples, 2))
                    self.assertTrue(np.isfinite(made).all())
                    self.assertLess(level(made[-RATE // 20:]), 0.1)  # it ends by itself
                    self.assertAlmostEqual(music.audible(made), music.audible(music.calm_loop()), places=2)
                    # The loudest fifth of a second, at the usual volume
                    size = RATE // 5
                    loudest = max(level(made[n:n + size]) for n in range(0, samples - size, size)) * Music().volume
                    self.assertLess(20 * np.log10(loudest), -11)

    def test_any_length_works(self):
        for seconds in (0.5, 1, 2.9, 8, 400):
            self.assertEqual(len(music.compose("upbeat", round(seconds * RATE))), round(seconds * RATE))

    def test_choices_change_the_music_and_the_same_ones_do_not(self):
        plain = music.compose("warm", 20 * RATE)
        np.testing.assert_array_equal(plain, music.compose("warm", 20 * RATE))
        for choice in ({"tempo": 120}, {"energy": "high"}, {"variation": 2}, {"changes": [9]}):
            with self.subTest(choice):
                self.assertGreater(level(plain - music.compose("warm", 20 * RATE, **choice)), 0.05)

    def test_it_changes_with_the_scenes(self):
        self.assertEqual(music._sections(12, 2.0, [8.3, 9, 16.9]), [0, 0, 1, 1, 2, 2, 2, 2, 2, 2, 2, 2])
        self.assertEqual(music._sections(20, 2.0, []), [0, 0, *[1] * 6, *[2] * 12])  # by itself, after a while
        self.assertEqual(music._sections(3, 2.0, []), [1, 1, 1])

    def test_it_is_quieter_while_someone_speaks(self):
        made = music.compose("upbeat", 30 * RATE)
        speech = np.zeros(10 * RATE, np.float32)
        mixed = mix.soundtrack([(10.0, speech)], 30, made, 0.12)
        change = mixed[12 * RATE:18 * RATE] / 0.12 / mix.VOICE_LEVEL
        self.assertAlmostEqual(level(change) / level(made[12 * RATE:18 * RATE]), 1, places=2)
        self.assertGreater(level(mixed[22 * RATE:26 * RATE]) / level(made[22 * RATE:26 * RATE]) / 0.12 / mix.VOICE_LEVEL, 1.7)


if __name__ == "__main__":
    unittest.main()
