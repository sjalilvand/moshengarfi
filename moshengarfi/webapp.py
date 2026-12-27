"""محیط گرافیکی وب موشن‌گرفی: آپلود فایل، ساخت صحنه‌ها و رندر ویدیو در مرورگر.

سرورِ سبک فقط با کتابخانه‌های استاندارد (http.server) — بدون وابستگی جدید.
اجرا از CLI:

    moshengarfi web            # مرورگر روی http://127.0.0.1:8000 باز می‌شود

API:
    GET  /                                  → رابط کاربری (تک‌فایل، CSS/JS داخلی)
    GET  /font/<name>.ttf                   → فونت‌های Vazirmatn پروژه
    POST /api/render                        → شروع رندر (JSON: meta/audio/scenes/options)
    GET  /api/status?id=…                   → وضعیت و لاگ زنده‌ی رندر
    GET  /api/download?id=…&which=video|srt → فایل خروجی (با پشتیبانی Range)
"""
from __future__ import annotations

import base64
import json
import threading
import traceback
import uuid
import webbrowser
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import yaml

from .config import VERSION, assets_dir, fonts_dir
from .pipeline import Renderer
from .storyboard import Storyboard, StoryboardError

_MAX_BODY = 150 * 1024 * 1024        # سقف بدنه‌ی درخواست (آپلودهای base64)
_FONT_WHITELIST = {
    "Vazirmatn-Regular.ttf", "Vazirmatn-Medium.ttf",
    "Vazirmatn-Bold.ttf", "Vazirmatn-ExtraBold.ttf",
}

_CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".mp4": "video/mp4",
    ".srt": "application/x-subrip; charset=utf-8",
    ".ttf": "font/ttf",
}


class StudioError(Exception):
    """خطای درخواست با پیام فارسی (کد 400)."""


@dataclass
class Job:
    """یک رندر در حال اجرا یا تمام‌شده."""

    id: str
    status: str = "queued"           # queued | rendering | done | error
    log: list[str] = field(default_factory=list)
    out: Path | None = None
    srt: Path | None = None
    error: str = ""

    def snapshot(self) -> dict:
        return {
            "id": self.id,
            "status": self.status,
            "log": self.log[-400:],
            "error": self.error,
            "hasVideo": self.out is not None and self.out.is_file(),
            "hasSrt": self.srt is not None and self.srt.is_file(),
        }


def _safe_name(name: str, tag) -> str:
    """نام فایل امن: بدون مسیر، ASCII-safe، با پسوند اصلی."""
    base = Path(name.replace("\\", "/")).name
    stem, dot, ext = base.rpartition(".")
    if not dot:
        stem, ext = base, "bin"
    stem = "".join(c if c.isascii() and (c.isalnum() or c in "-_") else "_" for c in stem)[:60]
    ext = "".join(c for c in ext.lower() if c.isalnum())[:10]
    return f"{tag}_{stem or 'file'}.{ext or 'bin'}"


def _clean(d: dict) -> dict:
    return {k: v for k, v in d.items() if v is not None}


