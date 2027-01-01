#!/usr/bin/env python3
"""CLI and shared PDF translation pipeline. No service or API key."""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

from engine import Checkpoint, LocalTranslator, glossary, review, segments
from exports import export, unused_path
from pdf_reader import read_pages
from resources import LANGUAGES, MODELS, Progress, quiet


@dataclass
class Options:
    src: str = "auto"
    tgt: str = "en"
    model: str = "reader"
    offline: bool = False
    first: int = 1
    last: int | None = None
    resume_from: int = 1
    ocr: str = "auto"
    ocr_langs: list[str] = field(default_factory=list)
    dpi: int = 260
    psm: int = 3
    terms: dict[str, str] = field(default_factory=dict)
    preserve: list[str] = field(default_factory=list)
    body_size: int = 1100
    note_size: int = 750
    apparatus: str = "keep"
    footnotes: bool = True
    zone: float = 0.34
    min_lines: int = 4
    density: float = 0.72
    include_p: bool = False
    skip_front: bool = False
    headers: list[str] = field(default_factory=list)
    normalize_caput: bool = False
    stitch: bool = False


LIGS = str.maketrans({"ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl", "ﬅ": "ft", "ﬆ": "st"})
APP = re.compile(
    r"^\s*(?:[—–\-*·•;:,]+\s*)?(?:P\.\s*Gr\.?|PG|PL|CSCO|CSEL|PO|BHG|BHL|CPG|Ibid\.?|Id\.|Cf\.|Cfr\.)(?=\s|,|$)",
    re.I,
)
NOTE = re.compile(r"^\s*(?:\(\d{1,3}\)|\d{1,3}[.)]|[a-z]\)|[†‡]+)\s+", re.I)
ENDINGS = ".!?…»”)]؟։。！？።܀܁܂"
_CAPUT_RE = re.compile(r"^\s*CAPUT\s+([A-Z\s\-]+)\s*$")
LATIN_ORD = {
    "PRIMUM": 1,
    "SECUNDUM": 2,
    "TERTIUM": 3,
    "QUARTUM": 4,
    "QUINTUM": 5,
    "SEXTUM": 6,
    "SEPTIMUM": 7,
    "OCTAVUM": 8,
    "NONUM": 9,
    "DECIMUM": 10,
    "UNDECIMUM": 11,
    "DUODECIMUM": 12,
    "TERTIUM DECIMUM": 13,
    "QUARTUM DECIMUM": 14,
    "QUINTUM DECIMUM": 15,
    "SEX-DECIMUM": 16,
    "SEPTIMUM DECIMUM": 17,
    "DUODEVICESIMUM": 18,
    "UNDEVICESIMUM": 19,
    "VICESIMUM": 20,
    "VICESIMUM PRIMUM": 21,
    "VICESIMUM ALTERUM": 22,
    "VICESIMUM TERTIUM": 23,
    "VICESIMUM QUARTUM": 24,
    "VICESIMUM QUINTUM": 25,
    "VICESIMUM SEXTUM": 26,
    "VICESIMUM SEPTIMUM": 27,
    "VICESIMUM OCTAVUM": 28,
    "VICESIMUM NONUM": 29,
    "TRICESIMUM": 30,
}


def _maybe_normalize_caput(line: str, normalize: bool) -> str | None:
    if not normalize:
        return None
    m = _CAPUT_RE.match(line.upper())
    if not m:
        return None
    key = " ".join(m.group(1).split())
    n = LATIN_ORD.get(key)
    return f"CHAPTER {n}" if n is not None else None


SCRIPT = {
    "greek": "\u0370-\u03ff\u1f00-\u1fff",
    "hebrew": "\u0590-\u05ff",
    "coptic": "\u2c80-\u2cff\u03e2-\u03ef",
    "syriac": "\u0700-\u074f",
    "armenian": "\u0530-\u058f",
    "arabic": "\u0600-\u06ff",
}


