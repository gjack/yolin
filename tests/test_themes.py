"""Checks on the themes, and on making your own."""

import contextlib
import io
import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock
from urllib.request import urlopen

import numpy as np

from yolin import YolinError, cli, presets, storyboard, themes
from yolin.server import Server


class ThemesTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name).resolve()
        for module, name, value in ((themes, "FOLDER", self.folder / "themes"), (presets, "FILE", self.folder / "presets.json")):
            patch = mock.patch.object(module, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.project = self.folder / "demo"
        self.project.mkdir()

    def run_yolin(self, *words):
        out = io.StringIO()
        with mock.patch.object(sys, "argv", ["yolin", *map(str, words)]), contextlib.redirect_stdout(out):
            cli.main()
        return out.getvalue()

    def write(self, theme):
        (self.project / "storyboard.json").write_text(json.dumps({"title": "Demo", "theme": theme, "scenes": [
            {"id": "one", "component": "title", "props": {"heading": "Hello"}, "sentences": [{"text": "Hi."}]}]}))
        return storyboard.load(self.project)

    def change(self, name, **values):
        text = themes.path(name).read_text()
        for key, value in values.items():
            key = key.replace("_", "-")
            old = themes.variables(text)[key]
            text = text.replace(f"--{key}: {old};", f"--{key}: {value};")
        themes.path(name).write_text(text)

    def test_the_ones_that_come_with_yolin_are_easy_to_read(self):
        for name in themes.BUILT_IN:
            with self.subTest(name):
                self.assertEqual(themes.check(name), [])

    def test_your_own(self):
        with self.assertRaisesRegex(YolinError, "no theme called 'forest'"):
            self.write("forest")
        self.assertIn("forest.css", self.run_yolin("themes", "--new", "forest", "--like", "paper"))
        self.assertEqual(self.write("forest").theme, "forest")
        self.assertIn("forest (yours)", self.run_yolin("themes"))
        self.assertEqual(themes.names(), [*themes.BUILT_IN, "forest"])
        self.assertEqual(self.run_yolin("themes", "--check", "forest"), "Everything in 'forest' is easy to read\n")
        presets.save("mine", presets.Preset(theme="forest"))
        with self.assertRaisesRegex(YolinError, "preset 'mine' uses"):
            themes.remove("forest")
        presets.remove("mine")
        self.run_yolin("themes", "--remove", "forest")
        self.assertEqual(themes.own(), [])

    def test_what_is_hard_to_see_is_found(self):
        themes.start("faint", "daylight")
        self.change("faint", muted="#b0b8c4", chart_2="#1f6fe0", heading_font='"No Such Font", serif',
                    background="linear-gradient(#ffffff 70%, #17202e)")
        text = themes.path("faint").read_text()
        themes.path("faint").write_text(text.replace("  --good: #0a8f1e;\n", ""))
        found = "\n".join(themes.check("faint"))
        for words in ("left out: --good", "--text is hard to see on --background", "--muted is hard to see on --surface",
                      "--chart-1 and --chart-2 look alike", "No Such Font isn't on this computer"):
            self.assertIn(words, found.replace('"', ""))
        self.assertIn("--good: #0aac23", themes.css("faint"))

    def test_colors_are_compared_as_people_see_them(self):
        self.assertAlmostEqual(float(themes.contrast([0, 0, 0], [255, 255, 255])), 21, places=1)
        usual, _, no_green = themes.BLIND.values()
        self.assertAlmostEqual(themes.difference([0, 0, 0], [255, 255, 255], usual), 100, places=1)
        red, green = [200, 80, 60], [120, 125, 50]
        self.assertGreater(themes.difference(red, green, usual), 2 * themes.difference(red, green, no_green))
        for sight in themes.BLIND.values():
            np.testing.assert_allclose(sight.sum(axis=1), 1, atol=1e-5)

    def test_mistakes_are_explained(self):
        for wrong, message in ((lambda: themes.start("My Theme", "paper"), "lowercase"), (lambda: themes.start("paper", "mono"), "already"),
                               (lambda: themes.start("a", "nope"), "no theme"), (lambda: themes.remove("paper"), "comes with"),
                               (lambda: themes.remove("nope"), "no theme"), (lambda: themes.check("../x"), "no theme")):
            with self.subTest(message), self.assertRaisesRegex(YolinError, message):
                wrong()
        themes.start("busy", "paper")
        with themes.path("busy").open("a") as file:
            file.write(".rule { transition: all 1s; }")
        with self.assertRaisesRegex(YolinError, "busy.css can't use"):
            self.write("busy")

    def test_the_preview_serves_and_watches_them(self):
        self.write("paper")
        server = Server(self.project)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        before = server.fingerprint()
        themes.start("forest", "paper")
        self.assertNotEqual(server.fingerprint(), before)
        self.assertIn("forest", json.loads(urlopen(f"{server.url}/status").read())["themes"])
        page = urlopen(f"{server.url}/runtime/themes/forest.css")
        self.assertEqual(page.read().decode(), themes.css("forest"))
        self.assertIn("text/css", page.headers["Content-Type"])


if __name__ == "__main__":
    unittest.main()
