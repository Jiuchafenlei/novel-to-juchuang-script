#!/usr/bin/env python3
"""Manage three-layer story memory briefs, multi-chunk context composition,
ledger health diagnosis (doctor), automatic asset_bible extraction (sync-bible),
and cross-platform checkpoint archives.

Edition: xianyang (羡阳) v1.4.3
"""

import argparse
import hashlib
import json
import re
import stat
import sys
import tempfile
import zipfile
import zlib
from collections import defaultdict
from pathlib import Path

from shared_io import atomic_write_text as _atomic_write_text

STATE_FILES = ("manifest.json", "asset_bible.json", "story_memory.json", "state.json")
ARCHIVE_FILES = (*STATE_FILES, "project.json")


def load_json(path: Path, default):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8-sig"))


def parse_chunk_range(spec: str) -> list[int]:
    m = re.match(r"^\s*(\d+)\s*[-:~]\s*(\d+)\s*$", spec)
    if m:
        s, e = int(m.group(1)), int(m.group(2))
        if s < 1 or e < s:
            raise ValueError(f"无效块号区间：{spec}")
        return list(range(s, e + 1))
    if "," in spec:
        vals = [int(x.strip()) for x in spec.split(",") if x.strip()]
        if not vals:
            raise ValueError(f"无效块号列表：{spec}")
        return vals
    if spec.strip().isdigit():
        return [int(spec.strip())]
    raise ValueError(f"块号格式错误（如 1-3 或 2,3,4）：{spec}")


def format_memory_sections(work_dir: Path, recent_eps: int = 10) -> tuple[str, dict]:
    """Build compact formatted memory & asset text plus loaded state dict."""
    state = load_json(work_dir / "state.json", {})
    bible = load_json(work_dir / "asset_bible.json", {})
    memory = load_json(work_dir / "story_memory.json", {})
    manifest = load_json(work_dir / "manifest.json", {})

    lines = []
    total_chunks = manifest.get("chunk_count", "?")
    lines.append("=== 断点进度 (state.json) ===")
    lines.append(
        f"下一块: chunk_{state.get('next_chunk_index', 1):03d} / {total_chunks} | "
        f"已完成集数: {state.get('last_episode_number', 0)}"
    )
    outfits = state.get("active_outfits", {})
    if outfits:
        lines.append(
            "当前在穿服装与连戏状态 (active_outfits): "
            + "；".join(f"{k}（{v}）" for k, v in outfits.items())
        )

    lines.append("\n=== 全局资产圣经 (asset_bible.json) ===")
    chars = bible.get("characters", {})
    props = bible.get("props", {})
    locs = bible.get("locations", {})
    lines.append(f"人物({len(chars)}): " + ("；".join(f"{k}({v})" for k, v in chars.items()) if chars else "暂无"))
    lines.append(f"道具({len(props)}): " + ("；".join(f"{k}({v})" for k, v in props.items()) if props else "暂无"))
    lines.append(f"场景({len(locs)}): " + ("；".join(f"{k}({v})" for k, v in locs.items()) if locs else "暂无"))
    voices = bible.get("voices", {})
    lines.append(
        f"人物说话习惯 voices({len(voices)})【写台词前先对照，保持一人一嗓】: "
        + ("；".join(f"{k}：{v}" for k, v in voices.items()) if voices else "暂无（新角色请补充）")
    )

    lines.append("\n=== 三层剧情记忆 (story_memory.json) ===")
    motif = memory.get("motif_prop", {})
    if isinstance(motif, dict) and motif.get("name"):
        beats = motif.get("beats", [])
        lines.append(f"[母题道具] {motif['name']}（已推进 {len(beats)} 次）：" + ("；".join(str(b) for b in beats[-5:]) if beats else "待立意"))

    arcs = memory.get("arc_summaries", [])
    if arcs:
        lines.append(f"[0] 早期阶段总览（{len(arcs)}段）：")
        for arc in arcs:
            lines.append(f"  - 第{arc.get('range', '?')}集：{arc.get('summary')}")

    summaries = memory.get("episode_summaries", [])
    recent = summaries[-recent_eps:] if recent_eps > 0 else summaries
    lines.append(f"[1] 滚动前情摘要（共{len(summaries)}集，展示最近{len(recent)}集）：")
    if recent:
        for item in recent:
            lines.append(f"  - 第{item.get('ep')}集：{item.get('summary')}")
    else:
        lines.append("  暂无")

    c_states = memory.get("character_states", {})
    lines.append(f"[2] 人物动态状态（{len(c_states)}人）：")
    if c_states:
        for name, status in c_states.items():
            lines.append(f"  - {name}：{status}")
    else:
        lines.append("  暂无")

    open_loops = memory.get("open_loops", [])
    lines.append(f"[3] 待回收伏笔池（{len(open_loops)}条）：")
    if open_loops:
        for loop in open_loops:
            lines.append(f"  - [{loop.get('id', '?')}] 第{loop.get('ep', '?')}集埋下：{loop.get('detail')}")
    else:
        lines.append("  暂无")

    return "\n".join(lines), state


