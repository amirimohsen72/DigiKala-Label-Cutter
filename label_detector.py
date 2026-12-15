"""
label_detector.py — تشخیص خودکار محدودهٔ لیبل‌ها در صفحات PDF (فاز ۲)

روش تشخیص (بدون فرض سطر/ستون ثابت):
۱) استخراج عناصر هر صفحه با PyMuPDF:
   - بلوک‌های متنی (page.get_text("blocks"))
   - تصاویر مانند QR Code و محدودهٔ آن‌ها (get_images / get_image_rects)
   - اشکال برداری مانند میله‌های بارکد (page.get_drawings)
۲) حذف عناصر نامرتبط؛ مثلاً drawing بزرگی که تقریباً کل صفحه را پوشانده
   (قاب/پس‌زمینهٔ صفحه) جزو محتوای لیبل نیست.
۳) گروه‌بندی عناصر نزدیک به هم: هر عنصر را کمی بزرگ می‌کنیم و اگر
   محدوده‌های بزرگ‌شده هم‌دیگر را قطع کنند، در یک گروه (یک لیبل) قرار
   می‌گیرند. اجزای یک لیبل (متن، QR، بارکد) به‌صورت زنجیره‌ای به هم
   وصل می‌شوند و بین دو لیبل فضای خالی بزرگ‌تری وجود دارد.
۴) محدودهٔ نهایی هر لیبل = کوچک‌ترین مستطیل دربرگیرندهٔ عناصر گروه،
   در سیستم مختصات اصلی PDF و بر حسب Point (قابل استفاده برای Crop
   در فاز بعد).
۵) ارزیابی اطمینان هر محدوده با چند بررسی ساده (وجود متن، وجود QR یا
   بارکد، اندازهٔ غیرعادی نسبت به بقیهٔ لیبل‌های فایل و ...).
   محدودهٔ نامطمئن با دلیل فارسی گزارش می‌شود، نه به‌صورت قطعی.

هیچ تعداد سطر/ستون ثابتی در کد وجود ندارد؛ تعداد لیبل‌ها از روی
محتوای واقعی هر صفحه به‌دست می‌آید.
"""

from __future__ import annotations

from dataclasses import dataclass, field

try:
    import pymupdf as fitz
except ImportError:  # سازگاری با نسخه‌های قدیمی‌تر
    import fitz

# فاصلهٔ اتصال دو عنصر بر حسب پوینت (حدود ۳٫۲ میلی‌متر).
# هر عنصر از هر طرف به‌اندازهٔ این مقدار بزرگ می‌شود؛ پس عملاً دو عنصر
# تا فاصلهٔ دو برابر این عدد (۱۸ پوینت) به هم وصل می‌شوند.
# در فایل نمونهٔ واقعی: فاصلهٔ اجزای داخل یک لیبل حداکثر حدود ۱۴ پوینت
# و فاصلهٔ بین دو لیبل حدود ۲۶ پوینت است؛ پس ۹ مقدار مناسبی است.
CLUSTER_GAP_PT = 9.0

# حاشیهٔ اضافه دور محدودهٔ نهایی لیبل بر حسب پوینت، تا لبهٔ بارکد یا
# متن دقیقاً روی مرز برش نیفتد.
LABEL_PADDING_PT = 4.0

# اگر drawing ای بیش از این نسبت از پهنای صفحه و ارتفاع صفحه را پوشش
# دهد، قاب/پس‌زمینهٔ صفحه است و جزو محتوای لیبل محسوب نمی‌شود.
PAGE_FRAME_WIDTH_RATIO = 0.55
PAGE_FRAME_HEIGHT_RATIO = 0.55


