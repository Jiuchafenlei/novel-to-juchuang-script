"""Read a locked script, resolve shot references and choose legal card boundaries."""
import copy
import hashlib
import json
import math
import re
from pathlib import Path

from combat import enhance
import continuity


def require(test, message):
    if not test:
        raise ValueError(message)


def number(value, label, minimum=0):
    require(type(value) in (int, float) and math.isfinite(value) and value >= minimum,
            f"{label} 必须是 >= {minimum} 的有限数")
    return value


def field(obj, key, where):
    text = obj.get(key)
    require(isinstance(text, str) and text.strip() and "\n" not in text and "\r" not in text,
            f"{where} 缺少单行文本 {key}")
    return text


def read_source(path):
    raw = Path(path).read_bytes()
    data = {"source_sha256": hashlib.sha256(raw).hexdigest(), "scenes": []}
    ep = scene = None
    seen = set()
    for n, row in enumerate(raw.decode("utf-8-sig").splitlines(), 1):
        if not row.strip():
            continue
        row = row.lstrip()
        if m := re.fullmatch(r"第\s*(\d+)\s*集(?:\s+.*)?", row.rstrip()):
            ep = int(m[1])
            require(ep > 0 and ep not in seen, f"L{n} 重复或无效的集号")
            seen.add(ep)
            scene = None
        elif row.startswith(("本集人物：", "本集核心道具：")) and ep and not scene:
            continue
        elif m := re.fullmatch(r"场次\s*(\d+)\s*", row):
            require(ep, f"L{n} 缺集号")
            sid = int(m[1])
            require(sid > 0 and not any(x["ep"] == ep and x["scene"] == sid for x in data["scenes"]),
                    f"L{n} 重复或无效的场次")
            scene = {"ep": ep, "scene": sid, "events": []}
            data["scenes"].append(scene)
        else:
            require(scene, f"L{n} 无所属场次，请核对羡阳 TXT 格式")
            if row.startswith(("场景：", "人物：")) and not scene["events"]:
                key = "place" if row.startswith("场景：") else "cast"
                require(key not in scene, f"L{n} 重复{key}")
                scene[key] = row.split("：", 1)[1].strip()
            elif row.startswith("△"):
                require(row[1:].strip(), f"L{n} 空动作")
                scene["events"].append({"line": n, "cue": row})
            else:
                m = re.fullmatch(r"([^：:（）\s]+)(?:（([^（）]*)）)?[：:](.+)", row)
                require(m and m[3].strip(), f"L{n} 无法识别，不可静默跳过：{row[:48]}")
                scene["events"].append({"line": n, "speaker": m[1], "direction": m[2] or "", "text": m[3]})
    require(seen and seen == {s["ep"] for s in data["scenes"]}, "空稿或有集缺场次")
    for s in data["scenes"]:
        loc = f"第{s['ep']}集 场{s['scene']}"
        field(s, "place", loc)
        require(s["events"], loc + " 无剧情")
    return data


def pack(shots, low, high, asset_limit=None, fight_limit=None):
    """DP over prefixes. A hard boundary may never be crossed."""
    n = len(shots)
    require(shots[-1]["cut"] != "hold", shots[-1]["id"] + " 场末不能禁止分卡")
    best = {0: ((0, 0, 0), None)}
    for i in range(n):
        if i not in best:
            continue
        duration = 0
        ceiling = high
        assets = set()
        for j in range(i, n):
            s = shots[j]
            duration += s["sec"]
            assets.update(s["assets"])
            bill = math.ceil(duration)
            if fight_limit and s.get("mode") == "打斗":
                ceiling = fight_limit
            if bill > ceiling or (asset_limit and len(assets) > asset_limit):
                break
            if bill >= low and s["cut"] != "hold":
                normal = s["cut"] == "ok" and j < n - 1
                penalty = (int(normal), 1, bill - duration)
                cost = tuple(a + b for a, b in zip(best[i][0], penalty))
                if j + 1 not in best or cost < best[j + 1][0]:
                    best[j + 1] = (cost, i)
            if s["cut"] == "force":
                break
    if n not in best:
        detail = f"、含打斗卡不超过 {fight_limit} 秒" if fight_limit else ""
        raise ValueError(f"{shots[max(best)]['id']} 起无法继续分卡：检查 {low} 至 {high} 秒{detail}、素材上限和切点；未自动改秒数")
    cards = []
    while n:
        start = best[n][1]
        cards.append(shots[start:n])
        n = start
    return list(reversed(cards))


