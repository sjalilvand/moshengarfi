"""تست‌های لایه‌ی FFmpeg (نیازمند ffmpeg/ffprobe روی PATH)."""
import shutil
from pathlib import Path

import pytest

from moshengarfi import ffmpeg_ops as ff

pytestmark = pytest.mark.skipif(
    shutil.which("ffmpeg") is None, reason="FFmpeg نصب نیست"
)


def _make_clip(path: Path, sec: float, tmp_path: Path, color: str) -> Path:
    ff.run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "lavfi", "-i", f"color=c={color}:s=320x568:d={sec}:r=12",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", str(path),
    ])
    return path


def test_probe_and_duration(tmp_path):
    clip = _make_clip(tmp_path / "a.mp4", 2.0, tmp_path, "navy")
    assert abs(ff.duration_of(clip) - 2.0) < 0.2
    info = ff.probe(clip)
    assert info["streams"][0]["codec_type"] == "video"


def test_build_final_silent_with_subs(tmp_path):
    clips = [
        _make_clip(tmp_path / f"s{i}.mp4", 1.5, tmp_path, c)
        for i, c in enumerate(["navy", "teal", "navy"])
    ]
    from moshengarfi.subs import Cue, build_ass

    cues = [Cue(0.2, 1.2, "سلام"), Cue(1.7, 3.0, "دنیا")]
    ass = tmp_path / "subs.ass"
    build_ass(cues, ass, width=320, height=568)
    fonts = tmp_path / "fonts"
    fonts.mkdir()
    out = tmp_path / "out.mp4"
    ff.build_final(
        clips, out, fps=12, width=320, height=568, work_dir=tmp_path,
        ass_path=ass, fonts_dir_path=fonts, crf=28,
    )
    assert abs(ff.duration_of(out) - 4.5) < 0.4
    # استریم صوتی بی‌صدا هم باید وجود داشته باشد
    info = ff.probe(out)
    kinds = {s["codec_type"] for s in info["streams"]}
    assert kinds == {"video", "audio"}


def test_build_final_with_music(tmp_path):
    clip = _make_clip(tmp_path / "s1.mp4", 2.0, tmp_path, "navy")
    ff.run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
        "-c:a", "pcm_s16le", str(tmp_path / "music.wav"),
    ])
    out = tmp_path / "out.mp4"
    ff.build_final(
        [clip], out, fps=12, width=320, height=568, work_dir=tmp_path,
        music_path=tmp_path / "music.wav", music_volume=0.2, ducking=False, crf=28,
    )
    info = ff.probe(out)
    audio = [s for s in info["streams"] if s["codec_type"] == "audio"]
    assert audio and audio[0]["sample_rate"] == "48000"


def test_build_final_ducking_uses_vo_twice(tmp_path):
    """مسیر داکینگ: [vo] هم برای sidechain و هم برای amix لازم است (asplit)."""
    clip = _make_clip(tmp_path / "s1.mp4", 2.0, tmp_path, "teal")
    ff.run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "lavfi", "-i", "sine=frequency=300:duration=2",
        "-c:a", "pcm_s16le", str(tmp_path / "vo.wav"),
    ])
    ff.run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
        "-c:a", "pcm_s16le", str(tmp_path / "music.wav"),
    ])
    out = tmp_path / "out.mp4"
    ff.build_final(
        [clip], out, fps=12, width=320, height=568, work_dir=tmp_path,
        vo_single=tmp_path / "vo.wav",
        music_path=tmp_path / "music.wav", music_volume=0.3, ducking=True, crf=28,
    )
    info = ff.probe(out)
    audio = [s for s in info["streams"] if s["codec_type"] == "audio"]
    assert audio


def test_extract_frame(tmp_path):
    clip = _make_clip(tmp_path / "a.mp4", 2.0, tmp_path, "teal")
    frame = ff.extract_frame(clip, 1.0, tmp_path / "f.png")
    assert frame.exists() and frame.stat().st_size > 0
