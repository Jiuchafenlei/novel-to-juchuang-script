# Hit Short Drama Structure Reference (爆款短剧结构与景别手册)

Use this reference when planning episode blueprints and rewriting novel chapters into high-retention vertical AI short dramas (80 to 120 seconds per episode).

## 1. Single-Episode 4-Beat Structure (单集四拍)

Target 650 to 950 total script characters per episode, including 260 to 420 effective spoken characters, at least 8 visual action lines (`△`), and single dialogue lines ideally within 15 characters (max 20).

| Beat | Timing | Core Job | Execution Rules | Common Failure |
| :--- | :--- | :--- | :--- | :--- |
| 1. Opening Hook (开场钩子) | 0 to 5s | Stop the scroll immediately | Open with a stark status contrast, extreme predicament, shocking prop close-up, or sharp conflict line. | Opening with waking up, walking, or worldbuilding exposition. |
| 2. Conflict Escalation (冲突加压) | 5 to 55s | Push pressure to peak | Antagonist or crisis closes in step by step; cut small talk so the audience feels tight frustration for the lead. | Rambling dialogue or slow scene transitions. |
| 3. Micro-Payoff (情绪回报) | 55 to 105s | Release a burst of tension | Deliver a sharp counterattack, identity hint, clue reveal, or small face-slap so the episode is not pure misery. | Full-episode suppression with zero reward. |
| 4. Cliffhanger Cut (集尾留扣) | Final 10 to 15s | Force next-episode click | Hard cut at the highest emotional peak or unexpected twist. Must answer: "观众凭什么点下一集？" | Wrapping up the scene neatly with no open tension. |

## 2. Macro 5-Stage Emotional Curve (整剧五段节奏曲线)

Scale episode ranges proportionally to total planned episodes:

1. **Opening Setup (开篇立局, Ep 1)**: Establish the lead's predicament and core conflict within 30 seconds; end Ep 1 with the series' biggest hook.
2. **Pressure Build (蓄力憋屈, First 1/4)**: Stack obstacles and humiliations; give only tiny payoffs while keeping every episode ending sharp.
3. **First Major Reversal (首次翻盘, Around 1/3 mark)**: Deliver the first major cathartic payoff (key retention/paywall node), then immediately drop a bigger crisis so momentum never cools.
4. **High-Frequency Tug-of-War (中段高频拉扯)**: Alternate suppression and payoff ("爽一集、憋一集") at peak hook density; aggressively merge or cut filler novel chapters.
5. **Climax & Payoff Sweep (高潮收束, Final episodes)**: Pay off all remaining `open_loops` in `story_memory.json`; place the final mega-hook at the penultimate episode and release everything in the finale.

## 3. Exposition and Environment 4-Tier Triage (背景与环境描写四分法)

Never convert long worldbuilding or scenery paragraphs into static 20-second narrator lectures. Triage every background/environment passage into one of four buckets:

| Source Passage Type | Action | Target Share | Execution in Juchuang Script |
| :--- | :--- | :--- | :--- |
| Irrelevant lore, history dumps, lyrical scenery | Cut directly | ~50% | Drop completely so opening hooks never stall. |
| Environmental atmosphere and setting details | Compress into scene asset + 1 establishing shot | ~25% | Put visual details in `asset_bible.json` location entry + 1 concise `△ 全景/中景` shot; let AI visuals convey mood. |
| Power rules, status hierarchy, past grudges | Fold into conflict dialogue | ~15% | Deliver via antagonist taunts or ally warnings during active conflict (e.g., `沈砚（居高临下）：序列七亲临，你逃不掉。`). |
| Unfilmable core rules, rebirth setup, time skips | Ultra-short `(OS)` or voiceover | <=10% | Max 1 to 2 lines per episode, each <=15 chars (~3s spoken), strictly overlaid on active high-tension visuals or close-ups. |

## 4. Novel-to-Drama Structural Surgery (小说改编三刀法)

- **Front-load the hook (倒叙前置)**: If the novel spends Chapters 1 to 3 on slow backstory, slice a high-tension moment from Chapters 3 to 5 as Episode 1's 0 to 5s cold open, then snap back into immediate action.
- **Compress filler chapters (合并灌水章)**: Collapse multi-chapter travel, training, or exposition into 2 to 3 visual montage shots (`△`) or a single sharp dialogue exchange.
- **Externalize internal monologue (心理外化)**: Replace every paragraph of inner thoughts with a physical reaction, prop close-up, or confrontation with a secondary character.

