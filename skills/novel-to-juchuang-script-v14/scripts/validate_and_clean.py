#!/usr/bin/env python3
"""Clean, validate, and export AI short-drama scripts for Volcengine Juchuang import.

Checks: format, viral pacing, shot-scale transitions, asset_bible consistency, natural dialogue
(AI cliche / functional tone / written-language / TTS ambiguity), 2026 compliance hints,
scene-level character & outfit lock, cross-episode outfit continuity & variants, similar scene names,
prop naming consistency, and production asset-cost summary.

Edition: xianyang (羡阳) v1.2
"""

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from pathlib import Path

from episode_numbers import split_episodes

from shared_io import atomic_write_text as _atomic_write_text

# ---------------------------------------------------------------- word lists
PSYCHOLOGICAL_WORDS = [
    "心里想", "心想", "暗自", "内心", "心中", "感到", "觉得", "意识到",
    "回忆起", "想起了", "思索", "盘算", "暗道", "心头一震", "心下一沉",
    "心里不是滋味", "五味杂陈", "情绪复杂", "涌上心头", "心如刀绞", "暗想",
]

AMBIGUOUS_PRONOUNS = [
    "他", "她", "那人", "对方", "男人", "女人", "少女", "少年", "老者", "来人",
]

SAFE_COMPOUND_WORDS = [
    "其他", "其它", "吉他", "排他", "利他", "无他", "他日", "他乡", "他人", "他处", "他物",
    "应对方案", "应对方式", "应对方法", "应对方向", "核对方案", "比对方案", "反对方案",
    "针对方案", "配对方式", "相对方向", "绝对方向", "原来人", "本来人", "从来人", "未来人", "后来人",
]
SAFE_COMPOUND_RES = [
    re.compile(r"(?:应|反|针|核|比|配|相|绝|双|多|单)对方(?:案|式|法|向|针)"),
    re.compile(r"(?:原|本|从|未|后|过|向|近|历|将)来人"),
]

SPECIAL_SPEAKERS = {"旁白", "画外音", "系统", "众人", "群众", "画外", "OS", "广播", "电话", "店员", "路人", "服务员", "保安", "司机", "护士"}
OFFSCREEN_SPEAKER_RE = re.compile(
    r"OS|画外音|画外|电话里|电话那头|听筒|广播|对讲机|喇叭|视频里|语音里|手机里|门外声|墙外声",
    re.IGNORECASE,
)
NON_SPEAKER_PREFIX_RE = re.compile(
    r"^(?:第\s*\d+|场次|场景|人物|本集|注|备注|说明|提示|旁注|时间|地点|上午|下午|晚上|凌晨|次日|片刻后|几分钟后|半小时后|画面|镜头|字幕)"
)

# Natural dialogue (§7)
AI_CLICHE_PHRASES = [
    "你在玩火", "引起了我的注意", "你逃不掉", "付出代价", "你配吗", "你找死",
    "敢动我的人", "我的女人", "你以为你是谁", "天凉了", "从今往后", "我不允许",
    "这不可能", "怎么会这样", "给我滚", "命运的齿轮", "一切才刚刚开始",
]
AI_CLICHE_REGEXES = [
    (re.compile(r"(?<![挺蛮怪没啥不])有意思(?![吗呢嘛])"), "有意思"),
]
WRITTEN_WORDS = [
    "然而", "此刻", "竟然", "无比", "顿时", "倘若", "与此同时", "毋庸置疑", "不禁", "宛如", "仿佛",
    "继而", "遂", "旋即", "岂料", "殊不知",
]
FUNCTIONAL_TONE_PATTERNS = [
    (re.compile(r"^(?:邻居|同事|大家|各位|阿姨|叔叔|大哥|大姐|先生|女士|您)?你好[，,！!。]"), "客服腔（真人很少这样开口）"),
    (re.compile(r"必须让|一定要让|绝不允许|坚决|誓要|务必"), "口号/声明腔（落到具体行动更自然）"),
    (re.compile(r"整栋楼|整个小区|全城|全网都|全公司都"), "上帝视角科普腔（角色是否真能知道全局？）"),
]
RELATION_PREFIX = (
    "前夫|前妻|前继兄|前继姐|继兄|继姐|继弟|继妹|继母|继父|未婚夫|未婚妻|前任|前男友|前女友|"
    "发小|表哥|表姐|表弟|表妹|堂哥|堂姐|堂弟|堂妹|婆婆|公公|岳父|岳母|小姑子|小叔子"
)
CLICHE_EMOTION_TAGS = ["冷笑", "眼神冰冷", "嘴角微扬", "邪魅", "居高临下", "不屑", "冷冷", "嗤笑"]

# High-frequency literary idioms that hurt Juchuang storyboard prompt extraction (§8.2)
VISUAL_IDIOMS = list(dict.fromkeys([
    # 情绪与神态
    "大惊失色", "目瞪口呆", "瞠目结舌", "咬牙切齿", "怒不可遏", "气急败坏", "欣喜若狂", "喜出望外",
    "惊慌失措", "手忙脚乱", "不知所措", "面如土色", "脸色惨白", "垂头丧气", "失魂落魄", "歇斯底里",
    "泪流满面", "痛哭流涕", "热泪盈眶", "破涕为笑", "心灰意冷", "魂不守舍", "忐忑不安", "心神不宁",
    "如释重负", "恍然大悟", "百感交集", "五味杂陈", "义愤填膺", "嗤之以鼻", "不屑一顾", "不以为然",
    "若有所思", "胸有成竹", "不动声色", "泰然自若", "从容不迫", "慢条斯理", "面无表情", "漫不经心",
    "心不在焉", "居高临下", "盛气凌人", "咄咄逼人", "趾高气昂", "耀武扬威", "颐指气使", "唯唯诺诺",
    "战战兢兢", "瑟瑟发抖", "诚惶诚恐", "如履薄冰", "畏畏缩缩", "眉飞色舞", "喜形于色", "笑逐颜开",
    "怒目圆睁", "青筋暴起", "满脸通红", "魂飞魄散", "毛骨悚然", "不寒而栗", "无地自容", "羞愧难当",
    "理直气壮", "斩钉截铁", "心花怒放", "哭笑不得", "勃然大怒", "火冒三丈", "暴跳如雷",
    "洋洋得意", "沾沾自喜", "幸灾乐祸", "冷若冰霜", "杀气腾腾", "凶神恶煞", "楚楚可怜", "梨花带雨",
    # 动作与仪态
    "鬼鬼祟祟", "东张西望", "左顾右盼", "狼狈不堪", "落荒而逃", "仓皇而逃", "夺门而出", "拂袖而去",
    "扬长而去", "大步流星", "箭步如飞", "健步如飞", "霍然起身", "昂首挺胸", "披头散发", "衣衫不整",
    "蓬头垢面", "连滚带爬", "跌跌撞撞", "蹑手蹑脚", "大摇大摆", "脱口而出", "不假思索", "支支吾吾",
    "吞吞吐吐", "结结巴巴", "喋喋不休", "哑口无言", "语无伦次", "手舞足蹈", "手足无措", "呆若木鸡",
    # 群体与气氛
    "剑拔弩张", "针锋相对", "水火不容", "鸦雀无声", "哄堂大笑", "议论纷纷", "七嘴八舌", "交头接耳",
    "窃窃私语", "面面相觑", "大眼瞪小眼", "人仰马翻", "乱作一团", "鸡飞狗跳", "一哄而散",
]))

ACRONYM_RE = re.compile(r"(?<![A-Za-z])[A-Za-z]{2,}(?![A-Za-z])")
ACRONYM_ALLOW = {"OK", "ok", "Ok", "PK", "pk", "CT", "APP", "App", "VIP", "ICU", "DNA", "B超", "ATM", "POS"}

# Compliance hints (§10/§11) — warnings only, human judgment required
COMPLIANCE_PATTERNS = {
    "拜金炫富": ["黑卡", "无限额", "支票", "包养", "金丝雀", "小三上位", "总统套房", "天价彩礼", "一掷千金", "包下整层", "买下整栋"],
    "渲染暴力": ["血肉模糊", "虐杀", "肢解", "开膛", "剁手", "断指", "挖眼", "活埋", "鲜血喷溅", "血溅", "扇耳光"],
    "低俗擦边": ["强吻", "强扑", "撕衣", "撕开衣服", "走光", "湿身", "春光乍泄"],
    "封建迷信": ["改命", "下蛊", "冥婚", "符水", "借运"],
}
CHILD_WORDS = ["萌宝", "宝宝", "小团子", "奶娃", "幼儿园", "小学生", "三岁", "四岁", "五岁", "六岁", "七岁"]
ADULT_TROPE_WORDS = ["总裁", "霸总", "复仇", "算计", "腹黑", "霸凌", "校霸", "黑化", "追妻", "报复"]

