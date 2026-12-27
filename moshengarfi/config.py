"""تنظیمات سراسری، مسیرها و ثابت‌های پروژه."""
from __future__ import annotations

import os
from importlib.resources import files as _res_files
from pathlib import Path

APP_NAME = "moshengarfi"
VERSION = "0.1.0"

# نسخه‌ی HyperFrames که پایپ‌لاین با آن تست شده است
HYPERFRAMES_VERSION = "0.10.77"

DEFAULT_WIDTH = 1080
DEFAULT_HEIGHT = 1920
DEFAULT_FPS = 30

# انواع صحنه‌ی پشتیبانی‌شده
SCENE_TYPES = ("title", "kinetic", "features", "chart", "outro", "html")

# تم پیش‌فرض «مینیمال تخت»: پس‌زمینه سرمه‌ای تیره، تأکید فیروزه‌ای
DEFAULT_THEME = {
    "bg": "#0B1220",          # سرمه‌ای تیره
    "text": "#F8FAFC",        # متن اصلی
    "accent": "#2DD4BF",      # فیروزه‌ای
    "muted": "#94A3B8",       # متن کم‌رنگ
    "card": "#131C2E",        # سطح کارت/اشکال هندسی
    "accent_soft": "#12312F", # تأکید ملایم برای اشکال پس‌زمینه
}

# نرمال‌سازی بلندی صدا (EBU R128) برای خروجی نهایی
LOUDNORM_DEFAULTS = {"i": -16.0, "tp": -1.5, "lra": 11.0}

# زیرنویس
SUB_MAX_CHARS = 42       # حداکثر کاراکتر هر کیو
SUB_MAX_DUR = 5.2        # حداکثر مدت هر کیو (ثانیه)
SUB_MIN_DUR = 0.7        # حداقل مدت هر کیو (ثانیه)
SUB_GAP = 0.55           # شکاف بین کلمات که کیو را می‌شکند (ثانیه)


def home_dir() -> Path:
    """پوشه‌ی کش ابزارها (نصب HyperFrames/مرورگر headless)."""
    env = os.environ.get("MOSHENGARFI_HOME")
    if env:
        return Path(env)
    return Path.home() / ".cache" / "moshengarfi"


def hf_bin_override() -> Path | None:
    """مسیر دستی اجرایی hyperframes (برای محیط‌های از پیش نصب‌شده)."""
    env = os.environ.get("MOSHENGARFI_HF_BIN")
    return Path(env) if env else None


def assets_dir() -> Path:
    return _res_files("moshengarfi").joinpath("assets")


def fonts_dir() -> Path:
    return assets_dir() / "fonts"


def vendor_dir() -> Path:
    return assets_dir() / "vendor"


def templates_dir() -> Path:
    return assets_dir() / "templates"


SUBTITLE_FONT_FAMILY = "Vazirmatn"
