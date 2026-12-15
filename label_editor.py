"""
label_editor.py — منطق ویرایش دستی محدودهٔ لیبل‌ها (فاز ۳)

این ماژول فقط منطق داده است و هیچ وابستگی به Streamlit ندارد تا
قابل تست خودکار باشد. همهٔ عملیات روی فهرست LabelRectها انجام می‌شود
و مختصات همیشه در سیستم اصلی PDF و بر حسب Point باقی می‌مانند.

قابلیت‌ها: کپی وضعیت اولیه، جابه‌جایی، تغییر اندازه/مختصات، افزودن
محدودهٔ دستی، حذف، بازنشانی تکی/صفحه‌ای/کلی، شماره‌گذاری مجدد،
محدودکردن به صفحه و بررسی هم‌پوشانی.
"""

from __future__ import annotations

import copy

from label_detector import LabelRect

MIN_WIDTH_PT = 28.0    # حدود ۹٫۹ میلی‌متر
MIN_HEIGHT_PT = 20.0   # حدود ۷٫۱ میلی‌متر
PT_TO_MM = 25.4 / 72.0


def ensure_label_ids(labels: list[LabelRect]) -> list[LabelRect]:
    """دادن شناسهٔ ثابت داخلی به لیبل‌هایی که ندارند (تشخیص خودکار)."""
    for i, lb in enumerate(labels, start=1):
        if not lb.label_id:
            lb.label_id = f"auto-{lb.page_index}-{i}"
    return labels


def clone_labels(labels: list[LabelRect]) -> list[LabelRect]:
    """کپی عمیق؛ تغییر نسخهٔ کاری، نسخهٔ اولیه را خراب نمی‌کند."""
    return copy.deepcopy(labels)


def page_bounds(document) -> dict[int, tuple[float, float]]:
    """ابعاد هر صفحه: {page_index: (width_pt, height_pt)}"""
    bounds = {}
    for i in range(document.page_count):
        rect = document.load_page(i).rect
        bounds[i] = (rect.width, rect.height)
    return bounds


def _reading_sort_key(label: LabelRect):
    # بالا به پایین، در هر ردیف راست به چپ (مثل تشخیص فاز ۲)
    return (label.page_index, round(label.y0 / 10), -label.x0)


def renumber(labels: list[LabelRect]) -> list[LabelRect]:
    """مرتب‌سازی و شماره‌گذاری مجدد داخل صفحه و در کل فایل."""
    labels.sort(key=_reading_sort_key)
    counters: dict[int, int] = {}
    for i, lb in enumerate(labels, start=1):
        lb.global_index = i
        counters[lb.page_index] = counters.get(lb.page_index, 0) + 1
        lb.index_in_page = counters[lb.page_index]
    return labels


def clamp_rect(label: LabelRect, page_w: float, page_h: float) -> LabelRect:
    """محدودکردن کادر داخل صفحه و رعایت حداقل اندازه."""
    label.x0 = max(0.0, min(label.x0, page_w - MIN_WIDTH_PT))
    label.y0 = max(0.0, min(label.y0, page_h - MIN_HEIGHT_PT))
    label.x1 = max(label.x0 + MIN_WIDTH_PT, min(label.x1, page_w))
    label.y1 = max(label.y0 + MIN_HEIGHT_PT, min(label.y1, page_h))
    label.x0, label.y0 = round(label.x0, 2), round(label.y0, 2)
    label.x1, label.y1 = round(label.x1, 2), round(label.y1, 2)
    return label


def mark_edited(label: LabelRect) -> LabelRect:
    label.edited = True
    return label


def set_rect(
    label: LabelRect, x0: float, y0: float, x1: float, y1: float,
    page_w: float, page_h: float,
) -> LabelRect:
    """تنظیم مستقیم مختصات (از کنترل عددی یا کشیدن ماوس)."""
    label.x0, label.y0, label.x1, label.y1 = x0, y0, x1, y1
    clamp_rect(label, page_w, page_h)
    return mark_edited(label)


