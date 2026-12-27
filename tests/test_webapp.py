"""تست‌های محیط گرافیکی وب (سرور stdlib + API)."""
import json
import shutil
import threading
import time
import urllib.request
from pathlib import Path

import pytest

from moshengarfi.webapp import make_server

pytestmark = pytest.mark.skipif(
    shutil.which("ffmpeg") is None, reason="FFmpeg نصب نیست"
)


@pytest.fixture()
def server(tmp_path):
    srv = make_server(tmp_path / "ws", host="127.0.0.1", port=0)
    port = srv.server_address[1]
    base = f"http://127.0.0.1:{port}"
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield base, srv
    srv.shutdown()
    srv.server_close()


def _get(base, path):
    with urllib.request.urlopen(base + path, timeout=30) as r:
        return r.status, r.read(), dict(r.headers)


def _post(base, path, obj, timeout=120, allow_error=False):
    req = urllib.request.Request(
        base + path, data=json.dumps(obj).encode("utf-8"),
        headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if not allow_error:
            raise
        return e.code, json.loads(e.read().decode("utf-8"))


def _wait(base, job_id, timeout=180):
    deadline = time.time() + timeout
    while time.time() < deadline:
        _, body, _ = _get(base, f"/api/status?id={job_id}")
        st = json.loads(body.decode("utf-8"))
        if st["status"] in ("done", "error"):
            return st
        time.sleep(1)
    raise AssertionError("رندر به موقع تمام نشد")


def test_index_and_ping(server):
    base, _ = server
    status, body, headers = _get(base, "/")
    assert status == 200
    assert "استودیوی موشن‌گرفی" in body.decode("utf-8")
    assert "font-face" in body.decode("utf-8")
    assert "text/html" in headers["Content-Type"]
    status, body, _ = _get(base, "/api/ping")
    assert json.loads(body.decode("utf-8"))["ok"] is True


def test_font_endpoint(server):
    base, _ = server
    _, body, headers = _get(base, "/font/Vazirmatn-Regular.ttf")
    assert body[:4] == b"\x00\x01\x00\x00" or len(body) > 50_000  # TTF
    with pytest.raises(urllib.error.HTTPError):
        _get(base, "/font/evil.ttf")


def test_render_validation_errors(server):
    base, _ = server
    status, data = _post(base, "/api/render", {"scenes": []}, allow_error=True)
    assert status == 400 and "صحنه" in data["error"]


def test_render_builtin_end_to_end(server):
    base, srv = server
    ws = srv.studio.workspace
    payload = {
        "meta": {"title": "تست وب", "width": 360, "height": 640, "fps": 12},
        "audio": {"music_volume": 0.2, "ducking": True},
        "scenes": [
            {"type": "title", "duration": 2.5, "badge": "وب", "title": "تست",
             "subtitle": "سرور", "voiceover_text": "سلام بر استودیوی وب"},
            {"type": "kinetic", "duration": 2.5,
             "lines": ["خط اول", "خط دوم"], "voiceover_text": "خط اول و خط دوم"},
        ],
        "options": {"engine": "builtin", "sub_source": "script"},
    }
    status, data = _post(base, "/api/render", payload)
    assert status == 200 and data["status"] == "rendering"
    st = _wait(base, data["id"], timeout=180)
    assert st["status"] == "done", st.get("error")
    assert st["hasVideo"] and st["hasSrt"]
    # دانلود ویدیو
    _, body, headers = _get(base, f"/api/download?id={data['id']}&which=video")
    assert len(body) > 50_000 and headers["Content-Type"] == "video/mp4"
    # دانلود SRT
    _, srt, _ = _get(base, f"/api/download?id={data['id']}&which=srt")
    assert " --> " in srt.decode("utf-8")
    # فایل‌های پروژه در پوشه‌ی کار
    proj = ws / "jobs" / data["id"]
    assert (proj / "storyboard.yaml").is_file()


def test_render_html_scene_requires_hyperframes(server):
    base, srv = server
    payload = {
        "meta": {"width": 360, "height": 640, "fps": 12},
        "scenes": [{"type": "html", "duration": 2,
                    "file": {"name": "p.html",
                             "content_b64": __import__("base64").b64encode("<p>سلام</p>".encode()).decode()}}],
        "options": {"engine": "builtin", "sub_source": "none"},
    }
    status, data = _post(base, "/api/render", payload)
    assert status == 200
    st = _wait(base, data["id"], timeout=120)
    assert st["status"] == "error" and "HyperFrames" in st["error"]
