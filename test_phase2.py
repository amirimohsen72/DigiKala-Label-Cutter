# -*- coding: utf-8 -*-
"""
تست فاز ۲ روی فایل نمونهٔ واقعی:
sample_file/دیجی_کالا lbl.pdf

معیار اصلاح‌شده (طبق فایل واقعی): هر ۷ صفحه ۲ لیبل، مجموع ۱۴ لیبل.
این اعداد فقط برای سنجش نتیجهٔ این فایل‌اند؛ در الگوریتم ثابت نیستند.
"""
import glob
import os

import pymupdf as fitz

import pdf_reader
from label_detector import detect_labels
from preview import render_page_with_boxes

SAMPLE_PATTERN = os.path.join("sample_file", "*.pdf")
files = glob.glob(SAMPLE_PATTERN)
assert files, "فایل نمونه در sample_file پیدا نشد."

print("file =", files[0])
with open(files[0], "rb") as f:
    doc = pdf_reader.open_pdf(f.read())

labels = detect_labels(doc)
print("total_labels =", len(labels))
print("confident =", sum(1 for lb in labels if lb.confident))
print("uncertain =", sum(1 for lb in labels if not lb.confident))

for lb in labels:
    print(
        f"page={lb.page_number} idx={lb.index_in_page} global={lb.global_index} "
        f"rect=({lb.x0},{lb.y0},{lb.x1},{lb.y1}) "
        f"size_mm=({lb.width_mm}x{lb.height_mm}) "
        f"text={lb.text_count} image={lb.image_count} drawing={lb.drawing_count} "
        f"confident={lb.confident} reasons={lb.reasons}"
    )

# آزمون پیش‌نمایش: تصویر صفحه اول با کادر
first_page_labels = [lb for lb in labels if lb.page_index == 0]
png = render_page_with_boxes(doc.load_page(0), first_page_labels, zoom=2.0)
print("preview_png_bytes =", len(png), "| png_ok =", png[:8] == b"\x89PNG\r\n\x1a\n")
with open("phase2_preview_page1.png", "wb") as out:
    out.write(png)

doc.close()
print("PHASE2 TEST DONE")
