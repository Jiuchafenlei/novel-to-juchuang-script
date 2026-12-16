import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import qa_pipeline
from validate_and_clean import clean_markdown
from test_v13 import fixture


class ResumeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.out = self.root / "draft.txt"
        self.source = self.root / "draft.txt.tmp"
        self.state = self.root / "state.json"
        self.out.write_bytes(b"existing")

    def submit(self, n, text, *, reject=False):
        self.source.write_text(text, encoding="utf8")
        args = ["qa_pipeline", "--start-ep", str(n), "--end-ep", str(n),
                "--input", str(self.source), "--output", str(self.out),
                "--save-tail", str(self.state)]
        before = {p.name: p.read_bytes() for p in self.root.iterdir()}
        with patch.object(sys, "argv", args), contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            if reject:
                with self.assertRaises(SystemExit) as error:
                    qa_pipeline.main()
                self.assertEqual(error.exception.code, 2)
                self.assertEqual({p.name: p.read_bytes() for p in self.root.iterdir()}, before)
            else:
                qa_pipeline.main()
                self.assertEqual(self.source.read_bytes(), before[self.source.name])
                self.assertEqual(json.loads(self.state.read_text(encoding="utf8"))["last_episode_number"], n)

    def test_malformed_state_never_publishes(self):
        for raw in ["{", "[]", '{"last_episode_number":"4"}', '{"last_episode_number":true}',
                    '{"last_episode_number":4,"active_outfits":null}',
                    '{"last_episode_number":4,"tail_outfits":{"甲方":1}}',
                    '{"last_episode_number":4,"outfit_catalog":{"甲方":[]}}']:
            with self.subTest(raw=raw):
                self.state.write_text(raw, encoding="utf8")
                self.submit(5, fixture(5), reject=True)

    def test_legacy_outfit_and_real_change(self):
        self.state.write_text(json.dumps(dict(last_episode_number=4,
                                             active_outfits={"甲方":"造型A-黑色衬衫，微湿"})), encoding="utf8")
        self.submit(5, fixture(5).replace("黑色衬衫", "白色衬衫"), reject=True)
        self.submit(5, fixture(5).replace("庭院", "庭院（紧接上集）"))
        next_ep = fixture(6).replace("造型A-黑色衬衫", "造型B-绿色毛衣")
        self.submit(6, next_ep.replace("庭院", "庭院（紧接上集）"), reject=True)
        self.submit(6, next_ep)
        self.submit(7, fixture(7).replace("黑色衬衫", "白色衬衫"), reject=True)
        self.submit(7, fixture(7))

    def test_invalid_new_batch_number(self):
        self.submit(1, fixture("零"), reject=True)
        self.submit(1, fixture("１"))
        self.submit(2, fixture("一").replace("第一集", "第一集：第2集预告"), reject=True)

    def test_active_actor_not_in_final_scene(self):
        self.submit(1, fixture(1))
        self.submit(2, fixture(2).replace("甲方", "乙方"))
        self.submit(3, fixture(3).replace("庭院", "庭院（紧接上集）")
                    .replace("造型A-黑色衬衫", "造型B-绿色毛衣"))

    def test_missing_outfit_cannot_erase_continuity(self):
        self.submit(1, fixture(1))
        second = fixture(2).replace("庭院", "庭院（紧接上集）")
        for missing in ("", "（，微湿）"):
            with self.subTest(missing=missing):
                self.submit(2, second.replace("（造型A-黑色衬衫）", missing), reject=True)
        self.submit(2, second)
        self.submit(3, fixture(3).replace("庭院", "庭院（紧接上集）")
                    .replace("造型A-黑色衬衫", "造型B-绿色毛衣"), reject=True)

    def test_preserve_literal_stars_in_export(self):
        for n, value in enumerate(("5*6=30", "138****1234", "2*3*4=24"), 1):
            self.submit(n, fixture(n).replace("今天你赶车", value, 1))
            self.assertIn(f"甲方：{value}，", self.out.read_text(encoding="utf8"))

    def test_markdown_and_masking_together(self):
        raw = "**第1集**\n甲方：**今天你赶车**，*快走*！\n△ 近景：**5*6=30**，138****1234，139**5678。"
        expected = "第1集\n甲方：今天你赶车，快走！\n△ 近景：5*6=30，138****1234，139**5678。\n"
        self.assertEqual(clean_markdown(raw), expected)
        self.assertEqual(clean_markdown(expected), expected)
        for snippet in ("A*B*C", "5 * 6", "2**3", "138**1234 和 139**5678", "****", "*123#"):
            self.assertEqual(clean_markdown(snippet), snippet + "\n")


if __name__ == "__main__":
    unittest.main()
