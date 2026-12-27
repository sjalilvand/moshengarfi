"""لایه‌ی FFmpeg: کات/اتصال صحنه‌ها، میکس گویندگان و موسیقی، نرمال‌سازی و خروجی نهایی.

خروجی نهایی در «یک پاس کدگذاری» ساخته می‌شود:
concat صحنه‌ها → حک زیرنویس ASS → میکس صدا (با داکینگ اختیاری) → loudnorm → MP4.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path
from shutil import which

from .config import LOUDNORM_DEFAULTS


class FfmpegError(RuntimeError):
    """خطای اجرای FFmpeg."""


class FfmpegMissingError(FfmpegError):
    """FFmpeg/ffprobe روی PATH نیست."""


def require_ffmpeg() -> None:
    for tool in ("ffmpeg", "ffprobe"):
        if not which(tool):
            raise FfmpegMissingError(
                f"«{tool}» روی PATH نیست. FFmpeg را نصب کنید (https://ffmpeg.org/download.html)"
            )


def run(args: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess:
    require_ffmpeg()
    proc = subprocess.run([str(a) for a in args], cwd=cwd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise FfmpegError(
            "دستور FFmpeg ناموفق بود:\n$ " + " ".join(str(a) for a in args)[:400]
            + "\n" + (proc.stderr or "")[-1800:]
        )
    return proc


def probe(path: Path) -> dict:
    require_ffmpeg()
    proc = subprocess.run(
        ["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path)],
        capture_output=True, text=True,
    )
    if proc.returncode != 0:
        raise FfmpegError(f"ffprobe برای {path} ناموفق بود:\n{proc.stderr[-800:]}")
    return json.loads(proc.stdout or "{}")


def duration_of(path: Path) -> float:
    info = probe(path)
    d = info.get("format", {}).get("duration")
    return float(d) if d else 0.0


def _fmt(n: float) -> str:
    return f"{n:.4f}".rstrip("0").rstrip(".")


def build_aligned_voiceover(vo_files: list[Path], durations: list[float], out_wav: Path) -> Path:
    """چسباندن گویندگان صحنه‌به‌صحنه روی خط‌زمانی ویدیو (کات/پد دقیق به طول هر صحنه)."""
    parts = []
    for i, d in enumerate(durations):
        parts.append(
            f"[{i}:a]aformat=sample_rates=48000:channel_layouts=stereo,"
            f"apad,atrim=0:{_fmt(d)},asetpts=N/SR/TB[p{i}]"
        )
    graph = ";".join(parts) + ";" + "".join(f"[p{i}]" for i in range(len(vo_files))) + \
        f"concat=n={len(vo_files)}:v=0:a=1[vo]"
    args = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error"]
    for f in vo_files:
        args += ["-i", str(f)]
    args += ["-filter_complex", graph, "-map", "[vo]", "-c:a", "pcm_s16le", str(out_wav)]
    run(args)
    return out_wav


def build_final(
    scene_files: list[Path],
    out_path: Path,
    fps: int,
    width: int,
    height: int,
    work_dir: Path,
    vo_files: list[Path] | None = None,
    vo_single: Path | None = None,
    music_path: Path | None = None,
    music_volume: float = 0.25,
    ducking: bool = True,
    loudnorm: dict | None = None,
    ass_path: Path | None = None,
    fonts_dir_path: Path | None = None,
    crf: int = 18,
    echo=print,  # noqa: ANN001
) -> Path:
    """خروجی نهایی MP4: concat + burn subtitle + audio mix + loudnorm (یک پاس)."""
    ln = {**LOUDNORM_DEFAULTS, **(loudnorm or {})}
    n_video = len(scene_files)
    total = sum(duration_of(f) for f in scene_files)

    vo_mode = None
    if vo_files:
        vo_mode = "per_scene"
    elif vo_single is not None:
        vo_mode = "single"

    inputs: list[str] = []
    for f in scene_files:
        inputs += ["-i", str(f.resolve())]
    base_vo = n_video
    if vo_mode == "per_scene":
        for f in vo_files or []:
            inputs += ["-i", str(f.resolve())]
    elif vo_mode == "single":
        inputs += ["-i", str(vo_single.resolve())]
    idx_music = n_video + (len(vo_files) if vo_mode == "per_scene" else (1 if vo_mode == "single" else 0))
    has_music = music_path is not None
    if has_music:
        inputs += ["-i", str(music_path.resolve())]
    silent = (vo_mode is None and not has_music)
    if silent:
        inputs += ["-f", "lavfi", "-i", f"anullsrc=channel_layout=stereo:sample_rate=48000"]

    # --- گراف ویدیو ---
    vparts: list[str] = []
    vparts.append("".join(f"[{i}:v]" for i in range(n_video)) +
                  f"concat=n={n_video}:v=1:a=0[cat]")
    chain = f"[cat]fps={fps},format=yuv420p"
    if ass_path is not None:
        sub_ref = ass_path.name if ass_path.parent == work_dir else str(ass_path)
        fonts_ref = fonts_dir_path.name if fonts_dir_path and fonts_dir_path.parent == work_dir \
            else (str(fonts_dir_path) if fonts_dir_path else "")
        chain += f",subtitles=filename='{sub_ref}'" + (f":fontsdir='{fonts_ref}'" if fonts_ref else "")
    chain += "[vout]"
    vparts.append(chain)

    # --- گراف صدا ---
    apart: list[str] = []
    if vo_mode == "per_scene":
        for i, d in enumerate([duration_of(f) for f in scene_files]):
            apart.append(
                f"[{base_vo + i}:a]aformat=sample_rates=48000:channel_layouts=stereo,"
                f"apad,atrim=0:{_fmt(d)},asetpts=N/SR/TB[p{i}]"
            )
        apart.append("".join(f"[p{i}]" for i in range(n_video)) +
                     f"concat=n={n_video}:v=0:a=1[vo]")
    elif vo_mode == "single":
        apart.append(
            f"[{base_vo}:a]aformat=sample_rates=48000:channel_layouts=stereo,"
            f"apad=whole_dur={_fmt(total)},atrim=0:{_fmt(total)},asetpts=N/SR/TB[vo]"
        )

    if has_music:
        apart.append(
            f"[{idx_music}:a]aformat=sample_rates=48000:channel_layouts=stereo,"
            f"atrim=0:{_fmt(total)},volume={_fmt(music_volume)}[mus]"
        )

    if vo_mode is not None and has_music:
        # [vo] دوبار لازم است (سایدچین + میکس) → با asplit دوقلو می‌شود
        apart.append("[vo]asplit=2[vo1][vo2]")
        if ducking:
            apart.append("[mus][vo1]sidechaincompress=threshold=0.05:ratio=6:attack=180:release=800[musd]")
            apart.append("[vo2][musd]amix=inputs=2:duration=first:normalize=0[mix]")
        else:
            apart.append("[vo2][mus]amix=inputs=2:duration=first:normalize=0[mix]")
        apart.append(
            f"[mix]loudnorm=I={_fmt(ln['i'])}:TP={_fmt(ln['tp'])}:LRA={_fmt(ln['lra'])},"
            "aresample=48000[aout]"
        )
    elif vo_mode is not None:
        apart.append(
            f"[vo]loudnorm=I={_fmt(ln['i'])}:TP={_fmt(ln['tp'])}:LRA={_fmt(ln['lra'])},"
            "aresample=48000[aout]"
        )
    elif has_music:
        apart.append(
            f"[mus]loudnorm=I={_fmt(ln['i'])}:TP={_fmt(ln['tp'])}:LRA={_fmt(ln['lra'])},"
            "aresample=48000[aout]"
        )
    else:
        apart.append(f"[{n_video}:a]atrim=0:{_fmt(total)},asetpts=N/SR/TB[aout]")

    graph = ";".join(vparts + apart)

    args = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error"] + inputs + [
        "-filter_complex", graph,
        "-map", "[vout]", "-map", "[aout]",
        "-c:v", "libx264", "-preset", "medium", "-crf", str(crf),
        "-r", str(fps), "-s", f"{width}x{height}", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
        "-movflags", "+faststart",
        "-t", _fmt(total),
        str(out_path.resolve()),
    ]
    run(args, cwd=work_dir)
    return out_path


def extract_frame(video: Path, t: float, out_png: Path) -> Path:
    run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
         "-ss", _fmt(max(0.0, t)), "-i", str(video), "-frames:v", "1", str(out_png)])
    return out_png
