"""Offline CLI: index source -> validate and pack -> render requested deliverables."""
import argparse
import json
import re
import sys
from itertools import groupby
from pathlib import Path

from combat import tag_index
import continuity
from plan import assemble, read_source, require


def unique(items):
    result = {}
    for key, value in items:
        require(key not in result, f"JSON 重复字段：{key}")
        result[key] = value
    return result


def load(path):
    return json.loads(Path(path).read_text("utf-8-sig"), object_pairs_hook=unique)


def dump(obj):
    return json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False)


def clock(t):
    m, sec = divmod(t, 60)
    return f"{int(m):02}:{sec:04.1f}"


def speech(d):
    return d["speaker"] + (f"（{d['direction']}）" if d["direction"] else "") + "：" + d["text"]


def summary(reel):
    lines = []
    for ep in reel["episodes"]:
        cards = ep["cards"]
        shots = ep["shots"]
        count = len({d["line"] for s in shots for d in s["dialogue"]})
        lines.append(f"第 {ep['ep']} 集 · {len(shots)} 镜 · {count} 句 · {len(cards)} 卡 · "
                     f"剪辑 {ep['sec']:g} 秒 / 分卡取整 {sum(c['bill'] for c in cards)} 秒")
    return lines


def director(reel):
    out = [f"# {reel['title']}｜导演分镜", f"{reel['ratio']} · {reel['style']}", *summary(reel)]
    for ep in reel["episodes"]:
        out.append(f"## 第 {ep['ep']} 集")
        for scene, items in groupby(ep["shots"], lambda s: s["scene"]):
            shots = list(items)
            a = shots[0]
            out.extend([f"### 场次 {scene}　{a['place']}", a["cast"], "**调度**　" + a["stage"], "**光影**　" + a["light"]])
            for s in shots:
                if s["ordinal"] == 1:
                    card = ep["cards"][s["card"] - 1]
                    out.append(f"#### 第 {card['card']} 卡 · {card['sec']:g} 秒")
                label = ""
                if s.get("combat"):
                    detail = s["combat"]
                    label = f"　打斗 · {detail['style']} · {detail['phase']}"
                elif s.get("mode"):
                    label = "　" + s["mode"]
                out.append(f"**{s['id']}**　{clock(s['at'])}　{s['size']} / {s['angle']} / {s['move']}　{s['sec']:g} 秒{label}")
                out.append(s["action"])
                out.extend("> " + speech(d) for d in s["dialogue"])
                out.append("声音　" + "　".join(filter(None, (s["voice"], s["sfx"]))))
                if s["note"]:
                    out.append("导演备注　" + s["note"])
    return "\n\n".join(x for x in out if x) + "\n"


def report(reel):
    out = [f"# {reel['title']}｜离线核对", "原稿 SHA256：" + reel["source_sha256"] + "\n\n设计 SHA256：" + reel["plan_sha256"],
           "已核：版本、场序、对白引用顺序与字符区间、动作行引用、镜头 ID、卡长和切点。"
           "未据此认证动作语义、素材、表演、录音、平台或成片。所有秒数均为排期。", *summary(reel)]
    if reel.get("project_lock") or any(s.get("combat") for ep in reel["episodes"] for s in ep["shots"]):
        out.append("\n" + continuity.status(reel))
    for ep in reel["episodes"]:
        out.append(f"\n## 第 {ep['ep']} 集\n")
        out.append("卡 / 子镜 | 剪辑秒 / 整卡秒 | 起幅 | 落幅\n---|---|---|---")
        for card, items in groupby(ep["shots"], lambda s: s["card"]):
            c = ep["cards"][card - 1]
            shots = list(items)
            out.append(f"{card} / {c['first']} 至 {c['last']} | {c['sec']:g} / {c['bill']} | "
                       + shots[0]["start"].replace("|", "／") + " | " + shots[-1]["end"].replace("|", "／"))
        if any("combat" in s for s in ep["shots"]):
            out.append("\n### 攻防与特效\n")
            for mode, items in groupby(ep["shots"], lambda s: s.get("mode", "未标注")):
                group = list(items)
                span = group[0]["id"] + (" 至 " + group[-1]["id"] if len(group) > 1 else "")
                out.append(f"- {span}　{mode}　{sum(s['sec'] for s in group):g} 秒")
                if mode == "打斗":
                    for s in group:
                        c = s["combat"]
                        out.append(f"  - {s['id']}　{c['style']} / {c['phase']}　{c['focus']} {c.get('fx','')}")
        out.append("\n### 待核与导演提醒")
        notes = [f"- {s['id']}　{msg}" for s in ep["shots"] for msg in [*s["issues"], s["note"]] if msg]
        out.extend(notes or ["没有自动提示；仍需人工读戏。"])
        out.append("\n### 逐镜对照 · L 为原文行号")
        for s in ep["shots"]:
            refs = " ".join("L" + str(x) for x in sorted(set(s["cue"] + [d["line"] for d in s["dialogue"]])))
            out.append(f"- {s['id']}　{clock(s['at'])}　{refs or '调度或反应'}　{s['start']} → {s['end']}")
    return "\n\n".join(out[:3]) + "\n\n" + "\n".join(out[3:]) + "\n"


