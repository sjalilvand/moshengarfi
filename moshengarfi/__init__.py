"""موشن‌گرفی — تولید ویدیوی موشن‌گرافیک عمودی از استوری‌بورد YAML.

لایه‌ها:
- HyperFrames (Node.js) برای تبدیل صحنه‌های کدی به ویدیوی انیمیشن 1080×1920
- FFmpeg برای کات/اتصال، میکس صدا و موسیقی، نرمال‌سازی و خروجی نهایی MP4
- OpenAI Whisper برای استخراج زمان‌بندی دقیق گفتار و ساخت زیرنویس فارسی

مثال سریع:

    from moshengarfi import Storyboard, Renderer

    sb = Storyboard.load("demo/storyboard.yaml")
    out = Renderer(sb).render()
"""

from .config import APP_NAME, VERSION
from .storyboard import Scene, Storyboard, StoryboardError

__version__ = VERSION
__all__ = [
    "APP_NAME",
    "VERSION",
    "Storyboard",
    "Scene",
    "StoryboardError",
]
