"""Offline inspection and single-field patches for exported storyboard snapshots."""

import argparse
from collections import defaultdict
from dataclasses import dataclass, field
from hashlib import sha256
import json
from math import ceil
from pathlib import Path
import re
import sys


EPISODE = re.compile(r"(?:#\s+)?第(\d+)集(?:\s+.*)?")
CARD = re.compile(r"##\s+S(\d+)|====\s+C(\d+)\s+====|分镜\s+(\d+)\s*\|\s*(\d+)\s*秒")
SHOT = re.compile(r"镜号：(\d+)")
DURATION = re.compile(r"@\{\{duration-([0-9]+(?:\.[0-9]+)?)\}\}|([0-9]+(?:\.[0-9]+)?)秒")
DURATION_TAG = re.compile(r"\{\{\s*duration\s*-", re.I)
NOTE = re.compile(r"备注\s*[:：]")
REF = re.compile(r"@?\{\{(?!duration-|dialogue-)[^{}\r\n]+\}\}")
FIELDS = {"scale": 4, "angle": 5, "motion": 6, "action": 7}
STATUS = "仅离线快照；未查询平台视频状态、未验证选图或实片，禁止据此直接写回。"


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


@dataclass
class Shot:
    number: int
    line: int
    parts: list[str]
    seconds: str
    speech: str | None = None


@dataclass
class Card:
    episode: int
    number: int
    header_seconds: int | None
    shots: list[Shot] = field(default_factory=list)

    @property
    def total(self):
        return sum(float(s.seconds) for s in self.shots)

    @property
    def key(self):
        return f"E{self.episode:02d}/C{self.number:02d}"


def parse(path, raw):
    # Keep the BOM, whitespace and original per-line endings for byte-exact patches.
    lines = raw.decode("utf-8").splitlines(keepends=True)
    cards = {}
    episode = card = shot = None
    for i, line in enumerate(lines, 1):
        text = line.removeprefix("\ufeff").strip()
        where = f"{path.name}:{i}"
        if not text.startswith("镜号") and DURATION_TAG.search(text):
            raise ValueError(f"{where} 镜头行外有时长标签")
        if m := EPISODE.fullmatch(text):
            check(episode is None or card, f"{where} 第{episode}集缺生成卡")
            episode = int(m[1])
            card = shot = None
        elif m := CARD.fullmatch(text):
            if m[2] and episode is None:
                match = re.match(r"ep(\d+)(?!\d)", path.stem, re.I)
                check(match, f"{where} 无集标题的 C 卡需使用 ep数字 开头的原始文件名")
                episode = int(match[1])
            number = int(m[1] or m[2] or m[3])
            check(episode is not None, f"{where} 卡前没有集号")
            key = (episode, number)
            check(key not in cards, f"{where} 重复卡号 {key}，不能唯一定位")
            cards[key] = card = Card(*key, int(m[4]) if m[4] else None)
            shot = None
        elif text.startswith("整卡时长"):
            m = re.fullmatch(r"整卡时长\s*[:：]\s*(\d+)\s*秒", text)
            check(card and not shot and card.header_seconds is None and m, f"{where} 整卡时长不明确")
            card.header_seconds = int(m[1])
        elif text.startswith("镜号"):
            parts = [p.strip() for p in text.split("|")]
            m = SHOT.fullmatch(parts[0])
            check(card and m and len(parts) in (8, 9) and all(parts[:8]),
                  f"{where} 缺卡或镜头字段不符合已知格式")
            check(not any(NOTE.match(p) for p in parts[4:8])
                  and (len(parts) == 8 or NOTE.match(parts[8])),
                  f"{where} 备注错位或镜头缺列，不能确定画面和运镜")
            d = DURATION.fullmatch(parts[3])
            check(d and len(DURATION_TAG.findall(text)) == int(bool(d[1])),
                  f"{where} 缺时长或时长标签歧义")
            shot = Shot(int(m[1]), i, parts, d[1] or d[2])
            card.shots.append(shot)
        elif text.startswith("台词"):
            check(shot and shot.speech is None and text.startswith("台词："),
                  f"{where} 台词错位、格式不符或重复")
            shot.speech = text[3:].strip()
        elif re.match(r"^(?:##\s*S|====\s*C|分镜\s*\d|(?:#\s*)?第\d+集)", text):
            raise ValueError(f"{where} 无法识别集或卡标题")
    check(cards, f"{path.name} 未找到支持的分镜卡")
    check(card, f"{path.name} 第{episode}集缺生成卡")
    for card in cards.values():
        check(card.shots, f"{card.key} 缺子镜")
    return lines, cards


