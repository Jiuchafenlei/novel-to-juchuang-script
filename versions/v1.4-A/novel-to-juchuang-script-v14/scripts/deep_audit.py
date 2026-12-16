#!/usr/bin/env python3
"""
deep_audit.py - 火山剧创短剧深度质检引擎 (v1.2 · 活人对话与防电报增强版)

专查 validate_and_clean.py 之外的高阶导演级/编剧级问题：
  1. [P0] 走位与道具穿帮（全题材空间首镜锚点、多角色分句跨区瞬移、动态道具凭空冒出、
          超大物件掏兜物理穿帮、室内无视线桥切窗外楼下、集数断层/缺头字段、疑似角色名错字）
  2. [P1] 深层AI味与人机腔口语（对称排比金句、精准顿号自我总结PPT、法务/客服/鸡汤说教腔、
          预告片说破潜台词、电报碎句人机腔、背设定摘要开场白、机械全名称呼、站桩嘴炮墙、
          非大结局软收尾缺卡点、无主语诡异开门）
  3. [P2] 多维活人声纹分化度评估（句长/问叹/语气词密度/电报机预警）、全剧账目金额汇总、
          孤立亲属称呼、情绪母题 5 拍闭环检测

零外部依赖，Python 3.8+ 直接运行，支持 UTF-8 BOM 与全题材自动识别。
"""

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

