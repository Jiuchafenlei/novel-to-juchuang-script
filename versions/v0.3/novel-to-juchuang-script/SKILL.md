---
name: novel-to-juchuang-script
description: Convert novels (including large multi-chapter txt/docx files or repeated 15,000-char segments) into structured, visualized, 2026-regulation-compliant AI short drama scripts ready for direct import into Volcengine Juchuang (火山剧创). Use when the user asks to convert a novel to a short drama script (小说转剧本), chunk a large novel by word count (按字数切分小说), append new novel segments (分段追加小说), break down novel chapters into episodes (拆集/拆剧本), design viral short-drama pacing and hooks (爆款短剧结构/单集四拍/卡点), make dialogue sound natural (台词去AI腔/人味), check scripts against 2026 short-drama rules (短剧新规/合规自检/平替), clean or validate scripts for 火山剧创, fix psychological prose into shootable visual shots, prevent asset continuity errors (防穿帮/服装锁定/场景归一), or run a batch/checkpointed novel-to-script workflow.
---

# Novel to Juchuang Script（小说转火山剧创剧本 · xianyang）

> 版本标注：xianyang（羡阳）· 2026-12-02 优化版

把短篇、分段粘贴或整本小说，改写成节奏紧、台词有人味、合规、能被火山剧创稳定解析的纯文本剧本。配套三层剧情记忆、剧本尾段接戏和跨会话断点续跑。

规则冲突时的取舍顺序：**合规 > 不穿帮 > 节奏 > 文采**。详细规则都在 `references/hit_drama_structure.md`，下文用 `§` 引用其章节。

## When to Use

- 用户要把小说章节、多次粘贴的 15,000 字片段或整本小说（`.txt` / `.docx`）转成 AI 短剧剧本。
- 用户提到 火山剧创、拆剧本、按字数切小说、爆款短剧结构、景别衔接、剧本解析错乱、分镜画面感差、台词 AI 腔、短剧新规、穿帮、断点续跑。
- 用户要在导入火山剧创前清洗、校验、批量导出剧本，或从之前的断点 `.zip` 继续。

> Windows 下若没有 `python3`，先试 `python`；若仍不可用（如跳到应用商店），改用 `uv run --no-project python`。

## Steps

### 1. 切块、追加或恢复断点（4,000 字以内的短片段可跳过）

不要把多章或整本小说直接塞进对话上下文。

- **新的长篇小说**：在磁盘上按章节、段落边界切块，保留 180 字重叠，防止重复改写已经改过的情节：

```bash
python3 scripts/chunk_novel.py --input novel.txt --out-dir work_juchuang --target-chars 3500 --overlap-chars 180
```

- **追加新粘贴的片段**：用 `--append`，块号接着往下编，已有台账全部保留：

```bash
python3 scripts/chunk_novel.py --input segment_02.txt --out-dir work_juchuang --append
```

- **新会话续跑**：直接解包之前导出的断点 `.zip`（里面包含未完成的块和全部 JSON 台账）：

```bash
python3 scripts/memory_checkpoint.py unpack --zip checkpoint.zip --work-dir work_juchuang
```

`chunk_novel.py` 会自动识别 `UTF-8` / `GB18030` / `GBK` 编码，原生解析 `.docx`，识别常见章节标题，过滤作者杂讯（`PS / 求月票 / 本章完`）；除非传 `--force` 或 `--append`，否则不会覆盖进行中的项目。初始化后会生成 `chunks/`、`manifest.json`、`asset_bible.json`（含 `voices`）、`state.json`、`story_memory.json`。

### 2. 组装上下文包，做合规自检和分集蓝图

先读 `references/hit_drama_structure.md`。多块小说**每批处理 3～5 块**（约 5～8 集）。

1. 组装四层上下文包（压缩记忆 + 资产圣经与人物说话习惯、上一集定稿末 6 行、上一块未完结尾巴 + 180 字重叠、本块正文）：

```bash
python3 scripts/memory_checkpoint.py compose --work-dir work_juchuang --out work_juchuang/batch_context.txt
```

2. **合规三档自检（§10）**：
   - **一档红线**：直接停下，告诉用户哪段原文有问题、为什么，给出改法供用户选。**不悄悄硬改**。
   - **二档降权、三档制作风险**：按 §11 平替清单处理，在蓝图里注明改了什么。
   - 网传但没证实的「禁拍名单」不当规则用，不要因此过度删改。
