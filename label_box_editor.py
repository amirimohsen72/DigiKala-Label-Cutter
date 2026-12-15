"""
label_box_editor.py — پل Python کامپوننت سفارشی ویرایش کادر (فاز ۳)

کامپوننت در پوشهٔ label_box_editor_component قرار دارد و با
st.components.v1.declare_component بارگذاری می‌شود (بدون نیاز به
ساخت فرانت‌اند با npm).

قرارداد داده بین Python و JavaScript:
- Python به کامپوننت: تصویر صفحه (data URL) + کادرها با مختصات نسبی ۰..۱
- کامپوننت به Python: رویدادهای select / boxes / create
مختصات نسبی باعث می‌شوند تغییر اندازهٔ پنجره یا تصویر،
مختصات واقعی PDF را به‌هم نریزد؛ تبدیل نهایی به Point در app.py است.
"""

from __future__ import annotations

import os

import streamlit as st
import streamlit.components.v1 as components

_COMPONENT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "label_box_editor_component")

_label_box_editor = components.declare_component(
    "label_box_editor",
    path=_COMPONENT_DIR,
)


def label_box_editor(
    *,
    image_data_url: str,
    boxes: list[dict],
    selected_id: str,
    page_width: float,
    page_height: float,
    key: str | None = None,
):
    """
    نمایش ویرایشگر کادر و برگرداندن آخرین رویداد کامپوننت.

    خروجی یکی از این‌هاست:
    - {"type": "select", "selectedId": "..."}
    - {"type": "boxes", "boxes": [{"id","x0","y0","x1","y1"}...], "selectedId": "..."}
    - {"type": "create", "x0","y0","x1","y1"}   (مختصات نسبی ۰..۱)
    - None در اولین اجرا
    """
    return _label_box_editor(
        image_data_url=image_data_url,
        boxes=boxes,
        selected_id=selected_id,
        page_width=page_width,
        page_height=page_height,
        key=key,
        default=None,
    )
