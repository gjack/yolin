"""Checks on named sets of choices, and on saving several versions at once."""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from yolin import YolinError, cli, media, presets, timeline, voice
from yolin.presets import Preset
from yolin.record import Options


class PresetsTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name).resolve()
        patch = mock.patch.object(presets, "FILE", self.folder / "config" / "presets.json")
        patch.start()
        self.addCleanup(patch.stop)

    def run_yolin(self, *words):
        out = io.StringIO()
        with mock.patch.object(sys, "argv", ["yolin", *map(str, words)]), contextlib.redirect_stdout(out):
            cli.main()
        return out.getvalue()

    def test_a_choice_made_by_hand_wins(self):
        self.assertEqual(presets.options("youtube", {"fps": 30, "theme": None}),
                         Options(shape="wide", fps=30, quality="high", captions="srt", name="youtube"))
        self.assertEqual(presets.options(None, {"fps": None}), Options())
        for name in presets.BUILT_IN:
            presets.options(name, {})

    def test_a_draft_is_quick_unless_you_choose_otherwise(self):
        look = lambda name=None, **chosen: (lambda o: (o.resolution, o.fps))(presets.options(name, {"quality": "draft", **chosen}))
        self.assertEqual(look(), ("720p", 15))
        self.assertEqual(look(resolution="540p"), ("540p", 15))
        self.assertEqual(look(fps=60), ("720p", 60))
        self.assertEqual(look("youtube"), ("720p", 15))  # not the preset's 60
        self.assertEqual(look(format="gif"), ("540p", 15))
        presets.save("mine", Preset(quality="draft", resolution="1080p"))
        self.assertEqual(presets.options("mine", {}).resolution, "1080p")

    def test_your_own_are_kept_and_come_first(self):
        presets.save("blog", Preset(theme="paper"))
        out = self.run_yolin("presets", "--save", "top-gif", "--format", "gif", "--about", "For the top of a post")
        self.assertIn("top-gif (yours): For the top of a post\n  format gif", out)
        self.assertEqual(presets.find("blog"), Preset(theme="paper"))
        self.assertEqual(list(presets.own()), ["blog", "top-gif"])
        presets.remove("blog")
        self.assertEqual(presets.find("blog"), presets.BUILT_IN["blog"])

    def test_mistakes_are_explained(self):
        for wrong, message in ((lambda: presets.find("vimeo"), "no preset called 'vimeo'"),
                               (lambda: presets.remove("blog"), "comes with Yolin"),
                               (lambda: presets.remove("vimeo"), "no preset"),
                               (lambda: presets.save("My Blog", Preset()), "lowercase"),
                               (lambda: presets.save("clip", Preset(format="gif", fps=60)), "30 frames")):
            with self.subTest(message), self.assertRaisesRegex(YolinError, message):
                wrong()
        with self.assertRaisesRegex(SystemExit, "Add --save"):
            self.run_yolin("presets", "--fps", "60")
        self.assertFalse(presets.FILE.exists())
        presets.FILE.parent.mkdir()
        for broken in ("{", "[]", '{"blog": {"fps": 50}}', '{"blog": {"size": 2}}'):
            presets.FILE.write_text(broken)
            with self.subTest(broken), self.assertRaisesRegex(YolinError, "needs fixing"):
                presets.own()

    def test_several_at_once(self):
        project = self.folder / "demo"
        project.mkdir()
        (project / "storyboard.json").write_text(json.dumps({"title": "Demo", "music": None, "scenes": [
            {"id": "one", "component": "title", "props": {"heading": "Hello"}, "sentences": [{"text": "Hello."}]}]}))
        timeline.build(project, lambda *_: np.full(voice.RATE, 0.1, np.float32))
        for name, preset in {"tiny": Preset(resolution="540p", captions="srt"), "clip": Preset(format="gif", theme="paper", extras=True),
                             "tall": Preset(resolution="540p", captions="burned", shape="vertical", extras=True)}.items():
            presets.save(name, preset)
        with self.assertRaisesRegex(SystemExit, "no preset called 'typo'"):
            self.run_yolin("render", project, "--preset", "tiny", "typo")
        self.assertFalse((project / "out").exists())  # it says so before saving the first

        out = self.run_yolin("render", project, "--preset", "tiny", "clip", "tall", "tiny", "--no-check")
        self.assertEqual(sorted(p.name for p in (project / "out").glob("*.*")),
                         ["demo.srt", "demo_midnight_540p_tiny.mp4", "demo_midnight_vertical_540p_tall.mp4", "demo_paper_540p_clip.gif"])
        self.assertEqual(sorted(p.name for p in (project / "out/publish").iterdir()),
                         ["thumbnail_paper.jpg", "thumbnail_vertical.jpg", "transcript.md"])
        self.assertEqual(media.probe(project / "out/demo_midnight_vertical_540p_tall.mp4")["height"], 960)
        self.assertEqual(out.count("The storyboard has no 'description'"), 1)


if __name__ == "__main__":
    unittest.main()
