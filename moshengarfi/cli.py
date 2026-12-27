"""رابط خط فرمان «موشن‌گرفی»."""
from __future__ import annotations

import shutil
import sys
from importlib.metadata import version as _pkg_version
from pathlib import Path

import click

from .config import VERSION

INIT_TEMPLATE = """\
version: 1
meta:
  title: «عنوان ویدیو»
  output: output/{name}.mp4
  width: 1080        # عمودی — اینستاگرام/ریلز/شورتس
  height: 1920
  fps: 30
  theme:             # سبک «مینیمال تخت»
    bg: "#0B1220"
    text: "#F8FAFC"
    accent: "#2DD4BF"
    muted: "#94A3B8"
    card: "#131C2E"
    accent_soft: "#12312F"

audio:
  # voiceover: assets/voiceover/narration.wav   # یک فایل گفتار سراسری
  music: assets/music/theme.m4a                # اختیاری
  music_volume: 0.25
  ducking: true          # کم‌شدن خودکار موسیقی زیر گفتار
  loudnorm: {{ i: -16.0, tp: -1.5, lra: 11.0 }}

scenes:
  - type: title
    duration: 4.5
    badge: معرفی
    title: عنوان بزرگ شما
    subtitle: یک جمله‌ی توضیحی کوتاه
    # voiceover: assets/voiceover/vo_01.wav       # گویندگانِ صحنه‌به‌صحنه
    # voiceover_text: متن گویندگان این صحنه       # برای زیرنویس بدون ASR

  - type: kinetic
    duration: 5.0
    lines:
      - جمله‌ی اول متن کینتیک
      - جمله‌ی دوم
      - جمله‌ی پایانی تأکیدی

  - type: features
    duration: 8.0
    heading: چرا این محصول؟
    items:
      - title: ویژگی اول
        desc: توضیح کوتاه در یک خط
      - title: ویژگی دوم
        desc: توضیح کوتاه در یک خط
      - title: ویژگی سوم
        desc: توضیح کوتاه در یک خط

  - type: chart
    duration: 6.0
    heading: مقایسه‌ی سرعت
    data:
      - {{ label: روش قبلی, value: 48, unit: ساعت }}
      - {{ label: روش جدید, value: 15, unit: دقیقه, highlight: true }}

  # صحنه‌ی HTML سفارشی — طراحی خودتان را بدهید (فقط با موتور HyperFrames):
  # - type: html
  #   duration: 8.0
  #   html_file: my-design.html     # مسیر نسبت به همین فایل YAML
  #   auto_motion: true             # ورود پله‌ای خودکار بلاک‌ها با GSAP

  - type: outro
    duration: 4.5
    title: همین حالا شروع کن
    subtitle: متن بنویس؛ بقیه‌اش با ما
    cta: yourwebsite.example
"""


@click.group()
@click.version_option(VERSION, "-V", "--version", prog_name="moshengarfi")
def main() -> None:
    """موشن‌گرفی — از استوری‌بورد YAML تا ویدیوی عمودی 1080×1920
    با HyperFrames + FFmpeg + Whisper."""


@main.command()
@click.argument("path", type=click.Path())
def init(path: str) -> None:
    """ساخت پروژه‌ی جدید در پوشه‌ی PATH با استوری‌بورد نمونه."""
    root = Path(path)
    if root.exists() and any(root.iterdir()):
        raise click.ClickException(f"پوشه‌ی «{root}» خالی نیست.")
    (root / "assets" / "voiceover").mkdir(parents=True, exist_ok=True)
    (root / "assets" / "music").mkdir(parents=True, exist_ok=True)
    (root / "output").mkdir(exist_ok=True)
    (root / "storyboard.yaml").write_text(
        INIT_TEMPLATE.format(name=root.name), encoding="utf-8"
    )
    click.echo(f"✔ پروژه‌ی «{root.name}» ساخته شد:")
    click.echo(f"   {root}/storyboard.yaml   ← استوری‌بورد را ویرایش کنید")
    click.echo(f"   {root}/assets/voiceover  ← گفتار (اختیاری)")
    click.echo(f"   {root}/assets/music      ← موسیقی (اختیاری)")
    click.echo("رندر:")
    click.echo(f"   moshengarfi render {root}/storyboard.yaml")


