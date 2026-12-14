"""
pdf_reader.py — توابع خواندن فایل PDF (فاز ۱)

این ماژول فقط مسئول خواندن و نمایش فایل PDF است:
- باز کردن فایل PDF از بایت‌های آپلودشده
- تشخیص فایل خراب / نامعتبر / رمزدار
- گرفتن تعداد صفحات
- گرفتن ابعاد هر صفحه بر حسب میلی‌متر
- تبدیل یک صفحه به تصویر PNG برای نمایش

هیچ منطق برش، تشخیص لیبل یا ساخت PDF جدیدی در این فاز وجود ندارد.
منطق اینجا جدا از رابط کاربری (app.py) نگه داشته شده تا در فازهای بعدی
به‌راحتی قابل توسعه باشد.
"""

from __future__ import annotations

try:
    import pymupdf as fitz  # PyMuPDF نسخه جدید (نام fitz قدیمی/منسوخ شده)
except ImportError:  # سازگاری با نسخه‌های قدیمی‌تر
    import fitz


# PDF ابعاد صفحات را بر حسب «پوینت» (Point) نگه می‌دارد: ۱ اینچ = ۷۲ پوینت.
# برای تبدیل پوینت به میلی‌متر: mm = point * 25.4 / 72
POINT_TO_MM = 25.4 / 72.0


class PdfError(Exception):
    """خطای خواندن PDF با پیام فارسی مناسب برای نمایش به کاربر."""


def open_pdf(data: bytes) -> "fitz.Document":
    """
    باز کردن فایل PDF از روی بایت‌های آن.

    ورودی: data = محتوای باینری فایل (خروجی UploadedFile.getvalue در Streamlit)
    خروجی: شیء سند PyMuPDF
    خطا: PdfError با پیام فارسی
    """
    if not data:
        raise PdfError("فایل خالی است. لطفاً یک فایل PDF معتبر انتخاب کنید.")

    try:
        document = fitz.open(stream=data, filetype="pdf")
    except Exception:
        raise PdfError(
            "این فایل یک PDF معتبر نیست یا خراب است. "
            "لطفاً مطمئن شوید فایل انتخاب‌شده واقعاً PDF سالم است."
        ) from None

    # فایل رمزدار: بدون رمز نمی‌توان صفحات را خواند.
    if document.needs_pass:
        document.close()
        raise PdfError(
            "این فایل PDF رمز دارد و بدون رمز قابل خواندن نیست. "
            "لطفاً نسخه بدون رمز آن را بارگذاری کنید."
        )

    if document.page_count == 0:
        document.close()
        raise PdfError("این فایل PDF هیچ صفحه‌ای ندارد.")

    return document


def get_page_count(document: "fitz.Document") -> int:
    """تعداد کل صفحات سند."""
    return document.page_count


def page_size_mm(page: "fitz.Page") -> tuple[float, float]:
    """
    ابعاد یک صفحه بر حسب میلی‌متر (عرض، ارتفاع).

    PyMuPDF اندازه صفحه را بر حسب پوینت برمی‌گرداند (page.rect)،
    پس آن را به میلی‌متر تبدیل می‌کنیم و تا ۲ رقم اعشار گرد می‌کنیم.
    """
    rect = page.rect
    width_mm = round(rect.width * POINT_TO_MM, 2)
    height_mm = round(rect.height * POINT_TO_MM, 2)
    return width_mm, height_mm


def get_all_page_sizes_mm(document: "fitz.Document") -> list[tuple[int, float, float]]:
    """
    ابعاد همه صفحات بر حسب میلی‌متر.

    خروجی: لیستی از (شماره صفحه از ۱، عرض میلی‌متر، ارتفاع میلی‌متر)
    """
    sizes: list[tuple[int, float, float]] = []
    for index in range(document.page_count):
        width_mm, height_mm = page_size_mm(document.load_page(index))
        sizes.append((index + 1, width_mm, height_mm))
    return sizes


def render_page_to_png(page: "fitz.Page", zoom: float = 2.0) -> bytes:
    """
    تبدیل صفحه به تصویر PNG و برگرداندن بایت‌های آن.

    zoom یعنی بزرگ‌نمایی نسبت به اندازه واقعی صفحه:
    zoom=1 یعنی وضوح معادل ۷۲ DPI، zoom=2 یعنی ۱۴۴ DPI (خواناتر روی موبایل).
    فعلاً فقط برای «نمایش» استفاده می‌شود، نه برای برش یا چاپ.
    """
    matrix = fitz.Matrix(zoom, zoom)
    pixmap = page.get_pixmap(matrix=matrix)
    return pixmap.tobytes("png")
