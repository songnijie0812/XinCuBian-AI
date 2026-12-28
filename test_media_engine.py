"""Offline tests for media_engine motion upgrades.

Synthetic fixtures only: generated images/wav and a sine-tone BGM.
No paid API calls, no network.
"""

import json
import math
import shutil
import struct
import subprocess
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

import media_engine
from media_engine import bgm_path, compose, ken_burns_filter


def _ffmpeg_available():
    try:
        media_engine.ffmpeg()
        return True
    except Exception:
        return shutil.which("ffmpeg") is not None


def _write_wav(path, seconds=1.2, rate=24000, freq=440):
    frames = b"".join(
        struct.pack("<h", int(8000 * math.sin(2 * math.pi * freq * i / rate)))
        for i in range(int(seconds * rate))
    )
    with wave.open(str(path), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(rate)
        f.writeframes(frames)


class FilterTests(unittest.TestCase):
    def test_ken_burns_alternates_motion(self):
        filters = [
            ken_burns_filter(i, 3.0, 24, (720, 1280)) for i in range(4)
        ]
        self.assertIn("zoompan", filters[0])
        self.assertIn("1+0.12*on/72", filters[0])       # zoom in
        self.assertIn("(iw-iw/zoom)*on/72", filters[1])  # pan right
        self.assertIn("1.12-0.12*on/72", filters[2])      # zoom out
        self.assertIn("(1-on/72)", filters[3])            # pan left
        for f in filters:
            self.assertIn("scale=1440:2560", f)  # 2x intermediate, less jitter
            self.assertIn("s=720x1280", f)

    def test_bgm_path_env_override(self):
        with tempfile.TemporaryDirectory() as tmp:
            bgm = Path(tmp) / "music.mp3"
            bgm.write_bytes(b"fake")
            with patch.dict("os.environ", {"NEW_NEIGHBOR_BGM": str(bgm)}):
                self.assertEqual(bgm_path(), bgm)
            with patch.dict("os.environ", {"NEW_NEIGHBOR_BGM": ""}):
                # Repo has no assets/bgm.mp3 by default.
                self.assertIsNone(bgm_path(Path(tmp)))


@unittest.skipUnless(_ffmpeg_available(), "ffmpeg not available")
class ComposeSmokeTests(unittest.TestCase):
    def setUp(self):
        # imageio-ffmpeg may be absent in CI; fall back to system ffmpeg.
        try:
            media_engine.ffmpeg()
        except Exception:
            patcher = patch.object(
                media_engine, "ffmpeg", lambda: shutil.which("ffmpeg")
            )
            patcher.start()
            self.addCleanup(patcher.stop)

    def _make_plan(self, folder, scenes=2):
        from PIL import Image, ImageDraw

        plan_scenes = []
        for i in range(1, scenes + 1):
            img = Image.new("RGB", (720, 1280), (40 * i, 120, 200 - 30 * i))
            d = ImageDraw.Draw(img)
            d.ellipse([260, 440, 460, 640], fill=(255, 220, 120))
            img.save(folder / f"scene_{i:02}.png")
            _write_wav(folder / f"voice_{i:02}.wav", freq=330 + 110 * i)
            plan_scenes.append(
                {
                    "id": i,
                    "start": (i - 1) * 2,
                    "end": i * 2,
                    "dialogue": "Xin chào các bạn",
                    "zh": "大家好",
                    "speaker": "A",
                    "visual": "test",
                }
            )
        return {"characters": "test", "scenes": plan_scenes}

    def _duration(self, path):
        out = subprocess.run(
            [
                "ffprobe", "-v", "error", "-show_entries", "format=duration",
                "-of", "json", str(path),
            ],
            capture_output=True, text=True, check=True,
        )
        return float(json.loads(out.stdout)["format"]["duration"])

    def test_compose_with_motion_and_captions(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            plan = self._make_plan(folder)
            with patch.dict("os.environ", {"NEW_NEIGHBOR_BGM": ""}):
                out, seconds = compose(folder, plan, demo=True, mode="快速")
            self.assertTrue(out.is_file())
            self.assertGreater(out.stat().st_size, 0)
            self.assertAlmostEqual(self._duration(out), seconds, delta=0.6)
            timeline = json.loads(
                (folder / "actual_timeline.json").read_text(encoding="utf-8")
            )
            self.assertEqual(len(timeline), 2)

    def test_compose_with_bgm_ducking(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            plan = self._make_plan(folder, scenes=1)
            bgm = folder / "bgm.mp3"
            subprocess.run(
                [
                    shutil.which("ffmpeg"), "-y", "-f", "lavfi",
                    "-i", "sine=frequency=220:duration=6",
                    "-codec:a", "libmp3lame", str(bgm),
                ],
                capture_output=True, check=True,
            )
            with patch.dict(
                "os.environ", {"NEW_NEIGHBOR_BGM": str(bgm)}
            ):
                out, seconds = compose(folder, plan, demo=True, mode="快速")
            self.assertTrue(out.is_file())
            self.assertAlmostEqual(self._duration(out), seconds, delta=0.6)


if __name__ == "__main__":
    unittest.main()
