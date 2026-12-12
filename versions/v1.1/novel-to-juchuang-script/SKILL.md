---
name: novel-to-juchuang-script
description: Convert novels (including large multi-chapter txt/docx files or repeated 15,000-char segments) into structured, visualized, 2026-regulation-compliant AI short drama scripts ready for direct import into Volcengine Juchuang (火山剧创). Use when the user asks to convert a novel to a short drama script (小说转剧本), inspect or slice chapters by season (按章节分季切片), chunk a large novel by word count (按字数切分小说), append new novel segments (分段追加小说), break down novel chapters into episodes (拆集/拆剧本), design viral short-drama pacing and paywall hooks (爆款短剧结构/单集四拍/留存卡点), make dialogue sound natural and voice-differentiated (台词去AI腔/人味/隔墙偷听口语/人物声纹分化), enforce multi-genre spatial and prop blocking (全题材走位防穿帮/道具出处/跨集连戏), weave emotional motif props (情绪母题闭环), audit from a viewer perspective (观众视角终审/双闸门评分卡), check scripts against 2026 short-drama rules (短剧新规/合规自检/平替), clean or validate scripts for 火山剧创, control asset card budgets (控卡省积分/服装锁定/场景归一), or run a batch/checkpointed novel-to-script workflow.
---

# Novel to Juchuang Script（小说转火山剧创剧本 · 工业爆款满血版 · xianyang）

> 版本：xianyang（羡阳）· v1.1 · 工业爆款满血版（**最终交付仍仅输出纯剧本 `.txt`**）

将短篇、分段粘贴或百万字长篇小说改写为可直接导入火山剧创、零穿帮、隔墙偷听级人味、符合 2026 新规的爆款短剧纯文本剧本，配套章节分季切片、三层记忆体检、跨集连戏与双闸门 100 分制终审引擎。

冲突取舍优先级：**合规 > 不穿帮 > 节奏 > 文采**。
参考手册（按需读取）：
- `references/hit_drama_structure.md`：单集四拍、留存漏斗、台词/声纹、景别/走位/画幅、资产控卡与 2026 合规（下文以 `§` 引用）
- `references/human_dialogue_bible.md`：全题材隔墙偷听口语、4 条走位防穿帮正反例、情绪母题 5 步模板
- `references/genre_playbooks.md`：6 大爆款赛道（都市家庭/职场商战/婚恋独立/古装权谋/年代致富/末世悬疑）专属打法与避雷配方（只读当前题材段）

## When to Use

- 短篇、多次粘贴片段或整本 `.txt`/`.docx` 转火山剧创剧本；长篇章节体检与分季切片；拆集、卡点、去 AI 腔、声纹分化、去成语、合规平替、走位防穿帮清洗、剧本精修或断点续跑。
- Windows 无 `python3` 时依次改用 `python` 或 `uv run --no-project python -X utf8`。

## Steps

### 0. 确认画幅与题材赛道
新项目未说明时，先确认 **竖屏 9:16**（主流手机短剧，多近景/纵向构图，见 `§8.4`）还是 **横屏 16:9**（多中景/横向群像）；长篇多季小说先跑 `--list-chapters` 与用户定好首季章节范围（如 1–60 章拆 60 集），已有说明则直接执行。

### 1. 章节体检、切块/分季切片、追加或恢复断点（≤ 4,000 字短篇可跳过）
严禁把多章或整本小说直接塞进上下文：

```bash
# 长篇先看章节字数与建议分季切点（只读不落盘）
python3 scripts/chunk_novel.py --input novel.txt --list-chapters

# 按季切片切块，保留 180 字重叠（自动识别 UTF-16/UTF-8/GB18030/.docx）
python3 scripts/chunk_novel.py --input novel.txt --out-dir work_juchuang --chapter-range 1-60 --target-chars 3500 --overlap-chars 180

# 追加新片段：顺延块号，保留已有台账
python3 scripts/chunk_novel.py --input segment_02.txt --out-dir work_juchuang --append

# 新会话断点续跑
python3 scripts/memory_checkpoint.py unpack --zip checkpoint.zip --work-dir work_juchuang
```

### 2. 组装批量上下文、合规自检与分集蓝图
先读 `references/hit_drama_structure.md`、`references/human_dialogue_bible.md`，并按当前题材读 `references/genre_playbooks.md` 对应章节。长篇**每批处理 3～5 块**（约 5～8 集）；40 集以上新写或整剧精修先出 **3 集样板**（第 1 集开场 + 中段转折 + 大反杀）由用户定调后再推全剧：