def issues(card):
    valid = True
    for s in card.shots:
        if not s.speech:
            yield f"{card.key} 行{s.line} 未提供台词，不能当无对白"
        if not re.fullmatch(r"[0-9]{1,6}(?:\.5)?", s.seconds) or float(s.seconds) <= 0:
            valid = False
            yield f"{card.key} 行{s.line} 原时长不符合正半秒步长"
    if valid and card.header_seconds is not None and card.header_seconds != ceil(card.total):
        yield f"{card.key} 卡头{card.header_seconds}秒与子镜向上取整{ceil(card.total)}秒不符"


def inspect(args):
    root = args.path
    paths = ([root] if not root.is_dir() else sorted(
        p for p in root.iterdir() if re.fullmatch(r"E\d+\.md|ep\d+\.txt", p.name, re.I)))
    check(paths, "目录内未找到 E数字.md 或 ep数字.txt")
    hashes, warnings, matches = {}, [], []
    episodes = set()
    numbers = defaultdict(list)
    card_count = 0
    for path in paths:
        raw = path.read_bytes()
        _, cards = parse(path, raw)
        seen = {c.episode for c in cards.values()}
        check(not seen & episodes, f"{path.name} 与其他文件集号重叠；请拆分版本逐一查找")
        episodes.update(seen)
        hashes[str(path)] = digest = sha256(raw).hexdigest()
        card_count += len(cards)
        for c in cards.values():
            warnings.extend(issues(c))
            for position, s in enumerate(c.shots, 1):
                numbers[c.episode, s.number].append(c.number)
                if (args.command == "find" and c.episode == args.episode
                        and args.shot in (None, s.number) and args.card in (None, c.number)):
                    matches.append(dict(source=str(path), sha256=digest, episode=c.episode,
                                        card=c.number, position=position, shot=s.number, line=s.line,
                                        seconds=s.seconds, card_seconds=c.total, speech=s.speech,
                                        **{k: s.parts[v] for k, v in FIELDS.items()}))
    if args.command == "find":
        return dict(matches=matches, unique=len(matches) == 1, warnings=warnings)
    repeated = defaultdict(dict)
    for (ep, num), cards in numbers.items():
        if len(cards) > 1:
            repeated[ep][num] = cards
    return dict(episodes=len(episodes), cards=card_count,
                shots=sum(map(len, numbers.values())), repeated_episodes=len(repeated),
                repeated_shot_cards=repeated, warnings=warnings, sha256=hashes)


