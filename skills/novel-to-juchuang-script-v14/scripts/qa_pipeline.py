#!/usr/bin/env python3
"""
qa_pipeline.py - 火山剧创分批校验与原著追溯 (v1.4.3 A)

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
import fidelity
from shared_io import atomic_write_text, publish_pair


def read_checkpoint(path, start, lock):
    state = json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else {}
    if not isinstance(state, dict):
        raise ValueError("断点必须是 JSON 对象")
    prior = state.get("last_episode_number", 0)
    if type(prior) is not int or prior < 0:
        raise ValueError("断点集号应为非负整数")
    if prior + 1 != start:
        raise ValueError(f"上次通过第{prior}集，只能从第{prior + 1}集续写")
    if "project_lock" in state and lock is None:
        raise ValueError("断点已锁定项目，请提供原 --project，不能省略原著核对")
    if (prior or "project_lock" in state) and state.get("project_lock") != lock:
        raise ValueError("项目与上批不一致，请核对底稿或从首批重新审核")
    if not isinstance(state.get("last_episode_tail", ""), str):
        raise ValueError("断点尾段不是文本")
    for key in ("active_outfits", "tail_outfits", "outfit_catalog"):
        entries = state.get(key, {})
        if not isinstance(entries, dict):
            raise ValueError(f"断点 {key} 需要人物与造型的映射")
        for actor, value in entries.items():
            if not actor.strip():
                raise ValueError(f"断点 {key} 人名为空")
            if key == "outfit_catalog":
                if not isinstance(value, dict) or any(
                    not code or not isinstance(core, str) or vc.outfit_code(core) != code
                    for code, core in value.items()
                ):
                    raise ValueError(f"断点中 {actor} 的造型记录无效")
            elif not isinstance(value, str) or not vc.outfit_core(value):
                raise ValueError(f"断点 {key} 中 {actor} 的服装无效")
    return state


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
    if errs or p0_cnt or not g1.get("passed"):
        grade = "未通过，先修复阻断项"
    elif total >= 90:
        grade = "S级·仅程序检查"
    elif total >= 80:
        grade = "A级·仅程序检查"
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
    parser = argparse.ArgumentParser(description="羡阳 v1.4.3 A：只读审稿或校验并输出候选稿")
    parser.add_argument("--start-ep", type=int, default=1)
    parser.add_argument("--end-ep", type=int)
    parser.add_argument("--total", type=int)
    parser.add_argument("--project", help="原著、大纲、事实及分集限制 JSON")
    parser.add_argument("--input", "-i", required=True, help="待检草稿或终稿剧本 (.txt/.md)")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--output", "-o", help="清洗后的候选稿输出路径 (.txt)")
    mode.add_argument("--check-only", action="store_true", help="只读原稿，不清洗、不写稿、不推进断点")
    parser.add_argument("--bible", "-b", default=None, help="可选：asset_bible.json 路径")
    parser.add_argument("--save-tail", default=None, help="严格核对资产和上批断点，通过后同时提交候选稿和 state.json")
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
    if args.check_only and (args.save_tail or args.json_out):
        parser.error("只读核对不能写入断点或报告")
    if args.start_ep < 1 or any(x is not None and x < args.start_ep for x in (args.end_ep, args.total)):
        parser.error("起止集号或总集数不合法")
    paths = [Path(p).resolve() for p in (args.input, args.output, args.save_tail, args.json_out, args.project, args.bible) if p]
    if len(paths) != len(set(paths)):
        parser.error("输入、输出、台账和报告不能共用路径")
    state_path = Path(args.save_tail) if args.save_tail else None
    try:
        lock = fidelity.digest(args.project) if args.project else None
        state = read_checkpoint(state_path, args.start_ep, lock) if state_path else {}
    except (ValueError, OSError) as error:
        parser.error(f"无法校验项目或断点：{error}")
    if args.project:
        try:
            spec, chapters = fidelity.read_project(args.project)
        except (ValueError, OSError, KeyError, TypeError) as error:
            parser.error(f"无法读取锁定的原著和方案：{error}")
        if args.total is not None and args.total != spec["total"]:
            parser.error("总集数与已锁定方案不符")
        args.total = spec["total"]
        root = Path(args.project).resolve().parent
        if any((root / spec[k]).resolve() in paths for k in ("source", "plan")):
            parser.error("不能覆盖原著或大纲")

    in_path = Path(args.input)
    if not in_path.exists():
        print(f"[ERROR] 找不到输入文件: {in_path}", file=sys.stderr)
        sys.exit(1)

    bible = None
    if args.bible:
        bp = Path(args.bible)
        if bp.exists():
            bible = json.loads(bp.read_text(encoding="utf-8-sig"))
        else:
            parser.error("指定的资产表不存在")

    raw = in_path.read_text(encoding="utf-8-sig")
    cleaned = raw if args.check_only else vc.clean_markdown(raw)

    g1_report, episodes = vc.validate_script(
        cleaned, bible=bible, strict_assets=args.strict_assets or state_path is not None, checkpoint=state
    )
    g2_report = da.audit_script(cleaned, args.motif, bible, args.genre, args.start_ep, args.end_ep, args.total)
    if not episodes:
        g2_report["p0_blocking_and_structure"].append("未找到可核对的集号")
    if args.total and (args.end_ep or args.start_ep) > args.total:
        g2_report["p0_blocking_and_structure"].append("集号超过总集数")
    trace = fidelity.check(spec, chapters, episodes, g1_report["episodes"]) if args.project else None
    if trace:
        g2_report["p0_blocking_and_structure"].extend(trace["errors"])
    scorecard = compute_scorecard(g1_report, g2_report)

    sm = g1_report.get("summary", {})
    p0_list = g2_report.get("p0_blocking_and_structure", [])
    p1_list = g2_report.get("p1_ai_dialogue_and_pacing", [])

    print("============================================================")
    print(f" 羡阳 v1.4.3 A | 辅助评分: {scorecard['total']}/100 | {scorecard['grade']}")
    print("============================================================")
    print("只读核对，不写文件。" if args.check_only else f"候选稿: {args.output}")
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
            "source_audit": trace,
        }
        atomic_write_text(Path(args.json_out), json.dumps(merged, ensure_ascii=False, indent=2))
        print(f"\n完整双闸门 JSON 报告已写入: {args.json_out}")

    failed = not g1_report["passed"] or bool(p0_list)
    if failed:
        print("未通过：保留上次输出及断点。")
        sys.exit(2)
    if not args.check_only:
        try:
            if args.project and fidelity.digest(args.project) != lock:
                parser.error("审核期间项目已修改，请重新核验")
            if state_path:
                if read_checkpoint(state_path, args.start_ep, lock) != state:
                    parser.error("审核期间断点已变化，未提交本批")
                state_text = vc.build_tail_state(episodes, state, project_lock=lock)
                publish_pair(Path(args.output), cleaned, state_path, state_text)
            else:
                atomic_write_text(Path(args.output), cleaned)
        except (ValueError, OSError) as error:
            parser.error(f"提交失败：{error}")
    print("程序检查通过；仍需核对人物知情、因果、表演与改动范围。")


if __name__ == "__main__":
    main()