# Visual-asset & prop avoidance (§9 / §11.2) — warnings only
RMB_VISUAL_WORDS = [
    "人民币", "百元大钞", "毛爷爷", "大团结", "红票子", "百元钞", "十元钞", "纸币", "钞票",
    "一沓现金", "一叠现金", "数钞票", "点钞", "数钱", "甩钱", "撒钱", "钱箱", "真钞", "假钞",
]
UNIFORM_VISUAL_WORDS = [
    "军装", "军服", "军大衣", "军绿", "国防绿", "军帽", "军靴", "军衔", "军徽",
    "迷彩", "作训服", "武装带", "红领章", "领章", "肩章", "帽徽",
    "警服", "大盖帽", "制服帽", "民兵服", "战术背心", "背枪",
]
BRAND_LOGO_WORDS = [
    "爱马仕", "香奈儿", "路易威登", "古驰", "迪奥", "普拉达", "劳力士", "百达翡丽", "理查德米勒",
    "茅台", "五粮液", "法拉利", "兰博基尼", "迈巴赫", "劳斯莱斯", "保时捷", "玛莎拉蒂",
    "奔驰", "宝马", "奥迪", "苹果手机",
]
BRAND_LOGO_ASCII_RE = re.compile(r"(?<![A-Za-z])(?:LV|iPhone|Gucci|Hermes|Chanel|Rolex)(?![A-Za-z])", re.IGNORECASE)
APP_BRAND_WORDS = [
    "微信", "支付宝", "抖音", "快手", "小红书", "美团", "淘宝", "拼多多", "微博", "闲鱼", "钉钉",
]
SMOKE_DRINK_WORDS = [
    "点烟", "抽烟", "吸烟", "香烟", "卷烟", "吐烟圈", "吐出烟雾", "吞云吐雾",
    "叼着烟", "叼烟", "掐灭烟头", "烟灰缸", "灌白酒", "猛灌白酒", "烂醉", "灌酒", "劝酒",
]
PRIVACY_ID_REGEXES = [
    (re.compile(r"[京津沪渝冀豫云辽黑湘皖鲁新苏浙赣鄂桂甘晋蒙陕吉闽贵粤青藏川宁琼][A-Z][·•\-\s]?[A-Z0-9]{5,6}"), "真实车牌"),
    (re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)"), "11位手机号"),
    (re.compile(r"(?<!\d)\d{17}[\dXx](?!\d)"), "18位身份证号"),
]
VISUAL_AVOID_HINTS = {
    "人民币画面": "画面/道具避免出现真实人民币图样，改用封口牛皮纸信封、蓝布手帕包、借条、结算单、收据或实物抵账（台词报金额不受影响，见§11.2）。",
    "军警制式服饰": "AI 看到军绿/迷彩/制服词易自动补画红星或领章导致图审拒稿，改用炭黑、深藏青、深褐、烟灰等便装或工装词（见§11.2）。",
    "商业品牌": "画面/道具避免真实商业品牌名与 Logo，按材质与外形改写（如黑色皮质托特包、黑色商务轿车、银壳机械表，见§11.2）。",
    "商业平台UI": "画面/道具建议将具体 App 品牌词泛化为「聊天界面/消息弹窗/转账界面/短视频页/联系人」，规避平台标识与界面穿帮。",
    "烟酒特写": "广电与平台严控抽烟与酗酒镜头且 AI 抽烟手部易画崩，改用喝热茶、敲桌、转笔、捏茶杯或未点燃物件替代（见§11.2）。",
    "隐私与号牌": "避免真实车牌/手机号/身份证号，改拍车头轮廓、来电备注名或虚焦证件红章（见§11.2）。",
}

# Asset lock (§9)
CLOTHING_NOUNS = (
    r"(?:外套|西装|礼服|裙子|长裙|棉裙|连衣裙|衬衫|衬衣|毛衣|风衣|大衣|夹克|卫衣|T恤|"
    r"裤子|牛仔裤|旗袍|古装|戏服|睡衣|浴袍|婚纱|工装|工作服|制服|校服|白大褂|警服|"
    r"衣服|衣裳|新衣|便装|正装|礼装|运动服|冲锋衣|羽绒服|长衫|长袍|锦袍|襦裙|斗篷|棉袄|马甲)"
)
OUTFIT_CHANGE_RE = re.compile(
    rf"(?:换上|换好|换成|换了|改穿|脱下|脱掉|褪下|穿上|套上)[^，,。；;]{{0,8}}{CLOTHING_NOUNS}"
    rf"|{CLOTHING_NOUNS}[^，,。；;]{{0,4}}(?:脱下|脱掉|换掉)"
    rf"|换了(?:一身|套衣服|件衣服|身衣服)"
)
OFFSCREEN_BEFORE_RE = re.compile(
    r"(?:照片里的|相框里的|屏幕上的|视频里的|监控里的|手机里的|手机里|海报上的|画像上的|来电|拨通|打给|发给|联系|拉黑|挂断|提到|说起|提及|弹出|秒弹|划开|听筒里传来|写着|印着|刻着|签着|署着)\s*$"
)
OFFSCREEN_AFTER_RE = re.compile(
    r"^\s*(?:的(?:照片|相框|画像|视频|监控|微信|短信|消息|来电|电话|语音|录音|签名|工牌|名片|头像|名字|资料|文件|合同|办公室|房间|门|车|快递|包裹|主页|回复|新居视频|牌位|书信)|"
    r"照片|名片|工牌|来电|头像|主页|微信|发来|刚发来|发消息|秒回|回复|转来|紧接着转来)"
)
OFFSCREEN_CLAUSE_RE = re.compile(
    r"手机弹出|手机屏|手机顶部|手机秒弹|手机连续亮屏|手机里|短视频|合拍视频|新居视频|微信语音|听筒里|发来消息|发消息|秒回的消息|主页|弹出[^，,。；;]{0,12}(?:微信|消息|回复|视频|主页)"
)
PROP_EMPTY_TOKENS = {"无", "暂无", "无特殊道具", "略", "空"}
CLOTHING_PART_WORDS = ["袖口", "领口", "衣角", "裙摆", "纽扣", "衣领", "鞋跟", "袖子"]
ABSTRACT_PROP_WORDS = ["气氛", "情绪", "记忆", "回忆", "关系", "真相", "秘密", "心意", "眼神", "沉默"]
LOOKALIKE_RE = re.compile(r"(?:像|神似|酷似|撞脸)[^，,。；;]{0,8}(?:明星|演员|歌手|网红|爱豆)|神似|酷似|撞脸")
IMP_VERB_PREFIX = "快看|快听|快瞧|你瞧|快喊|快叫"

ACTION_QUOTE_RE = re.compile(r"([“\"「『])([^”\"」』]{1,80})([”\"」』])")
ACTION_SPEECH_VERB_RE = re.compile(r"(?:说道|笑道|喊道|怒道|冷道|问道|喝道|低声道|喃喃道|叫道|吼道|骂道)\s*[：:]")
VISUAL_TEXT_BEFORE_RE = re.compile(
    r"(?:写着|写下|记下|签下|印着|贴着|挂着|刻着|标着|标注|批注|注明|弹出|显示|亮起|跳出|抬头|标题|字样|横幅|牌匾|招牌|公章|备注|红字|大字|黑字|封条|锦旗|纸条|屏幕|提示|署名|落款|盖着)\s*$"
)
SPOKEN_BEFORE_RE = re.compile(r"(?:说|喊|骂|问|叫|道|回|答|嘀咕|喃喃|吼|嚷|大喊|低喝|冷笑|怒斥|质问|哭喊)\s*[：:]?\s*$")
OUTER_QUOTE_PAIRS = [("“", "”"), ('"', '"'), ("「", "」"), ("『", "』")]

SHOT_SCALE_RANK = {"全景": 0, "远景": 0, "中景": 1, "近景": 2, "特写": 3}
SHOT_PREFIX_RE = re.compile(r"^(全景|远景|中景|近景|特写)\s*[：:]")
IMPACT_BRIDGE_RE = re.compile(r"(?:轰然|炸裂|爆炸|警报|骤响|巨响|猛然|骤然|瞬间|碎裂|拍碎|枪声|破门|炸开|冲进|拍案|摔碎|雷鸣)")
TIME_SPACE_RE = re.compile(r"(日|夜|黄昏|清晨|傍晚|午后)\s*/\s*(内|外)")
CONTINUOUS_SCENE_RE = re.compile(r"紧接上集|承接上集|接上集|紧接前场")

# Duration estimation defaults (dialogue + visual action shots, headers/outfit tags = 0s)
DEFAULT_SPEECH_RATE = 4.2     # pure spoken chars/sec (Mandarin vertical short-drama TTS)
DEFAULT_LINE_PAUSE = 0.45     # sec pause/turn-taking per spoken line
DEFAULT_SHOT_SEC = 2.5        # average sec per standalone △ visual action shot
DEFAULT_MIN_SEC = 60.0        # WeChat hard floor (>= 1 min per episode)
DEFAULT_TARGET_MIN_SEC = 70.0
DEFAULT_TARGET_MAX_SEC = 150.0
MAX_STAGE_TAG_LEN = 16

SPOKEN_PUNCT_RE = re.compile(r"[\s，,。！？!?、；;：:…—·\"'“”‘’（）()【】\[\]《》<>]+")


