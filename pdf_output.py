"""
pdf_output.py — برش لیبل‌ها و ساخت PDF تک‌ستونه (فاز ۴)

روش برش کاملاً برداری است و هیچ صفحه‌ای به تصویر تبدیل نمی‌شود:
با Page.show_pdf_page محدودهٔ تأییدشده (clip) از صفحهٔ اصلی در یک
صفحهٔ جدید درج می‌شود؛ متن، QR Code و میله‌های بارکد دقیقاً با
کیفیت اصلی PDF باقی می‌مانند. فایل PDF اصلی هرگز تغییر نمی‌کند.

ابعاد خروجی:
- عرض صفحه از تنظیمات کاربر می‌آید (پیش‌فرض ۵۰ میلی‌متر).
- در حالت ارتفاع خودکار، ارتفاع هر صفحه متناسب با همان لیبل
  محاسبه می‌شود تا نسبت ابعاد هرگز تغییر نکند و هیچ کشیدگی رخ ندهد.
- در حالت ارتفاع ثابت، محتوا با حفظ نسبت ابعاد داخل کادر محتوا
  قرار می‌گیرد (fit و وسط‌چین).
- حاشیه‌های چهار طرف و فاصلهٔ اضافی اطراف برش قابل تنظیم‌اند؛
  فاصلهٔ اضافی پیش از برش به clip اضافه و داخل صفحهٔ مبدأ محدود
  (clamp) می‌شود.
"""

from __future__ import annotations

from dataclasses import dataclass

try:
    import pymupdf as fitz
except ImportError:  # سازگاری با نسخه‌های قدیمی‌تر
    import fitz

from label_detector import LabelRect

MM_TO_PT = 72.0 / 25.4
PT_TO_MM = 25.4 / 72.0


class OutputError(Exception):
    """خطای ساخت خروجی با پیام فارسی مناسب برای نمایش به کاربر."""


@dataclass
class OutputSettings:
    """تنظیمات ساخت PDF تک‌ستونه؛ همهٔ مقادیر بر حسب میلی‌متر."""

    page_width_mm: float = 50.0
    auto_height: bool = True
    page_height_mm: float = 40.0  # فقط وقتی auto_height=False استفاده می‌شود
    margin_left_mm: float = 0.0
    margin_right_mm: float = 0.0
    margin_top_mm: float = 0.0
    margin_bottom_mm: float = 0.0
    extra_padding_mm: float = 0.0  # فاصلهٔ اضافی اطراف محدودهٔ برش


def validate_settings(settings: OutputSettings) -> None:
    """اعتبارسنجی تنظیمات خروجی؛ در صورت مشکل OutputError با پیام فارسی."""
    if settings.page_width_mm <= 0:
        raise OutputError("عرض صفحهٔ خروجی باید بزرگ‌تر از صفر باشد.")
    margins = (
        settings.margin_left_mm, settings.margin_right_mm,
        settings.margin_top_mm, settings.margin_bottom_mm,
    )
    if any(m < 0 for m in margins):
        raise OutputError("حاشیه‌ها نمی‌توانند منفی باشند.")
    if settings.margin_left_mm + settings.margin_right_mm >= settings.page_width_mm:
        raise OutputError("جمع حاشیهٔ چپ و راست باید کمتر از عرض صفحهٔ خروجی باشد.")
    if not settings.auto_height:
        if settings.page_height_mm <= 0:
            raise OutputError("ارتفاع ثابت صفحه باید بزرگ‌تر از صفر باشد.")
        if settings.margin_top_mm + settings.margin_bottom_mm >= settings.page_height_mm:
            raise OutputError("جمع حاشیهٔ بالا و پایین باید کمتر از ارتفاع صفحه باشد.")
    if settings.extra_padding_mm < 0:
        raise OutputError("فاصلهٔ اضافی اطراف برش نمی‌تواند منفی باشد.")


def expanded_clip(
    label: LabelRect, page_rect: "fitz.Rect", settings: OutputSettings
) -> "fitz.Rect":
    """
    محدودهٔ برش نهایی یک لیبل: محدودهٔ تأییدشده + فاصلهٔ اضافی،
    محدودشده به صفحهٔ اصلی تا هیچ‌وقت از صفحه بیرون نزند.
    """
    pad = settings.extra_padding_mm * MM_TO_PT
    clip = fitz.Rect(
        max(page_rect.x0, label.x0 - pad),
        max(page_rect.y0, label.y0 - pad),
        min(page_rect.x1, label.x1 + pad),
        min(page_rect.y1, label.y1 + pad),
    )
    if clip.width <= 0 or clip.height <= 0:
        raise OutputError(
            f"محدودهٔ لیبل {label.global_index} روی صفحهٔ {label.page_number} "
            "پس از تنظیمات معتبر نیست."
        )
    return clip


