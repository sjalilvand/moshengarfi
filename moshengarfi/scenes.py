"""موتور صحنه‌ها: تولید HTML هر صحنه برای موتور HyperFrames.

هر صحنه یک فایل HTML کامل (۱۰۸۰×۱۹۲۰، RTL، فونت Vazirmatn) با تایم‌لاین GSAP است
که مطابق قرارداد HyperFrames در ``window.__timelines[compositionId]`` ثبت می‌شود.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape

from .config import templates_dir
from .storyboard import Scene, Storyboard

_FA_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")


def fa_digits(value) -> str:  # noqa: ANN001
    """تبدیل ارقام لاتین به ارقام فارسی."""
    return str(value).translate(_FA_DIGITS)


_ENV: Environment | None = None


def _env() -> Environment:
    global _ENV
    if _ENV is None:
        _ENV = Environment(
            loader=FileSystemLoader(str(templates_dir())),
            autoescape=select_autoescape(default=True),
            undefined=StrictUndefined,
            trim_blocks=True,
            lstrip_blocks=True,
        )
    return _ENV


def _common_context(sb: Storyboard, scene: Scene) -> dict:
    return {
        "w": sb.width,
        "h": sb.height,
        "fps": sb.fps,
        "cid": f"scene_{scene.index:02d}",
        "duration": scene.duration,
        "theme": sb.theme,
        "scene_count": len(sb.scenes),
        "scene_index": scene.index - 1,
    }


def _scene_context(sb: Storyboard, scene: Scene) -> dict:
    ctx = _common_context(sb, scene)

    if scene.type == "title":
        ctx.update(badge=scene.badge, title=scene.title, subtitle=scene.subtitle)

    elif scene.type == "kinetic":
        ctx.update(lines=scene.lines, emphasize_last=scene.emphasize_last)

    elif scene.type == "features":
        items = []
        for i, it in enumerate(scene.items, start=1):
            items.append({
                "icon": fa_digits(i),
                "title": str(it.get("title", "")),
                "desc": str(it.get("desc", "")),
            })
        ctx.update(heading=scene.heading, items=items)

    elif scene.type == "chart":
        data = scene.data
        max_value = max(float(d["value"]) for d in data) or 1.0
        rows, fractions, values, units = [], [], [], []
        for d in data:
            value = float(d["value"])
            unit = str(d.get("unit", ""))
            rows.append({
                "label": str(d["label"]),
                "value_text": fa_digits(int(value)) + (" " + unit if unit else ""),
                "unit": unit,
                "highlight": bool(d.get("highlight", False)),
            })
            fractions.append(max(0.06, min(1.0, value / max_value)))
            values.append(value)
            units.append(unit)
        ctx.update(heading=scene.heading, rows=rows,
                   fractions=fractions, values=values, units=units)

    elif scene.type == "outro":
        ctx.update(title=scene.title, subtitle=scene.subtitle,
                   cta=scene.cta, logo_text=scene.logo_text)

    return ctx


def build_scene_html(sb: Storyboard, scene: Scene) -> str:
    """HTML کامل یک صحنه را می‌سازد."""
    if scene.type == "html":
        return build_html_scene(sb, scene)
    tpl = _env().get_template(f"{scene.type}.html.j2")
    return tpl.render(**_scene_context(sb, scene))


def build_all(sb: Storyboard) -> list[str]:
    """HTML همه‌ی صحنه‌ها، به ترتیب استوری‌بورد."""
    return [build_scene_html(sb, sc) for sc in sb.scenes]


# ---------------- صحنه‌ی HTML سفارشی (type: html) ----------------

_RE_BODY = re.compile(r"<body[^>]*>(.*)</body\s*>", re.S | re.I)
_RE_HEAD = re.compile(r"<head[^>]*>(.*?)</head\s*>", re.S | re.I)
_RE_SCRIPT = re.compile(r"<script\b[^>]*>.*?</script\s*>", re.S | re.I)
_RE_STYLE = re.compile(r"<style\b[^>]*>.*?</style\s*>", re.S | re.I)
_RE_LINK = re.compile(r"<link\b[^>]*>", re.I)

_VAZIR_WEIGHTS = (("Regular", 400), ("Medium", 500), ("Bold", 700), ("ExtraBold", 800))

_FONT_TPL = ("@font-face{{font-family:'Vazirmatn';"
             "src:url('fonts/Vazirmatn-{name}.ttf') format('truetype');"
             "font-weight:{weight};font-style:normal;}}")

# خانواده‌های عمومی/سیستمی که نباید به فونت پروژه نگاشت شوند
_GENERIC_FAMILIES = {
    "serif", "sans-serif", "monospace", "cursive", "fantasy", "system-ui",
    "ui-serif", "ui-sans-serif", "ui-monospace", "ui-rounded", "inherit",
    "initial", "unset", "math", "emoji", "fangsong",
}

_RE_PERSIAN = re.compile(r"[\u0600-\u06FF]")


def _vazir_font_faces() -> str:
    return "".join(_FONT_TPL.format(name=n, weight=w) for n, w in _VAZIR_WEIGHTS)


def _missing_font_faces(src: str) -> str:
    """نگاشت خودکار فونت‌های موجودنبود به Vazirmatn برای صفحات فارسی.

    صفحه‌ی کاربر معمولاً به فونت‌هایی مثل Tahoma یا فونت دلخواه اشاره می‌کند
    که در محیط رندر وجود ندارند. اگر متن فارسی داشت، هر خانواده‌ای که هم در
    @font-face خودِ صفحه تعریف نشده و هم عمومی نیست، با چهار وزن Vazirmatn
    alias می‌شود تا متن فارسی همیشه درست و خوانا رندر شود.
    """
    if not _RE_PERSIAN.search(src):
        return ""
    declared: set[str] = set()
    for block in re.findall(r"@font-face\s*\{[^}]*\}", src, re.I):
        m = re.search(r"font-family\s*:\s*['\"]?([^'\";}]+)", block, re.I)
        if m:
            declared.add(m.group(1).strip().strip("'\"").lower())
    names: set[str] = set()
    for m in re.finditer(r"font-family\s*:\s*([^;}]+)", src, re.I):
        for part in m.group(1).split(","):
            n = part.strip().strip("'\"").lower()
            if not n or n in _GENERIC_FAMILIES or n in declared:
                continue
            if n.startswith(("var(", "-apple-", "x-apple")):
                continue
            names.add(n)
    out = []
    for n in sorted(names):
        out.append("".join(
            f"@font-face{{font-family:'{n}';"
            f"src:url('fonts/Vazirmatn-{name}.ttf') format('truetype');"
            f"font-weight:{weight};font-style:normal;}}"
            for name, weight in _VAZIR_WEIGHTS
        ))
    return "".join(out)


def _extract_page(src: str) -> tuple[str, str]:
    """تفکیک صفحه‌ی کاربر: (بدنه + اسکریپت‌ها به ترتیب، استایل‌های head).

    اگر فایل سند کامل باشد، استایل و لینک‌های head استخراج و محتوای body جدا
    می‌شود؛ اسکریپت‌های بدنه به ترتیبِ اصلی، بعد از محتوا دوباره گذاشته می‌شوند
    تا ترتیب اجرایشان حفظ شود. اگر فایل fragment باشد (بدون <body>)، کل متن
    محتوا است و استایلِ سر خالی برمی‌گردد.
    """
    head_html = ""
    body_m = _RE_BODY.search(src)
    content = body_m.group(1) if body_m else src
    if body_m:
        head_m = _RE_HEAD.search(src)
        if head_m:
            head_src = head_m.group(1)
            styles = "\n".join(_RE_STYLE.findall(head_src))
            links = "\n".join(t for t in _RE_LINK.findall(head_src)
                              if "stylesheet" in t.lower())
            head_html = (styles + "\n" + links).strip("\n")
    scripts = _RE_SCRIPT.findall(content)
    content = _RE_SCRIPT.sub("", content)
    for s in scripts:
        content += "\n" + s
    return content, head_html


def build_html_scene(sb: Storyboard, scene: Scene) -> str:
    """HTML کامل صحنه‌ی سفارشی: scaffold استاندارد + محتوای فایل کاربر.

    قرارداد همان بقیه‌ی صحنه‌هاست: عنصر ریشه با data-composition-id و
    تایم‌لاین GSAP ثبت‌شده در ``window.__timelines``. رندر HyperFrames
    فریم‌به‌فریم و deterministic است، بنابراین «موشن خودکار» هم با GSAP
    اضافه می‌شود (انیمیشن‌های CSS تضمینی اجرا نمی‌شوند). قاب‌بندی ریشه با
    ``display:contents`` است تا چیدمان صفحه‌ی کاربر دست‌نخورده بماند.
    """
    assert scene.html_file is not None
    src = scene.html_file.read_text(encoding="utf-8")
    content, head_html = _extract_page(src)
    w, h, dur = sb.width, sb.height, scene.duration
    cid = f"scene_{scene.index:02d}"
    t = sb.theme

    base_css = (
        _vazir_font_faces()
        + _missing_font_faces(src)
        + ":root{--bg:" + t["bg"] + ";--ink:" + t["text"] + ";--accent:" + t["accent"]
        + ";--muted:" + t["muted"] + ";--card:" + t["card"]
        + ";--accent-soft:" + t["accent_soft"] + ";}"
        + "*{margin:0;padding:0;box-sizing:border-box;}"
        + f"html,body{{width:{w}px;height:{h}px;overflow:hidden;background:var(--bg);}}"
        + "html{font-family:'Vazirmatn',sans-serif;}"
        + "#root{display:contents;}"
    )

    motion_js = ""
    if scene.auto_motion:
        motion_js = (
            "/* حرکت ورود خودکار بلاک‌های اصلی صفحه */\n"
            "var _blocks = gsap.utils.toArray('#root > *');\n"
            "if (_blocks.length) {\n"
            "  tl.from(_blocks, { opacity: 0, y: 70, duration: 0.9, stagger: 0.28,\n"
            "    ease: 'power2.out', clearProps: 'all' }, 0.15);\n"
            "}\n"
        )

    head_extra = head_html + "\n" if head_html else ""
    return (
        '<!doctype html>\n<html lang="fa" dir="rtl">\n<head>\n'
        '<meta charset="UTF-8"/>\n'
        f'<meta name="viewport" content="width={w}, height={h}"/>\n'
        '<script src="gsap.min.js"></script>\n'
        "<style>\n" + base_css + "\n</style>\n"
        + head_extra
        + "</head>\n<body>\n"
        + f'<div id="root" data-composition-id="{cid}" data-start="0" data-duration="{dur}"'
          f' data-width="{w}" data-height="{h}">\n'
        + content + "\n</div>\n"
        + "<script>\n"
        + "window.__timelines = window.__timelines || {};\n"
        + "const tl = gsap.timeline({ paused: true });\n"
        + f"tl.to('#root', {{ duration: {dur}, ease: 'none' }}, 0);\n"
        + motion_js
        + f'window.__timelines["{cid}"] = tl;\n'
        + "tl.seek(0);\n"
        + "</script>\n</body>\n</html>\n"
    )
