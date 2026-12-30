"""Checks on what goes with a video when it's posted."""

import json
import shutil
import tempfile
import unittest
from pathlib import Path

import numpy as np

from yolin import YolinError, media, ocr, publish, storyboard, timeline, voice

EXAMPLES = Path(__file__).parent.parent / "examples"


def speak(text, *_):
    """Ten seconds of silence for every sentence."""
    return np.zeros(voice.RATE * 10, np.float32)


class PublishTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.project = Path(folder.name).resolve() / "demo"
        (self.project / "inputs").mkdir(parents=True)

    def write(self, *names, **board):
        scenes = [{"id": f"scene-{n}", "component": "title", "props": {"heading": "Hello"}, "chapter": name,
                   "sentences": [{"text": f"This is number {n}."}]} for n, name in enumerate(names, 1)]
        (self.project / "storyboard.json").write_text(json.dumps({"title": "Demo", "music": None, "scenes": scenes, **board}))
        return timeline.build(self.project, speak)

    def test_times_are_never_early(self):
        for seconds, shown in ((0, "0:00"), (75, "1:15"), (3725, "1:02:05")):
            self.assertEqual(publish.stamp(seconds), shown)
        made = self.write("One", None, "Two", "Three")
        for (start, _), n in zip(publish.chapters(made), (0, 2, 3)):
            self.assertTrue(0 <= start - made["scenes"][n]["start"] < 1)

    def test_chapters_follow_the_rules_of_youtube(self):
        self.assertEqual(publish.chapter_problems(self.write("One", "Two", "Three")), [])
        self.assertEqual(publish.chapter_problems(self.write(None)), ["no scene has a 'chapter'"])
        self.assertEqual(publish.chapter_problems(self.write(None, "Two")),
                         ["the first scene needs one", "there are 1, and it takes at least 3"])
        short = self.write("One", "Two", "Three")
        short["scenes"][2]["start"] = short["scenes"][1]["start"] + 7
        self.assertEqual(publish.chapter_problems(short), ["'Two' lasts 7 seconds, and needs at least 10"])

    def test_description_and_transcript(self):
        made = self.write("One", None, "Two", "Three", description="About this.\n")
        board = storyboard.load(self.project)
        self.assertRegex(publish.description(board, made), r"^About this\.\n\n0:00 One\n0:\d\d Two\n0:\d\d Three\n$")
        self.assertEqual(publish.transcript(made), "# Demo\n\n## One\n\nThis is number 1.\n\nThis is number 2.\n\n"
                                                   "## Two\n\nThis is number 3.\n\n## Three\n\nThis is number 4.\n")
        self.assertEqual(publish.description(board, self.write("One")), "About this.\n")

    def test_everything_is_written_and_checked(self):
        made = self.write("One", "Two", "Three", description="By Ada Fern <3, pat@woolmail.com", private=["Ada Fern"],
                          thumbnail={"component": "title", "props": {"heading": "Short", "subheading": "Too small to read"}})
        saved = self.project / "cache" / "saved.json"
        saved.write_text(json.dumps({"timeline": {**made, "scenes": [{**s, "chapter": None} for s in made["scenes"]]}}))
        files, notes = publish.run(self.project)
        self.assertEqual([f.name for f in files], ["thumbnail.jpg", "description.txt", "transcript.md"])
        self.assertEqual(notes, ["Thumbnail: 'Too small to read' is too small to read in a list of videos",
                                 "description.txt: an email address: 'pat@…'", "description.txt: a name you asked to hide: 'Ada Fern'",
                                 "YouTube doesn't take < or > in a description"])
        self.assertLessEqual(files[0].stat().st_size, publish.LARGEST_THUMBNAIL)
        # What was there before goes away, and a chapter doesn't change the video, but its timing does.
        self.write("One", None)
        files, notes = publish.run(self.project, shape="vertical")
        self.assertEqual((media.probe(files[0])["width"], media.probe(files[0])["height"]), (2160, 3840))
        self.assertFalse((self.project / "out/publish/description.txt").exists())
        self.assertIn("The video has changed since it was last saved, so save it again before posting it", notes)

    def test_a_thumbnail_is_checked_like_a_scene(self):
        for thumbnail, message in (({"component": "titel", "props": {}}, "unknown component"),
                                   ({"component": "title", "props": {}}, "heading")):
            with self.assertRaisesRegex(YolinError, message):
                self.write("One", thumbnail=thumbnail)

    @unittest.skipUnless(ocr.available(), "reading text needs a Mac")
    def test_a_thumbnail_has_its_blurs(self):
        shutil.copy(EXAMPLES / "everything/inputs/club.png", self.project / "inputs")
        thumbnail = {"component": "media", "props": {"media": "inputs/club.png"}}
        blur = {"inputs/club.png": [{"x": 0.035, "y": 0.195, "width": 0.43, "height": 0.77}]}
        for hidden, expected in (({}, True), (blur, False)):
            self.write("One", thumbnail=thumbnail, blur=hidden, private=["Ada Fern"])
            _, notes = publish.run(self.project)
            self.assertEqual("Thumbnail: a name you asked to hide: 'Ada Fern'" in notes, expected)


if __name__ == "__main__":
    unittest.main()
