"""Offline board/reference checks and lossless crops; no model calls."""
import hashlib
import json
from pathlib import Path


KINDS = {"role": "人物造型", "scene": "场景", "prop": "道具"}
BOARD = {"role": ((3, 4),), "scene": ((16, 9),), "prop": ((16, 9),)}
REFERENCE = {"role": ((3, 4), (2, 3), (9, 16)), "scene": ((16, 9),), "prop": ((16, 9), (1, 1))}
MIN_SIDE = 720


def check_size(size, kind, reference, label):
    width, height = size
    ratios = (REFERENCE if reference else BOARD)[kind]
    if min(size) < MIN_SIDE:
        raise ValueError(f"{label} {width}x{height} 短边不足 {MIN_SIDE}px，不拉伸放大")
    if not any(abs(width * y / (height * x) - 1) <= .03 for x, y in ratios):
        allowed = "、".join(f"{x}:{y}" for x, y in ratios)
        raise ValueError(f"{label} {width}x{height} 比例不符，要求 {allowed}（容差 3%）")


def decode(path):
    from PIL import Image, ImageOps
    with Image.open(path, formats=["PNG", "JPEG", "WEBP"]) as im:
        if getattr(im, "is_animated", False):
            raise ValueError(f"{path} 不是静态图")
        return ImageOps.exif_transpose(im), im.format


def inspect(path, kind=None, reference=False):
    im, fmt = decode(path)
    if kind:
        check_size(im.size, kind, reference, str(path))
    # Compare decoded pixels too: changing only metadata must not create a new Look.
    rgba = im.convert("RGBA")
    if kind and (not rgba.getbbox() or all(lo == hi for lo, hi in rgba.getextrema())):
        raise ValueError(f"{path} 纯色或全透明，无法用作资产")
    pixels = hashlib.sha256(str(im.size).encode())
    pixels.update(rgba.tobytes())
    return dict(file=str(path.resolve()), pixels=list(im.size), format=fmt,
                sha256=hashlib.sha256(path.read_bytes()).hexdigest(), pixelSha256=pixels.hexdigest())


def crop(args):
    im, _ = decode(args.board)
    w, h = im.size
    if args.out.suffix.lower() != ".png":
        raise ValueError("裁切输出须为新的 PNG")
    if args.cell is not None:
        if args.kind != "scene" or args.inset < 0:
            raise ValueError("九宫格只用于场景，内缩像素不得为负")
        row, col = divmod(args.cell - 1, 3)
        pad = args.inset
        box = (col*w//3 + pad, row*h//3 + pad, (col+1)*w//3 - pad, (row+1)*h//3 - pad)
    else:
        if args.inset:
            raise ValueError("--inset 仅与 --cell 同用")
        box = tuple(args.box)
    x, y, right, bottom = box
    if not (0 <= x < right <= w and 0 <= y < bottom <= h) or box == (0, 0, w, h):
        raise ValueError("裁切框须为图内局部，不能取整板")
    check_size((right-x, bottom-y), args.kind, True, "裁切区域")
    piece = im.crop(box).convert("RGBA")
    piece.info.clear()
    with args.out.open("xb") as dest:
        piece.save(dest, format="PNG")
    return dict(inspect(args.out), box=box, status="待看图确认")


def project_file(root, name, label):
    if not name:
        raise ValueError(label + " 缺文件，旧表需另填 referenceFile 并重新审图")
    path = Path(name)
    if path.anchor or ".." in path.parts:
        raise ValueError(label + " 须用项目内相对路径")
    path = (root / path).resolve(strict=True)
    if not path.is_relative_to(root):
        raise ValueError(label + " 超出项目目录")
    return path


def review_key(sheet, code):
    asset = sheet["assets"][code]
    style = {k: sheet.get(k) for k in ("visualStyle", "renderMode", "styleConstraints")}
    look = {k: asset.get(k) for k in ("kind", "name", "anchors", "lookId", "sourceLabels",
                                     "generationPrompt", "referencePrompt")}
    content = json.dumps([code, style, look], sort_keys=True, allow_nan=False)
    return hashlib.sha256(content.encode()).hexdigest()


def verify_pair(sheet, root, code, *, record=False):
    """Record only after visual approval; packing recomputes and compares all fields."""
    asset = sheet["assets"][code]
    kind = asset["kind"]
    if kind not in KINDS or not sheet.get("visualStyle", "").strip():
        raise ValueError(f"{code} 缺类别或画风")
    if not record and (asset.get("styleVerified") is not True or not asset.get("review")):
        raise ValueError(f"{code} 缺双图验收，请看图后执行 review")
    key = review_key(sheet, code)
    if not record and asset["review"]["context"] != key:
        raise ValueError(f"{code} 画风、造型或提示词已变，需重新审图")
    board = inspect(project_file(root, asset.get("file"), code + " 设定板"), kind)
    ref = inspect(project_file(root, asset.get("referenceFile"), code + " 纯净参考图"), kind, True)
    if board["pixelSha256"] == ref["pixelSha256"]:
        raise ValueError(f"{code} 设定板与纯净参考图相同")
    review = dict(context=key, boardPixels=board["pixelSha256"], refPixels=ref["pixelSha256"])
    if record:
        asset.update(styleVerified=True, reviewSha256=board["sha256"],
                     referenceSha256=ref["sha256"], review=review)
    elif (asset.get("reviewSha256") != board["sha256"] or
          asset.get("referenceSha256") != ref["sha256"] or asset["review"] != review):
        raise ValueError(f"{code} 审图哈希不匹配，需重核设定板与参考图")
    return dict(ref, kind=kind, name=asset["name"], board=board)


def check_unique(sheet, selected, root):
    # Include other reviewed versions even for single-card exports.
    from PIL import Image, ImageChops, ImageStat
    selected = set(selected)
    owners = {}
    previews = []
    for code, asset in sheet["assets"].items():
        if not asset.get("styleVerified") or not asset.get("review"):
            continue
        for field in ("boardPixels", "refPixels"):
            digest = asset["review"][field]
            prior = owners.setdefault(digest, code)
            if prior != code and (code in selected or prior in selected):
                raise ValueError(f"{prior} 和 {code} 重复用图；同一版本请共用 ID，换装应分图")
        for key, checksum in (("file", "reviewSha256"), ("referenceFile", "referenceSha256")):
            try:
                path = project_file(root, asset[key], code)
                if code not in selected and hashlib.sha256(path.read_bytes()).hexdigest() != asset[checksum]:
                    continue
                image, _ = decode(path)
            except FileNotFoundError:
                if code in selected:
                    raise
                continue
            # Lossy re-encoding changes individual pixels but barely changes local color averages.
            ratio = image.width / image.height
            preview = image.convert("RGBA").resize((48, 48), Image.Resampling.BOX)
            for other, other_ratio, other_preview in previews:
                if (code not in selected and other not in selected) or abs(ratio / other_ratio - 1) > .03:
                    continue
                diff = ImageChops.difference(preview, other_preview)
                if max(ImageStat.Stat(diff).rms) <= 3:
                    raise ValueError(f"{other} 和 {code} 疑似重复用图（含转码），请核对版本和纯净图")
            previews.append((code, ratio, preview))
