"""The compact, offline document launcher."""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPolygonF
from PySide6.QtWidgets import QApplication, QFrame, QHBoxLayout, QVBoxLayout, QWidget


class PaperStack(QWidget):
    """A small stack of editable pages, painted in logical coordinates."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(148, 98)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)

    def paintEvent(self, event):
        dark = QApplication.instance().property("dark")
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#123C3B" if dark else "#BCE6D6"))
        painter.drawEllipse(QRectF(20, 76, 108, 14))
        for x, angle, tint in [(59, -15, "#08695F"), (84, 15, "#2856D6")]:
            painter.save()
            painter.translate(x, 48)
            painter.rotate(angle)
            painter.setBrush(QColor(tint))
            painter.drawRoundedRect(QRectF(-25, -34, 50, 68), 6, 6)
            painter.restore()

        sheet = QPainterPath(QPointF(52, 7))
        sheet.lineTo(86, 7)
        sheet.lineTo(102, 23)
        sheet.lineTo(102, 75)
        sheet.quadTo(102, 81, 96, 81)
        sheet.lineTo(52, 81)
        sheet.quadTo(46, 81, 46, 75)
        sheet.lineTo(46, 13)
        sheet.quadTo(46, 7, 52, 7)
        painter.fillPath(sheet, QColor("#FFFFFF"))
        painter.setBrush(QColor("#9ED9CA"))
        painter.drawPolygon(
            QPolygonF([QPointF(86, 7), QPointF(86, 23), QPointF(102, 23)])
        )
        for y, width, color in [
            (29, 23, "#08695F"),
            (40, 36, "#95AEBD"),
            (48, 32, "#95AEBD"),
            (56, 24, "#95AEBD"),
        ]:
            painter.setBrush(QColor(color))
            painter.drawRoundedRect(QRectF(56, y, width, 3.5), 1.75, 1.75)
        painter.end()


def build_home(win, label, button, action):
    home = QWidget()
    home.setObjectName("home")
    outer = QVBoxLayout(home)
    outer.setContentsMargins(20, 12, 20, 12)
    outer.setSpacing(0)
    outer.addStretch()
    center = QHBoxLayout()
    center.setSpacing(0)
    center.addStretch()
    card = QFrame()
    card.setObjectName("homeCard")
    card.setMaximumSize(764, 334)
    center.addWidget(card, 100)
    center.addStretch()
    outer.addLayout(center, 100)
    outer.addStretch()

    split = QHBoxLayout(card)
    split.setContentsMargins(9, 9, 9, 9)
    split.setSpacing(0)

    drop = QFrame()
    drop.setObjectName("homeDrop")
    left = QVBoxLayout(drop)
    left.setContentsMargins(18, 18, 18, 18)
    left.setSpacing(7)
    left.addStretch()
    left.addWidget(PaperStack(), 0, Qt.AlignHCenter)
    left.addWidget(label("Drop a PDF here", "homeTitle"))
    left.addSpacing(5)
    launch = action("Open", "Open PDF", win.pick, False, True)
    launch.setMinimumWidth(145)
    left.addWidget(launch, 0, Qt.AlignHCenter)
    left.addWidget(label("Ctrl+O", "homeShortcut"))
    left.addStretch()
    split.addWidget(drop, 55)

    quick = QVBoxLayout()
    quick.setContentsMargins(30, 14, 22, 14)
    quick.setSpacing(9)
    quick.addStretch()
    heading = label("Create a PDF", "homeHeading")
    heading.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    quick.addWidget(heading)
    quick.addSpacing(4)
    for key, title, mode in (
        ("Blank", "Blank PDF", "Blank"),
        ("Pages", "Combine PDFs", "Combine"),
        ("Image", "Images to PDF", "Images"),
    ):
        launch = action(key, title, lambda kind=mode: win.make_document(kind), False)
        launch.setObjectName("homeAction")
        quick.addWidget(launch)
    win.recent = button("Recent PDFs", win.recent_menu)
    win.recent.setObjectName("homeRecent")
    win.recent.hide()
    quick.addWidget(win.recent)
    quick.addStretch()
    split.addLayout(quick, 45)
    return home


def home_stylesheet(dark):
    background, paper, mint, edge, ink, hint, hover, focus = (
        (
            "#111D2B",
            "#1A2A3C",
            "#184742",
            "#344959",
            "#EDF7F5",
            "#B7DBD3",
            "#243D4B",
            "#92B5FF",
        )
        if dark
        else (
            "#F4F7F6",
            "#FFFFFF",
            "#DDF4EB",
            "#DCE6E2",
            "#142842",
            "#406962",
            "#EEF8F5",
            "#2856D6",
        )
    )
    return f"""
    QWidget#home {{background:{background}}}
    #home QFrame#homeCard {{background:{paper};border:1px solid {edge};border-radius:20px}}
    #home QFrame#homeDrop {{background:{mint};border:none;border-radius:13px}}
    #home #homeDrop QWidget {{background:transparent}}
    #home QLabel#homeTitle {{font:700 18pt 'Segoe UI';color:{ink}}}
    #home QLabel#homeHeading {{font:600 14pt 'Segoe UI';color:{ink}}}
    #home QLabel#homeShortcut {{font:9pt 'Segoe UI';color:{hint}}}
    #home #homeDrop QPushButton#primary {{
        background:#08695F;color:white;border:2px solid #08695F;
        border-radius:8px;padding:8px 18px;font-weight:600}}
    #home #homeDrop QPushButton#primary:hover {{background:#07584F;border-color:#07584F}}
    #home QPushButton#homeAction {{
        background:{paper};color:{ink};text-align:left;border:1px solid {edge};
        padding:11px 14px;border-radius:8px;font-weight:600}}
    #home QPushButton#homeRecent {{
        background:transparent;color:{focus};text-align:left;border:1px solid transparent;
        padding:5px 2px;font-weight:600}}
    #home QPushButton#homeAction:hover,#home QPushButton#homeRecent:hover {{
        background:{hover};color:{focus};border-color:{edge}}}
    #home #homeDrop QPushButton#primary:focus,#home QPushButton#homeAction:focus,
    #home QPushButton#homeRecent:focus {{border-color:{focus}}}
    """