def asset_binder(refs, literals, *, visible=None, found=None):
    # A printed name is not a character reference. Match protected spans first.
    quoted = r"""“[^”]*”|‘[^’]*’|「[^」]*」|『[^』]*』|《[^》]*》|"[^"]*"|'[^']*'"""
    protected = [quoted, *map(re.escape, sorted(literals, key=len, reverse=True))]
    names = "|".join(map(re.escape, sorted(filter(bool, refs), key=len, reverse=True))) or r"(?!)"
    pattern = re.compile("|".join(protected) + r"|【素材[:：](?P<explicit>[^】\n]+)】|(?P<asset>" + names + ")")

    def replace(match):
        name = match["explicit"] or match["asset"]
        if not name:
            return match[0]
        if match["explicit"]:
            if found is not None and name not in refs:
                return match[0]
            require(name in refs and (visible is None or name in visible), "未列入本镜的素材：" + name)
        elif len(name) == 1 and name.isalnum() and name not in ("他", "她"):
            # A single character inside a compound is unsafe to substitute. Accept
            # standalone words and clear object positions; use explicit tags otherwise.
            left = match.string[:match.start()]
            right = match.string[match.end():]
            if left and left[-1].isalnum() and not left.endswith(
                    ("拿起", "放下", "收起", "递出", "接过", "打开", "取出", "拿着", "看着", "一封", "这封", "那封")):
                return match[0]
            if right and right[0].isalnum():
                return match[0]
        if visible is not None and name not in visible:
            return match[0]
        if found is not None:
            found.add(name)
        return refs[name]

    def bind(text):
        return pattern.sub(replace, text)

    return bind


def shot_action(shot, group):
    if not shot.get("combat"):
        return shot["action"]
    # Card headers already carry the first and last states. Keep internal blocking
    # with the shot it belongs to, including the change of axis on group attacks.
    parts = []
    if shot is not group[0]:
        parts.append("起态：" + shot["start"])
    parts.append("动作：" + shot["action"])
    if shot is not group[-1]:
        parts.append("落态：" + shot["end"])
    return " ".join(parts)


def prompt(reel, target, mapping):
    dr = target == "dramart"
    pattern = r"@\{\{image-(?:char|scene|prop)_[A-Za-z0-9_-]+\}\}" if dr else r"\{\{[^{}\r\n]+\}\}"
    out = []
    for ep in reel["episodes"]:
        out.append(f"第{ep['ep']}集 {reel['title']}")
        for card, items in groupby(ep["shots"], lambda s: s["card"]):
            group = list(items)
            first = group[0]
            bill = ep["cards"][card - 1]["bill"]
            names = sorted({x for s in group for x in s["assets"]})
            refs = {}
            for name in names:
                if mapping is None:
                    refs[name] = name
                    continue
                token = mapping.get(name)
                require(isinstance(token, str) and re.fullmatch(pattern, token),
                        f"{target} 缺少或不合法的素材映射：{name}")
                require(token not in refs.values(), f"同卡素材共用标识，须人工确认：{name}")
                if dr:
                    kind = ("scene" if name == first["place"] else
                            "char" if any(name in s["people"] for s in group) else "prop")
                    require(token.startswith("@{{image-" + kind + "_"), "素材类别不符：" + name)
                refs[name] = token

            def binder(shot):
                if mapping is None:
                    return str
                visible = set(shot["assets"]) - set(shot.get("notVisible", {}))
                return asset_binder(refs, shot["literals"], visible=visible)

            bind = binder(first)
            out += ["", f"分镜 {card}  |  {bill} 秒" if dr else f"## S{card:02}",
                    f"画风: {reel['ratio']}，{reel['style']}"]
            if not dr:
                out.append(f"整卡时长：{bill}秒")
            if mapping is None:
                out.append("### 素材清单（待绑定）\n" + "、".join(names))
            else:
                out.append("### 素材引用")
                out.extend(f"<{name}>对应{token}" for name, token in refs.items())
            out.extend(["", "### 画面描写", "[空间与轴线]：" + bind(first["layout"]),
                        "[环境光影]：" + bind(first["light"]),
                        "[起幅]：" + bind(first["start"]), "[落幅]：" + binder(group[-1])(group[-1]["end"])])
            for s in group:
                bind = binder(s)
                duration = "@{{duration-" + f"{s['sec']:g}" + "}}" if dr else f"{s['sec']:g}秒"
                out.extend(["", " | ".join([f"镜号：{s['ordinal']}", f"场次：{s['scene']}", refs[s["place"]],
                                           duration, s["size"], s["angle"], s["move"],
                                           bind(shot_action(s, group)), "备注：" + (bind(s["voice"]) or "无")])])
                dialogue = []
                for d in s["dialogue"]:
                    name = refs.get(d["speaker"], d["speaker"]) if d["speaker"] in s["people"] else d["speaker"]
                    direction = f"[{d['direction']}] " if d["direction"] else ""
                    text = d["text"]
                    if dr:
                        require("{" not in text and "}" not in text, s["id"] + " 台词含花括号，需人工处理平台转义")
                        text = "@{{dialogue-{" + text + "}}}"
                    else:
                        text = "「" + text + "」"
                    dialogue.append(direction + name + ": " + text)
                out.extend(["台词：" + ("　".join(dialogue) or "无对白"), "音效：" + bind(s["sfx"])])
            out.append("\n每句按指定声源说一次。画外声不额外出镜。保持轴线和道具状态；不显示镜号或额外字幕。")
    return "\n".join(out) + "\n"


