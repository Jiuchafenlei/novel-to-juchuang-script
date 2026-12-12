#!/usr/bin/env python3
"""Split large Chinese novels (.txt/.docx) into paragraph-aligned chunks with 180-char overlap,
manifest index, global asset bible, three-layer story memory (with arc compression), and checkpoint state.
Supports --append mode for feeding sequential 15,000-char segments seamlessly.

Edition: xianyang (羡阳)
"""

import argparse
import json
import re
import sys
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

CHAPTER_RE = re.compile(
    r"^(?:"
    r"(?:正文\s*)?[【\[（(]?\s*第\s*[0-9一二三四五六七八九十百千万零两]+\s*[章节回卷部集][】\]）)]?.*"
    r"|\d{2,4}[\s\.、\-:：]+\S.*"
    r"|Chapter\s+\d+.*"
    r")$",
    re.IGNORECASE,
)

NOISE_LINE_RE = re.compile(
    r"^(?:"
    r"(?:PS|P\.S\.|作者的话|作者有话说)\s*[:：].*"
    r"|[（(\[【]?\s*(?:本章完|未完待续|待续|完结感言)\s*[）)\]】]?[。！!]*"
    r"|.*(?:求月票|求推荐票|求追读|求催更|求收藏|求订阅|感谢.{0,12}打赏).*"
    r")$",
    re.IGNORECASE,
)


def read_novel_text(path: Path) -> tuple[str, str]:
    """Read .txt (with encoding auto-detection) or .docx into plain text."""
    suffix = path.suffix.lower()
    if suffix == ".docx":
        try:
            with zipfile.ZipFile(path, "r") as zf:
                xml_bytes = zf.read("word/document.xml")
            root = ET.fromstring(xml_bytes)
            ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
            paragraphs = []
            for p in root.findall(".//w:p", ns):
                texts = [t.text for t in p.findall(".//w:t", ns) if t.text]
                line = "".join(texts).strip()
                if line:
                    paragraphs.append(line)
            return "\n".join(paragraphs), "docx-xml"
        except Exception as exc:
            raise RuntimeError(f"无法解析 docx 文件：{exc}") from exc

    raw = path.read_bytes()
    for enc in ("utf-8-sig", "utf-8", "gb18030", "gbk", "big5"):
        try:
            return raw.decode(enc), enc
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace"), "utf-8-replace"


def is_noise_paragraph(p: str) -> bool:
    """Filter short web-novel author notes and end-of-chapter filler lines."""
    return len(p) <= 60 and bool(NOISE_LINE_RE.match(p))


def extract_overlap(text: str, overlap_chars: int) -> str:
    """Take the trailing overlap_chars snapped cleanly to a sentence boundary."""
    if overlap_chars <= 0 or not text:
        return ""
    tail = text[-overlap_chars:]
    match = re.search(r"[。！？!?\n]", tail)
    if match and len(tail) - match.end() >= 40:
        return tail[match.end():].strip()
    return tail.strip()


def extract_chunk_body(chunk_path: Path) -> str:
    """Read only the main body of an existing chunk file (excluding its overlap header)."""
    if not chunk_path.exists():
        return ""
    raw = chunk_path.read_text(encoding="utf-8")
    m = re.search(r"【本块正文（chunk_\d+）】\n", raw)
    return raw[m.end():].strip() if m else raw.strip()


