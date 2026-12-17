"""
png_export.py — تولید تصاویر PNG لیبل‌ها و دانلود گروهی ZIP (فاز ۵)

روش تولید:
۱) PDF تک‌ستونهٔ فاز ۴ (محل برش‌ها و ابعاد نهایی) ساخته می‌شود.
۲) هر صفحهٔ آن PDF با بزرگ‌نمایی zoom = DPI/72 رندر می‌شود تا
   ابعاد پیکسلی دقیقاً با DPI انتخابی متناسب شود.
۳) تصویر با Pillow دوباره ذخیره می‌شود تا متادیتای DPI (pHYs) هم
   روی همان مقدار تنظیم شود؛ PNG خام PyMuPDF همیشه ۹۶ DPI می‌نویسد.
۴) اندازهٔ فیزیکی تصویر (پیکسل ÷ DPI) دقیقاً با صفحهٔ PDF خروجی
   فاز ۴ برابر می‌ماند و نسبت ابعاد هرگز تغییر نمی‌کند.

تعداد تصاویر کاملاً پویاست و برابر تعداد لیبل‌های تأییدشده است؛
هیچ عدد ثابتی در این ماژول وجود ندارد.
"""

from __future__ import annotations

import io
import zipfile
from dataclasses import dataclass

try:
    import pymupdf as fitz
except ImportError:  # سازگاری با نسخه‌های قدیمی‌تر
    import fitz

from PIL import Image

from label_detector import LabelRect
from pdf_output import OutputSettings, build_single_column_pdf

SUPPORTED_DPIS = (150, 200, 300, 600)
DEFAULT_DPI = 300
DEFAULT_ZIP_NAME = "labels_png.zip"


@dataclass
class PngImage:
    """یک تصویر PNG تولیدشده (یا خطای تولید آن)."""

    index: int                 # شماره خروجی از یک
    filename: str              # label_001.png
    png_bytes: bytes           # خالی در صورت خطا
    width_px: int = 0
    height_px: int = 0
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.error is None and bool(self.png_bytes)


def _render_page_png(page: "fitz.Page", dpi: int) -> bytes:
    """رندر یک صفحه در DPI داده‌شده با پس‌زمینه سفید و متادیتای DPI واقعی."""
    zoom = dpi / 72.0
    pixmap = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
    raw_png = pixmap.tobytes("png")

    # ذخیرهٔ دوباره با Pillow تا DPI در متادیتای PNG هم ثبت شود
    image = Image.open(io.BytesIO(raw_png))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG", dpi=(dpi, dpi))
    return buffer.getvalue()


def build_label_pngs(
    source: "fitz.Document",
    labels: list[LabelRect],
    settings: OutputSettings,
    dpi: int = DEFAULT_DPI,
) -> list[PngImage]:
    """
    ساخت یک PNG برای هر لیبل تأییدشده.

    ورودی‌ها از فاز ۴ می‌آیند تا اندازه و حاشیه‌ها دقیقاً یکسان باشند.
    اگر تولید یک تصویر خطا بدهد، خطای همان شماره ثبت می‌شود و
    بقیهٔ تصاویر همچنان ساخته می‌شوند.
    """
    if dpi not in SUPPORTED_DPIS:
        raise ValueError(f"DPI پشتیبانی نمی‌شود: {dpi}. گزینه‌ها: {SUPPORTED_DPIS}")

    output_doc = fitz.open(stream=build_single_column_pdf(source, labels, settings), filetype="pdf")
    results: list[PngImage] = []
    for i, _label in enumerate(labels, start=1):
        filename = f"label_{i:03d}.png"
        try:
            png_bytes = _render_page_png(output_doc.load_page(i - 1), dpi)
            with Image.open(io.BytesIO(png_bytes)) as img:
                width_px, height_px = img.size
            results.append(
                PngImage(
                    index=i, filename=filename, png_bytes=png_bytes,
                    width_px=width_px, height_px=height_px,
                )
            )
        except Exception as exc:  # خطای یک تصویر نباید بقیه را متوقف کند
            results.append(
                PngImage(
                    index=i, filename=filename, png_bytes=b"",
                    error=f"خطا در تولید تصویر {filename}: {exc}",
                )
            )
    output_doc.close()
    return results


def build_zip(images: list[PngImage]) -> bytes:
    """قرار دادن همهٔ PNGهای موفق در یک ZIP در حافظه."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for image in images:
            if image.ok:
                archive.writestr(image.filename, image.png_bytes)
    return buffer.getvalue()
