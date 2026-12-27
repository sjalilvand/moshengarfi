"""موتور رندر داخلی (بدون Node.js): رندر فریم‌به‌فریم با Pillow.

وقتی Node.js یا HyperFrames در دسترس نیست (``--engine builtin`` یا حالت auto)،
این موتور همان استوری‌بورد را با همان رنگ‌ها، چیدمان و منحنی‌های حرکت
فریم‌به‌فریم می‌کشد و با FFmpeg به MP4 تبدیل می‌کند.

تفاوت‌های جزئی با موتور HyperFrames: چرخش اشکال پس‌زمینه و فیلترهای CSS
شبیه‌سازی نمی‌شوند؛ متن فارسی با arabic-reshaper + python-bidi شکل‌دهی می‌شود.
"""
from __future__ import annotations

import math
import shutil
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

import arabic_reshaper
from bidi.algorithm import get_display

from .config import fonts_dir
from .storyboard import Scene, Storyboard


class BuiltinRenderError(RuntimeError):
    """خطای موتور رندر داخلی."""


_reshaper = arabic_reshaper.ArabicReshaper(
    configuration={"delete_harakat": False, "support_ligatures": True}
)
_FA_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")


def shape(text: str) -> str:
    """شکل‌دهی حروف فارسی و مرتب‌سازی دوسویه برای رسم صحیح در Pillow."""
    return get_display(_reshaper.reshape(str(text)))


def fa_digits(value) -> str:  # noqa: ANN001
    return str(value).translate(_FA_DIGITS)


def _hex_rgb(c: str) -> tuple[int, int, int]:
    c = c.lstrip("#")
    return (int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16))


def _mix(a: tuple[int, int, int], b: tuple[int, int, int], k: float) -> tuple[int, int, int]:
    return tuple(int(a[i] + (b[i] - a[i]) * k) for i in range(3))  # type: ignore[return-value]


_FONT_FILES = {
    400: "Vazirmatn-Regular.ttf",
    500: "Vazirmatn-Medium.ttf",
    700: "Vazirmatn-Bold.ttf",
    800: "Vazirmatn-ExtraBold.ttf",
}
_fonts: dict[tuple[int, int], ImageFont.FreeTypeFont] = {}


def get_font(weight: int, size: int) -> ImageFont.FreeTypeFont:
    key = (weight, size)
    if key not in _fonts:
        path = fonts_dir() / _FONT_FILES.get(weight, _FONT_FILES[400])
        try:
            _fonts[key] = ImageFont.truetype(str(path), size)
        except OSError as exc:
            raise BuiltinRenderError(f"فونت پیدا نشد: {path}") from exc
    return _fonts[key]


def _clamp01(x: float) -> float:
    return max(0.0, min(1.0, x))


def _ease_out(x: float) -> float:
    x = _clamp01(x)
    return 1.0 - (1.0 - x) ** 3


def _ease_in_out(x: float) -> float:
    x = _clamp01(x)
    return x * x * (3.0 - 2.0 * x)


def _overshoot(x: float) -> float:
    """شبیه‌سازی ease شبه‌back.out با اورشوت ملایم."""
    x = _clamp01(x)
    c1, c3 = 1.70158, 2.70158
    return 1.0 + c3 * (x - 1.0) ** 3 + c1 * (x - 1.0) ** 2


