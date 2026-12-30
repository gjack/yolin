"""Checks on the kinds of files a video can be saved as, and on saving a part of it."""

import json
import subprocess
import tempfile
import unittest
from pathlib import Path

import numpy as np

from yolin import YolinError, media, record, timeline, voice
from yolin.record import Options

PAPER = (237, 228, 211)  # rounding in a hurry makes this one darker


def speak(text, *_):
    t = np.arange(voice.RATE) / voice.RATE
    return (0.3 * np.sin(2 * np.pi * 300 * t)).astype(np.float32)


def pixel(path, at, x, y, kind="rgb24"):
    """The color at a spot, given as fractions of the picture."""
    out = subprocess.run(["ffmpeg", "-loglevel", "error", "-ss", str(at), "-i", str(path), "-frames:v", "1", "-vf",
                          f"scale=in_color_matrix=auto:flags=accurate_rnd,format={kind},crop=2:2:{x}*iw:{y}*ih",
                          "-f", "rawvideo", "-"], check=True, capture_output=True).stdout
    return np.frombuffer(out, np.uint8).reshape(4, -1).mean(0)


class FormatsTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.project = Path(folder.name).resolve() / "demo"
        (self.project / "inputs").mkdir(parents=True)
        scenes = [{"id": name, "component": "title", "props": {"heading": name}, "transition": "slide",
                   "sentences": [{"text": f"{name}.", "pause": 0.5}]} for name in ("one", "two", "three")]
        (self.project / "storyboard.json").write_text(json.dumps({"title": "Demo", "music": None, "scenes": scenes}))
        (self.project / "style.css").write_text(f".backdrop {{ background: rgb{PAPER}; }} .backdrop::after {{ display: none; }}"
                                                "[data-scene=one] h1 { background: red; }")
        self.timeline = timeline.build(self.project, speak)

    def save(self, **options):
        return record.render(self.project, Options(**{"resolution": "540p", "captions": "srt", **options}))

    def test_colors_are_the_same_in_every_format(self):
        for kind in ("mp4", "hevc", "webm", "gif"):
            with self.subTest(kind):
                file = self.save(format=kind, scene="two", quality="standard")[0]
                self.assertLessEqual(np.abs(pixel(file, 1, 0.02, 0.02) - PAPER).max(), 2)

    def test_a_scene_comes_without_the_one_before(self):
        scene = self.timeline["scenes"][1]
        video, srt = self.save(scene="two")
        self.assertAlmostEqual(media.probe(video)["duration"], scene["end"] - scene["start"], delta=0.05)
        # "one" slides out at the start of this part, unless only "two" was asked for.
        part, _ = self.save(start=scene["start"], end=scene["end"])
        red = lambda file: any(pixel(file, 0.1, x, 0.4)[1] < 60 for x in np.arange(0.3, 0.7, 0.01))
        self.assertEqual((red(video), red(part)), (False, True))
        self.assertIn("two.", srt.read_text())
        self.assertNotIn("one.", srt.read_text())
        self.assertTrue(srt.read_text().startswith("1\n00:00:00,4"))
        self.assertFalse((self.project / "cache" / "saved.json").exists())

    def test_a_gif_starts_with_how_it_ends(self):
        files = self.save(format="gif", scene="one", resolution=None)
        self.assertEqual([f.suffix for f in files], [".gif"])
        info = media.probe(files[0])
        self.assertEqual((info["width"], info["height"]), (960, 540))
        red = lambda at: min(pixel(files[0], at, x, 0.4)[1] for x in np.arange(0.4, 0.6, 0.02)) < 60
        self.assertEqual((red(0), red(0.1)), (True, False))
        self.assertEqual(sorted(p.name for p in files[0].parent.iterdir()), [files[0].name])

    def test_a_clear_background(self):
        video, _ = self.save(format="mov", scene="one")
        self.assertEqual(pixel(video, 1.5, 0.02, 0.02, "rgba")[3], 0)
        self.assertTrue(any(pixel(video, 1.5, x, 0.4, "rgba")[3] == 255 for x in np.arange(0.4, 0.6, 0.02)))

    def test_only_whole_videos_are_reviewed(self):
        for options, expected in (({}, True), ({"format": "webm"}, True), ({"format": "gif"}, False), ({"end": 2}, False)):
            chosen = Options(**options)
            self.assertEqual(record.can_review(chosen, chosen.whole(self.timeline)), expected)

    def test_mistakes_are_explained(self):
        for options, message in (({"scene": "four"}, "no scene called 'four'"), ({"start": 3, "end": 2}, "ends after it starts"),
                                 ({"end": 900}, "between 0 and"), ({"start": 1, "end": 1.001}, "too short"),
                                 ({"scene": "one", "end": 2}, "not both"), ({"format": "gif", "fps": 60}, "30 frames")):
            with self.subTest(message), self.assertRaisesRegex(YolinError, message):
                Options(**options).part(self.timeline)


if __name__ == "__main__":
    unittest.main()