def chunk_paragraphs(paragraphs: list[str], target_chars: int, max_chars: int):
    """Group paragraphs into soft word-count chunks respecting chapter & paragraph boundaries."""
    chunks = []
    buf = []
    buf_len = 0
    current_chapter = "序章/开头"
    chunk_chapters = []
    filtered_noise = 0

    def flush():
        nonlocal buf, buf_len, chunk_chapters
        if not buf:
            return
        body = "\n".join(buf).strip()
        chunks.append({
            "body": body,
            "char_count": len(re.sub(r"\s+", "", body)),
            "chapters": list(dict.fromkeys(chunk_chapters)) or [current_chapter],
        })
        buf = []
        buf_len = 0
        chunk_chapters = []

    for para in paragraphs:
        p = para.strip()
        if not p:
            continue
        if is_noise_paragraph(p):
            filtered_noise += 1
            continue

        is_chapter = bool(CHAPTER_RE.match(p)) and len(p) <= 45
        if is_chapter:
            if buf_len >= int(target_chars * 0.6):
                flush()
            current_chapter = p

        p_len = len(re.sub(r"\s+", "", p))

        if buf and (buf_len + p_len > max_chars):
            flush()

        if p_len > max_chars:
            sentences = re.split(r"(?<=[。！？!?])", p)
            sub = ""
            for sent in sentences:
                if len(sub) + len(sent) > target_chars and sub:
                    buf.append(sub)
                    buf_len += len(re.sub(r"\s+", "", sub))
                    chunk_chapters.append(current_chapter)
                    flush()
                    sub = sent
                else:
                    sub += sent
            if sub:
                buf.append(sub)
                buf_len += len(re.sub(r"\s+", "", sub))
                chunk_chapters.append(current_chapter)
        else:
            buf.append(p)
            buf_len += p_len
            chunk_chapters.append(current_chapter)

        if buf_len >= target_chars:
            flush()

    flush()
    return chunks, filtered_noise


