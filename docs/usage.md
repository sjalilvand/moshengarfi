# راهنمای کامل استفاده از موشن‌گرفی

## ۱) ساخت پروژه‌ی جدید

```bash
moshengarfi init my-video
cd my-video
```

ساختار ساخته‌شده:

```
my-video/
├── storyboard.yaml      ← استوری‌بورد نمونه؛ ویرایشش کنید
├── assets/voiceover/    ← فایل‌های گفتار (اختیاری)
├── assets/music/        ← موسیقی پس‌زمینه (اختیاری)
└── output/              ← خروجی‌ها اینجا می‌روند
```

## ۲) رندر

```bash
moshengarfi render storyboard.yaml
```

| گزینه | مقادیر | توضیح |
|---|---|---|
| `--out / -o` | مسیر فایل | خروجی MP4 (پیش‌فرض: از `meta.output`) |
| `--engine` | `auto` \| `hyperframes` \| `builtin` | موتور رندر صحنه |
| `--quality` | `draft` \| `standard` \| `looks` \| `delivery` | کیفیت رندر HyperFrames |
| `--crf` | عدد (پیش‌فرض ۱۸) | کیفیت کدگذاری نهایی (کمتر = کیفیت بالاتر) |
| `--workers` | عدد | ورکرهای موازی HyperFrames (هر ورکر ~۲۵۶MB رم) |
| `--sub-source` | `auto` \| `whisper` \| `script` \| `none` | منبع زمان‌بندی زیرنویس |
| `--whisper-model` | `tiny` \| `base` \| `small` \| `medium` \| `large` \| `turbo` | مدل Whisper |
| `--language` | کد زبان (پیش‌فرض `fa`) | زبان گفتار برای Whisper |
| `--keep-temp` | پرچم | نگه‌داشتن صحنه‌ها و subs.ass |
| `--reuse-scenes` | پرچم | استفاده‌ی مجدد از صحنه‌های رندرشده با همان مدت |

نکته: `auto` بودن موتور یعنی اگر Node.js/HyperFrames در دسترس نبود، خودکار موتور داخلی استفاده می‌شود.

## ۲+۱) استودیوی وب — محیط گرافیکی

```bash
moshengarfi web                  # مرورگر روی http://127.0.0.1:8000 باز می‌شود
moshengarfi web -p 8080 --no-open --workspace ~/my-projects
```

| بخش | کارکرد |
|---|---|
| مشخصات پروژه | عنوان، fps، قالب ابعاد (۹:۱۶ / ۱:۱ / ۱۶:۹)، سه پالت آماده + انتخابگر رنگ |
| آپلود فایل‌ها | درگ‌ودراپ: HTML → صحنه‌ی سفارشی؛ TXT/MD → صحنه‌های کینتیک خودکار؛ تصویر → صحنه‌ی تمام‌صفحه؛ صوت → گفتار یا موسیقی (نقش قابل تعویض) |
| صحنه‌ها | افزودن/مرتب‌سازی/حذف همه‌ی انواع صحنه؛ فیلدها، مدت، متن گویندگان؛ پیش‌نمایش زنده‌ی HTML |
| رندر | موتور/کیفیت/CRF/زیرنویس/مدل Whisper؛ دکمه‌ی «ساخت ویدیو» |
| وضعیت | لاگ زنده + پخش ویدیو + دانلود MP4 و SRT |

- سرور فقط با کتابخانه‌های استاندارد پایتون است و رندرها را پس‌زمینه‌ای اجرا می‌کند؛ در هر لحظه یک رندر فعال.
- هر رندر یک پروژه‌ی مستقل می‌سازد: `moshengarfi-web/jobs/<id>/` شامل `storyboard.yaml` تولیدشده، فایل‌های آپلودی، MP4 و SRT. می‌توانید همان پوشه را بعداً با CLI دوباره رندر کنید.
- اگر گفتار آپلود کنید و زیرنویس «خودکار» باشد، Whisper زمان‌بندی دقیق می‌سازد؛ در نبود گفتار، از «متن گویندگان» هر صحنه زمان‌بندی تقریبی گرفته می‌شود.
- صحنه‌های HTML فقط با موتور HyperFrames رندر می‌شوند (نیاز به Node.js ۲۲+).

## ۳) استوری‌بورد — مرجع کامل

