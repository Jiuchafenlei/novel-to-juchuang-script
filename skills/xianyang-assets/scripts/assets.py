"""Local asset inventory and per-card Jimeng references. Never calls a service."""
import argparse
import re
import shutil
import sys
from itertools import groupby
from pathlib import Path

from pictures import KINDS, check_unique, crop, inspect, project_file, verify_pair

storyboard = Path(__file__).resolve().parents[2] / "xianyang-storyboard" / "scripts"
if not (storyboard / "board.py").is_file():
    sys.exit("缺少同级 xianyang-storyboard/scripts/board.py；可按手册人工提取。")
sys.path.insert(0, str(storyboard))
from board import assemble, asset_binder, dump, load, prompt, read_source, require


def scene_id(item):
    return f"E{item['ep']:02}C{item['scene']:02}"


def split_names(text):
    depth = start = 0
    for i, char in enumerate(text):
        if char in "（(":
            depth += 1
        elif char in "）)":
            depth -= 1
        elif depth == 0 and char in "、,，;；":
            yield text[start:i].strip()
            start = i + 1
        require(depth >= 0, "清单括号不配对：" + text)
    require(depth == 0, "清单括号不配对：" + text)
    yield text[start:].strip()


def prop_headers(path):
    props = {}
    for row in path.read_text("utf-8-sig").splitlines():
        if match := re.fullmatch(r"第\s*(\d+)\s*集(?:\s+.*)?", row.strip()):
            ep = int(match[1])
        elif row.strip().startswith("本集核心道具："):
            props[ep] = [label for label in split_names(row.split("：", 1)[1])
                         if label not in ("", "无", "暂无", "无核心道具")]
    return props


def base_name(label):
    return re.split("[（(]", label, 1)[0].strip()


def mentions(names, text, literals=()):
    found = set()
    asset_binder({n: n for n in names}, literals, found=found)(text)
    return found


def scan(path, source, episodes):
    props = prop_headers(path)
    assets, scenes, ids = {}, {}, {}
    for sc in source["scenes"]:
        if episodes and sc["ep"] not in episodes:
            continue
        sid = scene_id(sc)
        refs, questions = {}, []

        def candidate(kind, label, name):
            if label in ("", "无", "暂无", "无核心道具"):
                return
            if (kind, label) not in ids:
                code = kind[0].upper() + f"{len(ids) + 1:03}"
                ids[kind, label] = code
                assets[code] = dict(kind=kind, name=label, anchors="", generationPrompt="",
                                    file="", referenceFile="", styleVerified=False)
            code = ids[kind, label]
            if name in refs and refs[name] != code:
                questions.append(f"{name} 名称冲突：{refs[name]} / {code}")
            else:
                refs[name] = code

        candidate("scene", sc["place"], sc["place"])
        for label in split_names(sc.get("cast", "")):
            name = re.split("[（(]", label, 1)[0].strip()
            if re.search(r"[（(](?:OS|VO|声音|画外|旁白|电话音)", label, re.I):
                questions.append("核画外声：" + label)
            else:
                candidate("role", label, name)
        labels = props.get(sc["ep"], [])
        seen = mentions(map(base_name, labels), "\n".join(e.get("cue", "") for e in sc["events"]))
        for label in labels:
            name = base_name(label)
            if name and name in seen:
                candidate("prop", label, name)
            elif name not in ("", "无", "暂无", "无核心道具"):
                questions.append("表头道具未在本场动作直写：" + label)
        for e in sc["events"]:
            if "speaker" in e and e["speaker"] not in refs:
                questions.append(f"L{e['line']} 核出镜或声源：{e['speaker']}（{e['direction']}）")
        scenes[sid] = dict(lines=[sc["events"][0]["line"], sc["events"][-1]["line"]],
                           refs=refs, continuity="", questions=questions)
    if episodes:
        require(set(episodes) <= {s["ep"] for s in source["scenes"]}, "指定集不在定稿中")
    return dict(source_sha256=source["source_sha256"], visualStyle="", assets=assets, scenes=scenes)


