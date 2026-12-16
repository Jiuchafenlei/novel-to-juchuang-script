"""Regression tests for restoring old and new checkpoint archives."""
import contextlib
import hashlib
import io
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import memory_checkpoint as checkpoint


class RestoreTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.archive = self.root / "checkpoint.zip"
        self.work = self.root / "work"
        self.work.mkdir()
        self.target = self.root / "restored"
        self.state = self.work / "state.json"
        self.state.write_bytes(b'{"last_episode_number":4,"next_chunk_index":2}')

    def cli(self, *args, reject=False):
        log = io.StringIO()
        with patch.object(sys, "argv", ["memory_checkpoint", *map(str, args)]), \
                contextlib.redirect_stdout(log), contextlib.redirect_stderr(log):
            if reject:
                with self.assertRaises(SystemExit) as exc:
                    checkpoint.main()
                self.assertEqual(exc.exception.code, 1, log.getvalue())
            else:
                checkpoint.main()
        self.assertFalse(list(self.root.glob(".xy-restore-*")))
        return log.getvalue()

    def pack(self, *args):
        self.cli("pack", "--work-dir", self.work, "--out", self.archive, *args)

    def restore(self, target, reject=False):
        return self.cli("unpack", "--zip", self.archive, "--work-dir", target, reject=reject)

    def test_pack_cannot_overwrite_ledgers_or_old_archives(self):
        self.pack()
        for target in (self.state, self.archive):
            with self.subTest(target=target):
                before = target.read_bytes()
                log = self.cli("pack", "--work-dir", self.work, "--out", target, reject=True)
                self.assertIn("新文件名", log)
                self.assertEqual(target.read_bytes(), before)

    def test_episode_four_cannot_replace_episode_eight_or_any_progress(self):
        self.pack()
        for episode in (8, 4, 1):
            with self.subTest(episode=episode):
                self.state.write_bytes(json.dumps({"last_episode_number": episode}).encode())
                before = self.state.read_bytes()
                self.assertIn("空目录", self.restore(self.work, reject=True))
                self.assertEqual(self.state.read_bytes(), before)
        self.target.mkdir()
        (self.target / "draft.txt").write_bytes(b"draft")
        self.restore(self.target, reject=True)
        self.assertEqual(list(self.target.iterdir()), [self.target / "draft.txt"])
        self.assertEqual((self.target / "draft.txt").read_bytes(), b"draft")
        self.restore(self.state, reject=True)

    def test_locked_archive_restores_only_matching_project_and_pending_chunks(self):
        project = b'{"source":"source.txt","plan":"plan.txt"}\r\n'
        lock = hashlib.sha256(project).hexdigest()
        self.state.write_bytes(json.dumps(dict(last_episode_number=4, next_chunk_index=2,
                                               project_lock=lock)).encode())
        (self.work / "project.json").write_bytes(project)
        (self.work / "chunks").mkdir()
        for name in ("source.txt", "plan.txt", "chunks/chunk_001.txt", "chunks/chunk_002.txt",
                     "chunks/chunk_notes.txt"):
            (self.work / name).write_bytes(b"text")
        self.pack()
        with zipfile.ZipFile(self.archive) as zf:
            self.assertEqual(set(zf.namelist()), {"project.json", "state.json", "chunks/chunk_002.txt"})
        self.restore(self.target)
        for name in ("state.json", "project.json", "chunks/chunk_002.txt"):
            self.assertEqual((self.target / name).read_bytes(), (self.work / name).read_bytes())

        (self.work / "project.json").write_bytes(b"{}")
        self.archive = self.root / "legacy.zip"
        self.pack("--no-chunks")
        legacy = self.root / "empty"
        legacy.mkdir()
        self.assertIn("--project", self.restore(legacy))
        self.assertEqual(list(legacy.iterdir()), [legacy / "state.json"])
        self.assertEqual((legacy / "state.json").read_bytes(), self.state.read_bytes())

    def test_legacy_pack_with_four_ledgers(self):
        with zipfile.ZipFile(self.archive, "w") as zf:
            for name in ("asset_bible.json", "story_memory.json", "manifest.json"):
                zf.writestr(name, "{}")
            zf.writestr("state.json", self.state.read_bytes())
        self.target.mkdir()
        self.restore(self.target)
        self.assertEqual({p.name for p in self.target.iterdir()}, set(checkpoint.STATE_FILES))
        self.assertEqual((self.target / "state.json").read_bytes(), self.state.read_bytes())

    def test_invalid_archives_publish_nothing(self):
        state = ("state.json", self.state.read_bytes())
        for entries in [
            [("asset_bible.json", "{}")], [state, ("../escape.txt", "bad")],
            [state, ("C:\\escape.txt", "bad")], [state, ("STATE.JSON", "{}")],
            [state, ("story_memory.json", "{")], [state, ("project.json", "{}")],
            [("state.json", "[]")], [("state.json", '{"last_episode_number":true}')],
        ]:
            with self.subTest(entries=entries):
                with zipfile.ZipFile(self.archive, "w") as zf:
                    for name, data in entries:
                        zf.writestr(name, data)
                self.restore(self.target, reject=True)
                self.assertFalse(self.target.exists())
                self.assertFalse((self.root / "escape.txt").exists())
        with zipfile.ZipFile(self.archive, "w") as zf:
            zf.writestr(*state)
            with self.assertWarns(UserWarning):
                zf.writestr(*state)
        self.assertIn("重复", self.restore(self.target, reject=True))
        self.assertFalse(self.target.exists())

    def test_corrupt_last_entry_and_failed_publish_leave_empty_directory(self):
        self.target.mkdir()
        with zipfile.ZipFile(self.archive, "w") as zf:
            zf.writestr("state.json", self.state.read_bytes())
            zf.writestr("chunks/chunk_001.txt", b"good")
        self.archive.write_bytes(self.archive.read_bytes().replace(b"good", b"oops"))
        self.assertIn("CRC", self.restore(self.target, reject=True))
        self.assertEqual(list(self.target.iterdir()), [])
        self.archive = self.root / "valid.zip"
        self.pack()
        with patch.object(Path, "rename", side_effect=OSError("cannot publish")):
            self.assertIn("cannot publish", self.restore(self.target, reject=True))
        self.assertEqual(list(self.target.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
