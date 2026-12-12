#!/usr/bin/env python3
"""
deep_audit.py - 火山剧创短剧深度质检引擎 (v1.0)
专查 validate_and_clean.py 之外的高阶问题：
  1. [P0] 走位与道具穿帮（跨区瞬移、半场道具凭空冒出、物理穿帮、室内无窗边衔接切楼下、集数断层）
  2. [P1] 深层AI味口语（对称排比金句、长句顿号自我总结动机、法务/客服说明书腔、预告片说破潜台词、机械全名称呼）
  3. [P2] 全剧账目数字汇总、亲属称呼孤立误称检测、情绪母题道具全剧分布闭环检测
零外部依赖，Python 3.8+ 直接运行。
"""
import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

# --- P1: AI-flavor dialogue patterns ---
AI_PARALLEL_PATTERNS = [
    (r"嘴上.{1,10}[，,].{0,4}心里.{1,10}", "对称排比金句（嘴上…心里…）"),
    (r"不仅.{1,14}而且.{1,14}", "书面递进排比（不仅…而且…）"),
    (r"哪怕.{1,14}也要.{1,14}", "戏剧化宣言句（哪怕…也要…）"),
    (r"表面.{1,10}[，,].{0,4}背地.{1,10}", "对称评价句（表面…背地…）"),
    (r"一个.{2,10}[，,]一个.{2,10}", "工整对仗句（一个…一个…）"),
]

AI_LEGALESE_PATTERNS = [
    (r"书面《[^》]+》", "台词念出书面文书全称（应放道具特写，嘴上说白话）"),
    (r"《[^》]{8,}》", "台词中出现过长正式文件全称（建议移至道具特写）"),
    (r"高危风控|非本人授权|单方授权声明|依法主张|民事行为能力受限评估", "法务/银行说明书腔"),
    (r"诚挚|务必|综上所述|归根结底|毫无疑问", "书面连接/公文腔"),
]

AI_TRAILER_PATTERNS = [
    (r"这回算第.{1,3}道|往后再谁敢.{2,12}我一笔一笔", "预告片旁白式说破潜台词"),
    (r"总有一天我会让你|从今天起我再也不|我要让你血债血偿", "悬浮宣言腔"),
]

# --- P0: Spatial blocking & physical blooper patterns ---
IMPOSSIBLE_POCKET_RE = re.compile(
    r"从.{0,4}(?:兜|口袋)里掏出.{0,12}(?:路由器|电脑|笔记本|行李箱|花盆|保温盒|大箱子)"
)
ZONES = ["阳台", "厨房", "主卧", "小书房", "书房", "卫生间", "浴室", "楼道", "玄关"]
MOVE_OR_LOOK_VERBS = re.compile(
    r"走回|走进|走出|走到|走过去|走过来|转身走|往.{0,4}走|冲到|冲进|冲出|追到|追进|绕过|退回|迈进|跨进|回到|站到|来到|推门|溜回|挤进|端着.{0,8}走|拎着.{0,8}走|指着|盯向|望向|看向|冲.{0,3}低喝|冲.{0,3}喊"
)
PROP_GROUPS = {
    "水杯": ["水杯", "茶杯", "保温杯", "杯子", "半杯"],
    "相册": ["相册", "老相册"],
    "账本": ["账本", "记账本"],
    "路由器": ["路由器"],
    "计算器": ["计算器"],
    "房产证": ["房产证", "房本"],
}
OUTDOOR_BELOW_RE = re.compile(r"楼下(?:敞开|老槐树|出租车|货车|街道|院子|大门口)")
WINDOW_BRIDGE_RE = re.compile(r"窗边|窗前|阳台|往下看|往下瞥|俯拍视角|窗外")
ANCHOR_LOC_RE = re.compile(
    r"客厅|餐桌|茶几|沙发|阳台|玄关|主卧|书房|厨房|走廊|楼道|门口|门边|门外|木门|院|堂屋|病房|床边|柜台|窗口|桌前|木桌|办公桌|调解室|营业厅|被告席|原告席|舞厅|货架|宿舍|路边|街口|台阶|石阶|公园|长椅|槐树|步道|广场|树荫|马路|车厢|医院|律所"
)

# --- P2: Kinship & amount tracking ---
KINSHIP_RE = re.compile(
    r"(?:大哥|二哥|三哥|四哥|大姐|二姐|三姐|四姐|大叔|二叔|三叔|四叔|大姑|二姑|三姑|大姨|二姨|三姨|大舅|二舅|三舅|大伯|二伯|三伯)"
)
AMOUNT_RE = re.compile(
    r"(?:[一二两三四五六七八九十百千万零\d]+(?:\.\d+)?(?:万元|万|千元|千|百元|百|元|块)|逼近百万|上百万|几十万)"
)
ROBOTIC_TITLE_RE = re.compile(r"([\u4e00-\u9fa5]{2,3}(?:同学|先生|女士|小姐))")


