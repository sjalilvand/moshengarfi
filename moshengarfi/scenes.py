"""موتور صحنه‌ها: تولید HTML هر صحنه برای موتور HyperFrames.

هر صحنه یک فایل HTML کامل (۱۰۸۰×۱۹۲۰، RTL، فونت Vazirmatn) با تایم‌لاین GSAP است
که مطابق قرارداد HyperFrames در ``window.__timelines[compositionId]`` ثبت می‌شود.
"""
from __future__ import annotations

import json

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
    tpl = _env().get_template(f"{scene.type}.html.j2")
    return tpl.render(**_scene_context(sb, scene))


def build_all(sb: Storyboard) -> list[str]:
    """HTML همه‌ی صحنه‌ها، به ترتیب استوری‌بورد."""
    return [build_scene_html(sb, sc) for sc in sb.scenes]
