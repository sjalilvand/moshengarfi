"""تست‌های موتور صحنه‌ها (تولید HTML برای HyperFrames)."""
from moshengarfi.scenes import build_all, fa_digits
from moshengarfi.storyboard import Storyboard

SB = """
version: 1
meta: { width: 1080, height: 1920, fps: 30 }
scenes:
  - { type: title, duration: 4, badge: معرفی, title: موشن‌گرفی, subtitle: زیرنویس فارسی }
  - { type: kinetic, duration: 5, lines: [خط اول, خط دوم, خط سوم] }
  - type: features
    duration: 6
    heading: چرا ما؟
    items:
      - { title: سرعت, desc: سریع است }
      - { title: سادگی, desc: ساده است }
  - type: chart
    duration: 5
    heading: مقایسه
    data:
      - { label: قدیم, value: 45, unit: دقیقه }
      - { label: جدید, value: 2, unit: دقیقه, highlight: true }
  - { type: outro, duration: 4, title: شروع کن, cta: example.com }
"""


def _sb(tmp_path):
    f = tmp_path / "sb.yaml"
    f.write_text(SB, encoding="utf-8")
    return Storyboard.load(f)


def test_fa_digits():
    assert fa_digits(45) == "۴۵"
    assert fa_digits("12") == "۱۲"


def test_html_structure(tmp_path):
    sb = _sb(tmp_path)
    htmls = build_all(sb)
    for html, sc in zip(htmls, sb.scenes):
        assert 'data-width="1080"' in html
        assert 'data-height="1920"' in html
        assert f'data-composition-id="scene_{sc.index:02d}"' in html
        assert 'dir="rtl"' in html
        assert 'src="gsap.min.js"' in html
        assert "Vazirmatn-Regular.ttf" in html
        assert "window.__timelines" in html


def test_kinetic_last_line_accent(tmp_path):
    sb = _sb(tmp_path)
    html = build_all(sb)[1]
    assert 'kline3' in html
    assert "accent" in html


def test_features_persian_icons(tmp_path):
    sb = _sb(tmp_path)
    html = build_all(sb)[2]
    assert "۱" in html and "۲" in html


def test_chart_fractions(tmp_path):
    sb = _sb(tmp_path)
    html = build_all(sb)[3]
    assert '"fractions' in html or "fractions" in html
    assert "۴۵" in html and "دقیقه" in html


def test_outro_cta(tmp_path):
    sb = _sb(tmp_path)
    html = build_all(sb)[4]
    assert "example.com" in html


# ---------------- صحنه‌ی HTML سفارشی ----------------

PAGE_FULL = """<!doctype html>
<html lang="fa">
<head>
<meta charset="UTF-8"/>
<title>تست</title>
<style>body{background:#123456;} h1{font-size:90px;}</style>
</head>
<body>
  <h1>عنوان تست</h1>
  <div class="stats">۱۲۳</div>
  <script>console.log("hello");</script>
</body>
</html>
"""


def _sb_html(tmp_path, extra=""):
    (tmp_path / "page.html").write_text(PAGE_FULL, encoding="utf-8")
    f = tmp_path / "sb.yaml"
    f.write_text(
        "version: 1\nscenes:\n  - { type: html, duration: 8, html_file: page.html"
        + extra + " }\n",
        encoding="utf-8",
    )
    return Storyboard.load(f)


def test_html_scene_scaffold(tmp_path):
    html = build_all(_sb_html(tmp_path))[0]
    # قرارداد HyperFrames
    assert 'data-composition-id="scene_01"' in html
    assert 'data-duration="8.0"' in html
    assert 'data-width="1080"' in html and 'data-height="1920"' in html
    assert "gsap.min.js" in html and "window.__timelines" in html
    assert 'window.__timelines["scene_01"]' in html
    assert "fonts/Vazirmatn-Regular.ttf" in html
    # محتوای کاربر حفظ شده است
    assert "عنوان تست" in html and 'class="stats"' in html
    # استایل‌های head کاربر تزریق شده‌اند
    assert "body{background:#123456;}" in html
    # اسکریپت کاربر بعد از محتوا حفظ شده است
    assert 'console.log("hello")' in html


def test_html_scene_auto_motion_on_by_default(tmp_path):
    html = build_all(_sb_html(tmp_path))[0]
    assert "tl.from(_blocks" in html and "stagger" in html


def test_html_scene_no_auto_motion(tmp_path):
    html = build_all(_sb_html(tmp_path, ", auto_motion: false"))[0]
    assert "tl.from" not in html
    # تایم‌لاین طول‌دهنده همچنان هست (مدت صحنه برای HyperFrames)
    assert 'window.__timelines["scene_01"]' in html


def test_html_scene_fragment_wrapped(tmp_path):
    (tmp_path / "frag.html").write_text("<p>قطعه‌ی ساده</p>", encoding="utf-8")
    f = tmp_path / "sb.yaml"
    f.write_text(
        "version: 1\nscenes:\n  - { type: html, duration: 3, html_file: frag.html }\n",
        encoding="utf-8",
    )
    html = build_all(Storyboard.load(f))[0]
    assert "<!doctype html>" in html
    assert "قطعه‌ی ساده" in html
    assert 'data-composition-id="scene_01"' in html
