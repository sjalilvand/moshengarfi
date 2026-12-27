"""تست پایپ‌لاین کامل با موتور داخلی (سبک و سریع)."""
import shutil
from pathlib import Path

import pytest

from moshengarfi import ffmpeg_ops as ff
from moshengarfi.pipeline import Renderer

pytestmark = pytest.mark.skipif(
    shutil.which("ffmpeg") is None, reason="FFmpeg نصب نیست"
)

SB = """
version: 1
meta:
  title: تست پایپ‌لاین
  output: output/pipe.mp4
  width: 360
  height: 640
  fps: 12
scenes:
  - { type: title, duration: 2.5, badge: تست, title: موشن‌گرفی کار می‌کند, subtitle: پایپ‌لاین }
  - { type: kinetic, duration: 2.5, lines: [خط اول, خط دوم] }
  - type: chart
    duration: 2.5
    heading: مقایسه
    data:
      - { label: قدیم, value: 45, unit: دقیقه }
      - { label: جدید, value: 2, unit: دقیقه, highlight: true }
  - { type: outro, duration: 2.5, title: شروع کن, cta: example.com }
"""


def test_full_pipeline_builtin(tmp_path):
    sb_file = tmp_path / "storyboard.yaml"
    sb_file.write_text(SB, encoding="utf-8")
    out = Renderer(sb_file, engine="builtin", sub_source="script",
                   echo=lambda *_: None).render()
    assert out.exists() and out.stat().st_size > 50_000
    assert abs(ff.duration_of(out) - 10.0) < 0.6
    srt = out.with_suffix(".srt")
    assert srt.exists()
    assert srt.read_text(encoding="utf-8").count(" --> ") >= 3


def test_no_subs_mode(tmp_path):
    sb_file = tmp_path / "storyboard.yaml"
    sb_file.write_text(SB, encoding="utf-8")
    out = Renderer(sb_file, engine="builtin", sub_source="none",
                   echo=lambda *_: None).render()
    assert out.exists()
    assert not out.with_suffix(".srt").exists()


def test_html_scene_requires_hyperframes(tmp_path):
    (tmp_path / "p.html").write_text("<p>سلام</p>", encoding="utf-8")
    sb_file = tmp_path / "storyboard.yaml"
    sb_file.write_text(
        "version: 1\nscenes:\n  - { type: html, duration: 2, html_file: p.html }\n",
        encoding="utf-8",
    )
    with pytest.raises(RuntimeError) as e:
        Renderer(sb_file, engine="builtin", sub_source="none",
                 echo=lambda *_: None).render()
    assert "HyperFrames" in str(e.value)


def test_init_cli(tmp_path):
    from click.testing import CliRunner
    from moshengarfi.cli import main

    runner = CliRunner()
    result = runner.invoke(main, ["init", str(tmp_path / "myproj")])
    assert result.exit_code == 0
    assert (tmp_path / "myproj" / "storyboard.yaml").exists()
    # اجرای دوم باید خطا بدهد (پوشه خالی نیست)
    result2 = runner.invoke(main, ["init", str(tmp_path / "myproj")])
    assert result2.exit_code != 0
