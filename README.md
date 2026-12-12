# 小说转火山剧创剧本

[当前版 v1.2](novel-to-juchuang-script/SKILL.md) 将小说原文改编为分集纯文本剧本，配套脚本负责切分长篇、保存进度、清洗格式与检查对白。

## 使用

1. 选择一个版本。默认使用根目录下的 [novel-to-juchuang-script](novel-to-juchuang-script/)，历史版本在 [versions](versions/)。
2. 将所选的整个 `novel-to-juchuang-script` 目录放进支持 `SKILL.md` 的客户端技能目录，保留 `scripts/` 和 `references/`。各版技能名相同，不要把整个仓库作为一个技能安装。
3. 使用有权改编的原文，按该版本的 `SKILL.md` 操作。配套脚本使用 Python 3。项目原文、断点和生成的剧本建议保存在仓库外。

## 版本对照

| 版本与入口 | 主要区别 |
| --- | --- |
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