def cmd_brief(args):
    work_dir = Path(args.work_dir)
    text, state = format_memory_sections(work_dir, recent_eps=args.recent_eps)
    print(text)
    ep_tail = state.get("last_episode_tail", "").strip()
    if ep_tail:
        print("\n=== 上一集定稿剧本尾段 (last_episode_tail) ===")
        print(ep_tail)
    tail = state.get("carryover_tail", "").strip()
    if tail:
        print(f"\n上一块未完结尾巴剧情：{tail}")


def cmd_compose(args):
    """Assemble the 4-layer golden-ratio context package for 1 chunk or a multi-chunk batch (e.g. --chunks 1-3)."""
    work_dir = Path(args.work_dir)
    mem_text, state = format_memory_sections(work_dir, recent_eps=args.recent_eps)

    if args.chunks:
        chunk_indices = parse_chunk_range(args.chunks)
    elif args.chunk is not None:
        chunk_indices = [args.chunk]
    else:
        chunk_indices = [int(state.get("next_chunk_index", 1))]

    chunk_texts = []
    for idx in chunk_indices:
        chunk_path = work_dir / "chunks" / f"chunk_{idx:03d}.txt"
        if not chunk_path.exists():
            print(f"Error: chunk file not found: {chunk_path}", file=sys.stderr)
            sys.exit(1)
        chunk_texts.append(chunk_path.read_text(encoding="utf-8-sig").strip())

    combined_chunks = "\n\n".join(chunk_texts)
    label = f"chunk_{chunk_indices[0]:03d}" if len(chunk_indices) == 1 else f"chunk_{chunk_indices[0]:03d}-{chunk_indices[-1]:03d}"
    ep_tail = state.get("last_episode_tail", "").strip()
    carryover = state.get("carryover_tail", "").strip()

    sections = [
        f"【第 1 层：压缩记忆与全局资产（建议 ~800-1500 字）】\n{mem_text}",
    ]
    if ep_tail:
        sections.append(
            "【第 2 层：上一集定稿剧本尾段（接戏锚点：本批第1集前5秒请直接承接此景别、站位与卡点，勿重复改写）】\n"
            f"{ep_tail}"
        )
    else:
        sections.append("【第 2 层：上一集定稿剧本尾段】\n（本剧开篇第1集，无前集剧本尾段）")

    if carryover:
        sections.append(
            "【第 3 层：上一块未完结小说尾巴（请与本块正文合并拆集）】\n"
            f"{carryover}"
        )

    sections.append(
        f"【第 4 层：待拆小说原文（{label}，含极短前情衔接）】\n{combined_chunks}"
    )

    composed = "\n\n".join(sections) + "\n"
    total_chars = len(re.sub(r"\s+", "", composed))
    mem_chars = len(re.sub(r"\s+", "", mem_text))
    tail_chars = len(re.sub(r"\s+", "", ep_tail))
    chunk_chars = len(re.sub(r"\s+", "", combined_chunks))

    if args.out:
        out_path = Path(args.out)
        _atomic_write_text(out_path, composed)
        print(
            f"[COMPOSE OK] 已拼装 {label} 创作上下文包 -> {out_path}\n"
            f"-> 总计 {total_chars} 字（记忆/资产: {mem_chars}字 | 上集剧本尾段: {tail_chars}字 | 原文: {chunk_chars}字）"
        )
        if mem_chars > 2800:
            print("  [提示] 记忆层超过 2800 字，建议将早期 episode_summaries 压缩进 arc_summaries 以防上下文稀释。")
    else:
        print(composed)