# ---------------------------------------------------------------- helpers
def is_valid_speaker_part(speaker_part: str) -> bool:
    """Check whether the prefix before '：' looks like a character speaker rather than narration."""
    sp = speaker_part.strip()
    if not sp or len(sp) > 60:
        return False
    if NON_SPEAKER_PREFIX_RE.match(sp):
        return False
    base = extract_base_speaker(sp)
    if not base or len(base) > 10:
        return False
    if re.search(r"[，,。！？!?；;、\s]", base):
        return False
    # Reject unbalanced parentheses in speaker part
    if sp.count("（") + sp.count("(") != sp.count("）") + sp.count(")"):
        return False
    return True


def normalize_speaker_brackets(speaker_part: str) -> str:
    """Normalize half-width/mismatched parentheses in speaker tags while preserving (OS)."""
    def _repl(m):
        inner = m.group(1).strip()
        if inner.upper() == "OS":
            return "(OS)"
        return f"（{inner}）"
    return re.sub(r"[（(]([^）)]+)[）)]", _repl, speaker_part)


def strip_outer_dialogue_quotes(line: str) -> str:
    """Strip outer quotation marks wrapping a standard dialogue line and normalize colon."""
    if line.startswith(("△", "本集", "场景", "人物", "场次", "第")):
        return line
    m = re.match(r"^([^：:\n]{1,60})[：:]\s*(.+)$", line)
    if not m:
        return line
    speaker, spoken = m.group(1).strip(), m.group(2).strip()
    if not is_valid_speaker_part(speaker):
        return line
    speaker = normalize_speaker_brackets(speaker)
    for left, right in OUTER_QUOTE_PAIRS:
        if len(spoken) >= 2 and spoken.startswith(left) and spoken.endswith(right):
            inner = spoken[1:-1].strip()
            if left not in inner and right not in inner:
                spoken = inner
                break
    return f"{speaker}：{spoken}"


# Only paired delimiters at word boundaries; preserve arithmetic and masked digits.
STAR_EMPHASIS = re.compile(r"(?<![\w*\\])(\*{1,2})(?![\s*])(.+?)(?<![\s*])\1(?![\w*])")


def clean_markdown(text: str) -> str:
    """Strip Markdown formatting, BOM/NBSP, outer dialogue quotes, and normalize punctuation."""
    text = text.lstrip("\ufeff").replace("\u00a0", " ")
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    cleaned_lines = []
    for line in lines:
        s = line.strip()
        s = re.sub(r"^#{1,6}\s*", "", s)
        s = re.sub(r"^>\s*", "", s)
        s = re.sub(r"^[-•·]\s+(?=(?:△|场次|场景|人物|本集|第\s*\d+\s*集))", "", s)
        s = STAR_EMPHASIS.sub(r"\2", s)
        s = re.sub(r"__(.+?)__", r"\1", s)
        s = re.sub(r"`(.+?)`", r"\1", s)
        s = re.sub(r"^(本集人物|本集核心道具|场景|人物)\s*[:：]\s*", r"\1：", s)
        s = re.sub(r"^(场次)\s*([0-9一二三四五六七八九十]+)\s*[:：]?$", r"\1\2", s)
        s = re.sub(r"^[▲▼▶▷]\s*", "△ ", s)
        s = re.sub(r"^△\s*", "△ ", s)
        s = strip_outer_dialogue_quotes(s)
        cleaned_lines.append(s)

    result = "\n".join(cleaned_lines)
    result = re.sub(r"\n{3,}", "\n\n", result).strip() + "\n"
    return result


def mask_safe_terms(text: str, extra_safe_terms: list) -> str:
    """Mask safe compound words, safe regexes, and registered asset names to avoid false pronoun alerts."""
    masked = text
    for reg in SAFE_COMPOUND_RES:
        masked = reg.sub(lambda m: "□" * len(m.group(0)), masked)
    for term in sorted(set(SAFE_COMPOUND_WORDS + extra_safe_terms), key=len, reverse=True):
        if term:
            masked = masked.replace(term, "□" * len(term))
    return masked


def split_top_level_roster(text: str) -> list:
    """Split character list by 、/,/， outside parentheses so '林婉（造型A，微湿）、顾沉（造型A）' parses cleanly."""
    items = []
    buf = []
    depth = 0
    for ch in text:
        if ch in "（(【[":
            depth += 1
            buf.append(ch)
        elif ch in "）)】]":
            depth = max(0, depth - 1)
            buf.append(ch)
        elif depth == 0 and ch in "、,，":
            token = "".join(buf).strip()
            if token:
                items.append(token)
            buf = []
        else:
            buf.append(ch)
    token = "".join(buf).strip()
    if token:
        items.append(token)
    return items


def parse_character_with_outfit(token: str) -> tuple:
    """Split '林婉（造型A-洗白棉裙，微湿）' into ('林婉', '造型A-洗白棉裙，微湿')."""
    m = re.match(r"^([^（(【\[]+?)\s*[（(]([^）)]+)[）)]$", token.strip())
    if m:
        return m.group(1).strip(), m.group(2).strip()
    return extract_base_speaker(token), ""


def outfit_core(outfit: str) -> str:
    """'造型A-洗白棉裙，微湿' -> '造型A-洗白棉裙' (state after the comma is allowed to vary)."""
    return re.split(r"[，,；;]", outfit, maxsplit=1)[0].strip()


def outfit_code(core: str) -> str:
    m = re.match(r"^(造型[A-Za-z0-9一二三四五六七八九十]+)", core)
    return m.group(1) if m else ""


def strip_outfit_code(core: str) -> str:
    return re.sub(r"^造型[A-Za-z0-9一二三四五六七八九十]+[-—·:：\s]*", "", core).strip()


def is_offscreen_mention(text: str, start: int, end: int) -> bool:
    """True when a character name in △ only appears on a screen/photo/phone/belonging, not physically on set."""
    before = text[max(0, start - 10):start]
    after = text[end:min(len(text), end + 10)]
    if OFFSCREEN_BEFORE_RE.search(before) or OFFSCREEN_AFTER_RE.search(after):
        return True
    c_start = max((text.rfind(sep, 0, start) for sep in "，,。；;：:"), default=-1) + 1
    c_ends = [pos for sep in "，,。；;" if (pos := text.find(sep, end)) != -1]
    c_end = min(c_ends) if c_ends else len(text)
    clause = text[c_start:c_end]
    m = OFFSCREEN_CLAUSE_RE.search(clause)
    if m and (start - c_start >= m.start() or text.startswith("特写")):
        return True
    return False


def count_spoken_chars(spoken: str) -> int:
    """Count actual spoken characters (excluding whitespace and punctuation) for TTS duration."""
    return len(SPOKEN_PUNCT_RE.sub("", spoken))


def extract_base_speaker(speaker_part: str) -> str:
    """Extract canonical character name from '林婉（冷笑）' or '林婉(OS)'."""
    return re.split(r"[（(【\[]", speaker_part, maxsplit=1)[0].strip()


def speaker_tags(speaker_part: str) -> list:
    return [t.strip() for t in re.findall(r"[（(]([^）)]+)[）)]", speaker_part)]


def normalize_scene_name(scene_line: str) -> str:
    """'场景：日/内 和顺社区药店（紧接上集）' -> '和顺社区药店'."""
    body = scene_line.split("：", 1)[1] if "：" in scene_line else scene_line
    body = TIME_SPACE_RE.sub("", body, count=1)
    body = re.sub(r"[（(][^）)]*[）)]", "", body)
    return body.strip(" 　-—·")


def find_names(text: str, names: list) -> list:
    """Return non-overlapping (start, end, name) spans, preferring longer names."""
    spans = []
    taken = [False] * len(text)
    for name in sorted(set(n for n in names if n), key=len, reverse=True):
        start = 0
        while True:
            idx = text.find(name, start)
            if idx < 0:
                break
            end = idx + len(name)
            if not any(taken[idx:end]):
                spans.append((idx, end, name))
                for i in range(idx, end):
                    taken[i] = True
            start = idx + 1
    return sorted(spans)


def similar(a: str, b: str, ratio: float) -> bool:
    if a == b:
        return False
    if len(a) >= 2 and len(b) >= 2 and (a in b or b in a):
        return True
    return SequenceMatcher(None, a, b).ratio() >= ratio


def classify_action_quotes(body: str) -> tuple[bool, bool]:
    """Return (has_embedded_dialogue_error, has_visual_text_quote_warn)."""
    if ACTION_SPEECH_VERB_RE.search(body):
        return True, False
    has_err = False
    has_warn = False
    for m in ACTION_QUOTE_RE.finditer(body):
        inner = m.group(2).strip()
        before = body[max(0, m.start() - 12):m.start()]
        if SPOKEN_BEFORE_RE.search(before):
            has_err = True
        elif VISUAL_TEXT_BEFORE_RE.search(before) and len(inner) <= 32:
            has_warn = True
        elif len(inner) <= 6 and not re.search(r"[！？!?，,]", inner) and not any(p in inner for p in ("你", "我", "咱")):
            # Short label/sign inside △
            has_warn = True
        else:
            has_err = True
    return has_err, has_warn


