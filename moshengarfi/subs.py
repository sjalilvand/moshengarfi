"""زیرنویس فارسی: استخراج زمان‌بندی دقیق گفتار با Whisper و ساخت SRT/ASS سازگار با RTL.

دو منبع زمان‌بندی:
- ``cues_from_whisper``  → OpenAI Whisper با word_timestamps (دقیق؛ پیشنهادی)
- ``cues_from_script``   → توزیع متن گویندگان استوری‌بورد روی پنجره‌ی هر صحنه
                           (تقریبی؛ وقتی فایل گفتار در دسترس نیست یا whisper نصب نیست)
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .config import (
    SUBTITLE_FONT_FAMILY,
    SUB_GAP,
    SUB_MAX_CHARS,
    SUB_MAX_DUR,
    SUB_MIN_DUR,
)
from .storyboard import Storyboard


@dataclass
class Cue:
    start: float
    end: float
    text: str


_FA_FIXES = {"ي": "ی", "ك": "ک", "ة": "ه", "ٱ": "ا", "ٲ": "ا", "ٳ": "ا", "ؠ": "ه"}


def normalize_fa(text: str) -> str:
    """نرمال‌سازی نویسه‌های عربی به فارسی و تمیزکردن فاصله‌ها."""
    for a, b in _FA_FIXES.items():
        text = text.replace(a, b)
    text = text.replace("\u200c\u200c", "\u200c")
    text = " ".join(text.split())
    return text.strip()


def transcribe(
    audio_path: Path,
    model_name: str = "small",
    language: str = "fa",
    download_root: str | None = None,
    device: str = "cpu",
    initial_prompt: str | None = None,
    echo=print,  # noqa: ANN001
) -> dict:
    """اجرای Whisper روی فایل گفتار با فعال‌بودن زمان‌بندی کلمه‌به‌کلمه."""
    try:
        import whisper  # type: ignore
    except ImportError as exc:
        raise ImportError(
            "بسته‌ی openai-whisper نصب نیست. برای زیرنویس خودکار نصب کنید:\n"
            "  pip install openai-whisper\n"
            "(برای CPU: pip install torch --index-url https://download.pytorch.org/whl/cpu)\n"
            "یا در استوری‌بورد از voiceover_text استفاده کنید و --sub-source script بزنید."
        ) from exc

    echo(f"بارگذاری مدل Whisper «{model_name}» (زبان: {language})…")
    model = whisper.load_model(model_name, device=device, download_root=download_root)
    echo("استخراج زمان‌بندی گفتار؛ ممکن است چند دقیقه طول بکشد…")
    result = model.transcribe(
        str(audio_path),
        language=language,
        word_timestamps=True,
        fp16=(device != "cpu"),
        verbose=False,
        condition_on_previous_text=False,
        initial_prompt=initial_prompt,
    )
    return result


def cues_from_whisper(
    result: dict,
    max_chars: int = SUB_MAX_CHARS,
    gap: float = SUB_GAP,
    min_dur: float = SUB_MIN_DUR,
    max_dur: float = SUB_MAX_DUR,
) -> list[Cue]:
    """تبدیل خروجی Whisper به کیوهای زیرنویس با مرز کلمه‌به‌کلمه."""
    words: list[tuple[str, float, float]] = []
    for seg in result.get("segments", []):
        for w in seg.get("words") or []:
            word = str(w.get("word", "")).strip()
            if word:
                words.append((word, float(w["start"]), float(w["end"])))

    if not words:
        # بدون زمان‌بندی کلمه‌ای: هر سگمنت یک کیو
        return [
            Cue(float(s["start"]), float(s["end"]), normalize_fa(str(s.get("text", ""))))
            for s in result.get("segments", [])
            if str(s.get("text", "")).strip()
        ]

    cues: list[Cue] = []
    buf: list[tuple[str, float, float]] = []

    def flush() -> None:
        if not buf:
            return
        text = normalize_fa(" ".join(w for w, _, _ in buf))
        start, end = buf[0][1], buf[-1][2]
        if text:
            if end - start < min_dur:
                end = start + min_dur
            cues.append(Cue(start, end, text))
        buf.clear()

    for word, ws, we in words:
        if buf:
            chars = sum(len(w) for w, _, _ in buf) + len(buf)
            if (ws - buf[-1][2]) > gap or chars > max_chars or (we - buf[0][1]) > max_dur:
                flush()
        buf.append((word, ws, we))
    flush()
    return cues


def _script_text_for_scene(scene) -> str:  # noqa: ANN001
    """متن گویندگان یک صحنه: voiceover_text یا استخراج از محتوای خود صحنه."""
    if scene.voiceover_text:
        return scene.voiceover_text
    if scene.type == "kinetic":
        return " ".join(scene.lines)
    if scene.type == "title":
        parts = [p for p in (scene.title, scene.subtitle) if p]
        return " ".join(parts)
    if scene.type == "features":
        parts = [scene.heading] + [str(it.get("title", "")) for it in scene.items]
        return " — ".join(p for p in parts if p)
    if scene.type == "chart":
        parts = [scene.heading] + [f"{d['label']} {d.get('unit', '')}".strip() for d in scene.data]
        return "، ".join(p for p in parts if p)
    if scene.type == "outro":
        parts = [p for p in (scene.title, scene.cta) if p]
        return " ".join(parts)
    return ""


def cues_from_script(sb: Storyboard, max_chars: int = SUB_MAX_CHARS) -> list[Cue]:
    """زمان‌بندی تقریبی: توزیع متن هر صحنه روی پنجره‌ی زمانی همان صحنه."""
    cues: list[Cue] = []
    for scene, start in zip(sb.scenes, sb.scene_starts):
        text = normalize_fa(_script_text_for_scene(scene))
        if not text:
            continue
        cues.extend(_split_text_into_cues(text, start + 0.35, start + scene.duration - 0.25, max_chars))
    return cues


def _split_text_into_cues(text: str, win_start: float, win_end: float, max_chars: int) -> list[Cue]:
    words = text.split()
    chunks: list[str] = []
    cur: list[str] = []
    for wd in words:
        if cur and len(" ".join(cur)) + 1 + len(wd) > max_chars:
            chunks.append(" ".join(cur))
            cur = [wd]
        else:
            cur.append(wd)
    if cur:
        chunks.append(" ".join(cur))

    k = len(chunks)
    if k == 0:
        return []
    dur = max(0.4, (win_end - win_start) / k)
    out: list[Cue] = []
    for i, ch in enumerate(chunks):
        s = win_start + i * dur
        e = min(win_end, s + dur - 0.08)
        if e <= s:
            e = s + 0.3
        out.append(Cue(s, e, ch))
    return out


def _wrap_two_lines(text: str, max_line: int = 30) -> str:
    """شکستن متن به حداکثر دو خط با حداقل‌کردن طول خطِ بلندتر (سازگار با RTL).

    اگر متن از دو خط هم بلندتر شود، بهترین شکست ممکن برگردانده می‌شود
    (پخش‌کننده‌ها خودشان می‌شکنند).
    """
    if len(text) <= max_line:
        return text
    words = text.split()
    best: tuple[int, str] | None = None
    for i in range(1, len(words)):
        l1, l2 = " ".join(words[:i]), " ".join(words[i:])
        m = max(len(l1), len(l2))
        if best is None or m < best[0]:
            best = (m, l1 + "\n" + l2)
    return best[1] if best else text


def _srt_time(t: float) -> str:
    ms = max(0, int(round(t * 1000)))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def write_srt(cues: list[Cue], path: Path, max_line: int = 30) -> Path:
    blocks = []
    for i, c in enumerate(cues, start=1):
        blocks.append(f"{i}\n{_srt_time(c.start)} --> {_srt_time(c.end)}\n"
                      f"{_wrap_two_lines(c.text, max_line)}\n")
    path.write_text("\n".join(blocks), encoding="utf-8")
    return path


def _ass_time(t: float) -> str:
    cs = max(0, int(round(t * 100)))
    h, cs = divmod(cs, 360_000)
    m, cs = divmod(cs, 6_000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _ass_color(hexstr: str) -> str:
    h = hexstr.lstrip("#")
    r, g, b = h[0:2], h[2:4], h[4:6]
    return f"&H00{b}{g}{r}".upper()


def build_ass(
    cues: list[Cue],
    path: Path,
    width: int = 1080,
    height: int = 1920,
    font: str = SUBTITLE_FONT_FAMILY,
    font_size: int | None = None,
    primary: str = "#FFFFFF",
    outline: str = "#0B1220",
    margin_v: int | None = None,
    bold: bool = True,
) -> Path:
    """ساخت فایل ASS با استایل فارسی (فونت Vazirmatn، چیدمان پایین‌وسط 9:16).

    اگر اندازه‌ها داده نشوند، نسبت به ارتفاع/عرض بوم مقیاس می‌شوند
    (مقدار پیش‌فرض برای 1080×1920: فونت 60، حاشیه‌ی پایین 330).
    """
    font_size = font_size or max(18, round(height * 60 / 1920))
    margin_v = margin_v if margin_v is not None else round(height * 330 / 1920)
    max_line = max(10, round(width * 30 / 1080))

    header = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        f"PlayResX: {width}\n"
        f"PlayResY: {height}\n"
        "ScaledBorderAndShadow: yes\n"
        "WrapStyle: 0\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
        "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Default,{font},{font_size},{_ass_color(primary)},{_ass_color(primary)},"
        f"{_ass_color(outline)},&H96000000,{-1 if bold else 0},0,0,0,100,100,0,0,"
        f"1,3,1,2,80,80,{margin_v},1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    lines = [header]
    for c in cues:
        text = _wrap_two_lines(c.text, max_line).replace("\n", "\\N")
        lines.append(f"Dialogue: 0,{_ass_time(c.start)},{_ass_time(c.end)},Default,,0,0,0,,{text}\n")
    path.write_text("".join(lines), encoding="utf-8")
    return path