def cmd_doctor(args):
    """Run health & consistency checks across all 4 JSON ledgers and chunks/."""
    work_dir = Path(args.work_dir)
    issues = []
    warnings = []

    for fname in STATE_FILES:
        p = work_dir / fname
        if not p.exists():
            issues.append(f"缺少核心台账文件：{fname}")
            continue
        try:
            json.loads(p.read_text(encoding="utf-8-sig"))
        except Exception as e:
            issues.append(f"{fname} JSON 格式损坏：{e}")

    if issues:
        print(f"[DOCTOR FAIL] 发现 {len(issues)} 个致命台账错误：")
        for x in issues:
            print("  [ERROR]", x)
        sys.exit(2)

    manifest = load_json(work_dir / "manifest.json", {})
    bible = load_json(work_dir / "asset_bible.json", {})
    memory = load_json(work_dir / "story_memory.json", {})
    state = load_json(work_dir / "state.json", {})

    # Chunk existence check
    chunk_count = int(manifest.get("chunk_count", 0))
    for ch in manifest.get("chunks", []):
        cp = work_dir / ch.get("file", "")
        if not cp.exists():
            issues.append(f"manifest 引用的切块文件缺失：{ch.get('file')}")

    # State sync check
    next_idx = int(state.get("next_chunk_index", 1))
    completed = state.get("completed_chunks", [])
    if chunk_count > 0 and next_idx > chunk_count + 1:
        warnings.append(f"next_chunk_index={next_idx} 超出总块数 {chunk_count}")
    if completed and next_idx <= max(completed):
        warnings.append(f"next_chunk_index={next_idx} 未大于已完成最大块号 {max(completed)}，请防重复改写")

    # Asset bible checks
    chars = bible.get("characters", {})
    voices = bible.get("voices", {})
    missing_voices = [c for c in chars if c not in voices]
    if missing_voices:
        warnings.append(f"asset_bible 有 {len(missing_voices)} 个角色缺少 voices 说话习惯：{'、'.join(missing_voices[:8])}")

    char_names = list(chars.keys())
    for i, a in enumerate(char_names):
        for b in char_names[i + 1:]:
            if len(a) == len(b) >= 2 and sum(x != y for x, y in zip(a, b)) == 1:
                warnings.append(f"asset_bible 存在一字之差角色名「{a}」与「{b}」，请确认非拼写重复（若为亲属建议名字拉开差异防AI撞脸）")

    # Story memory checks
    last_ep = int(state.get("last_episode_number", 0))
    summaries = memory.get("episode_summaries", [])
    arcs = memory.get("arc_summaries", [])
    if len(summaries) >= 15 and not arcs:
        warnings.append(f"已有 {len(summaries)} 集摘要但 arc_summaries 为空，建议每 10 集压缩成 100 字阶段总览")
    for loop in memory.get("open_loops", []):
        ep_埋 = loop.get("ep", 0)
        if isinstance(ep_埋, int) and last_ep - ep_埋 >= 20:
            warnings.append(f"伏笔 [{loop.get('id', '?')}] 已悬置 {last_ep - ep_埋} 集未回收（第{ep_埋}集埋下：{loop.get('detail', '')[:30]}）")

    status = "PASS" if not issues else "FAIL"
    print(f"[DOCTOR {status}] 台账体检完成 | 块数: {chunk_count} | 已写: {last_ep}集 | 人物: {len(chars)} | 未收伏笔: {len(memory.get('open_loops', []))}")
    for x in issues:
        print("  [ERROR]", x)
    for w in warnings:
        print("  [WARN] ", w)
    if not issues and not warnings:
        print("  所有台账结构健康，无异常。")
    sys.exit(2 if issues else 0)


