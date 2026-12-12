#!/usr/bin/env python3
"""Clean, validate (including shot-scale transition linting, viral pacing metrics & asset_bible.json checks),
record last_episode_tail into state.json, and export AI short-drama scripts for Volcengine Juchuang import."""

import argparse
import json
import re
import sys
from pathlib import Path

PSYCHOLOGICAL_WORDS = [
    "心里想", "心想", "暗自", "内心", "心中", "感到", "觉得", "意识到",
    "回忆起", "想起了", "思索", "盘算", "暗道", "心头一震", "心下一沉",
    "心里不是滋味", "五味杂陈", "情绪复杂", "涌上心头",
]

AMBIGUOUS_PRONOUNS = [
    "他", "她", "那人", "对方", "男人", "女人", "少女", "少年", "老者", "来人",
]

SAFE_COMPOUND_WORDS = [
    "其他", "其它", "吉他", "排他", "利他", "无他", "他日", "他乡", "他人", "他处", "他物",
]

SPECIAL_SPEAKERS = {"旁白", "画外音", "系统", "众人", "群众", "画外", "OS"}

CN_DIGITS = {"零": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
CN_UNITS = {"十": 10, "百": 100, "千": 1000, "万": 10000}

ACTION_DIALOGUE_QUOTE_RE = re.compile(r"[“\"「『][^”\"」』]{2,}[”\"」』]")
ACTION_SPEECH_VERB_RE = re.compile(r"(?:说道|笑道|喊道|怒道|冷道|问道|喝道|低声道|喃喃道)\s*[：:]")
OUTER_QUOTE_PAIRS = [("“", "”"), ('"', '"'), ("「", "」"), ("『", "』")]

SHOT_SCALE_RANK = {"全景": 0, "远景": 0, "中景": 1, "近景": 2, "特写": 3}
SHOT_PREFIX_RE = re.compile(r"^(全景|远景|中景|近景|特写)\s*[：:]")
IMPACT_BRIDGE_RE = re.compile(r"(?:轰然|炸裂|爆炸|警报|骤响|巨响|猛然|骤然|瞬间|碎裂|拍碎|枪声|破门|炸开|冲进)")


def parse_episode_number(header: str, fallback: int) -> int:
    """Extract real episode integer from '第11集' or '第十一集'."""
    m_num = re.search(r"第\s*(\d+)\s*集", header)
    if m_num:
        return int(m_num.group(1))
    m_cn = re.search(r"第\s*([零一二两三四五六七八九十百千万]+)\s*集", header)
    if not m_cn:
        return fallback
    cn = m_cn.group(1)
    total, current = 0, 0
    for ch in cn:
        if ch in CN_DIGITS:
            current = CN_DIGITS[ch]
        elif ch in CN_UNITS:
            unit = CN_UNITS[ch]
            if unit == 10 and current == 0:
                current = 1
            total += current * unit
            current = 0
    total += current
    return total if total > 0 else fallback


def strip_outer_dialogue_quotes(line: str) -> str:
    """Strip outer quotation marks wrapping a standard dialogue line after the colon."""
    if line.startswith(("△", "本集", "场景", "人物", "场次", "第")):
        return line
    m = re.match(r"^([^：:\n]{1,25})[：:]\s*(.+)$", line)
    if not m:
        return line
    speaker, spoken = m.group(1).strip(), m.group(2).strip()
    for left, right in OUTER_QUOTE_PAIRS:
        if len(spoken) >= 2 and spoken.startswith(left) and spoken.endswith(right):
            inner = spoken[1:-1].strip()
            if left not in inner and right not in inner:
                spoken = inner
                break
    return f"{speaker}：{spoken}"


def clean_markdown(text: str) -> str:
    """Strip Markdown formatting, outer dialogue quotes, and normalize punctuation."""
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    cleaned_lines = []
    for line in lines:
        s = line.strip()
        s = re.sub(r"^#{1,6}\s*", "", s)
        s = re.sub(r"^>\s*", "", s)
        s = re.sub(r"\*\*(.+?)\*\*", r"\1", s)
        s = re.sub(r"__(.+?)__", r"\1", s)
        s = re.sub(r"`(.+?)`", r"\1", s)
        s = s.replace("*", "")
        s = re.sub(r"^(本集人物|本集核心道具|场景|人物)\s*[:：]\s*", r"\1：", s)
        s = re.sub(r"^[▲▼▶▷]\s*", "△ ", s)
        s = re.sub(r"^△\s*", "△ ", s)
        s = strip_outer_dialogue_quotes(s)
        cleaned_lines.append(s)

    result = "\n".join(cleaned_lines)
    result = re.sub(r"\n{3,}", "\n\n", result).strip() + "\n"
    return result


def split_episodes(text: str):
    """Split script text into episodes based on '第X集' headers."""
    lines = text.splitlines()
    episodes = []
    current = None
    ep_pattern = re.compile(r"^第\s*[0-9一二三四五六七八九十百千万零两]+\s*集")

    for idx, line in enumerate(lines, start=1):
        if ep_pattern.match(line.strip()):
            if current is not None:
                episodes.append(current)
            ep_num = parse_episode_number(line.strip(), len(episodes) + 1)
            current = {"header": line.strip(), "ep_num": ep_num, "start_line": idx, "lines": [(idx, line)]}
        elif current is not None:
            current["lines"].append((idx, line))

    if current is not None:
        episodes.append(current)
    return episodes


def mask_safe_terms(text: str, extra_safe_terms: list[str]) -> str:
    """Mask safe compound words and registered asset names to avoid false pronoun alerts."""
    masked = text
    for term in sorted(set(SAFE_COMPOUND_WORDS + extra_safe_terms), key=len, reverse=True):
        if term:
            masked = masked.replace(term, "□" * len(term))
    return masked


def split_top_level_roster(text: str) -> list[str]:
    """Split character list by 、/,/， outside parentheses so '林婉（造型A，微湿）、顾沉（造型A）' parses cleanly."""
    items = []
    buf = []
    depth = 0
    for ch in text:
        if ch in "（(【[":
            depth += 1
            buf.append(ch)
        elif ch in "）)】]":
            depth = max(0, depth - 1)
            buf.append(ch)
        elif depth == 0 and ch in "、,，":
            token = "".join(buf).strip()
            if token:
                items.append(token)
            buf = []
        else:
            buf.append(ch)
    token = "".join(buf).strip()
    if token:
        items.append(token)
    return items


def parse_character_with_outfit(token: str) -> tuple[str, str]:
    """Split '林婉（造型A-洗白棉裙，微湿）' into ('林婉', '造型A-洗白棉裙，微湿')."""
    m = re.match(r"^([^（(【\[]+?)\s*[（(]([^）)]+)[）)]$", token.strip())
    if m:
        return m.group(1).strip(), m.group(2).strip()
    return extract_base_speaker(token), ""


def extract_base_speaker(speaker_part: str) -> str:
    """Extract canonical character name from '林婉（冷笑）' or '林婉(OS)'."""
    return re.split(r"[（(【\[]", speaker_part, maxsplit=1)[0].strip()


def lint_scene_shots(scene_label: str, scene_shots: list, ep_issues: list, ep_warnings: list):
    """Check shot-scale transitions within a single scene."""
    if not scene_shots:
        return

    labeled = [(ln, sc, txt) for ln, sc, txt in scene_shots if sc is not None]
    if len(labeled) >= 2:
        first_two_ranks = [SHOT_SCALE_RANK[sc] for _, sc, _ in labeled[:2]]
        if all(r >= 2 for r in first_two_ranks):
            ep_warnings.append(
                f"{scene_label} 前两镜均为近景/特写（第{labeled[0][0]}行、第{labeled[1][0]}行），"
                "建议补充全景或中景先立空间。"
            )

    for idx in range(1, len(scene_shots)):
        prev_ln, prev_sc, prev_txt = scene_shots[idx - 1]
        curr_ln, curr_sc, curr_txt = scene_shots[idx]
        if prev_sc is None or curr_sc is None:
            continue
        if prev_sc == "特写" and curr_sc == "特写":
            ep_issues.append(
                f"第{prev_ln}行->第{curr_ln}行 出现连续特写（{scene_label}），"
                "建议中间插入近景或中景重新锚定空间关系。"
            )
        elif abs(SHOT_SCALE_RANK[curr_sc] - SHOT_SCALE_RANK[prev_sc]) >= 3:
            if not (IMPACT_BRIDGE_RE.search(prev_txt) or IMPACT_BRIDGE_RE.search(curr_txt)):
                ep_warnings.append(
                    f"第{prev_ln}行->第{curr_ln}行 出现跨级硬跳（{prev_sc}->{curr_sc}，{scene_label}），"
                    "且无强动作/声效桥接，建议补中景或近景过渡。"
                )


def validate_script(text: str, bible: dict = None) -> tuple[dict, list]:
    """Validate cleaned script against Volcengine Juchuang formatting, shot transitions, viral pacing, and asset rules."""
    episodes = split_episodes(text)
    report = {
        "episode_count": len(episodes),
        "passed": True,
        "global_issues": [],
        "global_warnings": [],
        "episodes": [],
    }

    if not episodes:
        report["passed"] = False
        report["global_issues"].append("未检测到标准集数标题（例如：第1集）。")
        return report, episodes

    seen_ep_nums = set()
    prev_ep_num = None
    for ep in episodes:
        num = ep["ep_num"]
        if num in seen_ep_nums:
            report["passed"] = False
            report["global_issues"].append(f"检测到重复集号：第{num}集（分集导出会发生覆盖，请修正集号）。")
        else:
            seen_ep_nums.add(num)
        if prev_ep_num is not None and num > prev_ep_num + 1:
            report["global_warnings"].append(f"检测到集号跳号：第{prev_ep_num}集 -> 第{num}集，请确认是否漏集。")
        prev_ep_num = num

    bible_chars = set((bible or {}).get("characters", {}).keys())
    bible_props = set((bible or {}).get("props", {}).keys())
    safe_asset_terms = list(bible_chars | bible_props)

    for ep in episodes:
        ep_issues = []
        ep_warnings = []
        content_chars = 0
        spoken_chars = 0
        action_beats = 0
        scene_count = 0
        os_count = 0
        has_characters = False
        has_props = False
        declared_ep_chars = set()
        used_ep_chars = set()
        ep_unregistered_chars = set()

        current_scene_label = f"{ep['header']}"
        current_scene_shots = []

        for line_no, raw in ep["lines"]:
            s = raw.strip()
            if not s:
                continue
            content_chars += len(re.sub(r"\s+", "", s))

            if line_no == ep["start_line"]:
                continue
            elif s.startswith("本集人物："):
                has_characters = True
                raw_items = split_top_level_roster(s.split("：", 1)[1])
                for item in raw_items:
                    base_name, _ = parse_character_with_outfit(item)
                    if not base_name:
                        continue
                    declared_ep_chars.add(base_name)
                    if bible_chars and base_name not in bible_chars:
                        ep_unregistered_chars.add(base_name)
            elif s.startswith("本集核心道具："):
                has_props = True
            elif re.match(r"^场次\s*[0-9一二三四五六七八九十]+", s):
                if current_scene_shots:
                    lint_scene_shots(current_scene_label, current_scene_shots, ep_issues, ep_warnings)
                    current_scene_shots = []
                scene_count += 1
                current_scene_label = f"{ep['header']}-{s}"
            elif s.startswith("场景："):
                if not re.search(r"(日|夜|黄昏|清晨)\s*/\s*(内|外)", s):
                    ep_warnings.append(f"第{line_no}行 场景头缺少标准时空标记（如 日/内）：{s}")
            elif s.startswith("人物："):
                raw_items = split_top_level_roster(s.split("：", 1)[1])
                missing_outfit = []
                for item in raw_items:
                    base_name, outfit = parse_character_with_outfit(item)
                    if not base_name:
                        continue
                    if base_name not in SPECIAL_SPEAKERS:
                        used_ep_chars.add(base_name)
                        if not outfit:
                            missing_outfit.append(base_name)
                    if bible_chars and base_name not in bible_chars and base_name not in SPECIAL_SPEAKERS:
                        ep_unregistered_chars.add(base_name)
                if missing_outfit:
                    ep_warnings.append(
                        f"第{line_no}行 {current_scene_label} 人物未标注当前服装造型（{'、'.join(missing_outfit)}），"
                        "跨集连续剧情易自动换衣，建议写为 角色名（造型A-具体服装）。"
                    )
            elif s.startswith("△"):
                action_beats += 1
                body = s[1:].strip()
                m_shot = SHOT_PREFIX_RE.match(body)
                shot_scale = m_shot.group(1) if m_shot else None
                current_scene_shots.append((line_no, shot_scale, body))

                for word in PSYCHOLOGICAL_WORDS:
                    if word in s:
                        ep_issues.append(f"第{line_no}行 动作行含不可视化心理词「{word}」：{s}")
                if ACTION_DIALOGUE_QUOTE_RE.search(body) or ACTION_SPEECH_VERB_RE.search(body):
                    ep_issues.append(
                        f"第{line_no}行 动作行夹带人物对白，请拆成独立对白行（避免火山剧创丢失配音与口型）：{s}"
                    )
                if len(body) > 40:
                    ep_warnings.append(f"第{line_no}行 动作描写偏长（{len(body)}字，建议<=35字）：{s}")
                masked_body = mask_safe_terms(body, safe_asset_terms)
                found_pronouns = [p for p in AMBIGUOUS_PRONOUNS if p in masked_body]
                if found_pronouns:
                    ep_warnings.append(
                        f"第{line_no}行 动作行含模糊指代（{'、'.join(found_pronouns)}），建议改为角色全名：{s}"
                    )
            else:
                dlg_match = re.match(r"^([^：:\n]{1,25})[：:](.+)$", s)
                if dlg_match and not s.startswith(("本集", "场景", "人物", "场次")):
                    speaker_part = dlg_match.group(1)
                    spoken = dlg_match.group(2).strip()
                    spoken_chars += len(re.sub(r"\s+", "", spoken))
                    base_speaker = extract_base_speaker(speaker_part)
                    if base_speaker and base_speaker not in SPECIAL_SPEAKERS:
                        used_ep_chars.add(base_speaker)
                        if bible_chars and base_speaker not in bible_chars:
                            ep_unregistered_chars.add(base_speaker)
                    if "OS" in speaker_part.upper() or "画外音" in speaker_part:
                        os_count += 1
                        if len(spoken) > 15:
                            ep_warnings.append(f"第{line_no}行 OS画外音偏长（{len(spoken)}字，建议<=15字）：{s}")
                    elif len(spoken) > 20:
                        ep_warnings.append(f"第{line_no}行 单句台词偏长（{len(spoken)}字，爆款短剧建议<=15字、上限20字）：{s}")
                else:
                    ep_issues.append(f"第{line_no}行 发现无△且非对白的孤立旁白行，请补全△动作标记或改为对白：{s}")

        if current_scene_shots:
            lint_scene_shots(current_scene_label, current_scene_shots, ep_issues, ep_warnings)

        if not has_characters:
            ep_issues.append(f"{ep['header']} 缺少「本集人物：」清单。")
        else:
            missing_from_roster = sorted(used_ep_chars - declared_ep_chars)
            if missing_from_roster:
                ep_issues.append(
                    f"{ep['header']} 以下角色在场次或对白中出场，但漏列在「本集人物：」清单中："
                    f"{'、'.join(missing_from_roster)}"
                )
        if not has_props:
            ep_warnings.append(f"{ep['header']} 缺少「本集核心道具：」清单。")
        if scene_count == 0:
            ep_issues.append(f"{ep['header']} 未检测到标准场次标记（例如：场次1）。")
        elif scene_count > 3:
            ep_warnings.append(f"{ep['header']} 场次数量为 {scene_count} 个（建议 <= 3 个以控制资产成本）。")
        if content_chars < 550 or content_chars > 1050:
            ep_warnings.append(
                f"{ep['header']} 总字数为 {content_chars} 字（建议 650-950 字以匹配 80-120 秒单集时长）。"
            )
        if spoken_chars > 450:
            ep_warnings.append(
                f"{ep['header']} 有效台词达 {spoken_chars} 字（80-120秒单集建议 260-420 字，防止站桩念课文）。"
            )
        if action_beats < 7:
            ep_warnings.append(
                f"{ep['header']} 仅含 {action_beats} 条△镜头动作（80-120秒单集建议 >= 8 条以保证画面推进感）。"
            )
        if os_count > 2:
            ep_warnings.append(f"{ep['header']} 包含 {os_count} 句 OS/画外音（建议每集 <= 2 句）。")
        if ep_unregistered_chars:
            ep_warnings.append(
                f"{ep['header']} 出现未在 asset_bible.json 登记的角色名（请确认是否为错别字或新角色）："
                f"{'、'.join(sorted(ep_unregistered_chars))}"
            )

        if ep_issues:
            report["passed"] = False

        report["episodes"].append({
            "header": ep["header"],
            "ep_num": ep["ep_num"],
            "char_count": content_chars,
            "spoken_chars": spoken_chars,
            "action_beats": action_beats,
            "scene_count": scene_count,
            "os_count": os_count,
            "errors": ep_issues,
            "warnings": ep_warnings,
        })

    return report, episodes


def save_last_episode_tail(episodes: list, state_path: Path, tail_lines: int = 6):
    """Write the last N non-empty lines and final scene outfits into state.json."""
    if not episodes:
        return
    last_ep = episodes[-1]
    non_empty = [line.strip() for _, line in last_ep["lines"] if line.strip()]
    tail = "\n".join(non_empty[-tail_lines:])
    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}
    state["last_episode_number"] = last_ep["ep_num"]
    state["last_episode_tail"] = f"（{last_ep['header']}末尾）\n{tail}"

    # Extract final scene's 人物： outfit tags to maintain cross-episode outfit continuity
    active_outfits = dict(state.get("active_outfits", {}))
    for line in non_empty:
        if line.startswith("人物："):
            for item in split_top_level_roster(line.split("：", 1)[1]):
                base_name, outfit = parse_character_with_outfit(item)
                if base_name and outfit and base_name not in SPECIAL_SPEAKERS:
                    active_outfits[base_name] = outfit
    state["active_outfits"] = active_outfits
    state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def export_episodes(episodes: list, split_dir: Path = None, pack_dir: Path = None, pack_size: int = 10):
    """Export per-episode .txt files and/or N-episode merged packs using real episode numbers."""
    if split_dir:
        split_dir.mkdir(parents=True, exist_ok=True)
        for ep in episodes:
            ep_num = ep["ep_num"]
            body = "\n".join(line for _, line in ep["lines"]).strip() + "\n"
            (split_dir / f"第{ep_num:02d}集.txt").write_text(body, encoding="utf-8")

    if pack_dir and pack_size > 0:
        pack_dir.mkdir(parents=True, exist_ok=True)
        for start in range(0, len(episodes), pack_size):
            batch = episodes[start : start + pack_size]
            first_ep = batch[0]["ep_num"]
            last_ep = batch[-1]["ep_num"]
            combined = "\n\n".join(
                "\n".join(line for _, line in ep["lines"]).strip() for ep in batch
            ) + "\n"
            name = f"第{first_ep:02d}集.txt" if first_ep == last_ep else f"第{first_ep:02d}-{last_ep:02d}集.txt"
            (pack_dir / name).write_text(combined, encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(
        description="Clean Markdown artifacts, validate shot transitions, viral pacing & asset bible, and export scripts."
    )
    parser.add_argument("--input", "-i", required=True, help="Path to draft script (.txt or .md)")
    parser.add_argument("--output", "-o", required=True, help="Path to cleaned output script (.txt)")
    parser.add_argument("--bible", "-b", help="Optional path to asset_bible.json for character name consistency checks")
    parser.add_argument("--save-tail", help="Optional path to state.json to auto-save last_episode_tail (last 6 lines)")
    parser.add_argument("--report", "-r", help="Optional path to save JSON QA report")
    parser.add_argument("--split-dir", help="Optional directory to export one .txt per episode")
    parser.add_argument("--pack-dir", help="Optional directory to export merged N-episode packs")
    parser.add_argument("--pack-size", type=int, default=10, help="Episodes per pack (default: 10)")
    args = parser.parse_args()

    input_path = Path(args.input)
    if not input_path.exists():
        print(f"Error: input file not found: {input_path}", file=sys.stderr)
        sys.exit(1)

    bible = None
    if args.bible:
        bible_path = Path(args.bible)
        if bible_path.exists():
            bible = json.loads(bible_path.read_text(encoding="utf-8"))

    raw_text = input_path.read_text(encoding="utf-8")
    cleaned_text = clean_markdown(raw_text)

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(cleaned_text, encoding="utf-8")

    report, episodes = validate_script(cleaned_text, bible=bible)
    export_episodes(
        episodes,
        split_dir=Path(args.split_dir) if args.split_dir else None,
        pack_dir=Path(args.pack_dir) if args.pack_dir else None,
        pack_size=args.pack_size,
    )

    if args.save_tail and report["passed"] and episodes:
        save_last_episode_tail(episodes, Path(args.save_tail))

    if args.report:
        Path(args.report).write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    status = "PASS" if report["passed"] else "FAIL"
    print(f"[QA {status}] 共检测 {report['episode_count']} 集 -> 已输出清洗文件：{output_path}")
    for msg in report["global_issues"]:
        print(f"  [ERROR] {msg}")
    for msg in report["global_warnings"]:
        print(f"  [WARN]  {msg}")
    for ep in report["episodes"]:
        print(
            f"- {ep['header']} | 总字数: {ep['char_count']} | 台词: {ep['spoken_chars']}字"
            f" | 镜头: {ep['action_beats']}条 | 场次: {ep['scene_count']} | OS: {ep['os_count']}"
            f" | 错误: {len(ep['errors'])} | 警告: {len(ep['warnings'])}"
        )
        for err in ep["errors"]:
            print(f"    [ERROR] {err}")
        for warn in ep["warnings"]:
            print(f"    [WARN]  {warn}")

    sys.exit(0 if report["passed"] else 2)


if __name__ == "__main__":
    main()
