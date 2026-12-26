"""On-device help and license texts, including in the single-file edition."""

from pathlib import Path

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QLabel,
    QPlainTextEdit,
    QVBoxLayout,
)

from app_version import VERSION

ROOT = Path(__file__).resolve().parent


def documents():
    return {
        "မြန်မာအသုံးပြုနည်း  ·  User guide": ROOT / "GUIDE-MM.md",
        "FolioShift PDF  ·  GNU AGPL v3": ROOT / "LICENSE",
        "Third-party notices": ROOT / "NOTICE.md",
        **{path.stem: path for path in sorted((ROOT / "notices").glob("*.txt"))},
    }


def show_about(parent):
    dialog = QDialog(parent)
    dialog.setWindowTitle("FolioShift PDF  ·  Help and licenses")
    dialog.resize(670, 510)
    layout = QVBoxLayout(dialog)
    label = QLabel(f"FolioShift PDF   {VERSION}    ·    Windows x64")
    label.setObjectName("group")
    layout.addWidget(label)
    source = QLabel(
        f'<a href="https://github.com/mroolunn/folioshift-pdf/tree/v{VERSION}">Source code and build instructions</a>'
    )
    source.setOpenExternalLinks(True)
    layout.addWidget(source)
    selector = QComboBox()
    selector.setAccessibleName("Help and license documents")
    docs = documents()
    selector.addItems(list(docs))
    layout.addWidget(selector)
    viewer = QPlainTextEdit()
    viewer.setReadOnly(True)
    layout.addWidget(viewer, 1)

    def display(title):
        try:
            viewer.setPlainText(docs[title].read_text(encoding="utf-8-sig"))
        except (OSError, UnicodeError):
            viewer.setPlainText(
                "Open the project source link above to read this document."
            )

    selector.currentTextChanged.connect(display)
    display(selector.currentText())
    buttons = QDialogButtonBox(QDialogButtonBox.Close)
    buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons)
    try:
        dialog.exec()
    finally:
        dialog.deleteLater()
