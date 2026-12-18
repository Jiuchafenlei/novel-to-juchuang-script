"""Offline project baseline. This does not change an online generation configuration."""
import hashlib
import json

LOCK_NAME = "羡阳分镜锁.json"
IDENTITY = ("title", "ratio", "style", "model", "model_version")
OPTIONAL = ("resolution", "asset_set", "voice_set", "palette")
OVERRIDES = set(IDENTITY[1:] + OPTIONAL + ("video_model", "video_version", "fallback_model"))


def validate(profile):
    if not isinstance(profile, dict):
        raise ValueError("项目锁必须是 JSON 对象")
    for key in (*IDENTITY, *OPTIONAL):
        if key in OPTIONAL and key not in profile:
            continue
        v = profile.get(key)
        if (not isinstance(v, str) or not v.strip() or not v.isprintable()
                or v.strip().lower() in {"auto", "latest", "default", "unknown", "待定", "默认", "自动", "未知"}):
            raise ValueError(f"项目锁缺少明确的 {key}，不要猜测版本")
    if type(profile.get("max_seconds")) is not int or profile["max_seconds"] < 1:
        raise ValueError("项目锁缺少已确认的单卡上限")
    if set(profile) - {*IDENTITY, *OPTIONAL, "max_seconds"}:
        raise ValueError("项目锁含未支持的配置，不能静默忽略")


def baseline(design):
    profile = {k: design[k] for k in (*IDENTITY, *OPTIONAL, "max_seconds") if k in design}
    validate(profile)
    check(design, profile)
    return profile


def check(design, profile):
    if any(k in design for k in ("video_model", "video_version", "fallback_model")):
        raise ValueError("只支持项目级 model 和 model_version，不能设置备用模型")
    for scene in design["scenes"]:
        for item in (scene, *scene["shots"]):
            # combat.style controls choreography only, not the project's rendering style.
            keys = OVERRIDES.intersection(item)
            if keys:
                where = item.get("id") or f"第{scene['ep']}集场{scene['scene']}"
                raise ValueError(f"{where} 不可单独覆盖项目设置：{sorted(keys)}")
    if profile is None:
        return
    validate(profile)
    for key in (*IDENTITY, *OPTIONAL):
        if key in ("title", "ratio", "style") or key in design:
            if design.get(key) != profile.get(key):
                raise ValueError(f"与项目锁的 {key} 不符，不自动改模型或画风")
    if design["max_seconds"] > profile["max_seconds"]:
        raise ValueError("卡长超过项目锁的已确认上限，不自动换模型")


def attach(reel, profile):
    if profile is None:
        return
    reel["project_lock"] = dict(profile)
    payload = json.dumps([reel["plan_sha256"],profile], sort_keys=True)
    reel["plan_sha256"] = hashlib.sha256(payload.encode()).hexdigest()
    for ep in reel["episodes"]:
        for card in ep["cards"]:
            card.update(model=profile["model"], model_version=profile["model_version"])


def status(reel):
    p = reel.get("project_lock")
    if not p:
        return "未绑定项目锁，仅本地分镜，不推定模型或版本。"
    return f"本地项目锁：{p['model']} / {p['model_version']} · {p['ratio']}。未回读平台。"