def checked_labels(asset, code):
    aliases = asset.get("sourceLabels", [])
    require(isinstance(aliases, list) and all(isinstance(x, str) and x.strip() for x in aliases),
            f"{code} sourceLabels 须为原稿称谓数组")
    return {asset["name"], *aliases}


def check_shot(shot, scene, assets, cues=None, props=()):
    """Use the locked scene heading independently of the editable asset mapping."""
    cast = {}
    for label in split_names(shot["cast"]):
        name = re.split("[（(]", label, 1)[0].strip()
        if name and name not in ("无", "暂无"):
            cast.setdefault(name, set()).add(label)
    known = set(cast) | set(map(base_name, props))
    known.update(name for name in scene["refs"] if name and name != shot["place"])
    visible = set(shot["people"] + shot["props"])
    excluded = shot.get("notVisible", {})
    require(isinstance(excluded, dict) and all(isinstance(reason, str) and reason.strip()
            for reason in excluded.values()) and not visible.intersection(excluded),
            shot["id"] + " notVisible 需写明未出镜理由，且不能与出镜清单冲突")

    accounted = visible | set(excluded)
    fields = [shot[key] for key in ("start", "action", "end")]
    for text in fields:
        absent = mentions(known, text, shot["literals"]) - accounted
        require(not absent, f"{shot['id']} 缺出镜绑定：" + "、".join(sorted(absent)))

    # Pronouns in the design must not erase a named participant in the original cue.
    pronouns = {"他", "她", "他们", "她们"}
    if cues is not None and mentions(pronouns, "\n".join(fields), shot["literals"]):
        original = "\n".join(cues[n] for n in shot["cue"])
        expected = mentions(known, original, shot["literals"])
        absent = expected - accounted - set(map(base_name, accounted))
        require(not absent, f"{shot['id']} 代词镜头与原动作不符，缺：" + "、".join(sorted(absent)))
        require(shot["people"] or set(excluded).intersection(set(cast) | pronouns),
                f"{shot['id']} 代词缺出镜人物，须核原稿或说明画外原因")

    for name in shot["people"]:
        code = scene["refs"].get(name)
        if code not in assets:
            continue  # Report missing IDs with the other asset classes below.
        asset = assets[code]
        declared = checked_labels(asset, code)
        base = re.split("[（(]", name, 1)[0].strip()
        if base != name:
            require(name in declared, f"{shot['id']} {code} 与指定造型 {name} 不符")
        if base in cast:
            expected = cast[base]
            if len(expected) > 1:
                require(name in expected, f"{shot['id']} {name} 同场多造型，须按原稿全名区分")
                expected = {name}
            if expected != {base}:
                require(bool(declared & expected), f"{shot['id']} {code} 造型不符，原稿：" +
                        "、".join(sorted(expected)))
        require(any(re.split("[（(]", label, 1)[0].strip() == base for label in declared),
                f"{shot['id']} {code} 人物与 {name} 不符")


