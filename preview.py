"""
preview.py — ساخت تصویر پیش‌نمایش صفحه با کادر محدودهٔ لیبل‌ها (فاز ۲)

این ماژول روی یک نسخهٔ موقت از صفحه در حافظه کار می‌کند؛
فایل PDF اصلی کاربر هرگز تغییر نمی‌کند. خروجی فقط یک تصویر PNG
برای نمایش در Streamlit است.

رنگ کادرها:
- قرمز: تشخیص مطمئن
- نارنجی خط‌چین: تشخیص نامطمئن (دلیل آن در رابط کاربری گزارش می‌شود)
"""

from __future__ import annotations

try:
    import pymupdf as fitz
except ImportError:  # سازگاری با نسخه‌های قدیمی‌تر
    import fitz

from label_detector import LabelRect

CONFIDENT_COLOR = (1, 0, 0)      # قرمز
UNCERTAIN_COLOR = (1, 0.55, 0)   # نارنجی
SELECTED_COLOR = (0.08, 0.4, 0.75)  # آبی؛ لیبل انتخاب‌شده در فاز ۳
LABEL_BG_COLOR = (1, 0, 0)       # پس‌زمینهٔ برچسب شماره
SELECTED_LABEL_BG_COLOR = (0.08, 0.4, 0.75)
LABEL_TEXT_COLOR = (1, 1, 1)     # متن سفید روی برچسب قرمز


def render_page_with_boxes(
    page: "fitz.Page",
    labels_on_page: list[LabelRect],
    zoom: float = 2.0,
    selected_id: str = "",
) -> bytes:
    """
    رسم کادر و شمارهٔ هر لیبل روی صفحه و برگرداندن تصویر PNG.

    ورودی‌ها:
    - page: صفحهٔ اصلی PDF (تغییر نمی‌کند)
    - labels_on_page: لیبل‌های تشخیص‌داده‌شدهٔ همین صفحه
    - zoom: وضوح تصویر خروجی (۲ یعنی حدود ۱۴۴ DPI)
    """
    # یک کپی موقت از صفحه تا PDF اصلی دست نخورد
    tmp_doc = fitz.open()
    tmp_doc.insert_pdf(page.parent, from_page=page.number, to_page=page.number)
    tmp_page = tmp_doc.load_page(0)

    for label in labels_on_page:
        rect = fitz.Rect(label.x0, label.y0, label.x1, label.y1)
        is_selected = bool(selected_id) and label.label_id == selected_id
        if is_selected:
            color = SELECTED_COLOR
            width = 3.0
        elif label.confident:
            color = CONFIDENT_COLOR
            width = 1.8
        else:
            color = UNCERTAIN_COLOR
            width = 1.8
        dashes = None if (label.confident or is_selected) else "[6 4] 0"
        tmp_page.draw_rect(rect, color=color, width=width, dashes=dashes)

        # برچسب شماره در گوشهٔ بالای چپ کادر
        text = str(label.index_in_page)
        try:
            text_w = fitz.get_text_length(text, fontname="helv", fontsize=11)
        except Exception:
            text_w = 14
        tag = fitz.Rect(rect.x0, rect.y0 - 16, rect.x0 + text_w + 10, rect.y0)
        if tag.y0 >= tmp_page.rect.y0:
            tag_color = SELECTED_LABEL_BG_COLOR if is_selected else LABEL_BG_COLOR
            tmp_page.draw_rect(tag, fill=tag_color, color=tag_color)
            tmp_page.insert_text(
                fitz.Point(tag.x0 + 5, tag.y1 - 4),
                text,
                fontname="helv",
                fontsize=11,
                color=LABEL_TEXT_COLOR,
            )

    pixmap = tmp_page.get_pixmap(matrix=fitz.Matrix(zoom, zoom))
    png = pixmap.tobytes("png")
    tmp_doc.close()
    return png
