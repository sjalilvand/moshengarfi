"""مدل استوری‌بورد (فایل YAML) و اعتبارسنجی آن.

استوری‌بورد منبعِ اصلیِ پروژه است: متادیتا، تم بصری، لایه‌ی صدا و فهرست صحنه‌ها.
مسیرهای نسبی (صدا، خروجی) نسبت به پوشه‌ی خودِ فایل YAML حل می‌شوند.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from .config import (
    DEFAULT_FPS,
    DEFAULT_HEIGHT,
    DEFAULT_THEME,
    DEFAULT_WIDTH,
    LOUDNORM_DEFAULTS,
    SCENE_TYPES,
)


class StoryboardError(Exception):
    """خطای ساختار استوری‌بورد با پیام فارسی."""


# فیلدهای اجباری هر نوع صحنه
_REQUIRED_FIELDS: dict[str, tuple[str, ...]] = {
    "title": ("title",),
    "kinetic": ("lines",),
    "features": ("heading", "items"),
    "chart": ("heading", "data"),
    "outro": ("title",),
    "html": ("html_file",),
}

_VALID_FPS = (12, 15, 24, 25, 30, 50, 60)


def _require(cond: Any, msg: str) -> None:  # noqa: ANN401
    if not cond:
        raise StoryboardError(msg)


def _to_float(value: Any, msg: str) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        raise StoryboardError(msg) from None


def _resolve(base: Path, value: Any) -> Path | None:
    """حل مسیر نسبی نسبت به پوشه‌ی استوری‌بورد."""
    if value in (None, ""):
        return None
    p = Path(str(value)).expanduser()
    return p if p.is_absolute() else (base / p)


@dataclass
class Scene:
    """یک صحنه‌ی ویدیو با نوع مشخص و مدت معین."""

    index: int          # از ۱ شروع می‌شود
    type: str
    duration: float     # ثانیه
    raw: dict[str, Any]

    # --- دسترسی‌های تایپ‌دار ---
    @property
    def title(self) -> str:
        return str(self.raw.get("title", ""))

    @property
    def subtitle(self) -> str:
        return str(self.raw.get("subtitle", ""))

    @property
    def badge(self) -> str:
        return str(self.raw.get("badge", ""))

    @property
    def lines(self) -> list[str]:
        return [str(x) for x in self.raw.get("lines", [])]

    @property
    def heading(self) -> str:
        return str(self.raw.get("heading", ""))

    @property
    def items(self) -> list[dict[str, Any]]:
        return list(self.raw.get("items", []))

    @property
    def data(self) -> list[dict[str, Any]]:
        return list(self.raw.get("data", []))

    @property
    def cta(self) -> str:
        return str(self.raw.get("cta", ""))

    @property
    def logo_text(self) -> str:
        return str(self.raw.get("logo", "م"))

    @property
    def voiceover_audio(self) -> Path | None:
        """فایل صوت گویندگانِ این صحنه (اختیاری)."""
        return self.raw.get("_vo_audio")

    @property
    def voiceover_text(self) -> str | None:
        """متن گویندگان این صحنه — برای حالت «زیرنویس از متن»."""
        return self.raw.get("voiceover_text")

    @property
    def emphasize_last(self) -> bool:
        return bool(self.raw.get("emphasize_last", True))

    @property
    def html_file(self) -> Path | None:
        """فایل HTML سفارشی این صحنه (فقط برای نوع html)."""
        v = self.raw.get("_html_file")
        return Path(v) if v else None

    @property
    def auto_motion(self) -> bool:
        """موشن ورود خودکار بلاک‌های اصلی صفحه (پیش‌فرض: روشن)."""
        return bool(self.raw.get("auto_motion", True))


@dataclass
class Storyboard:
    """استوری‌بورد کامل بارگذاری‌شده."""

    path: Path
    title: str
    width: int
    height: int
    fps: int
    theme: dict[str, str]
    audio: dict[str, Any]
    scenes: list[Scene]
    output: Path

    @property
    def total_duration(self) -> float:
        return sum(s.duration for s in self.scenes)

    @property
    def scene_starts(self) -> list[float]:
        starts, acc = [], 0.0
        for s in self.scenes:
            starts.append(acc)
            acc += s.duration
        return starts

    @property
    def voiceover_files(self) -> list[Path] | None:
        """اگر هر صحنه فایل گویندگان خودش را داشته باشد، فهرست آن‌ها."""
        vos = [s.voiceover_audio for s in self.scenes]
        if all(v is not None for v in vos):
            return [v for v in vos if v is not None]
        return None

    @classmethod
    def load(cls, path: str | Path) -> "Storyboard":
        src = Path(path).expanduser().resolve()
        _require(src.is_file(), f"فایل استوری‌بورد پیدا نشد: {src}")
        try:
            data = yaml.safe_load(src.read_text(encoding="utf-8")) or {}
        except yaml.YAMLError as exc:
            raise StoryboardError(f"فایل YAML نامعتبر است: {exc}") from None

        _require(isinstance(data, dict), "ساختار ریشه‌ی YAML باید یک نگاشت (dict) باشد.")

        base = src.parent

        # --- meta ---
        meta: dict[str, Any] = data.get("meta") or {}
        width = int(meta.get("width", DEFAULT_WIDTH))
        height = int(meta.get("height", DEFAULT_HEIGHT))
        fps = int(meta.get("fps", DEFAULT_FPS))
        _require(width >= 200 and height >= 200, "ابعاد (width/height) باید حداقل ۲۰۰ پیکسل باشند.")
        _require(fps in _VALID_FPS, f"fps باید یکی از {_VALID_FPS} باشد.")

        # --- theme ---
        theme = {**DEFAULT_THEME, **(meta.get("theme") or {})}
        theme = {k: str(v) for k, v in theme.items()}

        # --- صدا ---
        audio_in: dict[str, Any] = data.get("audio") or {}
        audio: dict[str, Any] = {
            "voiceover": _resolve(base, audio_in.get("voiceover")),
            "music": _resolve(base, audio_in.get("music")),
            "music_volume": float(audio_in.get("music_volume", 0.25)),
            "ducking": bool(audio_in.get("ducking", True)),
            "loudnorm": {**LOUDNORM_DEFAULTS, **(audio_in.get("loudnorm") or {})},
        }
        _require(0.0 < audio["music_volume"] <= 1.5, "music_volume باید بین 0 و 1.5 باشد.")

        # --- صحنه‌ها ---
        scenes_in = data.get("scenes")
        _require(isinstance(scenes_in, list) and len(scenes_in) > 0,
                 "بخش «scenes» باید فهرستی با حداقل یک صحنه باشد.")
        _require(len(scenes_in) <= 12, "حداکثر ۱۲ صحنه پشتیبانی می‌شود.")

        scenes: list[Scene] = []
        per_scene_vo = 0
        for i, raw in enumerate(scenes_in, start=1):
            _require(isinstance(raw, dict), f"صحنه #{i} باید یک نگاشت باشد.")
            stype = str(raw.get("type", "")).strip()
            _require(stype in SCENE_TYPES,
                     f"صحنه #{i}: نوع «{stype or 'نامشخص'}» معتبر نیست؛ انواع مجاز: {', '.join(SCENE_TYPES)}")
            missing = [f for f in _REQUIRED_FIELDS[stype] if not raw.get(f)]
            _require(not missing,
                     f"صحنه #{i} از نوع «{stype}» این فیلدها را ندارد: {', '.join(missing)}")
            dur = _to_float(raw.get("duration"), f"صحنه #{i}: «duration» باید عدد بر حسب ثانیه باشد.")
            _require(0.5 <= dur <= 60.0, f"صحنه #{i}: duration باید بین ۰.۵ تا ۶۰ ثانیه باشد.")

            if stype == "kinetic":
                _require(len(raw["lines"]) >= 1, f"صحنه #{i}: «lines» حداقل یک خط لازم دارد.")
            if stype == "features":
                _require(all(isinstance(it, dict) and it.get("title") for it in raw["items"]),
                         f"صحنه #{i}: هر آیتم features باید نگاشت با فیلد «title» باشد.")
            if stype == "chart":
                _require(len(raw["data"]) >= 2, f"صحنه #{i}: نمودار حداقل به دو داده نیاز دارد.")
                _require(all(isinstance(d, dict) and "label" in d and "value" in d for d in raw["data"]),
                         f"صحنه #{i}: هر داده نمودار باید نگاشت با «label» و «value» باشد.")

            hf_path: Path | None = None
            if stype == "html":
                hf_path = _resolve(base, raw["html_file"])
                _require(hf_path is not None and hf_path.is_file(),
                         f"صحنه #{i}: فایل HTML سفارشی پیدا نشد: {hf_path}")

            sc = Scene(index=i, type=stype, duration=dur, raw=dict(raw))
            if hf_path is not None:
                sc.raw["_html_file"] = str(hf_path)
            vo = _resolve(base, raw.get("voiceover"))
            if vo is not None:
                _require(vo.is_file(), f"صحنه #{i}: فایل گویندگان پیدا نشد: {vo}")
                sc.raw["_vo_audio"] = vo
                per_scene_vo += 1
            scenes.append(sc)

        _require(per_scene_vo in (0, len(scenes)),
                 "گویندگانِ صحنه‌به‌صحنه باید برای «همه‌ی صحنه‌ها» تعریف شود یا هیچ‌کدام "
                 "(به‌جای آن از audio.voiceover برای یک فایل سراسری استفاده کنید).")

        out = _resolve(base, meta.get("output")) or (base / "output" / f"{src.stem}.mp4")
        title = str(meta.get("title") or src.stem)

        return cls(path=src, title=title, width=width, height=height, fps=fps,
                   theme=theme, audio=audio, scenes=scenes, output=out)