# ---------------------------------------------------------------- linters
def lint_scene_shots(scene_label: str, scene_shots: list, ep_issues: list, ep_warnings: list):
    """Check shot-scale transitions within a single scene."""
    if not scene_shots:
        return

    labeled = [(ln, sc, txt) for ln, sc, txt in scene_shots if sc is not None]
    if len(labeled) >= 2:
        first_two_ranks = [SHOT_SCALE_RANK[sc] for _, sc, _ in labeled[:2]]
        if all(r >= 2 for r in first_two_ranks):
            ep_warnings.append(
                f"{scene_label} 前两镜均为近景/特写（第{labeled[0][0]}行、第{labeled[1][0]}行），"
                "建议补充全景或中景先立空间。"
            )

    for idx in range(1, len(scene_shots)):
        prev_ln, prev_sc, prev_txt = scene_shots[idx - 1]
        curr_ln, curr_sc, curr_txt = scene_shots[idx]
        if prev_sc is None or curr_sc is None:
            continue
        if prev_sc == "特写" and curr_sc == "特写":
            ep_issues.append(
                f"第{prev_ln}行->第{curr_ln}行 出现连续特写（{scene_label}），"
                "建议中间插入近景或中景重新锚定空间关系。"
            )
        elif abs(SHOT_SCALE_RANK[curr_sc] - SHOT_SCALE_RANK[prev_sc]) >= 3:
            if not (IMPACT_BRIDGE_RE.search(prev_txt) or IMPACT_BRIDGE_RE.search(curr_txt)):
                ep_warnings.append(
                    f"第{prev_ln}行->第{curr_ln}行 出现跨级硬跳（{prev_sc}->{curr_sc}，{scene_label}），"
                    "且无强动作/声效桥接，建议补中景或近景过渡。"
                )


def lint_dialogue(line_no: int, s: str, speaker_part: str, spoken: str, name_terms: list,
                  char_names: list, ep_warnings: list):
    """Natural-dialogue and TTS-ambiguity checks for one dialogue line (§7)."""
    hit_cliche = None
    for phrase in AI_CLICHE_PHRASES:
        if phrase in spoken:
            hit_cliche = phrase
            break
    if not hit_cliche:
        for creg, label in AI_CLICHE_REGEXES:
            if creg.search(spoken):
                hit_cliche = label
                break
    if hit_cliche:
        ep_warnings.append(f"第{line_no}行 台词含AI腔/霸总腔「{hit_cliche}」，建议换成符合人物身份的具体说法：{s}")
    written = [w for w in WRITTEN_WORDS if w in spoken]
    if written:
        ep_warnings.append(f"第{line_no}行 台词含书面腔（{'、'.join(written)}），口语里很少这么说：{s}")
    for pattern, label in FUNCTIONAL_TONE_PATTERNS:
        if pattern.search(spoken):
            ep_warnings.append(f"第{line_no}行 台词疑似{label}：{s}")
    if char_names:
        rel_re = re.compile(rf"(?:{RELATION_PREFIX})(?:{'|'.join(map(re.escape, char_names))})")
        m = rel_re.search(spoken)
        if m:
            ep_warnings.append(
                f"第{line_no}行 台词疑似「报设定腔」（关系称谓+全名：{m.group(0)}），"
                f"亲友之间不会这样介绍人，改用真实称呼：{s}"
            )
    acronyms = [a for a in ACRONYM_RE.findall(spoken) if a not in ACRONYM_ALLOW]
    if acronyms:
        ep_warnings.append(f"第{line_no}行 台词含英文缩写（{'、'.join(acronyms)}），配音易读错，建议改中文口语：{s}")
    spans = find_names(spoken, name_terms)
    for (s1, e1, n1), (s2, e2, n2) in zip(spans, spans[1:]):
        if e1 == s2:
            ep_warnings.append(
                f"第{line_no}行 台词里两个专名紧挨（{n1}{n2}），配音连读易歧义，建议加「的」或逗号：{s}"
            )
    if char_names:
        imp_re = re.compile(rf"(?:{IMP_VERB_PREFIX})(?:{'|'.join(map(re.escape, char_names))})")
        m_imp = imp_re.search(spoken)
        if m_imp:
            ep_warnings.append(
                f"第{line_no}行 台词「{m_imp.group(0)}」动词紧贴人名，配音连读易歧义，建议加逗号或调整词序：{s}"
            )


def lint_compliance(ep_lines: list, ep_warnings: list) -> int:
    """Collect compliance-sensitive & visual-asset avoidance hits per episode (§10/§11). Returns hit count."""
    hits = defaultdict(list)
    visual_hits = defaultdict(list)
    for line_no, raw in ep_lines:
        s = raw.strip()
        if not s:
            continue
        for cat, words in COMPLIANCE_PATTERNS.items():
            for w in words:
                if w in s:
                    hits[cat].append(f"{w}@{line_no}")
        if any(c in s for c in CHILD_WORDS) and any(a in s for a in ADULT_TROPE_WORDS):
            hits["儿童成人化/工具化"].append(f"第{line_no}行")

        is_action_or_prop = s.startswith(("△", "本集核心道具："))
        is_visual_line = is_action_or_prop or s.startswith("人物：")
        if is_action_or_prop:
            for w in RMB_VISUAL_WORDS:
                if w in s:
                    visual_hits["人民币画面"].append(f"{w}@{line_no}")
            for w in SMOKE_DRINK_WORDS:
                if w in s:
                    visual_hits["烟酒特写"].append(f"{w}@{line_no}")
            for w in APP_BRAND_WORDS:
                if w in s:
                    visual_hits["商业平台UI"].append(f"{w}@{line_no}")
        if is_visual_line:
            for w in UNIFORM_VISUAL_WORDS:
                if w in s:
                    visual_hits["军警制式服饰"].append(f"{w}@{line_no}")
            for w in BRAND_LOGO_WORDS:
                if w in s:
                    visual_hits["商业品牌"].append(f"{w}@{line_no}")
            for m in BRAND_LOGO_ASCII_RE.finditer(s):
                visual_hits["商业品牌"].append(f"{m.group(0)}@{line_no}")
        for preg, plabel in PRIVACY_ID_REGEXES:
            for m in preg.finditer(s):
                visual_hits["隐私与号牌"].append(f"{plabel}({m.group(0)})@{line_no}")

    total_hits = 0
    for cat, items in hits.items():
        total_hits += len(items)
        ep_warnings.append(
            f"[合规提示-{cat}] 命中：{'、'.join(items[:8])}。词本身不一定违规，"
            "请对照§10/§11判断是否写成了羡慕效仿的爽点，必要时按平替清单改写。"
        )
    for cat, items in visual_hits.items():
        dedup = list(dict.fromkeys(items))
        total_hits += len(dedup)
        ep_warnings.append(
            f"[合规提示-{cat}] 命中：{'、'.join(dedup[:8])}。{VISUAL_AVOID_HINTS[cat]}"
        )
    return total_hits


