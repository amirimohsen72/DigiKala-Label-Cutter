"""
strip_export.py — تولید تصویر پیوسته لیبل‌ها (فاز ۶)

روش:
۱) PDF تک‌ستونهٔ فاز ۴ را می‌سازیم (هر لیبل یک صفحه با ابعاد نهایی)
۲) ابعاد واقعی هر صفحه را با get_pixmap(matrix) محاسبه می‌کنیم (نه page.rect * zoom)
۳) تصویر نهایی را مرحله‌ای می‌سازیم: هر صفحه رندر → چسبان → آزادسازی فوری
۴) بین لیبل‌ها gap_mm فاصله قرار می‌دهیم (فقط بین لیبل‌ها، نه ابتدا/انتها)
۵. تصویر نهایی با متادیتای DPI ذخیره می‌شود
۶. پیش‌نمایش کوچک‌شده برای UI، فایل اصلی برای دانلود

تنظیمات:
- DPI: 150، 200، 300، 600 (پیش‌فرض 300)
- فاصله بین لیبل‌ها: ۰ تا ۲۰ میلی‌متر (پیش‌فرض ۲)
- محدودیت حافظه: ۱۰۰ مگاپیکسل
"""

from __future__ import annotations

from dataclasses import dataclass
import io

try:
    import pymupdf as fitz
except ImportError:
    import fitz

from PIL import Image

from label_detector import LabelRect
from pdf_output import OutputSettings, build_single_column_pdf

SUPPORTED_DPIS = (150, 200, 300, 600)
DEFAULT_STRIP_DPI = 300
DEFAULT_STRIP_NAME = "labels_continuous.png"
MAX_PIXELS = 100_000_000  # 100 MP


@dataclass
class StripResult:
    """نتیجه ساخت تصویر پیوسته."""
    png_bytes: bytes
    width_px: int
    height_px: int
    width_mm: float
    height_mm: float
    label_count: int
    dpi: int
    gap_mm: float
    error: str | None = None
    warning: str | None = None  # هشدارهای غیرمهلک (مثل اختلاف عرض)

    @property
    def ok(self) -> bool:
        return self.error is None


def _calculate_dimensions(
    pdf_doc: "fitz.Document",
    matrix: "fitz.Matrix",
) -> tuple[int, int, list[tuple[int, int]]]:
    """
    محاسبه دقیق ابعاد واقعی هر صفحه با get_pixmap واقعی.
    
    خروجی: (total_width_px, total_height_px, page_dims_list)
    page_dims_list = [(w1, h1), (w2, h2), ...] ابعاد واقعی رندرشده
    """
    page_dims: list[tuple[int, int]] = []
    total_width_px = 0
    total_height_px = 0
    
    for i in range(pdf_doc.page_count):
        page = pdf_doc.load_page(i)
        pix = page.get_pixmap(matrix=matrix, alpha=False)
        page_dims.append((pix.width, pix.height))
        total_width_px = max(total_width_px, pix.width)
        total_height_px += pix.height
    
    return total_width_px, total_height_px, page_dims


def _error_result(label_count: int, dpi: int, gap_mm: float, error: str) -> StripResult:
    """ساخت StripResult خطا با مقادیر پیش‌فرض."""
    return StripResult(
        b"", 0, 0, 0, 0, label_count, dpi, 0,
        error=error
    )