3. **结构手术（§5）**：从冲突点正叙开场，不照搬小说的插叙结构；合并注水章节；按四分法处理背景描写（§4）。
4. **每集写一份四拍蓝图（§1）**：
   - 集号（从 `last_episode_number + 1` 接着编）、所处节奏阶段（§3）、本集唯一的核心冲突。
   - **场次计划（§2）**：默认 1～2 场；同一空间的连续戏不拆场；只有大跨度转场才用第 3 场。
   - **第 1 拍（0～5 秒）**：第 1 集用反差或危机开场；之后每集**在场次1里现场演完上集的卡点**（承接 `last_episode_tail`），不许跳过后用台词带过。
   - **第 2 拍（5～55 秒）**：加压，每次加压要有动机和因果。
   - **第 3 拍（55～105 秒）**：用证据、规则、能力完成小反击或小揭露，不以暴制暴；对照 `open_loops` 看哪些伏笔该回收了。
   - **第 4 拍（最后 10～15 秒）**：在顶点硬切，自问「观众凭什么点下一集？」；没拆完的小说尾巴存进 `state.json` 的 `carryover_tail`。
   - **阶段收口**：如果这一批是季终（如先拆 60 集测数据），按 §3 收束副本、主角同框、留下季钩子。
   - 出场人物和关键道具沿用 `asset_bible.json` 里的标准名称。

### 3. 把每集改写成纯视觉剧本

每次展开 1～2 集，遵守以下规则：

- **零心理描写**：删掉一切拍不出来的内心活动（心里想、暗自盘算、感到愤怒、内心一沉、回忆起），换成微表情、具体动作、道具或环境特写。每集 `(OS)` 最多 2 句，每句 ≤ 15 字，必须叠在有动作的画面上。
- **台词有人味（§7）**：
  - 先看 `voices`，每个角色按自己的说话习惯写，有潜台词，有生活颗粒，狠话省着用。
  - 不写 AI 腔、霸总腔，不写客服腔、上帝视角科普腔、口号声明腔、当亲友面报设定腔这 4 类功能腔。
  - 建议 15 字以内、上限 20 字，但**不许为了卡字数硬省「的」或逗号**，两个专名不要紧挨着，英文缩写改中文口语。
- **资产锁与防穿帮（§9）**：
  - `本集人物：` 只写干净全名，不带括号。
  - 每个场次的 `人物：` 写全本场所有出镜和说话的角色（包括窗外、走廊、远景里的），并带锁定造型，如 `林婉（造型A-洗白棉裙，微湿）`。
  - 造型名全剧逐字唯一；同一场次内不换装，换装就新开场次。
  - 同一物理空间全剧只用一个场景名。
  - 道具只写实物，叫法和正文逐字一致；砍掉一次性道具和容易画崩的手部道具。
  - 动作行一律写角色全名，不用他、她、那人、对方、少女、男人。
- **景别衔接（§8）**：
  - 每个新场次的前 2 个镜头用 `全景` 或 `中景` 立空间。
  - 沿 `全景 ↔ 中景 ↔ 近景 ↔ 特写` 平滑过渡，特写不连用，一镜一主体。
  - 日常过渡镜头不强标景别，让剧创分镜 Agent 自己调度。
- **节奏与镜头量**：
  - 每集总字数 **650～950**（80～120 秒，**不足约 480 字可能撑不到微信要求的 1 分钟**），有效台词 260～420 字，`△` ≥ 8 条。
  - `△` 行 ≤ 35 字，动作行里不夹对白；台词不加外层引号。
- **纯文本格式（不用 Markdown）**：
  - 不出现 `**`、`#`、`-`、`>`。
  - 正文每一行要么是 `△` 动作行，要么是 `角色名（表演提示）：台词` 对白行；括号可省略。
  - 不留裸露的小说叙述句。模板如下：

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

### 4. 更新台账、校验、记录尾段、打包断点

写完一批后：

1. 更新 `asset_bible.json`：
   - 新人物、道具、常用场景都登记进去，描述写成简短的视觉标签；每个人物至少 2 个可区分的脸部特征，**不写「像某明星」**。
   - 新角色要在 `voices` 里补上说话习惯。
