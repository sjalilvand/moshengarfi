"""تست‌های مدل استوری‌بورد."""
import pytest

from moshengarfi.storyboard import Storyboard, StoryboardError

VALID = """
version: 1
meta:
  title: تست
  output: output/t.mp4
  fps: 30
audio:
  music: music.wav
  music_volume: 0.25
scenes:
  - { type: title, duration: 3.0, badge: ب, title: ت, subtitle: ز }
  - { type: kinetic, duration: 4.0, lines: [الف, ب] }
  - type: chart
    duration: 5.0
    heading: ه
    data:
      - { label: الف, value: 40, unit: ساعت }
      - { label: ب, value: 10, unit: ساعت, highlight: true }
"""


def test_load_valid(tmp_path):
    sb_file = tmp_path / "sb.yaml"
    sb_file.write_text(VALID, encoding="utf-8")
    sb = Storyboard.load(sb_file)
    assert len(sb.scenes) == 3
    assert sb.scenes[0].type == "title"
    assert sb.total_duration == pytest.approx(12.0)
    assert sb.scene_starts == [0.0, 3.0, 7.0]
    assert sb.width == 1080 and sb.height == 1920


def test_theme_defaults_merged(tmp_path):
    sb_file = tmp_path / "sb.yaml"
    sb_file.write_text("version: 1\nscenes:\n  - { type: title, duration: 2, title: x }\n",
                       encoding="utf-8")
    sb = Storyboard.load(sb_file)
    assert sb.theme["bg"] == "#0B1220"
    assert sb.theme["accent"] == "#2DD4BF"


def test_missing_required_field(tmp_path):
    sb_file = tmp_path / "sb.yaml"
    sb_file.write_text(
        "version: 1\nscenes:\n  - { type: title, duration: 2 }\n", encoding="utf-8"
    )
    with pytest.raises(StoryboardError) as e:
        Storyboard.load(sb_file)
    assert "title" in str(e.value)


def test_invalid_scene_type(tmp_path):
    sb_file = tmp_path / "sb.yaml"
    sb_file.write_text(
        "version: 1\nscenes:\n  - { type: nope, duration: 2 }\n", encoding="utf-8"
    )
    with pytest.raises(StoryboardError):
        Storyboard.load(sb_file)


def test_chart_needs_two_points(tmp_path):
    sb_file = tmp_path / "sb.yaml"
    sb_file.write_text(
        "version: 1\nscenes:\n  - type: chart\n    duration: 2\n    heading: h\n"
        "    data:\n      - { label: a, value: 1 }\n",
        encoding="utf-8",
    )
    with pytest.raises(StoryboardError):
        Storyboard.load(sb_file)


def test_invalid_fps(tmp_path):
    sb_file = tmp_path / "sb.yaml"
    sb_file.write_text(
        "version: 1\nmeta: { fps: 33 }\nscenes:\n  - { type: title, duration: 2, title: x }\n",
        encoding="utf-8",
    )
    with pytest.raises(StoryboardError):
        Storyboard.load(sb_file)


def test_per_scene_voiceover_all_or_none(tmp_path):
    (tmp_path / "a.wav").write_bytes(b"RIFFdummy")  # فایل باید وجود داشته باشد
    sb_file = tmp_path / "sb.yaml"
    sb_file.write_text(
        "version: 1\nscenes:\n"
        "  - { type: title, duration: 2, title: x, voiceover: a.wav }\n"
        "  - { type: kinetic, duration: 2, lines: [ب] }\n",
        encoding="utf-8",
    )
    with pytest.raises(StoryboardError) as e:
        Storyboard.load(sb_file)
    assert "همه‌ی" in str(e.value)


def test_voiceover_file_must_exist(tmp_path):
    sb_file = tmp_path / "sb.yaml"
    sb_file.write_text(
        "version: 1\nscenes:\n  - { type: title, duration: 2, title: x, voiceover: null }\n",
        encoding="utf-8",
    )
    sb = Storyboard.load(sb_file)  # voiceover خالی → نادیده گرفته می‌شود
    assert sb.scenes[0].voiceover_audio is None


def test_html_scene_loads(tmp_path):
    (tmp_path / "page.html").write_text("<p>سلام</p>", encoding="utf-8")
    sb_file = tmp_path / "sb.yaml"
    sb_file.write_text(
        "version: 1\nscenes:\n  - { type: html, duration: 6, html_file: page.html }\n",
        encoding="utf-8",
    )
    sb = Storyboard.load(sb_file)
    assert sb.scenes[0].type == "html"
    assert sb.scenes[0].html_file == tmp_path / "page.html"
    assert sb.scenes[0].auto_motion is True  # پیش‌فرض: روشن


def test_html_scene_missing_file(tmp_path):
    sb_file = tmp_path / "sb.yaml"
    sb_file.write_text(
        "version: 1\nscenes:\n  - { type: html, duration: 6, html_file: nope.html }\n",
        encoding="utf-8",
    )
    with pytest.raises(StoryboardError) as e:
        Storyboard.load(sb_file)
    assert "HTML" in str(e.value)


def test_html_scene_auto_motion_off(tmp_path):
    (tmp_path / "p.html").write_text("<p>سلام</p>", encoding="utf-8")
    sb_file = tmp_path / "sb.yaml"
    sb_file.write_text(
        "version: 1\nscenes:\n"
        "  - { type: html, duration: 6, html_file: p.html, auto_motion: false }\n",
        encoding="utf-8",
    )
    sb = Storyboard.load(sb_file)
    assert sb.scenes[0].auto_motion is False
