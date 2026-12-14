"""
app.py — رابط کاربری برنامه Smart Label Cutter (فاز ۱)

فاز ۱ فقط شامل این موارد است:
- انتخاب و بارگذاری فایل PDF لیبل‌های دیجی‌کالا
- نمایش تعداد کل صفحات
- نمایش ابعاد هر صفحه بر حسب میلی‌متر
- انتخاب صفحه و نمایش آن به‌صورت تصویر
- پیام خطای فارسی برای فایل خراب / نامعتبر / رمزدار

تشخیص لیبل، برش و خروجی تک‌ستونه در فازهای بعدی اضافه می‌شود.
"""

import streamlit as st

from pdf_reader import PdfError, get_all_page_sizes_mm, get_page_count, open_pdf, page_size_mm
from label_detector import detect_labels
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
    "فاز ۲: تشخیص خودکار محدودهٔ لیبل‌های PDF و نمایش پیش‌نمایش کادردار. "
    "برش و خروجی در فازهای بعدی اضافه می‌شود."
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
labels = detect_labels(document)
labels_by_page: dict[int, list] = {}
for label in labels:
    labels_by_page.setdefault(label.page_index, []).append(label)
uncertain_labels = [label for label in labels if not label.confident]

st.success(f"فایل «{uploaded_file.name}» با موفقیت خوانده شد.")

# ---------------------------------------------------------------------------
# اطلاعات کلی فایل: نام، تعداد صفحات و ابعاد همه صفحات
# ---------------------------------------------------------------------------
col1, col2, col3 = st.columns(3)
with col1:
    st.metric(label="تعداد کل صفحات", value=f"{page_count} صفحه")
with col2:
    st.metric(label="تعداد کل لیبل‌های شناسایی‌شده", value=f"{len(labels)} لیبل")
with col3:
    st.metric(label="تشخیص‌های نامطمئن", value=f"{len(uncertain_labels)} مورد")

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
width_mm, height_mm = page_size_mm(page)

st.write(
    f"صفحه {selected_page_number}: عرض {width_mm} میلی‌متر × ارتفاع {height_mm} میلی‌متر"
)

page_labels = labels_by_page.get(page_index, [])
st.write(f"تعداد لیبل‌های شناسایی‌شده در این صفحه: {len(page_labels)} لیبل")

if page_labels:
    preview_png = render_page_with_boxes(page, page_labels, zoom=2.0)
    st.image(
        preview_png,
        caption=(
            f"پیش‌نمایش تشخیص — صفحه {selected_page_number} از {page_count}؛ "
            "کادر قرمز = مطمئن، کادر نارنجی خط‌چین = نامطمئن"
        ),
        use_container_width=True,
    )
else:
    st.warning("در این صفحه هیچ لیبلی شناسایی نشد.")

st.subheader("گزارش محدوده‌های تشخیص‌داده‌شده")
if labels:
    st.table(
        [
            {
                "شماره کل": label.global_index,
                "صفحه": label.page_number,
                "شماره در صفحه": label.index_in_page,
                "عرض (میلی‌متر)": label.width_mm,
                "ارتفاع (میلی‌متر)": label.height_mm,
                "وضعیت": "مطمئن" if label.confident else "نامطمئن",
                "علت اطمینان کم": "؛ ".join(label.reasons),
            }
            for label in labels
        ]
    )
else:
    st.info("در کل فایل هیچ محدودهٔ لیبلی شناسایی نشد.")

if uncertain_labels:
    st.warning(
        f"{len(uncertain_labels)} تشخیص نامطمئن وجود دارد؛ "
        "این موارد با کادر نارنجی خط‌چین مشخص شده‌اند و نباید بدون بررسی قطعی فرض شوند."
    )

document.close()