@dataclass
class LabelRect:
    """محدودهٔ یک لیبل تشخیص‌داده‌شده در مختصات PDF (Point)."""

    page_index: int          # شماره صفحه از صفر (برای Crop)
    page_number: int         # شماره صفحه از یک (برای نمایش به کاربر)
    index_in_page: int = 0   # شماره لیبل داخل صفحه از یک
    global_index: int = 0    # شماره لیبل در کل فایل از یک
    x0: float = 0.0
    y0: float = 0.0
    x1: float = 0.0
    y1: float = 0.0
    label_id: str = ""       # شناسهٔ ثابت داخلی (فاز ۳)؛ مستقل از شمارهٔ نمایشی
    manual: bool = False     # True یعنی کاربر دستی اضافه کرده است
    edited: bool = False     # True یعنی نسبت به تشخیص خودکار تغییر کرده است
    confident: bool = True
    reasons: list[str] = field(default_factory=list)  # دلیل‌های نامطمئن‌بودن (فارسی)
    text_count: int = 0
    image_count: int = 0
    drawing_count: int = 0

    @property
    def width_pt(self) -> float:
        return self.x1 - self.x0

    @property
    def height_pt(self) -> float:
        return self.y1 - self.y0

    @property
    def width_mm(self) -> float:
        return round(self.width_pt * 25.4 / 72.0, 2)

    @property
    def height_mm(self) -> float:
        return round(self.height_pt * 25.4 / 72.0, 2)

    def to_dict(self) -> dict:
        """تبدیل به دیکشنری ساده؛ مناسب مرحلهٔ Crop و گزارش‌گیری."""
        return {
            "page_index": self.page_index,
            "page_number": self.page_number,
            "index_in_page": self.index_in_page,
            "global_index": self.global_index,
            "x0": round(self.x0, 2),
            "y0": round(self.y0, 2),
            "x1": round(self.x1, 2),
            "y1": round(self.y1, 2),
            "width_mm": self.width_mm,
            "height_mm": self.height_mm,
            "label_id": self.label_id,
            "manual": self.manual,
            "edited": self.edited,
            "confident": self.confident,
            "reasons": list(self.reasons),
            "text_count": self.text_count,
            "image_count": self.image_count,
            "drawing_count": self.drawing_count,
        }


@dataclass
class _Element:
    """یک عنصر محتوایی صفحه: متن، تصویر یا شکل برداری (بارکد)."""

    kind: str  # "text" | "image" | "drawing"
    rect: "fitz.Rect"


def _expanded(rect: "fitz.Rect", gap: float) -> "fitz.Rect":
    return fitz.Rect(rect.x0 - gap, rect.y0 - gap, rect.x1 + gap, rect.y1 + gap)


def _collect_elements(page: "fitz.Page") -> list[_Element]:
    """استخراج عناصر محتوایی صفحه و حذف قاب بزرگ صفحه."""
    elements: list[_Element] = []
    page_w, page_h = page.rect.width, page.rect.height

    # ۱) بلوک‌های متنی
    for block in page.get_text("blocks"):
        x0, y0, x1, y1, text = block[:5]
        if text and text.strip():
            elements.append(_Element("text", fitz.Rect(x0, y0, x1, y1)))

    # ۲) تصاویر (مثل QR Code) همراه با محدودهٔ روی صفحه
    for img in page.get_images(full=True):
        xref = img[0]
        for rect in page.get_image_rects(xref):
            elements.append(_Element("image", fitz.Rect(rect)))

    # ۳) اشکال برداری؛ در لیبل دیجی‌کالا میله‌های بارکد همین‌ها هستند.
    #    اما drawing ای که تقریباً کل صفحه را پوشانده قاب/پس‌زمینه است.
    #    در فایل نمونه، پس‌زمینه یک مستطیل سفید پرشدهٔ بزرگ است
    #    (fill سفید، بدون خط دور و فقط یک مستطیل)؛ آن را حذف می‌کنیم.
    for drawing in page.get_drawings():
        rect = drawing["rect"]
        if rect.is_empty or rect.width <= 0 or rect.height <= 0:
            continue
        if (
            rect.width > PAGE_FRAME_WIDTH_RATIO * page_w
            and rect.height > PAGE_FRAME_HEIGHT_RATIO * page_h
        ):
            continue
        fill = drawing.get("fill")
        items = drawing.get("items") or []
        is_large_white_rect = (
            fill == (1, 1, 1)
            and drawing.get("color") is None
            and len(items) == 1
            and items[0][0] == "re"
            and rect.width > PAGE_FRAME_WIDTH_RATIO * page_w
        )
        if is_large_white_rect:
            continue
        elements.append(_Element("drawing", fitz.Rect(rect)))

    return elements


def _cluster_elements(elements: list[_Element], gap: float) -> list[list[_Element]]:
    """
    گروه‌بندی عناصر نزدیک به هم با الگوریتم Union-Find.

    دو عنصر وقتی در یک گروه قرار می‌گیرند که محدودهٔ بزرگ‌شدهٔ آن‌ها
    (با فاصلهٔ gap از هر طرف) هم‌دیگر را قطع کند. به این ترتیب اجزای
    یک لیبل زنجیره‌وار به هم وصل می‌شوند.
    """
    n = len(elements)
    parent = list(range(n))

    def find(a: int) -> int:
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    expanded = [_expanded(el.rect, gap) for el in elements]
    for i in range(n):
        for j in range(i + 1, n):
            if expanded[i].intersects(expanded[j]):
                union(i, j)

    groups: dict[int, list[_Element]] = {}
    for i, el in enumerate(elements):
        groups.setdefault(find(i), []).append(el)
    return list(groups.values())


