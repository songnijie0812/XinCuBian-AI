"""Pinned fictional adult cast image and separately reviewed voice bindings."""
import argparse
import hashlib
import json
from pathlib import Path

from agent_policy import BASE, load_policy

DEFAULT_DIR = BASE / "data" / "agent_brand" / "human_v1"
VOICES = {"coral", "onyx", "sage", "alloy"}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def profile_sha(profile):
    return sha(json.dumps(profile, ensure_ascii=False, sort_keys=True,
                          separators=(",", ":")).encode("utf-8"))


def _image_bytes(image):
    from PIL import Image
    from io import BytesIO
    raw = Path(image).read_bytes()
    if len(raw) > 20 * 1024 * 1024:
        raise ValueError("參考 PNG 不可超過20MB")
    with Image.open(BytesIO(raw)) as im:
        if im.format != "PNG" or max(im.size) > 4096 or min(im.size) < 128:
            raise ValueError("參考圖須為128至4096像素的PNG")
        im.verify()
    return raw


def register_reference(image, folder=DEFAULT_DIR, *, confirmed=False):
    if confirmed is not True:
        raise PermissionError("須先人工確認原創虛構角色及參考圖")
    raw = _image_bytes(image)
    profile = load_policy()["brand"]
    if sha(raw) != profile["reference_sha256"]:
        raise ValueError("參考圖不是已核准的品牌版本")
    binding = {"profile": profile, "profile_sha256": profile_sha(profile),
               "image_sha256": sha(raw)}
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=False)
    (folder / "reference.png").write_bytes(raw)
    (folder / "manifest.json").write_text(json.dumps(binding, ensure_ascii=False, indent=2), encoding="utf-8")
    return binding


def reference(folder=DEFAULT_DIR):
    folder = Path(folder)
    profile = load_policy()["brand"]
    # This exact original asset was reviewed by the project owner.
    if folder == DEFAULT_DIR and not folder.exists():
        register_reference(BASE/profile["reference_path"],folder,confirmed=True)
    try:
        manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
        raw = (folder / "reference.png").read_bytes()
    except (OSError, ValueError) as exc:
        raise ValueError("固定品牌參考圖尚未核准登錄") from exc
    expected = {"profile": profile, "profile_sha256": profile_sha(profile),
                "image_sha256": sha(raw)}
    if manifest != expected or expected["image_sha256"] != profile["reference_sha256"]:
        raise ValueError("品牌設定或參考圖已修改，停止製作")
    return expected, raw


def _check_voices(mapping):
    if not isinstance(mapping, dict) or set(mapping) != {"Mai", "Minh"}:
        raise ValueError("需要 Mai 與 Minh 各自的聲線")
    if any(not isinstance(v, str) or v not in VOICES for v in mapping.values()) or len(set(mapping.values())) != 2:
        raise ValueError("兩位角色必須使用不同且有效的聲線")
    return mapping


def approve_voices(mapping, folder=DEFAULT_DIR, *, listened=False):
    if listened is not True:
        raise PermissionError("須先實際試聽兩個聲音並確認各自角色")
    binding, _ = reference(folder)
    record = {"profile_sha256": binding["profile_sha256"],
              "image_sha256": binding["image_sha256"], "voices": _check_voices(mapping)}
    with (Path(folder) / "approved_voices.json").open("x", encoding="utf-8") as f:
        json.dump(record, f, ensure_ascii=False, indent=2)
    return record


def approved_reference(folder=DEFAULT_DIR):
    binding, raw = reference(folder)
    try:
        record = json.loads((Path(folder) / "approved_voices.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError("Mai 與 Minh 聲線尚未試聽核准，暫停影音製作") from exc
    if record.get("profile_sha256") != binding["profile_sha256"] or record.get("image_sha256") != binding["image_sha256"]:
        raise ValueError("聲線核准不屬於本版角色")
    binding["voices"] = _check_voices(record.get("voices"))
    return binding, raw


def check_brand_plan(plan, binding):
    b = load_policy()["brand"]
    if not isinstance(binding, dict) or binding.get("profile") != b or binding.get("profile_sha256") != profile_sha(b) or binding.get("image_sha256") != b["reference_sha256"]:
        raise ValueError("分鏡缺少有效固定品牌設定")
    if b["description"] not in plan["characters"]:
        raise ValueError("分鏡缺少完整品牌角色外觀")
    approved = _check_voices(binding.get("voices"))
    speakers = {s["speaker"] for s in plan["scenes"]}
    names = speakers & approved.keys()
    if not names:
        raise ValueError("分鏡缺少品牌角色對白")
    aliases = {r["name_zh"] for r in b["roles"]}
    if speakers & aliases or any(s.casefold() in {"mai", "minh"} and s not in approved for s in speakers):
        raise ValueError("角色說話者請使用固定名稱 Mai 或 Minh")
    for name in names:
        if plan["voice_choices"].get(name) != approved[name]:
            raise ValueError(name + " 的聲線與核准版本不一致")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="command",required=True)
    reg=sub.add_parser("register")
    reg.add_argument("image",type=Path,nargs="?",default=BASE/load_policy()["brand"]["reference_path"])
    reg.add_argument("--confirm-original",action="store_true",required=True)
    voice=sub.add_parser("approve-voices")
    voice.add_argument("--mai",choices=sorted(VOICES),required=True)
    voice.add_argument("--minh",choices=sorted(VOICES),required=True)
    voice.add_argument("--confirm-listened",action="store_true",required=True)
    a=p.parse_args()
    if a.command=="register":
        result=register_reference(a.image,confirmed=a.confirm_original)
    else:
        result=approve_voices({"Mai":a.mai,"Minh":a.minh},listened=a.confirm_listened)
    print(json.dumps(result,ensure_ascii=False,indent=2))