# ---------------------------------------------------------------- main validation
def validate_script(
    text: str,
    bible: dict = None,
    speech_rate: float = DEFAULT_SPEECH_RATE,
    line_pause: float = DEFAULT_LINE_PAUSE,
    shot_sec: float = DEFAULT_SHOT_SEC,
    min_sec: float = DEFAULT_MIN_SEC,
    target_min_sec: float = DEFAULT_TARGET_MIN_SEC,
    target_max_sec: float = DEFAULT_TARGET_MAX_SEC,
    strict_assets: bool = False,
    checkpoint: dict = None,
) -> tuple:
    """Validate cleaned script against Juchuang formatting, pacing, dialogue, compliance, and asset-lock rules."""
    episodes = split_episodes(text)
    report = {
        "episode_count": len(episodes),
        "passed": True,
        "global_issues": [],
        "global_warnings": [],
        "episodes": [],
        "scene_registry": {},
        "outfit_registry": {},
        "summary": {},
    }

    if not episodes:
        report["passed"] = False
        report["global_issues"].append("未检测到标准集数标题（例如：第1集）。")
        return report, episodes

    for i, line in enumerate(text.lstrip("\ufeff").splitlines(), 1):
        if i >= episodes[0]["start_line"]:
            break
        if line.strip():
            report["passed"] = False
            report["global_issues"].append(
                f"第{i}行：首个集号前有非空内容，请将书名、备注或说明移出剧本后重新核对。"
            )
            break

    seen_ep_nums = set()
    prev_ep_num = None
    for ep in episodes:
        num = ep["ep_num"]
        if num <= 0:
            report["passed"] = False
            report["global_issues"].append(f"第{ep['start_line']}行集号无效，请使用正整数：{ep['header'][:60]}")
        if num in seen_ep_nums:
            report["passed"] = False
            report["global_issues"].append(f"检测到重复集号：第{num}集（分集导出会发生覆盖，请修正集号）。")
        else:
            seen_ep_nums.add(num)
        if prev_ep_num is not None and num > prev_ep_num + 1:
            report["global_warnings"].append(f"检测到集号跳号：第{prev_ep_num}集 -> 第{num}集，请确认是否漏集。")
        prev_ep_num = num

    bible = bible or {}
    bible_chars = set(bible.get("characters", {}).keys())
    bible_props = set(bible.get("props", {}).keys())
    bible_locs = set(bible.get("locations", {}).keys())
    bible_orgs = set(bible.get("organizations", {}).keys())
    safe_asset_terms = list(bible_chars | bible_props)

    # Bible-level checks (§9.5 & §11.2)
    char_descs = {k: (v if isinstance(v, str) else json.dumps(v, ensure_ascii=False))
                  for k, v in bible.get("characters", {}).items()}
    for name, desc in char_descs.items():
        if LOOKALIKE_RE.search(desc):
            report["global_warnings"].append(f"asset_bible 人物「{name}」描述含「像/神似某人」，有盗脸风险，请改为原创特征：{desc}")
        uni_hits = [w for w in UNIFORM_VISUAL_WORDS if w in desc]
        if uni_hits:
            report["global_warnings"].append(
                f"asset_bible 人物「{name}」描述含军警制式词（{'、'.join(uni_hits)}），{VISUAL_AVOID_HINTS['军警制式服饰']}"
            )
        idiom_hits = [w for w in VISUAL_IDIOMS if w in desc]
        if idiom_hits:
            report["global_warnings"].append(
                f"asset_bible 人物「{name}」视觉描述含成语（{'、'.join(idiom_hits)}），建议改成具体外形与动作白话（见§8.2）。"
            )
    for pname, pdesc in bible.get("props", {}).items():
        ptext = f"{pname} {pdesc if isinstance(pdesc, str) else json.dumps(pdesc, ensure_ascii=False)}"
        rmb_hits = [w for w in RMB_VISUAL_WORDS if w in ptext]
        if rmb_hits:
            report["global_warnings"].append(
                f"asset_bible 道具「{pname}」含人民币画面词（{'、'.join(rmb_hits)}），{VISUAL_AVOID_HINTS['人民币画面']}"
            )
        uni_hits = [w for w in UNIFORM_VISUAL_WORDS if w in ptext]
        if uni_hits:
            report["global_warnings"].append(
                f"asset_bible 道具「{pname}」含军警制式词（{'、'.join(uni_hits)}），{VISUAL_AVOID_HINTS['军警制式服饰']}"
            )
        brand_hits = [w for w in BRAND_LOGO_WORDS if w in ptext] + BRAND_LOGO_ASCII_RE.findall(ptext)
        if brand_hits:
            report["global_warnings"].append(
                f"asset_bible 道具「{pname}」含商业品牌词（{'、'.join(dict.fromkeys(brand_hits))}），{VISUAL_AVOID_HINTS['商业品牌']}"
            )
    names_list = list(char_descs)
    for i, a in enumerate(names_list):
        for b in names_list[i + 1:]:
            da, db = char_descs[a], char_descs[b]
            if len(da) >= 8 and len(db) >= 8 and SequenceMatcher(None, da, db).ratio() >= 0.85:
                report["global_warnings"].append(
                    f"asset_bible 人物「{a}」与「{b}」外形描述高度相似，易出现多人同脸，请各补≥2个可区分脸部特征。"
                )

    outfit_registry = defaultdict(lambda: defaultdict(set))   # char -> core -> {ep}
    scene_registry = defaultdict(set)                         # scene name -> {ep}
    all_props_set = set()
    three_scene_eps = 0
    total_compliance_hits = 0
    checkpoint = checkpoint or {}
    active = checkpoint.get("active_outfits", {})
    # Older checkpoints only recorded each actor's latest appearance.
    prev_ep_last_outfits = {
        name: outfit_core(value)
        for name, value in checkpoint.get("tail_outfits", active).items()
    }
    catalog = checkpoint.get("outfit_catalog", {})

    for ep in episodes:
        ep_issues = []
        ep_warnings = []
        content_chars = 0
        spoken_chars = 0
        dialogue_lines = 0
        spoken_sec = 0.0
        action_beats = 0
        scene_count = 0
        os_count = 0
        prev_was_action = False
        has_characters = False
        has_props_line = False
        declared_props = []
        declared_ep_chars = set()
        used_ep_chars = set()
        ep_unregistered_chars = set()
        ep_scene_names = []
        emotion_tags = Counter()

        current_scene_label = f"{ep['header']}"
        current_scene_shots = []
        current_scene_continuous = False
        scene_chars = None
        scene_outfits = {}
        ep_last_scene_outfits = {}
        in_scene = False
        ep_body_parts = []

        # Pre-scan roster so scene-level checks know this episode's names
        for _, raw in ep["lines"]:
            st = raw.strip()
            if st.startswith("本集人物："):
                for item in split_top_level_roster(st.split("：", 1)[1]):
                    base, _ = parse_character_with_outfit(item)
                    if base:
                        declared_ep_chars.add(base)
        known_chars = sorted((bible_chars | declared_ep_chars) - SPECIAL_SPEAKERS, key=len, reverse=True)
        name_terms = list(set(known_chars) | bible_locs | bible_orgs)

        def close_scene():
            nonlocal current_scene_shots, ep_last_scene_outfits
            if current_scene_shots:
                lint_scene_shots(current_scene_label, current_scene_shots, ep_issues, ep_warnings)
            if in_scene and scene_chars is None:
                msg = f"{current_scene_label} 缺少「人物：」行，剧创无法锁定本场人物与造型。"
                if strict_assets:
                    ep_issues.append(msg)
                else:
                    ep_warnings.append(msg)
            if scene_outfits:
                ep_last_scene_outfits = dict(scene_outfits)
            current_scene_shots = []

        for line_no, raw in ep["lines"]:
            s = raw.strip()
            if not s:
                continue
            content_chars += len(re.sub(r"\s+", "", s))

            if line_no == ep["start_line"]:
                continue
            elif s.startswith("本集人物："):
                has_characters = True
                for item in split_top_level_roster(s.split("：", 1)[1]):
                    base_name, outfit = parse_character_with_outfit(item)
                    if not base_name:
                        continue
                    if outfit:
                        ep_warnings.append(f"第{line_no}行 「本集人物：」应只写干净全名，造型请写到各场次「人物：」：{item}")
                    if bible_chars and base_name not in bible_chars:
                        ep_unregistered_chars.add(base_name)
            elif s.startswith("本集核心道具："):
                has_props_line = True
                raw_props = [extract_base_speaker(p) for p in split_top_level_roster(s.split("：", 1)[1])]
                declared_props = [p for p in raw_props if p and p not in PROP_EMPTY_TOKENS]
                all_props_set.update(declared_props)
            elif re.match(r"^场次\s*[0-9一二三四五六七八九十]+", s):
                close_scene()
                scene_count += 1
                in_scene = True
                scene_chars = None
                scene_outfits = {}
                current_scene_continuous = False
                current_scene_label = f"{ep['header']}-{s}"
                prev_was_action = False
            elif s.startswith("场景："):
                ep_body_parts.append(s)
                if not TIME_SPACE_RE.search(s):
                    ep_warnings.append(f"第{line_no}行 场景头缺少标准时空标记（如 日/内）：{s}")
                if scene_count == 1 and CONTINUOUS_SCENE_RE.search(s):
                    current_scene_continuous = True
                scene_name = normalize_scene_name(s)
                if scene_name:
                    ep_scene_names.append(scene_name)
                    scene_registry[scene_name].add(ep["ep_num"])
            elif s.startswith("人物："):
                scene_chars = set()
                scene_outfits = {}
                missing_outfit = []
                for item in split_top_level_roster(s.split("：", 1)[1]):
                    base_name, outfit = parse_character_with_outfit(item)
                    if not base_name:
                        continue
                    if base_name not in SPECIAL_SPEAKERS:
                        scene_chars.add(base_name)
                        used_ep_chars.add(base_name)
                        core = outfit_core(outfit)
                        if core:
                            outfit_registry[base_name][core].add(ep["ep_num"])
                            scene_outfits[base_name] = core
                        else:
                            missing_outfit.append(base_name)
                    if bible_chars and base_name not in bible_chars and base_name not in SPECIAL_SPEAKERS:
                        ep_unregistered_chars.add(base_name)
                if missing_outfit:
                    issues = ep_issues if strict_assets else ep_warnings
                    issues.append(
                        f"第{line_no}行 {current_scene_label} 人物未标注当前服装造型（{'、'.join(missing_outfit)}），"
                        "跨集连续剧情易自动换衣，建议写为 角色名（造型A-具体服装）。"
                    )
                # Cross-episode outfit continuity check on Scene 1 marked 紧接上集
                if current_scene_continuous and prev_ep_last_outfits:
                    for ch, curr_core in scene_outfits.items():
                        prev_core = prev_ep_last_outfits.get(ch)
                        if prev_core and prev_core != curr_core:
                            msg = (
                                f"第{line_no}行 [连戏穿帮] {current_scene_label} 标注紧接上集，但「{ch}」造型由上集尾场「{prev_core}」"
                                f"突变为「{curr_core}」，请统一服装或去掉紧接标记。"
                            )
                            if strict_assets:
                                ep_issues.append(msg)
                            else:
                                ep_warnings.append(msg)
            elif s.startswith("△"):
                action_beats += 1
                prev_was_action = True
                body = s[1:].strip()
                ep_body_parts.append(body)
                m_shot = SHOT_PREFIX_RE.match(body)
                shot_scale = m_shot.group(1) if m_shot else None
                current_scene_shots.append((line_no, shot_scale, body))

                for word in PSYCHOLOGICAL_WORDS:
                    if word in s:
                        ep_issues.append(f"第{line_no}行 动作行含不可视化心理词「{word}」：{s}")
                has_q_err, has_q_warn = classify_action_quotes(body)
                if has_q_err:
                    ep_issues.append(
                        f"第{line_no}行 动作行夹带人物对白，请拆成独立对白行（避免火山剧创丢失配音与口型）：{s}"
                    )
                elif has_q_warn:
                    ep_warnings.append(
                        f"第{line_no}行 动作行用引号标注画面文字，建议去掉引号直接写文字内容，防止剧创误判为对白：{s}"
                    )
                if len(body) > 45:
                    ep_warnings.append(f"第{line_no}行 动作描写偏长（{len(body)}字，建议<=40字；过长可拆成两条短△）：{s}")
                idiom_hits = [w for w in VISUAL_IDIOMS if w in body]
                if idiom_hits:
                    ep_warnings.append(
                        f"第{line_no}行 动作描写含成语（{'、'.join(idiom_hits)}），剧创拆镜生成提示词时易失真，"
                        f"建议改成「部位+具体动作+朝向」自然白话（见§8.2）：{s}"
                    )
                masked_body = mask_safe_terms(body, safe_asset_terms + list(declared_ep_chars))
                found_pronouns = [p for p in AMBIGUOUS_PRONOUNS if p in masked_body]
                if found_pronouns:
                    ep_warnings.append(
                        f"第{line_no}行 动作行含模糊指代（{'、'.join(found_pronouns)}），建议改为角色全名：{s}"
                    )
                if in_scene:
                    m_chg = OUTFIT_CHANGE_RE.search(body)
                    if m_chg:
                        is_opening_state = len(current_scene_shots) == 1 and body[m_chg.end():m_chg.end() + 1] == "的"
                        if not is_opening_state:
                            ep_warnings.append(
                                f"第{line_no}行 {current_scene_label} 疑似场内换装，换装后请单开新场次并更新「人物：」造型：{s}"
                            )
                if in_scene and scene_chars is not None:
                    seen = {
                        n for s_idx, e_idx, n in find_names(body, known_chars)
                        if not is_offscreen_mention(body, s_idx, e_idx)
                    }
                    missing = sorted(seen - scene_chars)
                    if missing:
                        ep_warnings.append(
                            f"第{line_no}行 {current_scene_label} △中出镜角色未写入本场「人物：」"
                            f"（{'、'.join(missing)}），剧创会漏锁人设与服装：{s}"
                        )
            else:
                dlg_match = re.match(r"^([^：:\n]{1,60})[：:](.+)$", s)
                if dlg_match and not s.startswith(("本集", "场景", "人物", "场次")) and is_valid_speaker_part(dlg_match.group(1)):
                    speaker_part = dlg_match.group(1)
                    spoken = dlg_match.group(2).strip()
                    ep_body_parts.append(spoken)
                    pure_len = count_spoken_chars(spoken)
                    spoken_chars += pure_len
                    is_os_line = ("OS" in speaker_part.upper() or "画外音" in speaker_part)
                    line_sec = (pure_len / speech_rate) + line_pause
                    if is_os_line:
                        spoken_sec += max(0.0, line_sec - shot_sec) if prev_was_action else line_sec
                    else:
                        dialogue_lines += 1
                        spoken_sec += line_sec
                    prev_was_action = False
                    base_speaker = extract_base_speaker(speaker_part)
                    offscreen = bool(OFFSCREEN_SPEAKER_RE.search(speaker_part))
                    if base_speaker and base_speaker not in SPECIAL_SPEAKERS:
                        used_ep_chars.add(base_speaker)
                        if bible_chars and base_speaker not in bible_chars:
                            ep_unregistered_chars.add(base_speaker)
                        if in_scene and scene_chars is not None and not offscreen and base_speaker not in scene_chars:
                            ep_warnings.append(
                                f"第{line_no}行 {current_scene_label} 说话角色「{base_speaker}」未写入本场「人物：」"
                                "（若在画外请标注 角色名（OS））。"
                            )
                    for tag in speaker_tags(speaker_part):
                        if not OFFSCREEN_SPEAKER_RE.search(tag):
                            if len(tag) > MAX_STAGE_TAG_LEN:
                                ep_issues.append(
                                    f"第{line_no}行 表演括号过长（{len(tag)}字，上限{MAX_STAGE_TAG_LEN}字），"
                                    f"剧创易误判说话人或丢失配音，请将长动作拆为独立△行：{s}"
                                )
                            emotion_tags[tag] += 1
                            tag_idioms = [w for w in VISUAL_IDIOMS if w in tag]
                            if tag_idioms:
                                ep_warnings.append(
                                    f"第{line_no}行 表演括号含成语（{'、'.join(tag_idioms)}），建议改成具体小动作"
                                    f"（如手指敲桌、眼往旁躲、声音发紧，见§8.2）：{s}"
                                )
                    if is_os_line:
                        os_count += 1
                        if len(spoken) > 34:
                            ep_warnings.append(f"第{line_no}行 OS画外音偏长（{len(spoken)}字，建议<=34字）：{s}")
                    elif len(spoken) > 28:
                        ep_warnings.append(
                            f"第{line_no}行 单句台词偏长（{len(spoken)}字，建议8-22字、上限28字；"
                            f"顺着真人气口自然拆成两句，切勿砍成电报短句或硬省「的」和逗号）：{s}"
                        )
                    lint_dialogue(line_no, s, speaker_part, spoken, name_terms, known_chars, ep_warnings)
                else:
                    ep_issues.append(f"第{line_no}行 发现无△且非对白的孤立旁白行，请补全△动作标记或改为对白：{s}")

        close_scene()
        prev_ep_last_outfits = ep_last_scene_outfits

        # Episode-level checks
        if not has_characters:
            ep_issues.append(f"{ep['header']} 缺少「本集人物：」清单。")
        else:
            missing_from_roster = sorted(used_ep_chars - declared_ep_chars)
            if missing_from_roster:
                ep_issues.append(
                    f"{ep['header']} 以下角色在场次或对白中出场，但漏列在「本集人物：」清单中："
                    f"{'、'.join(missing_from_roster)}"
                )
        if not has_props_line:
            ep_warnings.append(f"{ep['header']} 缺少「本集核心道具：」清单。")
        elif declared_props:
            body_text = "\n".join(ep_body_parts)
            for prop in declared_props:
                if not prop:
                    continue
                if any(w in prop for w in CLOTHING_PART_WORDS):
                    ep_warnings.append(f"{ep['header']} 核心道具「{prop}」是衣物局部，应归入造型而非道具。")
                elif any(w in prop for w in ABSTRACT_PROP_WORDS):
                    ep_warnings.append(f"{ep['header']} 核心道具「{prop}」不是实物，请删除或换成具体物件。")
                if prop not in body_text:
                    ep_warnings.append(
                        f"{ep['header']} 核心道具「{prop}」在正文中未以同名出现，请统一叫法（逐字一致）或删掉多余道具。"
                    )
                if bible_props and prop not in bible_props:
                    ep_warnings.append(f"{ep['header']} 核心道具「{prop}」未在 asset_bible.json 登记。")
        if scene_count == 0:
            ep_issues.append(f"{ep['header']} 未检测到标准场次标记（例如：场次1）。")
        elif scene_count > 3:
            ep_warnings.append(f"{ep['header']} 场次数量为 {scene_count} 个（上限3个，建议1～2个；同空间连续戏勿拆场）。")
        if scene_count >= 3:
            three_scene_eps += 1
        if len(ep_scene_names) != len(set(ep_scene_names)):
            dup = [n for n, c in Counter(ep_scene_names).items() if c > 1]
            ep_warnings.append(f"{ep['header']} 同一场景被拆成多个场次（{'、'.join(dup)}），如为连续戏请合并为一场。")
        action_sec = action_beats * shot_sec
        estimated_sec = round(spoken_sec + action_sec, 1)
        spoken_sec_r = round(spoken_sec, 1)
        action_sec_r = round(action_sec, 1)

        if estimated_sec < min_sec:
            ep_issues.append(
                f"{ep['header']} 预估时长仅 {estimated_sec}s（台词 {spoken_sec_r}s + 画面 {action_sec_r}s），"
                f"低于 {int(min_sec)}s 硬底线（微信单集<1分钟无法提审），请补充有效对白或△画面动作至 {int(target_min_sec)}-{int(target_max_sec)}s。"
            )
        elif estimated_sec < target_min_sec or estimated_sec > target_max_sec:
            ep_warnings.append(
                f"{ep['header']} 预估时长为 {estimated_sec}s（台词 {spoken_sec_r}s + 画面 {action_sec_r}s），"
                f"偏离 {int(target_min_sec)}-{int(target_max_sec)}s 目标区间（不按总字数计，仅按对白+△镜头估算）。"
            )
        if spoken_chars > 450:
            ep_warnings.append(
                f"{ep['header']} 纯台词达 {spoken_chars} 字（约 {spoken_sec_r}s，建议控制在 200-420 字以防站桩超长）。"
            )
        if action_beats < 7:
            ep_warnings.append(
                f"{ep['header']} 仅含 {action_beats} 条△镜头动作（约 {action_sec_r}s，70-150秒单集建议 >= 8 条以保证画面推进感）。"
            )
        if os_count > 4:
            ep_warnings.append(f"{ep['header']} 包含 {os_count} 句 OS/画外音（建议每集 <= 4 句）。")
        cliche_total = sum(c for t, c in emotion_tags.items() if any(k in t for k in CLICHE_EMOTION_TAGS))
        repeated = [f"{t}×{c}" for t, c in emotion_tags.items() if c >= 3]
        if cliche_total > 2 or repeated:
            detail = "、".join(repeated) if repeated else f"套话类情绪括号共{cliche_total}次"
            ep_warnings.append(
                f"{ep['header']} 情绪括号重复/套话（{detail}），建议改成具体表演提示（手指敲桌、不看对方）或直接省略。"
            )
        if ep_unregistered_chars:
            ep_warnings.append(
                f"{ep['header']} 出现未在 asset_bible.json 登记的角色名（请确认是否为错别字或新角色）："
                f"{'、'.join(sorted(ep_unregistered_chars))}"
            )
        total_compliance_hits += lint_compliance(ep["lines"], ep_warnings)

        if ep_issues:
            report["passed"] = False

        report["episodes"].append({
            "header": ep["header"],
            "ep_num": ep["ep_num"],
            "estimated_sec": estimated_sec,
            "spoken_sec": spoken_sec_r,
            "action_sec": action_sec_r,
            "char_count": content_chars,
            "spoken_chars": spoken_chars,
            "dialogue_lines": dialogue_lines,
            "action_beats": action_beats,
            "scene_count": scene_count,
            "os_count": os_count,
            "characters": sorted(declared_ep_chars),
            "scenes": ep_scene_names,
            "props": declared_props,
            "errors": ep_issues,
            "warnings": ep_warnings,
        })

    # ---------------- cross-episode checks
    if len(episodes) >= 5 and three_scene_eps / len(episodes) > 0.3:
        report["global_warnings"].append(
            f"{three_scene_eps}/{len(episodes)} 集使用了≥3个场次（建议70%～80%的集保持1～2场，仅大跨度转场用3场）。"
        )

    outfit_conflicts = 0
    for char, cores in outfit_registry.items():
        by_code = defaultdict(set)
        for core in cores:
            code = outfit_code(core)
            if code:
                by_code[code].add(core)
                previous = catalog.get(char, {}).get(code)
                latest = outfit_core(active.get(char, ""))
                if previous:
                    by_code[code].add(previous)
                if outfit_code(latest) == code:
                    by_code[code].add(latest)
        for code, variants in by_code.items():
            if len(variants) > 1:
                outfit_conflicts += 1
                desc = "；".join(
                    f"{v}（第{','.join(map(str, sorted(cores[v])))}集）" if v in cores
                    else f"{v}（先前批次）" for v in sorted(variants)
                )
                msg = (
                    f"[资产冲突] 角色「{char}」的 {code} 出现多种写法：{desc}。"
                    "造型名须全剧逐字唯一，否则剧创会拆成多套服装资产。"
                )
                if strict_assets:
                    report["passed"] = False
                    report["global_issues"].append(msg)
                else:
                    report["global_warnings"].append(msg)
        core_list = sorted(cores)
        for i, a in enumerate(core_list):
            for b in core_list[i + 1:]:
                if outfit_code(a) and outfit_code(a) == outfit_code(b):
                    continue
                da, db = strip_outfit_code(a), strip_outfit_code(b)
                if similar(a, b, 0.75) or (da and db and (da == db or similar(da, db, 0.8))):
                    report["global_warnings"].append(
                        f"角色「{char}」的造型「{a}」与「{b}」写法相近，请确认是否同一套衣服（是则统一为一种写法）。"
                    )

    scene_names = sorted(scene_registry)
    reported_pairs = set()
    similar_scene_count = 0
    for i, a in enumerate(scene_names):
        for b in scene_names[i + 1:]:
            if similar(a, b, 0.7) and (a, b) not in reported_pairs:
                reported_pairs.add((a, b))
                similar_scene_count += 1
                report["global_warnings"].append(
                    f"相似场景名：「{a}」（第{','.join(map(str, sorted(scene_registry[a])))}集）与"
                    f"「{b}」（第{','.join(map(str, sorted(scene_registry[b])))}集），"
                    "若为同一物理空间请归一为一个场景名，减少剧创重复建场景资产。"
                )

    durations = [ep["estimated_sec"] for ep in report["episodes"]]
    scene_dist = Counter("3+" if ep["scene_count"] >= 3 else str(ep["scene_count"]) for ep in report["episodes"])
    total_outfits = sum(len(cores) for cores in outfit_registry.values())
    all_chars = {c for ep in report["episodes"] for c in ep["characters"]} | set(outfit_registry.keys())
    total_ep_errors = sum(len(ep["errors"]) for ep in report["episodes"]) + len(report["global_issues"])
    total_ep_warnings = sum(len(ep["warnings"]) for ep in report["episodes"]) + len(report["global_warnings"])

    report["scene_registry"] = {k: sorted(v) for k, v in scene_registry.items()}
    report["outfit_registry"] = {c: {k: sorted(v) for k, v in cores.items()} for c, cores in outfit_registry.items()}
    report["summary"] = {
        "episode_count": len(episodes),
        "total_errors": total_ep_errors,
        "total_warnings": total_ep_warnings,
        "unique_characters": len(all_chars),
        "unique_outfits": total_outfits,
        "unique_scenes": len(scene_registry),
        "unique_props": len(all_props_set),
        "outfit_conflicts": outfit_conflicts,
        "similar_scene_pairs": similar_scene_count,
        "compliance_hits": total_compliance_hits,
        "total_estimated_sec": round(sum(durations), 1),
        "avg_sec": round(sum(durations) / len(durations), 1) if durations else 0.0,
        "min_sec": min(durations) if durations else 0.0,
        "max_sec": max(durations) if durations else 0.0,
        "eps_under_60": sum(1 for d in durations if d < min_sec),
        "eps_under_70": sum(1 for d in durations if d < target_min_sec),
        "eps_over_150": sum(1 for d in durations if d > target_max_sec),
        "scene_dist": dict(scene_dist),
    }
    return report, episodes


