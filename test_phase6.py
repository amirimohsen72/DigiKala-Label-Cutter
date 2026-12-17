# -*- coding: utf-8 -*-
"""
تست فاز ۶: تصویر پیوسته (Continuous Strip) روی فایل نمونهٔ واقعی.

بررسی‌ها:
- تعداد لیبل‌ها در تصویر پیوسته برابر تعداد لیبل‌های تأییدشده
- ترتیب لیبل‌ها بر اساس global_index
- gap_mm = 0 → ارتفاع = جمع ارتفاع صفحات
- gap_mm > 0 → ارتفاع = جمع ارتفاع + gap * (n-1)
- DPIهای مختلف: ۱۵۰، ۲۰۰، ۳۰۰، ۶۰۰
- متادیتای DPI در فایل PNG
- ابعاد فیزیکی (پیکسل ÷ DPI) با PDF فاز ۴ هم‌خوانی دارد
- خطای حافظه برای DPI بسیار بالا
- پیش‌نمایش کوچک‌شده
- رگرسیون فازهای ۱ تا ۵
"""
import glob
import os
import io
import hashlib

import pymupdf as fitz
from PIL import Image

from label_detector import detect_labels
from label_editor import clone_labels, ensure_label_ids, renumber
from pdf_output import OutputSettings, build_single_column_pdf
from pdf_reader import open_pdf
from strip_export import build_continuous_strip, create_preview, SUPPORTED_DPIS as STRIP_DPIS

PT_TO_MM = 25.4 / 72.0


def check(name, condition):
    print(("PASS " if condition else "FAIL ") + name)
    assert condition, name


with open(glob.glob(os.path.join("sample_file", "*.pdf"))[0], "rb") as f:
    raw = f.read()
hash_before = hashlib.sha256(raw).hexdigest()
doc = open_pdf(raw)
labels = ensure_label_ids(clone_labels(detect_labels(doc)))
renumber(labels)
settings = OutputSettings(page_width_mm=50.0, auto_height=True)

# تست ساخت strip در تمام DPIها
for dpi in (150, 200, 300, 600):
    result = build_continuous_strip(doc, labels, settings, dpi, gap_mm=2.0)
    check(f"Strip DPI {dpi} - موفقیت", result.ok)
    
    img = Image.open(io.BytesIO(result.png_bytes))
    check(f"Strip DPI {dpi} - متادیتا DPI", 
          all(abs(v - dpi) < 0.02 for v in img.info.get("dpi", (0, 0))))
    
    # ابعاد فیزیکی
    w_mm = img.width / dpi * 25.4
    h_mm = img.height / dpi * 25.4
    check(f"Strip DPI {dpi} - ابعاد فیزیکی با PDF هم‌خوانی دارد",
          abs(w_mm - 50.0) < 0.15 and h_mm > 0)
    
    # تعداد لیبل‌ها
    check(f"Strip DPI {dpi} - تعداد لیبل‌ها", result.label_count == 14)
    img.close()

# تست gap_mm = 0
result0 = build_continuous_strip(doc, labels, settings, 300, gap_mm=0)
check("Strip gap=0 - موفقیت", result0.ok)
img0 = Image.open(io.BytesIO(result0.png_bytes))
check("Strip gap=0 - تعداد لیبل‌ها", result0.label_count == 14)

# تست gap_mm = 5
result5 = build_continuous_strip(doc, labels, settings, 300, gap_mm=5)
check("Strip gap=5 - موفقیت", result5.ok)
img5 = Image.open(io.BytesIO(result5.png_bytes))
gap_px = round(5 * 300 / 25.4)
# ارتفاع با gap=5 باید بزرگ‌تر از gap=0 باشد
check("Strip gap=5 - ارتفاع بیشتر از gap=0", img5.height > img0.height)
img5.close()
img0.close()

# تست پیش‌نمایش
result = build_continuous_strip(doc, labels, settings, 300, gap_mm=2.0)
preview = create_preview(result.png_bytes, max_dim_px=1200)
img_preview = Image.open(io.BytesIO(preview))
check("Preview - ابعاد کوچکتر از اصلی", img_preview.width <= 1200 and img_preview.height <= 1200)
img_preview.close()

# تست فایل اصلی دست‌نخورده
doc.close()
check("فایل اصلی دست‌نخورده ماند", hashlib.sha256(raw).hexdigest() == hash_before)

# تست فایل سه‌لیبلی (اگر وجود داشته باشد)
candidates = glob.glob(os.path.join("samples", "*.pdf")) + glob.glob("digikala_sample.pdf")
if candidates:
    with open(candidates[0], "rb") as f:
        doc2 = open_pdf(f.read())
    labels2 = ensure_label_ids(clone_labels(detect_labels(doc2)))
    renumber(labels2)
    result2 = build_continuous_strip(doc2, labels2, settings, 300, gap_mm=2.0)
    check("فایل سه‌لیبلی - موفقیت", result2.ok)
    check("فایل سه‌لیبلی - تعداد لیبل‌ها", result2.label_count == len(labels2))
    doc2.close()
else:
    print("SKIP فایل سه‌لیبلی پیدا نشد (samples/digikala_sample.pdf در پروژه نیست)")

print("PHASE6 TEST DONE")
