import fitz
import sys

# Try OCR on first page with pymupdf
doc = fitz.open('screencapture-nasscom-in-members-listing-2026-08-06-09_57_01.pdf')
page = doc[0]
try:
    tp = page.get_textpage_ocr(dpi=150, language='eng', full=True)
    text = page.get_text(textpage=tp)
    print('OCR length:', len(text))
    print(text[:2500])
except Exception as e:
    print('pymupdf OCR failed:', type(e).__name__, e)

# Try pytesseract
try:
    import pytesseract
    from PIL import Image
    print('tesseract cmd:', pytesseract.pytesseract.tesseract_cmd)
    # Find tesseract
    import shutil
    print('which tesseract:', shutil.which('tesseract'))
except Exception as e:
    print('pytesseract check failed:', e)