def main():
    parser = argparse.ArgumentParser(
        description="Pre-chunk or append a novel (.txt/.docx) for batch Volcengine Juchuang conversion."
    )
    parser.add_argument("--input", "-i", required=True, help="Path to source novel or segment (.txt or .docx)")
    parser.add_argument("--out-dir", "-o", required=True, help="Working directory for chunks and state")
    parser.add_argument("--target-chars", type=int, default=3500, help="Target chars per chunk (default: 3500)")
    parser.add_argument("--max-chars", type=int, default=4500, help="Hard max chars per chunk (default: 4500)")
    parser.add_argument("--overlap-chars", type=int, default=180, help="Context overlap chars from previous chunk (default: 180)")
    parser.add_argument("--append", action="store_true", help="Append new segment chunks to an existing project without resetting ledgers")
    parser.add_argument("--force", action="store_true", help="Overwrite existing chunks/manifest even if progress exists")
    args = parser.parse_args()

    input_path = Path(args.input)
    if not input_path.exists():
        print(f"Error: input file not found: {input_path}", file=sys.stderr)
        sys.exit(1)

    out_dir = Path(args.out_dir)
    chunks_dir = out_dir / "chunks"
    manifest_path = out_dir / "manifest.json"
    state_path = out_dir / "state.json"

    existing_manifest = None
    start_idx = 1
    prev_body = ""

    if args.append and manifest_path.exists():
        existing_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        prev_count = int(existing_manifest.get("chunk_count", 0))
        start_idx = prev_count + 1
        if prev_count > 0:
            prev_chunk_path = chunks_dir / f"chunk_{prev_count:03d}.txt"
            prev_body = extract_chunk_body(prev_chunk_path)
    elif state_path.exists() and not args.force and not args.append:
        try:
            existing_state = json.loads(state_path.read_text(encoding="utf-8"))
            if existing_state.get("completed_chunks") or existing_state.get("last_episode_number", 0) > 0:
                print(
                    f"Error: {out_dir} 已存在运行进度（已完成 {existing_state.get('last_episode_number', 0)} 集），"
                    "为防止切块编号错位已阻止覆盖。若要追加新片段请使用 --append，若确定重切请使用 --force。",
                    file=sys.stderr,
                )
                sys.exit(3)
        except Exception:
            pass

    text, encoding = read_novel_text(input_path)
    paragraphs = [line.strip() for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n") if line.strip()]

    new_chunks, filtered_noise = chunk_paragraphs(paragraphs, args.target_chars, args.max_chars)
    new_chars = sum(ch["char_count"] for ch in new_chunks)

    chunks_dir.mkdir(parents=True, exist_ok=True)
    if args.force and not args.append:
        for old in chunks_dir.glob("chunk_*.txt"):
            old.unlink()

    new_manifest_chunks = []
    for offset, ch in enumerate(new_chunks):
        idx = start_idx + offset
        filename = f"chunk_{idx:03d}.txt"
        chunk_path = chunks_dir / filename
        overlap = extract_overlap(prev_body, args.overlap_chars) if prev_body else ""
        if overlap:
            file_content = (
                f"【前情衔接（仅供理解上下文，勿重复改写）】\n{overlap}\n\n"
                f"【本块正文（chunk_{idx:03d}）】\n{ch['body']}\n"
            )
        else:
            file_content = f"【本块正文（chunk_{idx:03d}）】\n{ch['body']}\n"
        chunk_path.write_text(file_content, encoding="utf-8")
        prev_body = ch["body"]

        new_manifest_chunks.append({
            "index": idx,
            "file": str(Path("chunks") / filename),
            "char_count": ch["char_count"],
            "chapters": ch["chapters"],
            "estimated_episodes": max(1, round(ch["char_count"] / 2000)),
        })

    if existing_manifest is not None:
        all_chunks = existing_manifest.get("chunks", []) + new_manifest_chunks
        appended = existing_manifest.get("appended_sources", [])
        appended.append({"source_file": str(input_path), "added_chunks": len(new_manifest_chunks), "added_chars": new_chars})
        manifest = {
            **existing_manifest,
            "total_chars": existing_manifest.get("total_chars", 0) + new_chars,
            "filtered_noise_lines": existing_manifest.get("filtered_noise_lines", 0) + filtered_noise,
            "chunk_count": len(all_chunks),
            "estimated_total_episodes": sum(c["estimated_episodes"] for c in all_chunks),
            "appended_sources": appended,
            "chunks": all_chunks,
        }
    else:
        manifest = {
            "source_file": str(input_path),
            "detected_encoding": encoding,
            "total_chars": new_chars,
            "filtered_noise_lines": filtered_noise,
            "chunk_count": len(new_manifest_chunks),
            "target_chars": args.target_chars,
            "overlap_chars": args.overlap_chars,
            "estimated_total_episodes": sum(c["estimated_episodes"] for c in new_manifest_chunks),
            "chunks": new_manifest_chunks,
        }

    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    bible_path = out_dir / "asset_bible.json"
    if not bible_path.exists():
        bible_path.write_text(
            json.dumps({"characters": {}, "props": {}, "locations": {}, "voices": {}}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    memory_path = out_dir / "story_memory.json"
    if not memory_path.exists():
        memory_path.write_text(
            json.dumps(
                {
                    "arc_summaries": [],
                    "episode_summaries": [],
                    "character_states": {},
                    "open_loops": [],
                    "resolved_loops": [],
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

    if not state_path.exists():
        state_path.write_text(
            json.dumps(
                {
                    "next_chunk_index": 1,
                    "last_episode_number": 0,
                    "last_episode_tail": "",
                    "active_outfits": {},
                    "carryover_tail": "",
                    "completed_chunks": [],
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

    if existing_manifest is not None:
        end_idx = start_idx + len(new_manifest_chunks) - 1
        print(
            f"[APPEND OK] 追加片段：{input_path.name}（编码: {encoding}，新增有效字数: {new_chars}，过滤噪音行: {filtered_noise}）\n"
            f"-> 新增 chunk_{start_idx:03d} 至 chunk_{end_idx:03d}（累计 {manifest['chunk_count']} 块），已保留原资产表与记忆进度。"
        )
    else:
        print(
            f"[CHUNK OK] 源文件：{input_path.name}（编码: {encoding}，有效字数: {new_chars}，已过滤噪音行: {filtered_noise}）\n"
            f"-> 已切分为 {len(new_manifest_chunks)} 块（预估约 {manifest['estimated_total_episodes']} 集），"
            f"并初始化 asset_bible.json / story_memory.json / state.json，目录：{out_dir}"
        )


if __name__ == "__main__":
    main()