def build_continuous_strip(
    source_doc: "fitz.Document",
    labels: list[LabelRect],
    settings: OutputSettings,
    dpi: int = 300,
    gap_mm: float = 2.0,
) -> StripResult:
    """
    ساخت یک تصویر PNG بلند شامل تمام لیبل‌های تأییدشده.
    
    پارامترها:
    - source_doc: سند PDF اصلی
    - labels: لیبل‌های تأییدشده (مرتب شده بر اساس global_index)
    - settings: تنظیمات خروجی (عرض، حاشیه‌ها، auto_height، ...)
    - dpi: وضوح تصویر (150، 200، 300، 600)
    - gap_mm: فاصله بین لیبل‌ها بر حسب میلی‌متر
    
    خروجی: StripResult شامل بایت‌های PNG، ابعاد، تعداد لیبل‌ها، و خطا/هشدار
    """
    if dpi not in (150, 200, 300, 600):
        return StripResult(
            b"", 0, 0, 0, 0, len(labels), dpi, 0,
            error=f"DPI پشتیبانی نمی‌شود: {dpi}. گزینه‌ها: (150، 200، 300، 600)"
        )
    
    if not labels:
        return StripResult(
            b"", 0, 0, 0, 0, 0, 0, 0,
            error="هیچ لیبل تأییدشده‌ای وجود ندارد"
        )
    
    # ۱. PDF تک‌ستونه بساز
    pdf_bytes = None
    pdf_doc = None
    try:
        pdf_bytes = build_single_column_pdf(source_doc, labels, settings)
        pdf_doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    except Exception as exc:
        return StripResult(
            b"", 0, 0, 0, 0, len(labels), 0, 0,
            error=f"خطا در ساخت PDF تک‌ستونه: {exc}"
        )
    
    matrix = fitz.Matrix(dpi / 72.0, dpi / 72.0)
    gap_px = round(gap_mm * dpi / 25.4)
    final_img = None
    
    try:
        # ۱. محاسبه ابعاد واقعی با get_pixmap واقعی (فاز ۱)
        total_width_px, total_height_px, page_dims = _calculate_dimensions(pdf_doc, matrix)
        
        # فاصله بین لیبل‌ها را به ارتفاع اضافه کن
        gap_px = round(gap_mm * dpi / 25.4)
        if len(page_dims) > 1:
            total_height_px += gap_px * (len(page_dims) - 1)
        
        # بررسی محدودیت حافظه
        estimated_pixels = max(page_dims, key=lambda x: x[0])[0] * total_height_px
        if estimated_pixels > 100_000_000:
            return StripResult(
                b"", 0, 0, 0, 0, len(labels), dpi, 0,
                error=f"ابعاد تصویر نهایی ({estimated_pixels / 1e6:.1f} MP) از حد مجاز "
                      f"(100 MP) بیشتر است. DPI را کاهش دهید یا تعداد لیبل‌ها را کمتر کنید."
            )
        
        # بررسی اختلاف عرض صفحات
        widths = [w for w, _ in page_dims]
        max_width = max(widths)
        min_width = min(widths)
        width_warning = None
        if max_width - min_width > 2:
            width_warning = (
                f"اختلاف عرض صفحات شناسایی شد: بیشترین اختلاف "
                f"{max_width - min_width} پیکسل. "
                f"تصاویر در عرض {max_width} پیکسل وسط‌چین می‌شوند."
            )
        
        # ۲. ساخت تصویر نهایی (فاز ۲)
        final_img = Image.new("RGB", (max_width, total_height_px), "white")
        y_offset = 0
        
        try:
            for i in range(pdf_doc.page_count):
                page = pdf_doc.load_page(i)
                pix = page.get_pixmap(matrix=fitz.Matrix(dpi / 72.0, dpi / 72.0), alpha=False)
                img = Image.open(io.BytesIO(pix.tobytes("png")))
                
                # از ابعاد واقعی رندرشده برای offset استفاده کن
                img_w, img_h = page_dims[i]
                x_offset = (max_width - img_w) // 2
                
                final_img.paste(img, (x_offset, y_offset))
                y_offset += img_h
                img.close()  # آزادسازی فوری
                
                if i < pdf_doc.page_count - 1:
                    y_offset += round(gap_mm * dpi / 25.4)
            
            # ذخیره نهایی با متادیتای DPI
            buffer = io.BytesIO()
            final_img.save(buffer, format="PNG", dpi=(dpi, dpi))
            png_bytes = buffer.getvalue()
            
            # محاسبه ابعاد فیزیکی
            final_w_px = final_img.width
            final_h_px = final_img.height
            width_mm = final_w_px / dpi * 25.4
            height_mm = final_h_px / dpi * 25.4
            
            return StripResult(
                png_bytes=png_bytes,
                width_px=final_w_px,
                height_px=final_h_px,
                width_mm=round(width_mm, 2),
                height_mm=round(height_mm, 2),
                label_count=len(page_dims),
                dpi=dpi,
                gap_mm=gap_mm,
                warning=width_warning,
            )
            
        except MemoryError:
            raise
        except Exception as exc:
            raise
        finally:
            # تضمین بستن final_img حتی در صورت خطا
            if final_img is not None:
                try:
                    final_img.close()
                except Exception:
                    pass
    
    except MemoryError:
        return StripResult(
            b"", 0, 0, 0, 0, len(labels), dpi, 0,
            error="خطای حافظه. DPI را کاهش دهید."
        )
    except Exception as exc:
        return StripResult(
            b"", 0, 0, 0, 0, len(labels), dpi, 0,
            error=f"خطا در ساخت تصویر پیوسته: {exc}"
        )
    finally:
        # تضمین بستن pdf_doc در هر سناریو
        if pdf_doc is not None:
            try:
                pdf_doc.close()
            except Exception:
                pass


def create_preview(png_bytes: bytes, max_dim_px: int = 1200) -> bytes:
    """
    ایجاد پیش‌نمایش کوچک‌شده برای نمایش در UI.
    فایل دانلودی بدون تغییر باقی می‌ماند.
    """
    img = Image.open(io.BytesIO(png_bytes))
    if max(img.width, img.height) > max_dim_px:
        img.thumbnail((max_dim_px, max_dim_px), Image.Resampling.LANCZOS)
    buffer = io.BytesIO()
    img.save(buffer, format="PNG", dpi=(72, 72))
    img.close()
    return buffer.getvalue()
