"""
app.py — رابط کاربری برنامه Smart Label Cutter (فازهای ۱ تا ۶)

فاز ۱: خواندن و نمایش PDF
فاز ۲: تشخیص خودکار محدودهٔ لیبل‌ها
فاز ۳: ویرایش دستی محدوده‌ها و تأیید هر صفحه
فاز ۴: برش برداری لیبل‌های تأییدشده و ساخت PDF تک‌ستونه با
پیش‌نمایش و دانلود.
فاز ۵: تولید PNG هر لیبل در DPI انتخابی و دانلود گروهی ZIP.
فاز ۶: ساخت تصویر پیوسته (Continuous Strip) از تمام لیبل‌های تأییدشده.

مختصات همیشه در سیستم اصلی PDF و بر حسب Point نگه داشته می‌شوند
و فایل اصلی هرگز تغییر نمی‌کند.
"""

import base64
import hashlib

import streamlit as st

from pdf_reader import PdfError, get_all_page_sizes_mm, get_page_count, open_pdf, render_page_to_png
from label_detector import detect_labels
from label_editor import (
    PT_TO_MM,
    add_manual_label,
    clamp_rect,
    clone_labels,
    delete_label,
    ensure_label_ids,
    find_label,
    find_overlapping_pairs,
    mark_edited,
    move_label,
    renumber,
    reset_all,
    reset_label,
    reset_page,
    set_rect,
)
from label_box_editor import label_box_editor
from pdf_output import OutputError, OutputSettings, build_single_column_pdf
from png_export import DEFAULT_DPI, DEFAULT_ZIP_NAME, SUPPORTED_DPIS, build_label_pngs, build_zip
from strip_export import DEFAULT_STRIP_DPI, DEFAULT_STRIP_NAME, SUPPORTED_DPIS as STRIP_SUPPORTED_DPIS, build_continuous_strip, create_preview
from preview import render_page_with_boxes

# ---------------------------------------------------------------------------
# تنظیمات صفحه و راست‌چین (RTL) کردن رابط کاربری
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="برش‌دهنده هوشمند لیبل دیجی‌کالا",
    page_icon="🏷️",
    layout="wide",
)

