"""Run with: .venv/bin/python -m unittest"""

import json
import re
import subprocess
import tempfile
import unittest
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from yolin import ROOT, YolinError, media, mix, music, storyboard, themes, timeline, voice
from yolin.server import Server


def board(**changes):
    data = {
        "title": "Test",
        "scenes": [
            {"id": "one", "component": "title", "props": {"heading": "Hi"},
             "sentences": [{"text": "First."}, {"text": "Second.", "cue": "subheading", "cue_at": 0.5}]},
            {"id": "two", "component": "stat", "props": {"to": 10, "label": "things"},
             "sentences": [{"text": "Third.", "cue": "count-up"}]},
        ],
    }
    return {**data, **changes}


class Project(unittest.TestCase):
    """A project folder with a stand-in voice: 0.1 seconds per letter."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.project = Path(folder.name).resolve()
        (self.project / "inputs").mkdir()
        self.spoken = []

    def save(self, data):
        (self.project / "storyboard.json").write_text(json.dumps(data))

    def speak(self, text, name, speed):
        self.spoken.append(text)
        return np.full(int(len(text) * 0.1 * voice.RATE), 0.1, dtype=np.float32)

    def build(self):
        return timeline.build(self.project, self.speak)


class StoryboardTest(Project):
    def problem(self, data):
        self.save(data)
        with self.assertRaises(YolinError) as caught:
            storyboard.load(self.project)
        return str(caught.exception)

    def test_sample_is_valid(self):
        storyboard.load(ROOT / "examples" / "plant-bot")

    def test_mistakes_are_explained(self):
        data = board()
        data["scenes"][1]["sentences"][0]["cue"] = "explode"
        self.assertIn("no cue 'explode'", self.problem(data))
        data = board()
        data["scenes"][1]["component"] = "hologram"
        self.assertIn("unknown component 'hologram'", self.problem(data))
        data = board()
        data["scenes"][1]["props"]["lable"] = "typo"
        self.assertIn("lable", self.problem(data))
        data = board()
        data["scenes"][1]["id"] = "one"
        self.assertIn("unique", self.problem(data))
        self.assertIn("theme", self.problem(board(theme="neon")))

    def test_pronunciations_replace_whole_words(self):
        self.save(board(pronunciations={"GIF": "jif"}))
        loaded = storyboard.load(self.project)
        sentence = storyboard.Sentence(text="A GIF, not GIFs.")
        self.assertEqual(loaded.spoken(sentence), "A jif, not GIFs.")

    def test_page_and_storyboard_agree(self):
        script = (ROOT / "runtime" / "components.js").read_text()
        names = re.search(r"export const components = \{(.*?)\}", script, re.S)[1]
        names = {n.split(":")[0].strip(' "') for n in names.strip(" \n,").split(",\n")}
        self.assertEqual(names | {"custom"}, set(storyboard.COMPONENTS))
        for theme in themes.BUILT_IN:
            self.assertTrue((ROOT / "runtime" / "themes" / f"{theme}.css").exists())

    def test_themes_define_every_variable(self):
        defined = [set(re.findall(r"--[\w-]+(?=:)", (ROOT / "runtime/themes" / f"{t}.css").read_text()))
                   for t in themes.BUILT_IN]
        files = [f for kind in ("*.css", "*.js") for f in (ROOT / "runtime").rglob(kind)
                 if f.parent.name != "themes" and "preview" not in f.name]
        used = set(re.findall(r"var\((--[\w-]+)[,)]", "".join(f.read_text() for f in files)))
        # These are set by the components, not the themes.
        used -= {"--top", "--side", "--bottom", "--zoom", "--number-size", "--progress", "--rule-width", "--text-width", "--share", "--color", "--drawn", "--hole", "--spot", "--x", "--y"}
        used |= {f"--chart-{n}" for n in range(1, 5)}  # picked by number
        for theme in defined:
            self.assertEqual(theme, defined[0])
            self.assertLessEqual(used, theme)


class StyleTest(Project):
    def check(self, css):
        (self.project / "style.css").write_text(css)
        return storyboard.check_style(self.project)

    def test_styles_are_optional(self):
        self.save(board())
        self.assertFalse(self.build()["style"])
        self.assertTrue(self.check("/* no transition: here */ .rule { --rule-width: 50%; }"))
        self.assertTrue(self.build()["style"])

    def test_styles_that_would_not_record_are_refused(self):
        for css in (".a { transition: all 1s; }", ".a{animation-name:x}", "@keyframes x {}",
                    "@import 'x.css';", ".a { background: url(https://example.com/a.png); }"):
            with self.assertRaises(YolinError, msg=css):
                self.check(css)


class TimelineTest(Project):
    def test_timings_follow_the_narration(self):
        self.save(board())
        built = self.build()
        first, second = built["scenes"][0]["sentences"]
        third = built["scenes"][1]["sentences"][0]
        self.assertAlmostEqual(first["end"] - first["start"], 0.6)
        self.assertAlmostEqual(second["start"] - first["end"], timeline.SENTENCE_GAP)
        self.assertAlmostEqual(second["cueTime"], second["start"] + 0.35)
        self.assertAlmostEqual(third["start"] - second["end"], timeline.SCENE_GAP)
        self.assertEqual(built["scenes"][0]["end"], built["scenes"][1]["start"])
        self.assertAlmostEqual(built["duration"] * 15 % 1, 0, places=6)

    def test_soundtrack_matches_the_duration(self):
        import soundfile as sf

        self.save(board())
        built = self.build()
        info = sf.info(self.project / "cache" / "audio.wav")
        self.assertAlmostEqual(info.duration, built["duration"], places=3)

    def test_only_changed_sentences_are_spoken_again(self):
        data = board()
        self.save(data)
        self.build()
        data["scenes"][0]["sentences"][0]["text"] = "Changed."
        self.save(data)
        self.spoken.clear()
        self.build()
        self.assertEqual(self.spoken, ["Changed."])

    def test_subtitles(self):
        self.save(board())
        self.assertTrue(timeline.to_srt(self.build()).startswith(
            "1\n00:00:00,700 --> 00:00:01,300\nFirst.\n\n2\n"))


class TogetherTest(Project):
    def test_two_can_build_at_the_same_time(self):
        self.save(board())
        with ThreadPoolExecutor(4) as pool:
            for made in [pool.submit(self.build) for _ in range(12)]:
                made.result()
        self.assertEqual(list((self.project / "cache").glob("*.part")), [])


class SoundTest(unittest.TestCase):
    def test_music_loops_without_a_click(self):
        loop = music.calm_loop()
        steps = np.abs(np.diff(loop, axis=0)).max()
        self.assertLessEqual(np.abs(loop[0] - loop[-1]).max(), steps)

    def test_music_drops_under_speech_and_fades(self):
        curve = mix.music_curve([(5, 10)], 20 * voice.RATE)
        at = lambda seconds: curve[int(seconds * voice.RATE)]
        self.assertAlmostEqual(at(7.5), 1.0, places=2)
        self.assertAlmostEqual(at(15), mix.LIFT, places=2)
        self.assertLess(at(0), 0.01)
        self.assertLess(curve[-1], 0.01)

    def test_loud_audio_never_clips(self):
        self.assertLess(np.abs(mix.limit(np.linspace(-5, 5, 1000))).max(), 1)


class MediaTest(Project):
    def test_clips_are_converted_and_reused(self):
        subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i",
                        "testsrc=size=320x200:rate=10:duration=1", str(self.project / "inputs/a.gif")],
                       check=True)
        first = media.prepare(self.project, "inputs/a.gif")
        self.assertEqual((first["kind"], first["width"], first["fps"]), ("video", 320, 30))
        self.assertAlmostEqual(first["duration"], 1, delta=0.05)
        self.assertEqual(media.prepare(self.project, "inputs/a.gif"), first)

    def pixels(self, path, at=0):
        raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-ss", str(at), "-i", str(path), "-frames:v", "1",
                              "-f", "rawvideo", "-pix_fmt", "gray", "-"], check=True, capture_output=True).stdout
        return np.frombuffer(raw, np.uint8).reshape(200, 320).astype(int)

    def blurred(self, name, box):
        """The detail left inside and outside a box in the middle, compared with the original."""
        subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i",
                        "color=white:size=320x200:rate=10:duration=2,geq=lum='255*mod(floor(X/3)+floor(Y/3),2)':cb=128:cr=128",
                        *(["-frames:v", "1"] if name.endswith("png") else []), str(self.project / "inputs" / name)],
                       check=True)
        data = board(blur={f"inputs/{name}": [{"x": 0.25, "y": 0.25, "width": 0.5, "height": 0.5, **box}]})
        data["scenes"][0]["props"]["media"] = f"inputs/{name}"
        self.save(data)
        made = storyboard.load(self.project)
        made.prepare(self.project)
        info = made.scenes[0].props["media"]
        self.assertTrue(info["src"].startswith("/project/cache/"))  # never the original
        path = self.project / info["src"].removeprefix("/project/")
        return lambda at=0: (self.pixels(path, at)[52:148, 82:238].std(), self.pixels(path, at)[:48].std())

    def test_blur_removes_the_detail(self):
        for name in ("a.png", "b.gif"):
            with self.subTest(name):
                inside, outside = self.blurred(name, {})()
                self.assertLess(inside, 12)
                self.assertGreater(outside, 80)

    def test_blur_can_cover_part_of_a_clip(self):
        look = self.blurred("c.gif", {"from": 1})
        self.assertGreater(look(0.3)[0], 80)
        self.assertLess(look(1.5)[0], 12)

    def test_blur_for_an_unused_file_is_refused(self):
        (self.project / "inputs" / "a.png").touch()
        self.save(board(blur={"inputs/a.png": [{"x": 0, "y": 0, "width": 1, "height": 1}]}))
        with self.assertRaisesRegex(YolinError, "no scene uses"):
            storyboard.load(self.project).prepare(self.project)

    def test_files_outside_inputs_are_refused(self):
        with self.assertRaises(YolinError):
            media.prepare(self.project, "inputs/../storyboard.json")


class ServerTest(Project):
    def setUp(self):
        super().setUp()
        self.save(board())
        self.server = Server(self.project)
        self.server.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def status(self, path, **headers):
        request = urllib.request.Request(self.server.url + path, headers=headers)
        try:
            with urllib.request.urlopen(request) as response:
                return response.status
        except urllib.error.HTTPError as error:
            error.close()
            return error.code

    def test_serves_only_what_the_page_needs(self):
        self.assertEqual(self.status("/"), 200)
        self.assertEqual(self.status("/runtime/player.js"), 200)
        self.assertEqual(self.status("/project/storyboard.json"), 404)
        self.assertEqual(self.status("/project/inputs/../storyboard.json"), 404)
        self.assertEqual(self.status("/runtime/%2e%2e/README.md"), 404)

    def test_refuses_other_host_names(self):
        self.assertEqual(self.status("/", Host="example.com"), 403)


if __name__ == "__main__":
    unittest.main()
