import codecs
import contextlib
import io
import unittest
from pathlib import Path
from unittest.mock import patch

import check_revision


SCRIPT = "前言\r\n第1集\r\n甲：来。\r\n第2集\n乙：好。\n第3集\n丙：嗯。\n".encode()


class RevisionTests(unittest.TestCase):
    def check(self, after, allow="2", before=SCRIPT):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            with patch.object(Path, "read_bytes", side_effect=[before, after]):
                check_revision.main(["--before", "a", "--after", "b", "--allow", allow])
        return out.getvalue()

    def reject(self, *args):
        with self.assertRaises(SystemExit) as error:
            self.check(*args)
        self.assertEqual(error.exception.code, 2)

    def test_approved(self):
        after = SCRIPT.replace("好".encode(), "好啊".encode())
        self.assertIn("+乙：好啊", self.check(after))
        self.check(after, "1,2-3")
        self.check(SCRIPT)
        self.check(codecs.BOM_UTF8 + after, before=codecs.BOM_UTF8 + SCRIPT)

    def test_outside(self):
        self.reject(SCRIPT.replace(b"\r\n", b"\n"))
        self.reject(SCRIPT.rstrip())
        self.reject(SCRIPT.replace("甲".encode(), "乙".encode()))
        self.reject(codecs.BOM_UTF8 + SCRIPT, "1-3")
        self.reject(b"new\n" + SCRIPT, "1-3")

    def test_mixed_headers_are_always_boundaries(self):
        for title in ("第〇二集", "第零二集", "第二集：第1集之后", "第２集", "第 02 集"):
            with self.subTest(title=title):
                original = SCRIPT.replace("第2集".encode(), title.encode())
                edited = original.replace("好。".encode(), "好啊。".encode())
                self.reject(edited, "1", original)
                self.assertIn("变动集号： 2", self.check(edited, "2", original))

    def test_allow(self):
        for spec in ("", "0", "2,", "-2", "3-1", "1-4", "2,2", "2-3,3", "1-999999999"):
            with self.subTest(spec=spec):
                self.reject(SCRIPT, spec)

    def test_invalid(self):
        for after in (b"", b"oops", b"\xff", OSError("missing"),
                      SCRIPT.replace(b"2", b"1"), SCRIPT.replace(b"2", b"4"),
                      SCRIPT.replace(b"2", "二".encode()),
                      SCRIPT.replace("乙：好。".encode(), b""),
                      SCRIPT.split("第3集".encode())[0],
                      SCRIPT + "第4集\n完".encode()):
            with self.subTest(after=after):
                self.reject(after)


if __name__ == "__main__":
    unittest.main()
