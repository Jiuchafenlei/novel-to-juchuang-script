"""Conservative routing hints for the director. Never infer attacks from spoken text."""
import re


# Only observable action phrases are cues. A weapon, a genre or a character name is not.
STRIKE = re.compile(
    r"横斩|劈砍|对砍|交手|(?:刀剑|兵刃|双剑)交锋|厮杀|扭打|缠斗|过招|合击|夹击|围攻|搏斗|打成一团|打作一团|打斗起来|挥拳|出拳|"
    r"拳脚相加|拳拳相撞|一拳(?:打|砸|击|挥|轰)|飞踢|扫腿|踹向|甩出.{0,5}(?:镖|暗器)|"
    r"(?:挥|抡|持|提|举|挺|拔)(?:起|着)?(?:刀|剑|枪|棍|斧|拳).{0,6}(?:扑|砍|刺|斩|劈|打|砸|扫)|"
    r"(?:刀|剑|枪|掌|拳|箭|棍|鞭|匕首).{0,4}(?:刺向|劈向|砍向|直刺|连刺|袭向|砸向|扫向|迎击|贯穿)|"
    r"(?:钢刀|刀锋|刀刃|剑刃|长剑|短剑|匕首|刀尖|剑尖).{0,3}(?:划破|划伤|割伤|刺中|刺入).{0,6}[肩臂腕胸腹肋背腿颈]|"
    r"(?:硬接|硬挨|挨了|接下|扛下|挡住).{0,9}(?:掌劲|拳劲|掌风|一拳|一掌|一脚|一刀|一剑)|"
    r"被.{0,7}(?:掌劲|掌风|剑气|一拳|一掌|一脚).{0,3}(?:震退|震飞|打飞|击飞|踢倒|掀翻)|"
    r"(?:刀|剑)刃相撞|点在刀脊|格挡|击退|击倒|击中|挡下.{0,4}(?:刀|剑|拳|掌|子弹)|"
    r"(?:剑气|刀气|掌风|指劲|寒劲|法术|火球|雷光|箭矢).{0,10}(?:射出|轰向|射向|直奔|袭来|破空|击|穿透)|"
    r"交火|开枪|枪战|还击|连开.{0,2}枪|躲开.{0,4}(?:刀|剑|拳|子弹)|中弹|"
    r"(?:一巴掌|耳光).{0,4}(?:扇|甩|抽|落在)|(?:迎面|当胸|一脚)(?:踢|踹)|反手(?:一掌|一拳|一刀)|"
    r"(?:扇|抽|甩).{0,5}(?:一巴掌|耳光)|一掌(?:拍|打|击).{0,6}(?:胸|肩|背|脸|腹)|"
    r"(?:剑气|雷电|火焰|光束).{0,6}(?:扑向|直取|贯穿|冲向)")
PROP_TARGET = re.compile(r".{0,6}(?:纸箱|桌面|桌子|桌板|房门|柜子|足球|皮球|垃圾桶)")
SIMILE = re.compile(r"(?:目光|眼神|视线|话语|言辞|言语|声音|语气).{0,4}(?:如|像|似|宛若|仿佛)"
                    r"(?:一[把柄支道记])?(?:利|长|冷|锋利的)?$")
STANDOFF = re.compile(r"对峙|剑拔弩张|互相瞄准|举枪瞄准|剑尖抵|刀架在|拔剑|拔刀|摆开架势")
AFTERMATH = re.compile(r"收势|罢手|停手|收剑|收刀|捂.{0,2}(?:肩|伤口)|瘫坐|倒地不起|(?:刀|剑).{0,5}落地|余劲|踉跄|喘息|咳嗽|发麻")
NON_EVENT = re.compile(r"没有|并未|尚未|还没|并不|禁止|演示|示范|练习|比划|谈起|回忆起|准备|打算|想要|假装|险些|差点|试图|不敢|未曾")
QUOTED = re.compile(r'“[^”]*”|「[^」]*」|『[^』]*』|"[^"]*"')


def hint(action, previous="日常"):
    clauses = re.split(r"[，。；！？,;!?]", QUOTED.sub("", action))
    for clause in clauses:
        for strike in STRIKE.finditer(clause):
            prefix = clause[:strike.start()]
            if NON_EVENT.search(prefix) or SIMILE.search(prefix):
                continue
            if strike[0] == "击中" and re.match(r".{0,5}(?:心事|心坎|痛点|泪点|笑点)", clause[strike.end():]):
                continue
            if strike[0].startswith(("一脚", "一拳")) and PROP_TARGET.match(clause[strike.end():]):
                continue
            return "打斗"
    if any(STANDOFF.search(c) and not NON_EVENT.search(c) for c in clauses):
        return "对峙"
    if previous in ("打斗", "余波") and any(AFTERMATH.search(c) for c in clauses):
        return "余波"
    return "日常"


def tag_index(source):
    for scene in source["scenes"]:
        previous = "日常"
        for event in scene["events"]:
            action = event.get("cue") or event.get("direction")
            if action:
                event["mode_hint"] = hint(action, previous)
                if "cue" in event or event["mode_hint"] != "日常":
                    previous = event["mode_hint"]


def enhance(shot):
    """Merge only authored choreography. Old designs remain byte-stable."""
    if "mode" not in shot and "combat" not in shot:
        return
    uid = shot["id"]
    mode = shot.setdefault("mode", "打斗")
    if mode not in ("日常", "对峙", "打斗", "余波"):
        raise ValueError(f"{uid} 未知剧情类型：{mode}")
    if mode != "打斗":
        if "combat" in shot:
            raise ValueError(f"{uid} {mode}镜不能叠加打斗指令")
        return
    detail = shot.get("combat")
    if not isinstance(detail, dict) or detail.get("style") not in ("写实", "武侠", "玄幻"):
        raise ValueError(f"{uid} 打斗镜须指定 combat.style 写实、武侠或玄幻")
    if set(detail) - {"style", "phase", "focus", "fx"}:
        raise ValueError(f"{uid} combat 含未知字段")
    for key in ("phase", "focus", "fx"):
        if key == "fx" and key not in detail:
            continue
        value = detail.get(key)
        if not isinstance(value, str) or not value.strip() or any(x in value for x in "\r\n|"):
            raise ValueError(f"{uid} combat.{key} 须为单行非空文本，不含竖线")
    parts = [shot["action"], detail["focus"]]
    if "fx" in detail:
        parts.append(detail["fx"])
    shot["action"] = "".join(p if p.endswith(("。", "！", "？", "…")) else p + "。" for p in parts)