def split_episodes(text: str):
    parts = re.split(r"(?=^第\d+集\s*$)", text, flags=re.M)
    episodes = []
    line_offset = 1
    for part in parts:
        if not part.strip():
            line_offset += part.count("\n")
            continue
        m = re.match(r"^第(\d+)集\s*$", part, flags=re.M)
        if m:
            ep_num = int(m.group(1))
            episodes.append((ep_num, line_offset, part))
        line_offset += part.count("\n")
    return episodes


def audit_script(text: str, motif: str = None):
    episodes = split_episodes(text)
    p0_issues = []
    p1_issues = []
    kinship_locs = defaultdict(list)
    amount_by_ep = defaultdict(list)
    motif_hits = []
    robotic_title_counts = Counter()

    ep_nums = [e[0] for e in episodes]
    expected = list(range(1, len(episodes) + 1))
    if ep_nums != expected:
        p0_issues.append(f"[结构] 集数不连续或缺失：检测到 {len(ep_nums)} 集，序号范围 {ep_nums[:5]}...{ep_nums[-3:]}")

    for ep_num, start_line, ep_text in episodes:
        if "本集人物：" not in ep_text:
            p0_issues.append(f"[第{ep_num}集] 缺少 `本集人物：` 头字段")
        if "本集核心道具：" not in ep_text:
            p0_issues.append(f"[第{ep_num}集] 缺少 `本集核心道具：` 头字段")
        if "场次1" not in ep_text:
            p0_issues.append(f"[第{ep_num}集] 缺少 `场次1`")

        if motif and motif in ep_text:
            motif_hits.append(ep_num)

        scene_blocks = re.split(r"(?=^场次\d+)", ep_text, flags=re.M)
        cur_line = start_line
        for sb in scene_blocks:
            sb_lines = sb.splitlines()
            sm = re.match(r"^场次(\d+)", sb)
            if not sm:
                cur_line += len(sb_lines)
                continue
            sc_num = int(sm.group(1))
            sc_tag = f"第{ep_num}集·场次{sc_num}"
            is_indoor = "/内" in sb[:180]

            first_shot_checked = False
            seen_prop_groups = set()
            seen_window_bridge = False
            char_last_zone = {}

            # Extract scene characters for same-character teleport tracking
            scene_chars = []
            pm = re.search(r"^人物：(.+)$", sb, flags=re.M)
            if pm:
                scene_chars = re.findall(r"([\u4e00-\u9fa5]{2,4})（", pm.group(1))

            for idx, raw in enumerate(sb_lines):
                ln = cur_line + idx
                s = raw.strip()
                if not s:
                    continue

                for am in AMOUNT_RE.findall(s):
                    if am not in amount_by_ep[ep_num]:
                        amount_by_ep[ep_num].append(am)
                for km in KINSHIP_RE.findall(s):
                    kinship_locs[km].append(f"第{ep_num}集L{ln}")

                if s.startswith("△"):
                    if IMPOSSIBLE_POCKET_RE.search(s):
                        p0_issues.append(f"[{sc_tag} L{ln}] 物理穿帮：{s}")

                    if not first_shot_checked:
                        first_shot_checked = True
                        if not ANCHOR_LOC_RE.search(s):
                            p0_issues.append(f"[{sc_tag} L{ln}] 首镜缺少明确空间位置锚点：{s[:45]}")

                    if WINDOW_BRIDGE_RE.search(s):
                        seen_window_bridge = True
                    if is_indoor and OUTDOOR_BELOW_RE.search(s) and not seen_window_bridge:
                        p0_issues.append(f"[{sc_tag} L{ln}] 室内直切楼下缺窗边/阳台视线过渡：{s[:45]}")

                    # Same-character cross-zone teleport detection
                    mentioned_zones = [z for z in ZONES if z in s]
                    mentioned_chars = [c for c in scene_chars if c in s]
                    if len(mentioned_zones) == 1 and len(mentioned_chars) == 1:
                        z = mentioned_zones[0]
                        c = mentioned_chars[0]
                        prev_z = char_last_zone.get(c)
                        if prev_z and prev_z != z and not MOVE_OR_LOOK_VERBS.search(s):
                            if "远景" not in s and "俯拍" not in s and "特写" not in s:
                                p0_issues.append(
                                    f"[{sc_tag} L{ln}] 疑似同角色跨区瞬移（「{c}」上镜在「{prev_z}」，本镜直接到「{z}」且无移动动词）：{s[:48]}"
                                )
                        char_last_zone[c] = z
                    elif len(mentioned_zones) >= 2 and len(mentioned_chars) == 1:
                        char_last_zone[mentioned_chars[0]] = mentioned_zones[-1]

                    # Prop spawn detection
                    for group_name, aliases in PROP_GROUPS.items():
                        if any(a in s for a in aliases):
                            if group_name not in seen_prop_groups and ("砸在" in s or "咣当" in s) and idx > 4:
                                p0_issues.append(
                                    f"[{sc_tag} L{ln}] 道具疑似半场凭空冒出（前文未见「{group_name}」入场）：{s[:48]}"
                                )
                            seen_prop_groups.add(group_name)

                elif "：" in s and not s.startswith(("场景：", "人物：", "本集人物：", "本集核心道具：")):
                    speaker, spoken = s.split("：", 1)
                    if spoken.count("、") >= 2 and len(spoken) >= 26:
                        segs = [seg for seg in re.split(r"[、，。！？]", spoken) if seg.strip()]
                        avg_len = sum(len(x) for x in segs) / max(len(segs), 1)
                        if avg_len >= 5.0:
                            p1_issues.append(f"[{sc_tag} L{ln}] 疑似长句顿号自我总结动机：{s}")
                    for pat, label in AI_PARALLEL_PATTERNS + AI_LEGALESE_PATTERNS + AI_TRAILER_PATTERNS:
                        if re.search(pat, spoken):
                            p1_issues.append(f"[{sc_tag} L{ln}] {label}：{s}")
                    for rt in ROBOTIC_TITLE_RE.findall(spoken):
                        robotic_title_counts[rt] += 1

            cur_line += len(sb_lines)

    for title, cnt in robotic_title_counts.items():
        if cnt >= 3:
            p1_issues.append(f"[全剧称呼] 机械重复全名称呼「{title}」共出现 {cnt} 次（建议改为自然口语称呼）")

    kinship_warnings = []
    for k, locs in sorted(kinship_locs.items()):
        if len(locs) == 1:
            kinship_warnings.append(f"孤立亲属称呼「{k}」全剧仅出现 1 次（{locs[0]}），请确认是否笔误")

    return {
        "total_episodes": len(episodes),
        "p0_blocking_and_structure": p0_issues,
        "p1_ai_dialogue": p1_issues,
        "p2_kinship_anomalies": kinship_warnings,
        "p2_motif_hits": {"keyword": motif, "episodes": motif_hits} if motif else None,
        "p2_amounts_summary": {f"第{k}集": v for k, v in sorted(amount_by_ep.items()) if v},
    }