## 5. Genre Playbooks (常见爆款题材侧重)

- **都市逆袭 / 离婚复仇 (Urban Counterattack / Divorce Revenge)**: Emphasize stark status contrast in Beat 1 (humiliation vs. hidden identity/wealth), crisp 10 to 15 char verbal comebacks, and signature visual props (divorce papers, black card, smashed phone, recording pen).
- **末世 / 序列异能 / 规则怪谈 (Apocalypse / Sequence Supernatural)**: Open Beat 1 with an uncanny visual anomaly or countdown crisis; externalize powers through concrete VFX cues (`△ 特写：瞳孔化作竖瞳`), avoiding lore dumps; cut Beat 4 right when a new rule or higher-tier enemy appears.
- **古装 / 历史穿越 (Historical / Time-Travel)**: Ground credibility with concrete period props and clear stakes; skip long court lectures in favor of tight tactical confrontations; always end episodes on a sharp "golden 5-second" strategic twist or incoming threat.
- **悬疑反转 (Suspense / Mystery)**: Plant 1 visible physical clue per episode into `open_loops`; use tight close-ups on objects and micro-expressions; cut Beat 4 on a contradiction that flips who the audience trusts.

## 6. Shot-Scale Transition Guidelines (景别衔接规范)

| Shot Label | Role in AI Short Drama | Target Share | Notes |
| :--- | :--- | :--- | :--- |
| 全景 (Wide) | Establish environment, spatial layout, group action | 10% to 15% | Use at scene openings or major dramatic escalations. |
| 中景 (Medium) | Two-person confrontation, body language, movement | 30% to 40% | Safest bridge shot for AI video consistency. |
| 近景 (Close) | Emotional dialogue, facial reactions, upper-body props | 25% to 35% | Primary shot for arguments and intense exchanges. |
| 特写 (Close-Up) | Key props, micro-expressions, power VFX, cliffhanger beat | 15% to 20% | High impact only; never chain back-to-back. |
| 留白 (Unlabeled) | Routine transitions and reaction beats | 20% to 30% | Write `△ 角色名+动作` directly so Juchuang's Agent paces camera smoothly. |

Five hard transition rules:

1. **Establish space in the first 2 shots**: Every new scene must include at least one `全景` or `中景` within its first 2 labeled `△` lines (even after an Ep 1 cold-open `特写` hook, pull back to `中景/全景` on Shot 2).
2. **Step smoothly along the ladder**: Prefer adjacent transitions (`全景 <-> 中景 <-> 近景 <-> 特写`, step size <= 1). Allow `全景 <-> 特写` hard jumps only with an explicit impact or sound-bridge cue (炸裂, 轰然, 警报, 骤响, 碎裂) and at most once per episode.
3. **Never chain consecutive `特写` shots**: Always insert a `近景` or `中景` between two `特写` lines to re-anchor character positions and eyelines.
4. **One visual subject per shot**: Never pack two spatially separate subjects into a single `△ 特写` line (split into two separate shots).
5. **Action-driven cuts**: Let movement or eyeline motivate every scale change (e.g., `近景：陆渊低头看胸口` -> `特写：青铜怀表裂开红纹`).

## 7. Cross-Episode Outfit Continuity Lock (跨集服装连戏锁定)

To prevent Volcengine Juchuang from randomly changing character outfits across continuous episodes:

1. **Keep episode headers clean**: List pure canonical names in `本集人物：` (e.g., `本集人物：林婉、顾沉`).
2. **Lock outfits at the scene level**: In every `场次`, bind each character's outfit tag and continuity wear state in `人物：` (e.g., `人物：林婉（造型A-洗白棉裙，微湿）、顾沉（造型A-深灰西装）`). Change the tag explicitly only when the story actually changes outfits (`造型B-黑色高定西装`).
3. **Mark scene continuity explicitly**: Annotate continuous cross-episode scenes in `场景：` with `（紧接上集，服装与上集一致）` (or `（次日换装）` on outfit change), and repeat the core outfit keyword in the first `△` line of the scene.
4. **Sync `active_outfits` automatically**: Run `validate_and_clean.py --save-tail state.json` so the final scene's outfits are saved to `state.json` and automatically injected into the next chunk via `memory_checkpoint.py compose`.

## 8. 2026 Compliance Checklist

- Screen out restricted themes at the blueprint stage (avoid extreme gore, explicit content, or regulated red-line topics).
- Note that AI-generated vertical short dramas require a visible AI-generated disclosure label per episode under 2026 short-drama regulations.
