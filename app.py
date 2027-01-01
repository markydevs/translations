"""Parallel: accessible local PDF translation and side-by-side review."""

from __future__ import annotations

import json
import sys
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import (
    QColor,
    QDesktopServices,
    QFont,
    QKeySequence,
    QPalette,
    QShortcut,
)
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
)

from exports import export, unused_path
from interface import Dropdown, Preferences, TextBlock, button, icon, label, languages
from pdf_reader import page_count
from resources import LANGUAGES, MODELS, Cancelled, model_dir
from translation import Options, run

BASE = Path(__file__).resolve().parent
EXAMPLE = BASE / "examples" / "Museum-visit.pdf"


class Worker(QThread):
    progress = Signal(str, int, int)
    page = Signal(object)
    result = Signal(object, str)

    def __init__(self, file, options):
        super().__init__()
        self.file = file
        self.options = options

    def check(self):
        if self.isInterruptionRequested():
            raise Cancelled()

    def report(self, text, n, total):
        self.check()
        # Qt's signal type is signed 32-bit. Report MiB for large files.
        if total >= 1_000_000:
            ratio = round(100 * n / total)
            message = f"{text.split(' ')[0]}  ·  {n / 1e6:,.0f} of {total / 1e6:,.0f} MB"
            self.progress.emit(message, ratio, 100)
        else:
            self.progress.emit(text, n, total)

    def run(self):
        try:
            pages = run(
                self.file, self.options, model_dir(), self.report, self.check, self.page.emit
            )
            self.result.emit(pages, "")
        except Cancelled:
            self.result.emit(None, "Stopped. Run again to resume completed passages.")
        except Exception as e:
            self.result.emit(None, str(e) or "Could not translate this PDF.")


def row(gap=10):
    layout = QHBoxLayout()
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(gap)
    return layout


