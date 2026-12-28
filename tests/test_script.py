"""Checks on the script the user approves."""

import json
import tempfile
import unittest
from pathlib import Path

from yolin import YolinError, script

TEXT = """# Two bugs

For people who write Ruby.

## The first bug

The error message, with the version circled:

```
## not a scene
> not narration
```

> It wouldn't load.
> The fix was two lines.

## The end

A link to the blog.

> Read more on my blog.
"""


class ScriptTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.project = Path(folder.name)
        self.path = self.project / "script.md"
        self.path.write_text(TEXT)

    def board(self, *scenes):
        (self.project / "storyboard.json").write_text(json.dumps({"title": "Two bugs", "scenes": [
            {"id": name, "component": "title", "props": {"heading": "Hi"}, "sentences": [{"text": t} for t in texts]}
            for name, texts in scenes]}))

    def test_reading(self):
        found = script.load(self.project)
        self.assertEqual(found.title, "Two bugs")
        self.assertEqual([s.name for s in found.scenes], ["The first bug", "The end"])
        self.assertEqual(found.scenes[0].sentences, ["It wouldn't load.", "The fix was two lines."])
        self.assertIn("## not a scene", found.scenes[0].shows)

    def test_the_length_is_written_once_and_the_rest_is_kept(self):
        script.describe(self.project)
        once = self.path.read_text()
        self.assertEqual(once, TEXT.replace("# Two bugs\n", "# Two bugs\n\n*About 5 seconds, 2 scenes*\n", 1))
        script.describe(self.project)
        self.assertEqual(self.path.read_text(), once)
        self.path.write_text(once.replace("> Read more on my blog.", "> Read more on my blog.\n" + "> And tell me what you think of it all, please.\n" * 5))
        script.describe(self.project)
        self.assertEqual(self.path.read_text().count("*About"), 1)
        self.assertNotIn("*About 5 seconds", self.path.read_text())

    def test_the_estimate_is_close_to_a_real_video(self):
        example = json.loads((Path(__file__).parent.parent / "examples/plant-bot/storyboard.json").read_text())
        scenes = [script.Scene(s["id"], ["-"], [x["text"] for x in s["sentences"]]) for s in example["scenes"]]
        self.assertAlmostEqual(script.Script("", scenes).seconds, 59.9, delta=3)
        self.assertEqual([script.spell(s) for s in (3, 56, 61, 134)],
                         ["5 seconds", "55 seconds", "1 minute", "2 minutes 15 seconds"])

    def test_only_different_words_are_reported(self):
        self.assertEqual(script.compare(self.project), [])
        same = ("bug", ["It wouldn't", "load.", "The fix was two lines."])
        self.board(same, ("end", ["Read more on my blog."]))
        self.assertEqual(script.compare(self.project), ["The narration is the same as in script.md"])
        self.board(same, ("end", ["Read more on my site."]))
        self.assertEqual(script.compare(self.project)[1:],
                         ["  end: the script says 'my blog.', the storyboard says 'my site.'"])
        self.board(same)
        self.assertIn("Read more on my blog.", script.compare(self.project)[1])
        self.board(same, ("end", ["Read more on my blog."]), ("extra", ["Goodbye."]))
        self.assertIn("extra: ", script.compare(self.project)[1])

    def test_problems_are_explained(self):
        for text, problem in (("## A\n\nHi\n> Hi", "needs a title"), ("# A", "needs scenes"),
                              ("# A\n## B\nHi", "'B' has no narration"), ("# A\n## B\n> Hi", "what's on screen"),
                              ("# A\n> Hi", "before its first scene")):
            with self.assertRaisesRegex(YolinError, problem):
                script.read(text)
        self.path.unlink()
        with self.assertRaisesRegex(YolinError, "No script.md"):
            script.load(self.project)


if __name__ == "__main__":
    unittest.main()
