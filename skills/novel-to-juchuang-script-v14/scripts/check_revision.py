"""Read-only episode scope check for UTF-8 Juchuang scripts."""
import argparse
import codecs
import difflib
import re
from pathlib import Path

from episode_numbers import episode_marker


def split_script(data: bytes) -> tuple[bytes, dict[int, bytes]]:
    # Byte boundaries preserve a BOM, blank lines, original line endings and EOF.
    text = data.decode("utf-8-sig")
    offset = len(codecs.BOM_UTF8) if data.startswith(codecs.BOM_UTF8) else 0
    starts = []
    for i, line in enumerate(text.splitlines(keepends=True), 1):
        marker = episode_marker(line)
        if marker is not None:
            number, _ = marker
            if number < 1 or (starts and number != starts[-1][0] + 1):
                raise ValueError(f"第{i}行集号无效、重复、缺失或乱序")
            starts.append((number, offset, offset + len(line.encode("utf-8"))))
        offset += len(line.encode("utf-8"))
    if not starts:
        raise ValueError("没有找到独立一行的第N集")
    episodes = {}
    for i, (number, start, body) in enumerate(starts):
        end = starts[i + 1][1] if i + 1 < len(starts) else len(data)
        if not data[body:end].decode("utf-8").strip():
            raise ValueError(f"第{number}集没有正文")
        episodes[number] = data[start:end]
    return data[:starts[0][1]], episodes


def allowed_numbers(spec: str, episodes: dict[int, bytes]) -> set[int]:
    allowed = set()
    for part in spec.split(","):
        match = re.fullmatch(r"([0-9]+)(?:-([0-9]+))?", part.strip())
        if not match:
            raise ValueError("授权范围格式示例：2,5-7")
        start, end = int(match[1]), int(match[2] or match[1])
        if start > end or start not in episodes or end not in episodes:
            raise ValueError(f"无效或越界的授权范围：{part}")
        for number in range(start, end + 1):
            if number in allowed:
                raise ValueError(f"授权范围重复：第{number}集")
            allowed.add(number)
    return allowed


def show_diff(label: str, old: bytes, new: bytes) -> None:
    def lines(data):
        return data.decode("utf-8").splitlines(keepends=True)

    delta = difflib.unified_diff(lines(old), lines(new), label + "原稿",
                                 label + "候选稿", n=1, lineterm="")
    for line in delta:
        print(line.replace("\r", r"\r").replace("\n", r"\n").replace("\ufeff", r"\ufeff"))


def main(argv=None):
    parser = argparse.ArgumentParser(description="只读核对局修改动范围，不检查剧情语义")
    parser.add_argument("--before", required=True, type=Path)
    parser.add_argument("--after", required=True, type=Path)
    parser.add_argument("--allow", required=True, help="允许修改的集号，如 2,5-7")
    args = parser.parse_args(argv)
    try:
        header, old = split_script(args.before.read_bytes())
        other, new = split_script(args.after.read_bytes())
        if list(old) != list(new):
            raise ValueError("两稿集号不同，不能新增、删除或重排集数")
        for n in old:
            original = episode_marker(old[n].decode("utf-8").splitlines()[0])
            revised = episode_marker(new[n].decode("utf-8").splitlines()[0])
            if original != revised:
                raise ValueError(f"第{n}集的集号写法发生变化，请保留原稿标记")
        allowed = allowed_numbers(args.allow, old)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    changed = [n for n in old if old[n] != new[n]]
    print("变动集号：", ",".join(map(str, changed)) or "无")
    if header != other:
        show_diff("首部", header, other)
    for n in changed:
        show_diff(f"第{n}集", old[n], new[n])
    denied = (["首部"] if header != other else []) + [
        f"第{n}集" for n in changed if n not in allowed
    ]
    if denied:
        parser.error("未授权变动：" + "、".join(denied))
    print("范围通过。仍需复查剧情、改动内容和导入格式。")


if __name__ == "__main__":
    main()
