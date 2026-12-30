"""Checks on voices copied from a recording. The model itself isn't part of these."""

import contextlib
import io
import json
import os
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np
import soundfile as sf

from yolin import YolinError, choose, cli, copier, own_voice, save, storyboard, timeline, voice
from yolin.server import Server

RATE = 24_000


def tone(seconds: float, size: float = 0.3, noise: float = 0.0001) -> np.ndarray:
    t = np.arange(round(seconds * RATE)) / RATE
    # It comes and goes, like speech.
    return (np.sin(2 * np.pi * 220 * t) * size * (np.sin(2 * np.pi * t) > -0.7) + np.random.default_rng(1).normal(0, noise, len(t))).astype(np.float32)


class OwnVoiceTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name).resolve()
        for name, value in (("FOLDER", self.folder / "voices"), ("HOME", self.folder / "own-voice"), ("ask", self.ask)):
            patch = mock.patch.object(own_voice, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.asked = []
        self.heard = None
        self.recording = self.folder / "me.wav"
        sf.write(self.recording, np.concatenate([np.zeros(RATE), tone(15), np.zeros(RATE)]), RATE)
        self.project = self.folder / "video"

    def ask(self, request, report=lambda result: None):
        """Stands in for the copier."""
        self.asked.append(request)
        if "transcribe" in request:
            return [{"text": "What  it says."}]
        for job in request["jobs"]:
            for path in job["paths"]:
                sf.write(path, tone(1), RATE, format="WAV", subtype="FLOAT")
                report({"path": path, "heard": self.heard})

    def add(self, name="me", **changes):
        return own_voice.add(**{"name": name, "recording": str(self.recording), "words": "Hello there.", "permission": True, **changes})

    def build(self, *texts, **settings):
        self.project.mkdir(exist_ok=True)
        (self.project / "storyboard.json").write_text(json.dumps({"title": "T", "music": None, "voice": "me", **settings, "scenes": [
            {"id": "one", "component": "title", "props": {"heading": "Hi"}, "sentences": [{"text": t} for t in texts]}]}))
        with contextlib.redirect_stdout(io.StringIO()) as out:
            made = timeline.build(self.project)
        return made, out.getvalue()

    def run_yolin(self, *words):
        out = io.StringIO()
        with mock.patch.object(sys, "argv", ["yolin", *map(str, words)]), contextlib.redirect_stdout(out):
            cli.main()
        return out.getvalue()

    def test_a_recording_is_kept_and_removed(self):
        self.assertEqual(self.add(), [])
        self.assertEqual(own_voice.names(), ["me"])
        kept, rate = sf.read(own_voice.FOLDER / "me" / "recording.wav")
        self.assertEqual(rate, RATE)
        self.assertAlmostEqual(len(kept) / rate, 15.2, delta=0.5)  # without the silence around it
        self.assertAlmostEqual(np.abs(kept).max(), 0.85, delta=0.01)
        out = self.run_yolin("voices", "--new", "other", "--recording", self.recording, "--permission")
        self.assertIn("The recording says: What it says.", out)
        self.run_yolin("voices", "--remove", "me")
        self.assertEqual(own_voice.names(), ["other"])
        self.assertFalse((own_voice.FOLDER / "me").exists())
        self.assertTrue(self.recording.is_file())

    def test_what_cant_be_copied(self):
        short, noisy = self.folder / "short.wav", self.folder / "noisy.wav"
        sf.write(short, tone(3), RATE)
        sf.write(noisy, tone(9, 0.02, 0.01), RATE)
        for changes, message in (({"permission": False}, "someone who said yes"), ({"name": "My_Voice"}, "lowercase"),
                                 ({"recording": "nothing.wav"}, "Can't find"), ({"recording": str(short)}, "3 seconds")):
            with self.subTest(changes), self.assertRaisesRegex(YolinError, message):
                self.add(**changes)
        self.assertEqual((own_voice.names(), list(own_voice.FOLDER.glob("*"))), ([], []))
        notes = " ".join(self.add(recording=str(noisy)))
        self.assertIn("9 seconds long", notes)
        self.assertIn("noise", notes)
        with self.assertRaisesRegex(YolinError, "already a voice"):
            self.add()

    def test_a_video_in_your_voice(self):
        with self.assertRaisesRegex(YolinError, "no voice called 'me'"):
            self.build("One.")
        self.add()
        made, out = self.build("One.", "Two.", "One.")
        self.assertEqual([job["texts"] for job in self.asked[-1]["jobs"]], [["One.", "Two.", "One."]])  # together, as they'd be said
        self.assertEqual(self.asked[-1]["words"], "Hello there.")
        self.assertIn("Voiced 3 of 3", out)
        self.assertAlmostEqual(made["scenes"][0]["sentences"][0]["end"] - made["scenes"][0]["sentences"][0]["start"], 1, places=2)
        self.heard = "Tree."
        _, out = self.build("One.", "Three.")
        self.assertEqual([job["texts"] for job in self.asked[-1]["jobs"]], [["One.", "Three."]])
        self.assertIn("This may be read wrongly: 'Three.'\n  It sounds like: 'Tree.'", out)
        self.build("Three.")
        count = len(self.asked)
        self.build("Three.")
        self.assertEqual(len(self.asked), count)
        made, _ = self.build("Three.", speed=2)
        self.assertAlmostEqual(made["scenes"][0]["sentences"][0]["end"] - made["scenes"][0]["sentences"][0]["start"], 0.5, delta=0.05)
        self.assertEqual([f.suffix for f in (self.project / "cache" / "voice").iterdir()], [".wav"] * 7)
        self.assertNotIn(str(own_voice.FOLDER), (self.project / "cache" / "timeline.json").read_text())

    def test_a_change_stops_the_reading(self):
        self.add()
        with self.assertRaises(own_voice.Interrupted), contextlib.redirect_stdout(io.StringIO()):
            self.build("Zero.")
            board = json.loads((self.project / "storyboard.json").read_text())
            board["scenes"] = [{**board["scenes"][0], "id": text.lower(), "sentences": [{"text": f"{text}."}]} for text in ("One", "Two", "Three")]
            (self.project / "storyboard.json").write_text(json.dumps(board))
            timeline.build(self.project, stale=lambda: True)
        self.assertEqual(len(list((self.project / "cache" / "voice").iterdir())), 2)  # what was read is kept, and no parts
        self.assertIsNone(own_voice.progress)

    def test_another_recording_means_reading_it_all_again(self):
        self.add()
        before = voice.place("One.", "me", 1, self.project)
        own_voice.remove("me")
        self.add(words="Something else.")
        self.assertNotEqual(voice.place("One.", "me", 1, self.project), before)
        self.assertEqual(voice.place("One.", "af_heart", 1, self.project), voice.place("One.", "af_heart", 1, self.project))
        storyboard.Storyboard.model_validate({"title": "T", "scenes": [{"id": "a", "component": "title", "props": {"heading": "Hi"}, "sentences": [{"text": "Hi."}]}]})

    def get_ready(self):
        own_voice.HOME.mkdir(exist_ok=True)
        (own_voice.HOME / "ready").write_text(json.dumps(own_voice.MODELS))

    def test_choosing_a_voice(self):
        self.add()
        self.build("One.")
        board = self.project / "storyboard.json"
        saver = SimpleNamespace(state={"running": False})
        menu = choose.VoiceMenu(self.project, saver)
        listed = menu.listed()
        self.assertEqual((listed["chosen"], listed["yours"], listed["ready"]), ("me", ["me"], False))
        self.assertEqual(menu.choose({"voice": "bm_george"})["chosen"], "bm_george")
        before = board.read_text()
        for wrong, message in (("me", "extra download"), ("af_nobody", "isn't there"), (None, "isn't there"), (["me"], "isn't there")):
            with self.subTest(wrong), self.assertRaisesRegex(YolinError, message):
                menu.choose({"voice": wrong})
        self.get_ready()
        saver.state["running"] = True
        with self.assertRaisesRegex(YolinError, "being saved"):
            menu.choose({"voice": "me"})
        self.assertEqual(board.read_text(), before)
        saver.state["running"] = False
        self.assertEqual(menu.choose({"voice": "me"})["chosen"], "me")

    def test_adding_a_recording(self):
        self.add("other")
        self.build("One.", voice="other")
        menu = choose.VoiceMenu(self.project, SimpleNamespace(state={"running": False}))
        with self.assertRaisesRegex(YolinError, "extra download"):
            menu.receive(b"x")
        self.get_ready()
        new = {"name": "My  Voice!", "words": "What it says.", "permission": True}
        with self.assertRaisesRegex(YolinError, "Choose a recording"):
            menu.add(new)
        with self.assertRaises(YolinError):
            menu.receive(b"not a sound")
        self.assertEqual(menu.receive(self.recording.read_bytes()), {"seconds": 15, "notes": [], "words": "What it says."})
        for changes, message in (({"permission": False}, "said yes"), ({"permission": "yes"}, "said yes"), ({"name": " ?"}, "a name"),
                                 ({"words": ""}, "what the recording says"), ({"name": "Other"}, "already a voice")):
            with self.subTest(changes), self.assertRaisesRegex(YolinError, message):
                menu.add({**new, **changes})
        self.assertEqual(menu.add(new)["added"], "my-voice")
        self.assertEqual(own_voice.names(), ["my-voice", "other"])
        self.assertIsNone(menu.recording)

    def test_removing_a_voice(self):
        self.add("one")
        self.add("two")
        self.build("One.", voice="one")
        menu = choose.VoiceMenu(self.project, SimpleNamespace(state={"running": False}))
        for wrong, message in (("one", "This video uses"), ("af_heart", "isn't there"), ("../two", "isn't there"), (None, "isn't there")):
            with self.subTest(wrong), self.assertRaisesRegex(YolinError, message):
                menu.remove({"voice": wrong})
        self.assertEqual(menu.remove({"voice": "two"})["yours"], ["one"])
        self.assertFalse((own_voice.FOLDER / "two").exists())

    def test_the_download(self):
        self.add()
        self.build("One.")
        menu = choose.VoiceMenu(self.project, SimpleNamespace(state={"running": False}))
        go = threading.Event()

        def setup(report, roles):
            report("Downloading the speaker")
            go.wait(5)
            raise YolinError("No internet")

        with mock.patch.object(own_voice, "setup", side_effect=setup) as called, mock.patch.object(own_voice, "is_possible", return_value=True):
            menu.download()
            menu.download()  # a second click doesn't start another
            deadline = time.time() + 5
            while menu.setup["step"] != "Downloading the speaker" and time.time() < deadline:
                time.sleep(0.01)
            self.assertTrue(menu.listed()["setup"]["running"])
            go.set()
            while menu.setup["running"] and time.time() < deadline:
                time.sleep(0.01)
            self.assertEqual(menu.setup, {"running": False, "step": "", "error": "No internet"})
            self.assertEqual(called.call_count, 1)
        with mock.patch.object(own_voice, "is_possible", return_value=False), self.assertRaisesRegex(YolinError, "Apple Silicon"):
            menu.download()

    def test_the_page(self):
        from playwright.sync_api import sync_playwright

        self.get_ready()
        self.add("other")
        self.build("One.", voice="other")
        server = Server(self.project)
        server.saver = save.Saver(server.project, server.busy)
        stop = threading.Event()
        watcher = threading.Thread(target=server.watch, args=(stop,), daemon=True)
        quiet = contextlib.redirect_stdout(io.StringIO())
        quiet.__enter__()
        server.start()
        watcher.start()
        try:
            for headers in ({"Content-Type": "application/octet-stream", "Origin": "http://elsewhere.example"},
                            {"Content-Type": "text/plain", "Origin": server.url}):
                with self.assertRaises(urllib.error.HTTPError) as refused:
                    urllib.request.urlopen(urllib.request.Request(f"{server.url}/voice/recording", b"x", headers))
                self.assertEqual(refused.exception.code, 403)
                refused.exception.close()
            with sync_playwright() as playwright:
                page = playwright.chromium.launch().new_page()
                problems = []
                page.on("pageerror", lambda error: problems.append(str(error)))
                page.goto(server.url)
                chosen = page.locator("#voice")

                def until(check):
                    deadline = time.time() + 15
                    while not check():
                        self.assertLess(time.time(), deadline)
                        page.wait_for_timeout(100)

                until(lambda: chosen.input_value() == "other" and page.locator("#message").is_hidden())
                # A stand-in for the microphone: it's blocked the first time, then hums.
                page.evaluate("""() => { let asked = 0; navigator.mediaDevices.getUserMedia = async () => {
                    if (!asked++) throw new DOMException("No", "NotAllowedError");
                    const context = new AudioContext(), tone = context.createOscillator(), out = context.createMediaStreamDestination();
                    tone.connect(out); tone.start(); return out.stream; } }""")
                page.get_by_role("button", name="Add a voice").click()
                page.get_by_role("button", name="Record", exact=True).click()
                with mock.patch.object(choose.webbrowser, "open", return_value=True) as opened:
                    server.saver.voices.address = server.url
                    page.get_by_role("button", name="Record in your browser").click()
                    page.get_by_text("Carry on in the page").wait_for()
                    opened.assert_called_once_with(f"{server.url}/#add-voice")
                self.assertFalse(page.get_by_role("button", name="Record", exact=True).is_visible())
                page.goto("about:blank")
                page.add_init_script("""navigator.mediaDevices.getUserMedia = async () => {
                    const context = new AudioContext(), tone = context.createOscillator(), out = context.createMediaStreamDestination();
                    tone.connect(out); tone.start(); return out.stream; }""")
                page.goto(f"{server.url}/#add-voice")  # as it opens in the browser
                page.get_by_role("button", name="Record", exact=True).click()
                page.get_by_text("Recording. Read the text").wait_for()
                page.wait_for_timeout(700)
                page.get_by_role("button", name="Stop").click()
                page.get_by_role("alert").get_by_text("It needs 6 to 40").wait_for()  # too short
                self.assertFalse(page.get_by_text("Recording. Read the text").is_visible())
                page.get_by_label("Recording", exact=True).set_input_files(self.recording)
                add = page.get_by_role("button", name="Add and use in this video")
                add.wait_for()
                self.assertEqual(page.get_by_label("What it says").input_value(), "What it says.")
                page.locator("#add-voice").get_by_label("Name").fill("My voice")
                self.assertTrue(add.is_disabled())
                page.get_by_label("This is my voice").check()
                add.click()
                page.get_by_text("My voice is ready. Press Play").wait_for()
                self.assertEqual(chosen.input_value(), "my-voice")
                self.assertTrue(page.locator("#add-voice").is_hidden())
                page.get_by_role("button", name="Add a voice").click()
                self.assertTrue(page.get_by_role("button", name="Remove My voice").is_disabled())  # it's in the video
                page.get_by_role("button", name="Remove Other").click()
                page.get_by_role("button", name="Keep it").click()
                self.assertEqual(own_voice.names(), ["my-voice", "other"])
                page.get_by_role("button", name="Remove Other").click()
                page.get_by_role("button", name="Remove it").click()
                until(lambda: own_voice.names() == ["my-voice"] and "Other" not in chosen.inner_text())
                self.assertEqual(json.loads((self.project / "storyboard.json").read_text())["voice"], "my-voice")
                self.assertEqual(problems, [])
        finally:
            stop.set()
            watcher.join(10)
            server.shutdown()
            server.server_close()
            quiet.__exit__(None, None, None)

    def test_judging_a_take(self):
        for written, heard in (("Twenty-three builds, at 5%.", "23 builds at five percent"), ("My web site.", "my website"),
                               ("12,480 readings", "Twelve thousand four hundred and eighty readings.")):
            self.assertEqual(copier.alike(written, heard), 1, written)
        self.assertLess(copier.alike("This is my plant-watering bot.", "This is my plant watering plot today."), copier.GOOD)
        self.assertFalse(copier.natural("Thanks for watching.", 0.7))
        self.assertTrue(copier.natural("Thanks for watching.", 1.2))
        self.assertFalse(copier.natural("Thanks for watching.", 9))
        loud = tone(2, 0.05)
        loud[RATE : RATE + 40] = 1
        self.assertLessEqual(np.abs(copier.level(loud, RATE)).max(), copier.PEAK)
        self.assertEqual(copier.level(np.zeros(RATE, np.float32), RATE).max(), 0)

    def test_splitting_what_was_read_together(self):
        self.assertEqual(own_voice.together(["a" * 200, "b" * 100, "c" * 100]), [["a" * 200, "b" * 100], ["c" * 100]])
        self.assertEqual(copier.GAP, timeline.SENTENCE_GAP)
        hum = lambda seconds: (np.sin(2 * np.pi * 220 * np.arange(round(seconds * RATE)) / RATE) * 0.3).astype(np.float32)
        rest = lambda seconds: np.zeros(round(seconds * RATE), np.float32)
        # The longest pause is inside the second sentence, far from where either ends.
        audio = np.concatenate([rest(0.4), hum(2), rest(0.5), hum(2), rest(0.8), hum(2), rest(0.6), hum(1), rest(0.5)])
        texts = ["a" * 20 + ",", "b" * 40 + ".", "c" * 10 + "."]
        spans = copier.split(audio, RATE, texts)
        for (start, end), (first, last) in zip(spans, ((0.4, 2.4), (2.9, 7.7), (8.3, 9.3)), strict=True):
            self.assertAlmostEqual(start / RATE, first, delta=0.03)
            self.assertAlmostEqual(end / RATE, last, delta=0.03)
        pieces = copier.cut(audio, RATE, spans, texts, len(audio))
        for piece, speech, pause in zip(pieces, (2, 4.8, 1), (0.54, 0.65, 0.64), strict=True):  # with the pause that Yolin adds
            self.assertAlmostEqual(len(piece) / RATE + copier.GAP, speech + pause, delta=0.05)
        self.assertIsNone(copier.split(hum(3), RATE, ["One.", "Two."]))  # there's no pause to cut at
        self.assertIsNone(copier.split(rest(3), RATE, ["One."]))
        gap = np.concatenate([hum(1), rest(0.3), hum(1), rest(0.14), hum(0.5), rest(0.3), hum(1)])
        said = [("The", 0.5), (" computer", 1.02), (" that", 2.3), (" built", 2.9), (" it", 4.2)]
        self.assertEqual(len(copier.odd_pauses(gap, RATE, "The computer that built it.", said)), 2)
        self.assertEqual(len(copier.odd_pauses(gap, RATE, "The computer, that built it.", said)), 1)
        self.assertEqual(copier.odd_pauses(gap, RATE, "The computer (that built) it.", said), [])
        self.assertEqual(copier.odd_pauses(gap, RATE, "The computer.", []), [])
        comma = np.concatenate([hum(1), rest(0.12), hum(1)])
        self.assertIsNone(copier.split(comma, RATE, ["One,", "two."]))
        self.assertAlmostEqual(copier.split(comma, RATE, ["One,", "two."], copier.SHORTEST_DIP)[1][0] / RATE, 1.12, delta=0.03)
        self.assertLessEqual(len(copier.cut(audio, RATE, spans, texts, spans[-1][1] + 100)[-1]), spans[-1][1] - spans[-1][0] + 0.05 * RATE)


class CopierTest(unittest.TestCase):
    def test_it_needs_its_download_and_explains_what_went_wrong(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(own_voice, "HOME", Path(folder)):
            with self.assertRaisesRegex(YolinError, "--setup"):
                own_voice.ask({"jobs": []})
            (Path(folder) / "ready").write_text(json.dumps(own_voice.MODELS))
            with mock.patch.object(own_voice, "PYTHON", Path(sys.executable)):  # which doesn't have what it needs
                with self.assertRaisesRegex(YolinError, "couldn't be copied:\n(.|\n)*No module named 'mlx"):
                    own_voice.ask({"jobs": []})
            self.assertEqual(os.listdir(folder), ["ready"])  # nothing is left behind


if __name__ == "__main__":
    unittest.main()
