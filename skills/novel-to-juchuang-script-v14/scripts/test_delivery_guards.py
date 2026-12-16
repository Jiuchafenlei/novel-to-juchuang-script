import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import fidelity
import qa_pipeline as qa
from test_v13 import fixture


class DeliveryGuards(unittest.TestCase):
    def check_draft(self, text, expected, anchor="木箱", pattern="赶车"):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            draft, out, state = (root / name for name in ("draft.txt", "out.txt", "state.json"))
            source, plan, project = (root / name for name in ("source.txt", "plan.txt", "project.json"))
            quote = "院门口，甲方拎着木箱"
            source.write_text("第1章\n" + quote, encoding="utf8")
            plan.write_text("搬木箱，赶车送信。", encoding="utf8")
            row = dict(episode=1, chapter=1, allowed=[1], quote=quote, script_anchor=anchor,
                       seconds=79, change="保留", beat="搬木箱", ending="询问", knowledge="尚不知")
            rule = dict(start=1, end=1, required=True, pattern=pattern, reason="对白线索")
            spec = dict(source=source.name, source_sha256=fidelity.digest(source),
                        plan=plan.name, plan_sha256=fidelity.digest(plan), total=1, seconds=79,
                        episodes=[row], rules=[rule])
            project.write_text(json.dumps(spec), encoding="utf8")
            draft.write_text(text, encoding="utf-8-sig")
            out.write_bytes(b"last good")
            state.write_bytes(b'{"last_episode_number": 0}')
            before = out.read_bytes(), state.read_bytes()
            for readonly in (True, False):
                mode = ["--check-only"] if readonly else ["--output", str(out), "--save-tail", str(state)]
                argv = ["qa_pipeline", "--input", str(draft), "--project", str(project), *mode]
                log = io.StringIO()
                with self.subTest(readonly=readonly), patch.object(sys, "argv", argv), \
                        contextlib.redirect_stdout(log), contextlib.redirect_stderr(log):
                    code = 0
                    try:
                        qa.main()
                    except SystemExit as exc:
                        code = exc.code
                    self.assertEqual(code, expected, log.getvalue())
                    if readonly or expected:
                        self.assertEqual((out.read_bytes(), state.read_bytes()), before)
                    else:
                        self.assertEqual(out.read_text(encoding="utf8").strip(), text.strip())
                        self.assertEqual(json.loads(state.read_text(encoding="utf8"))["last_episode_number"], 1)

    def test_internal_note_before_episode(self):
        self.check_draft("内部备注：下一版再改。\n" + fixture(1), 2)

    def test_title_only_anchor(self):
        self.check_draft(fixture(1).replace("第1集", "第1集 送信"), 2, anchor="送信")

    def test_title_only_required_rule(self):
        self.check_draft(fixture(1).replace("第1集", "第1集 送信"), 2, pattern="送信")

    def test_bom_blank_lines_and_body_match(self):
        self.check_draft("\n \t\n" + fixture(1).replace("第1集", "第1集 送信"), 0)


if __name__ == "__main__":
    unittest.main()
