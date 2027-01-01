"""Reusable controls for the desktop app."""

from __future__ import annotations

from PySide6.QtCore import QByteArray, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap, QTextOption
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from engine import GLOSSARY_SAMPLE, glossary
from resources import LANGUAGES
from translation import SCRIPT, Options

ICON = {
    "open": '<path d="M3 18V5a1 1 0 0 1 1-1h6l2 3h7a1 1 0 0 1 1 1v2M3 19l3-9h16l-3 9H3Z"/>',
    "save": '<path d="M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5"/>',
    "arrow": '<path d="M4 12h16m-6-6 6 6-6 6"/>',
    "prev": '<path d="m15 6-6 6 6 6"/>',
    "next": '<path d="m9 6 6 6-6 6"/>',
    "settings": '<path d="M3 7h4m4 0h10M3 17h10m4 0h4"/><circle cx="9" cy="7" r="2.5"/><circle cx="15" cy="17" r="2.5"/>',
    "edit": '<path d="m5 15 11-11 4 4-11 11-5 1Z M14 6l4 4"/>',
    "swap": '<path d="M8 4v16M4 8l4-4 4 4M16 20V4m-4 12 4 4 4-4"/>',
    "lock": '<path d="M7 10V7a5 5 0 0 1 10 0v3m-5 4v2"/><rect x="4" y="10" width="16" height="11" rx="2"/>',
    "file": '<path d="M5 3h9l5 5v13H5Z M14 3v6h5M9 13h6m-6 4h4"/>',
    "copy": '<rect x="8" y="8" width="12" height="13" rx="2"/><path d="M16 5V3H4v14h1"/>',
    "translate": '<path d="M2 5h12M8 2v3M5 8c1 4 4 7 7 8M12 5Q11 13 3 17m9 4 5-13 5 13m-8-4h6"/>',
    "logo": '<rect x="0" y="0" width="24" height="24" rx="6" stroke="none" fill="#106957"/><path d="M5 6q4-1 7 2v11q-3-3-7-2ZM19 6q-4-1-7 2v11q3-3 7-2Z" fill="none" stroke="#fff" stroke-width="1.45"/>',
}


def icon(name, color="#324753", size=18):
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round">{ICON[name]}</svg>'
    pm = QPixmap(size * 2, size * 2)
    pm.fill(Qt.transparent)
    painter = QPainter(pm)
    QSvgRenderer(QByteArray(svg.encode())).render(painter)
    painter.end()
    pm.setDevicePixelRatio(2)
    return QIcon(pm)


def label(text, role="", wrap=False):
    l = QLabel(text)
    l.setTextFormat(Qt.PlainText)
    l.setObjectName(role)
    l.setWordWrap(wrap)
    return l


def button(text, fn, symbol=None, kind="", tip=None):
    b = QPushButton(text)
    b.setObjectName(kind)
    if symbol:
        b.setIcon(icon(symbol, "#ffffff" if kind == "primary" else "#25584e"))
        b.setIconSize(QSize(17, 17))
    if tip:
        b.setToolTip(tip)
        b.setAccessibleName(tip)
    if not text:
        b.setFixedSize(32, 32)
    b.setCursor(Qt.PointingHandCursor)
    b.clicked.connect(fn)
    return b


class Dropdown(QComboBox):
    def paintEvent(self, e):
        super().paintEvent(e)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QColor("#405f60"))
        x = self.width() - 18
        y = self.height() // 2
        painter.drawLine(x - 4, y - 2, x, y + 2)
        painter.drawLine(x, y + 2, x + 4, y - 2)
        painter.end()


def languages(auto=False):
    box = Dropdown()
    if auto:
        box.addItem("Detect language", "auto")
    for code, (name, _) in sorted(LANGUAGES.items(), key=lambda p: p[1][0]):
        box.addItem(name, code)
    box.setCurrentIndex(box.findData("auto" if auto else "en"))
    box.setMaxVisibleItems(13)
    box.setAccessibleName("Source language" if auto else "Target language")
    return box


class TextBlock(QTextEdit):
    """Expandable plain text cell. The outer page handles scrolling."""

    def __init__(self, text, editable, title=False):
        super().__init__()
        self.setObjectName(("headline" if title else "paragraph") + ("Edit" if editable else ""))
        self.setAccessibleName("Edit translation" if editable else "Source text")
        self.setAcceptRichText(False)
        self.setReadOnly(not editable)
        self.setPlainText(text)
        self.setWordWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setTabChangesFocus(True)
        self.document().documentLayout().documentSizeChanged.connect(self.fit)
        self.fit()

    def fit(self, *_):
        self.setFixedHeight(max(36, int(self.document().size().height()) + 9))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.fit()

    def wheelEvent(self, e):
        e.ignore()


