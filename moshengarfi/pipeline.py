"""هماهنگ‌کننده‌ی پایپ‌لاین: صحنه‌ها → رندر → زیرنویس → میکس → خروجی نهایی.

این کلاس هم از CLI و هم به‌عنوان API پایتون استفاده می‌شود:

    from moshengarfi import Storyboard
    from moshengarfi.pipeline import Renderer

    out = Renderer("demo/storyboard.yaml", engine="auto").render()
"""
from __future__ import annotations

import shutil
from pathlib import Path

from . import ffmpeg_ops as ff
from . import render_hyper
from . import subs as subs_mod
from .config import fonts_dir
from .scenes import build_all
from .storyboard import Storyboard


class Renderer:
    """اجرای کامل پایپ‌لاین تولید ویدیو از یک استوری‌بورد."""

    def __init__(
        self,
        storyboard: Storyboard | str | Path,
        out_path: str | Path | None = None,
        engine: str = "auto",            # auto | hyperframes | builtin
        quality: str = "delivery",       # draft | standard | looks | delivery
        crf: int = 18,
        workers: int = 1,
        sub_source: str = "auto",        # auto | whisper | script | none
        whisper_model: str = "small",
        whisper_language: str = "fa",
        whisper_download_root: str | None = None,
        no_subs: bool = False,
        keep_temp: bool = False,
        reuse_scenes: bool = False,
        echo=print,  # noqa: ANN001
    ):
        self.sb = storyboard if isinstance(storyboard, Storyboard) else Storyboard.load(storyboard)
        self.out_path = Path(out_path) if out_path else self.sb.output
        self.engine = engine
        self.quality = quality
        self.crf = crf
        self.workers = workers
        self.sub_source = sub_source
        self.whisper_model = whisper_model
        self.whisper_language = whisper_language
        self.whisper_download_root = whisper_download_root
        self.no_subs = no_subs
        self.keep_temp = keep_temp
        self.reuse_scenes = reuse_scenes
        self.echo = echo
        self._vo_files: list[Path] | None = None

    # ---------------- موتور رندر ----------------
    def _resolve_engine(self) -> str:
        if self.engine == "builtin":
            return "builtin"
        if self.engine == "hyperframes":
            render_hyper.ensure_hyperframes(self.echo)
            return "hyperframes"
        # auto: اول HyperFrames؛ در نبود Node/نصب ناموفق → موتور داخلی
        try:
            render_hyper.ensure_hyperframes(self.echo)
            return "hyperframes"
        except Exception as exc:  # noqa: BLE001
            self.echo(f"⚠ HyperFrames در دسترس نیست ({exc})")
            self.echo("→ رندر با موتور داخلی (بدون نیاز به Node.js) انجام می‌شود.")
            return "builtin"

    # ---------------- زیرنویس ----------------
    def _build_cues(self, work_dir: Path) -> tuple[list, Path | None]:
        """ساخت کیوهای زیرنویس؛ خروجی: (cues, مسیر ass یا None)."""
        sb, echo = self.sb, self.echo
        vo_path: Path | None = None
        if self._vo_files is None:
            self._vo_files = sb.voiceover_files
        if self._vo_files:
            vo_path = ff.build_aligned_voiceover(
                self._vo_files, [s.duration for s in sb.scenes], work_dir / "vo_aligned.wav"
            )
        elif sb.audio.get("voiceover"):
            vo_path = Path(sb.audio["voiceover"])

        cues: list = []
        if self.sub_source == "whisper":
            if vo_path is None:
                echo("⚠ در استوری‌بورد فایل گفتاری تعریف نشده؛ زیرنویس ساخته نشد.")
            else:
                result = subs_mod.transcribe(
                    vo_path, self.whisper_model, self.whisper_language,
                    self.whisper_download_root, echo=echo,
                )
                cues = subs_mod.cues_from_whisper(result)
                echo(f"زیرنویس Whisper: {len(cues)} کیو.")
        elif self.sub_source == "script":
            cues = subs_mod.cues_from_script(sb)
            echo(f"زیرنویس از متن استوری‌بورد (زمان‌بندی تقریبی): {len(cues)} کیو.")
        else:  # auto
            if vo_path is not None:
                try:
                    result = subs_mod.transcribe(
                        vo_path, self.whisper_model, self.whisper_language,
                        self.whisper_download_root, echo=echo,
                    )
                    cues = subs_mod.cues_from_whisper(result)
                    echo(f"زیرنویس Whisper: {len(cues)} کیو.")
                except ImportError as exc:
                    echo(str(exc))
            if not cues:
                cues = subs_mod.cues_from_script(sb)
                echo(f"زیرنویس از متن استوری‌بورد (زمان‌بندی تقریبی): {len(cues)} کیو.")

        if not cues:
            return [], None

        srt_path = self.out_path.with_suffix(".srt")
        max_line = max(10, round(sb.width * 30 / 1080))
        subs_mod.write_srt(cues, srt_path, max_line=max_line)
        echo(f"فایل SRT: {srt_path}")

        ass_path = work_dir / "subs.ass"
        subs_mod.build_ass(cues, ass_path, width=sb.width, height=sb.height)

        fonts_dst = work_dir / "fonts"
        fonts_dst.mkdir(exist_ok=True)
        for f in fonts_dir().glob("*.ttf"):
            shutil.copy2(f, fonts_dst / f.name)
        return cues, ass_path

    # ---------------- اجرای کامل ----------------
    def render(self) -> Path:
        sb, echo = self.sb, self.echo
        out = self.out_path.resolve()
        out.parent.mkdir(parents=True, exist_ok=True)
        work_dir = out.parent / "tmp_render"
        work_dir.mkdir(parents=True, exist_ok=True)

        self._vo_files = sb.voiceover_files
        vo_single = None if self._vo_files else (
            Path(sb.audio["voiceover"]) if sb.audio.get("voiceover") else None
        )

        echo(f"پروژه: «{sb.title}» — {len(sb.scenes)} صحنه، "
             f"{sb.total_duration:.1f} ثانیه، {sb.width}×{sb.height} @ {sb.fps}fps")

        echo("۱/۵ ساخت صحنه‌های کدمحور از استوری‌بورد…")
        htmls = build_all(sb)

        engine = self._resolve_engine()
        if engine == "builtin" and any(sc.type == "html" for sc in sb.scenes):
            raise RuntimeError(
                "صحنه‌های نوع «html» فقط با موتور HyperFrames رندر می‌شوند. "
                "Node.js نسخه ۲۲ به بالا را نصب کنید (یا MOSHENGARFI_HF_BIN را تنظیم کنید) "
                "تا موتور خودکار فعال شود؛ --engine builtin برای صحنه‌ی HTML سفارشی کار نمی‌کند."
            )
        scene_files: list[Path] = []
        for sc, html in zip(sb.scenes, htmls):
            target = work_dir / f"scene_{sc.index:02d}.mp4"
            if self.reuse_scenes and target.exists():
                try:
                    if abs(ff.duration_of(target) - sc.duration) < 0.4:
                        echo(f"۲/۵ صحنه {sc.index}/{len(sb.scenes)} از رندر قبلی استفاده می‌شود ({sc.type})…")
                        scene_files.append(target)
                        continue
                except Exception:  # noqa: BLE001
                    pass  # فایل خراب است → رندر دوباره
            echo(f"۲/۵ رندر صحنه {sc.index}/{len(sb.scenes)} ({sc.type}) با موتور {engine}…")
            if engine == "hyperframes":
                render_hyper.render_scene(
                    html, f"scene_{sc.index:02d}", target, sb.fps,
                    work_dir, quality=self.quality, workers=self.workers, echo=echo,
                )
            else:
                from . import render_builtin  # ایمپورت دیرهنگام: Pillow فقط برای موتور داخلی
                render_builtin.render_scene_video(sb, sc, target, work_dir, echo=echo)
            scene_files.append(target)

        cues: list = []
        ass_path: Path | None = None
        if not self.no_subs and self.sub_source != "none":
            echo("۳/۵ زیرنویس فارسی…")
            cues, ass_path = self._build_cues(work_dir)

        echo("۴/۵ اتصال صحنه‌ها، میکس صدا و نرمال‌سازی با FFmpeg…")
        ff.build_final(
            scene_files, out, sb.fps, sb.width, sb.height, work_dir,
            vo_files=self._vo_files,
            vo_single=vo_single,
            music_path=sb.audio.get("music"),
            music_volume=sb.audio["music_volume"],
            ducking=sb.audio["ducking"],
            loudnorm=sb.audio["loudnorm"],
            ass_path=ass_path,
            fonts_dir_path=(work_dir / "fonts") if ass_path else None,
            crf=self.crf,
            echo=echo,
        )

        if not self.keep_temp:
            shutil.rmtree(work_dir, ignore_errors=True)

        dur = ff.duration_of(out)
        size_mb = out.stat().st_size / 1e6
        echo("۵/۵ انجام شد.")
        echo(f"   خروجی نهایی: {out}")
        echo(f"   مدت: {dur:.1f} ثانیه | حجم: {size_mb:.1f}MB | "
             f"موتور: {engine} | زیرنویس: {'حک‌شده + SRT' if cues else 'بدون زیرنویس'}")
        return out
