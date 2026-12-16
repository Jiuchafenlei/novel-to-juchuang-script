import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import qa_pipeline
from test_v13 import fixture


class ReviewTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.src = self.root / "input.txt"
        self.src.write_text(fixture(1), encoding="utf-8")

    def run_qa(self, *args):
        argv = ["qa_pipeline", "--input", str(self.src), *map(str, args)]
        with patch.object(sys, "argv", argv), contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            qa_pipeline.main()

    def assert_no_changes(self, before):
        self.assertEqual(list(self.root.iterdir()), [self.src])
        self.assertEqual(self.src.read_bytes(), before)

    def test_read_only_raw_text(self):
        before = self.src.read_bytes()
        with patch.object(qa_pipeline.vc, "clean_markdown", side_effect=AssertionError):
            self.run_qa("--check-only", "--total", 1)
        self.assert_no_changes(before)

    def test_read_only_rejects_writes(self):
        before = self.src.read_bytes()
        for flag in ("--output", "--json-out", "--save-tail"):
            with self.subTest(flag=flag), self.assertRaises(SystemExit) as err:
                self.run_qa("--check-only", flag, self.root / "forbidden")
            self.assertEqual(err.exception.code, 2)
        self.assert_no_changes(before)

    def test_missing_checkpoint(self):
        self.src.write_text(fixture(5), encoding="utf-8")
        before = self.src.read_bytes()
        with self.assertRaises(SystemExit) as err:
            self.run_qa("--start-ep", 5, "--end-ep", 5, "--total", 9,
                        "--save-tail", self.root / "state.json", "--output", self.root / "out.txt")
        self.assertEqual(err.exception.code, 2)
        self.assert_no_changes(before)
        self.run_qa("--check-only", "--start-ep", 5, "--end-ep", 5, "--total", 9)

    def test_no_episodes(self):
        self.src.write_text("not a script", encoding="utf-8")
        with self.assertRaises(SystemExit) as err:
            self.run_qa("--check-only")
        self.assertEqual(err.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