# ---------------------------------------------------------------- episode parsing
CN_DIGITS = {"零": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
CN_UNITS = {"十": 10, "百": 100, "千": 1000, "万": 10000}


def parse_episode_number(header: str, fallback: int) -> int:
    m_num = re.search(r"第\s*(\d+)\s*集", header)
    if m_num:
        return int(m_num.group(1))
    m_cn = re.search(r"第\s*([零一二两三四五六七八九十百千万]+)\s*集", header)
    if not m_cn:
        return fallback
    total, current = 0, 0
    for ch in m_cn.group(1):
        if ch in CN_DIGITS:
            current = CN_DIGITS[ch]
        elif ch in CN_UNITS:
            unit = CN_UNITS[ch]
            if unit == 10 and current == 0:
                current = 1
            total += current * unit
            current = 0
    total += current
    return total if total > 0 else fallback


def split_episodes(text: str):
    """Split script by '第X集' headers (BOM-safe, supports Arabic/Chinese numerals & optional subtitles)."""
    text = text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    lines = text.split("\n")
    ep_re = re.compile(r"^第\s*[0-9一二三四五六七八九十百千万零两]+\s*集(?:\s*[:：]?\s*.*)?$")
    episodes = []
    cur = None
    for idx, line in enumerate(lines, start=1):
        st = line.strip()
        if ep_re.match(st) and len(st) <= 24:
            if cur is not None:
                episodes.append(cur)
            ep_num = parse_episode_number(st, len(episodes) + 1)
            cur = {"ep_num": ep_num, "header": st, "start_line": idx, "lines": [line]}
        elif cur is not None:
            cur["lines"].append(line)
    if cur is not None:
        episodes.append(cur)
    return [(e["ep_num"], e["start_line"], "\n".join(e["lines"])) for e in episodes]


# ---------------------------------------------------------------- P1: Deep AI-flavor dialogue patterns
AI_PARALLEL_PATTERNS = [
    (r"嘴上.{1,12}[，,].{0,4}心里.{1,12}", "对称排比金句（嘴上…心里…）"),
    (r"不仅.{1,14}而且.{1,14}", "书面递进排比（不仅…而且…）"),
    (r"哪怕.{1,14}也要.{1,14}", "戏剧化宣言句（哪怕…也要…）"),
    (r"宁可.{1,12}也不.{1,12}", "戏剧化对仗宣言（宁可…也不…）"),
    (r"表面.{1,12}[，,].{0,4}背地.{1,12}", "对称评价句（表面…背地…）"),
    (r"与其说.{1,12}不如说.{1,12}", "书面评论文腔（与其说…不如说…）"),
]

AI_LEGALESE_PATTERNS = [
    (r"书面《[^》]+》", "台词念出书面文书全称（应放道具特写，嘴上说白话）"),
    (r"《[^》]{8,}》", "台词中出现过长正式文件全称（建议移至道具特写）"),
    (
        r"高危风控|非本人授权|单方授权声明|依法主张|民事行为能力受限评估|"
        r"保留追究法律责任的权利|承担相应法律责任|根据相关法律法规|合同约定条款",
        "法务/银行说明书腔",
    ),
    (r"诚挚|务必|综上所述|归根结底|毫无疑问|总而言之|换言之|众所周知|不可否认|显而易见|从某种意义上", "书面公文/论文腔"),
    (r"真正强大的女人|成年人的崩溃|所有的馈赠都在暗中标好了价格|人生没有白走的路|你要学会先爱自己", "鸡汤说教/营销号金句腔"),
]

AI_TRAILER_PATTERNS = [
    (r"这回算第.{1,3}道|往后再谁敢.{2,12}我一笔一笔", "预告片旁白式说破潜台词"),
    (r"总有一天我会让你|从今天起我再也不|我要让你血债血偿|这一刻我终于明白|命运的齿轮", "悬浮预告片宣言腔"),
]

AI_EXPOSITION_PATTERNS = [
    (r"大家都知道(?:咱们|我们|这|他|她)", "替观众背设定腔（屋里人早就知道的事勿宣读）"),
    (r"(?:当年|以前)(?:咱们|我们).{2,14}[，,]如今已经[一二三四五六七八九十百\d]+年", "替观众背前情时间线腔"),
]

MODAL_PARTICLE_RE = re.compile(r"[啊呀嘛呢吧呗咯哎哟喂嗯哈哦呐]|行了|算了|得了|真是的|怎么了")

ANCIENT_TRANSLATIONESE_PATTERNS = [
    (r"事实上我必须告诉你|从原则上讲|毫无逻辑可言|我的老天|亲爱的", "古装剧现代翻译腔/出戏表达"),
]

PPT_ABSTRACT_BUZZWORDS = [
    "被裁", "裁员", "简历", "躺平", "欺负", "尊严", "底线", "原生家庭",
    "情绪价值", "自我感动", "道德绑架", "利益最大化", "精神内耗", "委屈", "牺牲",
]

# ---------------------------------------------------------------- P0: Universal blocking & prop rules
IMPOSSIBLE_POCKET_RE = re.compile(
    r"从.{0,6}(?:兜|口袋|裤兜|衣兜|上衣兜)里(?:掏出|摸出|拿出|抽出).{0,14}"
    r"(?:路由器|电脑|笔记本|行李箱|花盆|保温盒|大箱子|椅子|凳子|木箱|铁锅|电饭煲|热水瓶|暖壶|公文箱|长剑|长枪|古琴|琵琶|电风扇|菜刀)"
)
OBJECT_TURN_WHITE_RE = re.compile(
    r"把(?!(?:手指|指节|指尖|拳头|手背|手掌|嘴唇|脸色|双唇))([^，,。；;]{1,8}?)(?:捏|攥|握|扣)得发白"
)

UNIVERSAL_ZONES = [
    # 现代居家/办公/医院
    "阳台", "厨房", "主卧", "次卧", "小书房", "书房", "卫生间", "浴室", "楼道", "玄关",
    "护士站", "茶水间", "会议室", "电梯口", "天台", "住院病房", "病房",
    # 古装/宅院/年代
    "正厅", "堂屋", "内室", "偏房", "偏殿", "后院", "前院", "回廊", "耳房", "柴房", "屋顶", "阁楼", "库房",
    # 末世/船舱/营地
    "甲板", "船舱", "实验室", "指挥室", "观测台", "地下室",
]

MOVE_OR_LOOK_VERBS = re.compile(
    r"走回|走进|走出|走到|走过去|走过来|转身|往.{0,5}走|冲到|冲进|冲出|追到|追进|绕过|退回|迈进|迈出|"
    r"跨进|跨出|回到|站到|来到|推门|拉门|溜回|挤进|端着.{0,8}走|拎着.{0,8}走|奔向|掠过|跃上|踏入|"
    r"指着|盯向|望向|看向|瞥向|冲.{0,3}低喝|冲.{0,3}喊|切回|闪回"
)

# Universal baseline handheld props (supplemented dynamically by 本集核心道具 & asset_bible.json)
BASE_PROP_GROUPS = {
    "杯盏": ["水杯", "茶杯", "茶盏", "保温杯", "杯子", "酒杯", "茶碗", "搪瓷缸"],
    "账册相册": ["账本", "记账本", "老账本", "相册", "老相册"],
    "电子设备": ["路由器", "计算器", "录音笔", "平板", "笔记本电脑"],
    "证件文书": ["房产证", "房本", "公证书", "合同", "借条", "遗嘱", "圣旨", "奏折", "地契", "婚书"],
    "器物武器": ["匕首", "短刀", "长剑", "玉佩", "令牌", "折扇", "印章", "手电筒", "药瓶"],
}

PROP_SUDDEN_IMPACT_RE = re.compile(
    r"手里.{0,8}(?:咣当|掉|砸|摔|滑落|捏碎|抖)|(?:砸在|摔在|咣当|砸向|泼向|猛地摔|重重砸)"
)
PROP_SOURCE_RE = re.compile(
    r"(?:从|自).{0,10}(?:拿出|掏出|摸出|取出|抽出|拽出|拎出|翻出|解下|拔出|拾起|抓起|拿起|抄起|端起|端来|递来|接过)|"
    r"(?:拿起|抓起|端起|抄起|摸出|抽出|解下|拔出|拾起).{0,6}(?:桌上|茶几上|案上|柜上|架上|手边|身旁|腰间|袖中|怀里|包里|袋里|箱里|抽屉里|托盘里)|"
    r"(?:桌上的|茶几上的|案上的|柜上的|架上的|手边的|身旁的|腰间的|袖中的|怀里的|托盘里的)"
)

OUTDOOR_BELOW_RE = re.compile(
    r"(?:楼下|院外街道|院外街面|窗外马路|阁楼下|城楼下|楼外街面).{0,8}(?:敞开|老槐树|出租车|货车|轿车|街道|街面|院子|大门口|人群|马车|官兵|丧尸|停稳|驶来|走进|冲进)"
)
WINDOW_BRIDGE_RE = re.compile(r"窗边|窗前|阳台|推开窗|推窗|倚窗|倚栏|往下看|往下瞥|俯拍|窗外|探头")

# Broad universal spatial anchor regex (architectural, furniture, outdoor, period, ancient, sci-fi + safe spatial nouns)
ANCHOR_LOC_RE = re.compile(
    r"河湾|河滩|水边|地里|金属通道|矮墙下|进屋|玻璃门|棚下|电梯|田垄|田间|车边|车外|塔楼|屋顶|洞内|走道|树后|"
    r"木桶旁|电脑屏幕|电脑桌|电脑旁|凑近电脑|小隔间|铁锅旁|木箱跟前|上床|床上|床尾|地铺|枕边|屏幕上|取景框|门槛|门框|门侧|屋内|屋外|城外|荒路|路上|塔上|护罩边|门缝|车停在|车里|地上|地下室|[一二三四五六七八九十]楼|"
    r"桌上|电脑前|显示器前|屏幕前|键盘旁|河底|车顶|面包车|驾驶座|车门|车窗|后座|车尾|田边|栅栏|井台|木屋|木板|地板|河岸|河面|海边|海面|海岸|书架|墙头|洞口|隧道|天花板|床沿|灶台|锅边|磨坊|花盆旁|树旁|村道|入口|窗台|"
    r"客厅|餐桌|茶几|沙发|阳台|玄关|主卧|次卧|书房|厨房|走廊|楼道|门口|门边|门外|门前|门后|门内|木门|铁门|玻璃门|"
    r"院|堂屋|正厅|内室|偏房|偏殿|大殿|御书房|雅间|客栈|茶楼|酒楼|回廊|凉亭|柴房|营帐|城楼|阁楼|衙门|公堂|"
    r"病房|诊室|床边|床头|床前|病床|下铺|上铺|榻上|榻边|炕上|炕边|柜台|窗口|窗边|窗前|窗下|"
    r"桌前|桌旁|桌边|圆桌|方桌|木桌|案前|案旁|办公桌|工位|隔断|调解室|营业厅|"
    r"被告席|原告席|法庭|舞厅|货架|宿舍|路边|街口|街角|巷口|弄堂|墙角|墙边|墙根|拐角|角落|信箱|台阶|石阶|阶下|阶前|"
    r"公园|长椅|槐树|树下|树荫|步道|广场|马路|车厢|车内|车旁|车前|车后|医院|律所|餐馆|饭馆|孵化间|车间|厂房|"
    r"教室|操场|实验室|避难所|废墟|甲板|船舱|山坡|河边|岸边|桥头|村口|田埂|晒谷场|集市|码头|灶边|井边|柱旁|屏风旁|栏杆"
)

MYSTERY_DOOR_RE = re.compile(r"^(?:全景|远景|中景|近景|特写)?[：:]?\s*(?:防盗门|大门|房门|院门|铁门|木门)(?:轻响|吱呀|咔嗒|突然)?(?:打开|推开|开了)")
DOOR_CAUSE_RE = re.compile(r"敲门|门铃|钥匙|风|推|拉|踹|撞|开锁|门外|自动|感应")

# ---------------------------------------------------------------- P1/P2: Pacing, hooks, kinship, amounts
FLAT_ENDING_RE = re.compile(
    r"(?:早点睡吧|晚安|没事了|都过去了|一切都结束了|好好休息吧|明天见|回家睡觉吧|放心吧，没事的)[。！!]*$"
)
HOOK_RESCUE_RE = re.compile(r"特写|突然|猛地|骤然|响起|弹出|亮起|停住|一僵|僵住|裂开|推门|敲门|黑影|倒计时|红字|血|冷光")

KINSHIP_RE = re.compile(
    r"(?:大哥|二哥|三哥|四哥|大姐|二姐|三姐|四姐|大叔|二叔|三叔|四叔|"
    r"(?:大姑|二姑|三姑|四姑)(?!娘|子)|大姨|二姨|三姨|大舅|二舅|三舅|大伯|二伯|三伯)"
)
AMOUNT_RE = re.compile(
    r"(?:[一二两三四五六七八九十百千万零\d]+(?:\.\d+)?(?:万元|万两|万|千元|千两|千|百元|百两|百|元|块|两银子|贯|文)|逼近百万|上百万|几十万)"
)
ROBOTIC_TITLE_RE = re.compile(r"([\u4e00-\u9fa5]{2,3}(?:同学|先生|女士|小姐|同志|总监|经理|姑娘|公子|少爷))")
NON_SPEAKER_PREFIX_RE = re.compile(
    r"^(?:第\s*\d+|场次|场景|人物|本集|注|备注|说明|提示|时间|地点|上午|下午|晚上|次日|片刻后|画面|镜头)"
)

GENRE_KEYWORDS = {
    "modern": ["手机", "微信", "银行", "小区", "电梯", "公证", "医院", "律所", "客厅", "房产证", "公司", "物业", "防盗门"],
    "ancient": ["皇上", "陛下", "王爷", "大人", "公子", "姑娘", "丫鬟", "御书房", "偏殿", "圣旨", "银子", "客栈", "府邸", "正厅", "丫头", "奴婢", "微臣", "侯府"],
    "apocalypse": ["丧尸", "末世", "避难所", "异能", "晶核", "基地", "辐射", "觉醒", "变异", "物资箱", "尸潮"],
    "period": ["供销社", "工分", "粮票", "生产队", "知青", "大队部", "公社", "国营厂", "二八大杠", "搪瓷缸"],
    "campus": ["教室", "操场", "教导主任", "班主任", "期中考试", "晚自习", "宿舍楼", "校服", "黑板", "同桌"],
}


def detect_genre(text: str) -> str:
    scores = {g: sum(text.count(k) for k in kws) for g, kws in GENRE_KEYWORDS.items()}
    modern_score = scores["modern"]
    non_modern = {g: s for g, s in scores.items() if g != "modern"}
    best_g, best_s = max(non_modern.items(), key=lambda kv: kv[1])
    if best_s >= 5 and best_s > modern_score * 0.45:
        return best_g
    return "modern"


def split_top_level(text: str) -> list:
    items, buf, depth = [], [], 0
    for ch in text:
        if ch in "（(【[":
            depth += 1
            buf.append(ch)
        elif ch in "）)】]":
            depth = max(0, depth - 1)
            buf.append(ch)
        elif depth == 0 and ch in "、,，":
            tok = "".join(buf).strip()
            if tok:
                items.append(tok)
            buf = []
        else:
            buf.append(ch)
    tok = "".join(buf).strip()
    if tok:
        items.append(tok)
    return items


def extract_base_name(token: str) -> str:
    return re.split(r"[（(【\[]", token, maxsplit=1)[0].strip()


def hamming_dist_1(a: str, b: str) -> bool:
    if len(a) != len(b) or len(a) < 2:
        return False
    return sum(x != y for x, y in zip(a, b)) == 1


def check_ppt_self_summary(spoken: str) -> bool:
    """Detect unnatural顿号-stacked self-summary PPT monologues while ignoring everyday noun/name lists."""
    if spoken.count("、") < 2 or len(spoken) < 22:
        return False
    for run in re.findall(r"[^，,。！？!?；;：:]*、[^，,。！？!?；;：:]*", spoken):
        if run.count("、") < 2:
            continue
        items = [x.strip() for x in run.split("、") if x.strip()]
        if len(items) < 3:
            continue
        inner = items[1:-1]
        avg_inner = sum(len(x) for x in inner) / len(inner)
        buzz_hits = sum(1 for bw in PPT_ABSTRACT_BUZZWORDS if bw in run)
        if avg_inner >= 4.0 or (avg_inner >= 3.2 and buzz_hits >= 2) or buzz_hits >= 3:
            return True
    return False


def is_telegraph_clipped_line(spoken: str) -> bool:
    """Detect robotically period-chopped staccato telegram dialogue with zero human breath/particles."""
    if "。" not in spoken or MODAL_PARTICLE_RE.search(spoken):
        return False
    parts = [p.strip() for p in spoken.split("。") if p.strip()]
    if len(parts) >= 3 and (sum(len(p) for p in parts) / len(parts)) <= 6.5:
        return True
    if len(parts) == 2 and all(2 <= len(p) <= 7 for p in parts) and not re.search(r"[？?！!，,]", spoken):
        return True
    return False


def audit_script(text: str, motif: str = None, bible: dict = None, genre: str = "auto",
                 start_ep=1, end_ep=None, total=None) -> dict:
    bible = bible or {}
    detected_genre = detect_genre(text) if genre == "auto" else genre
    episodes = split_episodes(text)
    p0_issues = []
    p1_issues = []
    p2_notes = []

    kinship_locs = defaultdict(list)
    amount_by_ep = defaultdict(list)
    motif_keywords = [k.strip() for k in motif.split(",") if k.strip()] if motif else []
    motif_hits = []
    robotic_title_counts = Counter()
    all_char_mentions = Counter()

    # Voice differentiation stats: speaker -> list of spoken strings
    voice_lines = defaultdict(list)

    ep_nums = [e[0] for e in episodes]
    if not episodes:
        p0_issues.append("[结构] 未检测到任何标准集数标题（如 第1集）")
    else:
        last = end_ep if end_ep is not None else (total or start_ep + len(episodes) - 1)
        if (start_ep < 1 or last < start_ep or (total is not None and last > total)
                or last - start_ep + 1 != len(ep_nums) or
                any(n != start_ep + i for i, n in enumerate(ep_nums))):
            p0_issues.append(
                f"[结构] 期望连续第{start_ep}至{last}集；实际 {ep_nums[:5]}...{ep_nums[-3:]}"
            )

    bible_props = {k: [k] for k in bible.get("props", {}).keys() if len(k) >= 2}
    active_dialogue_patterns = (
        AI_PARALLEL_PATTERNS + AI_LEGALESE_PATTERNS + AI_TRAILER_PATTERNS + AI_EXPOSITION_PATTERNS
    )
    if detected_genre == "ancient":
        active_dialogue_patterns = active_dialogue_patterns + ANCIENT_TRANSLATIONESE_PATTERNS

    total_eps = len(episodes)

    for ep_idx, (ep_num, start_line, ep_text) in enumerate(episodes):
        if "本集人物：" not in ep_text:
            p0_issues.append(f"[第{ep_num}集] 缺少 `本集人物：` 头字段")
        if "本集核心道具：" not in ep_text:
            p0_issues.append(f"[第{ep_num}集] 缺少 `本集核心道具：` 头字段")
        if not re.search(r"^场次\s*1\b", ep_text, flags=re.M):
            p0_issues.append(f"[第{ep_num}集] 缺少 `场次1`")

        # Collect declared chars & dynamic props for this episode
        ep_prop_groups = {k: list(v) for k, v in BASE_PROP_GROUPS.items()}
        ep_prop_groups.update(bible_props)
        m_props = re.search(r"^本集核心道具：(.+)$", ep_text, flags=re.M)
        if m_props:
            for p in split_top_level(m_props.group(1)):
                p_clean = extract_base_name(p)
                if len(p_clean) >= 2 and p_clean not in {"无", "暂无", "略"}:
                    ep_prop_groups.setdefault(p_clean, [p_clean])
                    if p_clean not in ep_prop_groups[p_clean]:
                        ep_prop_groups[p_clean].append(p_clean)

        m_ep_chars = re.search(r"^本集人物：(.+)$", ep_text, flags=re.M)
        if m_ep_chars:
            for tok in split_top_level(m_ep_chars.group(1)):
                cname = extract_base_name(tok)
                if len(cname) >= 2:
                    all_char_mentions[cname] += 1

        if motif_keywords and any(k in ep_text for k in motif_keywords):
            motif_hits.append(ep_num)

        scene_blocks = re.split(r"(?=^场次\s*\d+)", ep_text, flags=re.M)
        cur_line = start_line
        ep_non_empty_lines = []

        for sb in scene_blocks:
            sb_lines = sb.splitlines()
            sm = re.match(r"^场次\s*(\d+)", sb)
            if not sm:
                cur_line += len(sb_lines)
                continue
            sc_num = int(sm.group(1))
            sc_tag = f"第{ep_num}集·场次{sc_num}"
            is_indoor = bool(re.search(r"/\s*内", sb[:180]))

            first_shot_checked = False
            seen_prop_groups = set()
            seen_window_bridge = False
            char_last_zone = {}
            consec_dialogue = 0
            consec_dialogue_chars = 0
            consec_actions = 0
            dialogue_wall_reported = False
            action_wall_reported = False
            telegraph_streak = defaultdict(int)
            telegraph_reported = set()

            scene_chars = []
            pm = re.search(r"^人物：(.+)$", sb, flags=re.M)
            if pm:
                for tok in split_top_level(pm.group(1)):
                    cname = extract_base_name(tok)
                    if 2 <= len(cname) <= 5:
                        scene_chars.append(cname)
                        all_char_mentions[cname] += 1

            for idx, raw in enumerate(sb_lines):
                ln = cur_line + idx
                s = raw.strip()
                if not s:
                    continue
                ep_non_empty_lines.append((ln, s))

                for am in AMOUNT_RE.findall(s):
                    if am not in amount_by_ep[ep_num]:
                        amount_by_ep[ep_num].append(am)
                for km in KINSHIP_RE.findall(s):
                    kinship_locs[km].append(f"第{ep_num}集L{ln}")

                if s.startswith("△"):
                    consec_dialogue = 0
                    consec_dialogue_chars = 0
                    consec_actions += 1
                    if consec_actions >= 6 and not action_wall_reported:
                        action_wall_reported = True
                        p1_issues.append(f"[{sc_tag} L{ln}] 连续 {consec_actions} 条△无对白（疑似哑剧流水账，除蒙太奇外建议穿插对白）")

                    body = s[1:].strip()
                    if IMPOSSIBLE_POCKET_RE.search(body):
                        p0_issues.append(f"[{sc_tag} L{ln}] 物理穿帮（超大物件掏兜）：{s}")
                    m_white = OBJECT_TURN_WHITE_RE.search(body)
                    if m_white:
                        p0_issues.append(
                            f"[{sc_tag} L{ln}] 物理语病（物件「{m_white.group(1)}」不会发白，应写握物指节发白）：{s}"
                        )

                    if not first_shot_checked:
                        first_shot_checked = True
                        if not ANCHOR_LOC_RE.search(body):
                            p0_issues.append(f"[{sc_tag} L{ln}] 首镜缺少明确空间位置锚点：{s[:52]}")

                    if MYSTERY_DOOR_RE.search(body) and not DOOR_CAUSE_RE.search(body):
                        if not any(c in body[:16] for c in scene_chars):
                            p1_issues.append(f"[{sc_tag} L{ln}] 门自动打开缺主语/动因（谁拉门或敲门？）：{s[:52]}")

                    if WINDOW_BRIDGE_RE.search(body):
                        seen_window_bridge = True
                    if is_indoor and OUTDOOR_BELOW_RE.search(body) and not seen_window_bridge:
                        p0_issues.append(f"[{sc_tag} L{ln}] 室内直切楼下/窗外缺窗边视线过渡：{s[:52]}")

                    # Multi-character clause-level cross-zone teleport detection
                    clauses = [cl.strip() for cl in re.split(r"[，,；;。]", body) if cl.strip()]
                    for cl in clauses:
                        mentioned_zones = [z for z in UNIVERSAL_ZONES if z in cl]
                        mentioned_chars = [c for c in scene_chars if c in cl]
                        if len(mentioned_zones) == 1 and len(mentioned_chars) == 1:
                            z, c = mentioned_zones[0], mentioned_chars[0]
                            prev_z = char_last_zone.get(c)
                            if prev_z and prev_z != z and not MOVE_OR_LOOK_VERBS.search(body):
                                if not any(k in body for k in ("远景", "俯拍", "特写", "窗外")):
                                    p0_issues.append(
                                        f"[{sc_tag} L{ln}] 疑似同角色跨区瞬移（「{c}」上镜在「{prev_z}」，"
                                        f"本镜直接到「{z}」且无移动动词）：{s[:52]}"
                                    )
                            char_last_zone[c] = z
                        elif len(mentioned_zones) >= 2 and len(mentioned_chars) == 1:
                            char_last_zone[mentioned_chars[0]] = mentioned_zones[-1]

                    # Dynamic prop spawn detection (with provenance awareness)
                    for group_name, aliases in ep_prop_groups.items():
                        if any(a in body for a in aliases):
                            if (
                                group_name not in seen_prop_groups
                                and idx > 4
                                and PROP_SUDDEN_IMPACT_RE.search(body)
                                and not PROP_SOURCE_RE.search(body)
                            ):
                                p0_issues.append(
                                    f"[{sc_tag} L{ln}] 道具疑似半场凭空冒出（前文未见「{group_name}」入场且未写出处）：{s[:52]}"
                                )
                            seen_prop_groups.add(group_name)

                elif "：" in s and not s.startswith(("场景：", "人物：", "本集人物：", "本集核心道具：")):
                    speaker_raw, spoken = s.split("：", 1)
                    if NON_SPEAKER_PREFIX_RE.match(speaker_raw.strip()):
                        continue
                    consec_actions = 0
                    consec_dialogue += 1
                    consec_dialogue_chars += len(re.sub(r"[\s，,。！？!?、；;：:…—]+", "", spoken))
                    if (consec_dialogue >= 8 and consec_dialogue_chars >= 95) or consec_dialogue >= 10:
                        if not dialogue_wall_reported:
                            dialogue_wall_reported = True
                            p1_issues.append(
                                f"[{sc_tag} L{ln}] 连续 {consec_dialogue} 句对白（{consec_dialogue_chars}字）无△镜头切换（疑似站桩嘴炮，建议补反应镜/动作）"
                            )

                    base_sp = extract_base_name(speaker_raw)
                    if 2 <= len(base_sp) <= 5:
                        all_char_mentions[base_sp] += 1
                        if "OS" not in speaker_raw.upper() and "画外音" not in speaker_raw:
                            voice_lines[base_sp].append(spoken.strip())

                    if check_ppt_self_summary(spoken):
                        p1_issues.append(f"[{sc_tag} L{ln}] 疑似顿号堆砌自我总结动机PPT：{s}")
                    if is_telegraph_clipped_line(spoken.strip()):
                        telegraph_streak[base_sp] += 1
                        if telegraph_streak[base_sp] >= 2 and base_sp not in telegraph_reported:
                            telegraph_reported.add(base_sp)
                            p1_issues.append(
                                f"[{sc_tag} L{ln}] 疑似电报碎句人机腔（「{base_sp}」连续多句生硬句号短断且无口语气口）：{s}"
                            )
                    else:
                        telegraph_streak[base_sp] = 0
                    for pat, label in active_dialogue_patterns:
                        if re.search(pat, spoken):
                            p1_issues.append(f"[{sc_tag} L{ln}] {label}：{s}")
                    for rt in ROBOTIC_TITLE_RE.findall(spoken):
                        robotic_title_counts[rt] += 1

            cur_line += len(sb_lines)

        # Non-finale flat wrap-up check (第4拍留扣)
        if (ep_num != total if total is not None else ep_idx < total_eps - 1) and len(ep_non_empty_lines) >= 2:
            last_ln, last_text = ep_non_empty_lines[-1]
            if not last_text.startswith("△") and "：" in last_text:
                _, tail_spoken = last_text.split("：", 1)
                if FLAT_ENDING_RE.search(tail_spoken.strip()) and not HOOK_RESCUE_RE.search(ep_non_empty_lines[-2][1]):
                    p1_issues.append(f"[第{ep_num}集 L{last_ln}] 非大结局集尾疑似软收尾缺卡点钩子：{last_text[:50]}")

    # Robotic full-name + title counts
    for title, cnt in robotic_title_counts.items():
        if cnt >= 3:
            p1_issues.append(f"[全剧称呼] 机械重复全名称呼「{title}」共出现 {cnt} 次（建议改为自然口语称呼）")

    # Near-duplicate character name typo check (edit distance = 1, rare <= 2 vs frequent >= 5)
    char_names = [n for n, c in all_char_mentions.items() if 2 <= len(n) <= 4]
    typo_suspects = []
    for i, a in enumerate(char_names):
        for b in char_names[i + 1:]:
            if hamming_dist_1(a, b):
                ca, cb = all_char_mentions[a], all_char_mentions[b]
                rare, freq = (a, b) if ca < cb else (b, a)
                if all_char_mentions[rare] <= 2 and all_char_mentions[freq] >= 5:
                    typo_suspects.append(
                        f"疑似角色名错字：「{rare}」(仅出现{all_char_mentions[rare]}次) 与 主角/高频角色「{freq}」({all_char_mentions[freq]}次) 仅差一字"
                    )
    for t in typo_suspects:
        p0_issues.append(f"[全剧人名] {t}")

    # Multi-dimensional living-voice differentiation check across top characters (v1.2)
    voice_stats = {}
    major_avgs, major_qs, major_exs, major_modals = [], [], [], []
    for sp, lines_list in sorted(voice_lines.items(), key=lambda kv: -len(kv[1]))[:6]:
        if len(lines_list) < 10:
            continue
        lens = [len(re.sub(r"[\s，,。！？!?、；;：:…—]+", "", x)) for x in lines_list]
        avg_l = round(sum(lens) / len(lens), 1)
        q_ratio = round(sum(1 for x in lines_list if "?" in x or "？" in x) / len(lines_list), 2)
        ex_ratio = round(sum(1 for x in lines_list if "!" in x or "！" in x) / len(lines_list), 2)
        short_ratio = round(sum(1 for l in lens if l <= 6) / len(lines_list), 2)
        modal_ratio = round(sum(1 for x in lines_list if MODAL_PARTICLE_RE.search(x)) / len(lines_list), 2)
        voice_stats[sp] = {
            "lines": len(lines_list),
            "avg_chars": avg_l,
            "question_ratio": q_ratio,
            "exclam_ratio": ex_ratio,
            "short_line_ratio": short_ratio,
            "modal_ratio": modal_ratio,
        }
        major_avgs.append(avg_l)
        major_qs.append(q_ratio)
        major_exs.append(ex_ratio)
        major_modals.append(modal_ratio)
        if len(lines_list) >= 12 and avg_l < 8.0 and modal_ratio < 0.08:
            p2_notes.append(
                f"角色「{sp}」平均句长仅 {avg_l} 字且口语语气词极少（{int(modal_ratio*100)}%），疑似被过度压成电报机腔，请检查是否缺少真人呼吸与气口。"
            )
    if (
        len(major_avgs) >= 3
        and (max(major_avgs) - min(major_avgs)) < 1.2
        and (max(major_qs) - min(major_qs)) < 0.12
        and (max(major_exs) - min(major_exs)) < 0.12
        and (max(major_modals) - min(major_modals)) < 0.12
    ):
        p2_notes.append(
            f"核心角色在句长({min(major_avgs)}~{max(major_avgs)}字)、问叹与语气词维度全面趋同，建议对照 voices 拉开人物态度与说话节奏。"
        )

    # Kinship anomalies
    kinship_warnings = []
    for k, locs in sorted(kinship_locs.items()):
        if len(locs) == 1:
            kinship_warnings.append(f"孤立亲属称呼「{k}」全剧仅出现 1 次（{locs[0]}），请确认是否笔误")

    # Motif 5-beat arc evaluation
    motif_report = None
    if motif_keywords:
        early_cut = max(2, int((total or total_eps) * 0.2))
        finale_cut = max(1, (total or total_eps) - 1)
        has_early = any(e <= early_cut for e in motif_hits)
        has_mid = any(early_cut < e < finale_cut for e in motif_hits)
        has_finale = any(e >= finale_cut for e in motif_hits)
        arc_status = (
            "闭环完整（前立意+中推进+终收口）"
            if (has_early and has_mid and has_finale and len(motif_hits) >= 3)
            else ("已命中但缺闭环段（检查前20%/中段/大结局）" if motif_hits else "全剧未命中")
        )
        motif_report = {
            "keywords": motif_keywords,
            "episodes": motif_hits,
            "count": len(motif_hits),
            "arc_status": arc_status,
        }

    return {
        "total_episodes": total_eps,
        "detected_genre": detected_genre,
        "p0_blocking_and_structure": p0_issues,
        "p1_ai_dialogue_and_pacing": p1_issues,
        "p2_voice_stats": voice_stats,
        "p2_voice_notes": p2_notes,
        "p2_kinship_anomalies": kinship_warnings,
        "p2_motif_hits": motif_report,
        "p2_amounts_summary": {f"第{k}集": v for k, v in sorted(amount_by_ep.items()) if v},
    }


def main():
    parser = argparse.ArgumentParser(
        description="火山剧创短剧深度质检引擎 v1.1 (全题材走位/道具 + 精准去AI味 + 节奏卡点 + 声纹分化 + 母题闭环)"
    )
    parser.add_argument("--input", "-i", required=True, help="剧本纯文本文件路径")
    parser.add_argument("--start-ep", type=int, default=1)
    parser.add_argument("--end-ep", type=int)
    parser.add_argument("--total", type=int)
    parser.add_argument("--bible", "-b", default=None, help="可选：asset_bible.json 路径（用于动态加载全剧道具）")
    parser.add_argument(
        "--genre",
        default="auto",
        choices=["auto", "modern", "ancient", "period", "apocalypse", "campus"],
        help="题材模式（默认 auto 自动识别）",
    )
    parser.add_argument("--motif", default=None, help="可选：情绪母题道具关键词，支持逗号分隔多个近义词（如 铅笔杠,黑杠）")
    parser.add_argument("--json-out", default=None, help="可选：输出完整 JSON 报告路径")
    parser.add_argument("--show-amounts", action="store_true", help="打印全剧各集金额对照表")
    parser.add_argument("--show-voices", action="store_true", help="打印核心角色声纹统计（句长/问叹比）")
    parser.add_argument("--strict", action="store_true", help="严格闸门模式：存在任意 P0 问题时返回非 0 退出码 (2)")
    args = parser.parse_args()

    path = Path(args.input)
    if not path.exists():
        print(f"[ERROR] 找不到文件: {path}", file=sys.stderr)
        sys.exit(1)

    bible = None
    if args.bible:
        bp = Path(args.bible)
        if bp.exists():
            bible = json.loads(bp.read_text(encoding="utf-8-sig"))

    text = path.read_text(encoding="utf-8-sig")
    report = audit_script(text, args.motif, bible, args.genre, args.start_ep, args.end_ep, args.total)

    print(f"=== 深度质检报告 v1.2 | 共 {report['total_episodes']} 集 | 识别题材: {report['detected_genre']} ===")
    print(f"\n[P0 走位/道具/结构/错字预警] ({len(report['p0_blocking_and_structure'])} 条)")
    for item in report["p0_blocking_and_structure"][:30]:
        print("  -", item)
    if len(report["p0_blocking_and_structure"]) > 30:
        print(f"  ... 其余 {len(report['p0_blocking_and_structure']) - 30} 条请查看 --json-out")

    print(f"\n[P1 AI味/口语/节奏卡点预警] ({len(report['p1_ai_dialogue_and_pacing'])} 条)")
    for item in report["p1_ai_dialogue_and_pacing"][:30]:
        print("  -", item)
    if len(report["p1_ai_dialogue_and_pacing"]) > 30:
        print(f"  ... 其余 {len(report['p1_ai_dialogue_and_pacing']) - 30} 条请查看 --json-out")

    if args.show_voices or report["p2_voice_notes"]:
        print("\n[P2 核心角色声纹分化统计]")
        for sp, st in report["p2_voice_stats"].items():
            print(
                f"  - {sp}: {st['lines']}句 | 均长 {st['avg_chars']}字 | 短句(<=6字) {int(st['short_line_ratio']*100)}%"
                f" | 问句 {int(st['question_ratio']*100)}% | 叹句 {int(st['exclam_ratio']*100)}%"
                f" | 语气词 {int(st.get('modal_ratio', 0)*100)}%"
            )
        for note in report["p2_voice_notes"]:
            print("  *", note)

    print(f"\n[P2 亲属称呼孤立异常] ({len(report['p2_kinship_anomalies'])} 条)")
    for item in report["p2_kinship_anomalies"]:
        print("  -", item)

    if report["p2_motif_hits"]:
        mh = report["p2_motif_hits"]
        print(
            f"\n[P2 情绪母题道具「{'/'.join(mh['keywords'])}」] 共命中 {mh['count']} 集: {mh['episodes']} -> {mh['arc_status']}"
        )

    if args.show_amounts:
        print("\n[P2 全剧金额对照表]")
        for ep, vals in report["p2_amounts_summary"].items():
            print(f"  {ep}: {', '.join(vals)}")

    if args.json_out:
        out_p = Path(args.json_out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\nJSON 报告已写入: {args.json_out}")

    if args.strict and report["p0_blocking_and_structure"]:
        sys.exit(2)


if __name__ == "__main__":
    main()
