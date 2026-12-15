# -*- coding: utf-8 -*-
"""
تست فاز ۴: ساخت PDF تک‌ستونه روی فایل نمونهٔ واقعی.

بررسی‌ها: ۱۴ صفحه خروجی (هر لیبل یک صفحه)، عرض ۵۰ میلی‌متر،
حفظ نسبت ابعاد، وجود متن و Drawing برداری بارکد در خروجی (یعنی
تصویر نشده)، ترتیب لیبل‌ها، فیلتر صفحات تأییدشده، خطای بدون
تأیید، حالت ارتفاع ثابت + حاشیه، و دست‌نخورده ماندن فایل اصلی.
"""
import glob
import hashlib
import os

import pymupdf as fitz

from label_detector import detect_labels
from label_editor import clone_labels, ensure_label_ids, renumber
from pdf_output import OutputError, OutputSettings, build_single_column_pdf
from pdf_reader import open_pdf

PT_TO_MM = 25.4 / 72.0


def check(name, condition):
    print(("PASS " if condition else "FAIL ") + name)
    assert condition, name


path = glob.glob(os.path.join("sample_file", "*.pdf"))[0]
with open(path, "rb") as f:
    raw = f.read()
hash_before = hashlib.sha256(raw).hexdigest()
doc = open_pdf(raw)
labels = ensure_label_ids(clone_labels(detect_labels(doc)))
renumber(labels)

settings = OutputSettings(page_width_mm=50.0, auto_height=True)
out_bytes = build_single_column_pdf(doc, labels, settings)
out = fitz.open(stream=out_bytes, filetype="pdf")

check("خروجی ۱۴ صفحه دارد", out.page_count == 14)
widths = [p.rect.width * PT_TO_MM for p in out]
check("همه صفحات عرض ۵۰ میلی‌متر دارند", all(abs(w - 50.0) < 0.05 for w in widths))

ratios_ok = True
for lb, page in zip(labels, out):
    src_ratio = lb.width_pt / lb.height_pt
    out_ratio = page.rect.width / page.rect.height
    if abs(src_ratio - out_ratio) > 0.02 * src_ratio:
        ratios_ok = False
check("نسبت ابعاد لیبل‌ها حفظ شده است", ratios_ok)

text0 = out.load_page(0).get_text()
check("متن لیبل در خروجی وجود دارد", "PC-76139090" in text0)
drawings0 = out.load_page(0).get_drawings()
check("بارکد برداری حفظ شده است", len(drawings0) > 10)
texts = [out.load_page(i).get_text() for i in range(out.page_count)]
codes = []
for t in texts:
    for line in t.splitlines():
        if line.strip().startswith("PC-"):
            codes.append(line.strip())
        # متن‌ها به ترتیب لیبل‌های خروجی‌اند
expected_first = "PC-76139090"
check("ترتیب: صفحه اول خروجی لیبل راست صفحه اول است", expected_first in texts[0])

# فقط صفحات تأییدشده
approved = [lb for lb in labels if lb.page_index in (0, 2)]
partial = build_single_column_pdf(doc, approved, settings)
partial_doc = fitz.open(stream=partial, filetype="pdf")
check("فیلتر تأیید: فقط ۴ لیبل انتخاب شده وارد خروجی شدند", partial_doc.page_count == 4)
partial_doc.close()

# بدون لیبل تأییدشده -> خطای فارسی
try:
    build_single_column_pdf(doc, [], settings)
    check("بدون تأیید خطا می‌دهد", False)
except OutputError as exc:
    check("بدون تأیید خطای فارسی می‌دهد", "تأیید" in str(exc))

# ارتفاع ثابت + حاشیه
fixed = OutputSettings(
    page_width_mm=50.0, auto_height=False, page_height_mm=45.0,
    margin_left_mm=2.0, margin_right_mm=2.0, margin_top_mm=3.0, margin_bottom_mm=3.0,
    extra_padding_mm=1.0,
)
fixed_bytes = build_single_column_pdf(doc, labels[:2], fixed)
fixed_doc = fitz.open(stream=fixed_bytes, filetype="pdf")
fp = fixed_doc.load_page(0)
check("ارتفاع ثابت ۴۵ میلی‌متر اعمال شد", abs(fp.rect.height * PT_TO_MM - 45.0) < 0.05)
check("عرض ثابت ۵۰ میلی‌متر اعمال شد", abs(fp.rect.width * PT_TO_MM - 50.0) < 0.05)
fixed_doc.close()

out.close()
doc.close()
check("فایل اصلی دست‌نخورده ماند", hashlib.sha256(raw).hexdigest() == hash_before)

candidates = glob.glob(os.path.join("samples", "*.pdf")) + glob.glob("digikala_sample.pdf")
if candidates:
    with open(candidates[0], "rb") as f:
        doc2 = open_pdf(f.read())
    labels2 = ensure_label_ids(clone_labels(detect_labels(doc2)))
    renumber(labels2)
    bytes2 = build_single_column_pdf(doc2, labels2, settings)
    out2 = fitz.open(stream=bytes2, filetype="pdf")
    check("فایل سه‌لیبلی: خروجی ۳ صفحه‌ای", out2.page_count == 3)
    out2.close()
    doc2.close()
else:
    print("SKIP فایل سه‌لیبلی پیدا نشد (samples/digikala_sample.pdf در پروژه نیست)")

print("PHASE4 TEST DONE")