```bash
# 单块或多块批量拼装 4 层黄金上下文包
python3 scripts/memory_checkpoint.py compose --work-dir work_juchuang --chunks 1-3 --out work_juchuang/batch_context.txt
```

1. **合规三档自检（§10–§11）**：一档红线立即停下说明原因并给选项，**不悄悄硬改**；二/三档按 `§11` 平替并在蓝图注明；未证实传闻不当规则。
2. **爆款结构与留存漏斗（§3.1–§3.2、§4–§5）**：
   - 第 1 集可在 0～5s 用强冲突冷开场，若短切回几分钟前必须按 `§3.1` 独立开场次标注，切回当下从断点续演零重播；第 2 集起一律冲突正叙；
   - 紧盯平台留存坐标（EP01 3s/15s/30s、EP03 首高潮、EP08–12 强钩子、EP25–30 首次大翻盘）；
   - 去圣母隐瞒改反派信息差骗局；重大反杀优先「放钩引反派互咬→亮铁证收网」；长剧设 1 个可视觉计数的情绪母题道具记入 `story_memory.json` 的 `motif_prop` 贯穿至结局收口。
3. **单集四拍蓝图与资产控卡（§1–§2、§9.6）**：
   - 延续 `last_episode_number + 1`，确定唯一核心冲突与 1～2 个场次（同空间不拆场，上限 3 场）；
   - 第 2 集起在**场次 1 现场演完上集卡点**（承接 `last_episode_tail`），禁跳过；
   - 第 2～4 拍：有因果加压 → 用证据/能力小回报并核对 `open_loops` 回收 → 顶点硬切留扣（禁非结局软收尾）；
   - 控制场景与造型卡总数（`§9.6`），同空间归一名、同衣微调放逗号后，省去 30%–50% 无效生图成本。

### 3. 改写纯视觉剧本（每次展开 1～2 集）

- **零心理描写**：内心活动全转微表情、动作、道具或环境特写；`(OS)` 每集 ≤ 4 句，须叠在有动作的画面上。
- **台词、声纹与镜头规范**：
  - 按 `§7`（一人一嗓、四维声纹分化防全员共用一张嘴、潜台词优先、隔墙偷听级真人口语、禁排比金句/顿号PPT自我总结/文书全称念白/说破潜台词、配音防歧义，单句建议 ≤ 15 字上限 20 字，不硬省「的」与逗号）；
  - 表演括号 `角色名（……）：` **硬上限 ≤ 16 字**（写可执行的短小动作，长动作独立拆为 `△` 行，防剧创解析丢失配音）；
  - 按 `§8`（新场前 2 镜立空间、阶梯切景、特写不连用、一镜一主体、按 9:16 或 16:9 调度、`△` 与括号禁四字成语、`△` 画面文字不加引号，严格落实 `§8.3` 四条走位与道具出处铁律防瞬移穿帮，单场避免连续 ≥ 8 句纯对白站桩戏）。
- **资产锁与避雷（§9、§11.2）**：`本集人物：` 纯全名；每场 `人物：` 列全本场出镜与说话角色并带全剧唯一造型名，如 `林婉（造型A-洗白棉裙，微湿）`；场内零换装；跨集 `紧接上集` 须与上集尾场服装完全一致；道具只写实物且逐字一致；动作行用全名禁模糊代词；源头避开人民币画面、军警/军绿制式服、真实号牌隐私、真实品牌与 App Logo 画面、烟酒特写。
- **时长核算（不按总字数）**：
  - 公式：`对白时长（纯台词字数 ÷ 4.2 + 对白句数 × 0.45）+ 画面动作时长（△ 条数 × 2.5）`（场次头、造型、道具、表演括号计 0 秒；紧跟 `△` 的 `(OS)` 不重复累加）。
  - 目标 **70～150 秒**（硬底线 **≥ 60 秒**）；参考配比：纯台词 180～420 字（14～32 句）+ `△` 8～16 条；单条 `△` 建议 ≤ 40 字（警告线 45 字），不夹对白，台词不加外层引号。
- **纯文本格式（禁用 `**`/`#`/`-`/`>`，不留裸露叙述句）**：

```text
第1集
本集人物：许晴、周建国
本集核心道具：蓝皮账本、计算器

场次1
场景：夜/内 和顺社区药店
人物：许晴（造型A-白色药店工作服）、周建国（造型A-藏青夹克）
△ 中景：和顺社区药店柜台后，许晴穿着白色药店工作服，一页页翻蓝皮账本。
△ 特写：蓝皮账本上一行数字被涂改液盖住，又重新写过。
△ 近景：许晴拿起计算器按了两遍，手指停住。
△ 中景：卷帘门被拉起一半，周建国弯腰钻进药店。
周建国（拍掉肩上的雨）：还没走啊？门我来锁。
许晴（合上蓝皮账本）：周叔，三号进的阿莫西林，是四十盒吧？
周建国（转身去拿拖把）：都多少天了，谁记得。
许晴：账上写的四十。库里只有二十二。
△ 近景：周建国握拖把的手停住，背对着许晴。
周建国：……小许，你来几个月了？
```

