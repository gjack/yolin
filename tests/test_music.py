"""Checks on the music that's composed for each video."""

import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
import soundfile as sf
from pydantic import ValidationError

from yolin import YolinError, inspect, media, mix, music, publish, record, review, storyboard, timeline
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


def tone(seconds, pitch=440):
    return np.sin(2 * np.pi * pitch * np.arange(round(seconds * RATE)) / RATE).astype(np.float32) * 0.3


class OwnMusicTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.project = Path(folder.name).resolve() / "demo"
        (self.project / "inputs").mkdir(parents=True)
        self.song = self.project / "inputs" / "song.wav"

    def build(self, chosen, **more):
        (self.project / "storyboard.json").write_text(json.dumps({"title": "Demo", "music": chosen, "scenes": [
            {"id": "one", "component": "title", "props": {"heading": "Hello"}, "sentences": [{"text": "Hi."}]}]}))
        return timeline.build(self.project, lambda *_: tone(2, 200), **more)

    def test_a_short_one_repeats_without_gaps(self):
        quiet = np.zeros(RATE, np.float32)
        sf.write(self.song, np.concatenate([quiet, tone(6), quiet]), RATE)
        made = music.from_file(self.song, 30 * RATE)
        self.assertEqual(made.shape, (30 * RATE, 2))
        self.assertAlmostEqual(music.audible(made), music.audible(music.calm_loop()), places=2)
        parts = [level(made[n:n + RATE // 10]) for n in range(0, 30 * RATE - RATE // 10, RATE // 10)]
        self.assertGreater(min(parts[1:]), 0.3 * max(parts))

    def test_a_long_one_plays_once_from_where_you_say(self):
        sf.write(self.song, np.concatenate([np.zeros(RATE, np.float32), tone(5, 300), tone(20, 900)]), RATE)
        pitch = lambda audio: np.argmax(np.abs(np.fft.rfft(audio[:RATE, 0])))
        made = music.from_file(self.song, 24 * RATE)
        self.assertEqual((pitch(made), pitch(made[-RATE:])), (300, 900))  # the silence doesn't make it start again
        self.assertEqual(pitch(music.from_file(self.song, 5 * RATE, start=8)), 900)

    def test_mistakes_are_explained(self):
        sf.write(self.song, np.zeros(5 * RATE), RATE)
        with self.assertRaisesRegex(YolinError, "silent"):
            music.from_file(self.song, RATE)
        sf.write(self.song, tone(1), RATE)
        with self.assertRaisesRegex(YolinError, "too short"):
            music.from_file(self.song, RATE)
        with self.assertRaisesRegex(YolinError, "can't start at 9"):
            music.from_file(self.song, RATE, start=9)
        (self.project / "inputs" / "bad.mp3").write_text("not music")
        for name in ("inputs/bad.mp3", "inputs/none.mp3", "../song.mp3", "storyboard.json"):
            with self.subTest(name), self.assertRaises(YolinError):
                self.build({"file": name})
        for wrong in ({"file": "a.mp3", "track": "calm"}, {"credit": "Me"}, {"start": 3}):
            with self.subTest(wrong), self.assertRaises(ValidationError):
                Music(**wrong)

    def test_the_credit_goes_in_the_description(self):
        media.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "sine=duration=8", "-metadata", "title=Yarn",
                   "-metadata", "artist=Ada Fern", str(self.song.with_suffix(".mp3"))])
        self.assertEqual(inspect.describe(self.project, self.song.with_suffix(".mp3"))[1:], ["  title: Yarn", "  artist: Ada Fern"])
        made = self.build({"file": "inputs/song.mp3", "credit": "Yarn by Ada Fern"})
        self.assertEqual(publish.description(storyboard.load(self.project), made), "Music: Yarn by Ada Fern\n")

    def test_quieter_and_off_only_change_the_music(self):
        heard = {}
        for name in ("on", "quieter", "off"):
            self.build({"track": "warm", "volume": 0.5}, music_level=name)
            heard[name] = sf.read(self.project / "cache" / timeline.sound_file(name))[0]
        self.assertAlmostEqual(level(heard["on"] - heard["off"]) / level(heard["quieter"] - heard["off"]), 2, places=1)
        self.assertGreater(level(heard["off"]), 0.05)  # the voice is still there

    def test_new_music_counts_as_a_change(self):
        first, again, other = self.build({"track": "calm"}), self.build({"track": "calm"}), self.build({"track": "warm"})
        self.assertTrue(timeline.same_video(first, again))
        self.assertFalse(timeline.same_video(first, other))
        old = {key: value for key, value in first.items() if key != "sound"}
        self.assertTrue(timeline.same_video(old, other))  # saved before this was noted

    def test_a_video_without_music_passes_the_check(self):
        self.build({"track": "calm"})
        files = record.render(self.project, record.Options(music="off", resolution="540p", fps=15))
        self.assertIn("_no-music", files[0].name)
        self.assertEqual([n for n in review.run(self.project) if "sound" in n.lower() or "silen" in n.lower()], [])


if __name__ == "__main__":
    unittest.main()
