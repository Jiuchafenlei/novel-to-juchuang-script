---
name: novel-to-juchuang-script
description: Convert novels (including large multi-chapter txt/docx files or repeated 15,000-char segments) into structured, visualized, 2026-regulation-compliant AI short drama scripts ready for direct import into Volcengine Juchuang (火山剧创). Use when the user asks to convert a novel to a short drama script (小说转剧本), chunk a large novel by word count (按字数切分小说), append new novel segments (分段追加小说), break down novel chapters into episodes (拆集/拆剧本), design viral short-drama pacing and hooks (爆款短剧结构/单集四拍/卡点), make dialogue sound natural (台词去AI腔/人味), check scripts against 2026 short-drama rules (短剧新规/合规自检/平替), clean or validate scripts for 火山剧创, fix psychological prose into shootable visual shots, prevent asset continuity errors (防穿帮/服装锁定/场景归一), or run a batch/checkpointed novel-to-script workflow.
---

# Novel to Juchuang Script（小说转火山剧创剧本 · 纯剧本精简版 · xianyang）

> 版本：xianyang（羡阳）· v0.8 · 纯剧本精简版（仅输出纯剧本 `.txt`）

将短篇、分段粘贴或整本小说改写为可被火山剧创稳定解析的纯文本短剧剧本，配套三层记忆、尾段接戏与断点续跑。
冲突取舍优先级：**合规 > 不穿帮 > 节奏 > 文采**。细则与对照例见 `references/hit_drama_structure.md`（下文以 `§` 引用）。

## When to Use

- 小说章节、多次粘贴片段或整本 `.txt`/`.docx` 转 AI 短剧剧本；拆集、节奏卡点、去 AI 腔、去成语、合规平替、防穿帮清洗或断点续跑。
- Windows 无 `python3` 时依次改用 `python` 或 `uv run --no-project python`。

## Steps

### 0. 确认画幅
新项目未说明画幅时，先问用户选 **横屏 16:9**（多双人中景/环境交代）还是 **竖屏 9:16**（多近景/纵向构图）；已有说明则直接执行。

### 1. 切块、追加或恢复断点（≤ 4,000 字短篇可跳过）
严禁把多章或整本小说直接塞进上下文：

```bash
# 新长篇：按章节/段落切块，保留 180 字重叠（自动识别编码与 .docx，生成台账）
python3 scripts/chunk_novel.py --input novel.txt --out-dir work_juchuang --target-chars 3500 --overlap-chars 180

# 追加新片段：顺延块号，保留已有台账
python3 scripts/chunk_novel.py --input segment_02.txt --out-dir work_juchuang --append

# 新会话断点续跑
python3 scripts/memory_checkpoint.py unpack --zip checkpoint.zip --work-dir work_juchuang
```

### 2. 组装上下文、合规自检与分集蓝图
先读 `references/hit_drama_structure.md`。长篇**每批处理 3～5 块**（约 5～8 集）：

```bash
python3 scripts/memory_checkpoint.py compose --work-dir work_juchuang --out work_juchuang/batch_context.txt
```

1. **合规三档自检（§10–§11）**：一档红线立即停下说明原因并给选项，**不悄悄硬改**；二/三档按 §11 平替并在蓝图注明；未证实传闻不当规则。
2. **结构手术（§4–§5）**：冲突点正叙开场（不照搬插叙），合并注水章节，背景按四分法处理。
3. **单集四拍蓝图（§1–§3）**：
   - 延续 `last_episode_number + 1`，确定唯一核心冲突与 1～2 个场次（同空间不拆场，上限 3 场）。
   - 第 1 拍（0～5s）：第 1 集反差/危机开场；第 2 集起在**场次 1 现场演完上集卡点**（承接 `last_episode_tail`），禁跳过。
   - 第 2～4 拍：有因果加压 → 用证据/能力小回报并核对 `open_loops` 回收 → 顶点硬切留扣；未拆完尾巴记入 `carryover_tail`。
   - 季终阶段收口按 §3 自然留钩子；有更优收口先提建议由用户定夺。资产名沿用 `asset_bible.json`。

### 3. 改写纯视觉剧本（每次展开 1～2 集）

- **零心理描写**：内心活动全转微表情、动作、道具或环境特写；`(OS)` 每集 ≤ 4 句，须叠在有动作的画面上。
- **台词与镜头规范**：按 §7（一人一嗓、潜台词、禁 AI/功能腔、配音防歧义，单句建议 ≤ 15 字上限 20 字，不硬省「的」与逗号）与 §8（新场前 2 镜立空间、阶梯切景、特写不连用、一镜一主体、`△` 与括号禁四字成语，改用「部位+动作+朝向/幅度」白话）。
- **资产锁与避雷（§9、§11.2）**：`本集人物：` 纯全名；每场 `人物：` 列全本场出镜与说话角色并带全剧唯一造型名，如 `林婉（造型A-洗白棉裙，微湿）`；场内零换装；同空间唯一场景名；道具只写实物且逐字一致；动作行用全名禁用代词；源头避开人民币画面、军警/军绿制式服、真实号牌隐私、品牌 Logo 与烟酒特写。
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

### 4. 更新台账、校验与打包断点

1. 更新 `asset_bible.json`（视觉标签、每人 ≥ 2 个脸部特征禁写像明星、`voices` 说话习惯）。
2. 更新 `story_memory.json`（`episode_summaries` 每集 1 句，满 10 集压成 100 字 `arc_summaries`；覆盖 `character_states`；维护 `open_loops`/`resolved_loops`）。
3. 更新 `state.json`（`next_chunk_index`、`carryover_tail`、`completed_chunks`）。
4. 清洗校验（自动保存 `last_episode_tail`、`active_outfits`、`last_episode_number`）：

```bash
python3 scripts/validate_and_clean.py --input draft_batch.txt --output juchuang_ready.txt --bible work_juchuang/asset_bible.json --save-tail work_juchuang/state.json
```

   - `[ERROR]` 必改重跑；`[WARN]` 逐条判断可合理保留。
5. 打包跨会话断点：

```bash
python3 scripts/memory_checkpoint.py pack --work-dir work_juchuang --out checkpoint_latest.zip
```

### 5. 收口交付（仅出纯剧本）

1. **终稿清洗校验**：按配音视角自检台词断句与人味，根据校验提示合并「相似场景名」后重跑：

```bash
python3 scripts/validate_and_clean.py --input work_juchuang/全剧草稿.txt --output 交付/全剧合并终稿.txt --bible work_juchuang/asset_bible.json
```

2. **仅交付纯剧本（§12）**：只输出 `全剧合并终稿.txt`，**不生成**分批包、证明材料、台词朗读稿或《视觉风格与导入指南》。
3. 简短总结：已完成集数与剩余块数、保留的 `[WARN]` 及原因、未回收伏笔、合规平替记录。

> 本 skill 只产出纯剧本文件（`.txt`），不生成其他附加文档，不调用付费生图/生视频接口。

## Gotchas

- **重叠 180 字 + 尾段接戏**：切块只是安全喂入，分集按第 4 拍卡点切，用 `last_episode_tail` 接戏防重复改写。
- **卡点必须现演、场次越少越稳**：严禁跨集跳过悬念用台词交代；同空间不拆场；`△` ≥ 8 防站桩戏与旁白课。
- **资产逐字统一**：造型名、场景名、道具名多差一个字都会导致剧创重复建卡穿帮。
- **源头避雷**：`△` 与括号禁四字成语；禁「军绿/迷彩」和「钞票特写」防 AI 自动补画徽章或触图审。
