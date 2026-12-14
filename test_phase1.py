# -*- coding: utf-8 -*-
"""تست فاز ۱: PDF واقعی دیجی‌کالا + فایل خراب/خالی/رمزدار + PDF آزمایشی دوم."""
import os
import pymupdf as fitz
import pdf_reader

SAMPLE = os.path.join("sample_file", "دیجی_کالا lbl.pdf")

print("=== 1) فایل نمونه واقعی دیجی‌کالا ===")
with open(SAMPLE, "rb") as f:
    data = f.read()
doc = pdf_reader.open_pdf(data)
print("page_count =", pdf_reader.get_page_count(doc))
print("sizes_mm =", pdf_reader.get_all_page_sizes_mm(doc))
png = pdf_reader.render_page_to_png(doc.load_page(0), zoom=2.0)
print("png_bytes =", len(png), "| png_header_ok =", png[:8] == b"\x89PNG\r\n\x1a\n")
doc.close()

print("\n=== 2) فایل خراب ===")
try:
    pdf_reader.open_pdf(b"this is not a pdf at all")
    print("FAIL")
except pdf_reader.PdfError as e:
    print("PdfError:", e)

print("\n=== 3) فایل خالی ===")
try:
    pdf_reader.open_pdf(b"")
    print("FAIL")
except pdf_reader.PdfError as e:
    print("PdfError:", e)

print("\n=== 4) فایل رمزدار ===")
tmp = fitz.open(); tmp.new_page(width=595.28, height=841.89)
enc = tmp.tobytes(encryption=fitz.PDF_ENCRYPT_AES_256, owner_pw="o", user_pw="u"); tmp.close()
try:
    pdf_reader.open_pdf(enc); print("FAIL")
except pdf_reader.PdfError as e:
    print("PdfError:", e)

print("\n=== 5) PDF آزمایشی دوم (A5، دو صفحه) ===")
tmp2 = fitz.open(); tmp2.new_page(width=419.53, height=595.28); tmp2.new_page(width=419.53, height=595.28)
doc2 = pdf_reader.open_pdf(tmp2.tobytes()); tmp2.close()
print("page_count =", pdf_reader.get_page_count(doc2))
print("sizes_mm =", pdf_reader.get_all_page_sizes_mm(doc2))
doc2.close()
print("\nALL TESTS DONE")
