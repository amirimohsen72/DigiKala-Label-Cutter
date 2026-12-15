# -*- coding: utf-8 -*-
"""
تست فاز ۳: منطق ویرایش دستی محدوده‌ها روی فایل نمونهٔ واقعی.

بررسی‌ها: انتخاب هر ۱۴ لیبل، جابه‌جایی چهارجهته، تغییر اندازه،
clamp به صفحه، افزودن/حذف دستی و شماره‌گذاری مجدد، هم‌پوشانی،
بازنشانی تکی/صفحه‌ای/کلی و ثابت ماندن مختصات Point پس از تبدیل نسبی.
فایل سه‌لیبلی دوم اگر در samples/ باشد هم آزمایش می‌شود.
"""
import glob
import os

from label_detector import detect_labels
from label_editor import (
    add_manual_label, clamp_rect, clone_labels, delete_label, ensure_label_ids,
    find_label, find_overlapping_pairs, move_label, renumber, reset_all,
    reset_label, reset_page, set_rect,
)
from pdf_reader import open_pdf


def check(name, condition):
    print(("PASS " if condition else "FAIL ") + name)
    assert condition, name


with open(glob.glob(os.path.join("sample_file", "*.pdf"))[0], "rb") as f:
    doc = open_pdf(f.read())
original = ensure_label_ids(clone_labels(detect_labels(doc)))
renumber(original)
page_w, page_h = doc.load_page(0).rect.width, doc.load_page(0).rect.height

check("تشخیص اولیه ۱۴ لیبل", len(original) == 14)
check("هر صفحه ۲ لیبل", all(sum(1 for lb in original if lb.page_index == i) == 2 for i in range(7)))
check("همه شناسه ثابت دارند", all(lb.label_id for lb in original))

working = clone_labels(original)
first = working[0]
orig_rect = (first.x0, first.y0, first.x1, first.y1)

move_label(first, 50, 0, page_w, page_h)
check("جابه‌جایی راست ۵۰ پوینت", abs(first.x0 - (orig_rect[0] + 50)) < 0.01 and first.edited)
move_label(first, 0, 30, page_w, page_h)
check("جابه‌جایی پایین ۳۰ پوینت", abs(first.y0 - (orig_rect[1] + 30)) < 0.01)
move_label(first, -1000, -1000, page_w, page_h)
check("clamp به گوشه صفحه", first.x0 == 0 and first.y0 == 0)

set_rect(first, -100, -100, page_w + 500, page_h + 500, page_w, page_h)
check("clamp اندازه بیش از صفحه", first.x0 == 0 and first.y0 == 0 and first.x1 <= page_w and first.y1 <= page_h)

reset_label(working, original, first.label_id)
check("بازنشانی تکی به تشخیص اولیه", (first.x0, first.y0, first.x1, first.y1) == orig_rect and not first.edited)

second = working[1]
new_lb = add_manual_label(working, 0, 600, 300, 700, 380, page_w, page_h)
check("افزودن دستی لیبل", new_lb.manual and find_label(working, new_lb.label_id) is new_lb)
check("مجموع پس از افزودن ۱۵", len(working) == 15)

set_rect(new_lb, second.x0, second.y0 + 5, second.x1, second.y1 + 5, page_w, page_h)
pairs = find_overlapping_pairs(working)
check("تشخیص هم‌پوشانی", any(new_lb in p for p in pairs))

check("حذف لیبل دستی", delete_label(working, new_lb.label_id) and len(working) == 14)
page_counts = {i: sum(1 for lb in working if lb.page_index == i) for i in range(7)}
check("شماره‌گذاری پس از حذف", all(v == 2 for v in page_counts.values()))

working = reset_page(working, original, 0)
check("بازنشانی صفحه", len(working) == 14 and not any(lb.edited for lb in working if lb.page_index == 0))

# تبدیل نسبی (مختصات کامپوننت) نباید مختصات Point را تغییر دهد
lb = working[0]
rx0, ry0, rx1, ry1 = lb.x0 / page_w, lb.y0 / page_h, lb.x1 / page_w, lb.y1 / page_h
set_rect(lb, rx0 * page_w, ry0 * page_h, rx1 * page_w, ry1 * page_h, page_w, page_h)
check("ثابت ماندن مختصات پس از دور نسبی", abs(lb.x0 - original[0].x0) < 0.01 and abs(lb.y0 - original[0].y0) < 0.01)

working = reset_all(original)
check("بازنشانی کل فایل", len(working) == 14 and not any(x.edited for x in working))
doc.close()

candidates = glob.glob(os.path.join("samples", "*.pdf")) + glob.glob("digikala_sample.pdf")
if candidates:
    with open(candidates[0], "rb") as f:
        doc2 = open_pdf(f.read())
    labels2 = ensure_label_ids(detect_labels(doc2))
    check("فایل سه‌لیبلی: مجموع ۳", len(labels2) == 3)
    doc2.close()
else:
    print("SKIP فایل سه‌لیبلی پیدا نشد (samples/digikala_sample.pdf در پروژه نیست)")

print("PHASE3 TEST DONE")
