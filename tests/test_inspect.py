"""Checks on looking through a project's inputs."""

import subprocess
import tempfile
import unittest
from pathlib import Path

import numpy as np

from yolin import YolinError, inspect, media


def ffmpeg(*args) -> bytes:
    return subprocess.run(["ffmpeg", "-loglevel", "error", "-y", *map(str, args)], check=True, capture_output=True).stdout


class InspectTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.project = Path(folder.name).resolve()
        self.inputs = self.project / "inputs"
        self.inputs.mkdir()

    def clip(self, name, *boxes, seconds=10, size="640x360"):
        """A plain clip where boxes, given as x:y:w:h, show from one second to another."""
        draw = [f"drawbox={box}:white:t=fill:enable='gte(t,{start})*lt(t,{end})'" for box, start, end in boxes]
        ffmpeg("-f", "lavfi", "-i", f"color=0x336699:s={size}:d={seconds}:r=10",
               "-vf", ",".join(["format=yuv420p", *draw]), self.inputs / name)
        return self.inputs / name

    def test_brief_changes_are_found(self):
        path = self.clip("a.mp4", ("40:40:60:40", 4, 5), ("300:200:200:100", 7, 10))
        pictures, rate = inspect.look(path, media.probe(path))
        times = [n / rate for n in inspect.choose(pictures)]
        self.assertEqual(times[0], 0)
        self.assertTrue(any(4 <= t < 5 for t in times))
        self.assertTrue(any(t >= 7 for t in times))
        self.assertLessEqual(len(times), 4)  # and nothing is shown twice
        self.assertEqual([(round(a), round(b)) for a, b in inspect.still(pictures, rate)], [(0, 4), (7, 10)])

    def test_a_busy_clip_has_a_limited_number_of_pictures(self):
        path = self.clip("a.mp4", *((f"{n * 30}:0:30:360", n / 2, 10) for n in range(20)))
        pictures, _ = inspect.look(path, media.probe(path))
        self.assertEqual(len(inspect.choose(pictures)), inspect.MOST)

    def test_every_kind_of_file_is_described(self):
        self.clip("clip.mp4", seconds=2)
        ffmpeg("-f", "lavfi", "-i", "color=red:s=400x300", "-frames:v", "1", self.inputs / "small.png")
        (self.inputs / "notes.md").write_text("Three short words")
        (self.inputs / "odd.bin").write_bytes(b"\xff\xfe\xfa\x00")
        (self.inputs / ".DS_Store").write_text("")
        lines = {path.name: inspect.describe(self.project, path) for path in inspect.files(self.project)}
        self.assertEqual(list(lines), ["clip.mp4", "notes.md", "odd.bin", "small.png"])
        self.assertIn("640x360, 0:02.0 long", lines["clip.mp4"][0])
        self.assertTrue((self.project / "out/inspect/clip.mp4.png").exists())
        self.assertIn("3 words", lines["notes.md"][0])
        self.assertIn("can't show", lines["odd.bin"][0])
        self.assertIn("soft", lines["small.png"][0])

    def test_problems_are_explained(self):
        with self.assertRaisesRegex(YolinError, "nothing in"):
            inspect.files(self.project)
        self.clip("clip.mp4", seconds=2)
        with self.assertRaisesRegex(YolinError, "2.0 seconds long"):
            inspect.closely(self.project, "inputs/clip.mp4", [5])
        self.assertTrue(inspect.closely(self.project, "inputs/clip.mp4", [1.5])[0].exists())
        (self.inputs / "broken.mp4").write_bytes(b"not a video")
        self.assertIn("broken.mp4", inspect.describe(self.project, self.inputs / "broken.mp4")[0])

    def test_blur_lands_in_the_right_place_on_upright_phone_clips(self):
        flat = self.project / "flat.mp4"
        ffmpeg("-f", "lavfi", "-i", "nullsrc=s=640x360:d=0.3:r=10,geq=lum='random(1)*255':cb=128:cr=128",
               "-pix_fmt", "yuv420p", "-crf", "10", flat)
        ffmpeg("-display_rotation", "90", "-i", flat, "-c", "copy", self.inputs / "phone.mov")
        info = media.prepare(self.project, "inputs/phone.mov",
                             {self.inputs / "phone.mov": [{"x": 0.1, "y": 0.7, "width": 0.8, "height": 0.2}]})
        self.assertEqual((info["width"], info["height"]), (360, 640))
        raw = ffmpeg("-i", self.project / info["src"].removeprefix("/project/"), "-frames:v", "1",
                     "-f", "rawvideo", "-pix_fmt", "gray", "-")
        picture = np.frombuffer(raw, np.uint8).reshape(640, 360).astype(float)
        detail = np.abs(np.diff(picture, axis=1))
        self.assertLess(detail[450:574, 38:322].mean(), 3)  # inside the box
        for outside in (detail[:440], detail[584:], detail[450:574, :32], detail[450:574, 328:]):
            self.assertGreater(outside.mean(), 15)


if __name__ == "__main__":
    unittest.main()