```yaml
version: 1

meta:
  title: «نام پروژه»              # فقط نمایشی
  output: output/final.mp4        # مسیر خروجی (نسبی به فایل YAML)
  width: 1080                     # عمودی پیشنهادی
  height: 1920
  fps: 30                         # 12 | 15 | 24 | 25 | 30 | 50 | 60
  theme:                          # رنگ‌ها (مینیمال تخت)
    bg: "#0B1220"
    text: "#F8FAFC"
    accent: "#2DD4BF"
    muted: "#94A3B8"
    card: "#131C2E"
    accent_soft: "#12312F"

audio:
  voiceover: assets/voiceover/all.wav   # یا فایل سراسری؛ یا صحنه‌به‌صحنه
  music: assets/music/theme.m4a         # اختیاری
  music_volume: 0.25                    # 0 تا 1.5
  ducking: true                         # کم‌شدن موسیقی زیر گفتار
  loudnorm: { i: -16.0, tp: -1.5, lra: 11.0 }

scenes:
  - type: title
    duration: 4.5              # ثانیه (۰.۵ تا ۶۰)
    badge: معرفی               # اختیاری — بَج بالای عنوان
    title: عنوان بزرگ
    subtitle: توضیح یک‌خطی
    # voiceover: vo_01.wav           # فایل صوت این صحنه (یا همه‌ی صحنه‌ها)
    # voiceover_text: متن گویندگان    # برای زیرنویس بدون ASR

  - type: kinetic
    duration: 5.0
    lines: [خط اول, خط دوم, خط پایانی]
    emphasize_last: true             # خط آخر فیروزه‌ای شود

  - type: features
    duration: 8.0
    heading: چرا ما؟
    items:                           # ۲ تا ۴ آیتم پیشنهاد می‌شود
      - { title: ویژگی, desc: توضیح کوتاه }

  - type: chart
    duration: 6.0
    heading: مقایسه
    data:
      - { label: قبل, value: 45, unit: دقیقه }
      - { label: بعد, value: 2, unit: دقیقه, highlight: true }

  - type: outro
    duration: 4.5
    title: شروع کن
    subtitle: یک جمله‌ی پایانی
    cta: github.com/you/repo
    logo: م                          # حرف/نماد داخل مربع فیروزه‌ای

  - type: html                 # صحنه‌ی سفارشی از فایل HTML خودتان — فقط موتور HyperFrames
    duration: 10.0
    html_file: my-design.html  # مسیر فایل HTML نسبت به همین YAML (الزامی؛ باید موجود باشد)
    auto_motion: true          # ورود پله‌ای خودکار بلاک‌های اصلی صفحه (پیش‌فرض: روشن)
```

### قواعد

- حداکثر ۴۰ صحنه؛ هر صحنه ۰.۵ تا ۶۰ ثانیه (برای موشن‌های چند دقیقه‌ای).
- اگر برای **هر** صحنه `voiceover` گذاشتید، باید برای **همه‌ی** صحنه‌ها باشد؛ در غیر این صورت از `audio.voiceover` (یک فایل سراسری) استفاده کنید.
- طول پیشنهادی هر صحنه = طول فایل گویندگانِ همان صحنه + حدود ۱ ثانیه.
- ارقام در نمودار به‌صورت خودکار فارسی و شمارشی می‌شوند؛ میله‌ها از راست رشد می‌کنند.

### روایت صوتی فارسی با TTS (برای ویدیوهای چند دقیقه‌ای)

ساده‌ترین راه برای گفتار فارسی، گوینده‌ی رایگان `edge-tts` است (صدای بومی فارسی):

```bash
pip install edge-tts
# هر صحنه یک فایل:
python -m edge_tts --voice fa-IR-FaridNeural \
  --text "متن روایت این صحنه..." --write-media voiceover/sc01.mp3
# صدای زن: fa-IR-DilaraNeural — سرعت: --rate=-10%%
```