def main():
    parser = argparse.ArgumentParser(description="火山剧创短剧深度质检引擎 (AI味 + 走位穿帮 + 账目称呼 + 母题闭环)")
    parser.add_argument("--input", required=True, help="剧本纯文本文件路径")
    parser.add_argument("--motif", default=None, help="可选：情绪母题道具关键词（如 铅笔杠 / 怀表 / 日历）")
    parser.add_argument("--json-out", default=None, help="可选：输出完整 JSON 报告路径")
    parser.add_argument("--show-amounts", action="store_true", help="打印全剧各集金额对照表")
    args = parser.parse_args()

    path = Path(args.input)
    if not path.exists():
        print(f"[ERROR] 找不到文件: {path}", file=sys.stderr)
        sys.exit(1)

    text = path.read_text(encoding="utf-8")
    report = audit_script(text, motif=args.motif)

    print(f"=== 深度质检报告 | 共 {report['total_episodes']} 集 ===")
    print(f"\n[P0 走位/道具/结构预警] ({len(report['p0_blocking_and_structure'])} 条)")
    for item in report["p0_blocking_and_structure"][:30]:
        print("  -", item)
    if len(report["p0_blocking_and_structure"]) > 30:
        print(f"  ... 其余 {len(report['p0_blocking_and_structure']) - 30} 条请查看 --json-out")

    print(f"\n[P1 AI味/口语预警] ({len(report['p1_ai_dialogue'])} 条)")
    for item in report["p1_ai_dialogue"][:30]:
        print("  -", item)
    if len(report["p1_ai_dialogue"]) > 30:
        print(f"  ... 其余 {len(report['p1_ai_dialogue']) - 30} 条请查看 --json-out")

    print(f"\n[P2 亲属称呼孤立异常] ({len(report['p2_kinship_anomalies'])} 条)")
    for item in report["p2_kinship_anomalies"]:
        print("  -", item)

    if report["p2_motif_hits"]:
        mh = report["p2_motif_hits"]
        print(f"\n[P2 情绪母题道具「{mh['keyword']}」分布] 共命中 {len(mh['episodes'])} 集: {mh['episodes']}")

    if args.show_amounts:
        print("\n[P2 全剧金额对照表]")
        for ep, vals in report["p2_amounts_summary"].items():
            print(f"  {ep}: {', '.join(vals)}")

    if args.json_out:
        Path(args.json_out).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\nJSON 报告已写入: {args.json_out}")


if __name__ == "__main__":
    main()
