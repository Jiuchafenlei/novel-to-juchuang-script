"""Offline regression tests for the asset-to-storyboard handoff."""
import copy
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import assets


def sample(path, size, color):
    im = Image.new("RGB", size, (color, 100, 180))
    ImageDraw.Draw(im).rectangle((20, 20, size[0]-20, size[1]-20), outline="white", width=4)
    im.save(path)


def run(*args):
    output = io.StringIO()
    with patch.object(sys, "argv", ["assets.py", *map(str, args)]), redirect_stdout(output):
        assets.main()
    return json.loads(output.getvalue())


class Workflow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        root = cls.root = Path(tmp.name)
        cls.source = root / "定稿.txt"
        cls.source.write_text("""第1集
本集人物：林秋
本集核心道具：收据
场次1
场景：日/内 花店
人物：林秋（校服）
△ 林秋拿起收据。
场次2
场景：日/内 花店
人物：林秋（风衣）
△ 林秋放下收据。
林秋：这是我的。""", encoding="utf-8")
        run("scan", cls.source, "--out", root/"提取.json")
        table = assets.load(root/"提取.json")
        table["visualStyle"] = "手绘水彩"
        cls.roles = []
        for i, (code, item) in enumerate(table["assets"].items()):
            if item["kind"] == "role":
                cls.roles.append(code)
            size = (768, 1024) if item["kind"] == "role" else (1280, 720)
            item.update(file=code + ".png", referenceFile=code + ".ref.png")
            sample(root/item["file"], size, i*30)
            sample(root/item["referenceFile"], size, 150+i*30)
        (root/"候选.json").write_text(assets.dump(table), encoding="utf-8")
        run("review", root/"候选.json", "--checked", *table["assets"], "--out", root/"已审.json")
        cls.original = assets.load(root/"已审.json")

    def setUp(self):
        self.sheet = copy.deepcopy(self.original)
        self.first, self.second = self.roles
        scenes = []
        for i in (1, 2):
            shot = dict(id=f"P{i}", sec=4, size="中景", angle="平视", move="固定",
                        start="收据", end="收据", action="林秋拿着收据", sfx="脚步",
                        people=["林秋"], props=["收据"], cue=[i*4+3], lines=[12] if i == 2 else [])
            scenes.append(dict(ep=1, scene=i, stage="店内", light="日光", shots=[shot]))
        self.design = dict(title="花店", style="手绘水彩", ratio="9:16", max_seconds=10,
                           source_sha256=self.sheet["source_sha256"], scenes=scenes)
        self.shot = scenes[0]["shots"][0]
        self.out = self.root / (self._testMethodName + ".json")

    def pack(self, *flags):
        sheet, design = self.root/"sheet.json", self.root/"design.json"
        sheet.write_text(assets.dump(self.sheet), encoding="utf-8")
        design.write_text(assets.dump(self.design), encoding="utf-8")
        run("pack", self.source, sheet, design, *flags, "--out", self.out)
        return assets.load(self.out)

    def blocked(self, error, *flags):
        with self.assertRaisesRegex(ValueError, error):
            self.pack(*flags)
        self.assertFalse(self.out.exists())

    def test_only_clean_images_go_to_video(self):
        data = self.pack()
        self.assertEqual(len(data["nodes"]), 2)
        for code, card in zip(self.roles, data["nodes"]):
            self.assertEqual(card["bindings"]["林秋"], "{{" + code + "}}")
            self.assertTrue(all(ref.endswith(".ref.png") for ref in card["options"]["ref"]))
            self.assertEqual(len(card["options"]["ref"]), 3)
        self.assertIn("这是我的。", data["nodes"][1]["options"]["prompt"])

    def test_remapped_costume(self):
        self.sheet["scenes"]["E01C02"]["refs"]["林秋"] = self.first
        self.blocked("造型不符", "--cards", "E01/S02")

    def test_original_only_delivery(self):
        sample(self.root/"小图.png", (64, 64), 30)
        for code, item in self.sheet["assets"].items():
            item.pop("review")
            item.update(file="小图.png" if code != self.second else "", referenceFile="", styleVerified=False)
        src = self.root/"未审.json"
        src.write_text(assets.dump(self.sheet), encoding="utf-8")
        dest = self.root/"原图待审"
        run("deliver", src, "--out", dest)
        for name in ("人物", "场景", "道具"):
            image, = (dest/name).glob("*.png")
            self.assertEqual(image.read_bytes(), (self.root/"小图.png").read_bytes())
        self.assertIn("缺图", (dest/"待审清单.txt").read_text("utf-8-sig"))
        with self.assertRaises(FileExistsError):
            run("deliver", src, "--out", dest)

    def test_scene_prop_identity(self):
        refs = self.sheet["scenes"]["E01C01"]["refs"]
        for label, wrong, error in (("日/内 花店", "夜/内 花店", "场景或日夜不符"),
                                    ("收据", "信", "道具不符")):
            code = refs[label]
            backup = self.sheet["assets"][code]["name"]
            self.sheet["assets"][code]["name"] = wrong
            self.blocked(error)
            self.sheet["assets"][code]["name"] = backup

    def test_pronoun_uses_locked_action(self):
        self.shot.update(people=[], action="她看向收据")
        self.blocked("代词镜头")

    def test_compressed_copy(self):
        items = self.sheet["assets"]
        with Image.open(self.root/items[self.first]["referenceFile"]) as im:
            im.save(self.root/"重复.jpg", quality=90)
        items[self.second]["referenceFile"] = "重复.jpg"
        sheet = self.root/"转码.json"
        sheet.write_text(assets.dump(self.sheet), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "疑似重复"):
            run("review", sheet, "--checked", self.second, "--out", self.out)

    def test_single_character_and_explicit_selection(self):
        bind = assets.asset_binder({"信": "{{P1}}"}, [])
        self.assertEqual(bind("自信地收起信，低头看微信。"), "自信地收起{{P1}}，低头看微信。")
        self.assertEqual(bind("从【素材：信】中读到“信”。"), "从{{P1}}中读到“信”。")
        self.assertEqual(assets.mentions(["信"], "林秋自信地看手机。"), set())

    def test_offscreen_within_same_card(self):
        other = dict(self.shot, id="P1b", cue=[], action="林秋走到柜台。")
        self.design["scenes"][0]["shots"].append(other)
        self.shot.update(people=[], action="林秋在画外说话，只拍收据", notVisible={"林秋": "仅声音"})
        out = self.pack("--cards", "E01/S01")["nodes"][0]["options"]["prompt"]
        self.assertIn("林秋在画外说话", out)
        self.assertIn("{{" + self.first + "}}走到柜台", out)

    def test_duplicate_even_in_partial_review(self):
        items = self.sheet["assets"]
        items[self.second]["referenceFile"] = items[self.first]["referenceFile"]
        sheet = self.root/"重复.json"
        sheet.write_text(assets.dump(self.sheet), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "重复用图"):
            run("review", sheet, "--checked", self.second, "--out", self.out)
        self.assertFalse(self.out.exists())

    def test_omit_character(self):
        self.shot["people"] = []
        self.blocked("缺出镜绑定：林秋")

    def test_multiple_looks_in_one_scene(self):
        refs = self.sheet["scenes"]["E01C01"]
        shot = dict(self.shot, cast="林秋（校服）、林秋（风衣）", place="日/内 花店", literals=[])
        with self.assertRaisesRegex(ValueError, "同场多造型"):
            assets.check_shot(shot, refs, self.sheet["assets"])
        name = "林秋（风衣）"
        shot.update(people=[name], action=name + "拿着收据")
        refs["refs"][name] = self.first
        with self.assertRaisesRegex(ValueError, "指定造型"):
            assets.check_shot(shot, refs, self.sheet["assets"])
        refs["refs"][name] = self.second
        assets.check_shot(shot, refs, self.sheet["assets"])

    def test_offscreen_reason(self):
        self.shot.update(people=[], action="收据特写，林秋在画外", notVisible={"林秋": "仅画外声"})
        data = self.pack("--cards", "E01/S01")
        self.assertEqual(len(data["nodes"][0]["options"]["ref"]), 2)

    def test_omit_prop(self):
        self.shot["props"] = []
        self.blocked("缺出镜绑定：收据")

    def test_literal_not_visible(self):
        self.shot.update(people=[], action="收据上写着“林秋”。")
        data = self.pack("--cards", "E01/S01")
        self.assertNotIn("林秋", data["nodes"][0]["bindings"])

    def test_style_and_look_changes(self):
        self.design["style"] = self.sheet["visualStyle"] = "三维动画"
        self.blocked("需重新审图")
        self.design["style"] = self.sheet["visualStyle"] = "手绘水彩"
        self.sheet["assets"][self.first]["anchors"] = "青色外套"
        self.blocked("需重新审图")

    def test_size_and_ratio(self):
        item = self.sheet["assets"][self.second]
        item["referenceFile"] = "bad.png"
        for size, error in [((64, 64), "短边不足"), ((1024, 1024), "比例不符")]:
            sample(self.root/"bad.png", size, 90)
            self.blocked(error)

    def test_missing_legacy_review_and_replacement(self):
        item = self.sheet["assets"][self.first]
        item["referenceFile"] = item["file"]
        self.blocked("设定板与纯净参考图相同")
        sample(self.root/"changed.png", (768, 1024), 19)
        item["referenceFile"] = "changed.png"
        self.blocked("哈希不匹配")
        del item["review"]
        self.blocked("缺双图验收")

    def test_crop_cell_and_reject_upscale(self):
        board, dest = self.root/"grid.png", self.root/"cell.png"
        sample(board, (3840, 2160), 1)
        r = run("crop", board, "--kind", "scene", "--cell", 5, "--out", dest)
        self.assertEqual(r["box"], [1280, 720, 2560, 1440])
        self.assertEqual(r["pixels"], [1280, 720])
        with self.assertRaises(FileExistsError):
            run("crop", board, "--kind", "scene", "--cell", 1, "--out", dest)
        with self.assertRaisesRegex(ValueError, "短边不足"):
            run("crop", board, "--kind", "scene", "--cell", 5, "--inset", 3, "--out", self.out.with_suffix(".png"))


if __name__ == "__main__":
    unittest.main()