def cmd_sync_bible(args):
    """Extract characters, scenes, and props from a script and diff/merge into asset_bible.json without overwriting existing descriptions."""
    script_path = Path(args.script)
    bible_path = Path(args.bible)
    if not script_path.exists():
        print(f"Error: script not found: {script_path}", file=sys.stderr)
        sys.exit(1)

    text = script_path.read_text(encoding="utf-8-sig")
    bible = load_json(bible_path, {"characters": {}, "props": {}, "locations": {}, "organizations": {}, "voices": {}})

    found_chars = defaultdict(set)
    found_scenes = set()
    found_props = set()

    def _split_top(s: str) -> list[str]:
        items, buf, depth = [], [], 0
        for ch in s:
            if ch in "（(【[":
                depth += 1
                buf.append(ch)
            elif ch in "）)】]":
                depth = max(0, depth - 1)
                buf.append(ch)
            elif depth == 0 and ch in "、,，":
                t = "".join(buf).strip()
                if t:
                    items.append(t)
                buf = []
            else:
                buf.append(ch)
        t = "".join(buf).strip()
        if t:
            items.append(t)
        return items

    for raw in text.splitlines():
        s = raw.strip()
        if s.startswith("人物："):
            for tok in _split_top(s.split("：", 1)[1]):
                m = re.match(r"^([^（(【\[]+?)\s*[（(]([^）)]+)[）)]$", tok)
                if m:
                    cname, outfit = m.group(1).strip(), re.split(r"[，,；;]", m.group(2).strip(), maxsplit=1)[0].strip()
                    found_chars[cname].add(outfit)
                else:
                    cname = re.split(r"[（(【\[]", tok, maxsplit=1)[0].strip()
                    if cname:
                        found_chars[cname]
        elif s.startswith("场景："):
            body = s.split("：", 1)[1]
            body = re.sub(r"(日|夜|黄昏|清晨|傍晚|午后)\s*/\s*(内|外)", "", body, count=1)
            body = re.sub(r"[（(][^）)]*[）)]", "", body).strip(" 　-—·")
            if body:
                found_scenes.add(body)
        elif s.startswith("本集核心道具："):
            for p in _split_top(s.split("：", 1)[1]):
                pc = re.split(r"[（(【\[]", p, maxsplit=1)[0].strip()
                if pc and pc not in {"无", "暂无", "略", "空"}:
                    found_props.add(pc)

    new_chars = sorted(set(found_chars) - set(bible.get("characters", {})))
    new_scenes = sorted(found_scenes - set(bible.get("locations", {})))
    new_props = sorted(found_props - set(bible.get("props", {})))

    print(f"=== 资产圣经同步预览 ({script_path.name}) ===")
    print(f"剧本检出: 人物 {len(found_chars)} | 场景 {len(found_scenes)} | 核心道具 {len(found_props)}")
    print(f"待补录人物 ({len(new_chars)}): {'、'.join(new_chars) or '无'}")
    print(f"待补录场景 ({len(new_scenes)}): {'、'.join(new_scenes) or '无'}")
    print(f"待补录道具 ({len(new_props)}): {'、'.join(new_props) or '无'}")

    if args.write:
        bible.setdefault("characters", {})
        bible.setdefault("locations", {})
        bible.setdefault("props", {})
        bible.setdefault("voices", {})
        for c in new_chars:
            outfits = "、".join(sorted(found_chars[c]))
            bible["characters"][c] = f"待补≥2个原创脸部特征｜造型：{outfits or '待补'}"
            bible["voices"].setdefault(c, "待补句长/口头禅/情绪反应")
        for sc in new_scenes:
            bible["locations"][sc] = "待补空间布局、光线与代表陈设"
        for pr in new_props:
            bible["props"][pr] = "待补材质、颜色与关键磨损细节"
        _atomic_write_text(bible_path, json.dumps(bible, ensure_ascii=False, indent=2))
        print(f"[SYNC OK] 已无损补录至 {bible_path}（原有描述与 voices 全部保留未覆盖）")
    else:
        print("（当前为只读预览，加 --write 可无损补录骨架条目到 asset_bible.json）")


