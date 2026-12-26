"""GitHub-hosted private draft runner. Does not upload to YouTube or approve content."""
import argparse
import json
import os
from pathlib import Path

from agent_brand import approved_reference, reference, _check_voices
from agent_check import environment
from agent_scheduler import tick, status
from agent_production import write_json

BASE = Path(__file__).resolve().parent


def restore_voice(approval_path, folder):
    """Transfer the exact previously approved voice binding, not a new approval."""
    binding, _ = reference(folder)
    expected = json.loads(Path(approval_path).read_text(encoding="utf-8"))
    if set(expected) != {"profile_sha256", "image_sha256", "voices"}:
        raise ValueError("聲線核准資料格式異常")
    if any(expected[k] != binding[k] for k in ("profile_sha256", "image_sha256")):
        raise ValueError("已核准聲線與目前品牌版本不同")
    _check_voices(expected["voices"])
    marker = Path(folder) / "approved_voices.json"
    if marker.exists():
        if json.loads(marker.read_text(encoding="utf-8")) != expected:
            raise ValueError("本機聲線核准不同；不可覆寫")
    else:
        write_json(marker, expected)
    approved_reference(folder)


def run(base=BASE, *, live=False, environ=None):
    env = os.environ if environ is None else environ
    if live:
        if (env.get("GITHUB_ACTIONS") != "true" or
                env.get("XINCUBIAN_PRIVATE_REPO") != "true" or
                env.get("GITHUB_RUN_ATTEMPT") != "1"):
            raise PermissionError("正式雲端執行僅允許私人 GitHub Actions 首次執行")
        if not env.get("OPENAI_API_KEY", "").strip():
            raise ValueError("請設定 Actions secret OPENAI_API_KEY")
        if not environment(base):
            raise ValueError("雲端依賴未準備完成")
        restore_voice(base / "cloud_voice_approval.json", base / "data" / "agent_brand" / "human_v1")
        write_json(base / "data" / "cloud_state.json", {"version": 1})
        result = tick(base, live=True)
        status(base)
        return result
    # Only the scheduled entry point is exercised; no credentials or writes.
    tick(base, live=False)
    status(base)
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    try:
        raise SystemExit(run(live=parser.parse_args().live))
    except (OSError, ValueError, PermissionError, TypeError, KeyError) as exc:
        print("雲端執行停止：" + type(exc).__name__ + "；請確認環境與核准紀錄。")
        raise SystemExit(2)