def patch(args):
    raw = args.path.read_bytes()
    digest = sha256(raw).hexdigest()
    check(digest == args.sha256.lower(), "基线 SHA256 不一致，重新查版本")
    lines, cards = parse(args.path, raw)
    key = (args.episode, args.card)
    check(key in cards, f"找不到集/卡 {key}")
    card = cards[key]
    found = [s for s in card.shots if s.number == args.shot]
    check(len(found) == 1, f"{card.key} 镜{args.shot} 匹配 {len(found)} 处，拒绝猜测")
    s = found[0]
    problems = list(issues(card))
    check(not problems, "；".join(problems))
    check(args.old != args.new and args.new.strip() == args.new and args.new
          and "|" not in args.new and args.new.isprintable(), "替换值须为不同的单行非空字段")
    retime = args.command == "retime"
    index = 3 if retime else FIELDS[args.field]
    value = s.parts[index]
    if retime:
        check(s.speech == "无对白", "只校时模式冻结有对白或未知声源的镜头")
        check(re.fullmatch(r"(?:0|[1-9][0-9]{0,5})(?:\.5)?", args.new)
              and float(args.new) >= 1.5, "目标秒数须至少 1.5，按 0.5 递增")
        check(args.old == s.seconds, "原秒数不符")
    else:
        check(args.old == value, "原字段不符")
        check(REF.findall(value) == REF.findall(args.new), "不允许增删、调序或改变绑定")
        for item in (value, args.new):
            check(not re.search(r"[{}]|台词：|镜号：|音效：", REF.sub("", item)),
                  "字段含嵌套结构或未知标签")
    # Locate the exact column, not the first copy of the word in the file or line.
    row = lines[s.line - 1]
    parts = row.split("|")
    start = sum(len(p) + 1 for p in parts[:index]) + parts[index].index(value)
    if retime:
        start += value.index(s.seconds)
    stop = start + len(args.old)
    check(row[start:stop] == args.old, "定位失败")
    lines[s.line - 1] = row[:start] + args.new + row[stop:]
    result = "".join(lines).encode("utf-8")
    at = len(("".join(lines[:s.line - 1]) + row[:start]).encode("utf-8"))
    check(result[:at] == raw[:at] and
          result[at + len(args.new.encode()):] == raw[at + len(args.old.encode()):],
          "授权位置以外字节发生变化")
    # Headerless C cards derive their episode from the destination filename on reopen.
    _, after = parse(args.out, result)
    check(after.keys() == cards.keys(), "另存后集号或卡号变化，须保留原集号前缀")
    updated = after[key]
    problems = list(issues(updated))
    check(not problems, "；".join(problems))
    if retime:
        check(ceil(updated.total) <= args.max_seconds, "新卡时长超限，不能擅自调整其他镜")
    check([s.speech for s in card.shots] == [s.speech for s in updated.shots],
          "台词或声源变化")
    check(args.path.read_bytes() == raw, "源文件在检查时已改变")
    check(args.out.suffix.lower() in (".md", ".txt"), "输出只接受 .md / .txt")
    check(args.path.resolve() != args.out.resolve(), "禁止覆盖源文件")
    with args.out.open("xb") as dest:
        dest.write(result)
    check(args.out.read_bytes() == result, "新文件回读不一致，勿使用")
    return dict(source=str(args.path), sha256=digest, output=str(args.out),
                output_sha256=sha256(result).hexdigest(), episode=args.episode,
                card=args.card, shot=s.number, line=s.line, byte_offset=at,
                field="seconds" if retime else args.field, old=args.old, new=args.new,
                card_seconds=[card.total, updated.total], proposed_integer=ceil(updated.total),
                unchanged=["other_bytes", "dialogue", "bindings", "other_durations"])


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="command", required=True)
    for mode in ("scan", "find", "edit", "retime"):
        p = sub.add_parser(mode)
        p.add_argument("path", type=Path)
        if mode == "scan":
            continue
        for key in ("episode", "card", "shot"):
            p.add_argument("--" + key, type=int, required=mode != "find" or key == "episode")
        if mode == "find":
            continue
        p.add_argument("--sha256", required=True)
        p.add_argument("--old", required=True)
        p.add_argument("--new", required=True)
        p.add_argument("--out", required=True, type=Path)
        if mode == "edit":
            p.add_argument("--field", required=True, choices=FIELDS)
        else:
            p.add_argument("--max-seconds", type=int, required=True)
    args = cli.parse_args()
    try:
        report = inspect(args) if args.command in ("scan", "find") else patch(args)
    except (OSError, ValueError, OverflowError) as err:
        print(json.dumps(dict(error=str(err), status=STATUS), ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps(dict(status=STATUS, **report), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    sys.exit(main())