# ---------------------------------------------------------------- outputs
def build_tail_state(episodes: list, previous: dict, project_lock=None, tail_lines: int = 6) -> str:
    """Prepare the checkpoint before publishing either file."""
    last_ep = episodes[-1]
    non_empty = [line.strip() for _, line in last_ep["lines"] if line.strip()]
    tail = "\n".join(non_empty[-tail_lines:])
    state = dict(previous)
    state["last_episode_number"] = last_ep["ep_num"]
    if project_lock:
        state["project_lock"] = project_lock
    state["last_episode_tail"] = f"（{last_ep['header']}末尾）\n{tail}"

    active_outfits = dict(state.get("active_outfits", {}))
    catalog = {name: dict(items) for name, items in state.get("outfit_catalog", {}).items()}
    # Preserve earlier codes even when an actor changes clothes between batches.
    def remember(name, outfit):
        core = outfit_core(outfit)
        code = outfit_code(core)
        if code:
            catalog.setdefault(name, {}).setdefault(code, core)

    for name, outfit in active_outfits.items():
        remember(name, outfit)
    tail_outfits = {}
    for episode in episodes:
        for _, line in episode["lines"]:
            line = line.strip()
            if line.startswith("场次"):
                tail_outfits = {}
            if line.startswith("人物："):
                for item in split_top_level_roster(line.split("：", 1)[1]):
                    base_name, outfit = parse_character_with_outfit(item)
                    if base_name and outfit and base_name not in SPECIAL_SPEAKERS:
                        active_outfits[base_name] = outfit
                        tail_outfits[base_name] = outfit_core(outfit)
                        remember(base_name, outfit)
    state["active_outfits"] = active_outfits
    state["tail_outfits"] = tail_outfits
    state["outfit_catalog"] = catalog
    return json.dumps(state, ensure_ascii=False, indent=2)


