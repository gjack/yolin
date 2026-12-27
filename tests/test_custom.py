"""Checks on scenes written for one video."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from yolin import YolinError, frames, storyboard, timeline, voice


class CustomTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.project = Path(folder.name).resolve()
        (self.project / "scenes").mkdir()

    def write(self, script, cue=None, file="scenes/a.js"):
        (self.project / "scenes" / "a.js").write_text(script)
        scene = {"id": "mine", "component": "custom", "props": {"file": file, "data": {"n": 3}},
                 "sentences": [{"text": "Hello.", "cue": cue}]}
        (self.project / "storyboard.json").write_text(
            json.dumps({"title": "Test", "music": None, "scenes": [scene]}))

    def prepare(self, *args, **options):
        self.write(*args, **options)
        board = storyboard.load(self.project)
        board.prepare(self.project)
        return board.scenes[0].props

    def refuse(self, reason, *args, **options):
        with self.assertRaisesRegex(YolinError, reason):
            self.prepare(*args, **options)

    def test_script_and_data_reach_the_page(self):
        props = self.prepare("export default function (scene) { scene.cue('grow') }", cue="grow")
        self.assertEqual(props, {"src": "/project/scenes/a.js", "data": {"n": 3}, "media": {}})

    def test_what_would_not_record_is_refused(self):
        for script in ("x = Math.random()", "const now = Date.now()", "setTimeout(f, 10)",
                       "requestAnimationFrame(f)", "el.animate([], 1)", "el.style.transition = 'all 1s'",
                       "img.src = 'https://example.com/a.png'"):
            with self.subTest(script):
                self.refuse("scenes/a.js, line 2", "// first line\n" + script)
        self.prepare("// not Math.random()\n/* or\nsetTimeout */ const ns = 'http://www.w3.org/2000/svg'")

    def test_mistakes_are_explained(self):
        self.refuse("never uses the cue 'grwo'", "scene.cue('grow')", cue="grwo")
        self.refuse("inside the project's scenes", "", file="../a.js")
        self.refuse("Can't find", "", file="scenes/b.js")

    def show(self, script):
        """Take pictures of the scene in a real browser, with a stand-in voice."""
        self.write(script)
        silence = np.zeros(voice.RATE, dtype=np.float32)
        built = timeline.build(self.project, lambda text, name, speed: silence)
        with mock.patch.object(timeline, "build", return_value=built):
            return frames.take(self.project, ["midnight"], at=[0.5, 1, 1.5])

    def test_scene_is_drawn(self):
        sheets = self.show("export default (scene, { data }) => scene.add(scene.el, 'h2', '', data.n)")
        self.assertTrue(sheets[0].is_file())

    def test_problems_in_the_browser_are_explained(self):
        for reason, script in {
            "scenes/a.js, line 2: oops is not defined": "export default () => {\n  oops();\n}",
            "scenes/a.js, line 3: late": "export default (scene) => {\n  scene.onFrame(() => {\n"
                                        "    throw new Error('late');\n  });\n}",
            "scenes/a.js can't be loaded": "export default (",
            "needs an \"export default function\"": "export const a = 1;",
            "looks different the second time": "export default (scene) => {\n  let n = 0;\n"
                "  const el = scene.add(scene.el, 'h1');\n  scene.onFrame(() => (el.textContent = n++));\n}",
        }.items():
            with self.subTest(reason), self.assertRaisesRegex(YolinError, reason):
                self.show(script)


if __name__ == "__main__":
    unittest.main()
