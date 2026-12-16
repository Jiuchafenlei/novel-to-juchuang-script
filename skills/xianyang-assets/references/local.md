# 本地资产表与逐卡工具

工具只写新的本地文件，绝不联网或调用模型。依赖同级 xianyang-storyboard（读取定稿与组卡逻辑），验图及打包用 Pillow。Windows 可在技能目录用 `uv run --offline --no-project --with pillow python -B -X utf8` 代替下文的 python，路径换成项目绝对路径。不要把用户原稿写入技能目录。项目根目录放资产表与各版本，图片放其下的 cast/。

## 1. 起表与人工校对

```sh
python scripts/assets.py scan "定稿.txt" --out "资产候选.json"
python scripts/assets.py scan "定稿.txt" --episodes 2 3 --out "第2至3集候选.json"
```

UTF-8 羡阳 TXT 格式见[羡阳分镜底稿](../../xianyang-storyboard/references/production.md)。全稿直读，按需选集。其他格式先按原文核对工作副本；没有可核对的定稿或不需逐卡打包时，直接从给定材料人工做表，不能伪造版本、行号或卡号。

scan 只按场头、精确名称和动作中的表头物件起候选，不代表提取完成。原稿哈希绑定全稿，换稿后重新定位出处。以同一部剧的旧表为主，另存新版。逐场对照全文补漏，移除纯声源、无实物和误识别项，合并别名，按场指定造型。检查跨集同名、改名、同物不同状态，不能只按名称或新编号合并。

- 顶层 `visualStyle` 与羡阳分镜设计的 `style` 使用同一已确认表述。另记 renderMode、styleConstraints 和视频比例。
- `assets` 键是视觉版本 ID（字母开头，后接字母、数字、下划线或短横线）。每项 kind 为 role、scene 或 prop，name 是完整版本名。补全 anchors、所属本体、出处、状态变更、复用决定及 generationPrompt；非出图项不编造请求记录。
- `scenes.E01C02` 表示第1集场次2，lines 是事件起止物理行。refs 按该场将完整场景名（含日/内等前缀）、分镜 people、props 逐字映射到 ID。例：`{"日/内 花店":"S001","林秋":"R002","收据":"P003"}`。换装后的场次可以把同名林秋改指 R004。同一场有两版时，设计 people 或 props 用不同的可识别全名，镜头视觉描述也用相应称呼，不改台词。禁止同卡给同一 ID 取两个名字。
- `continuity` 写进场和离场状态、镜号、交接和揭示时点；`questions` 逐项解决并记录判定，再移出待核。检查未列出的无名出画者、主角以外的互动对象、画面特写以及跨场持物。未解决的场次不能打包。

## 2. 本地原图待审（默认终点）

出图前按人、景、物和实际版本统计缺图。按[已配置渠道](../../new-api-image/SKILL.md)调用 image_list_models → image_quote；只在用户要求出图且范围和费用已获授权时，记录真实唯一 submission_id 后逐图调用 image_generate，默认 model=gpt-image-2.6-flare。不要外传整部剧本，只提交目标图所需提示词。每个版本记录请求与状态，重进先读记录并以 image_list_local_jobs 查证。仅 generated 进入 image_download；已有文件不覆盖。image_billing 按原任务核实，未知不作零。既有选图复用原文件及出处，不伪造模型、提示词、费用。

图片下载到项目内，给对应资产填 file，例如 cast/R002.png。已有独立参考图才填 referenceFile。保存已更新的项目表后执行：

```sh
python scripts/assets.py deliver "资产表.json" --out "待审/第01批"
```

目标必须是新目录，按人物、场景、道具复制现有 PNG、JPEG、WebP 原文件，文件名带资产编号；清单列适用场次和缺图。不需要 Pillow 或审图记录，不改图、不裁切，不跑 review 或 pack。只交本次范围时传对应的表副本。提供给用户目录与待审清单链接后停止。已有项目放在项目内；未指定目录的新项目用当前工作区「审查/羡阳资产/剧名/批次」。用户审完点名具体操作才继续。

## 3. 双图与验收（仅即梦打包时）

每个版本将下列两项填在同一资产内，路径相对资产表所在目录。旧表保留原图，不要直接将旧的已审标记当新验收。