def is_note(line: str, options: Options) -> bool:
    return bool(
        NOTE.match(line)
        or APP.match(line)
        or (options.include_p and re.match(r"^\s*\*?\s*p\.\s*\d", line))
    )


def prepare(pages: list, opt: Options) -> list:
    """Preserve physical page indices, paragraph breaks and note-only pages."""
    result = []
    hints = {h.strip().casefold() for h in opt.headers}
    for page in pages:
        text = page["text"].translate(LIGS).replace("\u00ad", "")
        text = re.sub(r"(?<=\w)-[ \t]*\n[ \t]*(?=[^\W\d_])", "", text)
        lines = [
            s.strip()
            for s in text.splitlines()
            if s.strip().casefold() not in hints or not s.strip()
        ]
        if (
            opt.skip_front
            and not result
            and text.isupper()
            and re.search(r"\b(CORPUS|IMPRIMERIE|LOUVAIN|SCRIPTORUM)\b", text)
        ):
            continue
        boundary = len(lines)
        if opt.footnotes:
            indices = [i for i, s in enumerate(lines) if s]
            window = indices[int(len(indices) * (1 - opt.zone)) :]
            starts = [i for i in window if is_note(lines[i], opt)]
            if len(starts) >= opt.min_lines and len(starts) >= len(window) * opt.density:
                boundary = starts[0]
        body, notes = [], []
        for i, line in enumerate(lines):
            app = APP.match(line)
            if app and opt.apparatus == "drop":
                continue
            if i >= boundary or (app and opt.apparatus == "footnotes"):
                if notes and is_note(line, opt):
                    notes.append("")
                notes.append(line)
            else:
                body.append(line)
        norm = _maybe_normalize_caput(body[0], True) if body and opt.normalize_caput else None
        result.append(
            dict(
                page_number=page["page_number"],
                body="\n".join(body).strip(),
                notes="\n".join(notes).strip(),
                caput_norm=norm,
                warnings=list(page["warnings"]),
            )
        )
    if opt.stitch:
        # Only transfer text after verifying the actual following page can receive it.
        for prev, nxt in zip(result, result[1:]):
            a, b = prev["body"], nxt["body"]
            if not a or not b or a[-1] in ENDINGS or is_note(b, opt) or b.splitlines()[0].isupper():
                continue
            hyphen = re.search(r"[^\W\d_]{2,}-$", a)
            tail = hyphen or re.search(
                rf"(?:^|(?<=[{re.escape(ENDINGS)}\n]))[^{re.escape(ENDINGS)}\n]{{10,180}}$", a
            )
            if tail:
                prefix = tail.group().strip()
                prev["body"] = a[: tail.start()].rstrip()
                nxt["body"] = (prefix[:-1] if hyphen else prefix + " ") + b
    if not any(p["body"] or p["notes"] for p in result):
        raise ValueError(
            "No translatable content after cleanup. Check the page range and OCR settings."
        )
    return result


def translate_segment(text, translator, db, opt, cached_only):
    # Protected runs never enter the model, so cannot be lost or hallucinated.
    if not opt.preserve:
        return translator.translate(text, opt.src, opt.tgt, opt.terms, db, cached_only)
    chars = "".join(SCRIPT[s] for s in opt.preserve)
    pieces = re.split(rf"([{chars}]+(?:[ \t]+[{chars}]+)*)", text)
    for i in range(0, len(pieces), 2):
        span = pieces[i].strip()
        if span:
            pieces[i] = pieces[i].replace(
                span, translator.translate(span, opt.src, opt.tgt, opt.terms, db, cached_only), 1
            )
    return "".join(pieces)


