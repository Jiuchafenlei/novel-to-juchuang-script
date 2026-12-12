---
name: novel-to-juchuang-script
description: Convert novels (including large multi-chapter txt/docx files or repeated 15,000-char segments) into structured, visualized AI short drama scripts ready for direct import into Volcengine Juchuang (火山剧创). Use when the user asks to convert a novel to a short drama script (小说转剧本), chunk a large novel by word count (按字数切分小说), append new novel segments (分段追加小说), break down novel chapters into episodes (拆集/拆剧本), design viral short-drama pacing and hooks (爆款短剧结构/单集四拍/卡点), clean or validate scripts for 火山剧创, fix psychological prose into shootable visual shots, or run a batch/checkpointed novel-to-script workflow.
---

# Novel to Juchuang Script

Programmatically convert short, multi-segment, or book-length novels into viral-paced, clean, fully visualized plain-text scripts that parse reliably in Volcengine Juchuang (火山剧创) for asset extraction and storyboard generation, with compressed three-layer plot memory, script-to-script tail handoff, and cross-session checkpointing.

## When to Use

- The user wants to convert novel chapters, repeated 15,000-char pastes, or large novel files (`.txt` or `.docx`) into AI short drama scripts.
- The user mentions 火山剧创, 拆剧本, 按字数切小说, 爆款短剧结构, 景别衔接, 剧本解析错乱, 分镜画面感差, AI 短剧节奏卡点, or 断点续跑.
- The user wants to clean, standardize, audit, or batch-export draft scripts before importing into 火山剧创, or resume from a previous checkpoint `.zip`.

## Steps

### 1. Pre-Chunk, Append Segment, or Restore Checkpoint (Skip Only for Short Snippets Under 4,000 Chars)

Never load a multi-chapter or book-length novel directly into chat context.

- **New large novel**: Split the file on disk into word-count blocks aligned to chapter and paragraph boundaries (keep `--overlap-chars 180` to prevent duplicate rewriting of already-adapted plot):

```bash
python3 scripts/chunk_novel.py --input novel.txt --out-dir work_juchuang --target-chars 3500 --overlap-chars 180
```

- **Appending a new pasted segment (e.g., feeding another 15,000 chars later)**: Use `--append` so new chunks continue numbering seamlessly from the previous last chunk while preserving all existing ledgers:

```bash
python3 scripts/chunk_novel.py --input segment_02.txt --out-dir work_juchuang --append
```

- **Resuming in a new chat session**: Restore a previously exported checkpoint `.zip` directly (it already includes all remaining uncompleted chunks and JSON ledgers):

```bash
python3 scripts/memory_checkpoint.py unpack --zip checkpoint.zip --work-dir work_juchuang
```

`chunk_novel.py` auto-detects `UTF-8`, `GB18030`, and `GBK` for `.txt` files, parses `.docx` natively, recognizes standard and web-novel chapter headings, filters author-note noise lines (`PS/求月票/本章完`), refuses to overwrite an active project unless `--force` or `--append` is passed, and initializes `chunks/`, `manifest.json`, `asset_bible.json`, `state.json` (with `last_episode_tail`), and `story_memory.json` (with `arc_summaries`).

### 2. Compose the Golden Context Package (~4,500 to 6,000 Chars) and Plan the Batch

Read `references/hit_drama_structure.md` to apply the genre playbook, macro 5-stage emotional curve, single-episode 4-beat structure, exposition/environment 4-tier triage, and shot-scale transition rules. For multi-chunk novels, process **3 to 5 chunks per batch** (about 5 to 8 episodes per high-quality generation pass).

1. Before drafting a chunk, run `compose` to assemble the 4-layer context package (compressed memory + asset bible, last 6 lines of the previous finalized episode script for seamless shot/hook handoff, carryover tail + 180-char overlap, and the current chunk body):

```bash
python3 scripts/memory_checkpoint.py compose --work-dir work_juchuang --out work_juchuang/batch_context.txt
```

2. Ensure the first episode of a new chunk opens within 5 seconds by directly answering the cliffhanger and shot anchor in `last_episode_tail`.
3. Apply novel-to-drama structural surgery and the **Exposition & Environment 4-Tier Triage** (cut ~50% irrelevant lore, compress ~25% environment into scene assets + 1 establishing shot, fold ~15% rules/backstory into sharp conflict dialogue, keep <=10% essential rules as <=15-char `(OS)` overlaid on active visuals).
4. Build a concise **4-beat episode blueprint** for each episode in the batch:

- Episode number (continuing from `last_episode_number + 1`), macro arc stage, and core conflict (1 conflict per episode)
- **Beat 1 (0 to 5s Hook)**: High-contrast conflict line or shocking visual opening (never waking up, walking, or exposition)
- **Beat 2 (5 to 55s Escalation)**: Antagonist or environment presses harder; build audience frustration
- **Beat 3 (55 to 105s Micro-Payoff)**: Small counterattack, reveal, or emotional release (check `open_loops` for due payoffs)
- **Beat 4 (Final 10 to 15s Cliffhanger)**: Hard cut at peak tension or surprise; pass the mandatory self-check: "观众凭什么点下一集？" (save unfinished chunk tail to `carryover_tail` in `state.json`)
- Canonical characters and key props (reusing exact names from `asset_bible.json`)

### 3. Rewrite Each Episode into Pure Visual Script Format

Expand 1 to 2 episodes per pass following five strict rules:

