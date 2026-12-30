"""Checks on voices copied from a recording. The model itself isn't part of these."""

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
import soundfile as sf

from yolin import YolinError, cli, copier, own_voice, storyboard, timeline, voice

RATE = 24_000


def tone(seconds: float, size: float = 0.3, noise: float = 0.0001) -> np.ndarray:
    t = np.arange(round(seconds * RATE)) / RATE
    # It comes and goes, like speech.
    return (np.sin(2 * np.pi * 220 * t) * size * (np.sin(2 * np.pi * t) > -0.7) + np.random.default_rng(1).normal(0, noise, len(t))).astype(np.float32)


class OwnVoiceTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name).resolve()
        for name, value in (("FOLDER", self.folder / "voices"), ("HOME", self.folder / "own-voice"), ("ask", self.ask)):
            patch = mock.patch.object(own_voice, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.asked = []
        self.heard = None
        self.recording = self.folder / "me.wav"
        sf.write(self.recording, np.concatenate([np.zeros(RATE), tone(15), np.zeros(RATE)]), RATE)
        self.project = self.folder / "video"

    def ask(self, request, report=lambda result: None):
        """Stands in for the copier."""
        self.asked.append(request)
        if "transcribe" in request:
            return [{"text": "What  it says."}]
        for job in request["jobs"]:
            sf.write(job["path"], tone(1), RATE, format="WAV", subtype="FLOAT")
            report({"path": job["path"], "heard": self.heard})

    def add(self, name="me", **changes):
        return own_voice.add(**{"name": name, "recording": str(self.recording), "words": "Hello there.", "permission": True, **changes})

    def build(self, *texts, **settings):
        self.project.mkdir(exist_ok=True)
        (self.project / "storyboard.json").write_text(json.dumps({"title": "T", "music": None, "voice": "me", **settings, "scenes": [
            {"id": "one", "component": "title", "props": {"heading": "Hi"}, "sentences": [{"text": t} for t in texts]}]}))
        with contextlib.redirect_stdout(io.StringIO()) as out:
            made = timeline.build(self.project)
        return made, out.getvalue()

    def run_yolin(self, *words):
        out = io.StringIO()
        with mock.patch.object(sys, "argv", ["yolin", *map(str, words)]), contextlib.redirect_stdout(out):
            cli.main()
        return out.getvalue()

    def test_a_recording_is_kept_and_removed(self):
        self.assertEqual(self.add(), [])
        self.assertEqual(own_voice.names(), ["me"])
        kept, rate = sf.read(own_voice.FOLDER / "me" / "recording.wav")
        self.assertEqual(rate, RATE)
        self.assertAlmostEqual(len(kept) / rate, 15.2, delta=0.5)  # without the silence around it
        self.assertAlmostEqual(np.abs(kept).max(), 0.85, delta=0.01)
        out = self.run_yolin("voices", "--new", "other", "--recording", self.recording, "--permission")
        self.assertIn("The recording says: What it says.", out)
        self.run_yolin("voices", "--remove", "me")
        self.assertEqual(own_voice.names(), ["other"])
        self.assertFalse((own_voice.FOLDER / "me").exists())
        self.assertTrue(self.recording.is_file())

    def test_what_cant_be_copied(self):
        short, noisy = self.folder / "short.wav", self.folder / "noisy.wav"
        sf.write(short, tone(3), RATE)
        sf.write(noisy, tone(9, 0.02, 0.01), RATE)
        for changes, message in (({"permission": False}, "someone who said yes"), ({"name": "My_Voice"}, "lowercase"),
                                 ({"recording": "nothing.wav"}, "Can't find"), ({"recording": str(short)}, "3 seconds")):
            with self.subTest(changes), self.assertRaisesRegex(YolinError, message):
                self.add(**changes)
        self.assertEqual((own_voice.names(), list(own_voice.FOLDER.glob("*"))), ([], []))
        notes = " ".join(self.add(recording=str(noisy)))
        self.assertIn("9 seconds long", notes)
        self.assertIn("noise", notes)
        with self.assertRaisesRegex(YolinError, "already a voice"):
            self.add()

    def test_a_video_in_your_voice(self):
        with self.assertRaisesRegex(YolinError, "no voice called 'me'"):
            self.build("One.")
        self.add()
        made, out = self.build("One.", "Two.", "One.")
        self.assertEqual([job["text"] for job in self.asked[-1]["jobs"]], ["One.", "Two."])  # all at once, and none twice
        self.assertEqual(self.asked[-1]["words"], "Hello there.")
        self.assertIn("Voiced 2 of 2", out)
        self.assertAlmostEqual(made["scenes"][0]["sentences"][0]["end"] - made["scenes"][0]["sentences"][0]["start"], 1, places=2)
        self.heard = "Tree."
        _, out = self.build("One.", "Three.")
        self.assertEqual([job["text"] for job in self.asked[-1]["jobs"]], ["Three."])
        self.assertIn("This may be read wrongly: 'Three.'\n  It sounds like: 'Tree.'", out)
        count = len(self.asked)
        self.build("Three.")
        self.assertEqual(len(self.asked), count)
        made, _ = self.build("Three.", speed=2)
        self.assertAlmostEqual(made["scenes"][0]["sentences"][0]["end"] - made["scenes"][0]["sentences"][0]["start"], 0.5, delta=0.05)
        self.assertEqual([f.suffix for f in (self.project / "cache" / "voice").iterdir()], [".wav"] * 4)
        self.assertNotIn(str(own_voice.FOLDER), (self.project / "cache" / "timeline.json").read_text())

    def test_another_recording_means_reading_it_all_again(self):
        self.add()
        before = voice.place("One.", "me", 1, self.project)
        own_voice.remove("me")
        self.add(words="Something else.")
        self.assertNotEqual(voice.place("One.", "me", 1, self.project), before)
        self.assertEqual(voice.place("One.", "af_heart", 1, self.project), voice.place("One.", "af_heart", 1, self.project))
        storyboard.Storyboard.model_validate({"title": "T", "scenes": [{"id": "a", "component": "title", "props": {"heading": "Hi"}, "sentences": [{"text": "Hi."}]}]})

    def test_judging_a_take(self):
        for written, heard in (("Twenty-three builds, at 5%.", "23 builds at five percent"), ("My web site.", "my website"),
                               ("12,480 readings", "Twelve thousand four hundred and eighty readings.")):
            self.assertEqual(copier.alike(written, heard), 1, written)
        self.assertLess(copier.alike("This is my plant-watering bot.", "This is my plant watering plot today."), copier.GOOD)
        self.assertFalse(copier.natural("Thanks for watching.", 0.7))
        self.assertTrue(copier.natural("Thanks for watching.", 1.2))
        self.assertFalse(copier.natural("Thanks for watching.", 9))
        loud = tone(2, 0.05)
        loud[RATE : RATE + 40] = 1
        made = copier.trim(np.concatenate([np.zeros(RATE), loud, np.zeros(RATE)]).astype(np.float32), RATE)
        self.assertAlmostEqual(len(made) / RATE, 2.1, delta=0.15)
        self.assertLessEqual(np.abs(made).max(), copier.PEAK)
        self.assertEqual(copier.trim(np.zeros(RATE, np.float32), RATE).max(), 0)


class CopierTest(unittest.TestCase):
    def test_it_needs_its_download_and_explains_what_went_wrong(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(own_voice, "HOME", Path(folder)):
            with self.assertRaisesRegex(YolinError, "--setup"):
                own_voice.ask({"jobs": []})
            (Path(folder) / "ready").write_text(json.dumps(own_voice.MODELS))
            with mock.patch.object(own_voice, "PYTHON", Path(sys.executable)):  # which doesn't have what it needs
                with self.assertRaisesRegex(YolinError, "couldn't be copied:\n(.|\n)*mlx_audio"):
                    own_voice.ask({"jobs": []})
            self.assertEqual(os.listdir(folder), ["ready"])


if __name__ == "__main__":
    unittest.main()
