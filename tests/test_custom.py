"""Checks on scenes written for one video."""

import json
import tempfile
import unittest
from pathlib import Path

from yolin import YolinError, storyboard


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


if __name__ == "__main__":
    unittest.main()