def cmd_pack(args):
    work_dir = Path(args.work_dir)
    out_zip = Path(args.out)
    path = work_dir / "state.json"
    state = load_json(path, None) if path.is_file() and not path.is_symlink() else None
    if not isinstance(state, dict):
        sys.exit("无法打包：缺少有效的 state.json")
    next_idx = int(state.get("next_chunk_index", 1))

    out_zip.parent.mkdir(parents=True, exist_ok=True)
    packed_meta = []
    packed_chunks = []
    try:
        archive = zipfile.ZipFile(out_zip, "x", compression=zipfile.ZIP_DEFLATED)
    except FileExistsError:
        print(f"[PACK FAIL] 目标已存在，请使用新文件名：{out_zip}", file=sys.stderr)
        sys.exit(1)
    with archive as zf:
        for name in STATE_FILES:
            p = work_dir / name
            if p.is_file() and not p.is_symlink():
                zf.write(p, arcname=name)
                packed_meta.append(name)

        project = work_dir / "project.json"
        if state.get("project_lock"):
            data = project.read_bytes() if project.is_file() and not project.is_symlink() else None
            if data is not None and hashlib.sha256(data).hexdigest() == state["project_lock"]:
                zf.writestr(project.name, data)
                packed_meta.append(project.name)
            else:
                print("未附带锁定项目文件，续写时请另备原 --project。", file=sys.stderr)

        if not args.no_chunks:
            chunks_dir = work_dir / "chunks"
            if chunks_dir.is_dir() and not chunks_dir.is_symlink():
                for ch in sorted(chunks_dir.glob("chunk_*.txt")):
                    m = re.fullmatch(r"chunk_([0-9]+)\.txt", ch.name)
                    if not m or ch.is_symlink() or not ch.is_file() or ch.samefile(out_zip):
                        continue
                    if args.all_chunks or int(m.group(1)) >= next_idx:
                        rel = (Path("chunks") / ch.name).as_posix()
                        zf.write(ch, arcname=rel)
                        packed_chunks.append(rel)

    print(
        f"[PACK OK] 已打包 {len(packed_meta)} 个账本文件 + {len(packed_chunks)} 个待续跑切块 -> {out_zip}"
    )


def _check_target(target: Path):
    if (not target.name or target.name == ".." or target.is_symlink()
            or (hasattr(target, "is_junction") and target.is_junction())
            or (target.exists() and (not target.is_dir() or any(target.iterdir())))):
        raise ValueError(f"不能覆盖已有内容，请指定全新目录或空目录：{target}")


def _check_members(zf: zipfile.ZipFile):
    seen = set()
    for info in zf.infolist():
        name = info.orig_filename
        kind = stat.S_IFMT(info.external_attr >> 16)
        if (kind not in (0, stat.S_IFREG) or name != info.filename
                or (name not in ARCHIVE_FILES and not re.fullmatch(r"chunks/chunk_[0-9]+\.txt", name))):
            raise ValueError(f"存档条目不安全或不受支持：{name!r}")
        if name in seen:
            raise ValueError(f"存档条目重复：{name}")
        seen.add(name)
    if "state.json" not in seen:
        raise ValueError("存档缺少断点台账 state.json")


def _check_ledgers(directory: Path):
    ledgers = {}
    for name in ARCHIVE_FILES:
        path = directory / name
        if not path.exists():
            continue
        ledgers[name] = load_json(path, None)
        if not isinstance(ledgers[name], dict):
            raise ValueError(f"{name} 必须是 JSON 对象")
    state = ledgers["state.json"]
    for key, minimum in (("last_episode_number", 0), ("next_chunk_index", 1)):
        value = state.get(key, minimum)
        if type(value) is not int or value < minimum:
            raise ValueError(f"断点进度无效：{key}")
    project = directory / "project.json"
    if project.exists() and hashlib.sha256(project.read_bytes()).hexdigest() != state.get("project_lock"):
        raise ValueError("project.json 与断点项目锁不一致")
    return state


