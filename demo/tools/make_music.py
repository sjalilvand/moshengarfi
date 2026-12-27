#!/usr/bin/env python3
"""سنتز یک موسیقی پس‌زمینه‌ی ملایم (پد آمبیانت) برای دمو — بدون هیچ فایل خارجی.

کورد پروگرشن Am → F → C → G با سینوس‌ها و هارمونیک‌های نرم؛ خروجی:
theme.wav و نسخه‌ی فشرده‌ی theme.m4a (AAC).
"""
import math
import subprocess
import sys
from pathlib import Path

import numpy as np

SR = 44100
CHORDS = [
    [220.00, 261.63, 329.63],   # A3 C4 E4  (Am)
    [174.61, 220.00, 261.63],   # F3 A3 C4  (F)
    [130.81, 261.63, 329.63],   # C3 C4 E4  (C)
    [196.00, 246.94, 293.66],   # G3 B3 D4  (G)
]
CHORD_SEC = 4.0


def synth(total_sec: float) -> np.ndarray:
    n = int(total_sec * SR)
    t = np.arange(n) / SR
    left = np.zeros(n)
    right = np.zeros(n)
    n_chords = int(math.ceil(total_sec / CHORD_SEC))
    for k in range(n_chords):
        freqs = CHORDS[k % len(CHORDS)]
        start = k * CHORD_SEC
        i0 = int(start * SR)
        i1 = min(n, int((start + CHORD_SEC) * SR))
        if i1 <= i0:
            break
        tt = t[i0:i1] - start
        # پوش صاف: اوج میانه‌ی کورد، اتصال نرم به بعدی
        env = np.clip(tt / 1.2, 0, 1) * np.clip((CHORD_SEC - tt) / 1.2, 0, 1)
        env = env ** 1.5
        for ch, freq in enumerate(freqs):
            for mult, amp in [(1.0, 1.0), (2.0, 0.32), (3.0, 0.12)]:
                f = freq * mult
                detune = 1.0 + (0.0012 if ch % 2 else -0.0012)
                wave = amp * np.sin(2 * np.pi * f * detune * tt + ch)
                pan = 0.5 + 0.18 * math.sin(ch * 2.1)
                left[i0:i1] += wave * (1 - pan) * env
                right[i0:i1] += wave * pan * env
    peak = max(1e-9, np.max(np.abs(left)), np.max(np.abs(right)))
    gain = 0.18 / peak  # بلندی هدف: خیلی زیر گفتار
    return np.stack([left * gain, right * gain], axis=1)


def main() -> None:
    total = float(sys.argv[1]) if len(sys.argv) > 1 else 60.0
    out_dir = Path(__file__).resolve().parent.parent / "assets" / "music"
    out_dir.mkdir(parents=True, exist_ok=True)
    wav = out_dir / "theme.wav"
    audio = synth(total)
    pcm = (np.clip(audio, -1, 1) * 32767).astype("<i2")
    import wave

    with wave.open(str(wav), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    m4a = out_dir / "theme.m4a"
    subprocess.run(
        ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
         "-i", str(wav), "-c:a", "aac", "-b:a", "128k", str(m4a)],
        check=True,
    )
    wav.unlink()
    print(f"✔ {m4a} ({m4a.stat().st_size / 1e6:.2f}MB)")


if __name__ == "__main__":
    main()