@main.command()
@click.argument("storyboard", type=click.Path(exists=True))
@click.option("--out", "-o", "out", type=click.Path(), default=None, help="مسیر MP4 نهایی")
@click.option("--engine", type=click.Choice(["auto", "hyperframes", "builtin"]), default="auto",
              help="موتور رندر صحنه (پیش‌فرض: HyperFrames، در نبود Node → داخلی)")
@click.option("--quality", type=click.Choice(["draft", "standard", "looks", "delivery"]),
              default="delivery", help="کیفیت رندر HyperFrames")
@click.option("--crf", type=int, default=18, help="کیفیت کدگذاری نهایی (کمتر = بهتر)")
@click.option("--workers", type=int, default=1, help="ورکرهای موازی HyperFrames")
@click.option("--sub-source", type=click.Choice(["auto", "whisper", "script", "none"]),
              default="auto", help="منبع زمان‌بندی زیرنویس")
@click.option("--whisper-model", default="small",
              help="مدل Whisper: tiny|base|small|medium|large|turbo")
@click.option("--language", "whisper_language", default="fa", help="زبان گفتار")
@click.option("--keep-temp", is_flag=True, help="نگه‌داشتن فایل‌های میانی")
@click.option("--reuse-scenes", is_flag=True,
              help="استفاده‌ی مجدد از صحنه‌های رندرشده‌ی قبلی (اگر مدت‌شان یکسان باشد)")
def render(storyboard: str, out, engine, quality, crf, workers,
           sub_source, whisper_model, whisper_language, keep_temp, reuse_scenes) -> None:  # noqa: ANN001
    """رندر کامل ویدیو از فایل استوری‌بورد."""
    from .pipeline import Renderer  # ایمپورت دیرهنگام برای سرعت CLI

    try:
        result = Renderer(
            storyboard, out_path=out, engine=engine, quality=quality, crf=crf,
            workers=workers, sub_source=sub_source, whisper_model=whisper_model,
            whisper_language=whisper_language, keep_temp=keep_temp,
            reuse_scenes=reuse_scenes, echo=click.echo,
        ).render()
    except Exception as exc:  # noqa: BLE001
        raise click.ClickException(str(exc)) from exc
    click.echo("")
    click.echo(f"🎬 {result}")


@main.command()
@click.argument("audio", type=click.Path(exists=True))
@click.option("--model", "-m", "model", default="small",
              help="مدل Whisper: tiny|base|small|medium|large|turbo")
@click.option("--language", "-l", "language", default="fa", help="زبان گفتار")
@click.option("--only", type=click.Choice(["srt", "ass"]), default=None,
              help="فقط یکی از دو خروجی")
@click.option("--download-root", default=None, help="پوشه‌ی کش مدل‌های Whisper")
def subtitles(audio: str, model, language, only, download_root) -> None:  # noqa: ANN001
    """استخراج زمان‌بندی گفتار با Whisper و ساخت SRT + ASS فارسی."""
    from . import subs as subs_mod

    src = Path(audio)
    result = subs_mod.transcribe(src, model, language, download_root, echo=click.echo)
    cues = subs_mod.cues_from_whisper(result)
    if not cues:
        raise click.ClickException("هیچ گفتاری شناسایی نشد.")
    click.echo(f"→ {len(cues)} کیو شناسایی شد.")
    if only in (None, "srt"):
        p = subs_mod.write_srt(cues, src.with_suffix(".srt"))
        click.echo(f"✔ {p}")
    if only in (None, "ass"):
        p = subs_mod.build_ass(cues, src.with_suffix(".ass"))
        click.echo(f"✔ {p}")


def _ok(flag: bool) -> str:
    return "✔" if flag else "✗"


