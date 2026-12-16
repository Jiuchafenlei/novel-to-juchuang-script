import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import deep_audit as da
import fidelity
import qa_pipeline as qa
import validate_and_clean as vc


def fixture(n):
    lines = [f"第{n}集","本集人物：甲方","本集核心道具：木箱",
             "场次1","场景：日/外 庭院","人物：甲方（造型A-黑色衬衫）"]
    for _ in range(13):
        lines.extend(["△ 近景：院门口，甲方拎着木箱。", "甲方：今天你赶车，我再走一趟，好不好？"])
    return "\n".join(lines)


class GateTests(unittest.TestCase):
    def test_numbers(self):
        def check(start, end, total, nums):
            return da.audit_script("\n".join(map(fixture, nums)), start_ep=start, end_ep=end, total=total)["p0_blocking_and_structure"]
        self.assertFalse(check(5,8,72,[5,6,7,8]))
        for nums in ([5,6,8], [5,6,6,8], [4,5,6,7], [5,6,7]):
            self.assertTrue(check(5,8,72,nums))
        self.assertTrue(check(1,None,3,[1,2]))

    def test_trace(self):
        r = dict(episode=1,chapter=9,quote="院子里有一只木箱",allowed=[9],seconds=85,
                 change="合并",beat="搬木箱",ending="询问",knowledge="尚不知",script_anchor="木箱")
        spec=dict(episodes=[r],rules=[],tolerance=3)
        def errors():
            return fidelity.check(spec,{9:r["quote"]},vc.split_episodes(fixture(1)),[dict(estimated_sec=85)])["errors"]
        self.assertFalse(errors())
        r["chapter"]=7
        self.assertTrue(errors())
        r["chapter"]=9
        r["timing"]=[dict(shot=1,seconds=8,overlap=1,reason="长停顿")]
        self.assertTrue(errors())
        r["timing"]=[]
        spec["rules"]=[dict(start=1,end=2,required=False,pattern="木箱",reason="提前出现")]
        self.assertTrue(errors())

    def test_no_failed_commit(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, dst, state = (Path(tmp)/n for n in ("input.txt","output.txt","state.json"))
            state.write_text('{"last_episode_number": 4}', encoding="utf8")
            dst.write_text("last good")
            src.write_text(fixture(5),encoding="utf8")
            args = ["qa_pipeline","--input",str(src),"--output",str(dst),"--save-tail",str(state),
                    "--strict","--start-ep","5","--end-ep","5","--total","8"]
            with patch.object(sys,"argv",args), contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                with patch.object(da, "audit_script", return_value=da.audit_script(fixture(5))), self.assertRaises(SystemExit) as e:
                    qa.main()
                self.assertEqual(e.exception.code,2)
                self.assertEqual(dst.read_text(),"last good")
                self.assertEqual(json.loads(state.read_text())["last_episode_number"],4)
                qa.main()
                self.assertEqual(json.loads(state.read_text(encoding="utf8"))["last_episode_number"],5)
                with self.assertRaises(SystemExit):
                    qa.main()


if __name__ == "__main__":
    unittest.main()