class ScenePainter:
    """نقاش صحنه‌ها؛ همه‌ی اندازه‌ها بر پایه‌ی 1080×1920 با ضریب s مقیاس می‌شوند."""

    def __init__(self, sb: Storyboard):
        self.sb = sb
        self.w, self.h = sb.width, sb.height
        self.s = min(self.w / 1080.0, self.h / 1920.0)
        th = {k: _hex_rgb(v) for k, v in sb.theme.items()}
        self.bg, self.ink = th["bg"], th["text"]
        self.accent, self.muted = th["accent"], th["muted"]
        self.card, self.accent_soft = th["card"], th["accent_soft"]
        self.bar_muted = _hex_rgb("#3E5474")
        self.on_accent = _hex_rgb("#052E26")
        self.scene_count = len(sb.scenes)

    # ---------- ابزارهای رسم ----------
    def _tw(self, draw: ImageDraw.ImageDraw, text: str, f) -> float:  # noqa: ANN001
        return draw.textlength(shape(text), font=f)

    def _draw_text(self, img, draw, xy, text, f, fill, alpha=1.0, anchor="mm"):  # noqa: ANN001
        t = shape(text)
        if alpha >= 0.999:
            draw.text(xy, t, font=f, fill=fill, anchor=anchor)
            return
        overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
        ImageDraw.Draw(overlay).text(
            xy, t, font=f, fill=(*fill, max(0, int(255 * alpha))), anchor=anchor
        )
        img.alpha_composite(overlay)

    def _rounded_alpha(self, img, draw, box, radius, fill=None, outline=None, width=2, alpha=1.0):  # noqa: ANN001
        if alpha >= 0.999:
            draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)
            return
        overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
        od = ImageDraw.Draw(overlay)
        od.rounded_rectangle(
            box, radius=radius,
            fill=(*fill, int(255 * alpha)) if fill else None,
            outline=(*outline, int(255 * alpha)) if outline else None,
            width=width,
        )
        img.alpha_composite(overlay)

    def _circle_alpha(self, img, draw, center, r, fill, alpha=1.0):  # noqa: ANN001
        x, y = center
        box = [x - r, y - r, x + r, y + r]
        if alpha >= 0.999:
            draw.ellipse(box, fill=fill)
            return
        overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
        ImageDraw.Draw(overlay).ellipse(box, fill=(*fill, int(255 * alpha)))
        img.alpha_composite(overlay)

    def _fade_words(self, img, draw, text, f, fill, center_x, y, max_w, t,
                    start=0.0, stagger=0.13, dur=0.8, rise=90.0):  # noqa: ANN001
        """چیدن کلمات RTL با ورود کلمه‌به‌کلمه (آلفا + جابه‌جایی عمودی) و شکستن خط."""
        words = text.split()
        space_w = draw.textlength(" ", font=f)
        widths = [self._tw(draw, wd, f) for wd in words]
        lines, cur, cur_w = [], [], 0.0
        for wd, wd_w in zip(words, widths):
            add = wd_w if not cur else cur_w + space_w + wd_w
            if cur and add > max_w:
                lines.append(cur)
                cur, cur_w = [wd], wd_w
            else:
                cur.append(wd)
                cur_w = add
        if cur:
            lines.append(cur)

        line_h = f.size * 1.45
        y0 = y - line_h * len(lines) / 2.0
        idx = 0
        for li, line in enumerate(lines):
            base = idx
            lw = sum(widths[base + k] for k in range(len(line))) + space_w * (len(line) - 1)
            right = center_x + lw / 2.0
            ly = y0 + line_h * (li + 0.5)
            for k, wd in enumerate(line):
                a = _ease_out((t - (start + (base + k) * stagger)) / dur)
                oy = (1.0 - a) * rise
                self._draw_text(img, draw, (right - widths[base + k] / 2.0, ly + oy),
                                wd, f, fill, alpha=a)
                right -= widths[base + k] + space_w
            idx += len(line)

    # ---------- لایه‌های مشترک ----------
    def paint_background(self, img, draw, t, T):  # noqa: ANN001
        s = self.s
        w, h = self.w, self.h
        per = max(T, 0.001)

        def osc(ax, ay, ph):
            return (ax * math.sin(2 * math.pi * t / per + ph),
                    ay * math.sin(2 * math.pi * t / per + ph + 1.3))

        dx, dy = osc(90 * s, 70 * s, 0.0)
        self._circle_alpha(img, draw, (150 * s + dx, 130 * s + dy), 320 * s, self.accent_soft)

        dx, dy = osc(0, -110 * s, 0.7)
        self._rounded_alpha(img, draw,
                            [w - 580 * s + dx, h - 790 * s + dy, w + 150 * s + dx, h - 360 * s + dy],
                            32 * s, fill=self.card)

        dx, dy = osc(-70 * s, 60 * s, 1.4)
        self._circle_alpha(img, draw, (235 * s + dx, h - 685 * s + dy), 125 * s,
                           self.accent_soft, alpha=0.75)

        dx, dy = osc(0, 90 * s, 2.1)
        self._rounded_alpha(img, draw,
                            [w - 300 * s + dx, 430 * s + dy, w - 130 * s + dx, 600 * s + dy],
                            32 * s, fill=self.accent_soft)

    def paint_footer(self, img, draw, t, scene_index):  # noqa: ANN001
        s = self.s
        gap = 28 * s
        y_dots = self.h - 168 * s
        r = 7 * s
        start_x = self.w / 2 + (self.scene_count - 1) * gap / 2.0
        off = _mix(self.bg, self.muted, 0.30)
        for i in range(self.scene_count):
            x = start_x - i * gap
            if i == scene_index:
                draw.ellipse([x - r, y_dots - r, x + r, y_dots + r], fill=self.accent)
            else:
                draw.ellipse([x - r, y_dots - r, x + r, y_dots + r], fill=off)
        self._draw_text(img, draw, (self.w / 2, self.h - 104 * s),
                        "موشن‌گرفی · از متن تا ویدیو",
                        get_font(500, int(30 * s)), self.muted, alpha=0.9)

    # ---------- صحنه‌ها ----------
    def paint_title(self, img, draw, sc: Scene, t):  # noqa: ANN001
        s = self.s
        cx = self.w / 2
        y_badge = self.h * 0.34
        y_head = self.h * 0.46
        y_sub = self.h * 0.60

        if sc.badge:
            a = _ease_out((t - 0.2) / 0.7)
            f = get_font(700, int(34 * s))
            pad_x, pad_y = 40 * s, 16 * s
            tw = self._tw(draw, sc.badge, f)
            bh = 34 * s + 2 * pad_y
            bw = tw + 2 * pad_x
            oy = (1 - a) * 40 * s
            box = [cx - bw / 2, y_badge - bh / 2 + oy, cx + bw / 2, y_badge + bh / 2 + oy]
            self._rounded_alpha(img, draw, box, radius=bh / 2,
                                fill=self.accent_soft, outline=self.accent, width=2, alpha=a)
            if a > 0:
                self._draw_text(img, draw, (cx, y_badge + oy), sc.badge, f, self.accent, alpha=a)

        if sc.title:
            self._fade_words(img, draw, sc.title, get_font(800, int(104 * s)), self.ink,
                             cx, y_head, self.w - 2 * 110 * s, t,
                             start=0.55, stagger=0.13, dur=0.8, rise=90 * s)

        ua = _ease_in_out((t - 1.25) / 0.9)
        if ua > 0:
            uw = 300 * s * ua
            x1 = cx + 150 * s
            draw.rounded_rectangle([x1 - uw, y_head + 120 * s, x1, y_head + 130 * s],
                                   radius=5 * s, fill=self.accent)

        if sc.subtitle:
            a = _ease_out((t - 1.55) / 0.8)
            self._fade_words(img, draw, sc.subtitle, get_font(400, int(44 * s)), self.muted,
                             cx, y_sub, self.w - 2 * 130 * s, t,
                             start=1.55, stagger=0.05, dur=0.8, rise=40 * s)

    def paint_kinetic(self, img, draw, sc: Scene, t):  # noqa: ANN001
        s = self.s
        n = len(sc.lines)
        line_h, gap = 92 * s, 56 * s
        y0 = self.h * 0.44 - (n - 1) * (line_h + gap) / 2.0
        for i, line in enumerate(sc.lines):
            color = self.accent if (i == n - 1 and sc.emphasize_last) else self.ink
            self._fade_words(img, draw, line, get_font(800, int(line_h)), color,
                             self.w / 2, y0 + i * (line_h + gap), self.w - 2 * 90 * s, t,
                             start=0.35 + i * 1.15, stagger=0.15, dur=0.6, rise=80 * s)

    def paint_features(self, img, draw, sc: Scene, t):  # noqa: ANN001
        s = self.s
        x0, x1 = 110 * s, self.w - 110 * s
        top = self.h * 0.28
        ha = _ease_out((t - 0.25) / 0.7)
        if ha > 0:
            self._draw_text(img, draw, (self.w / 2, top), sc.heading,
                            get_font(800, int(72 * s)), self.ink, alpha=ha)
        y = top + 150 * s
        card_h = 220 * s
        for i, item in enumerate(sc.items):
            ia = _ease_out((t - (0.9 + i * 0.85)) / 0.6)
            if ia <= 0:
                y += card_h + 34 * s
                continue
            oy = (1 - ia) * 65 * s
            ox = (1 - ia) * 45 * s
            box = [x0 + ox, y + oy, x1 + ox, y + card_h + oy]
            self._rounded_alpha(img, draw, box, 30 * s,
                                fill=self.card, outline=_mix(self.card, self.muted, 0.25),
                                width=2, alpha=ia)
            icon_r = 43 * s
            icx = box[2] - 40 * s - icon_r
            icy = (box[1] + box[3]) / 2.0
            self._rounded_alpha(img, draw,
                                [icx - icon_r, icy - icon_r, icx + icon_r, icy + icon_r],
                                26 * s, fill=self.accent, alpha=ia)
            if ia > 0:
                self._draw_text(img, draw, (icx, icy), fa_digits(i + 1),
                                get_font(800, int(44 * s)), self.on_accent, alpha=ia)
            tx = icx - icon_r - 34 * s
            self._draw_text(img, draw, (tx, icy - 34 * s), str(item.get("title", "")),
                            get_font(700, int(46 * s)), self.ink, alpha=ia, anchor="rm")
            self._draw_text(img, draw, (tx, icy + 36 * s), str(item.get("desc", "")),
                            get_font(400, int(33 * s)), self.muted, alpha=ia, anchor="rm")
            y += card_h + 34 * s

    def paint_chart(self, img, draw, sc: Scene, t):  # noqa: ANN001
        s = self.s
        x0, x1 = 110 * s, self.w - 110 * s
        data = sc.data
        maxv = max(float(d["value"]) for d in data) or 1.0

        ha = _ease_out((t - 0.25) / 0.7)
        if ha > 0:
            self._draw_text(img, draw, (self.w / 2, self.h * 0.28), sc.heading,
                            get_font(800, int(72 * s)), self.ink, alpha=ha)

        y = self.h * 0.28 + 150 * s
        f_label = get_font(400, int(40 * s))
        f_val = get_font(700, int(38 * s))
        for i, d in enumerate(data):
            va = _ease_out((t - (0.45 + i * 0.35)) / 0.5)
            grow = _ease_out((t - (0.85 + i * 0.35)) / max(0.9, sc.duration - 1.7 - i * 0.35))
            oy = (1 - va) * 60 * s
            if va > 0:
                self._draw_text(img, draw, (x1, y + oy), str(d["label"]),
                                f_label, self.muted, alpha=va, anchor="rm")
            track_y = y + 66 * s + oy
            track_h = 66 * s
            draw.rounded_rectangle([x0, track_y, x1, track_y + track_h], radius=20 * s,
                                   fill=_mix(self.bg, self.muted, 0.14))
            if grow > 0:
                frac = max(0.06, min(1.0, float(d["value"]) / maxv)) * grow
                fill_w = (x1 - x0) * frac
                color = self.accent if d.get("highlight") else self.bar_muted
                draw.rounded_rectangle([x1 - fill_w, track_y, x1, track_y + track_h],
                                       radius=20 * s, fill=color)
            if va > 0:
                unit = str(d.get("unit", ""))
                vtext = fa_digits(int(round(float(d["value"]) * grow))) + (" " + unit if unit else "")
                self._draw_text(img, draw, (x1, track_y + track_h + 48 * s),
                                vtext, f_val, self.ink, alpha=va, anchor="rm")
            y = track_y + track_h + 120 * s

    def paint_outro(self, img, draw, sc: Scene, t):  # noqa: ANN001
        s = self.s
        cx = self.w / 2
        la = _overshoot((t - 0.15) / 0.8)
        if la > 0:
            size = 180 * s * max(0.0, la)
            box = [cx - size / 2, self.h * 0.34 - size / 2, cx + size / 2, self.h * 0.34 + size / 2]
            self._rounded_alpha(img, draw, box, 52 * s, fill=self.accent,
                                alpha=max(0.0, min(1.0, la * 1.2)))
            if la > 0.2:
                self._draw_text(img, draw, (cx, self.h * 0.34), sc.logo_text,
                                get_font(800, int(96 * s)), self.on_accent,
                                alpha=min(1.0, la))

        if sc.title:
            self._fade_words(img, draw, sc.title, get_font(800, int(96 * s)), self.ink,
                             cx, self.h * 0.46, self.w - 2 * 100 * s, t,
                             start=0.5, stagger=0.12, dur=0.7, rise=80 * s)
        if sc.subtitle:
            a = _ease_out((t - 1.0) / 0.7)
            if a > 0:
                self._fade_words(img, draw, sc.subtitle, get_font(400, int(42 * s)), self.muted,
                                 cx, self.h * 0.545, self.w - 2 * 120 * s, t,
                                 start=1.0, stagger=0.04, dur=0.7, rise=36 * s)
        if sc.cta:
            a = _ease_out((t - 1.25) / 0.6)
            pulse = 1.0 + 0.06 * math.sin(2 * math.pi * max(0.0, t - 1.9) / 1.5) if t > 1.9 else 1.0
            if a > 0:
                f = get_font(800, int(44 * s))
                tw = self._tw(draw, sc.cta, f)
                pad_x, pad_y = 66 * s, 30 * s
                bw = (tw + 2 * pad_x) * pulse * a if a < 1 else (tw + 2 * pad_x) * pulse
                bh = (44 * s + 2 * pad_y) * max(0.6, pulse)
                oy = (1 - a) * 40 * s
                yc = self.h * 0.63 + oy
                self._rounded_alpha(img, draw,
                                    [cx - bw / 2, yc - bh / 2, cx + bw / 2, yc + bh / 2],
                                    radius=bh / 2, fill=self.accent, alpha=a)
                self._draw_text(img, draw, (cx, yc), sc.cta, f, self.on_accent, alpha=a)


