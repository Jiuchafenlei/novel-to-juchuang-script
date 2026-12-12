#!/usr/bin/env python3
"""Manage three-layer story memory briefs, golden-ratio context composition (~4,500-6,000 chars),
and portable cross-session checkpoint archives.

Edition: xianyang (羡阳)
"""

import argparse
import json
import re
import sys
import zipfile
from pathlib import Path

STATE_FILES = ("manifest.json", "asset_bible.json", "story_memory.json", "state.json")


def load_json(path: Path, default):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8-sig"))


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
    """Assemble the 4-layer golden-ratio context package (~4,500-6,000 chars) for drafting."""
    work_dir = Path(args.work_dir)
    mem_text, state = format_memory_sections(work_dir, recent_eps=args.recent_eps)
    chunk_idx = args.chunk if args.chunk is not None else int(state.get("next_chunk_index", 1))
    chunk_path = work_dir / "chunks" / f"chunk_{chunk_idx:03d}.txt"
    if not chunk_path.exists():
        print(f"Error: chunk file not found: {chunk_path}", file=sys.stderr)
        sys.exit(1)

    chunk_text = chunk_path.read_text(encoding="utf-8").strip()
    ep_tail = state.get("last_episode_tail", "").strip()
    carryover = state.get("carryover_tail", "").strip()

    sections = [
        f"【第 1 层：压缩记忆与全局资产（建议 ~800-1200 字）】\n{mem_text}",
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
        f"【第 4 层：本块待拆小说原文（chunk_{chunk_idx:03d}，含 180 字极短衔接）】\n{chunk_text}"
    )

    composed = "\n\n".join(sections) + "\n"
    total_chars = len(re.sub(r"\s+", "", composed))
    mem_chars = len(re.sub(r"\s+", "", mem_text))
    tail_chars = len(re.sub(r"\s+", "", ep_tail))
    chunk_chars = len(re.sub(r"\s+", "", chunk_text))

    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(composed, encoding="utf-8")
        print(
            f"[COMPOSE OK] 已拼装 chunk_{chunk_idx:03d} 创作上下文包 -> {out_path}\n"
            f"-> 总计 {total_chars} 字（记忆/资产: {mem_chars}字 | 上集剧本尾段: {tail_chars}字 | 本块原文: {chunk_chars}字）"
        )
    else:
        print(composed)


def cmd_pack(args):
    work_dir = Path(args.work_dir)
    out_zip = Path(args.out)
    out_zip.parent.mkdir(parents=True, exist_ok=True)
    state = load_json(work_dir / "state.json", {})
    next_idx = int(state.get("next_chunk_index", 1))

    packed_meta = []
    packed_chunks = []
    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name in STATE_FILES:
            p = work_dir / name
            if p.exists():
                zf.write(p, arcname=name)
                packed_meta.append(name)

        if not args.no_chunks:
            chunks_dir = work_dir / "chunks"
            if chunks_dir.exists():
                for ch in sorted(chunks_dir.glob("chunk_*.txt")):
                    m = re.search(r"chunk_(\d+)\.txt$", ch.name)
                    ch_num = int(m.group(1)) if m else 0
                    if args.all_chunks or ch_num >= next_idx:
                        rel = Path("chunks") / ch.name
                        zf.write(ch, arcname=str(rel))
                        packed_chunks.append(str(rel))

    print(
        f"[PACK OK] 已打包 {len(packed_meta)} 个账本文件 + {len(packed_chunks)} 个待续跑切块 -> {out_zip}"
    )


def cmd_unpack(args):
    zip_path = Path(args.zip)
    work_dir = Path(args.work_dir)
    if not zip_path.exists():
        print(f"Error: checkpoint zip not found: {zip_path}", file=sys.stderr)
        sys.exit(1)

    work_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path, "r") as zf:
        for member in zf.namelist():
            if member.startswith("/") or ".." in Path(member).parts:
                raise RuntimeError(f"Unsafe path in checkpoint zip: {member}")
        zf.extractall(work_dir)

    print(f"[UNPACK OK] 已恢复断点存档至：{work_dir}")


def main():
    parser = argparse.ArgumentParser(description="Story memory brief, context composer, and checkpoint manager.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_brief = sub.add_parser("brief", help="Print compact memory brief for the next batch")
    p_brief.add_argument("--work-dir", required=True, help="Working directory containing JSON ledgers")
    p_brief.add_argument("--recent-eps", type=int, default=10, help="Show last N episode summaries (default: 10, 0=all)")
    p_brief.set_defaults(func=cmd_brief)

    p_compose = sub.add_parser("compose", help="Assemble golden-ratio 4-layer context package for a chunk")
    p_compose.add_argument("--work-dir", required=True, help="Working directory containing chunks/ and JSON ledgers")
    p_compose.add_argument("--chunk", type=int, help="Chunk index to compose (default: state.json next_chunk_index)")
    p_compose.add_argument("--recent-eps", type=int, default=10, help="Recent episode summaries to include (default: 10)")
    p_compose.add_argument("--out", "-o", help="Optional output file path (prints to stdout if omitted)")
    p_compose.set_defaults(func=cmd_compose)

    p_pack = sub.add_parser("pack", help="Pack JSON ledgers and remaining chunks into a portable checkpoint zip")
    p_pack.add_argument("--work-dir", required=True, help="Working directory")
    p_pack.add_argument("--out", required=True, help="Output zip path")
    p_pack.add_argument("--no-chunks", action="store_true", help="Exclude chunks/ and pack JSON ledgers only")
    p_pack.add_argument("--all-chunks", action="store_true", help="Include completed chunks in addition to remaining chunks")
    p_pack.set_defaults(func=cmd_pack)

    p_unpack = sub.add_parser("unpack", help="Restore a checkpoint zip into a working directory")
    p_unpack.add_argument("--zip", required=True, help="Input checkpoint zip path")
    p_unpack.add_argument("--work-dir", required=True, help="Target working directory")
    p_unpack.set_defaults(func=cmd_unpack)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