def export_episodes(episodes: list, split_dir: Path = None, pack_dir: Path = None, pack_size: int = 10):
    """Export per-episode .txt files and/or N-episode merged packs using real episode numbers."""
    if split_dir:
        split_dir.mkdir(parents=True, exist_ok=True)
        for ep in episodes:
            ep_num = ep["ep_num"]
            body = "\n".join(line for _, line in ep["lines"]).strip() + "\n"
            (split_dir / f"第{ep_num:02d}集.txt").write_text(body, encoding="utf-8")

    if pack_dir and pack_size > 0:
        pack_dir.mkdir(parents=True, exist_ok=True)
        for start in range(0, len(episodes), pack_size):
            batch = episodes[start : start + pack_size]
            first_ep = batch[0]["ep_num"]
            last_ep = batch[-1]["ep_num"]
            combined = "\n\n".join(
                "\n".join(line for _, line in ep["lines"]).strip() for ep in batch
            ) + "\n"
            name = f"第{first_ep:02d}集.txt" if first_ep == last_ep else f"第{first_ep:02d}-{last_ep:02d}集.txt"
            (pack_dir / name).write_text(combined, encoding="utf-8")


def export_dialogue(episodes: list, out_path: Path):
    """Dump every dialogue line for a TTS-perspective read-through (§7.4)."""
    rows = ["# 全量台词朗读稿：按配音员视角逐行通读——读得顺吗？有歧义断句吗？符合人物身份吗？", ""]
    for ep in episodes:
        rows.append(f"【{ep['header']}】")
        for line_no, raw in ep["lines"]:
            s = raw.strip()
            if not s or s.startswith(("△", "本集", "场景", "人物", "场次", "第")):
                continue
            m = re.match(r"^([^：:\n]{1,60})[：:](.+)$", s)
            if m and is_valid_speaker_part(m.group(1)):
                rows.append(f"L{line_no}\t{extract_base_speaker(m.group(1))}\t{m.group(2).strip()}")
        rows.append("")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(rows), encoding="utf-8")