def area(role="", pad=0, gap=12):
    frame = QFrame()
    frame.setObjectName(role)
    box = QVBoxLayout(frame)
    box.setContentsMargins(pad, pad, pad, pad)
    box.setSpacing(gap)
    return frame, box


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Parallel  ·  PDF Translator")
        self.setWindowIcon(icon("logo", size=64))
        self.setMinimumSize(800, 595)
        self.resize(1152, 764)
        self.setAcceptDrops(True)
        self.file = None
        self.count = 1
        self.pages = []
        self.index = 0
        self.dirty = False
        self.worker = None
        self.options = Options()
        self.output_options = Options()
        self.sample = False
        self.last_export = None

        root, v = area("base", 0, 0)
        self.setCentralWidget(root)
        bar, top = area("bar")
        h = row(12)
        h.setContentsMargins(24, 0, 24, 0)
        logo = label("")
        logo.setPixmap(icon("logo", size=34).pixmap(34, 34))
        h.addWidget(logo)
        h.addWidget(label("Parallel", "brand"))
        h.addSpacing(5)
        h.addWidget(label("PDF Translator", "barLabel"))
        h.addStretch()
        self.example = button("Try example", self.open_example, kind="link")
        self.open_button = button("Open PDF", self.choose, "open")
        self.save = button("Export", self.save_as, "save", "primary")
        h.addWidget(self.example)
        h.addWidget(self.open_button)
        h.addWidget(self.save)
        top.addLayout(h)
        bar.setFixedHeight(76)
        v.addWidget(bar)
        body = row(0)
        v.addLayout(body, 1)

        scroll = QScrollArea()
        scroll.setObjectName("sideScroll")
        scroll.setWidgetResizable(True)
        scroll.setFixedWidth(286)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        side, left = area("side", 21, 9)
        scroll.setWidget(side)
        body.addWidget(scroll)
        left.addWidget(label("DOCUMENT", "section"))
        self.doc_label = label("Choose a PDF", "sub")
        self.doc_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        left.addWidget(self.doc_label)
        self.fileinfo = label("No document selected", "hint", True)
        left.addWidget(self.fileinfo)
        left.addSpacing(5)
        self.src = languages(True)
        self.tgt = languages()
        self.src.setCurrentIndex(0)
        self.swap = button("", self.swap_languages, "swap", "plain", "Swap languages")
        line = row()
        line.addWidget(label("Translate from", "field"))
        line.addStretch()
        line.addWidget(self.swap)
        left.addLayout(line)
        left.addWidget(self.src)
        left.addWidget(label("Translate to", "field"))
        left.addWidget(self.tgt)
        left.addSpacing(7)
        left.addWidget(label("Local model", "field"))
        self.model = Dropdown()
        self.model.setAccessibleName("Local model")
        self.model.addItem("Standard   ·   Qwen 2B", "reader")
        self.model.addItem("Large   ·   Qwen 4B", "scholar")
        left.addWidget(self.model)
        self.info = label("", "hint", True)
        left.addWidget(self.info)
        left.addSpacing(4)
        self.settings = button("Translation settings", self.configure, "settings")
        left.addWidget(self.settings)
        self.bilingual = QCheckBox("Include original in export")
        self.bilingual.setChecked(True)
        left.addWidget(self.bilingual)
        left.addStretch()
        self.go = button("Translate PDF", self.translate, "translate", "primary")
        self.go.setMinimumHeight(44)
        left.addWidget(self.go)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(6)
        self.progress.hide()
        left.addWidget(self.progress)
        self.cancel = button("Stop translation", self.stop)
        self.cancel.hide()
        left.addWidget(self.cancel)

        main, content = area("canvas", 24, 16)
        body.addWidget(main, 1)
        actions = row(8)
        self.head = label("Workspace", "heading")
        actions.addWidget(self.head)
        actions.addStretch()
        self.back = button(
            "", lambda: self.show_page(self.index - 1), "prev", "plain", "Previous page"
        )
        self.select = Dropdown()
        self.select.setAccessibleName("Page")
        self.select.setMinimumWidth(106)
        self.select.activated.connect(self.show_page)
        self.forward = button(
            "", lambda: self.show_page(self.index + 1), "next", "plain", "Next page"
        )
        self.copy = button("Copy text", self.copy_page, "copy")
        for item in (self.back, self.select, self.forward, self.copy):
            actions.addWidget(item)
        content.addLayout(actions)

        self.alert = label("", "alert", True)
        self.alert.hide()
        content.addWidget(self.alert)
        self.views = QStackedWidget()
        content.addWidget(self.views, 1)
        first, empty = area("drop", 26, 13)
        self.views.addWidget(first)
        empty.addStretch()
        mark = label("")
        mark.setPixmap(icon("translate", "#14735f", 52).pixmap(52, 52))
        empty.addWidget(mark, 0, Qt.AlignHCenter)
        self.welcome = label("Translate a PDF on your computer", "welcome", True)
        self.welcome.setAlignment(Qt.AlignCenter)
        empty.addWidget(self.welcome)
        self.help = label(
            "Drop a file here or choose one to get started.\nFor scanned pages, select the source language.",
            "intro",
            True,
        )
        self.help.setAlignment(Qt.AlignCenter)
        empty.addWidget(self.help)
        empty.addSpacing(8)
        self.pick = button("Choose PDF", self.choose, "open", "primary")
        self.try_button = button("Explore a translated example", self.open_example, kind="link")
        empty.addWidget(self.pick, 0, Qt.AlignHCenter)
        empty.addWidget(self.try_button, 0, Qt.AlignHCenter)
        empty.addStretch()
        self.paper, document = area("paper", 0, 0)
        self.views.addWidget(self.paper)
        header = row(28)
        header.setContentsMargins(25, 19, 25, 17)
        self.source_heading = label("Original", "column")
        self.target_heading = label("Translation", "column")
        header.addWidget(self.source_heading, 1)
        header.addWidget(self.target_heading, 1)
        document.addLayout(header)
        self.content = QScrollArea()
        self.content.setWidgetResizable(True)
        self.content.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        document.addWidget(self.content, 1)
        self.tip = label(
            "Your document stays on this device. No account or API key required.", "hint", True
        )
        content.addWidget(self.tip)

        foot, bottom = area("foot", 0, 0)
        summary = row(9)
        summary.setContentsMargins(22, 6, 22, 6)
        lock = label("")
        lock.setPixmap(icon("lock", "#176854", 16).pixmap(16, 16))
        summary.addWidget(lock)
        summary.addWidget(label("On this device", "green"))
        summary.addSpacing(14)
        self.status = label("Ready", "hint")
        self.status.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        summary.addWidget(self.status, 1)
        self.open_export = button("Show in folder", self.reveal, kind="link")
        self.open_export.hide()
        self.storage = button("Local files", self.show_storage, kind="link")
        summary.addWidget(self.open_export)
        summary.addWidget(self.storage)
        bottom.addLayout(summary)
        v.addWidget(foot)

        for box in (self.model, self.src, self.tgt):
            box.currentIndexChanged.connect(self.update_info)
        for key, fn in [(QKeySequence.Open, self.choose), (QKeySequence.Save, self.save_as)]:
            QShortcut(key, self, activated=fn)
        self.update_info()

    def update_info(self, *_):
        asset = MODELS[self.model.currentData()]
        if asset.installed():
            msg = "Downloaded  ·  Works offline"
        else:
            msg = f"{asset.size / 1e9:.2f} GB download on first use"
        if self.src.currentData() == "auto" and self.file and not self.pages:
            msg += "\nSelect a language for scans."
        self.info.setText(msg)
        self.swap.setEnabled(self.src.currentData() != "auto")
        self.go.setEnabled(bool(self.file) and not self.worker)
        self.save.setEnabled(bool(self.pages) and not self.worker)
        self.copy.setEnabled(bool(self.pages))
        for a in (self.select, self.back, self.forward, self.copy):
            a.setVisible(bool(self.pages))
        self.head.setText(
            "Example translation" if self.sample else ("Translation" if self.pages else "Workspace")
        )
        self.example.setVisible(bool(self.file) and not self.sample)
        self.go.setText("Translate again" if self.pages else "Translate PDF")
        if self.file:
            self.doc_label.setText(
                self.doc_label.fontMetrics().elidedText(self.file.name, Qt.ElideMiddle, 226)
            )
            self.doc_label.setToolTip(str(self.file))
            last = self.options.last or self.count
            desc = f"{self.count} page" + ("s" if self.count != 1 else "")
            if self.options.first != 1 or last != self.count:
                desc += f"  ·  Selected {self.options.first}–{last}"
            self.fileinfo.setText(desc)
        if self.pages:
            self.tip.setText(
                "Edit the translation on the right, then export to Word, Markdown or text."
            )
        if self.worker:
            self.swap.setEnabled(False)
        else:
            if self.options.terms:
                self.settings.setText(f"Settings  ·  {len(self.options.terms)} terms")
            else:
                self.settings.setText("Translation settings")

    def show_storage(self):
        path = model_dir()
        path.mkdir(parents=True, exist_ok=True)
        QMessageBox.information(
            self,
            "Local files",
            "This folder holds model downloads, OCR language packs and a .scholarly folder with local translations and recognized text. Quit Parallel before removing cached files. Your exported documents are separate.\n\n"
            + str(path),
        )
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def swap_languages(self):
        src, tgt = self.src.currentData(), self.tgt.currentData()
        if src != "auto":
            self.src.setCurrentIndex(self.src.findData(tgt))
            self.tgt.setCurrentIndex(self.tgt.findData(src))

    def configure(self):
        dialog = Preferences(self, self.options, self.count)
        if dialog.exec():
            self.options = replace(self.options, **dialog.values)
            if not self.file:
                self.options.last = None
            self.update_info()

    def discard(self):
        return (
            not self.dirty
            or QMessageBox.question(
                self,
                "Unsaved edits",
                "Discard changes to this translation?",
                QMessageBox.Discard | QMessageBox.Cancel,
                QMessageBox.Cancel,
            )
            == QMessageBox.Discard
        )

    def choose(self):
        if self.worker:
            return
        name, _ = QFileDialog.getOpenFileName(
            self, "Choose a document", "", "PDF files (*.pdf *.PDF)"
        )
        if name:
            self.open_file(Path(name))

    def dragEnterEvent(self, e):
        urls = e.mimeData().urls()
        if (
            not self.worker
            and len(urls) == 1
            and urls[0].isLocalFile()
            and urls[0].toLocalFile().lower().endswith(".pdf")
        ):
            e.acceptProposedAction()

    def dropEvent(self, e):
        self.open_file(Path(e.mimeData().urls()[0].toLocalFile()))

    def open_file(self, path):
        if self.worker or not self.discard():
            return False
        try:
            n = page_count(path)
            if not n:
                raise ValueError("The PDF has no pages.")
        except Exception as e:
            QMessageBox.warning(
                self,
                "Unable to read PDF",
                "Check that this PDF opens without a password.\n\n" + str(e),
            )
            return False
        if self.sample:
            self.src.setCurrentIndex(0)
        self.file, self.count = path, n
        self.options = replace(self.options, first=1, last=None)
        self.sample = self.dirty = False
        self.pages = []
        self.views.setCurrentIndex(0)
        self.welcome.setText("Ready to translate")
        self.help.setText(
            "Choose the languages on the left, then select Translate PDF.\nUse Translation settings to limit the page range."
        )
        self.pick.hide()
        self.try_button.hide()
        self.alert.hide()
        self.open_export.hide()
        self.tip.setText(
            "Only model and OCR downloads use the internet. Your PDF stays on this device."
        )
        self.status.setText("PDF loaded")
        self.update_info()
        return True

    def open_example(self):
        if not self.open_file(EXAMPLE):
            return
        self.sample = True
        self.src.setCurrentIndex(self.src.findData("es"))
        self.tgt.setCurrentIndex(self.tgt.findData("en"))
        self.output_options = Options(src="es", tgt="en")
        data = json.loads((BASE / "examples" / "translation.json").read_text(encoding="utf-8"))
        self.set_pages([dict(page_number=1, pairs=data, foot_pairs=[], warnings=[])])
        self.status.setText("Saved example  ·  No model download needed")
        self.select.setFocus()

    def set_pages(self, pages):
        self.pages = pages
        self.select.clear()
        for p in pages:
            self.select.addItem(f"Page {p['page_number']}" + ("  •" if p["warnings"] else ""))
        self.show_page(0)
        self.update_info()

    def show_page(self, index):
        if not 0 <= index < len(self.pages):
            return
        self.index = index
        p = self.pages[index]
        self.select.setCurrentIndex(index)
        self.back.setEnabled(index > 0)
        self.forward.setEnabled(index + 1 < len(self.pages))
        self.alert.setText("Review   ·   " + "   ·   ".join(p["warnings"]))
        self.alert.setVisible(bool(p["warnings"]))
        src, tgt = self.output_options.src, self.output_options.tgt
        self.source_heading.setText(
            (LANGUAGES[src][0] if src != "auto" else "Source") + "    /    Original"
        )
        self.target_heading.setText(LANGUAGES[tgt][0] + "    /    Translation")
        view, v = area("page", 0, 0)
        for key in ("pairs", "foot_pairs"):
            if key == "foot_pairs" and p[key]:
                v.addWidget(label("Footnotes", "notes"))
            for i, (source, target) in enumerate(p[key]):
                line = QFrame()
                line.setObjectName("line")
                pair = QHBoxLayout(line)
                pair.setContentsMargins(19, 11, 19, 11)
                pair.setSpacing(30)
                title = i == 0 and len(source) < 55 and key == "pairs" and len(p[key]) > 1
                a = TextBlock(source, False, title)
                b = TextBlock(target, True, title)
                b.setReadOnly(bool(self.worker))
                b.textChanged.connect(
                    lambda field=b, ix=i, section=key, page=p: self.edit(page, section, ix, field)
                )
                pair.addWidget(a, 1, Qt.AlignTop)
                pair.addWidget(b, 1, Qt.AlignTop)
                v.addWidget(line)
        v.addStretch()
        self.content.setWidget(view)
        self.views.setCurrentIndex(1)

    def edit(self, page, section, i, field):
        page[section][i] = (page[section][i][0], field.toPlainText())
        self.dirty = True
        self.status.setText("Unsaved edits  ·  Export to keep your changes")

    def copy_page(self):
        if self.pages:
            p = self.pages[self.index]
            QApplication.clipboard().setText(
                "\n\n".join(b for _, b in p["pairs"] + p["foot_pairs"])
            )
            self.status.setText("Translation copied for this page")

    def busy(self, value):
        for item in (
            self.settings,
            self.src,
            self.tgt,
            self.model,
            self.swap,
            self.example,
            self.open_button,
            self.save,
            self.pick,
            self.try_button,
            self.go,
        ):
            item.setEnabled(not value)
        self.cancel.setVisible(value)
        self.progress.setVisible(value)
        self.cancel.setEnabled(True)
        self.go.setVisible(not value)
        if not value:
            self.update_info()

    def translate(self):
        if not self.file or self.worker:
            return
        opt = replace(
            self.options,
            model=self.model.currentData(),
            src=self.src.currentData(),
            tgt=self.tgt.currentData(),
        )
        if opt.src == opt.tgt:
            QMessageBox.information(self, "Choose languages", "Choose a different target language.")
            return
        asset = MODELS[opt.model]
        if not asset.installed() and not opt.offline:
            msg = (
                f"Download {asset.size / 1e9:.2f} GB from Hugging Face for local translation?\n\n"
                "The model is saved for future use. Scans may also need a small language pack from Tesseract on GitHub. Your document stays on this computer."
            )
            if (
                QMessageBox.question(
                    self, "Download model", msg, QMessageBox.Yes | QMessageBox.Cancel
                )
                != QMessageBox.Yes
            ):
                return
        if not self.discard():
            return
        self.output_options = opt
        self.sample = self.dirty = False
        self.pages = []
        self.open_export.hide()
        self.alert.hide()
        self.welcome.setText("Translating on this device")
        self.help.setText("You can stop and resume later. Completed passages are saved locally.")
        self.views.setCurrentIndex(0)
        self.tip.setText(
            "Keep this window open. Finished pages will appear as they are translated."
        )
        self.worker = Worker(self.file, opt)
        self.update_info()
        self.busy(True)
        self.worker.progress.connect(self.show_progress)
        self.worker.page.connect(self.partial)
        self.worker.result.connect(self.complete)
        self.worker.start()

    def partial(self, p):
        self.pages.append(p)
        self.select.addItem(f"Page {p['page_number']}")
        if len(self.pages) == 1:
            self.update_info()
            self.swap.setEnabled(False)
            self.show_page(0)

    def show_progress(self, message, n, total):
        self.status.setText(message)
        self.status.setToolTip(message)
        self.progress.setRange(0, total)
        self.progress.setValue(n)

    def stop(self):
        if self.worker:
            self.cancel.setEnabled(False)
            self.status.setText("Stopping…")
            self.worker.requestInterruption()

    def complete(self, pages, error):
        self.worker.wait()
        self.worker.deleteLater()
        self.worker = None
        self.busy(False)
        if pages:
            self.set_pages(pages)
            flagged = sum(bool(p["warnings"]) for p in pages)
            self.status.setText(
                f"Translation ready  ·  {flagged} pages flagged" if flagged else "Translation ready"
            )
        else:
            if self.pages:
                self.set_pages(self.pages)
                self.head.setText("Partial translation")
            else:
                self.welcome.setText("Translation stopped")
                self.help.setText(error)
                self.tip.setText(
                    "Completed passages are kept locally. Select Translate PDF to try again."
                )
            self.status.setText("Stopped  ·  Completed passages saved")
            if not error.startswith("Stopped."):
                QMessageBox.warning(self, "Could not finish", error)

    def save_as(self):
        if not self.pages or self.worker:
            return
        documents = Path.home() / "Documents"
        default = unused_path(
            (documents if documents.is_dir() else Path.home()) / f"{self.file.stem}_translated.docx"
        )
        name, kind = QFileDialog.getSaveFileName(
            self,
            "Export translation",
            str(default),
            "Word document (*.docx);;Markdown (*.md);;Plain text (*.txt)",
        )
        if not name:
            return
        path = Path(name)
        if path.suffix.lower() not in {".docx", ".md", ".txt"}:
            path = unused_path(Path(name + "." + kind.split("*.")[1].split(")")[0]))
        try:
            export(path, self.file.stem, self.pages, self.bilingual.isChecked())
        except Exception as e:
            QMessageBox.warning(self, "Cannot save", str(e))
            return
        self.last_export = path
        self.dirty = False
        self.status.setText("Saved " + path.name)
        self.open_export.show()

    def reveal(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.last_export.parent)))

    def closeEvent(self, e):
        if self.worker:
            self.stop()
            e.ignore()
        elif not self.discard():
            e.ignore()
        else:
            e.accept()


