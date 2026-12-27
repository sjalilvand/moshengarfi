"""پل موتور HyperFrames: ساخت پروژه‌ی موقت هر صحنه و فراخوانی CLI رسمی رندر.

هر صحنه در یک پوشه‌ی موقت مستقل چیده می‌شود (index.html + meta.json +
hyperframes.json + فونت‌ها + gsap.min.js) و با
``hyperframes render . -o out.mp4`` به MP4 1080×1920 تبدیل می‌شود.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from shutil import which

from .config import HYPERFRAMES_VERSION, fonts_dir, home_dir, hf_bin_override, vendor_dir


class HyperframesError(RuntimeError):
    """خطای نصب یا اجرای موتور HyperFrames."""


_HF_JSON = {
    "$schema": "https://hyperframes.heygen.com/schema/hyperframes.json",
    "registry": "https://raw.githubusercontent.com/heygen-com/hyperframes/main/registry",
    "paths": {
        "blocks": "compositions",
        "components": "compositions/components",
        "assets": "assets",
    },
    "media": {"autoProxy": True},
}


def ensure_hyperframes(echo=print) -> Path:
    """مسیر اجرایی hyperframes را برمی‌گرداند؛ در صورت نیاز آن را محلی نصب می‌کند."""
    override = hf_bin_override()
    if override is not None:
        if override.is_file():
            return override
        raise HyperframesError(
            f"متغیر محیطی MOSHENGARFI_HF_BIN به فایل موجود اشاره نمی‌کند: {override}"
        )

    root = home_dir() / "hf-node"
    bin_path = root / "node_modules" / ".bin" / "hyperframes"
    if not bin_path.exists():
        echo(f"نصب HyperFrames نسخه‌ی {HYPERFRAMES_VERSION} (فقط بار اول؛ کمی طول می‌کشد)…")
        root.mkdir(parents=True, exist_ok=True)
        (root / "package.json").write_text(
            '{"name":"moshengarfi-hf","private":true}\n', encoding="utf-8"
        )
        npm = which("npm")
        if not npm:
            raise HyperframesError(
                "npm پیدا نشد. Node.js نسخه 22.19+ را نصب کنید یا مسیر hyperframes را "
                "در متغیر محیطی MOSHENGARFI_HF_BIN بدهید، یا با --engine builtin رندر کنید."
            )
        proc = subprocess.run(
            [npm, "install", "--no-fund", "--no-audit", f"hyperframes@{HYPERFRAMES_VERSION}"],
            cwd=root, capture_output=True, text=True,
        )
        if proc.returncode != 0:
            raise HyperframesError(
                "نصب HyperFrames ناموفق بود:\n" + (proc.stderr or proc.stdout)[-1500:]
            )
    if not bin_path.exists():
        raise HyperframesError(f"پس از نصب، hyperframes در {bin_path} یافت نشد.")
    return bin_path


def stage_scene_dir(html: str, cid: str, work_dir: Path) -> Path:
    """ساخت پوشه‌ی مستقل صحنه برای رندر."""
    d = work_dir / cid
    d.mkdir(parents=True, exist_ok=True)
    (d / "index.html").write_text(html, encoding="utf-8")
    (d / "meta.json").write_text(
        json.dumps({"id": cid, "name": cid}, ensure_ascii=False), encoding="utf-8"
    )
    (d / "hyperframes.json").write_text(json.dumps(_HF_JSON, indent=2), encoding="utf-8")

    fonts_dst = d / "fonts"
    fonts_dst.mkdir(exist_ok=True)
    for f in fonts_dir().glob("*.ttf"):
        shutil.copy2(f, fonts_dst / f.name)
    shutil.copy2(vendor_dir() / "gsap.min.js", d / "gsap.min.js")
    return d


def render_scene(
    html: str,
    cid: str,
    out_mp4: Path,
    fps: int,
    work_dir: Path,
    quality: str = "delivery",
    workers: int = 1,
    echo=print,
    timeout: int = 900,
) -> Path:
    """رندر یک صحنه با CLI رسمی HyperFrames و بازگرداندن مسیر MP4."""
    hf = ensure_hyperframes(echo)
    d = stage_scene_dir(html, cid, work_dir)
    out_mp4.parent.mkdir(parents=True, exist_ok=True)

    env = dict(os.environ)
    env.setdefault("PUPPETEER_CACHE_DIR", str(home_dir() / "puppeteer"))

    cmd = [
        str(hf), "render", ".",
        "-o", str(out_mp4.resolve()),
        "--fps", str(fps),
        "--quality", quality,
        "--workers", str(workers),
        "--quiet",
    ]
    try:
        proc = subprocess.run(
            cmd, cwd=d, capture_output=True, text=True, timeout=timeout, env=env
        )
    except subprocess.TimeoutExpired as exc:
        raise HyperframesError(f"رندر {cid} از مهلت {timeout} ثانیه گذشت.") from exc

    if proc.returncode != 0 or not out_mp4.exists():
        tail = (proc.stderr or proc.stdout or "")[-2000:]
        raise HyperframesError(f"رندر HyperFrames برای {cid} ناموفق بود:\n{tail}")
    return out_mp4