class Studio:
    """پوشه‌ی کار و وضعیت رندرها؛ در هر لحظه حداکثر یک رندر فعال."""

    def __init__(self, workspace: Path):
        self.workspace = workspace
        self.jobs: dict[str, Job] = {}
        self.active: str | None = None
        self.lock = threading.Lock()

    # ---------- ساخت پروژه از JSON کلاینت ----------
    def build_project(self, data: dict) -> tuple[Job, Path]:
        scenes_in = data.get("scenes")
        if not isinstance(scenes_in, list) or not scenes_in:
            raise StudioError("حداقل یک صحنه لازم است.")

        with self.lock:
            if self.active is not None:
                job0 = self.jobs.get(self.active)
                if job0 and job0.status in ("queued", "rendering"):
                    raise StudioError("یک رندر در حال اجراست؛ تا پایان آن صبر کنید.")
            job = Job(id=uuid.uuid4().hex[:12])
            self.jobs[job.id] = job
            self.active = job.id

        proj = self.workspace / "jobs" / job.id
        proj.mkdir(parents=True, exist_ok=True)

        scenes: list[dict] = []
        for i, sc in enumerate(scenes_in, start=1):
            if not isinstance(sc, dict) or "type" not in sc:
                raise StudioError(f"صحنه #{i} ناقص است.")
            out_sc = {k: v for k, v in sc.items() if k != "file" and v is not None}
            f = sc.get("file") or {}
            if f.get("content_b64"):
                name = _safe_name(str(f.get("name") or "scene.bin"), i)
                (proj / name).write_bytes(base64.b64decode(f["content_b64"]))
                out_sc["html_file"] = name          # مسیر نسبی به YAML
            scenes.append(out_sc)

        meta_in = data.get("meta") or {}
        story: dict = {
            "version": 1,
            "meta": _clean({
                "title": meta_in.get("title") or "ویدیوی من",
                "output": "output/final.mp4",
                "width": meta_in.get("width", 1080),
                "height": meta_in.get("height", 1920),
                "fps": meta_in.get("fps", 30),
                "theme": meta_in.get("theme") or None,
            }),
            "audio": {},
            "scenes": scenes,
        }

        audio = data.get("audio") or {}
        for key in ("voiceover", "music"):
            f = audio.get(key) or {}
            if f.get("content_b64"):
                name = _safe_name(str(f.get("name") or f"{key}.bin"), key)
                (proj / name).write_bytes(base64.b64decode(f["content_b64"]))
                story["audio"][key] = name
        for key in ("music_volume", "ducking"):
            if audio.get(key) is not None:
                story["audio"][key] = audio[key]

        yaml_path = proj / "storyboard.yaml"
        yaml_path.write_text(
            yaml.safe_dump(story, allow_unicode=True, sort_keys=False, width=1000),
            encoding="utf-8",
        )
        try:
            Storyboard.load(yaml_path)       # همان اعتبارسنجی CLI
        except StoryboardError as exc:
            raise StudioError(str(exc)) from None
        return job, yaml_path

    # ---------- اجرای رندر ----------
    def start_render(self, job: Job, yaml_path: Path, options: dict) -> None:
        job.status = "rendering"

        def _echo(msg: str) -> None:
            job.log.append(str(msg))

        def _run() -> None:
            try:
                out = Renderer(
                    yaml_path,
                    engine=options.get("engine", "auto"),
                    quality=options.get("quality", "delivery"),
                    crf=int(options.get("crf", 18)),
                    sub_source=options.get("sub_source", "auto"),
                    whisper_model=options.get("whisper_model", "small"),
                    whisper_language=options.get("language", "fa"),
                    echo=_echo,
                ).render()
                job.out = out
                srt = out.with_suffix(".srt")
                job.srt = srt if srt.is_file() else None
                job.status = "done"
                job.log.append("✔ تمام شد — ویدیو آماده‌ی دانلود است.")
            except Exception as exc:  # noqa: BLE001
                job.status = "error"
                job.error = str(exc)
                job.log.append(f"✗ خطا: {exc}")
                job.log.append(traceback.format_exc(limit=3))

        threading.Thread(target=_run, daemon=True).start()


# ---------------- هندلر HTTP ----------------