def render(reel, formats, bindings):
    files = {"核对.md": report(reel)}
    if "timeline" in formats:
        files["时间线.json"] = dump(reel)
    if "project_lock" in reel:
        files[continuity.LOCK_NAME] = dump(reel["project_lock"])
    if "director" in formats:
        files["导演分镜.md"] = director(reel)
    for target, name in (("dramart", "剧创"), ("jimeng", "即梦")):
        if target in formats:
            mapping = bindings[target] if bindings is not None else None
            require(bindings is None or isinstance(mapping, dict), "素材映射须为对象")
            suffix = "待绑定" if mapping is None else "待回读"
            files[f"{name}草稿_{suffix}.txt"] = prompt(reel, target, mapping)
    return files


def main():
    cli = argparse.ArgumentParser(description="羡阳分镜 · 原稿索引、检查、分卡与离线交付")
    commands = cli.add_subparsers(dest="command", required=True)
    lock = commands.add_parser("lock", help="从已确认的设计建立本地项目锁，不覆盖旧锁")
    lock.add_argument("plan", type=Path)
    for action in ("index", "check", "build"):
        p = commands.add_parser(action)
        p.add_argument("script", type=Path)
        if action != "index":
            p.add_argument("plan", type=Path)
            p.add_argument("--lock", type=Path)
            p.add_argument("--episodes", type=int, nargs="+")
        if action == "build":
            p.add_argument("--out", type=Path, required=True)
            p.add_argument("--formats", choices=("director", "dramart", "jimeng", "timeline"),
                           nargs="+", default=["director"])
            p.add_argument("--bindings", type=Path)
    args = cli.parse_args()
    if args.command == "lock":
        profile = continuity.baseline(load(args.plan))
        dest = args.plan.with_name(continuity.LOCK_NAME)
        with dest.open("x", encoding="utf-8") as out:
            out.write(dump(profile))
        print("已建立本地项目锁：", dest)
        return
    src = read_source(args.script)
    if args.command == "index":
        tag_index(src)
        print(dump(src))
        return
    local_lock = args.plan.with_name(continuity.LOCK_NAME)
    profile = load(local_lock) if local_lock.exists() else None
    if local_lock.exists():
        continuity.validate(profile)
    if args.lock is not None:
        chosen = load(args.lock)
        continuity.validate(chosen)
        require(profile is None or chosen == profile, "指定锁与底稿同目录的项目锁不同")
        profile = chosen
    reel = assemble(src, load(args.plan), args.episodes, profile)
    print(continuity.status(reel))
    print("\n".join(summary(reel)))
    for ep in reel["episodes"]:
        for s in ep["shots"]:
            for msg in s["issues"]:
                print("待核", s["id"], msg)
    if args.command == "build":
        files = render(reel, args.formats, load(args.bindings) if args.bindings else None)
        require(not args.out.exists(), "输出目录已存在，请改用新版本目录")
        args.out.mkdir(parents=True)
        for name, text in files.items():
            with (args.out / name).open("x", encoding="utf-8", newline="\n") as f:
                f.write(text)
        print("本地分镜稿，未验证平台或成片：", args.out)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as err:
        sys.exit(f"未完成：{err}")
