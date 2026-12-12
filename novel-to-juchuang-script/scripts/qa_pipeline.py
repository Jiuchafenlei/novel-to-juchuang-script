#!/usr/bin/env python3
"""
qa_pipeline.py - 火山剧创双闸门一键终审与工业爆款五维评分卡 (v1.2)

单命令串行执行：
  Gate 1: validate_and_clean.py（清洗格式 + 剧创规范 + 时长 + 合规 + 资产锁 + 跨集连戏）
  Gate 2: deep_audit.py（全题材走位/道具穿帮 + 精准去AI味 + 节奏卡点 + 声纹分化 + 母题闭环）
并汇总输出 100 分制工业爆款五维评分卡与剧创制作成本预估面板。
零外部依赖，纯 Python 标准库。
"""

import argparse
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import validate_and_clean as vc  # noqa: E402
import deep_audit as da  # noqa: E402


def compute_scorecard(g1: dict, g2: dict) -> dict:
    """Compute a transparent 100-point industrial hit-drama readiness scorecard."""
    sm = g1.get("summary", {})
    eps = max(sm.get("episode_count", 1), 1)

    # 1. 合规安全分 (20分)
    comp_hits = sm.get("compliance_hits", 0)
    s_compliance = max(0, 20 - min(20, comp_hits * 4))

    # 2. 剧创解析友好度 (20分)
    errs = sm.get("total_errors", 0)
    s_parser = max(0, 20 - min(20, errs * 3))

    # 3. 资产锁与走位防穿帮分 (20分)
    p0_cnt = len(g2.get("p0_blocking_and_structure", []))
    asset_pen = sm.get("outfit_conflicts", 0) * 3 + sm.get("similar_scene_pairs", 0) * 2 + p0_cnt * 3
    s_blocking = max(0, 20 - min(20, asset_pen))

    # 4. 爆款节奏与时长控制分 (20分，长剧按集比例归一化)
    dur_pen = sm.get("eps_under_60", 0) * 6 + sm.get("eps_under_70", 0) * 2 + sm.get("eps_over_150", 0) * 2
    pacing_p1 = sum(1 for x in g2.get("p1_ai_dialogue_and_pacing", []) if "站桩" in x or "流水账" in x or "软收尾" in x)
    pacing_pen = int(round((pacing_p1 / eps) * 30)) if eps >= 10 else pacing_p1 * 3
    s_pacing = max(0, 20 - min(20, dur_pen + pacing_pen))

    # 5. 真人口语与人设分化分 (20分，长剧按集比例归一化)
    ai_p1 = sum(1 for x in g2.get("p1_ai_dialogue_and_pacing", []) if "站桩" not in x and "流水账" not in x and "软收尾" not in x)
    voice_pen = 2 if g2.get("p2_voice_notes") else 0
    ai_pen = int(round((ai_p1 / eps) * 45)) if eps >= 10 else ai_p1 * 3
    s_dialogue = max(0, 20 - min(20, ai_pen + voice_pen))

    total = s_compliance + s_parser + s_blocking + s_pacing + s_dialogue
    if errs > 0:
        grade = "BLOCKED（存在硬错误，禁导剧创）"
    elif total >= 90:
        grade = "S级·可直接投剧创"
    elif total >= 80:
        grade = "A级·微调即投产"
    elif total >= 65:
        grade = "B级·需定向返修"
    else:
        grade = "C级·需深度重修"

    return {
        "total": total,
        "grade": grade,
        "dimensions": {
            "合规安全 (20)": s_compliance,
            "剧创解析 (20)": s_parser,
            "资产与走位防穿帮 (20)": s_blocking,
            "爆款节奏与时长 (20)": s_pacing,
            "真人口语与声纹 (20)": s_dialogue,
        },
    }


