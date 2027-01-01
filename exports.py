"""Atomic exports shared by the desktop and CLI."""

from __future__ import annotations

import os
import tempfile
import unicodedata
from pathlib import Path


def unused_path(path: Path) -> Path:
    candidate = path
    i = 1
    while candidate.exists():
        i += 1
        candidate = path.with_name(f"{path.stem} ({i}){path.suffix}")
    return candidate


def plain(title, pages, bilingual=True, markdown=False):
    result = [("# " if markdown else "") + title]
    for page in pages:
        result.append(("## " if markdown else "") + f"Page {page['page_number']}")
        if page.get("caput_norm"):
            result.append(page["caput_norm"])
        for section in ("pairs", "foot_pairs"):
            if section == "foot_pairs" and page.get(section):
                result.append(("### " if markdown else "") + "Footnotes")
            for original, translated in page.get(section, []):
                if bilingual:
                    result.extend(
                        [
                            "**Original**" if markdown else "Original",
                            original,
                            "**Translation**" if markdown else "Translation",
                        ]
                    )
                result.append(translated)
    return "\n\n".join(result).rstrip() + "\n"


def _docx(path, title, pages, bilingual, rtl):
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Inches, Pt, RGBColor

    doc = Document()
    section = doc.sections[0]
    section.left_margin = section.right_margin = Inches(0.78)
    section.top_margin = section.bottom_margin = Inches(0.8)
    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(11.5)
    normal.paragraph_format.line_spacing = 1.18
    normal.paragraph_format.space_after = Pt(8)
    ink = RGBColor(22, 47, 55)
    green = RGBColor(13, 104, 89)
    normal.font.color.rgb = ink
    for name in ("Title", "Heading 1", "Heading 2"):
        doc.styles[name].font.color.rgb = ink if name == "Title" else green
    doc.add_heading(title, 0)

    def fill(paragraph, text, force_rtl=False, note=False):
        direction = next(
            (d for c in text if (d := unicodedata.bidirectional(c)) in ("R", "AL", "L")), None
        )
        run = paragraph.add_run(text)
        if note:
            run.font.size = Pt(10)
        if force_rtl or direction in ("R", "AL"):
            props = paragraph._p.get_or_add_pPr()
            props.append(OxmlElement("w:bidi"))
            paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT

    for i, page in enumerate(pages):
        h = doc.add_heading(f"Page {page['page_number']}", 1)
        h.paragraph_format.page_break_before = i > 0
        if page.get("caput_norm"):
            doc.add_paragraph(page["caput_norm"])
        for key in ("pairs", "foot_pairs"):
            pairs = page.get(key)
            if not pairs:
                continue
            note = key == "foot_pairs"
            if note:
                doc.add_heading("Footnotes", 2)
            if bilingual:
                table = doc.add_table(rows=1, cols=2)
                hdr = table.rows[0]
                hdr._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
                for cell, label in zip(hdr.cells, ("Original", "Translation")):
                    r = cell.paragraphs[0].add_run(label)
                    r.bold = True
                    r.font.color.rgb = green
                    shade = OxmlElement("w:shd")
                    shade.set(qn("w:fill"), "E4F1EE")
                    cell._tc.get_or_add_tcPr().append(shade)
            for orig, trans in pairs:
                if bilingual:
                    left, right = table.add_row().cells
                    fill(left.paragraphs[0], orig, rtl, note)
                    fill(right.paragraphs[0], trans, note=note)
                else:
                    fill(doc.add_paragraph(), trans, note=note)
    doc.save(path)


def export(path: Path, title: str, pages: list, bilingual=True, rtl=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=".parallel-", suffix=".part", dir=path.parent)
    os.close(fd)
    tmp = Path(name)
    try:
        if path.suffix.lower() == ".docx":
            _docx(tmp, title, pages, bilingual, rtl)
        elif path.suffix.lower() in (".md", ".txt"):
            tmp.write_text(
                plain(title, pages, bilingual, path.suffix.lower() == ".md"), encoding="utf-8"
            )
        else:
            raise ValueError("Choose a Word, Markdown or text file.")
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)
