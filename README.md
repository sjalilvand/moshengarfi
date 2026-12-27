# موشن‌گرفی 🎬

**از استوری‌بورد YAML تا ویدیوی موشن‌گرافیک عمودی 1080×1920 — با HyperFrames + FFmpeg + Whisper**

موشن‌گرفی یک پایپ‌لاین متن‌باز فارسی‌محور است که به‌جای ادیتور ویدیو، یک فایل متنی می‌خواند و خروجی MP4 آماده‌ی انتشار (اینستاگرام ریلز / یوتیوب شورتس / تیک‌تاک) می‌سازد: صحنه‌های انیمیشنی با متن کینتیک، نمودار متحرک، زیرنویس فارسی حک‌شده و میکس گفتار و موسیقی.

---

## نقش هر ابزار

| ابزار | نقش در پایپ‌لاین | لینک |
|---|---|---|
| **HyperFrames** (HeyGen) | تبدیل صحنه‌های کدمحور (HTML + GSAP) به ویدیوی انیمیشن 1080×1920 | [github.com/heygen-com/hyperframes](https://github.com/heygen-com/hyperframes) |
| **FFmpeg** | کات/اتصال صحنه‌ها، میکس گفتار و موسیقی با داکینگ، نرمال‌سازی بلندی (EBU R128)، حک زیرنویس و خروجی نهایی MP4 | [github.com/FFmpeg/FFmpeg](https://github.com/FFmpeg/FFmpeg) |
| **OpenAI Whisper** | استخراج زمان‌بندی دقیق گفتار (کلمه‌به‌کلمه) برای زیرنویس فارسی SRT/ASS | [github.com/openai/whisper](https://github.com/openai/whisper) |

## معماری

```
storyboard.yaml ──► moshengarfi (پایتون)
     │
     ├─► موتور صحنه‌ها (قالب‌های Jinja2، RTL، فونت Vazirmatn)
     │        └─► HyperFrames CLI  (npx, headless Chrome)  ──► scene_XX.mp4
     │                  (در نبود Node.js: موتور داخلی Pillow ──► scene_XX.mp4)
     │
     ├─► لایه‌ی صدا: گویندگان صحنه‌به‌صحنه / فایل سراسری + موسیقی
     │
     └─► Whisper  ──► کیوهای زیرنویس (word-level)  ──► SRT + ASS فارسی
              │
              ▼
        FFmpeg (یک پاس): concat صحنه‌ها + حک زیرنویس ASS + میکس/داکینگ + loudnorm
              ▼
        output/app_intro.mp4  (+ فایل .srt کنار خروجی)
```

## پیش‌نیازها

- Python ≥ 3.10
- FFmpeg (با libass — نسخه‌های استاندارد لینوکس/مک/ویندوز دارند)
- Node.js ≥ 22.19 و npm — **فقط برای موتور HyperFrames**؛ بدون Node هم می‌شود (موتور داخلی)
- برای زیرنویس خودکار: `openai-whisper` (اختیاری؛ در نبود آن از زیرنویسِ متن استفاده می‌شود)

## نصب

```bash
git clone https://github.com/sjalilvand/moshengarfi
cd moshengarfi
pip install -e .
pip install -e ".[asr]"        # اگر زیرنویس خودکار Whisper می‌خواهید
moshengarfi doctor             # بررسی آماده‌بودن همه‌چیز
```

## شروع سریع

```bash
# ۱) رندر دموی آماده (معرفی اپلیکیشن موشن‌گرفی، ۴۶ ثانیه)
moshengarfi render demo/storyboard.yaml

# ۲) محیط گرافیکی وب: آپلود فایل و ساخت ویدیو در مرورگر
moshengarfi web                  # http://127.0.0.1:8000 باز می‌شود

# ۳) ساخت پروژه‌ی خودتان
moshengarfi init my-video
cd my-video          # storyboard.yaml را ویرایش کنید
moshengarfi render storyboard.yaml
```

خروجی: `output/*.mp4` با ابعاد 1080×1920، زیرنویس حک‌شده و فایل `.srt` جدا.
نتیجه‌ی اجرای همین دستور روی این ریپو به‌صورت آماده در `demo/sample/app_intro.mp4` قرار دارد.

## استودیوی وب (محیط گرافیکی)

`moshengarfi web` یک رابط گرافیکی RTL تک‌فایل در مرورگر باز می‌کند؛ سرور فقط با کتابخانه‌های استاندارد پایتون است (بدون وابستگی جدید):

- **آپلود درگ‌ودراپ**: فایل HTML → صحنه‌ی سفارشی با موشن ورود خودکار؛ TXT/MD → صحنه‌های متن کینتیک خودکار (تکه‌به‌تکه، با متن گویندگان)؛ تصویر (PNG/JPG/WEBP/SVG) → صحنه‌ی تصویر تمام‌صفحه؛ صوت (WAV/MP3/M4A) → گفتار (زیرنویس Whisper) یا موسیقی پس‌زمینه، با نقش قابل تعویض.
- **سازنده‌ی صحنه**: افزودن/جابه‌جایی/حذف صحنه‌های `title` / `kinetic` / `features` / `chart` / `outro` / `html` با فیلدهای کامل، مدت و متن گویندگان؛ پیش‌نمایش زنده‌ی HTML داخل کارت.
- **تم و ابعاد**: قالب عمودی ۹:۱۶ / مربع / افقی + سه پالت آماده و انتخابگر رنگ.
- **رندر زنده**: لاگ پیشرفت، پخش‌کننده‌ی ویدیو و دانلود MP4 + SRT؛ پروژه‌ها و خروجی‌ها در `moshengarfi-web/jobs/<id>/` ذخیره می‌شوند.
- گزینه‌ها: `--host`، `--port/-p`، `--workspace`، `--no-open`.

```bash
moshengarfi web -p 8080 --workspace ~/my-projects --no-open
```

### گزینه‌های پرکاربرد رندر

```bash
moshengarfi render demo/storyboard.yaml \
  --engine auto            # hyperframes | builtin | auto (پیش‌فرض)
  --quality delivery       # draft | standard | looks | delivery (کیفیت HyperFrames)
  --sub-source auto        # whisper | script | none | auto
  --whisper-model small    # tiny | base | small | medium | large | turbo
  --crf 18                 # کیفیت کدگذاری نهایی
  --keep-temp              # نگه‌داشتن صحنه‌های میانی
```

## انواع صحنه

| نوع | کاربرد | فیلدهای اصلی |
|---|---|---|
| `title` | اسلاید عنوان با بَج و خط تأکیدی | `badge`، `title`، `subtitle` |
| `kinetic` | متن کینتیک کلمه‌به‌کلمه | `lines`، `emphasize_last` |
| `features` | فهرست ویژگی‌ها با کارت | `heading`، `items[title,desc]` |
| `chart` | نمودار میله‌ای متحرک RTL با شمارنده‌ی ارقام فارسی | `heading`، `data[label,value,unit,highlight]` |
| `outro` | پایان‌بندی با لوگو و دکمه‌ی CTA | `title`، `subtitle`، `cta`، `logo` |
| `html` | صحنه‌ی سفارشی از فایل HTML خودتان (فقط موتور HyperFrames) | `html_file`، `auto_motion` |

هر صحنه می‌تواند `voiceover` (فایل صوت) و `voiceover_text` (متن گویندگان) داشته باشد؛ مدت هر صحنه با `duration` تعیین می‌شود.

### صحنه‌ی HTML سفارشی

با نوع `html` می‌توانید طراحی خودتان را به‌عنوان یک صحنه بدهید:

```yaml
- type: html
  duration: 10
  html_file: my-design.html   # مسیر نسبت به فایل YAML
  auto_motion: true           # ورود پله‌ای خودکار بلاک‌های اصلی با GSAP
```

برنامه فایل شما را داخل scaffold استاندارد می‌گذارد: بوم ۱۰۸۰×۱۹۲۰، فونت Vazirmatn، متغیرهای تم (`--bg`، `--accent` و…) و تایم‌لاین GSAP با قرارداد رسمی HyperFrames (`data-composition-id`, `window.__timelines`). اسکریپت‌ها و استایل‌های شما حفظ می‌شوند و با `auto_motion` بلاک‌های اصلی صفحه پله‌ای وارد صحنه می‌شوند. صفحه را برای ابعاد بوم طراحی کنید؛ چون رندر فریم‌به‌فریم و deterministic است، برای انیمیشن از GSAP یا همین `auto_motion` استفاده کنید (انیمیشن‌های CSS تضمینی اجرا نمی‌شوند). نمونه‌ی کامل در `demo/custom/`.

## زیرنویس فارسی

- **منبع زمان‌بندی**: `--sub-source whisper` روی فایل گفتار (پیشنهادی، دقیقِ کلمه‌به‌کلمه) یا `script` روی `voiceover_text` صحنه‌ها (تقریبی، بدون ASR). حالت `auto` اول Whisper را امتحان می‌کند.
- **خروجی**: فایل `.srt` کنار ویدیو + زیرنویس `.ass` حک‌شده در ویدیو با فونت [Vazirmatn](https://github.com/rastikerdar/vazirmatn) (مجوز OFL، داخل پروژه همراه است).
- نرمال‌سازی خودکار نویسه‌های عربی (ي→ی، ك→ک) و شکست هوشمند خطوط.

فقط زیرنویس (بدون رندر ویدیو):

```bash
moshengarfi subtitles narration.wav --model small --language fa
```

## API پایتون

```python
from moshengarfi import Storyboard
from moshengarfi.pipeline import Renderer
from moshengarfi.subs import transcribe, cues_from_whisper, write_srt

out = Renderer(
    "demo/storyboard.yaml",
    engine="auto",            # یا "builtin" بدون Node.js
    whisper_model="small",
    sub_source="auto",
).render()
print(out)  # مسیر MP4 نهایی
```

## دو موتور رندر

- **`hyperframes`** (پیش‌فرض): هر صحنه یک صفحه‌ی HTML با تایم‌لاین GSAP است که با `hyperframes render` و headless Chrome به MP4 تبدیل می‌شود — دقیقاً همان قرارداد رسمی HyperFrames (`data-composition-id`, `data-start`, `data-duration`, `window.__timelines`). بار اول به‌طور خودکار در کش نصب می‌شود.
- **`builtin`**: موتور جایگزین کامل با Pillow که همان استوری‌بورد را فریم‌به‌فریم می‌کشد — وقتی Node.js ندارید یا HyperFrames نصب نشد. (`--engine builtin`)

## ساختار پروژه

```
moshengarfi/
├── moshengarfi/            # پکیج پایتون
│   ├── cli.py              # init / render / subtitles / doctor
│   ├── pipeline.py         # هماهنگ‌کننده
│   ├── storyboard.py       # مدل + اعتبارسنجی YAML
│   ├── scenes.py           # تولید HTML صحنه‌ها
│   ├── render_hyper.py     # پل HyperFrames
│   ├── render_builtin.py   # موتور جایگزین Pillow
│   ├── ffmpeg_ops.py       # کات/میکس/نرمال‌سازی/خروجی
│   ├── subs.py             # Whisper + SRT/ASS فارسی
│   └── assets/             # قالب‌ها، فونت Vazirmatn، gsap.min.js
├── demo/                   # دموی «معرفی اپ» + ابزار ساخت دارایی‌ها
├── tests/                  # pytest
└── docs/                   # معماری و راهنمای کامل
```

## عیب‌یابی

- `moshengarfi doctor` وضعیت همه‌ی وابستگی‌ها را نشان می‌دهد.
- «npm پیدا نشد» → Node.js را نصب کنید یا `--engine builtin` بزنید.
- «بسته‌ی openai-whisper نصب نیست» → `pip install openai-whisper` یا `--sub-source script`.
- کش مدل‌های Whisper در مکان پیش‌فرض دانلود می‌شود؛ مسیر دلخواه: `--download-root`.

## مجوزها

- کد پروژه: MIT (فایل [LICENSE](LICENSE))
- فونت Vazirmatn: SIL Open Font License (`moshengarfi/assets/fonts/OFL.txt`)
- GSAP: مجوز استاندارد GreenSock (فایل وندورشده در `moshengarfi/assets/vendor/`)

---

## English

**moshengarfi** turns a YAML storyboard into a 1080×1920 vertical motion-graphics video using **HyperFrames** (HTML/GSAP scenes rendered by headless Chrome), **FFmpeg** (concat, audio mixing with ducking, EBU R128 loudness normalization, subtitle burn-in) and **OpenAI Whisper** (word-level speech timing for Persian subtitles).

```bash
pip install -e ".[asr]"
moshengarfi doctor
moshengarfi render demo/storyboard.yaml     # 46s app-introduction demo
moshengarfi init my-video && cd my-video    # edit storyboard.yaml, then:
moshengarfi render storyboard.yaml
```

Scene types: `title`, `kinetic`, `features`, `chart`, `outro`, plus custom `html` scenes built from your own HTML file (`html_file` + optional `auto_motion` entrance animation via GSAP; HyperFrames engine only) — all RTL-ready with the bundled Vazirmatn font. If Node.js is unavailable, `--engine builtin` renders the same storyboard with a pure-Python (Pillow) engine. Subtitles come from Whisper word timestamps (SRT sidecar + burned-in ASS); a script-based approximate timing mode works without ASR. A built-in browser GUI (`moshengarfi web`) accepts drag-and-drop uploads (HTML/TXT/images/audio), builds scenes, renders in the background and streams the MP4/SRT back — standard library only. Python API:

```python
from moshengarfi.pipeline import Renderer
Renderer("demo/storyboard.yaml", engine="auto").render()
```

See `docs/usage.md` for the full YAML/CLI reference and `docs/architecture.md` for the pipeline internals. License: MIT (code), SIL OFL (Vazirmatn font).
