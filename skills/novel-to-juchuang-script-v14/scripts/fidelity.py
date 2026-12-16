"""Mechanical verification only. A matching quote does not prove semantic fidelity."""
import hashlib
import json
import math
import re
from pathlib import Path


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def chapter_map(text):
    headings = list(re.finditer(r"(?m)^[ \t]*第(\d+)[章回][^\r\n]*", text))
    result = {}
    for i, m in enumerate(headings):
        n = int(m[1])
        if n in result:
            raise ValueError(f"重复章号 {n}，先整理目录或分卷")
        end = headings[i+1].start() if i+1 < len(headings) else len(text)
        result[n] = text[m.end():end]
    if not result:
        raise ValueError("无可识别章号；先转成带第N章的UTF-8文本")
    return result


def read_project(filename):
    root = Path(filename).resolve().parent
    spec = json.loads(Path(filename).read_text(encoding="utf-8-sig"))
    for key in ("source", "plan"):
        path = root / spec[key]
        if digest(path) != spec[key+"_sha256"]:
            raise ValueError(key + " 版本有变，须核对差异后重新锁定")
    chapters = chapter_map((root / spec["source"]).read_text(encoding="utf-8-sig"))
    rows = spec["episodes"]
    total = spec["total"]
    if not rows or [r["episode"] for r in rows] != list(range(1, total+1)):
        raise ValueError("锁定的分集编号不连续")
    if sum(r["seconds"] for r in rows) != spec["seconds"]:
        raise ValueError("目标秒数与全剧合计不符")
    return spec, chapters


def check(spec, chapters, episodes, stats):
    errors, evidence = [], []
    for ep, data in zip(episodes, stats, strict=True):
        n = ep["ep_num"]
        if not 1 <= n <= len(spec["episodes"]):
            errors.append(f"超出大纲集数：{n}")
            continue
        row = spec["episodes"][n-1]
        tag = f"第{n}集"
        # Project anchors, ending terms and rules must use the same body, never the episode title.
        text = "\n".join(
            s.strip() for line_no, s in ep["lines"]
            if line_no != ep["start_line"] and s.strip()
            and not s.strip().startswith(("本集", "人物：", "人物:", "场次", "场景：", "场景:"))
        )
        if not all(row.get(k, "").strip() for k in ("change", "knowledge", "beat", "ending")):
            errors.append(tag+"缺少改编差异、认知边界或分集方案")
        chapter, quote = row["chapter"], row["quote"].strip()
        if chapter not in row["allowed"] or len(quote) < 6 or quote not in chapters.get(chapter, ""):
            errors.append(tag+"章号越界或原文短锚点不符")
        goal = row["script_anchor"].strip()
        if len(goal) < 2 or goal not in text:
            errors.append(tag+"缺少指定剧情锚点："+goal)
        for term in row.get("tail_terms", []):
            if term not in "\n".join(text.splitlines()[-8:]):
                errors.append(tag+"尾钩待核对："+term)
        for rule in spec.get("rules", []):
            if not rule["start"] <= n <= rule["end"]:
                continue
            found = bool(re.search(rule["pattern"], text, re.M))
            if found != rule["required"]:
                errors.append(tag+"认知或伏笔检查："+rule["reason"])
        # Optional timing annotations stay in project data, never in the script.
        delta = 0.0
        beats = [line for line in text.splitlines() if line.startswith("△")]
        seen = set()
        for t in row.get("timing", []):
            k, sec, overlap = t["shot"], t["seconds"], t.get("overlap", 0)
            if (not 1 <= k <= len(beats) or k in seen or not math.isfinite(sec)
                    or not 0 <= overlap <= sec or not t.get("reason")):
                raise ValueError(tag+"镜头时长标注无效")
            seen.add(k)
            delta += sec - overlap - t.get("base_seconds", 2.5)
        estimated = round(data["estimated_sec"] + delta, 1)
        if abs(estimated-row["seconds"]) > spec.get("tolerance", 6):
            errors.append(f"{tag}预估{estimated}秒，目标{row['seconds']}秒")
        evidence.append(dict(episode=n, chapter=chapter, target=row["seconds"], estimated=estimated))
    return {"errors": errors, "evidence": evidence,
            "estimated_sec": round(sum(r["estimated"] for r in evidence),1),
            "scope": "核对来源短句、指定剧情词、认知限制与时长；不替代逐场原文复核。"}