class Preferences(QDialog):
    def __init__(self, parent, options: Options, count):
        super().__init__(parent)
        self.setWindowTitle("Translation settings")
        self.resize(520, 490)
        root = QVBoxLayout(self)
        root.setContentsMargins(22, 20, 22, 20)
        root.setSpacing(16)
        tabs = QTabWidget()
        root.addWidget(tabs)
        page = QWidget()
        f = QFormLayout(page)
        f.setContentsMargins(20, 20, 20, 20)
        f.setSpacing(14)
        tabs.addTab(page, "Document")
        r = QHBoxLayout()
        self.start, self.end = QSpinBox(), QSpinBox()
        for spin, value, name in [
            (self.start, options.first, "First page"),
            (self.end, options.last or count, "Last page"),
        ]:
            spin.setRange(1, count)
            spin.setValue(value)
            spin.setAccessibleName(name)
        r.addWidget(self.start)
        r.addWidget(label("to"))
        r.addWidget(self.end)
        f.addRow("Page range", r)
        self.ocr = Dropdown()
        for k, n in (("auto", "When text is missing"), ("always", "Always"), ("never", "Never")):
            self.ocr.addItem(n, k)
        self.ocr.setCurrentIndex(self.ocr.findData(options.ocr))
        f.addRow("Scan recognition", self.ocr)
        f.addRow(
            label(
                "For scans, select the source language in the main window. The app downloads the matching OCR pack once.",
                "hint",
                True,
            )
        )
        self.offline = QCheckBox("Use installed models only")
        self.offline.setChecked(options.offline)
        f.addRow(self.offline)
        self.stitch = QCheckBox("Join unfinished sentences across pages")
        self.stitch.setChecked(options.stitch)
        f.addRow(self.stitch)

        terms = QWidget()
        v = QVBoxLayout(terms)
        v.setContentsMargins(18, 18, 18, 18)
        v.setSpacing(10)
        v.addWidget(label("Preferred terms", "sub"))
        v.addWidget(
            label(
                "Enter one pair per line. Only matching terms go into the translation request. Check the result before sharing.",
                "hint",
                True,
            )
        )
        self.text = QTextEdit()
        self.text.setAcceptRichText(False)
        self.text.setAccessibleName("Glossary entries")
        self.text.setPlaceholderText("billete = ticket\nvisita guiada = guided tour")
        self.text.setPlainText("\n".join(f"{a} = {b}" for a, b in options.terms.items()))
        v.addWidget(self.text)
        v.addWidget(button("Add theology examples", self.add_terms))
        tabs.addTab(terms, "Glossary")
        research = QWidget()
        h = QFormLayout(research)
        h.setContentsMargins(18, 22, 18, 18)
        h.setSpacing(18)
        self.foot = QCheckBox("Separate numbered footnotes")
        self.foot.setChecked(options.footnotes)
        h.addRow(self.foot)
        self.apparatus = Dropdown()
        self.apparatus.addItem("Keep in place", "keep")
        self.apparatus.addItem("Move to footnotes", "footnotes")
        self.apparatus.setCurrentIndex(self.apparatus.findData(options.apparatus))
        h.addRow("Citation lines", self.apparatus)
        self.preserve = QLineEdit(", ".join(options.preserve))
        self.preserve.setPlaceholderText("e.g. greek, syriac")
        h.addRow("Keep untranslated", self.preserve)
        h.addRow(
            label(
                "Optional scripts include "
                + ", ".join(SCRIPT)
                + ". Leave this empty to translate all prose.",
                "hint",
                True,
            )
        )
        tabs.addTab(research, "Scholarly")
        actions = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        actions.accepted.connect(self.accept)
        actions.rejected.connect(self.reject)
        root.addWidget(actions)

    def add_terms(self):
        if GLOSSARY_SAMPLE not in self.text.toPlainText():
            self.text.append(GLOSSARY_SAMPLE)

    def accept(self):
        try:
            self.values = dict(
                first=self.start.value(),
                last=self.end.value(),
                ocr=self.ocr.currentData(),
                terms=glossary(self.text.toPlainText()),
                offline=self.offline.isChecked(),
                footnotes=self.foot.isChecked(),
                stitch=self.stitch.isChecked(),
                apparatus=self.apparatus.currentData(),
                preserve=[s.strip().lower() for s in self.preserve.text().split(",") if s.strip()],
            )
            if self.start.value() > self.end.value():
                raise ValueError("The first page must come before the last page.")
            if set(self.values["preserve"]) - SCRIPT.keys():
                raise ValueError("Choose protected scripts from the Scholarly tab list.")
        except ValueError as e:
            QMessageBox.warning(self, "Check settings", str(e))
            return
        super().accept()
