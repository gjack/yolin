"""Checks on how code is prepared for a scene."""

import tempfile
import unittest
from pathlib import Path

from yolin import YolinError, code
from yolin.components import CodeProps

SAMPLE = '"""Two\nlines."""\ndef add(a, b):\n\treturn a + 1\n'


class CodeTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.project = Path(folder.name).resolve()
        (self.project / "inputs").mkdir()
        (self.project / "inputs" / "add.py").write_text(SAMPLE)

    def prepare(self, **props):
        return code.prepare(self.project, CodeProps.model_validate(props).model_dump())

    def text(self, prepared):
        return ["".join(part for _, part in line) for line in prepared["lines"]]

    def test_file_is_read_and_colored(self):
        prepared = self.prepare(file="inputs/add.py")
        self.assertEqual(prepared["title"], "add.py")
        self.assertEqual(self.text(prepared), ['"""Two', 'lines."""', "def add(a, b):", "    return a + 1"])
        self.assertIn(["keyword", "def"], prepared["lines"][2])
        self.assertIn(["function", "add"], prepared["lines"][2])
        self.assertIn(["number", "1"], prepared["lines"][3])

    def test_part_of_a_file_keeps_its_numbers_and_colors(self):
        prepared = self.prepare(file="inputs/add.py", lines="2-4", steps=[{"lines": "3"}])
        self.assertEqual(prepared["first"], 2)
        self.assertEqual(prepared["lines"][0], [["string", 'lines."""']])
        self.assertEqual((prepared["steps"][0]["from"], prepared["steps"][0]["to"]), (1, 1))

    def test_unknown_files_are_plain_text(self):
        self.assertEqual(self.prepare(code="a < b", title="notes.zzz")["lines"], [[["", "a < b"]]])

    def test_mistakes_are_explained(self):
        for reason, props in {
            "inside the project's inputs": {"file": "../secret.txt"},
            "Can't find": {"file": "inputs/missing.py"},
            "has 4 lines": {"file": "inputs/add.py", "lines": "2-9"},
            "shows 1-2": {"file": "inputs/add.py", "lines": "1-2", "steps": [{"lines": "4"}]},
            "has 101 characters": {"code": "x" * 101},
            "Don't know the language": {"code": "x", "language": "klingon"},
            "no code": {"code": "\n"},
        }.items():
            with self.subTest(reason), self.assertRaisesRegex(YolinError, reason):
                self.prepare(**props)
        for reason, props in {
            "either code or file": {},
            "isn't a line or a range": {"code": "x", "steps": [{"lines": "9-4"}]},
        }.items():
            with self.subTest(reason), self.assertRaisesRegex(ValueError, reason):
                self.prepare(**props)


if __name__ == "__main__":
    unittest.main()
