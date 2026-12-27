"""Checks on reading a project's inputs."""

import subprocess
import tempfile
import unittest
from pathlib import Path

import numpy as np

from yolin import media


def ffmpeg(*args) -> bytes:
    return subprocess.run(["ffmpeg", "-loglevel", "error", "-y", *map(str, args)], check=True, capture_output=True).stdout


class InspectTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.project = Path(folder.name).resolve()
        self.inputs = self.project / "inputs"
        self.inputs.mkdir()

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