def _group_to_label(
    group: list[_Element], page_index: int, page_rect: "fitz.Rect"
) -> LabelRect:
    """ساخت محدودهٔ نهایی لیبل از روی عناصر یک گروه."""
    x0 = min(el.rect.x0 for el in group)
    y0 = min(el.rect.y0 for el in group)
    x1 = max(el.rect.x1 for el in group)
    y1 = max(el.rect.y1 for el in group)

    # حاشیهٔ کوچک امن، بدون خروج از محدودهٔ صفحه
    x0 = max(page_rect.x0, x0 - LABEL_PADDING_PT)
    y0 = max(page_rect.y0, y0 - LABEL_PADDING_PT)
    x1 = min(page_rect.x1, x1 + LABEL_PADDING_PT)
    y1 = min(page_rect.y1, y1 + LABEL_PADDING_PT)

    return LabelRect(
        page_index=page_index,
        page_number=page_index + 1,
        x0=round(x0, 2),
        y0=round(y0, 2),
        x1=round(x1, 2),
        y1=round(y1, 2),
        text_count=sum(1 for el in group if el.kind == "text"),
        image_count=sum(1 for el in group if el.kind == "image"),
        drawing_count=sum(1 for el in group if el.kind == "drawing"),
    )


def _sort_key(label: LabelRect) -> tuple[float, float]:
    """
    ترتیب خواندن روی صفحه: از بالا به پایین، و در هر ردیف راست به چپ.
    (برای لیبل‌های فارسی، ستون راست اول خوانده می‌شود.)
    """
    return (round(label.y0 / 10), -label.x0)


def _median(values: list[float]) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    mid = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[mid]
    return (ordered[mid - 1] + ordered[mid]) / 2.0


def _assess_confidence(labels: list[LabelRect]) -> None:
    """
    ارزیابی اطمینان هر محدوده و پر کردن فیلدهای confident و reasons.

    این یک امتیاز قطعی نیست؛ مجموعه‌ای بررسی ساده روی ساختار گروه است:
    - متن نداشتن یعنی احتمالاً لیبل واقعی نیست یا متن آن قابل استخراج نیست؛
    - نداشتن تصویر (QR) و شکل برداری (بارکد) یعنی اجزای مهم لیبل نیستند؛
    - اندازهٔ خیلی متفاوت با اندازهٔ معمول لیبل‌های همین فایل (میانه)
      یعنی احتمال ادغام اشتباه دو لیبل یا جدا شدن بخشی از یک لیبل.
    """
    widths = [lb.width_pt for lb in labels]
    heights = [lb.height_pt for lb in labels]
    med_w = _median(widths)
    med_h = _median(heights)

    for lb in labels:
        reasons: list[str] = []
        if lb.text_count == 0:
            reasons.append("در این محدوده متن قابل استخراج پیدا نشد.")
        if lb.image_count == 0 and lb.drawing_count == 0:
            reasons.append("در این محدوده QR Code یا بارکد پیدا نشد.")
        if med_w > 0 and (lb.width_pt > 1.8 * med_w or lb.width_pt < 0.45 * med_w):
            reasons.append("عرض این محدوده با اندازهٔ معمول لیبل‌های فایل متفاوت است.")
        if med_h > 0 and (lb.height_pt > 1.8 * med_h or lb.height_pt < 0.45 * med_h):
            reasons.append("ارتفاع این محدوده با اندازهٔ معمول لیبل‌های فایل متفاوت است.")
        lb.reasons = reasons
        lb.confident = not reasons


def detect_labels_on_page(page: "fitz.Page", page_index: int) -> list[LabelRect]:
    """تشخیص لیبل‌های یک صفحه. خروجی: لیست LabelRect به ترتیب خواندن."""
    elements = _collect_elements(page)
    if not elements:
        return []
    groups = _cluster_elements(elements, CLUSTER_GAP_PT)
    labels = [_group_to_label(g, page_index, page.rect) for g in groups if g]
    labels.sort(key=_sort_key)
    for i, lb in enumerate(labels, start=1):
        lb.index_in_page = i
    return labels


def detect_labels(document: "fitz.Document") -> list[LabelRect]:
    """
    تشخیص لیبل‌های همهٔ صفحات سند.

    خروجی: فهرست LabelRect با شمارهٔ سراسری (از یک) و وضعیت اطمینان.
    ترتیب: صفحه‌به‌صفحه؛ داخل هر صفحه بالا به پایین و راست به چپ.
    """
    all_labels: list[LabelRect] = []
    for page_index in range(document.page_count):
        page = document.load_page(page_index)
        all_labels.extend(detect_labels_on_page(page, page_index))

    for i, lb in enumerate(all_labels, start=1):
        lb.global_index = i

    _assess_confidence(all_labels)
    return all_labels