def render_scene_video(
    sb: Storyboard,
    scene: Scene,
    out_mp4: Path,
    work_dir: Path,
    echo=print,
    crf: int = 18,
) -> Path:
    """رندر فریم‌به‌فریم یک صحنه و تبدیل آن به MP4 با FFmpeg."""
    painter = ScenePainter(sb)
    frames_dir = work_dir / f"scene_{scene.index:02d}_frames"
    frames_dir.mkdir(parents=True, exist_ok=True)

    fps = sb.fps
    n_frames = max(2, round(scene.duration * fps))
    for i in range(n_frames):
        t = i / fps
        img = Image.new("RGBA", (sb.width, sb.height), (*painter.bg, 255))
        draw = ImageDraw.Draw(img)
        painter.paint_background(img, draw, t, scene.duration)
        getattr(painter, f"paint_{scene.type}")(img, draw, scene, t)
        painter.paint_footer(img, draw, t, scene.index - 1)
        img.convert("RGB").save(frames_dir / f"frame_{i:06d}.jpg", quality=90, subsampling=1)

    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-framerate", str(fps), "-start_number", "0",
        "-i", str(frames_dir / "frame_%06d.jpg"),
        "-frames:v", str(n_frames),
        "-c:v", "libx264", "-preset", "medium", "-crf", str(crf),
        "-pix_fmt", "yuv420p", str(out_mp4),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0 or not out_mp4.exists():
        raise BuiltinRenderError(
            f"کدگذاری FFmpeg برای صحنه {scene.index} ناموفق بود:\n{proc.stderr[-1500:]}"
        )
    shutil.rmtree(frames_dir, ignore_errors=True)
    return out_mp4
