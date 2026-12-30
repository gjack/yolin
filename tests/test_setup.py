"""Checks on setting Yolin up, without installing anything."""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from yolin import ROOT


class SetupTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name) / "home"
        self.plugin = Path(folder.name) / "plugin"  # as it's installed, without the folder for working on it
        for name in ("bin", "scripts", "yolin"):
            shutil.copytree(ROOT / name, self.plugin / name, ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copyfile(ROOT / "requirements.txt", self.plugin / "requirements.txt")
        self.home.mkdir()

    def run_yolin(self, *words, **settings):
        return subprocess.run([str(self.plugin / "bin" / "yolin"), *words], capture_output=True, text=True,
                              env={**os.environ, "HOME": str(self.home), **settings})

    def test_before_and_after(self):
        before = self.run_yolin("templates")
        self.assertEqual(before.returncode, 1)
        self.assertIn("Run: yolin setup", before.stderr)
        found = self.run_yolin("doctor")
        self.assertEqual(found.returncode, 1)
        self.assertRegex(found.stdout, "MISSING  Yolin's libraries: yolin setup")
        self.assertRegex(found.stdout, "not set  Your own voice")
        env = self.home / ".cache" / "yolin" / "env"
        (env / "bin").mkdir(parents=True)
        (env / "bin" / "python").write_text('#!/bin/sh\necho "ran $@"\n')
        (env / "bin" / "python").chmod(0o755)
        self.assertIn("other libraries", self.run_yolin("templates").stderr)  # it stopped halfway
        shutil.copyfile(self.plugin / "requirements.txt", env / "installed.txt")
        self.assertEqual(self.run_yolin("templates", "a b").stdout, "ran -m yolin templates a b\n")
        with (self.plugin / "requirements.txt").open("a") as file:
            file.write("something-new==1\n")
        self.assertIn("other libraries", self.run_yolin("templates").stderr)

    def test_without_ffmpeg(self):
        tools = self.home / "tools"
        tools.mkdir()
        (tools / "python3").symlink_to(shutil.which("python3"))
        done = self.run_yolin("setup", PATH=f"{tools}:/usr/bin:/bin")
        self.assertEqual(done.returncode, 1)
        self.assertIn("FFmpeg is needed first", done.stderr)
        self.assertFalse((self.home / ".cache").exists())


if __name__ == "__main__":
    unittest.main()
