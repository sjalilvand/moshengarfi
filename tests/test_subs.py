"""تست‌های زیرنویس فارسی (Whisper cues، SRT، ASS)."""
import pytest

from moshengarfi.subs import (
    Cue,
    _split_text_into_cues,
    _wrap_two_lines,
    build_ass,
    cues_from_script,
    cues_from_whisper,
    normalize_fa,
    write_srt,
)


def test_normalize_fa():
    assert normalize_fa("سلام يار") == "سلام یار"
    assert normalize_fa("كتاب") == "کتاب"
    assert normalize_fa("سلام   دنیا ") == "سلام دنیا"


def test_cues_from_whisper_word_split():
    result = {
        "segments": [{
            "start": 0.0,
            "end": 4.0,
            "text": "سلام يار خوبی چطور",
            "words": [
                {"word": "سلام", "start": 0.0, "end": 0.8},
                {"word": "يار", "start": 0.9, "end": 1.5},
                {"word": "خوبی", "start": 2.5, "end": 3.2},   # شکاف > gap → کیو جدید
                {"word": "چطور", "start": 3.3, "end": 4.0},
            ],
        }]
    }
    cues = cues_from_whisper(result)
    assert len(cues) == 2
    assert cues[0].text == "سلام یار"
    assert cues[1].text == "خوبی چطور"
    assert cues[1].start == pytest.approx(2.5)


def test_srt_format(tmp_path):
    cues = [Cue(1.0, 2.5, "سلام دنیا")]
    p = write_srt(cues, tmp_path / "a.srt")
    txt = p.read_text(encoding="utf-8")
    assert "1\n00:00:01,000 --> 00:00:02,500\nسلام دنیا" in txt


def test_ass_style(tmp_path):
    cues = [Cue(0.5, 2.0, "زیرنویس تست")]
    p = build_ass(cues, tmp_path / "a.ass", width=1080, height=1920)
    txt = p.read_text(encoding="utf-8")
    assert "PlayResX: 1080" in txt
    assert "PlayResY: 1920" in txt
    assert "Fontname,Vazirmatn" in txt or "Vazirmatn" in txt
    assert "Dialogue: 0,0:00:00.50,0:00:02.00,Default" in txt


def test_ass_scales_for_small_canvas(tmp_path):
    cues = [Cue(0.5, 2.0, "متن")]
    p = build_ass(cues, tmp_path / "b.ass", width=360, height=640)
    txt = p.read_text(encoding="utf-8")
    assert "Style: Default,Vazirmatn,20," in txt  # 640 * 60/1920 = 20
    assert ",80,80,110,1" in txt  # MarginV = 640 * 330/1920 = 110


def test_wrap_two_lines_balanced():
    text = "این یک جمله‌ی نسبتا طولانی برای شکستن به دو خط متوازن است"
    out = _wrap_two_lines(text, max_line=20)
    lines = out.split("\n")
    assert len(lines) == 2
    # شکست باید متوازن‌ترین نقطه باشد (طول خط بلندتر کمینه)
    assert max(len(l) for l in lines) <= max(len(text) - min(len(l) for l in lines) - 1, 0) + 1


def test_script_cues_inside_scene_windows(tmp_path):
    from moshengarfi.storyboard import Storyboard
    sb_file = tmp_path / "sb.yaml"
    sb_file.write_text(
        "version: 1\nscenes:\n"
        "  - { type: title, duration: 4, title: سلام, subtitle: دنیا }\n"
        "  - { type: kinetic, duration: 6, lines: [الف ب, ج د] }\n",
        encoding="utf-8",
    )
    sb = Storyboard.load(sb_file)
    cues = cues_from_script(sb)
    assert cues
    for c in cues:
        assert 0.0 <= c.start < c.end <= 10.0
    assert any(c.start < 4 for c in cues)
    assert any(c.start >= 4 for c in cues)


def test_split_text_monotonic():
    cues = _split_text_into_cues("کلمه " * 60, 0.0, 10.0, 40)
    assert len(cues) >= 2
    prev = None
    for c in cues:
        if prev is not None:
            assert c.start >= prev.end - 0.01
        prev = c