def resolve_refs(group, sheet, root, images, cues, props):
    sid = scene_id(group[0])
    require(sid in sheet["scenes"], f"{sid} 未提取")
    scene = sheet["scenes"][sid]
    require(scene.get("questions") == [], f"{sid} 仍有未核项")
    mapping, refs = {}, []
    for shot in group:
        check_shot(shot, scene, sheet["assets"], cues, props)
        names = [("scene", shot["place"])]
        names.extend(("role", name) for name in shot["people"])
        names.extend(("prop", name) for name in shot["props"])
        for kind, name in names:
            code = scene["refs"].get(name)
            where = f"{sid} {shot['id']} {name}"
            require(code in sheet["assets"], where + " 缺对应资产")
            require(re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", code), where + " 编号不合法")
            asset = sheet["assets"][code]
            require(asset["kind"] == kind, where + " 类别不符")
            labels = checked_labels(asset, code)
            if kind == "scene":
                require(name in labels, where + " 场景或日夜不符：" + asset["name"])
            elif kind == "prop":
                expected = {p for p in props if base_name(p) == name}
                if expected and expected != {name}:
                    require(len(expected) == 1 and expected <= labels, where + " 须核对道具版本")
                require(name in labels or name in set(map(base_name, labels)),
                        where + " 道具不符：" + asset["name"])
            if name in mapping:
                continue
            if code not in images:
                images[code] = verify_pair(sheet, root, code)
            mapping[name] = "{{" + code + "}}"
            refs.append(f"{code}=file:{images[code]['file']}")
    return mapping, refs


def pack(args, source):
    sheet = load(args.sheet)
    require(source["source_sha256"] == sheet["source_sha256"], "资产表与定稿版本不符")
    reel = assemble(source, load(args.design), args.episodes)
    require(sheet["visualStyle"].strip() and sheet["visualStyle"] == reel["style"],
            "需统一资产表 visualStyle 与分镜 style")
    images, nodes = {}, []
    props = prop_headers(args.source)
    cues = {e["line"]: e["cue"] for sc in source["scenes"] for e in sc["events"] if "cue" in e}
    keys = set(args.cards or [])
    for episode in reel["episodes"]:
        for card, items in groupby(episode["shots"], lambda s: s["card"]):
            key = f"E{episode['ep']:02}/S{card:02}"
            if keys and key not in keys:
                continue
            group = list(items)
            mapping, refs = resolve_refs(group, sheet, args.sheet.resolve().parent, images,
                                         cues, props.get(episode["ep"], []))
            # The same character name may need a different Look in the next scene.
            one = dict(reel, episodes=[dict(episode, shots=group)])
            raw = prompt(one, "jimeng", mapping)
            header = f"## S{card:02}\n"
            require(header in raw, "分镜导出格式已变，请先核对")
            body = raw.split(header, 1)[1].strip()
            tokens = re.findall(r"\{\{[^{}\r\n]+\}\}", body)
            require(set(tokens) == set(mapping.values()) and
                    body.count("{{") == body.count("}}") == len(tokens), key + " 引用不符")
            body += "\n参考图只约束造型、空间和道具。只呈现连续单画面，不显示设定板、分格、图例或额外文字。"
            duration = episode["cards"][card - 1]["bill"]
            options = dict(type="video", key=key, ref=refs, prompt=body,
                           param=[f"ratio={reel['ratio']}", f"duration={duration}"])
            if args.model:
                options["model"] = args.model
            nodes.append(dict(options=options, bindings=mapping, shots=[s["id"] for s in group],
                              warnings=[issue for s in group for issue in s["issues"]]))
    require(not keys - {n["options"]["key"] for n in nodes}, "选定卡号不存在或不在选集范围")
    check_unique(sheet, images, args.sheet.resolve().parent)
    return dict(source_sha256=reel["source_sha256"], plan_sha256=reel["plan_sha256"],
                status="local_draft", windows=reel["windows"], assets=images, nodes=nodes)


def deliver(sheet_path, out):
    """Stage original files for a human decision, independently of video readiness."""
    sheet = load(sheet_path)
    root = sheet_path.resolve().parent
    folders = {"role": "人物", "scene": "场景", "prop": "道具"}
    entries = []
    files = []
    for code, asset in sheet["assets"].items():
        require(re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", code), "不合法的资产编号：" + code)
        folder = folders[asset["kind"]]
        name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", asset["name"])[:60].strip(". ")
        scenes = [sid for sid, sc in sheet["scenes"].items() if code in sc["refs"].values()]
        paths = []
        for field, tag in (("file", "原图"), ("referenceFile", "已有参考")):
            if not asset.get(field):
                continue
            try:
                src = project_file(root, asset[field], code)
            except FileNotFoundError:
                continue
            require(src.is_file() and src.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"},
                    f"{code} 请指定本地图片")
            dest = Path(folder) / f"{code}_{name}_{tag}{src.suffix}"
            files.append((src, dest))
            paths.append(str(dest))
        entries.append(f"{code}  {folder}  {name}  {'、'.join(scenes) or '未标场次'}\n" +
                       ("  待审：" + "；".join(paths) if paths else "  缺图"))
    out.mkdir(parents=True, exist_ok=False)
    for folder in folders.values():
        (out / folder).mkdir()
    for src, dest in files:
        with src.open("rb") as original, (out / dest).open("xb") as target:
            shutil.copyfileobj(original, target)
    with (out / "待审清单.txt").open("x", encoding="utf-8-sig") as f:
        f.write("\n\n".join(entries) + "\n")
    return {"目录": str(out.resolve()), "资产": len(entries), "图片": len(files)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("deliver", help="按人物、场景、道具原样交付本地待审，不裁切或验收")
    p.add_argument("sheet", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("inspect")
    p.add_argument("files", type=Path, nargs="+")
    p.add_argument("--kind", choices=KINDS, help="按资产类别核查设定板尺寸")
    p.add_argument("--reference", action="store_true", help="核查纯净参考图，须指定 --kind")
    p = sub.add_parser("crop", help="按已核实的矩形或场景格号裁出参考图")
    p.add_argument("board", type=Path)
    p.add_argument("--kind", choices=KINDS, required=True)
    area = p.add_mutually_exclusive_group(required=True)
    area.add_argument("--box", type=int, nargs=4, metavar=("LEFT", "TOP", "RIGHT", "BOTTOM"))
    area.add_argument("--cell", type=int, choices=range(1, 10))
    p.add_argument("--inset", type=int, default=0)
    p.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("review", help="仅记录已逐项目视核对的双图，不代替审图")
    p.add_argument("sheet", type=Path)
    p.add_argument("--checked", nargs="+", required=True, metavar="ID")
    p.add_argument("--out", type=Path, required=True)
    for mode in ("scan", "pack"):
        p = sub.add_parser(mode)
        p.add_argument("source", type=Path)
        if mode == "pack":
            p.add_argument("sheet", type=Path)
            p.add_argument("design", type=Path)
            p.add_argument("--model", help="已核实的即梦视频模型 key")
            p.add_argument("--cards", nargs="+")
        p.add_argument("--episodes", type=int, nargs="+")
        p.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "deliver":
        print(dump(deliver(args.sheet, args.out)))
        return
    if args.command == "inspect":
        require(not args.reference or args.kind, "--reference 需指定 --kind")
        print(dump([inspect(path, args.kind, args.reference) for path in args.files]))
        return
    if args.command == "crop":
        print(dump(crop(args)))
        return
    if args.command == "review":
        root = args.sheet.resolve().parent
        require(args.out.resolve().parent == root, "审图版须保存在原表同目录")
        data = load(args.sheet)
        for code in args.checked:
            require(code in data["assets"], f"资产不存在：{code}")
            verify_pair(data, root, code, record=True)
        check_unique(data, args.checked, root)
    else:
        source = read_source(args.source)
        if args.command == "scan":
            data = scan(args.source, source, args.episodes)
        else:
            data = pack(args, source)
    payload = dump(data)
    with args.out.open("x", encoding="utf-8") as f:
        f.write(payload + "\n")
    counts = {name: sum(a["kind"] == k for a in data["assets"].values()) for k, name in KINDS.items()}
    if args.command == "scan":
        counts.update(场次=len(data["scenes"]), 待核=sum(len(s["questions"]) for s in data["scenes"].values()))
    elif args.command == "review":
        counts.update(本次双图验收=args.checked)
    else:
        counts.update(本地草稿卡=len(data["nodes"]))
    print(dump(counts))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, TypeError, KeyError, AttributeError, OSError, ImportError) as err:
        sys.exit(f"未完成：{err}")