def application():
    app = QApplication(sys.argv)
    app.setApplicationName("Parallel")
    app.setStyle("Fusion")
    palette = app.palette()
    for role, hexcode in [
        (QPalette.Window, "#ffffff"),
        (QPalette.WindowText, "#203133"),
        (QPalette.Base, "#ffffff"),
        (QPalette.Text, "#162d35"),
        (QPalette.Button, "#ffffff"),
        (QPalette.ButtonText, "#18303a"),
        (QPalette.Highlight, "#c2e9dc"),
        (QPalette.HighlightedText, "#123c32"),
    ]:
        palette.setColor(role, QColor(hexcode))
    app.setPalette(palette)
    font = QFont()
    font.setFamilies(["Inter", "Segoe UI", "Helvetica Neue", "Noto Sans", "DejaVu Sans"])
    app.setFont(font)
    app.setStyleSheet((BASE / "style.qss").read_text(encoding="utf-8"))
    return app


if __name__ == "__main__":
    app = application()
    window = Window()
    window.show()
    if "--self-test" in sys.argv:
        window.open_example()
        from llama_cpp import Llama
        from tesserocr import tesseract_version

        assert window.pages and tesseract_version() and Llama
        QTimer.singleShot(200, app.quit)
    elif len(sys.argv) == 2 and sys.argv[1].lower().endswith(".pdf"):
        window.open_file(Path(sys.argv[1]))
    sys.exit(app.exec())
