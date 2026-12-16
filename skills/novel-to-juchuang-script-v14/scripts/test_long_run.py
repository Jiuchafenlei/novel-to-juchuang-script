"""Exercise 20 consecutive batch submissions and a full read-only review."""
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


class LongRunTests(unittest.TestCase):
    def run_cli(self, *args):
        log = io.StringIO()
        argv = ["qa_pipeline", "--strict-assets", "--total", "80", *map(str, args)]
        with patch.object(sys, "argv", argv), contextlib.redirect_stdout(log), \
                contextlib.redirect_stderr(log):
            try:
                qa.main()
            except SystemExit as exc:
                return exc.code, log.getvalue()
        return 0, log.getvalue()

    def test_locked_batches_and_merged_review(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        source, plan, project = (root / name for name in ("source.txt", "plan.txt", "project.json"))
        quote = "院门口，甲方拎着木箱"
        source.write_text("".join(f"第{n}章\n{quote}。\n" for n in range(1, 81)), encoding="utf8")
        plan.write_text("每章对应一集，共八十集。", encoding="utf8")
        spec = dict(source=source.name, source_sha256=fidelity.digest(source),
                    plan=plan.name, plan_sha256=fidelity.digest(plan), total=80, seconds=80 * 79,
                    episodes=[dict(episode=n, chapter=n, allowed=[n], quote=quote,
                                   script_anchor="木箱", seconds=79, change="保留", beat="搬木箱",
                                   ending="询问", knowledge="尚不知") for n in range(1, 81)])
        project.write_text(json.dumps(spec), encoding="utf8")
        lock = fidelity.digest(project)
        state, draft = root / "state.json", root / "batch.txt"
        approved = []
        for start in range(1, 81, 4):
            end = start + 3
            batch = "\n".join(fixture(n) for n in range(start, end + 1))
            args = ["--input", draft, "--start-ep", start, "--end-ep", end]
            if start == 5:
                # Change the entire incoming batch so only the prior checkpoint reveals the conflict.
                for case in ("missing_project", "changed_outfit"):
                    with self.subTest(case=case):
                        bad_state, old_output = root / "test-state.json", root / "test-output.txt"
                        bad_state.write_bytes(state.read_bytes())
                        old_output.write_bytes(approved[-1].read_bytes())
                        bad_args = [*args, "--save-tail", bad_state, "--output", old_output]
                        if case == "changed_outfit":
                            bad_args.extend(["--project", project])
                            draft.write_text(batch.replace("黑色衬衫", "绿色毛衣"), encoding="utf8")
                        else:
                            draft.write_text(batch, encoding="utf8")
                        code, log = self.run_cli(*bad_args)
                        self.assertEqual(code, 2, log)
                        self.assertEqual(bad_state.read_bytes(), state.read_bytes())
                        self.assertEqual(old_output.read_bytes(), approved[-1].read_bytes())

            draft.write_text(batch, encoding="utf8")
            out = root / f"approved-{start}-{end}.txt"
            code, log = self.run_cli(*args, "--output", out, "--save-tail", state, "--project", project)
            self.assertEqual(code, 0, log)
            saved = json.loads(state.read_text(encoding="utf8"))
            self.assertEqual(saved["last_episode_number"], end)
            self.assertEqual(saved["project_lock"], lock)
            self.assertEqual(out.read_text(encoding="utf8").strip(), batch)
            approved.append(out)

        merged = root / "merged.txt"
        merged.write_text("\n".join(p.read_text(encoding="utf8") for p in approved), encoding="utf8")
        before = {p.name: fidelity.digest(p) for p in root.iterdir()}
        code, log = self.run_cli("--input", merged, "--check-only", "--project", project)
        self.assertEqual(code, 0, log)
        self.assertEqual({p.name: fidelity.digest(p) for p in root.iterdir()}, before)


if __name__ == "__main__":
    unittest.main()
