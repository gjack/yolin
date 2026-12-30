"""Checks on the choices in the preview that are kept in the video."""

import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import soundfile as sf

from yolin import YolinError, choose, music, save, storyboard, timeline, voice
from yolin.server import Server

BOARD = """{
  "title": "Déjà vu {\\"music\\": 1}",
  "scenes": [{"id": "one", "component": "title",
              "props": {"heading": "Hello"}, "sentences": [{"text": "Hi."}]}],
  "music": {
    "track": "warm",
    "tempo": 90,
    "volume": 0.2
  },
  "theme":   "paper"
}
"""


class ChooseTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.project = Path(folder.name).resolve() / "demo"
        (self.project / "inputs" / "more").mkdir(parents=True)
        self.board = self.project / "storyboard.json"
        self.board.write_text(BOARD, encoding="utf-8")
        t = np.arange(4 * voice.RATE) / voice.RATE
        sf.write(self.project / "inputs" / "more" / "my song.wav", np.sin(2 * np.pi * 440 * t) * 0.3, voice.RATE)
        self.saver = SimpleNamespace(state={"running": False})
        self.menu = choose.MusicMenu(self.project, self.saver)

    def music(self):
        return json.loads(self.board.read_text(encoding="utf-8"))["music"]

    def test_only_the_music_changes_in_the_file(self):
        self.menu.choose({"music": "none"})
        start, end = BOARD.split('"music": {\n')
        self.assertEqual(self.board.read_text(encoding="utf-8"), f'{start}"music": null{end[end.index("}") + 1:]}')

    def test_a_field_that_is_not_there_is_added(self):
        for text in ('{"title": "A"}', '{\n  "title": "A",\n  "scenes": [{"music": 2}]\n}'):
            made = choose.put(text, "music", {"track": "calm"})
            self.assertEqual(json.loads(made), {"music": {"track": "calm"}, **json.loads(text)})

    def test_going_back_brings_back_how_it_was(self):
        first = self.music()
        self.assertEqual(self.menu.choose({"music": "file:inputs/more/my song.wav"})["chosen"], "file:inputs/more/my song.wav")
        self.assertEqual(self.music(), {"file": "inputs/more/my song.wav", "volume": 0.2})
        self.menu.choose({"music": "none"})
        self.assertIsNone(self.music())
        self.menu.choose({"music": "track:warm"})
        self.assertEqual(self.music(), first)
        for name in music.MOODS:
            self.menu.choose({"music": f"track:{name}"})
            self.assertEqual(storyboard.load(self.project).music.volume, 0.2)

    def test_what_can_be_chosen(self):
        self.assertEqual(set(music.ABOUT), set(music.MOODS))
        self.assertEqual(self.menu.listed()["files"], ["inputs/more/my song.wav"])
        for wrong in ("track:jazz", "file:../song.mp3", "file:storyboard.json", None, ["none"], ""):
            with self.subTest(wrong), self.assertRaisesRegex(YolinError, "isn't there"):
                self.menu.choose({"music": wrong})
        self.saver.state = {"running": True}
        with self.assertRaisesRegex(YolinError, "being saved"):
            self.menu.choose({"music": "none"})
        self.assertEqual(self.board.read_text(encoding="utf-8"), BOARD)

    def test_the_menu(self):
        from playwright.sync_api import sync_playwright

        timeline.build(self.project, lambda *_: np.zeros(voice.RATE * 2, np.float32))  # so the voice isn't needed
        server = Server(self.project)
        server.saver = save.Saver(server.project, server.busy)
        stop = threading.Event()
        watcher = threading.Thread(target=server.watch, args=(stop,), daemon=True)
        server.start()
        watcher.start()
        try:
            with sync_playwright() as playwright:
                page = playwright.chromium.launch().new_page()
                problems = []
                page.on("pageerror", lambda error: problems.append(str(error)))
                page.goto(server.url)
                select = page.locator("#music")

                def until(check):
                    deadline = time.time() + 15
                    while not check():
                        self.assertLess(time.time(), deadline)
                        page.wait_for_timeout(100)

                sound = lambda: json.loads((self.project / "cache" / "timeline.json").read_text())["sound"]
                until(lambda: select.input_value() == "track:warm" and page.locator("#message").is_hidden())
                before = sound()
                select.select_option(label="more/my song.wav")
                until(lambda: server.status["version"] == 2)
                self.assertNotEqual(sound(), before)
                self.assertEqual(self.music()["file"], "inputs/more/my song.wav")
                self.board.write_text(BOARD.replace("warm", "dreamy"), encoding="utf-8")  # changed somewhere else
                until(lambda: select.input_value() == "track:dreamy" and page.locator("#message").is_hidden())
                self.assertEqual(problems, [])
        finally:
            stop.set()
            watcher.join(10)
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
