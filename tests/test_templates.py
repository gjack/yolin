"""Checks on the outlines a video can start from."""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from yolin import YolinError, brand, cli, script, storyboard, templates
from yolin.components import COMPONENTS


class TemplatesTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name).resolve()
        for module, name in ((brand, "brands"), (templates, "templates")):
            patch = mock.patch.object(module, "FOLDER", self.folder / "config" / name)
            patch.start()
            self.addCleanup(patch.stop)
        self.project = self.folder / "video"

    def run_yolin(self, *words):
        out = io.StringIO()
        with mock.patch.object(sys, "argv", ["yolin", *map(str, words)]), contextlib.redirect_stdout(out):
            cli.main()
        return out.getvalue()

    def settings(self):
        return json.loads((self.project / "storyboard.json").read_text())

    def test_every_template_can_start_a_video(self):
        for name in templates.BUILT_IN:
            with self.subTest(name):
                project = self.folder / name
                out = self.run_yolin("new", project, "--template", name)
                self.assertIn("Started a video", out)
                outline = (project / "script.md").read_text()
                self.assertNotIn("<!--", outline)
                self.assertNotIn("Closing screen", outline)  # there's no brand to show
                made = script.load(project)
                self.assertEqual(len(script.blanks(made)), 1 + sum(len(s.sentences) for s in made.scenes))
                board = json.loads((project / "storyboard.json").read_text())
                board["scenes"] = [{"id": "a", "component": "title", "props": {"heading": "Hi"}, "sentences": [{"text": "Hi."}]}]
                storyboard.Storyboard.model_validate(board)
                notes = templates.NOTE.findall(templates.text(name))
                self.assertEqual(len(notes), len(made.scenes))
                for note in notes:  # each one starts by naming a kind of scene, or says "the same"
                    words = note.replace("<!--", "").replace(",", " ").replace(".", " ").split()
                    self.assertTrue(words[0] in COMPONENTS or words[0] == "the", note)

    def test_usual_choices_are_filled_in(self):
        brand.save("ada", {"name": "Ada Fern", "theme": "paper", "voice": "am_michael", "corner": "top-left"})
        brand.save("club", {"name": "Fern Club", "music": "calm"})
        self.run_yolin("new", self.project, "--template", "quick-tip")
        made = self.settings()
        self.assertEqual({key: made[key] for key in ("theme", "voice", "corner", "brand", "shape", "music")},
                         {"theme": "paper", "voice": "am_michael", "corner": "top-left", "brand": "ada", "shape": "vertical", "music": {"track": "playful"}})
        self.assertIn("> Thanks for watching.", (self.project / "script.md").read_text())
        self.project = self.folder / "another"
        self.run_yolin("new", self.project, "--template", "quick-tip", "--brand", "club", "--theme", "mono", "--shape", "square")
        made = self.settings()
        self.assertEqual((made["brand"], made["theme"], made["shape"], made["music"]), ("club", "mono", "square", {"track": "calm"}))

    def test_before_the_script_is_ready(self):
        self.run_yolin("new", self.project, "--template", "bug-story")
        out = self.run_yolin("script", self.project)
        self.assertIn("Still to fill in:\n  [What went wrong, in a few words]", out)
        self.assertIn("has no scenes yet", out)
        with self.assertRaisesRegex(YolinError, "once its script is ready"):
            storyboard.load(self.project)
        path = self.project / "script.md"
        path.write_text("# A [link](https://a.example)\n\n## One\n\n[A picture.]\n\n> Read list[0] and [this](b).\n")
        self.assertEqual(script.blanks(script.load(self.project)), [])
        before = path.read_text()
        with self.assertRaisesRegex(SystemExit, "already a video"):
            self.run_yolin("new", self.project, "--template", "bug-story")
        self.assertEqual(path.read_text(), before)

    def test_your_own(self):
        self.run_yolin("templates", "--new", "book-review", "--like", "how-it-works")
        path = templates.path("book-review")
        path.write_text("---\nabout: What a book is like\nmusic: calm\n---\n# [The book]\n\n## Verdict\n\n[The cover.]\n\n> [Is it good?]\n")
        out = self.run_yolin("templates")
        self.assertIn("book-review (yours): What a book is like\n  Verdict", out)
        self.run_yolin("new", self.project, "--template", "book-review")
        self.assertEqual(self.settings()["music"], {"track": "calm"})
        for text, message in (("# Hi", "between two lines"), ("---\nabout: A\nsound: loud\n---\n# A\n", "sound"),
                              ("---\nabout: A\n---\n# A\n", "needs scenes")):
            path.write_text(text)
            with self.subTest(text), self.assertRaisesRegex(YolinError, message):
                templates.load("book-review")
        self.run_yolin("templates", "--remove", "book-review")
        self.assertEqual(templates.own(), [])
        for words, message in ((("--remove", "quick-tip"), "comes with Yolin"), (("--new", "quick-tip"), "already"),
                               (("--new", "../tip"), "lowercase"), (("vlog",), "no template called")):
            with self.subTest(words), self.assertRaisesRegex(SystemExit, message):
                self.run_yolin("templates", *words)


if __name__ == "__main__":
    unittest.main()