### 4. 更新台账、一键双闸门校验与打包断点

1. 可先用 `sync-bible` 自动排查新增角色/场景/道具，再人工补齐 `asset_bible.json` 的 ≥ 2 个原创脸部特征（禁写像明星）与 `voices` 声纹档案：

```bash
python3 scripts/memory_checkpoint.py sync-bible --script draft_batch.txt --bible work_juchuang/asset_bible.json
```

2. 更新 `story_memory.json`（`episode_summaries` 每集 1 句，满 10 集压成 100 字 `arc_summaries`；覆盖 `character_states`；维护 `open_loops`/`resolved_loops` 与 `motif_prop`）及 `state.json`（`next_chunk_index`、`carryover_tail`、`completed_chunks`）。
3. 跑**一键双闸门终审**（同步清洗并自动保存 `last_episode_tail`/`active_outfits`/`last_episode_number`）与台账体检：

```bash
python3 scripts/qa_pipeline.py --input draft_batch.txt --output juchuang_ready.txt --bible work_juchuang/asset_bible.json --save-tail work_juchuang/state.json --strict-assets
python3 scripts/memory_checkpoint.py doctor --work-dir work_juchuang
```

   - Gate 1 `[ERROR]` 与 Gate 2 `[P0]` 必改重跑；`[WARN]`/`[P1]` 逐条判断合理保留或优化。
4. 打包跨会话断点：

```bash
python3 scripts/memory_checkpoint.py pack --work-dir work_juchuang --out checkpoint_latest.zip
```

### 5. 收口交付（仅出纯剧本）

1. **大剧本精修与全剧双闸门终审（§12.1）**：40 集以上整剧精修先出 **3 集代表样板**定调，确认后分批推进；合稿后执行全剧双闸门评分卡校验（目标 **S 级 ≥ 90 分、0 ERROR、0 P0**），并补一轮纯观众视角终审排查憋屈雷点、留存跌落点与低成本洗白：

```bash
# 一键双闸门终审 + 100分五维评分卡 + 资产成本面板（--motif 可选，支持逗号分隔多词）
python3 scripts/qa_pipeline.py --input work_juchuang/全剧草稿.txt --output 交付/全剧合并终稿.txt --bible work_juchuang/asset_bible.json --strict --strict-assets --motif <母题关键词> --show-amounts

# 如需单独细查某项，也可直接调用 scripts/validate_and_clean.py 或 scripts/deep_audit.py --show-voices
```

2. **仅交付纯剧本（§12）**：最终交付目录只放 `全剧合并终稿.txt`，**不生成**分批包、证明材料、台词朗读稿或《视觉风格与导入指南》（中间质检报告若落盘，仅放在 `work_juchuang/`）。
3. 简短总结：已完成集数与剩余块数、双闸门五维评分与资产规模、保留的 `[WARN]` 及原因、未回收伏笔、合规平替记录。

> 本 skill 只产出纯剧本文件（`.txt`），不生成多余交付文档，严禁自动调用任何付费生图/生视频接口。

## Gotchas

- **重叠 180 字 + 尾段接戏**：切块只是安全喂入，分集按第 4 拍卡点切，用 `last_episode_tail` 接戏防重复改写；跨集 `紧接上集` 服装必须逐字一致。
- **卡点必须现演、场次越少越稳**：严禁跨集跳过悬念用台词交代；同空间不拆场；`△` ≥ 8 且禁连续 ≥ 8 句纯对白站桩戏。
- **表演括号 ≤ 16 字 + 画面文字去引号**：长表演括号必须拆成独立 `△` 行，否则剧创极易误判说话人或丢失配音；`△` 里拍纸条/屏幕/横幅文字直接写内容不加双引号。
- **资产逐字统一与控卡**：造型名、场景名、道具名差一个字都会让剧创多建资产卡烧积分；同衣微调放逗号后（如 `造型A-浅灰居家衫，微湿`）。
- **走位防瞬移（§8.3）**：每场首镜锚定空间与初始站位、手持道具；跨房间/跨院区移动必写轨；道具出手必有入场或出处；室内切窗外/楼下须经窗边/阳台/推窗衔接。