def run(
    file: Path,
    opt: Options,
    workdir: Path,
    report: Progress = quiet,
    check=lambda: None,
    on_page=lambda p: None,
    translator=None,
) -> list:
    if opt.src == opt.tgt:
        raise ValueError("Choose a different target language.")
    if (
        opt.first < 1
        or opt.resume_from < 1
        or min(opt.body_size, opt.note_size, opt.dpi, opt.min_lines) < 1
    ):
        raise ValueError(
            "Page numbers, chunk sizes, OCR resolution and note counts must be positive."
        )
    if not (0 <= opt.zone <= 1 and 0 <= opt.density <= 1):
        raise ValueError("Note thresholds must be between 0 and 1.")
    if set(opt.preserve) - SCRIPT.keys():
        raise ValueError("Unknown protected script. Choose from " + ", ".join(SCRIPT))
    db = Checkpoint(workdir / ".scholarly")
    own = translator is None
    engine = translator or LocalTranslator(opt.model, opt.offline, report, check)
    try:
        pages = prepare(read_pages(file, opt, db, report, check), opt)
        if opt.resume_from > pages[-1]["page_number"] + 1:
            raise ValueError("The resume page is beyond the document.")
        tasks = [
            (p, segments(p["body"], opt.body_size), segments(p["notes"], opt.note_size))
            for p in pages
        ]
        total = sum(len(body) + len(notes) for _, body, notes in tasks)
        done, output = 0, []
        for page, body, notes in tasks:
            check()
            n = page["page_number"]
            record = {k: page[k] for k in ("page_number", "warnings", "caput_norm")}
            for label, chunks in (("pairs", body), ("foot_pairs", notes)):
                record[label] = []
                for chunk in chunks:
                    check()
                    report(f"Translating page {n} · passage {done + 1} of {total}", done, total)
                    translated = translate_segment(chunk, engine, db, opt, n < opt.resume_from)
                    record[label].append((chunk, translated))
                    record["warnings"].extend(
                        review(chunk, translated, opt.src, opt.tgt, opt.terms)
                    )
                    done += 1
            record["warnings"] = list(dict.fromkeys(record["warnings"]))
            output.append(record)
            on_page(record)
        report("Translation ready", total, total)
        return output
    finally:
        db.close()
        if own:
            engine.close()


def parser():
    ap = argparse.ArgumentParser(description="Parallel • translate PDFs entirely on this computer.")
    ap.add_argument("input", type=Path, help="PDF or directory")
    ap.add_argument("--out-dir", type=Path, default=Path("out"))
    ap.add_argument("--src", choices=["auto", *LANGUAGES], default="auto")
    ap.add_argument("--tgt", choices=LANGUAGES, default="en")
    ap.add_argument("--model", choices=MODELS, default="reader")
    ap.add_argument("--offline", action="store_true", help="Never download missing files")
    ap.add_argument("--glossary", type=Path, help="UTF-8 file with term = translation per line")
    ap.add_argument("--format", choices=["docx", "md", "txt"], default="docx")
    ap.add_argument("--translation-only", action="store_true")
    ap.add_argument("--rtl-original", action="store_true")
    ap.add_argument("--title")
    ap.add_argument("--first-page", type=int, default=1)
    ap.add_argument("--last-page", type=int)
    ap.add_argument("--resume-from", type=int, default=1)
    ap.add_argument(
        "--autosave-every",
        type=int,
        default=1,
        help="Refresh a partial export every N pages. Chunks always autosave.",
    )
    ap.add_argument("--ocr", choices=("auto", "always", "never"), default="auto")
    ap.add_argument("--skip-ocr", "--no-smart-ocr", dest="ocr", action="store_const", const="never")
    ap.add_argument("--force-ocr-all", dest="ocr", action="store_const", const="always")
    ap.add_argument("--no-skip-ocr", "--smart-ocr", dest="ocr", action="store_const", const="auto")
    ap.add_argument("--ocr-langs", default="", help="Tesseract codes such as ara,eng")
    ap.add_argument("--ocr-psm", type=int, default=3, choices=range(3, 14))
    ap.add_argument("--ocr-oversample", type=int, default=260)
    ap.add_argument(
        "--preserve-scripts",
        default="",
        help="Leave selected scripts untranslated, e.g. greek,syriac",
    )
    ap.add_argument("--apparatus", choices=["keep", "drop", "footnotes"], default="keep")
    ap.add_argument("--footnote-split", choices=["strict", "none"], default="strict")
    ap.add_argument("--footnote-threshold", type=float, default=0.34)
    ap.add_argument("--footnote-min-lines", type=int, default=4)
    ap.add_argument("--footnote-density", type=float, default=0.72)
    ap.add_argument("--note-include-p-cue", action="store_true")
    ap.add_argument("--extra-header-hints", default="")
    ap.add_argument("--normalize-caput", action="store_true")
    ap.add_argument("--skip-front-matter", action="store_true")
    ap.add_argument("--stitch-pages", action=argparse.BooleanOptionalAction, default=False)
    ap.add_argument("--max-body-chars", type=int, default=1100)
    ap.add_argument("--max-footnote-chars", type=int, default=750)
    ap.add_argument("--verbose", action="store_true")
    return ap


