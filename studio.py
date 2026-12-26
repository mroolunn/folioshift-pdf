"""FolioShift's shared visual language. No icon fonts or external resources."""

from PySide6.QtCore import QByteArray, QSize, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication, QPushButton

from home_view import home_stylesheet

# Small, original outline icons on a 24-unit grid.
PATHS = {
    "Read": "M3 5 Q7 3 12 6 Q17 3 21 5 V19 Q17 17 12 20 Q7 17 3 19 Z M12 6 V20",
    "Select & move": "M4 3 L20 12 L13 14 L10 21 Z",
    "Edit text": "M4 17 L16 5 L20 9 L8 21 H4 Z M13 8 L17 12 M14 20 H21",
    "Add text": "M4 8 V5 H16 V8 M10 5 V19 M6 19 H14 M16 14 H22 M19 11 V17",
    "Delete text": "M3 8 V5 H15 V8 M9 5 V19 M5 19 H13 M16 14 H22",
    "Highlight": "M4 16 L14 4 L20 10 L10 20 H7 Z M10 9 L15 14 M2 21 H14",
    "Add tick": "M4 12 L10 18 L20 6",
    "Remove marks": "M4 16 L14 4 L21 11 L12 20 H8 Z M9 10 L16 17 M11 20 H21",
    "Open": "M3 18 V5 H10 L12 8 H20 V11 M3 19 L6 11 H22 L19 19 Z",
    "Save": "M5 3 H16 L21 8 V21 H3 V3 Z M8 3 V10 H16 V3 M8 21 V14 H16 V21",
    "Print": "M6 9 V3 H18 V9 M6 17 H3 V9 H21 V17 H18 M6 14 H18 V21 H6 Z M17 11 H18",
    "Undo": "M9 5 L3 11 L9 17 M3 11 H14 Q20 11 20 18",
    "Redo": "M15 5 L21 11 L15 17 M21 11 H10 Q4 11 4 18",
    "Find": "M17 10 A7 7 0 1 1 3 10 A7 7 0 1 1 17 10 M15 15 L21 21",
    "Pages": "M5 3 H18 V17 H5 Z M9 21 H22 V7 M8 7 H15 M8 11 H14",
    "Fill form": "M10 4 H3 V21 H20 V13 M7 11 L12 16 L21 4",
    "Comment": "M3 4 H21 V17 H10 L5 21 V17 H3 Z M7 9 H17 M7 12 H14",
    "Sign": "M2 17 Q5 18 10 8 C14 -1 4 5 5 15 Q6 20 12 13 Q13 18 16 15 L21 15 M3 21 H21",
    "Underline": "M6 4 V11 A6 6 0 0 0 18 11 V4 M4 21 H20",
    "Strikeout": "M18 7 Q17 3 12 3 C5 3 5 9 10 10 M14 14 C20 15 19 21 12 21 Q7 21 6 17 M3 12 H21",
    "Organize": "M3 3 H10 V10 H3 Z M14 3 H21 V10 H14 Z M3 14 H10 V21 H3 Z M14 14 H21 V21 H14 Z",
    "Export": "M5 13 V21 H19 V13 M12 3 V16 M7 8 L12 3 L17 8",
    "Theme": "M19 15 A9 9 0 0 1 9 4 A9 9 0 1 0 19 15 Z",
    "Panel": "M3 4 H21 V20 H3 Z M14 4 V20 M17 8 H18 M17 12 H18",
    "Image": "M3 4 H21 V20 H3 Z M4 17 L10 11 L14 15 L17 12 L21 16 M15 8 A1 1 0 1 0 17 8 A1 1 0 1 0 15 8",
    "Blank": "M5 3 H14 L19 8 V21 H5 Z M14 3 V8 H19 M9 14 H15 M12 11 V17",
    "Left": "M14 5 L7 12 L14 19",
    "Right": "M9 5 L16 12 L9 19",
    "Minus": "M5 12 H19",
    "Plus": "M5 12 H19 M12 5 V19",
    "Wand": "M4 18 L15 7 L18 10 L7 21 Z M12 10 L15 13 M6 3 V9 M3 6 H9 M19 2 V6 M17 4 H21 M19 15 V19 M17 17 H21",
    "Box": "M3 9 V5 H8 M15 5 H21 V9 M21 15 V19 H16 M9 19 H3 V15 M3 11 V13 M21 11 V13 M11 5 H13 M11 19 H13",
    "Crop": "M6 2 V16 Q6 18 8 18 H22 M2 6 H16 Q18 6 18 8 V22 M10 14 L22 2",
    "Lasso": "M7 17 C0 15 2 5 12 4 C23 3 25 14 14 16 L10 17 M9 19 Q11 21 15 21 M7 15 Q12 13 10 18 Q7 21 6 18 Z",
    "Restore": "M5 9 Q5 4 12 4 A8 8 0 1 1 5 16 M3 4 L5 10 L10 7 M9 12 H15 M12 9 V15",
    "Bookmarks": "M6 3 H18 V21 L12 16 L6 21 Z",
}