سپس مدت هر صحنه را از طول فایل صوتی بگیرید (`ffprobe -show_entries format=duration -of csv=p=0 voiceover/sc01.mp3` + ~۱ ثانیه) و برای زیرنویس دقیق، همان متن را در `voiceover_text` همان صحنه بنویسید و رندر را با `--sub-source whisper` بگیرید. اگر همه‌ی روایت‌ها را با فاصله‌ی سکوت به هم چسبانده‌اید، فایل یکجا را در `audio.voiceover` بگذارید؛ `ducking` باعث می‌شود موسیقی زیر گفتار خودکار کم شود.
- متن‌ها با فونت Vazirmatn (داخل پروژه) رندر می‌شوند؛ برای فونت دیگر چهار فایل `Regular/Medium/Bold/ExtraBold` را در `moshengarfi/assets/fonts/` جایگزین کنید و نام خانواده را در `subs.py` (`SUBTITLE_FONT_FAMILY`) و قالب‌ها عوض کنید.
- صحنه‌ی نوع `html`: فایل HTML شما داخل scaffold استاندارد (بوم، فونت Vazirmatn، متغیرهای تم، تایم‌لاین GSAP) قرار می‌گیرد و اسکریپت‌ها/استایل‌هایتان حفظ می‌شود. صفحه را برای ابعاد بوم طراحی کنید؛ رندر فریم‌به‌فریم است، پس برای انیمیشن از GSAP یا `auto_motion` استفاده کنید (انیمیشن CSS تضمینی اجرا نمی‌شود). این صحنه‌ها فقط با موتور HyperFrames رندر می‌شوند؛ نمونه‌ی کامل در `demo/custom/`.

## ۴) فقط زیرنویس

```bash
# ورودی: هر فایل صوت/ویدیو؛ خروجی: فایل .srt و .ass کنارش
moshengarfi subtitles narration.wav --model small --language fa
moshengarfi subtitles narration.wav --only srt        # فقط SRT
moshengarfi subtitles narration.wav --download-root /path/to/cache
```

## ۵) بررسی سلامت محیط

```bash
moshengarfi doctor
```

چه چیزهایی بررسی می‌شود: نسخه‌ی Python، کتابخانه‌های ضروری، FFmpeg + فیلتر libass، Node.js ≥ 22.19، نصب HyperFrames (یا کش)، Whisper، فونت‌ها و فضای دیسک.

## ۶) متغیرهای محیطی

| متغیر | کاربرد |
|---|---|
| `MOSHENGARFI_HOME` | پوشه‌ی کش (نصب HyperFrames، مرورگر headless) |
| `MOSHENGARFI_HF_BIN` | مسیر دستی اجرایی hyperframes (محیط‌های از پیش نصب‌شده) |

## ۷) جریان کار پیشنهادی برای یک ویدیوی جدید

1. `moshengarfi init proj` و ویرایش `storyboard.yaml`
2. ضبط/تولید گفتار صحنه‌به‌صحنه و تنظیم `duration` هر صحنه
3. `moshengarfi render proj/storyboard.yaml --quality draft` برای چک سریع
4. اصلاح متن‌ها/زمان‌ها → `--reuse-scenes` فقط صحنه‌های تغییر‌یافته را دوباره رندر می‌کند؟ خیر — صحنه‌هایی که مدت‌شان عوض نشده از کش می‌آیند؛ صحنه‌ی تغییر‌یافته را حذف دستی کنید از `output/tmp_render/` یا کل پوشه را پاک کنید و رندر کامل بگیرید.
5. خروجی نهایی: `--quality delivery --crf 18`

## ۸) خطاهای رایج

| خطا | راه‌حل |
|---|---|
| `npm پیدا نشد` | Node.js 22+ نصب کنید یا `--engine builtin` |
| `openai-whisper نصب نیست` | `pip install openai-whisper` (یا `pip install -e ".[asr]"`) و برای CPU: `pip install torch --index-url https://download.pytorch.org/whl/cpu` — یا `--sub-source script` |
| `فیلتر subtitles/libass` غایب | نسخه‌ی کامل FFmpeg نصب کنید (buildهای رسمی دارند) |
| زیرنویس با متن صحنه تداخل دارد | متن کوتاه‌تر یا `duration` بیشتر؛ فاصله‌ی زیرنویس با `MarginV` در `subs.build_ass` قابل تنظیم است |
| رندر کند است | `--quality draft` برای پیش‌نمایش؛ `--workers 2` اگر رم کافی است |
| `فایل HTML سفارشی پیدا نشد` | مسیر `html_file` را نسبت به فایل YAML درست کنید |
| «صحنه‌های نوع html فقط با HyperFrames» | Node.js 22+ نصب کنید یا صحنه‌ی html را از استوری‌بورد حذف کنید |