def main():
    parser = argparse.ArgumentParser(description="火山剧创双闸门一键终审 + 爆款工业评分卡 (v1.2)")
    parser.add_argument("--input", "-i", required=True, help="待检草稿或终稿剧本 (.txt/.md)")
    parser.add_argument("--output", "-o", required=True, help="清洗后的纯剧本输出路径 (.txt)")
    parser.add_argument("--bible", "-b", default=None, help="可选：asset_bible.json 路径")
    parser.add_argument("--save-tail", default=None, help="可选：校验通过时自动更新 state.json")
    parser.add_argument("--motif", default=None, help="可选：情绪母题道具关键词（支持逗号分隔）")
    parser.add_argument(
        "--genre",
        default="auto",
        choices=["auto", "modern", "ancient", "period", "apocalypse", "campus"],
        help="题材模式（默认 auto）",
    )
    parser.add_argument("--strict", action="store_true", help="严格模式：Gate1 错误或 Gate2 P0 均返回退出码 2")
    parser.add_argument("--strict-assets", action="store_true", help="资产冲突与连戏换装直接升级为 Gate1 [ERROR]")
    parser.add_argument("--json-out", default=None, help="可选：输出双闸门合并 JSON 报告路径")
    parser.add_argument("--show-amounts", action="store_true", help="打印各集金额对照表")
    args = parser.parse_args()

    in_path = Path(args.input)
    if not in_path.exists():
        print(f"[ERROR] 找不到输入文件: {in_path}", file=sys.stderr)
        sys.exit(1)

    bible = None
    if args.bible:
        bp = Path(args.bible)
        if bp.exists():
            bible = json.loads(bp.read_text(encoding="utf-8-sig"))

    raw = in_path.read_text(encoding="utf-8-sig")
    cleaned = vc.clean_markdown(raw)
    out_path = Path(args.output)
    vc._atomic_write_text(out_path, cleaned)

    g1_report, episodes = vc.validate_script(cleaned, bible=bible, strict_assets=args.strict_assets)
    if args.save_tail and g1_report["passed"] and episodes:
        vc.save_last_episode_tail(episodes, Path(args.save_tail))

    g2_report = da.audit_script(cleaned, motif=args.motif, bible=bible, genre=args.genre)
    scorecard = compute_scorecard(g1_report, g2_report)

    sm = g1_report.get("summary", {})
    p0_list = g2_report.get("p0_blocking_and_structure", [])
    p1_list = g2_report.get("p1_ai_dialogue_and_pacing", [])

    print("============================================================")
    print(f" 火山剧创双闸门终审报告 (v1.2) | 综合评分: {scorecard['total']}/100 | {scorecard['grade']}")
    print("============================================================")
    print(f"输出纯剧本: {out_path}")
    print(f"识别题材  : {g2_report['detected_genre']} | 总集数: {sm.get('episode_count', 0)} 集")
    print(
        f"资产预算  : 人物 {sm.get('unique_characters', 0)} | 独立造型卡 {sm.get('unique_outfits', 0)}"
        f" (冲突 {sm.get('outfit_conflicts', 0)}) | 独立场景 {sm.get('unique_scenes', 0)}"
        f" (相似对 {sm.get('similar_scene_pairs', 0)}) | 核心道具 {sm.get('unique_props', 0)}"
    )
    print(
        f"时长分布  : {sm.get('min_sec', 0)}s ~ {sm.get('max_sec', 0)}s"
        f" (均 {sm.get('avg_sec', 0)}s | 总约 {round(sm.get('total_estimated_sec', 0)/60, 1)} 分钟)"
        f" | <60s:{sm.get('eps_under_60', 0)} <70s:{sm.get('eps_under_70', 0)} >150s:{sm.get('eps_over_150', 0)}"
    )
    print("五维评分  : " + " | ".join(f"{k}: {v}" for k, v in scorecard["dimensions"].items()))
    print("------------------------------------------------------------")
    print(
        f"[Gate 1 剧创合规与格式] {'PASS' if g1_report['passed'] else 'FAIL'}"
        f" | ERROR: {sm.get('total_errors', 0)} | WARN: {sm.get('total_warnings', 0)}"
    )
    for err in g1_report["global_issues"][:10]:
        print(f"  [G1-ERR]  {err}")
    shown_ep_err = 0
    for ep in g1_report["episodes"]:
        for err in ep["errors"]:
            if shown_ep_err < 15:
                print(f"  [G1-ERR]  {ep['header']} {err}")
                shown_ep_err += 1
    if sm.get("total_errors", 0) > len(g1_report["global_issues"]) + shown_ep_err:
        print(f"  ... 更多 Gate1 错误请用 --json-out 或单独运行 validate_and_clean.py 查看")

    print(
        f"\n[Gate 2 深度质检] P0 走位/道具/错字: {len(p0_list)} 条"
        f" | P1 AI味/节奏: {len(p1_list)} 条 | P2 孤立称呼: {len(g2_report['p2_kinship_anomalies'])} 条"
    )
    for item in p0_list[:15]:
        print(f"  [G2-P0]   {item}")
    for item in p1_list[:15]:
        print(f"  [G2-P1]   {item}")
    for item in g2_report["p2_kinship_anomalies"][:10]:
        print(f"  [G2-P2]   {item}")
    for note in g2_report["p2_voice_notes"]:
        print(f"  [声纹]    {note}")
    if g2_report["p2_motif_hits"]:
        mh = g2_report["p2_motif_hits"]
        print(f"  [母题]    「{'/'.join(mh['keywords'])}」命中 {mh['count']} 集 {mh['episodes']} -> {mh['arc_status']}")

    if args.show_amounts and g2_report["p2_amounts_summary"]:
        print("\n[全剧金额对照表]")
        for ep, vals in g2_report["p2_amounts_summary"].items():
            print(f"  {ep}: {', '.join(vals)}")

    if args.json_out:
        merged = {
            "scorecard": scorecard,
            "gate1_validate": g1_report,
            "gate2_deep_audit": g2_report,
        }
        vc._atomic_write_text(Path(args.json_out), json.dumps(merged, ensure_ascii=False, indent=2))
        print(f"\n完整双闸门 JSON 报告已写入: {args.json_out}")

    failed = (not g1_report["passed"]) or (args.strict and len(p0_list) > 0)
    sys.exit(2 if failed else 0)


if __name__ == "__main__":
    main()