SOURCE_LABEL = re.compile(
    r"O\.?S\.?|V\.?O\.?|现场画外音?|画外音?|电话(?:那头|另一端|音|声|里|中)?|"
    r"旁白|内心独白|心声|隔着布|隔布|门外|隔门|广播音?|耳机里|对讲机里",
    re.IGNORECASE)


def continuation(direction):
    # Match complete source cues, not objects or destinations inside a gesture.
    channels = []
    for part in re.split(r"[,，、;；|｜/／：:。]+", direction):
        label = part.strip()
        if SOURCE_LABEL.fullmatch(label):
            channels.append(label)
        elif m := re.fullmatch(r"(门外|电话那头|耳机里|对讲机里)声音(?:清晰|隐约)?传(?:来|进来?)", label):
            channels.append(m[1])
    return "，".join([*dict.fromkeys(channels), "续声，不重复起句动作"])


def resolve_scene(scene, source, cps, pause):
    loc = f"第{source['ep']}集场{source['scene']}"
    for key in ("stage", "light"):
        field(scene, key, loc)
    layout = field(scene, "layout", loc) if "layout" in scene else scene["stage"]
    literals = scene.get("literals", [])
    require(isinstance(literals, list) and all(isinstance(x, str) and x.strip() for x in literals),
            loc + " literals 必须为非空文字的数组")
    shots = scene.get("shots")
    require(isinstance(shots, list) and shots, loc + " 缺镜头")
    lines = {x["line"]: x for x in source["events"]}
    expected = [x["line"] for x in source["events"] if "text" in x]
    action_lines = [x["line"] for x in source["events"] if "cue" in x]
    progress = offset = 0
    seen = []
    for s in shots:
        uid = field(s, "id", loc)
        require(not {"dialogue", "text", "speaker", "at", "ordinal", "card"}.intersection(s),
                f"{uid} 请用原始设计，台词和卡号只能由程序还原")
        for key in ("size", "angle", "move", "start", "action", "end", "sfx"):
            field(s, key, uid)
        for key in ("voice", "note"):
            s.setdefault(key, "")
            if s[key] != "":
                field(s, key, uid)
        for key in ("people", "props"):
            s.setdefault(key, [])
            require(isinstance(s[key], list) and all(isinstance(a, str) and a.strip() for a in s[key]),
                    f"{uid} {key} 必须为名称数组")
        s.setdefault("cut", "ok")
        require(s["cut"] in ("hold", "force", "prefer", "ok"), uid + " 未知切点")
        sec = number(s.get("sec"), uid + " sec", .5)
        require(sec * 2 == int(sec * 2), uid + " 秒数须按 0.5 秒步进")
        require(isinstance(s.get("cue"), list) and isinstance(s.get("lines"), list), uid + " 缺 cue 或 lines 数组")
        for line in s["cue"]:
            require(type(line) is int and line in action_lines, f"{uid} 动作行 L{line} 不属于本场")
            if not seen or seen[-1] != line:
                seen.append(line)
        dialogue = []
        for ref in s["lines"]:
            split = isinstance(ref, list)
            if split:
                require(len(ref) == 3 and all(type(x) is int for x in ref), f"{uid} 非法拆句 {ref}")
                line, left, right = ref
            else:
                line = ref
            require(type(line) is int and progress < len(expected) and line == expected[progress],
                    f"{uid} 台词错序、漏句或重复，期待行 {expected[progress:progress+1]}，实际 {line}")
            original = lines[line]
            text = original["text"]
            if not split:
                left, right = 0, len(text)
            require(left == offset and left < right <= len(text), f"{uid} L{line} 拆句应从 {offset} 起，全文 {len(text)} 字")
            direction = continuation(original["direction"]) if left else original["direction"]
            dialogue.append({"line": line, "speaker": original["speaker"], "direction": direction,
                             "text": text[left:right], "offset": left})
            offset = right
            if offset == len(text):
                progress += 1
                offset = 0
        s.update(scene=scene["scene"], place=source["place"], dialogue=dialogue, issues=[],
                 stage=scene["stage"], layout=layout, literals=literals,
                 light=scene["light"], cast=source.get("cast", ""))
        enhance(s)
        s["assets"] = sorted(set([s["place"], *s["people"], *s["props"]]))
        if dialogue:
            count = sum(c.isalnum() for d in dialogue for c in d["text"])
            if count > cps * max(0, sec - pause):
                s["issues"].append(f"{count} 个可读字 / {sec:g} 秒，按 {cps:g} 字/秒、尾停 {pause:g} 秒需试音")
    require(progress == len(expected), f"{loc} 台词未覆盖 L{expected[progress:progress+1]}")
    require(seen == action_lines, f"{loc} △ 行缺漏或乱序，期望 {action_lines}，引用 {seen}")
    # A cue may share a shot with earlier/later lines, but may not jump over them.
    refs = {}
    for i, s in enumerate(shots):
        for line in [*s["cue"], *(d["line"] for d in s["dialogue"])]:
            refs.setdefault(line, i)
    require(list(sorted(refs, key=lambda k: (refs[k], k))) == list(lines), loc + " 动作首次出现与台词错序")
    return shots