def export_proof(report: dict, bible: dict, proof_dir: Path):
    """Export asset list, episode list, and scene list (material for WeChat AI-production proof video)."""
    proof_dir.mkdir(parents=True, exist_ok=True)
    bible = bible or {}

    assets = ["【人物】"]
    all_chars = sorted(set(bible.get("characters", {})) | set(report["outfit_registry"]))
    for c in all_chars:
        desc = bible.get("characters", {}).get(c, "")
        desc = desc if isinstance(desc, str) else json.dumps(desc, ensure_ascii=False)
        outfits = "、".join(sorted(report["outfit_registry"].get(c, {})))
        assets.append(f"{c}｜{desc}｜造型：{outfits or '未标注'}")
    assets.append("\n【场景】")
    for name, eps in sorted(report["scene_registry"].items()):
        desc = bible.get("locations", {}).get(name, "")
        assets.append(f"{name}｜{desc if isinstance(desc, str) else ''}｜出现集：{','.join(map(str, eps))}")
    assets.append("\n【道具】")
    script_props = sorted({p for ep in report["episodes"] for p in ep.get("props", []) if p})
    for p in sorted(set(bible.get("props", {})) | set(script_props)):
        desc = bible.get("props", {}).get(p, "")
        assets.append(f"{p}｜{desc if isinstance(desc, str) else ''}")
    (proof_dir / "资产列表.txt").write_text("\n".join(assets) + "\n", encoding="utf-8")

    eps = ["集号｜场次数｜预估时长(秒)｜纯台词(字/句)｜镜头数｜人物｜场景"]
    for ep in report["episodes"]:
        eps.append(
            f"第{ep['ep_num']}集｜{ep['scene_count']}｜{ep['estimated_sec']}s"
            f"（词{ep['spoken_sec']}s+画{ep['action_sec']}s）｜"
            f"{ep['spoken_chars']}字/{ep['dialogue_lines']}句｜{ep['action_beats']}条｜"
            f"{'、'.join(ep.get('characters', []))}｜{'、'.join(dict.fromkeys(ep.get('scenes', [])))}"
        )
    (proof_dir / "剧集列表.txt").write_text("\n".join(eps) + "\n", encoding="utf-8")

    scenes = [f"全剧场景共 {len(report['scene_registry'])} 个（同一物理空间请只保留一个名字）", ""]
    for name, ep_list in sorted(report["scene_registry"].items(), key=lambda kv: -len(kv[1])):
        scenes.append(f"{name}\t出现{len(ep_list)}集\t第{','.join(map(str, ep_list))}集")
    similar_warns = [w for w in report["global_warnings"] if w.startswith("相似场景名")]
    if similar_warns:
        scenes += ["", "【待人工合并的相似场景名】"] + similar_warns
    (proof_dir / "场景清单.txt").write_text("\n".join(scenes) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(
        description="Clean Markdown artifacts, validate pacing/shots/dialogue/compliance/asset-lock, and export scripts."
    )
    parser.add_argument("--input", "-i", required=True, help="Path to draft script (.txt or .md)")
    parser.add_argument("--output", "-o", required=True, help="Path to cleaned output script (.txt)")
    parser.add_argument("--bible", "-b", help="Optional path to asset_bible.json for consistency checks")
    parser.add_argument("--save-tail", help="已移至 qa_pipeline.py，以确保项目核对与断点同步")
    parser.add_argument("--report", "-r", help="Optional path to save JSON QA report")
    parser.add_argument("--strict-assets", action="store_true", help="Treat outfit-ID conflicts, missing scene 人物：, and continuous-cut outfit jumps as [ERROR]")
    parser.add_argument("--split-dir", help="Optional directory to export one .txt per episode")
    parser.add_argument("--pack-dir", help="Optional directory to export merged N-episode packs")
    parser.add_argument("--pack-size", type=int, default=10, help="Episodes per pack (default: 10)")
    parser.add_argument("--dialogue-dump", help="Optional path to export all dialogue lines for a TTS read-through")
    parser.add_argument("--proof-dir", help="Optional directory to export 资产列表/剧集列表/场景清单 (AI proof material)")
    parser.add_argument("--speech-rate", type=float, default=DEFAULT_SPEECH_RATE, help="Spoken chars/sec for TTS estimation (default: 4.2)")
    parser.add_argument("--line-pause", type=float, default=DEFAULT_LINE_PAUSE, help="Pause sec per dialogue line (default: 0.45)")
    parser.add_argument("--shot-sec", type=float, default=DEFAULT_SHOT_SEC, help="Average sec per △ visual action shot (default: 2.5)")
    parser.add_argument("--min-sec", type=float, default=DEFAULT_MIN_SEC, help="Hard minimum episode duration sec (default: 60)")
    parser.add_argument("--target-min-sec", type=float, default=DEFAULT_TARGET_MIN_SEC, help="Target min episode duration sec (default: 70)")
    parser.add_argument("--target-max-sec", type=float, default=DEFAULT_TARGET_MAX_SEC, help="Target max episode duration sec (default: 150)")
    args = parser.parse_args()
    if args.save_tail is not None:
        parser.error("请使用 qa_pipeline.py --save-tail 进行校验和续写，旧清洗器不更新断点。")

    input_path = Path(args.input)
    if input_path.resolve() == Path(args.output).resolve():
        parser.error("不能覆盖原稿")
    if not input_path.exists():
        print(f"Error: input file not found: {input_path}", file=sys.stderr)
        sys.exit(1)

    bible = None
    if args.bible:
        bible_path = Path(args.bible)
        if bible_path.exists():
            bible = json.loads(bible_path.read_text(encoding="utf-8-sig"))

    raw_text = input_path.read_text(encoding="utf-8-sig")
    cleaned_text = clean_markdown(raw_text)

    report, episodes = validate_script(
        cleaned_text, bible=bible, speech_rate=args.speech_rate,
        line_pause=args.line_pause, shot_sec=args.shot_sec,
        min_sec=args.min_sec, target_min_sec=args.target_min_sec,
        target_max_sec=args.target_max_sec, strict_assets=args.strict_assets,
    )
    if report["passed"]:
        _atomic_write_text(Path(args.output), cleaned_text)
        export_episodes(
            episodes,
            split_dir=Path(args.split_dir) if args.split_dir else None,
            pack_dir=Path(args.pack_dir) if args.pack_dir else None,
            pack_size=args.pack_size,
        )
        if args.dialogue_dump:
            export_dialogue(episodes, Path(args.dialogue_dump))
        if args.proof_dir:
            export_proof(report, bible, Path(args.proof_dir))

    if args.report:
        _atomic_write_text(Path(args.report), json.dumps(report, ensure_ascii=False, indent=2))

    status = "PASS" if report["passed"] else "FAIL"
    sm = report["summary"]
    result = f"已输出清洗文件：{args.output}" if report["passed"] else "校验未通过，未导出剧本"
    print(f"[QA {status}] 共检测 {report['episode_count']} 集 -> {result}")
    if sm:
        print(
            f"[资产与时长总览] 人物 {sm['unique_characters']} | 独立造型卡 {sm['unique_outfits']} (冲突 {sm['outfit_conflicts']})"
            f" | 独立场景 {sm['unique_scenes']} (相似对 {sm['similar_scene_pairs']}) | 核心道具 {sm['unique_props']}"
            f" | 单集时长 {sm['min_sec']}-{sm['max_sec']}s (均 {sm['avg_sec']}s, 总 {round(sm['total_estimated_sec']/60, 1)} 分钟)"
            f" | 错误 {sm['total_errors']} / 警告 {sm['total_warnings']}"
        )
    for msg in report["global_issues"]:
        print(f"  [ERROR] {msg}")
    for msg in report["global_warnings"]:
        print(f"  [WARN]  {msg}")
    for ep in report["episodes"]:
        print(
            f"- {ep['header']} | 预估时长: {ep['estimated_sec']}s (词{ep['spoken_sec']}s+画{ep['action_sec']}s)"
            f" | 对白: {ep['spoken_chars']}字/{ep['dialogue_lines']}句 | 镜头: {ep['action_beats']}条"
            f" | 场次: {ep['scene_count']} | OS: {ep['os_count']}"
            f" | 错误: {len(ep['errors'])} | 警告: {len(ep['warnings'])}"
        )
        for err in ep["errors"]:
            print(f"    [ERROR] {err}")
        for warn in ep["warnings"]:
            print(f"    [WARN]  {warn}")

    sys.exit(0 if report["passed"] else 2)


if __name__ == "__main__":
    main()