class _Handler(BaseHTTPRequestHandler):
    """مسیرهای API؛ وضعیت سرور در متغیرهای کلاس ست می‌شود."""

    studio: Studio
    index_path: Path
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt: str, *args) -> None:  # noqa: ANN401
        pass

    # --- ارسال فایل با پشتیبانی Range (برای پخش‌کننده‌ی ویدیوی مرورگر) ---
    def _send_file(self, p: Path, extra_headers: dict | None = None) -> None:
        if not p.is_file():
            self._json(404, {"error": f"فایل پیدا نشد: {p.name}"})
            return
        size = p.stat().st_size
        ctype = _CONTENT_TYPES.get(p.suffix.lower(), "application/octet-stream")
        rng = self.headers.get("Range")
        start, end, status = 0, size - 1, 200
        if rng and rng.startswith("bytes="):
            try:
                part = rng[6:].split(",")[0]
                a, _, b = part.partition("-")
                if a:
                    start = int(a)
                if b:
                    end = int(b)
                elif a:
                    end = min(start + 4 * 1024 * 1024 - 1, size - 1)
                status = 206
            except ValueError:
                start, end, status = 0, size - 1, 200
        if start > end or start < 0 or end >= size or start >= size:
            self.send_response(416)
            self.send_header("Content-Range", f"bytes */{size}")
            self.end_headers()
            return
        length = end - start + 1
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(length))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "no-store")
        if status == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        for k, v in (extra_headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        try:
            with p.open("rb") as fh:
                fh.seek(start)
                remaining = length
                while remaining > 0:
                    chunk = fh.read(min(1 << 20, remaining))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remaining -= len(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _json(self, code: int, obj: dict) -> None:
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    # --- مسیرها ---
    def do_GET(self) -> None:  # noqa: N802
        u = urlparse(self.path)
        q = parse_qs(u.query)
        if u.path == "/":
            self._send_file(self.index_path)
        elif u.path.startswith("/font/"):
            name = Path(u.path[len("/font/"):]).name
            if name in _FONT_WHITELIST:
                self._send_file(fonts_dir() / name)
            else:
                self._json(404, {"error": "فونت مجاز نیست."})
        elif u.path == "/api/status":
            job = self.studio.jobs.get((q.get("id") or [""])[0])
            if job is None:
                self._json(404, {"error": "job پیدا نشد."})
            else:
                self._json(200, job.snapshot())
        elif u.path == "/api/download":
            job = self.studio.jobs.get((q.get("id") or [""])[0])
            if job is None:
                self._json(404, {"error": "job پیدا نشد."})
                return
            which = (q.get("which") or ["video"])[0]
            p = job.out if which == "video" else job.srt
            if p is None or not p.is_file():
                self._json(404, {"error": "فایل هنوز آماده نیست."})
                return
            if not p.resolve().is_relative_to(self.studio.workspace.resolve()):
                self._json(403, {"error": "مسیر مجاز نیست."})
                return
            self._send_file(p, {"Content-Disposition": f'attachment; filename="{p.name}"'})
        elif u.path == "/api/ping":
            self._json(200, {"ok": True, "version": VERSION})
        else:
            self._json(404, {"error": "مسیر ناشناخته."})

    def do_POST(self) -> None:  # noqa: N802
        u = urlparse(self.path)
        if u.path != "/api/render":
            self._json(404, {"error": "مسیر ناشناخته."})
            return
        try:
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = 0
            if not (0 < length <= _MAX_BODY):
                raise StudioError("حجم درخواست نامعتبر است.")
            try:
                data = json.loads(self.rfile.read(length).decode("utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError) as exc:
                raise StudioError(f"JSON نامعتبر: {exc}") from None
            job, yaml_path = self.studio.build_project(data)
            self.studio.start_render(job, yaml_path, data.get("options") or {})
            self._json(200, {"id": job.id, "status": job.status})
        except StudioError as exc:
            self._json(400, {"error": str(exc)})
        except Exception as exc:  # noqa: BLE001
            self._json(500, {"error": f"خطای سرور: {exc}"})


# ---------------- ساخت و اجرای سرور ----------------

def make_server(workspace: str | Path, host: str = "127.0.0.1",
                port: int = 0) -> ThreadingHTTPServer:
    """ساخت سرور استودیو (برای CLI و تست‌ها)؛ اجرا با serve_forever()."""
    ws = Path(workspace).expanduser().resolve()
    (ws / "jobs").mkdir(parents=True, exist_ok=True)
    index = assets_dir() / "web" / "index.html"
    if not index.is_file():
        raise RuntimeError(f"فایل رابط کاربری پیدا نشد: {index}")

    class Handler(_Handler):
        pass
    Handler.studio = Studio(ws)
    Handler.index_path = index

    server = ThreadingHTTPServer((host, port), Handler)
    server.daemon_threads = True
    server.studio = Handler.studio        # دسترسی تست‌ها/CLI به وضعیت
    return server


def serve(host: str = "127.0.0.1", port: int = 8000,
          workspace: str | Path | None = None, open_browser: bool = True) -> None:
    """اجرای سرور استودیو (بلوکه‌کننده تا Ctrl+C)."""
    ws = Path(workspace or "moshengarfi-web").expanduser().resolve()
    ws.mkdir(parents=True, exist_ok=True)
    server = make_server(ws, host, port)
    shown_host = host if host not in ("0.0.0.0", "") else "127.0.0.1"
    url = f"http://{shown_host}:{server.server_address[1]}"
    print(f"🎬 استودیوی موشن‌گرفی — نسخه {VERSION}")
    print(f"   آدرس: {url}")
    print(f"   پوشه‌ی کار: {ws}")
    print("   برای پایان: Ctrl+C")
    if open_browser:
        try:
            webbrowser.open(url)
        except Exception:  # noqa: BLE001
            pass
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nپایان.")
    finally:
        server.server_close()
