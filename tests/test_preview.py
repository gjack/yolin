"""Checks on opening the preview from the command line."""

import contextlib
import io
import socket
import sys
import unittest
from unittest import mock

from yolin import ROOT, cli
from yolin.server import Server


class PreviewTest(unittest.TestCase):
    def run_preview(self, *words):
        out = io.StringIO()
        with (mock.patch.object(sys, "argv", ["yolin", "preview", str(ROOT / "examples" / "quick-tip"), *words]), contextlib.redirect_stdout(out),
              mock.patch.object(Server, "watch"), mock.patch.object(cli.webbrowser, "open", return_value=True) as opened):
            cli.main()
        return out.getvalue().split()[1], opened

    def test_it_finds_a_free_port_and_opens_when_asked(self):
        first, opened = self.run_preview()  # its server is still there, like another preview
        opened.assert_not_called()
        second, opened = self.run_preview("--open")
        self.assertNotEqual(first, second)
        opened.assert_called_once_with(second)

    def test_a_port_that_was_asked_for_has_to_be_free(self):
        with socket.create_server(("127.0.0.1", 0)) as taken:
            with self.assertRaisesRegex(SystemExit, "in use"):
                self.run_preview("--port", str(taken.getsockname()[1]))


if __name__ == "__main__":
    unittest.main()