st.markdown(
    """
    <style>
    /* راست‌چین و فارسی‌کردن کل محیط برنامه */
    .stApp {
        direction: rtl;
        text-align: right;
        font-family: Tahoma, "Segoe UI", sans-serif;
    }
    /* راست‌چین کردن عنوان‌ها و متن‌ها */
    h1, h2, h3, p, label, .stCaption {
        direction: rtl;
        text-align: right;
        font-family: Tahoma, "Segoe UI", sans-serif;
    }
    /* وسط‌چین نبودن دکمه‌ها و ورودی‌ها در موبایل */
    .stSelectbox label, .stFileUploader label {
        direction: rtl;
        text-align: right;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# ---------------------------------------------------------------------------
# عنوان و توضیح کوتاه
# ---------------------------------------------------------------------------
st.title("🏷️ برش‌دهنده هوشمند لیبل دیجی‌کالا")
st.caption(
    "فاز ۶: ساخت تصویر پیوسته (Continuous Strip) از لیبل‌های تأییدشده؛ "
    "خروجی‌های PNG، ZIP و PDF فازهای قبل همچنان قابل دانلود هستند."
)

# ---------------------------------------------------------------------------
# انتخاب فایل PDF
# ---------------------------------------------------------------------------
uploaded_file = st.file_uploader(
    "فایل PDF لیبل‌های دیجی‌کالا را انتخاب کنید:",
    type=["pdf"],
    accept_multiple_files=False,
)

if uploaded_file is None:
    st.info("هنوز فایلی انتخاب نشده است. یک فایل PDF انتخاب کنید تا صفحات آن نمایش داده شود.")
    st.stop()

# ---------------------------------------------------------------------------
# باز کردن و خواندن PDF — با مدیریت خطای فارسی
# ---------------------------------------------------------------------------
try:
    document = open_pdf(uploaded_file.getvalue())
except PdfError as error:
    st.error(f"خطا در خواندن فایل: {error}")
    st.stop()
except Exception:
    st.error("خطای پیش‌بینی‌نشده‌ای رخ داد. لطفاً دوباره تلاش کنید یا یک PDF دیگر انتخاب کنید.")
    st.stop()

page_count = get_page_count(document)
all_sizes = get_all_page_sizes_mm(document)

# ---------------------------------------------------------------------------
# وضعیت ویرایش (فاز ۳): تشخیص اولیه جدا از نسخهٔ کاری نگه داشته می‌شود.
# کلید = اثرانگشت محتوای فایل؛ با فایل جدید، وضعیت تازه ساخته می‌شود.
# ---------------------------------------------------------------------------
file_key = hashlib.sha256(uploaded_file.getvalue()).hexdigest()
if st.session_state.get("editor_file_key") != file_key:
    detected = ensure_label_ids(clone_labels(detect_labels(document)))
    renumber(detected)
    st.session_state["editor_file_key"] = file_key
    st.session_state["original_labels"] = detected
    st.session_state["working_labels"] = clone_labels(detected)
    st.session_state["selected_label_id"] = detected[0].label_id if detected else ""
    st.session_state["approved_pages"] = set()
    st.session_state["last_component_event"] = None

original_labels = st.session_state["original_labels"]
working_labels: list = st.session_state["working_labels"]
approved_pages: set = st.session_state["approved_pages"]


def page_size_pt(idx: int) -> tuple[float, float]:
    rect = document.load_page(idx).rect
    return rect.width, rect.height


def touch_page(page_index: int) -> None:
    """هر ویرایش، تأیید قبلی همان صفحه را باطل می‌کند."""
    approved_pages.discard(page_index)
    st.session_state["working_labels"] = working_labels


labels_by_page: dict[int, list] = {}
for label in working_labels:
    labels_by_page.setdefault(label.page_index, []).append(label)
uncertain_labels = [label for label in working_labels if not label.confident]
overlapping_pairs = find_overlapping_pairs(working_labels)

st.success(f"فایل «{uploaded_file.name}» با موفقیت خوانده شد.")

col1, col2, col3, col4 = st.columns(4)
with col1:
    st.metric(label="تعداد کل صفحات", value=f"{page_count} صفحه")
with col2:
    st.metric(label="تعداد کل لیبل‌ها", value=f"{len(working_labels)} لیبل")
with col3:
    approved_count = sum(1 for i in range(page_count) if i in approved_pages)
    st.metric(label="صفحات تأییدشده", value=f"{approved_count} از {page_count}")
with col4:
    st.metric(label="لیبل‌های ویرایش‌شده/دستی", value=f"{sum(1 for lb in working_labels if lb.edited)} مورد")

st.subheader("ابعاد صفحات (میلی‌متر)")
st.table(
    [
        {"صفحه": number, "عرض (میلی‌متر)": width, "ارتفاع (میلی‌متر)": height}
        for number, width, height in all_sizes
    ]
)

# ---------------------------------------------------------------------------
# انتخاب صفحه و نمایش تصویر آن
# ---------------------------------------------------------------------------
st.subheader("نمایش صفحه")

selected_page_number = st.selectbox(
    "صفحه موردنظر را انتخاب کنید:",
    options=list(range(1, page_count + 1)),
    format_func=lambda n: f"صفحه {n} از {page_count}",
)

# شماره صفحه در PyMuPDF از صفر شروع می‌شود، ولی برای کاربر از ۱ نشان می‌دهیم.
page_index = selected_page_number - 1
page = document.load_page(page_index)
page_w_pt, page_h_pt = page_size_pt(page_index)
width_mm, height_mm = page_w_pt * PT_TO_MM, page_h_pt * PT_TO_MM

page_status = "تأیید شده ✅" if page_index in approved_pages else "نیازمند بررسی"
st.write(
    f"صفحه {selected_page_number}: عرض {width_mm:.1f} میلی‌متر × ارتفاع {height_mm:.1f} میلی‌متر — وضعیت: {page_status}"
)

page_labels = labels_by_page.get(page_index, [])
st.write(f"تعداد لیبل‌های این صفحه: {len(page_labels)} لیبل")

# انتخاب لیبل از فهرست صفحه؛ انتخاب روی تصویر هم همین وضعیت را عوض می‌کند.
if page_labels:
    options = [""] + [lb.label_id for lb in page_labels]
    labels_text = {lb.label_id: f"لیبل {lb.index_in_page} — صفحه {lb.page_number}" for lb in page_labels}
    current_selection = st.session_state.get("selected_label_id", "")
    if current_selection not in options:
        current_selection = page_labels[0].label_id
    picked = st.selectbox(
        "لیبل موردنظر برای ویرایش را انتخاب کنید:",
        options=options,
        index=options.index(current_selection),
        format_func=lambda lid: labels_text.get(lid, "بدون انتخاب"),
        key=f"label_picker_{page_index}",
        on_change=lambda pid=page_index: st.session_state.__setitem__(
            "selected_label_id", st.session_state.get(f"label_picker_{pid}", "")
        ),
    )
    selected_id = picked or current_selection
    st.session_state["selected_label_id"] = selected_id
else:
    selected_id = ""
    st.info("در این صفحه هنوز لیبلی وجود ندارد؛ با دکمهٔ «افزودن محدودهٔ دستی» داخل ویرایشگر یکی بسازید.")

# ---------------------------------------------------------------------------
# ویرایشگر کادر با ماوس/لمس — مختصات نسبی ۰..۱، مستقل از اندازهٔ تصویر
# ---------------------------------------------------------------------------
plain_png = render_page_to_png(page, zoom=2.0)
image_data_url = "data:image/png;base64," + base64.b64encode(plain_png).decode("ascii")
editor_boxes = [
    {
        "id": lb.label_id,
        "label": lb.index_in_page,
        "confident": lb.confident,
        "x0": lb.x0 / page_w_pt,
        "y0": lb.y0 / page_h_pt,
        "x1": lb.x1 / page_w_pt,
        "y1": lb.y1 / page_h_pt,
    }
    for lb in page_labels
]
event = label_box_editor(
    image_data_url=image_data_url,
    boxes=editor_boxes,
    selected_id=selected_id if selected_id in [lb.label_id for lb in page_labels] else "",
    page_width=page_w_pt,
    page_height=page_h_pt,
    key=f"box_editor_{page_index}_{file_key}",
)

# پردازش رویداد کامپوننت فقط وقتی واقعاً جدید است (جلوگیری از حلقهٔ تکرار)
if event and event != st.session_state.get("last_component_event"):
    st.session_state["last_component_event"] = event
    etype = event.get("type")
    if etype == "select":
        sid = event.get("selectedId") or ""
        if find_label(working_labels, sid) is not None:
            st.session_state["selected_label_id"] = sid
            st.rerun()
    elif etype == "boxes":
        changed = False
        for item in event.get("boxes", []):
            lb = find_label(working_labels, item.get("id", ""))
            if lb is None:
                continue
            set_rect(
                lb,
                float(item["x0"]) * page_w_pt,
                float(item["y0"]) * page_h_pt,
                float(item["x1"]) * page_w_pt,
                float(item["y1"]) * page_h_pt,
                page_w_pt, page_h_pt,
            )
            changed = True
        if event.get("selectedId"):
            st.session_state["selected_label_id"] = event["selectedId"]
        if changed:
            touch_page(page_index)
            renumber(working_labels)
            st.rerun()
    elif etype == "create":
        new_label = add_manual_label(
            working_labels, page_index,
            float(event["x0"]) * page_w_pt,
            float(event["y0"]) * page_h_pt,
            float(event["x1"]) * page_w_pt,
            float(event["y1"]) * page_h_pt,
            page_w_pt, page_h_pt,
        )
        st.session_state["selected_label_id"] = new_label.label_id
        touch_page(page_index)
        st.rerun()

selected_label = find_label(working_labels, st.session_state.get("selected_label_id", ""))

# ---------------------------------------------------------------------------
# کنترل‌های عددی و دکمه‌ای لیبل انتخاب‌شده (مسیر مطمئن برای همه کاربران)
# ---------------------------------------------------------------------------
st.subheader("ویرایش لیبل انتخاب‌شده")
if selected_label is not None:
    origin_text = "دستی (افزوده‌شده توسط شما)" if selected_label.manual else (
        "ویرایش‌شده نسبت به تشخیص خودکار" if selected_label.edited else "تشخیص خودکار"
    )
    st.write(
        f"لیبل {selected_label.index_in_page} در صفحهٔ {selected_label.page_number} — {origin_text} — "
        f"عرض {selected_label.width_mm:.2f} × ارتفاع {selected_label.height_mm:.2f} میلی‌متر"
    )

    step_mm = st.selectbox("مقدار جابه‌جایی هر کلیک (میلی‌متر):", options=[1.0, 2.0, 5.0, 10.0], index=2)
    step_pt = step_mm / PT_TO_MM
    mv1, mv2, mv3, mv4 = st.columns(4)
    moves = {"⬆ بالا": (0.0, -step_pt), "⬇ پایین": (0.0, step_pt), "⬅ چپ": (-step_pt, 0.0), "➡ راست": (step_pt, 0.0)}
    for col, (caption, (dx, dy)) in zip([mv1, mv2, mv3, mv4], moves.items()):
        if col.button(caption, key=f"move_{caption}"):
            move_label(selected_label, dx, dy, page_w_pt, page_h_pt)
            touch_page(page_index)
            renumber(working_labels)
            st.rerun()

    in1, in2, in3, in4 = st.columns(4)
    nx0 = in1.number_input("X شروع (میلی‌متر)", value=selected_label.x0 * PT_TO_MM, step=0.5)
    ny0 = in2.number_input("Y شروع (میلی‌متر)", value=selected_label.y0 * PT_TO_MM, step=0.5)
    nw = in3.number_input("عرض (میلی‌متر)", value=selected_label.width_mm, step=0.5, min_value=1.0)
    nh = in4.number_input("ارتفاع (میلی‌متر)", value=selected_label.height_mm, step=0.5, min_value=1.0)
    if st.button("اعمال مختصات عددی", key="apply_numeric"):
        set_rect(selected_label, nx0 / PT_TO_MM, ny0 / PT_TO_MM, (nx0 + nw) / PT_TO_MM, (ny0 + nh) / PT_TO_MM, page_w_pt, page_h_pt)
        touch_page(page_index)
        renumber(working_labels)
        st.rerun()

    act1, act2, act3 = st.columns(3)
    if act1.button("بازنشانی این لیبل به تشخیص خودکار", key="reset_one"):
        if reset_label(working_labels, original_labels, selected_label.label_id):
            touch_page(page_index)
            st.rerun()
    if act2.button("حذف این لیبل", key="delete_one"):
        if delete_label(working_labels, selected_label.label_id):
            remaining = [lb for lb in page_labels if lb.label_id != selected_label.label_id]
            st.session_state["selected_label_id"] = remaining[0].label_id if remaining else ""
            touch_page(page_index)
            st.rerun()
    if act3.button("بازنشانی همهٔ لیبل‌های این صفحه", key="reset_page_btn"):
        st.session_state["working_labels"] = reset_page(working_labels, original_labels, page_index)
        touch_page(page_index)
        st.rerun()
else:
    st.info("لیبلی انتخاب نشده است؛ روی یک کادر در تصویر کلیک کنید یا از فهرست بالا انتخاب کنید.")

st.subheader("تأیید و بازگشت")
ap1, ap2, ap3 = st.columns(3)
if ap1.button(f"تأیید نهایی صفحهٔ {selected_page_number}", key="approve_page"):
    approved_pages.add(page_index)
    st.rerun()
if ap2.button("لغو تأیید صفحه", key="unapprove_page"):
    approved_pages.discard(page_index)
    st.rerun()
if ap3.button("بازگرداندن کل فایل به تشخیص اولیه", key="reset_all_btn"):
    st.session_state["working_labels"] = reset_all(original_labels)
    approved_pages.clear()
    st.rerun()

if overlapping_pairs:
    pairs_text = "، ".join(
        f"لیبل {a.index_in_page} و {b.index_in_page} در صفحهٔ {a.page_number}" for a, b in overlapping_pairs
    )
    st.warning(f"هم‌پوشانی بین کادرها دیده شد: {pairs_text}. این محدوده‌ها را پیش از تأیید بررسی کنید.")
if uncertain_labels:
    st.warning(
        f"{len(uncertain_labels)} محدودهٔ نامطمئن/دستی وجود دارد؛ "
        "این موارد با کادر نارنجی خط‌چین مشخص شده‌اند."
    )

st.subheader("گزارش محدوده‌ها")
if working_labels:
    st.table(
        [
            {
                "شماره کل": label.global_index,
                "صفحه": label.page_number,
                "وضعیت صفحه": "تأیید شده" if label.page_index in approved_pages else "نیازمند بررسی",
                "شماره در صفحه": label.index_in_page,
                "عرض (میلی‌متر)": label.width_mm,
                "ارتفاع (میلی‌متر)": label.height_mm,
                "منبع": "دستی" if label.manual else ("ویرایش‌شده" if label.edited else "تشخیص خودکار"),
                "اطمینان": "مطمئن" if label.confident else "نامطمئن",
                "علت اطمینان کم": "؛ ".join(label.reasons),
            }
            for label in working_labels
        ]
    )
else:
    st.info("در کل فایل هیچ محدودهٔ لیبلی وجود ندارد.")

# ---------------------------------------------------------------------------
# فاز ۴: برش لیبل‌های تأییدشده و ساخت PDF تک‌ستونه
# فقط لیبل‌های صفحاتی وارد خروجی می‌شوند که کاربر آن‌ها را تأیید کرده است.
# ---------------------------------------------------------------------------
st.subheader("ساخت PDF تک‌ستونه")
approved_labels = [lb for lb in working_labels if lb.page_index in approved_pages]
unapproved_pages = [i + 1 for i in range(page_count) if i not in approved_pages]

if approved_labels:
    st.success(f"{len(approved_labels)} لیبل از صفحات تأییدشده آمادهٔ ساخت خروجی است.")
else:
    st.warning(
        "هنوز هیچ صفحه‌ای تأیید نشده است. برای ساخت خروجی، ابتدا بالای صفحه "
        "دکمهٔ «تأیید نهایی صفحه» را بزنید."
    )
if unapproved_pages:
    st.caption("صفحات تأییدنشده (وارد خروجی نمی‌شوند): " + "، ".join(str(p) for p in unapproved_pages))

out1, out2 = st.columns(2)
target_width_mm = out1.number_input(
    "عرض صفحهٔ خروجی (میلی‌متر)", min_value=10.0, max_value=300.0, value=50.0, step=1.0
)
height_mode = out2.selectbox("حالت ارتفاع صفحه:", options=["خودکار (متناسب با هر لیبل)", "ثابت"])
auto_height = height_mode.startswith("خودکار")
fixed_height_mm = None
if not auto_height:
    fixed_height_mm = out2.number_input(
        "ارتفاع ثابت صفحه (میلی‌متر)", min_value=10.0, max_value=500.0, value=40.0, step=1.0
    )

mg1, mg2, mg3, mg4 = st.columns(4)
margin_left = mg1.number_input("حاشیه چپ (میلی‌متر)", min_value=0.0, value=0.0, step=0.5)
margin_right = mg2.number_input("حاشیه راست (میلی‌متر)", min_value=0.0, value=0.0, step=0.5)
margin_top = mg3.number_input("حاشیه بالا (میلی‌متر)", min_value=0.0, value=0.0, step=0.5)
margin_bottom = mg4.number_input("حاشیه پایین (میلی‌متر)", min_value=0.0, value=0.0, step=0.5)
extra_padding = st.number_input(
    "فاصلهٔ اضافی اطراف محدودهٔ برش (میلی‌متر)", min_value=0.0, value=0.0, step=0.5
)
output_filename = st.text_input("نام فایل خروجی:", value="digikala_labels_50mm.pdf")

output_settings = OutputSettings(
    page_width_mm=float(target_width_mm),
    auto_height=auto_height,
    page_height_mm=float(fixed_height_mm or 40.0),
    margin_left_mm=float(margin_left),
    margin_right_mm=float(margin_right),
    margin_top_mm=float(margin_top),
    margin_bottom_mm=float(margin_bottom),
    extra_padding_mm=float(extra_padding),
)
settings_key = (
    file_key, output_settings.page_width_mm, output_settings.auto_height,
    output_settings.page_height_mm, output_settings.margin_left_mm,
    output_settings.margin_right_mm, output_settings.margin_top_mm,
    output_settings.margin_bottom_mm, output_settings.extra_padding_mm,
    tuple(sorted(approved_pages)),
    tuple((lb.label_id, lb.x0, lb.y0, lb.x1, lb.y1) for lb in approved_labels),
)

if st.button("ساخت پیش‌نمایش خروجی", key="build_output", disabled=not approved_labels):
    try:
        st.session_state["output_pdf_bytes"] = build_single_column_pdf(
            document, approved_labels, output_settings
        )
        st.session_state["output_settings_key"] = settings_key
        st.rerun()
    except OutputError as exc:
        st.error(f"خطا در ساخت خروجی: {exc}")

output_bytes = st.session_state.get("output_pdf_bytes")
if output_bytes and st.session_state.get("output_settings_key") == settings_key:
    import pymupdf as _fitz

    out_doc = _fitz.open(stream=output_bytes, filetype="pdf")
    st.write(f"تعداد صفحات خروجی: {out_doc.page_count} صفحه (هر لیبل در یک صفحه)")
    if out_doc.page_count:
        out_page_number = st.selectbox(
            "صفحهٔ خروجی برای پیش‌نمایش:",
            options=list(range(1, out_doc.page_count + 1)),
            format_func=lambda n: f"صفحهٔ خروجی {n} از {out_doc.page_count}",
            key="output_page_picker",
        )
        out_page = out_doc.load_page(out_page_number - 1)
        st.image(
            render_page_to_png(out_page, zoom=3.0),
            caption=(
                f"پیش‌نمایش لیبل {out_page_number} — "
                f"{out_page.rect.width * PT_TO_MM:.1f} × {out_page.rect.height * PT_TO_MM:.1f} میلی‌متر"
            ),
            use_container_width=True,
        )
    out_doc.close()

    safe_name = output_filename.strip() or "digikala_labels_50mm.pdf"
    if not safe_name.lower().endswith(".pdf"):
        safe_name += ".pdf"
    st.download_button(
        "دانلود PDF تک‌ستونه",
        data=output_bytes,
        file_name=safe_name,
        mime="application/pdf",
        key="download_output",
    )
elif output_bytes:
    st.info("تغییرات جدید اعمال شده است؛ برای به‌روزرسانی خروجی دوباره «ساخت پیش‌نمایش خروجی» را بزنید.")

# ---------------------------------------------------------------------------
# فاز ۵: خروجی PNG و ZIP
# فقط لیبل‌های صفحاتی که تأیید شده‌اند پردازش می‌شوند.
# ---------------------------------------------------------------------------
st.subheader("خروجی PNG و ZIP")

if approved_labels:
    st.success(f"{len(approved_labels)} لیبل تأییدشده برای تولید PNG آماده است.")
else:
    st.warning("هیچ صفحه‌ای تأیید نشده است؛ برای تولید PNG ابتدا صفحات را تأیید کنید.")

png_dpi = st.selectbox(
    "DPI تصویر:", options=SUPPORTED_DPIS, index=SUPPORTED_DPIS.index(DEFAULT_DPI)
)
png_zip_name = st.text_input("نام فایل ZIP:", value=DEFAULT_ZIP_NAME)

png_settings_key = (
    file_key,
    output_settings.page_width_mm,
    output_settings.auto_height,
    output_settings.page_height_mm,
    output_settings.margin_left_mm,
    output_settings.margin_right_mm,
    output_settings.margin_top_mm,
    output_settings.margin_bottom_mm,
    output_settings.extra_padding_mm,
    tuple(sorted(approved_pages)),
    tuple((lb.label_id, lb.x0, lb.y0, lb.x1, lb.y1) for lb in approved_labels),
    png_dpi,
)

if st.button("ساخت تصاویر PNG", key="build_png", disabled=not approved_labels):
    try:
        st.session_state["png_images"] = build_label_pngs(
            document, approved_labels, output_settings, png_dpi
        )
        st.session_state["png_settings_key"] = png_settings_key
        st.rerun()
    except Exception as exc:
        st.error(f"خطا در ساخت تصاویر PNG: {exc}")

png_images = st.session_state.get("png_images")
if png_images and st.session_state.get("png_settings_key") == png_settings_key:
    ok_count = sum(1 for img in png_images if img.ok)
    err_count = len(png_images) - ok_count
    st.write(f"تعداد تصاویر ساخته‌شده: {ok_count} از {len(png_images)} (خطا: {err_count})")

    if err_count:
        st.warning("بعضی تصاویر با خطا مواجه شدند:")
        for img in png_images:
            if not img.ok:
                st.caption(f"❌ {img.filename}: {img.error}")

    if ok_count:
        # پیش‌نمایش تصاویر
        out_page_number = st.selectbox(
            "تصویر برای پیش‌نمایش:",
            options=list(range(1, ok_count + 1)),
            format_func=lambda n: f"تصویر {n} از {ok_count}",
            key="png_page_picker",
        )
        # پیدا کردن nامین تصویر موفق
        idx = 0
        for i, img in enumerate(png_images):
            if img.ok:
                idx += 1
                if idx == out_page_number:
                    st.image(
                        img.png_bytes,
                        caption=(
                            f"تصویر {img.filename} — "
                            f"{img.width_px}×{img.height_px} پیکسل "
                            f"({img.width_px / png_dpi * 25.4:.1f}×{img.height_px / png_dpi * 25.4:.1f} میلی‌متر در {png_dpi} DPI)"
                        ),
                        use_container_width=True,
                    )
                    break

        # ساخت و دانلود ZIP
        if st.button("ساخت و دانلود ZIP", key="build_zip"):
            zip_bytes = build_zip(png_images)
            safe_zip = png_zip_name.strip() or DEFAULT_ZIP_NAME
            if not safe_zip.lower().endswith(".zip"):
                safe_zip += ".zip"
            st.download_button(
                "دانلود ZIP",
                data=zip_bytes,
                file_name=safe_zip,
                mime="application/zip",
                key="download_zip",
            )

# ---------------------------------------------------------------------------
# فاز ۶: تصویر پیوسته (Continuous Strip)
# تمام لیبل‌های تأییدشده در یک تصویر بلند پیوسته
# ---------------------------------------------------------------------------
st.subheader("تصویر پیوسته لیبل‌ها (Continuous Strip)")

if approved_labels:
    st.success(f"{len(approved_labels)} لیبل تأییدشده برای تصویر پیوسته آماده است.")
else:
    st.warning("هیچ صفحه‌ای تأیید نشده است؛ برای ساخت تصویر پیوسته ابتدا صفحات را تأیید کنید.")

col1, col2 = st.columns(2)
strip_dpi = col1.selectbox(
    "DPI تصویر پیوسته:", options=STRIP_SUPPORTED_DPIS, index=STRIP_SUPPORTED_DPIS.index(DEFAULT_STRIP_DPI)
)
gap_mm = col2.number_input(
    "فاصله بین لیبل‌ها (میلی‌متر):", min_value=0.0, max_value=20.0, value=2.0, step=0.5
)
strip_filename = st.text_input("نام فایل خروجی:", value=DEFAULT_STRIP_NAME)

# کلید کش شامل تمام متغیرهای تأثیرگذار
strip_settings_key = (
    file_key,
    output_settings.page_width_mm,
    output_settings.auto_height,
    output_settings.page_height_mm,
    output_settings.margin_left_mm,
    output_settings.margin_right_mm,
    output_settings.margin_top_mm,
    output_settings.margin_bottom_mm,
    output_settings.extra_padding_mm,
    tuple(sorted(approved_pages)),
    tuple((lb.label_id, lb.x0, lb.y0, lb.x1, lb.y1) for lb in approved_labels),
    strip_dpi,
    gap_mm,
)

if st.button("ساخت تصویر پیوسته", key="build_strip", disabled=not approved_labels):
    try:
        st.session_state["strip_result"] = build_continuous_strip(
            document, approved_labels, output_settings, strip_dpi, gap_mm
        )
        st.session_state["strip_settings_key"] = strip_settings_key
        st.rerun()
    except Exception as exc:
        st.error(f"خطا در ساخت تصویر پیوسته: {exc}")

strip_result = st.session_state.get("strip_result")
if strip_result and st.session_state.get("strip_settings_key") == strip_settings_key:
    if strip_result.ok:
        st.write(f"تعداد لیبل‌ها: {strip_result.label_count}")
        st.write(f"ابعاد: {strip_result.width_px}×{strip_result.height_px} پیکسل "
                 f"({strip_result.width_mm:.1f}×{strip_result.height_mm:.1f} میلی‌متر در {strip_result.dpi} DPI)")
        st.write(f"فاصله بین لیبل‌ها: {strip_result.gap_mm} میلی‌متر")
        
        if strip_result.warning:
            st.warning(strip_result.warning)
        
        # پیش‌نمایش کوچک برای UI، فایل اصلی برای دانلود
        preview_bytes = create_preview(strip_result.png_bytes, max_dim_px=1200)
        st.image(
            preview_bytes,
            caption=f"پیش‌نمایش تصویر پیوسته {strip_result.label_count} لیبل — "
                    f"{strip_result.width_mm:.1f}×{strip_result.height_mm:.1f} میلی‌متر",
            use_container_width=True,
        )
        
        safe_name = strip_filename.strip() or DEFAULT_STRIP_NAME
        if not safe_name.lower().endswith(".png"):
            safe_name += ".png"
        st.download_button(
            "دانلود تصویر پیوسته (کیفیت اصلی)",
            data=strip_result.png_bytes,
            file_name=safe_name,
            mime="image/png",
            key="download_strip",
        )
    else:
        st.error(f"خطا در ساخت تصویر پیوسته: {strip_result.error}")

document.close()