| 类别 | file：设定板 | referenceFile：视频纯净图 |
| --- | --- | --- |
| role | 3:4 角色卡 | 3:4、2:3 或 9:16，同人同装单人全身，手脚完整 |
| scene | 16:9 九宫格 | 16:9 同一时段单幅空景，空间地标清楚 |
| prop | 16:9 结构板 | 16:9 或 1:1 单件完整道具，当前状态 |

这是本 Skill 的打包要求，不是即梦官方限制。静态 PNG、JPEG、WebP，按显示方向测量，短边至少 720 像素，比例相对误差不超过 3%。例如人物板 1152x1536、横板 1536x864，实际依渠道支持；普通 1024x1536 不是 3:4 人物板。尺寸达标不等于清晰。规划本地裁切时预留足够的无标注区域；九宫格整板 3840x2160 时每格才刚好 1280x720，扣边框还需更高分辨率。不能为裁切自行扩大预算。

优先复用用户选定的纯净原图。仅在用户要求裁切时使用 crop。坐标为校正方向后的左、上、右、下像素，右下不含。仅规整满幅 3×3 可按 1 至 9 从左上逐行取格，inset 为四边各内缩像素。结果只输出新 PNG，不拉伸。以下均为示例，替换真实路径、坐标和选定 ID。

```sh
python scripts/assets.py inspect "cast/R002.png" --kind role
python scripts/assets.py crop "cast/R002.png" --kind role --box 20 40 740 1120 --out "cast/R002.ref.png"
python scripts/assets.py crop "cast/S001.webp" --kind scene --cell 5 --inset 4 --out "cast/S001.ref.png"
python scripts/assets.py inspect "cast/R002.ref.png" --kind role --reference
python scripts/assets.py review "资产表.json" --checked R002 S001 P003 --out "已审表.json"
```

把裁切框和来源记到对应资产。无法干净裁出时停在缺图项；另行生成需在授权内，锁同样的锚点与画风，单独保存 referencePrompt 和请求记录，明确单幅无设定文字、无边框、无拼图。保留剧情必要的字样，不删除平台标识。

执行 review 前逐对打开看图，确认造型、风格、空间和状态相符，参考图无分栏残留、错字、模糊或裁掉主体。只传核实过的 ID，部分验收从上一版已审表继续，输出同目录新表。程序核真实尺寸、比例、纯色、透明、像素重复和文件哈希，不能自动认人、判断清晰度或识别所有拼图。review 保存验收记录，不能手改标记跳过；替换图片、改画风或造型后重新核图。相同版本沿用同一 ID，不能给两套衣服复用同图。

## 4. 已有羡阳分镜设计时

```sh
python scripts/assets.py pack "定稿.txt" "已审表.json" "设计.json" --out "即梦逐卡.json"
python scripts/assets.py pack "定稿.txt" "已审表.json" "设计.json" --episodes 2 --cards E02/S01 --out "试拍草稿.json"
```

使用原始设计而非导出时间线。实际已查到即梦视频模型时才追加 `--model`。程序复用羡阳分镜的定稿校验、切卡和对白还原，按集、场、卡单独绑定，不对多集套一份全局人名映射。没有设计时只交资产与场次表；已有其他格式分镜按原卡边界人工逐卡对应，不另拆。单卡导出仍需该集完整设计。

人物版本名默认取原稿场头完整造型；确为别名时，审图前将有证据的原称写入该版本 sourceLabels 数组，不得混入不同衣服。分镜 start、action、end 中出现的已知人名、道具逐镜对照 people、props。引号、受保护的 literals、纯对白和声源不自动要求出镜。确实只提及画外目标时在该镜加 `"notVisible":{"店主":"仅为视线目标，人在门外"}`，不以此掩盖漏配。代词、未登记称谓、未写入动作的主体仍需对照原文人工核查。

代词镜头会追溯 cue 的原动作，不确定时写明实际出镜人物，不猜代词指向。地点须匹配日夜内外，物件须匹配名称及明确版本。确需别名时只给同一版本填 sourceLabels。单字名有歧义时在画面描述写「【素材：信】」明确指物，不能改对白。共卡时每镜只套用自身出镜表。重复检查也会提示疑似重压缩的图片，需人工核对，不自动删除或重抽。

逐卡复看节点提示词、图片内容、口播、文字保护、引用数、warnings 和 windows。程序不判断美术与叙事对错。交付为本地草稿，不是即梦网页导入文件。移动目录或调整素材后重新打包，旧绝对路径不能直接使用。下一步见[即梦交接](jimeng.md)。
