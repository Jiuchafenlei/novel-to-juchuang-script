"""Shared episode boundaries for format validation and deep audit."""

import re


_HEADER = re.compile(r"^第([^集:：，。！？]*)集")
_DIGITS = str.maketrans("零〇一二两三四五六七八九", "001223456789")
_UNITS = {"千": 1000, "百": 100, "十": 10}


def _group(text: str) -> int:
    """Decode a group below 万. Units must descend, e.g. 二百零三."""
    total = 0
    unit = 10000
    if text.startswith("十"):
        text = "一" + text
    if not re.fullmatch(r"(?:[一二两三四五六七八九][千百十][零〇]?)*[一二两三四五六七八九]?", text):
        return 0
    if text.endswith(("零", "〇")):
        return 0
    for digit, suffix in re.findall(r"([1-9])([千百十]?)", text.translate(_DIGITS)):
        factor = _UNITS.get(suffix, 1)
        if factor >= unit:
            return 0
        total += int(digit) * factor
        unit = factor
    return total


def _number(token: str) -> int:
    # Zero is an error marker, never an instruction to guess from position.
    if len(token) > 24:
        return 0
    if token.isdecimal():
        return int(token)
    if re.fullmatch(r"[零〇一二两三四五六七八九]+", token):
        return int(token.translate(_DIGITS))
    high, separator, low = token.partition("万")
    if not separator:
        return _group(token)
    upper = _group(high)
    if not upper or not low:
        return upper * 10000
    lower = _group(low[1:] if low.startswith(("零", "〇")) else low)
    return upper * 10000 + lower if lower else 0


def episode_marker(line: str) -> tuple[int, str] | None:
    """Return the number and the exact marker, excluding any subtitle."""
    match = _HEADER.match(line.strip())
    if match is None:
        return None
    return _number(match[1].strip()), match[0]


def split_episodes(text: str):
    """Match only the leading number, never a number in the subtitle."""
    episodes = []
    for index, line in enumerate(text.lstrip("\ufeff").splitlines(), 1):
        header = line.strip()
        marker = episode_marker(header)
        if marker is not None:
            episodes.append({"header": header, "ep_num": marker[0],
                             "start_line": index, "lines": []})
        if episodes:
            episodes[-1]["lines"].append((index, line))
    return episodes