def cmd_unpack(args):
    work_dir = Path(args.work_dir)
    try:
        _check_target(work_dir)
        with zipfile.ZipFile(args.zip) as zf:
            _check_members(zf)
            work_dir.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=work_dir.parent, prefix=".xy-restore-") as tmp:
                staged = Path(tmp) / "checkpoint"
                zf.extractall(staged)
                state = _check_ledgers(staged)

                # Windows cannot rename a directory onto an existing empty directory.
                _check_target(work_dir)
                was_empty = work_dir.exists()
                if was_empty:
                    work_dir.rmdir()
                try:
                    staged.rename(work_dir)
                except OSError:
                    if was_empty:
                        work_dir.mkdir(exist_ok=True)
                    raise
    except (OSError, ValueError, RuntimeError, EOFError, zipfile.BadZipFile, zlib.error) as exc:
        print(f"[UNPACK FAIL] 恢复失败：{exc}", file=sys.stderr)
        sys.exit(1)

    print(f"[UNPACK OK] 已恢复断点存档至：{work_dir}")
    if state.get("project_lock"):
        if not (work_dir / "project.json").exists():
            print("存档不含锁定项目文件，续写时请另备原 --project。")
        print("请确保锁定项目引用的原著和方案仍可按原路径读取。")


def main():
    parser = argparse.ArgumentParser(description="Story memory brief, batch context composer, ledger doctor, bible sync, and checkpoint manager.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_brief = sub.add_parser("brief", help="Print compact memory brief for the next batch")
    p_brief.add_argument("--work-dir", required=True, help="Working directory containing JSON ledgers")
    p_brief.add_argument("--recent-eps", type=int, default=10, help="Show last N episode summaries (default: 10, 0=all)")
    p_brief.set_defaults(func=cmd_brief)

    p_compose = sub.add_parser("compose", help="Assemble golden-ratio 4-layer context package for 1 or N chunks")
    p_compose.add_argument("--work-dir", required=True, help="Working directory containing chunks/ and JSON ledgers")
    p_compose.add_argument("--chunk", type=int, help="Single chunk index to compose (default: state.json next_chunk_index)")
    p_compose.add_argument("--chunks", help="Multi-chunk batch range or list (e.g. 1-3 or 2,3,4)")
    p_compose.add_argument("--recent-eps", type=int, default=10, help="Recent episode summaries to include (default: 10)")
    p_compose.add_argument("--out", "-o", help="Optional output file path (prints to stdout if omitted)")
    p_compose.set_defaults(func=cmd_compose)

    p_doc = sub.add_parser("doctor", help="Diagnose ledger health, overdue open_loops, missing voices, and chunk sync")
    p_doc.add_argument("--work-dir", required=True, help="Working directory containing JSON ledgers")
    p_doc.set_defaults(func=cmd_doctor)

    p_sync = sub.add_parser("sync-bible", help="Extract characters/scenes/props from a script and diff/merge into asset_bible.json")
    p_sync.add_argument("--script", required=True, help="Path to pure-text script (.txt)")
    p_sync.add_argument("--bible", required=True, help="Path to asset_bible.json")
    p_sync.add_argument("--write", action="store_true", help="Write missing skeleton entries without overwriting existing descriptions")
    p_sync.set_defaults(func=cmd_sync_bible)

    p_pack = sub.add_parser("pack", help="Pack JSON ledgers and remaining chunks into a portable checkpoint zip")
    p_pack.add_argument("--work-dir", required=True, help="Working directory")
    p_pack.add_argument("--out", required=True, help="New output zip path (never overwrite)")
    p_pack.add_argument("--no-chunks", action="store_true", help="Exclude chunks/ and pack JSON ledgers only")
    p_pack.add_argument("--all-chunks", action="store_true", help="Include completed chunks in addition to remaining chunks")
    p_pack.set_defaults(func=cmd_pack)

    p_unpack = sub.add_parser("unpack", help="Restore a checkpoint zip into a working directory")
    p_unpack.add_argument("--zip", required=True, help="Input checkpoint zip path")
    p_unpack.add_argument("--work-dir", required=True, help="New or empty target directory only")
    p_unpack.set_defaults(func=cmd_unpack)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