def icon(name, primary=False, header=False):
    path = PATHS.get(name)
    result = QIcon()
    if not path:
        return result
    dark = QApplication.instance().property("dark")
    for mode, color in [
        (QIcon.Normal, "#b8d2ce" if dark else "#415f68"),
        (QIcon.Active, "#89e9cf" if dark else "#08695f"),
        (QIcon.Disabled, "#8995a9"),
    ]:
        if header:
            color = "#7289a4" if mode == QIcon.Disabled else "#e4f1ff"
            if primary:
                color = "#092f30"
        elif primary and mode != QIcon.Disabled:
            color = "white"
        svg = (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
            f'<path d="{path}" stroke="{color}" stroke-width="1.8" '
            'stroke-linecap="round" stroke-linejoin="round" fill="none"/></svg>'
        )
        pix = QPixmap(48, 48)
        pix.fill(Qt.transparent)
        painter = QPainter(pix)
        QSvgRenderer(QByteArray(svg.encode())).render(painter)
        painter.end()
        pix.setDevicePixelRatio(2)
        result.addPixmap(pix, mode)
    return result


def style_header_icons(header):
    for btn in header.findChildren(QPushButton):
        if btn.property("art"):
            btn.setProperty("onHeader", True)
            btn.setIcon(icon(btn.property("art"), btn.objectName() == "primary", True))


def decorate(btn, key, title, compact=False):
    btn.setProperty("art", key)
    btn.setIcon(icon(key, btn.objectName() == "primary"))
    btn.setIconSize(QSize(18, 18))
    btn.setToolTip(title)
    btn.setAccessibleName(title.split(" (")[0])
    if compact:
        btn.setText("")
        btn.setObjectName("mini")
        btn.setFixedSize(32, 32)
    return btn