def main():
    ap = parser()
    a = ap.parse_args()
    inputs = sorted(
        f
        for f in (a.input.iterdir() if a.input.is_dir() else [a.input])
        if f.suffix.lower() == ".pdf" and f.is_file()
    )
    if not inputs:
        ap.error("No PDFs found.")

    def csv(s):
        return [w.lower().strip() for w in s.split(",") if w.strip()]

    try:
        terms = glossary(a.glossary.read_text(encoding="utf-8-sig")) if a.glossary else {}
    except (ValueError, OSError) as e:
        ap.error(str(e))
    opt = Options(
        src=a.src,
        tgt=a.tgt,
        model=a.model,
        offline=a.offline,
        first=a.first_page,
        last=a.last_page,
        resume_from=a.resume_from,
        ocr=a.ocr,
        ocr_langs=csv(a.ocr_langs),
        psm=a.ocr_psm,
        dpi=a.ocr_oversample,
        terms=terms,
        preserve=csv(a.preserve_scripts),
        body_size=a.max_body_chars,
        note_size=a.max_footnote_chars,
        apparatus=a.apparatus,
        footnotes=a.footnote_split == "strict",
        zone=a.footnote_threshold,
        min_lines=a.footnote_min_lines,
        density=a.footnote_density,
        include_p=a.note_include_p_cue,
        skip_front=a.skip_front_matter,
        headers=csv(a.extra_header_hints),
        normalize_caput=a.normalize_caput,
        stitch=a.stitch_pages,
    )
    failed = False

    def report(msg, n, total):
        if a.verbose and (not total or total < 100000 or n == total or n % (32 * 1024 * 1024) == 0):
            print(msg, f"{n / total:.0%}" if total else "", flush=True)

    engine = LocalTranslator(a.model, a.offline, report)
    try:
        for f in inputs:
            try:
                target = unused_path(a.out_dir / f"{f.stem}_translated.{a.format}")
                partial = unused_path(target.with_suffix(".partial." + a.format))
                output = []

                def save_page(p, output=output, f=f, partial=partial):
                    output.append(p)
                    for issue in p["warnings"]:
                        print(f"Page {p['page_number']}: {issue}", file=sys.stderr)
                    if a.autosave_every > 0 and len(output) % a.autosave_every == 0:
                        export(
                            partial,
                            a.title or f.stem,
                            output,
                            not a.translation_only,
                            a.rtl_original,
                        )

                run(f, opt, a.out_dir, report=report, on_page=save_page, translator=engine)
                export(target, a.title or f.stem, output, not a.translation_only, a.rtl_original)
                partial.unlink(missing_ok=True)
                print(f"{f.name} → {target}")
            except Exception as e:
                failed = True
                print(f"{f.name}: {e}", file=sys.stderr)
    finally:
        engine.close()
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
