import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from shared_io import atomic_write_text, publish_pair


class SharedIOTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.out = self.base / "成稿.txt"
        self.state = self.base / "state.json"
        self.state.write_bytes(b'{"episode":4}')
        self.original = self.out.with_suffix(".txt.tmp")
        self.original.write_bytes(b"original input")

    def snapshot(self):
        return {p.name: p.read_bytes() for p in self.base.iterdir()}

    def test_single_does_not_claim_existing_tmp(self):
        before = self.snapshot()
        atomic_write_text(self.out, "第一行\n第二行")
        before[self.out.name] = ("第一行" + os.linesep + "第二行").encode()
        self.assertEqual(self.snapshot(), before)

    def test_publish_success(self):
        self.out.write_bytes(b"old")
        prior = self.snapshot()
        publish_pair(self.out, "new", self.state, '{"episode":5}')
        prior.update({self.out.name: b"new", self.state.name: b'{"episode":5}'})
        self.assertEqual(self.snapshot(), prior)

    def test_invalid_destination(self):
        before = self.snapshot()
        with self.assertRaises(ValueError):
            publish_pair(self.state, "new", self.state, "invalid")
        self.assertEqual(self.snapshot(), before)

    def test_staging_error(self):
        before = self.snapshot()
        with self.assertRaises(UnicodeEncodeError):
            publish_pair(self.out, "new", self.state, "\ud800")
        self.assertEqual(self.snapshot(), before)

    def test_replace_error_restores_bytes_or_removes_new_draft(self):
        replace = Path.replace
        for existing in (False, True):
            if existing:
                self.out.write_bytes(b"\xef\xbb\xbfold\nbody\r\n")
            before = self.snapshot()
            for fail_at in (self.out, self.state):
                def fail(src, dst):
                    if dst == fail_at:
                        raise PermissionError("busy")
                    return replace(src, dst)

                with self.subTest(existing=existing, target=fail_at), patch.object(Path, "replace", fail):
                    with self.assertRaises(PermissionError):
                        publish_pair(self.out, "new", self.state, "{}")
                    self.assertEqual(self.snapshot(), before)

    def test_rollback_error_leaves_recoverable_original(self):
        self.out.write_bytes(b"old")
        replace = Path.replace

        def fail(src, dst):
            if dst == self.state or src.read_bytes() == b"old":
                raise PermissionError("busy")
            return replace(src, dst)

        with patch.object(Path, "replace", fail), self.assertRaises(OSError) as error:
            publish_pair(self.out, "new", self.state, "{}")
        backup, = self.base.glob(".xy-*")
        self.assertIn(str(backup), str(error.exception))
        self.assertEqual(backup.read_bytes(), b"old")
        self.assertEqual(self.state.read_bytes(), b'{"episode":4}')


if __name__ == "__main__":
    unittest.main()
