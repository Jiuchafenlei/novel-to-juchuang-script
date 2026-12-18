# 羡阳短剧技能集

有小说原文，从「小说转剧本」开始。已有定稿，可以直接拆分镜或提取资产。三个技能分别安装，版本号独立。

| 分类 | 当前版本 | 输入与交付 | 技能目录 |
| --- | --- | --- | --- |
| [小说转剧本](skills/novel-to-juchuang-script-v14/SKILL.md) | v1.4.3-A 稳定候选版 | 小说或已确认大纲 → 分集方案、火山剧创 TXT；支持只读审稿和指定集局修，旧项目沿用已确认版本与断点 | [novel-to-juchuang-script-v14](skills/novel-to-juchuang-script-v14/) |
| [羡阳分镜](skills/xianyang-storyboard/SKILL.md) | v1.3.2 | 定稿剧本 → 执行分镜与生成卡；区分日常、对峙、打斗、余波，按项目核对模型、画幅与跨卡连戏 | [xianyang-storyboard](skills/xianyang-storyboard/) |
| [羡阳资产](skills/xianyang-assets/SKILL.md) | v1.2 | 剧本或分镜 → 人物造型、场景、道具清单与提示词；明确要求生图时才生成原图，分类交付本地待审 | [xianyang-assets](skills/xianyang-assets/) |

## 安装

1. [下载仓库 ZIP](https://github.com/Jiuchafenlei/novel-to-juchuang-script/archive/refs/heads/main.zip)，解压后打开 [skills](skills/)。将需要的技能目录整体放入客户端的技能目录，例如 Codex 的 `~/.codex/skills/`。保留原目录名和文件结构。
2. **使用资产脚本时，同时安装本仓库的分镜版。** `xianyang-assets` 和 `xianyang-storyboard` 必须在同一层级。旧项目如需离线时间线预演，可单独取用 [分镜 v1.1.1 资产适配版](https://github.com/Jiuchafenlei/novel-to-juchuang-script/tree/009fc122a106c28727aac4b545b12d8e342e0e35/skills/xianyang-storyboard)，不要混装两版脚本。
3. 本地脚本使用 Python 3.10 或更高版本。资产图片检查与打包还需 Pillow，可用 `python -m pip install Pillow` 安装。只做文本改编、拆镜和清单提取无需生图服务。
4. 资产说明中引用的 `new-api-image`、`jimeng-studio` 是可选的外部技能，不随本仓库分发。需要生图或同步即梦时才单独配置。请将原文、项目数据、密钥和交付稿保存在仓库外。

## 调用示例

- **小说转剧本**：「用羡阳 v1.4.3-A 沿用这份分集大纲，只写前两集，交付纯文本。」
- **分镜**：「用羡阳分镜拆第 2 集，保留对白，检查跨卡动作是否接得上。」
- **资产**：「用羡阳资产列出第 2 集的造型、场景和关键道具，标注出现的镜号，只做清单。」

## 小说转剧本版本对照

[原版 v1.2](novel-to-juchuang-script/) 及[历史版本](versions/) 保留原路径。v1.4 系列共用一个技能名，试用版和候选版只装其一。v1.2 及更早的版本也共用一个技能名，可任选其一与 v1.4 系列并存。

| 版本与入口 | 主要区别 |
| --- | --- |
| [v1.4.3-A 稳定候选版](skills/novel-to-juchuang-script-v14/SKILL.md) | 核对集号、续写进度和原方案；支持从已确认的断点恢复到新目录。 |
| [v1.4-A 试用版](versions/v1.4-A/novel-to-juchuang-script-v14/SKILL.md) | 支持原文溯源和只读审稿。局修后可逐字节核对指定集以外的内容是否保持不变。 |
| [v1.2](novel-to-juchuang-script/SKILL.md) | 强化角色说话方式、自然口语及对白质检。 |
| [v1.1](versions/v1.1/novel-to-juchuang-script/SKILL.md) | 加入分季切片、分题材规则、联合质检与评分。 |
| [v1.0](versions/v1.0/novel-to-juchuang-script/SKILL.md) | 增加深度审查脚本和对白参考手册。 |
| [v0.8 纯剧本精简版](versions/v0.8-lite/novel-to-juchuang-script/SKILL.md) | 缩短技能说明和参考手册，保留与纯剧本版相同的三个脚本。 |
| [v0.8 纯剧本版](versions/v0.8-script/novel-to-juchuang-script/SKILL.md) | 保留详细改编规则，最终只交付纯文本剧本。 |
| [v0.8 优化版](versions/v0.8-standard/novel-to-juchuang-script/SKILL.md) | 可选横竖屏，包含分批交付和视觉风格与导入指南。 |
| [v0.6](versions/v0.6/novel-to-juchuang-script/SKILL.md) | 单集目标 80 至 120 秒，有分批导出和交付目录规范。 |
| [v0.5](versions/v0.5/novel-to-juchuang-script/SKILL.md) | 2026-12-04：基于对白和画面动作估算时长，单集目标 70 至 120 秒。 |
| [v0.4](versions/v0.4/novel-to-juchuang-script/SKILL.md) | 2026-12-03：补充动作白话化、景别衔接和服化道检查。 |
| [v0.3](versions/v0.3/novel-to-juchuang-script/SKILL.md) | 2026-12-02：中文优化版，整理对白、合规与连续性检查规则。 |
| [v0.2](versions/v0.2/novel-to-juchuang-script/SKILL.md) | 2026-12-01：按场次锁定造型，补充跨集服装连续性检查。 |
| [v0.1](versions/v0.1/novel-to-juchuang-script/SKILL.md) | 2026-11-30：单集参考 650 至 950 字，至少 8 条画面动作。 |
| [v0.0](versions/v0.0/novel-to-juchuang-script/SKILL.md) | 2026-11-29：单集参考 450 至 650 字，至少 6 条画面动作。 |

v0.0 至 v0.5 按原日期从早到晚补编，日期仅作留档标识。v0.6 起沿用原版本号。三个 v0.8 版本的 Python 脚本相同，区别在技能说明、参考手册与交付要求。

表中时长、平台要求和检查规则是各版原有设置，不代表平台当前的审核标准。
