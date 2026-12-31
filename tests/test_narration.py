"""Checks on narration that the user records. What listens to it isn't part of these."""

import contextlib
import io
import json
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
import soundfile as sf

from yolin import YolinError, choose, cli, narration, own_voice, save, storyboard, timeline, voice
from yolin.server import Server

RATE = narration.RATE


def spoken(*said: tuple[str, float, float]) -> tuple[np.ndarray, list]:
    """A hum for every (words, seconds, pause after it), and the words with their times."""
    rng = np.random.default_rng(1)
    audio, heard, now = [np.zeros(RATE // 2)], [], 0.5
    for text, seconds, pause in said:
        t = np.arange(round(seconds * RATE)) / RATE
        audio += [np.sin(2 * np.pi * 220 * t) * 0.3, np.zeros(round(pause * RATE))]
        words = text.split()
        heard += [[f" {word}", now + seconds * n / len(words), now + seconds * (n + 1) / len(words)] for n, word in enumerate(words)]
        now += seconds + pause
    audio = np.concatenate(audio)
    return (audio + rng.normal(0, 0.0005, len(audio))).astype(np.float32), heard


class NarrationTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name).resolve()
        self.project = self.folder / "video"
        self.project.mkdir()
        self.heard = []
        for name, value in (("HOME", self.folder / "own-voice"), ("FOLDER", self.folder / "voices"), ("ask", lambda request: [{"times": self.heard}])):
            patch = mock.patch.object(own_voice, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        own_voice.HOME.mkdir()
        (own_voice.HOME / "ready").write_text(json.dumps({"listener": own_voice.MODELS["listener"]}))
        self.save(one=["The first sentence is here.", "Then comes another one."], two=["This is the end of it."])

    def save(self, **scenes):
        board = {"title": "T", "music": None, "sounds": None, "recorded": True, "scenes": [
            {"id": name, "component": "title", "props": {"heading": "Hi"}, "sentences": [{"text": t} for t in texts]} for name, texts in scenes.items()]}
        (self.project / "storyboard.json").write_text(json.dumps(board))

    def record(self, *said) -> Path:
        audio, self.heard = spoken(*said)
        path = self.folder / "me.wav"
        sf.write(path, audio, RATE)
        return path

    def everything(self) -> Path:
        return self.record(("The first sentence is here", 2, 0.5), ("then comes another one", 1.5, 1), ("this is the end of it", 1, 0.5))

    def build(self):
        read = []

        def speak(text, *_):
            read.append(text)
            return np.zeros(RATE // 2, np.float32)

        return timeline.build(self.project, speak), read

    def test_matching_words_to_the_script(self):
        def match(script, said):
            words = said.split()
            return [spot and " ".join(words[spot[0]:spot[1]]) for spot in narration.match(script, [(w, n, n + 1) for n, w in enumerate(words)])]

        script = ["I pulled 23 broken builds,", "and it worked on every computer."]
        first, second = match(script, "I pulled twenty-three broken builds and it worked on every computer")
        self.assertEqual(first, "I pulled twenty-three broken builds")
        self.assertIn("it worked on every computer", second)
        # Something before it, a false start, a sentence that's read again, and something after it
        said = "ok let me start I pulled no I pulled 23 broken bills sorry I pulled 23 broken builds and it worked on every computer thanks bye"
        first, second = match(script, said)
        self.assertEqual(first, "I pulled 23 broken builds")
        self.assertIn("it worked on every computer", second)
        self.assertNotIn("thanks", second)
        self.assertEqual(match(script, "something else that was never in there at all"), [None, None])
        self.assertIsNone(match(script, "it worked on every computer")[0])
        self.assertEqual(match(script, ""), [None, None])

    def test_a_recording_of_the_whole_script(self):
        report = narration.receive(self.project, self.everything())
        self.assertEqual([(r["scene"], r["found"], r["heard"]) for r in report], [("one", True, None), ("one", True, None), ("two", True, None)])
        made, read = self.build()
        self.assertEqual(read, [])
        first, second = made["scenes"][0]["sentences"]
        self.assertAlmostEqual(second["start"] - first["start"], 2.5, delta=0.2)  # with the pause that was made
        last = made["scenes"][1]["sentences"][0]
        self.assertAlmostEqual(last["end"] - last["start"], 1.3, delta=0.2)
        self.assertEqual([s["state"] for s in narration.listed(self.project)["scenes"]], ["recorded", "recorded"])

    def test_a_long_pause_is_made_shorter(self):
        narration.receive(self.project, self.record(("The first sentence is here", 2, 6), ("then comes another one", 1.5, 1)), "one")
        first, second = self.build()[0]["scenes"][0]["sentences"]
        self.assertLess(second["start"] - first["start"], 3.3)

    def test_only_what_changed_is_read_by_the_voice(self):
        narration.receive(self.project, self.everything())
        self.save(one=["The first sentence is here.", "Then comes a new one."], two=["This is the end of it."])
        self.assertEqual(self.build()[1], ["Then comes a new one."])
        self.assertEqual([s["state"] for s in narration.listed(self.project)["scenes"]], ["part", "recorded"])
        self.save(new=["Hello."], two=["This is the end of it."])
        self.assertEqual(self.build()[1], ["Hello."])
        choose.write(self.project, "recorded", False)
        self.assertIn("This is the end of it.", self.build()[1])

    def test_recording_a_scene_again_keeps_the_others(self):
        narration.receive(self.project, self.everything())
        before = (self.project / "narration" / "one.wav").read_bytes()
        report = narration.receive(self.project, self.record(("this is the and of it", 3, 0.5)), "two")
        self.assertEqual([(r["scene"], r["found"]) for r in report], [("two", True)])
        self.assertEqual((self.project / "narration" / "one.wav").read_bytes(), before)
        made, _ = self.build()
        self.assertGreater(made["scenes"][1]["sentences"][0]["end"] - made["scenes"][1]["sentences"][0]["start"], 2.9)
        narration.remove(self.project, "two")
        self.assertFalse((self.project / "narration" / "two.wav").exists())
        self.assertEqual(self.build()[1], ["This is the end of it."])

    def test_what_cant_be_used(self):
        quiet = self.folder / "quiet.wav"
        sf.write(quiet, np.zeros(RATE), RATE)
        with self.assertRaisesRegex(YolinError, "Nothing can be heard"):
            narration.receive(self.project, quiet)
        with self.assertRaisesRegex(YolinError, "doesn't match.*good morning"):
            narration.receive(self.project, self.record(("good morning", 1, 0.5)))
        with self.assertRaisesRegex(YolinError, "no scene called 'three'"):
            narration.receive(self.project, quiet, "three")
        with self.assertRaisesRegex(YolinError, "no recording"):
            narration.remove(self.project, "one")
        self.assertFalse((self.project / "narration").exists())
        (own_voice.HOME / "ready").unlink()
        with self.assertRaisesRegex(YolinError, "narration --setup"):
            narration.receive(self.project, quiet)

    def test_the_command(self):
        def run(*words):
            out = io.StringIO()
            with mock.patch.object(sys, "argv", ["yolin", "narration", *map(str, words)]), contextlib.redirect_stdout(out):
                cli.main()
            return out.getvalue()

        choose.write(self.project, "recorded", False)
        self.assertIn("is off", run(self.project))
        out = run(self.project, "--file", self.everything())
        self.assertIn("Matched 3 of 3 sentences", out)
        self.assertIn("is on", out)
        self.assertIn("two: recorded", out)
        self.assertIn("is off", run(self.project, "--use", "off"))
        self.assertIn("two: not recorded", run(self.project, "--remove", "two"))

    def test_the_page(self):
        from playwright.sync_api import sync_playwright

        self.save(one=["The first sentence is here."], two=["This is the end of it."])
        choose.write(self.project, "recorded", False)
        with mock.patch.object(voice, "synthesize", lambda *_: np.zeros(RATE, np.float32)):
            timeline.build(self.project, lambda *_: np.zeros(RATE, np.float32))
        server = Server(self.project)
        server.saver = save.Saver(server.project, server.busy)
        stop = threading.Event()
        watcher = threading.Thread(target=server.watch, args=(stop,), daemon=True)
        with contextlib.redirect_stdout(io.StringIO()):
            server.start()
            watcher.start()
            try:
                with sync_playwright() as playwright:
                    page = playwright.chromium.launch().new_page()
                    problems = []
                    page.on("pageerror", lambda error: problems.append(str(error)))
                    page.add_init_script("""navigator.mediaDevices.getUserMedia = async () => {
                        const context = new AudioContext(), tone = context.createOscillator(), out = context.createMediaStreamDestination();
                        tone.connect(out); tone.start(); return out.stream; }""")
                    page.goto(f"{server.url}/#narration")
                    panel, chosen = page.locator("#narration"), page.locator("#voice")
                    self.heard = [[" This", 0.0, 0.2], [" is", 0.2, 0.3], [" the", 0.3, 0.4], [" end", 0.4, 0.5], [" of", 0.5, 0.6], [" it", 0.6, 0.8]]
                    panel.get_by_role("button", name="Record: one").wait_for()  # the first that isn't recorded
                    self.assertTrue(panel.get_by_role("button", name="Previous").is_disabled())
                    panel.get_by_role("button", name="Show the whole script").click()
                    self.assertEqual(panel.locator(".line .words").all_inner_texts(), ["The first sentence is here.", "This is the end of it."])
                    panel.get_by_role("button", name="two", exact=True).click()
                    page.get_by_text("Scene 2: two").wait_for()  # the video goes to its start too
                    start = json.loads((self.project / "cache" / "timeline.json").read_text())["scenes"][1]["start"]
                    self.assertAlmostEqual(float(page.locator("#scrubber").input_value()), start, delta=0.05)
                    panel.get_by_role("button", name="Previous").click()
                    panel.get_by_role("button", name="Record: one").wait_for()
                    panel.get_by_role("button", name="Next").click()
                    panel.get_by_role("button", name="Record: two").click()
                    panel.get_by_text("Recording. Read the text").wait_for()
                    self.assertTrue(panel.get_by_role("button", name="Scene 1, one").is_disabled())
                    page.wait_for_timeout(1000)
                    panel.get_by_role("button", name="Stop recording two").click()
                    panel.locator("[data-scene=two].recorded").wait_for()
                    self.assertTrue(panel.get_by_text("1 of 2 scenes recorded").is_visible())
                    deadline = time.time() + 15
                    while chosen.input_value() != "recorded":
                        self.assertLess(time.time(), deadline)
                        page.wait_for_timeout(100)
                    self.assertTrue(storyboard.load(self.project).recorded)
                    panel.get_by_role("button", name="Remove the recording of two").click()
                    panel.locator("[data-scene=two].none").wait_for()
                    self.assertFalse(storyboard.load(self.project).recorded)
                    page.get_by_role("button", name="Add a voice").click()  # one panel at a time
                    page.locator("#add-voice").wait_for()
                    self.assertTrue(panel.is_hidden())
                    page.get_by_role("button", name="Read the script yourself").click()
                    panel.wait_for()
                    self.assertTrue(page.locator("#add-voice").is_hidden())
                    self.assertEqual(problems, [])
            finally:
                stop.set()
                watcher.join(10)
                server.shutdown()
                server.server_close()


if __name__ == "__main__":
    unittest.main()