def stylesheet(dark=False):
    bg, canvas, ink, sub, edge, soft, accent, selected, danger = (
        (
            "#192833",
            "#0d1821",
            "#edf6f6",
            "#b0c6ce",
            "#354b58",
            "#203642",
            "#87e3ce",
            "#1c4947",
            "#ffaaaa",
        )
        if dark
        else (
            "#ffffff",
            "#e6eeef",
            "#142842",
            "#4a626a",
            "#d9e3e3",
            "#f4f7f6",
            "#08695f",
            "#ddf4eb",
            "#b52e3c",
        )
    )
    return f"""
    QWidget {{background:{bg}; color:{ink}; font:10pt 'Segoe UI'}}
    QLabel {{background:transparent}}
    QLabel#brand {{font:700 12pt 'Segoe UI';color:#fafcff}}
    QLabel#format {{font:700 8pt 'Segoe UI';color:#96f2d9;background:#21455a;border-radius:4px;padding:2px 5px}}
    QLabel#title {{font:700 23pt 'Segoe UI'}}
    QLabel#group {{font:600 9pt 'Segoe UI';color:{accent};padding:8px 9px 3px 9px}}
    QLabel#hint {{font:9pt 'Segoe UI';color:{sub}}}
    QLabel#badge {{font:600 9pt 'Segoe UI';color:{accent};background:{selected};border-radius:5px;padding:4px 8px}}
    QWidget#strip {{background:#142842}}
    QWidget#strip QWidget {{background:transparent}}
    QWidget#strip QPushButton, QWidget#strip QPushButton#mini {{
        color:#e8f2ff;border:1px solid transparent;background:transparent;border-radius:7px}}
    QWidget#strip QPushButton:hover, QWidget#strip QPushButton#mini:hover,
    QWidget#strip QPushButton:checked, QWidget#strip QPushButton#mini:checked {{
        background:#2c4864;border-color:#3b5977}}
    QWidget#strip QPushButton:focus, QWidget#strip QPushButton#mini:focus {{border-color:#89e9cf}}
    QWidget#strip QPushButton#mini:disabled {{background:transparent;color:#7289a4}}
    QWidget#strip QPushButton#primary {{background:#83e4c8;color:#092f30;border-color:#83e4c8;padding:6px 13px}}
    QWidget#strip QPushButton#primary:hover {{background:#a4f0db}}
    QWidget#strip QPushButton#primary:disabled {{color:#9aacbf;background:#2b4159;border-color:#2b4159}}
    QWidget#strip QLineEdit {{background:#f3f7fb;color:#142842;selection-background-color:#08695f;selection-color:white;
        border:1px solid #f3f7fb;border-radius:8px;padding:6px 10px}}
    QWidget#strip QLineEdit:focus {{border-color:#83e4c8;background:#ffffff}}
    QWidget#strip QLabel#divider {{background:#38516a}}
    QWidget#strip QLabel#format {{background:#21455a}}
    QWidget#foot {{border-top:1px solid {edge}}}
    QPushButton,QSpinBox,QDoubleSpinBox,QComboBox,QLineEdit,QTextEdit,QPlainTextEdit {{
        border:1px solid {edge};padding:5px 9px;background:{bg};border-radius:6px;min-height:18px}}
    QPushButton {{font-weight:500}}
    QPushButton#tool,QPushButton#mini {{border-color:transparent}}
    QPushButton#mini {{padding:2px}}
    QPushButton#tool {{text-align:left;padding:7px 9px}}
    QPushButton#delete {{color:{danger}}}
    QPushButton:hover,QPushButton#tool:hover,QPushButton#mini:hover {{background:{soft};border-color:{edge};color:{accent}}}
    QPushButton:checked,QPushButton#tool:checked,QPushButton#mini:checked {{background:{selected};color:{accent};font-weight:600}}
    QPushButton#tool:checked {{border-left:3px solid {accent};padding-left:7px}}
    QPushButton#tool:focus,QPushButton#mini:focus,QPushButton:focus,QLineEdit:focus,QComboBox:focus,QSpinBox:focus,QDoubleSpinBox:focus {{border:1px solid {accent}}}
    QPushButton#primary {{background:#08695f;color:white;border-color:#08695f;font-weight:600;padding:6px 13px}}
    QPushButton#primary:hover {{background:#07554e}}
    QPushButton:disabled,QPushButton#primary:disabled,QPushButton#tool:disabled,QPushButton#delete:disabled {{
        color:#8896a9;background:{soft};border-color:transparent}}
    QScrollArea,QScrollArea>QWidget>QWidget {{background:{canvas};border:none}}
    QScrollArea#rail,QScrollArea#rail>QWidget>QWidget {{background:{bg};border:none}}
    QListWidget {{background:{soft};border:none;outline:none;padding:4px}}
    QListWidget::item {{padding:3px;border:1px solid transparent;border-radius:7px}}
    QListWidget::item:selected {{background:{selected};color:{accent};border:1px solid {accent}}}
    QTabWidget::pane {{border:none}}
    QTabBar::tab {{background:{soft};border-bottom:2px solid transparent;padding:7px 14px}}
    QTabBar::tab:selected {{background:{bg};color:{accent};border-color:{accent}}}
    QMenu {{padding:6px;border:1px solid {edge}}}
    QMenu::item {{padding:7px 26px 7px 12px;border-radius:4px}}
    QMenu::item:selected {{color:{accent};background:{selected}}}
    QMenu::item:disabled {{color:#909eb3}}
    QMenu::separator {{height:1px;background:{edge};margin:4px}}
    QScrollBar:vertical {{width:11px;background:{soft};margin:0px}}
    QScrollBar::handle:vertical {{min-height:32px;background:#90a8ac;border:2px solid {soft};border-radius:5px}}
    QScrollBar::handle:vertical:hover {{background:#6c8c8b}}
    QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {{height:0px}}
    QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical {{background:none}}
    QToolTip {{color:{ink};background:{bg};border:1px solid {edge};padding:5px}}
    """ + home_stylesheet(dark)


def switch_theme():
    app = QApplication.instance()
    dark = not app.property("dark")
    app.setProperty("dark", dark)
    app.setStyleSheet(stylesheet(dark))
    for btn in app.allWidgets():
        if isinstance(btn, QPushButton) and btn.property("art"):
            btn.setIcon(
                icon(
                    btn.property("art"),
                    btn.objectName() == "primary",
                    btn.property("onHeader"),
                )
            )