@main.command()
def doctor() -> None:
    """بررسی آماده‌بودن همه‌ی ابزارهای لازم (FFmpeg، Node، Whisper، فونت…)."""
    import importlib.util

    checks: list[tuple[str, bool, str]] = []

    checks.append(("Python ≥ 3.10", sys.version_info >= (3, 10), sys.version.split()[0]))

    for mod, pkg in [("click", "click"), ("yaml", "PyYAML"), ("jinja2", "Jinja2"),
                     ("arabic_reshaper", "arabic-reshaper"), ("bidi", "python-bidi")]:
        ok = importlib.util.find_spec(mod) is not None
        checks.append((f"کتابخانه‌ی {pkg}", ok, "نصب" if ok else "pip install " + pkg))

    from shutil import which

    ff_ok = which("ffmpeg") is not None and which("ffprobe") is not None
    checks.append(("FFmpeg + ffprobe", ff_ok, "ffmpeg.org" if not ff_ok else ""))

    if ff_ok:
        import subprocess as _sp
        has_libass = _sp.run(["ffmpeg", "-hide_banner", "-filters"], capture_output=True,
                             text=True).stdout.find("subtitles") >= 0
        checks.append(("فیلتر subtitles/libass در FFmpeg", has_libass,
                       "نسخه‌ای با libass نصب کنید" if not has_libass else ""))

    node_ok = which("node") is not None
    node_ver = ""
    if node_ok:
        import subprocess as _sp
        node_ver = _sp.run(["node", "--version"], capture_output=True, text=True).stdout.strip()
        major = int(node_ver.lstrip("v").split(".")[0]) if node_ver else 0
        node_ok = major >= 22
    checks.append(("Node.js ≥ 22.19 (برای HyperFrames)", node_ok,
                   node_ver or "nodejs.org — یا رندر با --engine builtin"))

    hf_bin = None
    from .config import hf_bin_override, home_dir
    override = hf_bin_override()
    if override and override.is_file():
        hf_bin = override
    else:
        cand = home_dir() / "hf-node" / "node_modules" / ".bin" / "hyperframes"
        if cand.is_file():
            hf_bin = cand
    checks.append(("HyperFrames (نصب‌شده یا در کش)", hf_bin is not None,
                   "در اولین رندر خودکار نصب می‌شود" if hf_bin is None else str(hf_bin)))

    whisper_ok = importlib.util.find_spec("whisper") is not None
    checks.append(("OpenAI Whisper", whisper_ok,
                   "pip install openai-whisper" if not whisper_ok else ""))

    from .config import fonts_dir
    fonts_ok = len(list(fonts_dir().glob("*.ttf"))) >= 4
    checks.append(("فونت فارسی Vazirmatn (۴ وزن)", fonts_ok, ""))

    cwd_gb = shutil.disk_usage(".").free / 1e9
    checks.append(("فضای دیسک ≥ 1GB", cwd_gb >= 1.0, f"{cwd_gb:.1f}GB آزاد"))

    click.echo("")
    for name, ok, hint in checks:
        line = f"{_ok(ok)} {name}"
        if hint:
            line += f"  — {hint}"
        click.echo(line)
    click.echo("")
    bad = sum(1 for _, ok, _ in checks if not ok)
    if bad == 0:
        click.echo("🎉 همه‌چیز آماده است؛ رندر بگیرید:")
        click.echo("   moshengarfi render demo/storyboard.yaml")
    else:
        click.echo(f"{bad} مورد باید برطرف شود؛ برای رندر بدون Node از --engine builtin استفاده کنید.")


@main.command()
@click.option("--host", default="127.0.0.1", show_default=True, help="آدرس سرور")
@click.option("--port", "-p", default=8000, show_default=True, type=int, help="پورت سرور")
@click.option("--workspace", type=click.Path(), default=None,
              help="پوشه‌ی کار آپلودها و خروجی‌ها (پیش‌فرض: ./moshengarfi-web)")
@click.option("--no-open", is_flag=True, help="بازنکردن خودکار مرورگر")
def web(host: str, port: int, workspace, no_open: bool) -> None:
    """محیط گرافیکی وب: آپلود فایل (HTML/متن/تصویر/صوت) و ساخت ویدیو در مرورگر."""
    from .webapp import serve
    serve(host=host, port=port, workspace=workspace, open_browser=not no_open)