- **Zero psychological prose**: Remove all unfilmable internal states (such as 心里想, 暗自盘算, 感到愤怒, 内心一沉, 回忆起). Translate every emotion into visible micro-expressions, concrete physical actions, and prop or environment close-ups. Allow at most 2 voiceover `(OS)` lines per episode, each under 15 characters and overlaid on active visual shots.
- **Unified asset naming and scene-level outfit lock (场次级服装锁定)**: Keep `本集人物：` as clean canonical full names (no parentheses) so asset extraction stays clean. Under every `场次`, lock each character's exact outfit and continuity state in `人物：` (e.g., `林婉（造型A-洗白棉裙，微湿）、顾沉（造型A-深灰西装）`), mark continuous cross-episode scenes in `场景：` (e.g., `（紧接上集，服装与上集一致）` or `（次日换装）`), and echo the lead's outfit keyword in the scene's first `△` line. Always use canonical full names in action lines and never substitute ambiguous pronouns (他, 她, 那人, 对方, 少女, 男人).
- **Smooth shot-scale transitions (景别衔接)**: Establish spatial layout within the first 2 shots of every new scene using `全景` or `中景`. Step smoothly along `全景 <-> 中景 <-> 近景 <-> 特写` (avoid unmotivated `全景 <-> 特写` hard jumps). Never place two `特写` shots back-to-back, keep 1 visual subject per `△` shot, and leave routine transitional `△` lines without a forced shot-scale label so Volcengine Juchuang's storyboard Agent can pace camera moves naturally.
- **Viral pacing and visual shot budget**: Target **650 to 950 total characters** per episode (80 to 120 seconds of video), with **260 to 420 effective spoken characters** and at least **8 visual action lines (`△`)** so the episode never turns into static talking heads. Limit each episode to at most 3 scenes. Keep `△` action lines under 35 characters and never embed dialogue inside `△` lines. Keep spoken lines punchy (**15 characters preferred, max 20 characters**), with no outer quotation marks.
- **Plain-text structure (no Markdown)**: Output raw plain text with no `**`, `#`, `-`, or `>` symbols. Every body line must be either a `△` action line or a `角色名（情绪）：台词` dialogue line; never leave bare novel narration lines. Follow this exact template:

```text
第1集
本集人物：林婉、顾沉
本集核心道具：碎屏的黑色手机、泛黄的离婚协议书

场次1
场景：日/内 顾氏集团总裁办公室（紧接上集，服装与上集一致）
人物：林婉（造型A-洗白棉裙）、顾沉（造型A-深灰西装）
△ 中景：顾氏办公室落地窗前，林婉攥紧离婚协议书大步走到顾沉办公桌前。
△ 近景：林婉眼眶泛红，把离婚协议书重重拍在办公桌上。
林婉（眼神冰冷）：签字吧，顾总。
△ 特写：顾沉修长的手指按住协议书，缓缓推回林婉面前。
顾沉（嘴角微扬）：你确定现在谈条件？
```

### 4. Update Memory Ledgers, Validate Scripts, Record Tail, and Pack Checkpoint

After drafting the batch:

1. Update `asset_bible.json` with new characters, props, and recurring locations (keep descriptions as short visual tags).
2. Update `story_memory.json` with:

- `episode_summaries`: Append 1 concise sentence per newly written episode (`{"ep": 1, "summary": "..."}`). Every 10 older episodes, compress them into a 100-char entry in `arc_summaries` (`{"range": "1-10", "summary": "..."}`) so `compose` stays lean at episode 80+.
- `character_states`: Overwrite each key character's current status, allegiance, injuries, or relationship changes.
- `open_loops` / `resolved_loops`: Add newly planted foreshadowing (`{"id": "L1", "ep": 2, "detail": "..."}`) and move paid-off loops to `resolved_loops`.

3. Update `state.json` (`next_chunk_index`, `carryover_tail`, `completed_chunks`).
4. Run programmatic cleaning, asset-bible cross-check, viral pacing QA, shot-transition linting, real-episode-numbered export, and automatic `last_episode_tail`, `active_outfits`, and `last_episode_number` recording via `--save-tail`:

```bash
python3 scripts/validate_and_clean.py --input draft_batch.txt --output juchuang_ready.txt --bible work_juchuang/asset_bible.json --save-tail work_juchuang/state.json --pack-size 10 --pack-dir packs/
```

Fix any flagged errors or warnings and re-run until clean.

5. Pack a portable cross-session checkpoint archive (automatically bundles all JSON ledgers plus remaining uncompleted chunks):

```bash
python3 scripts/memory_checkpoint.py pack --work-dir work_juchuang --out checkpoint_latest.zip
```

### 5. Deliver Import-Ready Files and Checkpoint

Present the cleaned `.txt` script file(s) ready for direct upload into 火山剧创 and (for multi-batch novels) the `checkpoint_latest.zip` archive, along with a concise summary of completed episodes, QA status, active open loops, and remaining chunks.

## Gotchas

- **Keep novel overlap short (180 chars) and rely on `last_episode_tail`**: Large novel overlaps cause LLMs to rewrite already-adapted scenes; script-to-script handoff via the last 6 finalized script lines prevents plot repetition.
- **Never hard-cut fixed word counts into episodes**: Word-count chunking is for safe LLM ingestion; final episode cuts must always follow Beat-4 cliffhangers, passing leftover tails to the next chunk.
- **Avoid talking-head scripts and narration dumps**: Never turn background lore into static narrator lectures; follow the 4-tier exposition triage and keep `△` visual beats >= 8.
- **Do not over-label every shot scale**: Label establishing shots, emotional beats, and key prop close-ups, and leave routine transitional actions unlabeled so Juchuang's storyboard Agent does not fight rigid camera overrides.
- **Compliance reminder**: Flag sensitive or restricted themes early at the blueprint stage, and remind teams that AI-generated short dramas require visible AI disclosure labels per episode under 2026 regulations.
