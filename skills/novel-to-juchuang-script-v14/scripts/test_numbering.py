import unittest

import deep_audit as da
import validate_and_clean as vc
from test_v13 import fixture


def script(*headers):
    return "\n".join(fixture(1).replace("第1集", h) for h in headers)


class EpisodeNumberTests(unittest.TestCase):
    def test_valid_numbers_and_subtitles(self):
        text = "\ufeff" + script("第 ０９ 集", "第十集：接第9集", "第十一集" + "长标题" * 12)
        self.assertEqual([ep["ep_num"] for ep in vc.split_episodes(text)], [9, 10, 11])
        self.assertEqual([ep[0] for ep in da.split_episodes(text)], [9, 10, 11])
        self.assertFalse(da.audit_script(text, start_ep=9, total=11)["p0_blocking_and_structure"])
        for header, num in (("第一百零二集", 102), ("第两百二十一集", 221),
                            ("第〇三集", 3), ("第一万零三集", 10003)):
            self.assertEqual(vc.split_episodes(header)[0]["ep_num"], num)

    def assert_blocked(self, text, total):
        self.assertFalse(vc.validate_script(text)[0]["passed"])
        self.assertTrue(da.audit_script(text, total=total)["p0_blocking_and_structure"])

    def test_invalid_numbers_never_guessed(self):
        self.assert_blocked(script("第零集", "第零集", "第零集"), 3)
        for bad in ("零", "0", "十十", "三1", "一 2", "9" * 5000):
            with self.subTest(number=bad[:20]):
                self.assert_blocked(script(f"第{bad}集", "第1集"), 1)

    def test_duplicate_headers_cannot_be_hidden(self):
        for duplicate in ("第１集", "第一集：" + "标题" * 20):
            self.assert_blocked(script(duplicate, "第1集"), 1)
        self.assert_blocked(script("第一集", "第一集：第2集预告"), 2)


if __name__ == "__main__":
    unittest.main()