def compute_page_size(
    clip: "fitz.Rect", settings: OutputSettings
) -> tuple[float, float, float, float, float, float]:
    """
    محاسبهٔ اندازهٔ صفحهٔ خروجی و جای محتوا.

    خروجی: (page_width_pt, page_height_pt, target_x0, target_y0, target_x1, target_y1)
    target: مستطیلی روی صفحهٔ خروجی که محتوای لیبل (با حفظ نسبت ابعاد)
    داخل آن قرار می‌گیرد.
    """
    content_w_mm = settings.page_width_mm - settings.margin_left_mm - settings.margin_right_mm
    clip_w_mm = clip.width * PT_TO_MM
    clip_h_mm = clip.height * PT_TO_MM

    if settings.auto_height:
        scale = content_w_mm / clip_w_mm
        content_h_mm = clip_h_mm * scale
        page_h_mm = content_h_mm + settings.margin_top_mm + settings.margin_bottom_mm
        target = fitz.Rect(
            settings.margin_left_mm * MM_TO_PT,
            settings.margin_top_mm * MM_TO_PT,
            (settings.margin_left_mm + content_w_mm) * MM_TO_PT,
            (settings.margin_top_mm + content_h_mm) * MM_TO_PT,
        )
    else:
        content_h_mm = settings.page_height_mm - settings.margin_top_mm - settings.margin_bottom_mm
        scale = min(content_w_mm / clip_w_mm, content_h_mm / clip_h_mm)
        draw_w_mm = clip_w_mm * scale
        draw_h_mm = clip_h_mm * scale
        page_h_mm = settings.page_height_mm
        x_center = settings.margin_left_mm + content_w_mm / 2.0
        y_center = settings.margin_top_mm + content_h_mm / 2.0
        target = fitz.Rect(
            (x_center - draw_w_mm / 2.0) * MM_TO_PT,
            (y_center - draw_h_mm / 2.0) * MM_TO_PT,
            (x_center + draw_w_mm / 2.0) * MM_TO_PT,
            (y_center + draw_h_mm / 2.0) * MM_TO_PT,
        )

    return (
        settings.page_width_mm * MM_TO_PT,
        page_h_mm * MM_TO_PT,
        target.x0, target.y0, target.x1, target.y1,
    )


def build_single_column_pdf(
    source: "fitz.Document",
    labels: list[LabelRect],
    settings: OutputSettings,
) -> bytes:
    """
    ساخت PDF تک‌ستونه از روی لیبل‌های داده‌شده.

    ورودی‌ها:
    - source: سند PDF اصلی (فقط خوانده می‌شود، تغییر نمی‌کند)
    - labels: لیبل‌ها به ترتیب خروجی؛ معمولاً فقط لیبل‌های صفحات
      تأییدشده توسط کاربر
    - settings: تنظیمات ابعاد خروجی

    خروجی: بایت‌های PDF جدید؛ هر لیبل در یک صفحهٔ مستقل.
    """
    validate_settings(settings)
    if not labels:
        raise OutputError(
            "هیچ محدودهٔ تأییدشده‌ای برای ساخت خروجی وجود ندارد. "
            "ابتدا در بخش ویرایش، دست‌کم یک صفحه را تأیید کنید."
        )

    out = fitz.open()
    for label in labels:
        src_page = source.load_page(label.page_index)
        clip = expanded_clip(label, src_page.rect, settings)
        page_w, page_h, tx0, ty0, tx1, ty1 = compute_page_size(clip, settings)

        page = out.new_page(width=page_w, height=page_h)
        # درج برداری محتوا: keep_proportion از کشیدگی جلوگیری می‌کند و
        # مستطیل مقصد هم از قبل با همان نسبت ابعاد محاسبه شده است.
        page.show_pdf_page(
            fitz.Rect(tx0, ty0, tx1, ty1),
            source,
            label.page_index,
            keep_proportion=True,
            clip=clip,
        )

    data = out.tobytes(deflate=True)
    out.close()
    return data