def assemble(source, design, episodes=None, profile=None):
    design = copy.deepcopy(design)
    require(design.get("source_sha256") == source["source_sha256"], "原稿 SHA256 不一致，请先核对版本及原文行号")
    for key in ("title", "style", "ratio"):
        field(design, key, "计划")
    require(re.fullmatch(r"[1-9]\d*(?:\.\d+)?:[1-9]\d*(?:\.\d+)?", design["ratio"]), "画幅须为正数宽:高")
    high = design["max_seconds"]
    low = design.get("min_seconds", 1)
    limit = design.get("max_assets")
    require(type(high) is int and type(low) is int and 1 <= low <= high, "卡长上下限须为正整数且有序")
    fight_limit = design.get("fight_max_seconds")
    require(fight_limit is None or type(fight_limit) is int and low <= fight_limit <= high,
            "含打斗卡的上限须在本项目允许范围内")
    continuity.check(design, profile)
    require(limit is None or type(limit) is int and limit > 0, "max_assets 须为正整数")
    cps = number(design.get("cps", 5), "cps", .1)
    pause = number(design.get("pause", .5), "pause")
    scenes = [s for s in source["scenes"] if episodes is None or s["ep"] in episodes]
    if episodes is not None:
        require(set(episodes) == {s["ep"] for s in scenes}, "指定集数不在原稿内")
    keys = lambda items: [(s["ep"], s["scene"]) for s in items]
    selected = [s for s in design["scenes"] if episodes is None or s["ep"] in episodes]
    require(scenes and keys(scenes) == keys(selected), "场次缺失、增加或错序；部分集须显式传 --episodes")
    shot_eps = {}
    for sc in design["scenes"]:
        for shot in sc["shots"]:
            uid = field(shot, "id", "镜头")
            require(uid not in shot_eps and re.fullmatch(r"[A-Za-z0-9_-]+", uid), f"{uid} ID 重复或格式无效")
            shot_eps[uid] = sc["ep"]
    reel = {k: design[k] for k in ("title", "ratio", "style", "source_sha256", "max_seconds")}
    reel["plan_sha256"] = hashlib.sha256(json.dumps(design, sort_keys=True, allow_nan=False).encode()).hexdigest()
    eps, by_id = {}, {}
    for scene, src in zip(selected, scenes):
        ep = eps.setdefault(scene["ep"], {"ep": scene["ep"], "shots": [], "cards": [], "sec": 0})
        shots = resolve_scene(scene, src, cps, pause)
        for group in pack(shots, low, high, limit, fight_limit):
            card = len(ep["cards"]) + 1
            seconds = sum(s["sec"] for s in group)
            ep["cards"].append({"card": card, "sec": seconds, "bill": math.ceil(seconds),
                                "first": group[0]["id"], "last": group[-1]["id"]})
            for i, s in enumerate(group, 1):
                s.update(card=card, ordinal=i, at=ep["sec"], ep=ep["ep"])
                ep["sec"] += s["sec"]
                ep["shots"].append(s)
                by_id[s["id"]] = s
    reel.update(episodes=list(eps.values()), windows=[])
    continuity.attach(reel, profile)
    for w in design.get("windows", []):
        label = field(w, "label", "限时动作")
        require(w["from"] in shot_eps and w["to"] in shot_eps, label + " 计时端点未找到，请核对镜号与选集范围")
        require(shot_eps[w["from"]] == shot_eps[w["to"]], label + " 计时端点不能跨集")
        if shot_eps[w["from"]] not in eps:
            continue
        a, b = by_id[w["from"]], by_id[w["to"]]
        head = number(w.get("head", 0), label)
        tail = number(w.get("tail", 0), label)
        target = number(w["seconds"], label, .001)
        duration = b["at"] + b["sec"] - tail - a["at"] - head
        require(a["ep"] == b["ep"] and head < a["sec"] and tail < b["sec"] and duration > 0,
                label + " 计时区间不合法")
        delta = duration - target
        msg = (f"{label}：排期 {duration:g} 秒 / 剧情 {target:g} 秒，"
               + ("纸面吻合，待实排" if abs(delta) < .001 else f"相差 {delta:+g} 秒，待解决"))
        a["issues"].append(msg)
        reel["windows"].append({**w, "actual": duration, "message": msg})
    return reel