def move_label(
    label: LabelRect, dx_pt: float, dy_pt: float, page_w: float, page_h: float
) -> LabelRect:
    """جابه‌جایی کادر بدون تغییر اندازه؛ اجازهٔ خروج از صفحه ندارد."""
    w, h = label.width_pt, label.height_pt
    label.x0 = max(0.0, min(label.x0 + dx_pt, page_w - w))
    label.y0 = max(0.0, min(label.y0 + dy_pt, page_h - h))
    label.x1, label.y1 = label.x0 + w, label.y0 + h
    label.x0, label.y0 = round(label.x0, 2), round(label.y0, 2)
    label.x1, label.y1 = round(label.x1, 2), round(label.y1, 2)
    return mark_edited(label)


def find_label(labels: list[LabelRect], label_id: str) -> LabelRect | None:
    for lb in labels:
        if lb.label_id == label_id:
            return lb
    return None


_manual_counter = 0


def add_manual_label(
    labels: list[LabelRect], page_index: int,
    x0: float, y0: float, x1: float, y1: float,
    page_w: float, page_h: float,
) -> LabelRect:
    """افزودن محدودهٔ دستی جدید روی یک صفحه."""
    global _manual_counter
    _manual_counter += 1
    label = LabelRect(
        page_index=page_index,
        page_number=page_index + 1,
        label_id=f"manual-{page_index}-{_manual_counter}",
        manual=True,
        edited=True,
        confident=False,
        reasons=["این محدوده به‌صورت دستی اضافه شده است."],
        x0=min(x0, x1), y0=min(y0, y1), x1=max(x0, x1), y1=max(y0, y1),
    )
    clamp_rect(label, page_w, page_h)
    labels.append(label)
    renumber(labels)
    return label


def delete_label(labels: list[LabelRect], label_id: str) -> bool:
    """حذف یک محدوده و شماره‌گذاری مجدد."""
    before = len(labels)
    labels[:] = [lb for lb in labels if lb.label_id != label_id]
    if len(labels) != before:
        renumber(labels)
        return True
    return False


def reset_label(
    working: list[LabelRect], original: list[LabelRect], label_id: str
) -> bool:
    """بازگرداندن یک لیبل به تشخیص خودکار. محدودهٔ دستی حذف می‌شود."""
    orig = find_label(original, label_id)
    work = find_label(working, label_id)
    if orig is None:
        if work is not None:
            return delete_label(working, label_id)
        return False
    if work is None:
        working.append(copy.deepcopy(orig))
    else:
        fresh = copy.deepcopy(orig)
        work.x0, work.y0, work.x1, work.y1 = fresh.x0, fresh.y0, fresh.x1, fresh.y1
        work.edited = False
        work.confident = fresh.confident
        work.reasons = list(fresh.reasons)
    renumber(working)
    return True


def reset_page(
    working: list[LabelRect], original: list[LabelRect], page_index: int
) -> list[LabelRect]:
    """بازگرداندن همهٔ لیبل‌های یک صفحه به تشخیص اولیهٔ خودکار."""
    kept = [lb for lb in working if lb.page_index != page_index]
    fresh = [copy.deepcopy(lb) for lb in original if lb.page_index == page_index]
    result = kept + fresh
    renumber(result)
    return result


def reset_all(original: list[LabelRect]) -> list[LabelRect]:
    """بازگرداندن کل فایل به تشخیص خودکار اولیه."""
    result = clone_labels(original)
    renumber(result)
    return result


def overlaps(a: LabelRect, b: LabelRect) -> bool:
    """هم‌پوشانی واقعی (با مساحت مثبت) بین دو کادر از یک صفحه."""
    if a.page_index != b.page_index:
        return False
    width = min(a.x1, b.x1) - max(a.x0, b.x0)
    height = min(a.y1, b.y1) - max(a.y0, b.y0)
    return width > 0.5 and height > 0.5


def find_overlapping_pairs(labels: list[LabelRect]) -> list[tuple[LabelRect, LabelRect]]:
    """همهٔ جفت‌های هم‌پوشان داخل هر صفحه."""
    pairs = []
    for i, a in enumerate(labels):
        for b in labels[i + 1:]:
            if overlaps(a, b):
                pairs.append((a, b))
    return pairs

