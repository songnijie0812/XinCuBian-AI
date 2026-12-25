"""Bounded local production memory; feedback is not factual evidence."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
from uuid import uuid4

DEFAULT_MEMORY = Path(__file__).resolve().parent / "data" / "agent_reflections"
LESSONS = {
    "slow_intro": "第一幕以三秒內清楚的生活疑問或動作吸引注意。",
    "weak_ending": "片尾給出具體、經查證的行動重點，不承諾結果。",
    "scene_repetition": "每幕推進情節並更換景別，避免重複畫面。",
    "dialogue_too_long": "精簡每幕越南語台詞，保留事實限定條件。",
    "timing_overrun": "先分配對白時間，避免配音超過預計片長。",
    "voice_mismatch": "維持已試聽核准的角色聲線，逐幕核對說話者。",
    "subtitle_readability": "縮短字幕、保留完整越南文字母和清楚的對照翻譯。",
    "character_drift": "使用同一核准角色參考圖，維持服裝與外觀連續性。",
    "needs_language_review": "請具越南語能力者確認自然度及語意。",
}


def _read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _sha(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _codes(codes):
    if not isinstance(codes, (list, tuple, set)) or any(not isinstance(c, str) or c not in LESSONS for c in codes):
        raise ValueError("未知的品質回饋分類")
    return sorted(set(codes))


def remember(folder, *, memory=DEFAULT_MEMORY, feedback=None, confirmed=False):
    folder, memory = Path(folder), Path(memory)
    receipt = _read(folder / "render_receipt.json")
    approval = _read(folder / "approval.json")
    fingerprint = receipt.get("storyboard_sha256", "")
    if (not re.fullmatch(r"[0-9a-f]{64}", fingerprint)
        or receipt.get("status") != "awaiting_final_video_review"
        or approval.get("sha256") != fingerprint or approval.get("human_confirmed") is not True
        or receipt.get("video") != "video.mp4"
        or receipt.get("sha256") != _sha(folder / "video.mp4")
        or receipt.get("quality_sha256") != _sha(folder / "quality_report.json")):
        raise ValueError("作品或品質報告與製作紀錄不符")
    quality = _codes(_read(folder / "quality_report.json").get("codes"))
    if feedback is not None and not confirmed:
        raise ValueError("人工回饋必須確認")
    memory.mkdir(parents=True, exist_ok=True)
    path = memory / (fingerprint + ".json")
    old = _read(path) if path.exists() else {}
    same_video = old.get("video_sha256") == receipt["sha256"]
    human = _codes(old.get("human", [])) if same_video else []
    if feedback is not None:
        human = _codes(feedback)
    record = {"storyboard_sha256":fingerprint, "video_sha256":receipt["sha256"], "automatic":quality, "human":human}
    temp = memory / (uuid4().hex + ".tmp")
    temp.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(path)
    return record


def lessons_prompt(memory=DEFAULT_MEMORY):
    counts = Counter()
    for path in sorted(Path(memory).glob("*.json")):
        try:
            row = _read(path)
            if path.stem != row.get("storyboard_sha256"):
                continue
            counts.update(set(_codes(row.get("automatic", []))) | set(_codes(row.get("human", []))))
        except (ValueError, TypeError, OSError, AttributeError):
            continue
    ranked = sorted(counts, key=lambda c: (-counts[c], c))[:5]
    if not ranked:
        return ""
    return "\n先前作品品質改善方向（僅創作建議，不是事實證據；不得略過任何查證或審核）：\n" + "\n".join("- "+LESSONS[c] for c in ranked)


def main():
    p = argparse.ArgumentParser(description="離線作品回饋")
    p.add_argument("folder", type=Path)
    p.add_argument("--feedback", nargs="+", choices=sorted(LESSONS), required=True)
    p.add_argument("--confirmed", action="store_true", required=True)
    args = p.parse_args()
    print(json.dumps(remember(args.folder, feedback=args.feedback, confirmed=args.confirmed), ensure_ascii=False, indent=2))
    print(lessons_prompt())


if __name__ == "__main__":
    main()
