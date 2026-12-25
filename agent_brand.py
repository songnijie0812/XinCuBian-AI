"""Register one human-reviewed original fictional brand image, reuse its exact bytes."""
import argparse
import hashlib
import json
from pathlib import Path

from agent_policy import BASE, load_policy

DEFAULT_DIR = BASE / "data" / "agent_brand"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def profile_sha(profile):
    return sha(json.dumps(profile, ensure_ascii=False, sort_keys=True,
                          separators=(",", ":")).encode("utf-8"))


def register_reference(image, folder=DEFAULT_DIR, *, confirmed=False):
    if confirmed is not True:
        raise PermissionError("須先人工確認角色設定及參考圖為原創虛構角色")
    from PIL import Image
    from io import BytesIO
    raw = Path(image).read_bytes()
    if len(raw) > 20 * 1024 * 1024:
        raise ValueError("參考 PNG 不可超過20MB")
    with Image.open(BytesIO(raw)) as im:
        if im.format != "PNG" or max(im.size) > 4096 or min(im.size) < 128:
            raise ValueError("參考圖須為128至4096像素的PNG")
        im.verify()
    profile = load_policy()["brand"]
    binding = {"profile": profile, "profile_sha256": profile_sha(profile),
               "image_sha256": sha(raw)}
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=False)  # never silently replace a brand
    (folder / "reference.png").write_bytes(raw)
    (folder / "manifest.json").write_text(json.dumps(binding, ensure_ascii=False, indent=2),
                                         encoding="utf-8")
    return binding


def reference(folder=DEFAULT_DIR):
    folder = Path(folder)
    profile = load_policy()["brand"]
    try:
        manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
        raw = (folder / "reference.png").read_bytes()
    except (OSError, ValueError) as exc:
        raise ValueError("固定品牌參考圖尚未核准登錄，請先設定品牌角色。") from exc
    expected = {"profile": profile, "profile_sha256": profile_sha(profile),
                "image_sha256": sha(raw)}
    if manifest != expected:
        raise ValueError("品牌設定或參考圖已修改，停止製作。")
    return expected, raw


def check_brand_plan(plan, binding):
    b = load_policy()["brand"]
    if not isinstance(binding, dict) or binding.get("profile") != b or binding.get("profile_sha256") != profile_sha(b):
        raise ValueError("分鏡缺少有效固定品牌設定")
    if b["description"] not in plan["characters"]:
        raise ValueError("分鏡缺少完整品牌角色外觀")
    if b["name_zh"] not in {s["speaker"] for s in plan["scenes"]}:
        raise ValueError("分鏡缺少品牌角色對白，請重新規劃")
    if plan["voice_choices"].get(b["name_zh"]) != b["voice"]:
        raise ValueError("品牌角色聲線不一致")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("image", type=Path)
    p.add_argument("--confirm-original", action="store_true", required=True,
                   help="已檢視品牌設定及原創虛構角色的 PNG")
    a = p.parse_args()
    print(json.dumps(register_reference(a.image, confirmed=a.confirm_original), ensure_ascii=False, indent=2))
