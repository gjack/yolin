import subprocess
import unittest

from yolin.frames import looks_different


def picture(*boxes: str) -> bytes:
    """A gray picture with boxes drawn on it, each given as x:y:w:h:color."""
    draw = ",".join(["format=rgb24", *(f"drawbox={box}:t=fill" for box in boxes)])
    return subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "color=0x808080:size=400x300",
                           "-vf", draw, "-frames:v", "1", "-f", "image2pipe", "-c:v", "png", "-"],
                          check=True, capture_output=True).stdout


class LooksDifferentTest(unittest.TestCase):
    def test_only_visible_differences_count(self):
        plain = picture()
        for name, other, expected in (
            ("the same", picture(), False),
            ("a few pixels where tiles meet", picture("10:10:1:4:0xffffff"), False),
            ("faint edge", picture("10:10:20:1:0x969696"), False),
            ("faint everywhere", picture("0:0:400:300:0x818181"), False),
            ("small dot that moved", picture("10:10:3:3:0xffffff"), True),
            ("whole area slightly off", picture("0:0:200:150:0x8a8a8a"), True),
        ):
            with self.subTest(name):
                self.assertEqual(looks_different(plain, other), expected)


if __name__ == "__main__":
    unittest.main()
