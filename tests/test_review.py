"""Checks on the check of saved videos."""

import json
import subprocess
import tempfile
import unittest
from pathlib import Path

import numpy as np
import soundfile as sf

from yolin import YolinError, inspect, ocr, review, timeline, voice


def speak(text, *_):
    """A tone instead of a voice, as long as the text would take to say."""
    t = np.arange(round(voice.RATE * (0.3 + len(text) * 0.05))) / voice.RATE
    return (0.3 * np.sin(2 * np.pi * (200 + 5 * len(text)) * t)).astype(np.float32)


class ReviewTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.project = Path(folder.name).resolve() / "demo"
        (self.project / "inputs").mkdir(parents=True)

    def build(self, *scenes, **board):
        (self.project / "storyboard.json").write_text(json.dumps({"title": "Demo", "music": None, "scenes": [
            {"id": f"scene-{n}", "component": "title", "props": {"heading": "Hello"},
             "sentences": [{"text": "Hello there, everyone."}], **scene} for n, scene in enumerate(scenes, 1)], **board}))
        made = timeline.build(self.project, speak)
        return {"timeline": made, "theme": "midnight", "shape": "wide", "captions": True, "fps": 30, "private": [], "video": "out/a.mp4"}

    def messages(self, found):
        return [f.message for f in found]

    def test_private_details_are_recognized(self):
        for text, kind in (
            ("write to pat@woolmail.com", "an email address"), ("sk-demo-4f9a8b7c6d5e4f3a2b1c", "a key or token"),
            ("ghp_abcdefghij0123456789ABCD", "a key or token"), ("password: hunter2hunter2", "a password"),
            ("call (212) 867-5309", "a phone number"), ("4111 1111 1111 1111", "a card number"),
            ("http://192.168.1.20", "a private network address"), ("/Users/pat/notes", "a home folder with a name"),
            ("use by Gabriela\nJack and", "a name you asked to hide"),
        ):
            with self.subTest(text):
                self.assertEqual([k for k, _ in review.private_details(text, ["Gabriela Jack"])], [kind])
        # A key's name and the key are one thing.
        self.assertEqual(len(review.private_details("API_KEY = sk-demo-4f9a8b7c6d5e4f3a2b1c", [])), 1)
        for text in ("ada.fern@example.com", "3332 3130 2928 2726", "version 10.4.1", "Row 26 of 2026-12-27", "password: ••••••••",
                     "/Users/you/project", "4155552671", "tokens are short"):
            with self.subTest(text):
                self.assertEqual(review.private_details(text, []), [])

    def test_cut_and_covered_text_is_found(self):
        saved = self.build({}, {"props": {"heading": "Too long to fit in here", "subheading": "Behind"}}, {})
        self.assertEqual(review.layout(self.project, saved), [])
        (self.project / "style.css").write_text(
            "[data-scene='scene-2'] h1 { width: 300px; overflow: hidden; white-space: nowrap; }"
            "[data-scene='scene-2'] p { position: absolute; bottom: 80px; }"
            "[data-scene='scene-3'] h1 { font-size: 15px !important; }")
        found = review.layout(self.project, self.build({}, {"props": {"heading": "Too long to fit in here", "subheading": "Behind"}}, {}))
        self.assertEqual(sorted(self.messages(found)),
                         ["'Behind' is behind the caption", "'Hello' is very small", "'Too long to fit in here' is cut off"])

    def test_long_code_can_scroll(self):
        code = {"component": "code", "props": {"code": "\n".join(f"line_{n} = {n}" for n in range(60)), "language": "python",
                                               "steps": [{"lines": "40-42"}]}}
        self.assertEqual(review.layout(self.project, self.build(code)), [])

    def test_timing(self):
        saved = self.build({"sentences": [{"text": "Hello there, everyone.", "pause": 8}]},
                           {"props": {"heading": "Hi", "subheading": "Late"}, "sentences": [{"text": "Hello.", "cue": "subheading", "cue_at": 1, "pause": 0}]})
        sentence = saved["timeline"]["scenes"][0]["sentences"][0]
        still = np.zeros((100, 180, 320), np.uint8)
        still[60:] = 200
        found = self.messages(review.pace(saved, still, 5))
        self.assertTrue(any("'subheading' is only on screen" in m for m in self.messages(review.pace(self.build(
            {"props": {"heading": "Hi", "subheading": "Late"}, "sentences": [{"text": "Hi.", "cue": "subheading", "cue_at": 1}]}, {}), still, 5))))
        self.assertEqual(sum("Nothing new on screen for 12 seconds" in m for m in found), 1)
        sentence["text"] *= 4
        self.assertTrue(any("too fast to read" in m for m in self.messages(review.pace(saved, still[:10], 5))))

    def test_sound_that_is_late_or_missing(self):
        saved = self.build({}, {"sentences": [{"text": "And this is a second one."}]})
        video, audio = self.project / "a.mp4", self.project / "cache" / "audio.wav"

        def save(*sound):
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                            f"color=black:s=64x36:r=30:d={saved['timeline']['duration']}", *map(str, sound), "-c:a", "aac",
                            "-t", str(saved["timeline"]["duration"]), str(video)], check=True)
            return self.messages(review.sound(self.project, video, saved))

        self.assertEqual(save("-i", audio), [])
        self.assertTrue(any("0.40 seconds late" in m for m in save("-itsoffset", "0.4", "-i", audio)))
        self.assertEqual(save(), ["The video has no sound"])
        samples, rate = sf.read(audio)
        samples[round(saved["timeline"]["scenes"][1]["start"] * rate):] = 0
        sf.write(self.project / "cut.wav", samples, rate)
        self.assertEqual(save("-i", self.project / "cut.wav"), ["No voice is heard for 'And this is a second one.'"])

    def test_reading_frames(self):
        pictures = np.zeros((50, 180, 320), np.uint8)
        pictures[20:] = 200
        self.assertEqual(review.to_read(pictures, 5), [0, 20])
        many = list(range(0, 900, 3))  # FFmpeg takes no more than about 100 in a flat list
        path = self.project / "a.mp4"
        subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "color=black:s=64x36:r=30:d=30", str(path)], check=True)
        self.assertEqual(len(review.stills(path, [n / 30 for n in many], 30, self.project)), len(many))
        self.assertEqual(len(list(self.project.glob("*.jpg"))), len(many))

    def test_problems_are_explained(self):
        with self.assertRaisesRegex(YolinError, "no saved video"):
            review.run(self.project)
        saved = self.build({})
        (self.project / "cache" / "saved.json").write_text(json.dumps(saved))
        with self.assertRaisesRegex(YolinError, "isn't there any more"):
            review.run(self.project)
        (self.project / "out").mkdir()
        (self.project / "out" / "a.mp4").write_bytes(b"")
        self.build({}, {})
        with self.assertRaisesRegex(YolinError, "has changed since"):
            review.run(self.project)

    @unittest.skipUnless(ocr.available(), "reading text needs a Mac")
    def test_small_text_in_a_picture_is_read(self):
        source = Path(__file__).parent.parent / "examples/everything/inputs/club.png"
        (self.project / "inputs" / "club.png").write_bytes(source.read_bytes())
        scene = {"component": "media", "props": {"media": "inputs/club.png", "zoom": {"x": 0.9, "y": 0.5, "scale": 3}},
                 "sentences": [{"text": "Hello."}, {"text": "A closer look.", "cue": "zoom", "pause": 2}]}
        blur = {"inputs/club.png": [{"x": 0.035, "y": 0.195, "width": 0.43, "height": 0.77}]}
        video = self.project / "a.mp4"
        subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "color=black:s=320x180:r=30:d=2", str(video)], check=True)
        pictures, rate = inspect.look(video, {"width": 320, "height": 180, "duration": 2})
        look = lambda saved: self.messages(review.privacy(self.project, video, saved, ["Ada Fern"], pictures, rate))
        self.assertEqual(look(self.build(scene)), ["A name you asked to hide: 'Ada Fern'"])
        self.assertTrue(any("cuts" in m for m in self.messages(review.layout(self.project, self.build(scene)))))
        self.assertEqual(look(self.build(scene, blur=blur)), [])


if __name__ == "__main__":
    unittest.main()