2. 更新 `story_memory.json`：
   - `episode_summaries`：每集追加 1 句摘要（`{"ep": 1, "summary": "..."}`）。每积累 10 集，把较早的压缩成一条 100 字左右的 `arc_summaries`（`{"range": "1-10", "summary": "..."}`），保证写到 80 集以后 `compose` 依然精简。
   - `character_states`：覆盖更新主要人物当前的状态、立场、伤势和关系变化。
   - `open_loops` / `resolved_loops`：新埋的伏笔加进去（`{"id": "L1", "ep": 2, "detail": "..."}`），已回收的移到 `resolved_loops`。
3. 更新 `state.json`（`next_chunk_index`、`carryover_tail`、`completed_chunks`）。
4. 运行清洗、校验和导出。校验覆盖格式、节奏、景别、AI 腔与功能腔、配音歧义、合规敏感词、场内换装、出镜角色对齐、造型名变体、场景名相似、道具一致性；通过后自动记录 `last_episode_tail`、`active_outfits`、`last_episode_number`：

```bash
python3 scripts/validate_and_clean.py --input draft_batch.txt --output juchuang_ready.txt --bible work_juchuang/asset_bible.json --save-tail work_juchuang/state.json --pack-size 10 --pack-dir packs/
```

   - `[ERROR]` 必须修完重跑。
   - `[WARN]` 逐条判断，可以有理由地保留。合规敏感词只是提示，「离婚」「复仇」这类词本身不违规，关键看怎么写。
5. 打包可跨会话恢复的断点（自动包含全部 JSON 台账和未完成的块）：

```bash
python3 scripts/memory_checkpoint.py pack --work-dir work_juchuang --out checkpoint_latest.zip
```

### 5. 收口交付

1. **全量台词朗读自检（§7.4）**：
   - 导出全剧台词，按配音员视角逐行通读，修掉歧义断句、功能腔和不符合人物身份的话：

   ```bash
   python3 scripts/validate_and_clean.py --input work_juchuang/全剧草稿.txt --output 交付/全剧合并终稿.txt --bible work_juchuang/asset_bible.json --dialogue-dump 交付/台词朗读稿.txt --proof-dir 交付/证明材料 --pack-dir 交付/分批包
   ```

2. **场景名归一**：按校验输出的「相似场景名」提示，合并同一物理空间的不同叫法后再跑一次。
3. **按 §12 整理交付目录**：
   - 全剧合并终稿；
   - 10 集分批备用包；
   - 证明材料（资产列表、剧集列表、场景清单，用于微信「AI 制作证明视频」）；
   - 台词朗读稿；
   - 《视觉风格与导入指南》：只写当前定稿设定，删掉废弃的旧设定和敏感描述。
4. 用大白话给用户一份简短总结：
   - 完成了哪几集，还剩几块；
   - 校验结果：剩下哪些警告，以及为什么保留；
   - 还没回收的伏笔；
   - 做过哪些合规平替；
   - 提醒每集加 AI 标识、片头放剧名和编号、转码保留元数据。

> 本 skill 只产出剧本和文本材料，不调用任何付费生图或生视频接口。后续在剧创里生成资产或分镜前，按用户的付费确认规则先报清单、等用户确认。

## Gotchas

- **小说重叠保持 180 字，接戏靠 `last_episode_tail`**：重叠太长，模型会重写已经改编过的场景；用上一集定稿末 6 行接戏，能防止情节重复。
- **字数切块不等于分集**：切块只是为了安全地把小说喂给模型，真正分集要按第 4 拍的卡点切，剩下的尾巴传给下一块。
- **场次越少越稳**：机械凑 3 场会抬高资产成本、增加穿帮概率，同一空间的连续戏绝不拆场。
- **卡点必须现演**：上集悬念在下集场次1里当场演完，跨集跳过再用台词交代，是观众最容易弃剧的地方。
- **别写站桩戏和旁白课**：背景按四分法处理，`△` ≥ 8；不要一部分集靠对话、一部分集靠旁白推进，抖音会按画风割裂处理。
- **别给每个镜头都标景别**：只标立空间镜头、情绪节点和关键道具特写，日常过渡留白，避免和剧创分镜 Agent 的调度打架。
- **台词短不等于金句**：为了卡字数省掉「的」和逗号，配音会连读出歧义；每句都是狠话，人物就没人味了。
- **造型名、场景名、道具名都要逐字统一**：多一个字，剧创就会多建一套资产，既花额度又容易穿帮。
- **合规以官方原文为准**：按 §10 三档执行，依据截至 2026-12-02；传闻不当规则；以后有新公告时提醒用户更新本手册。
