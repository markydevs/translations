"""Read embedded text and recognize individual scanned pages on device."""

from __future__ import annotations

import hashlib
import math
import re
from pathlib import Path

import pypdfium2 as pdfium
from PIL import ImageStat

from engine import Checkpoint, key
from resources import LANGUAGES, OCR


def clean(text: str) -> str:
    # PDF engines sometimes return control characters that break Word XML.
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]", " ", text)
    return text.replace("\r\n", "\n").replace("\r", "\n").strip()


def embedded(page) -> str:
    tp = page.get_textpage()
    try:
        raw = tp.get_text_range()
        if not raw or len(raw) != tp.count_chars():
            return clean(tp.get_text_bounded())
        # PDFium emits a single newline both for wrapping and new paragraphs.
        # Reintroduce a break when successive baselines have a large gap.
        start = 0
        previous = None
        out = []
        for line in raw.splitlines(keepends=True):
            if line.strip():
                pos = start + len(line) - len(line.lstrip())
                try:
                    _, bottom, _, top = tp.get_charbox(pos, loose=True)
                    if previous and previous[0] - top > max(
                        5, min(top - bottom, previous[1]) * 1.25
                    ):
                        out.append("\n")
                    previous = (bottom, top - bottom)
                except (IndexError, ValueError, pdfium.PdfiumError):
                    previous = None
            out.append(line)
            start += len(line)
        return clean("".join(out))
    finally:
        tp.close()


def has_text(text: str) -> bool:
    return sum(c.isalpha() for c in text) >= 12 and text.count("\ufffd") < len(text) * 0.03


def page_count(file: Path) -> int:
    with pdfium.PdfDocument(file) as doc:
        return len(doc)


def ocr_text(page, codes: list[str], progress, offline, dpi, psm) -> tuple[str, int]:
    import tesserocr

    for lang in codes:
        if lang not in OCR:
            raise ValueError(f"Unknown OCR pack: {lang}")
        directory = OCR[lang].get(progress, offline).parent
    w, h = page.get_size()
    # Cap memory for wide posters and high-DPI scans.
    scale = min(dpi / 72, math.sqrt(16_000_000 / max(1, w * h)), 8000 / max(w, h, 1))
    bitmap = page.render(scale=scale, grayscale=True)
    try:
        image = bitmap.to_pil().copy()
    finally:
        bitmap.close()
    with tesserocr.PyTessBaseAPI(path=str(directory), lang="+".join(codes), psm=psm) as api:
        api.SetImage(image)
        text, confidence = clean(api.GetUTF8Text()), api.MeanTextConf()
        if not has_text(text) or confidence < 50:
            # Aged paper can fool standard thresholding, especially on wide margins.
            cutoff = ImageStat.Stat(image).median[0] * 0.8
            api.SetPageSegMode(tesserocr.PSM.SINGLE_BLOCK)
            api.SetImage(image.point(lambda pixel: 0 if pixel < cutoff else 255))
            alternate, score = clean(api.GetUTF8Text()), api.MeanTextConf()
            if alternate and (score > confidence or not text):
                text, confidence = alternate, score
    return text, confidence


def read_pages(file: Path, opt, db: Checkpoint, progress, check):
    with file.open("rb") as f:
        name = hashlib.file_digest(f, "sha256").hexdigest()
    codes = opt.ocr_langs or ([LANGUAGES[opt.src][1]] if opt.src != "auto" else [])
    pages = []
    with pdfium.PdfDocument(file) as doc:
        last = opt.last or len(doc)
        if not (1 <= opt.first <= last <= len(doc)):
            raise ValueError(f"Select pages between 1 and {len(doc)}.")
        for number in range(opt.first, last + 1):
            check()
            progress(
                f"Reading page {number} of {len(doc)}", number - opt.first, last - opt.first + 1
            )
            page = doc[number - 1]
            try:
                text = embedded(page)
                alerts = []
                if opt.ocr == "always" or (opt.ocr == "auto" and not has_text(text)):
                    if codes:
                        cache_key = key("ocr-v1", name, number, codes, opt.dpi, opt.psm)
                        if saved := db.read(cache_key):
                            confidence, candidate = saved.split("\n", 1)
                            confidence = int(confidence)
                        else:
                            progress(
                                f"Recognizing page {number}",
                                number - opt.first,
                                last - opt.first + 1,
                            )
                            candidate, confidence = ocr_text(
                                page, codes, progress, opt.offline, opt.dpi, opt.psm
                            )
                            if candidate:
                                db.save(cache_key, f"{confidence}\n{candidate}")
                        if candidate and (
                            opt.ocr == "always" or not text or len(candidate) >= len(text)
                        ):
                            text = candidate
                            if confidence < 65:
                                alerts.append("Low OCR confidence. Check the scan")
                    elif opt.ocr == "always":
                        raise ValueError("Select the source language to read scans.")
                    elif not has_text(text):
                        alerts.append("Very little text. Choose the source language to run OCR")
                if not text:
                    alerts.append("No text found. Check for a blank page or a scan")
                pages.append({"page_number": number, "text": text, "warnings": alerts})
            finally:
                page.close()
    if not any(p["text"] for p in pages):
        raise ValueError("No text found. Check the source language, then choose Always for OCR.")
    if (
        not codes
        and opt.ocr == "auto"
        and not any(has_text(p["text"]) for p in pages)
        and any(not p["text"] for p in pages)
    ):
        raise ValueError("This looks like a scan. Choose the source language to run OCR.")
    return pages
