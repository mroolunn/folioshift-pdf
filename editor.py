import sys

from PySide6.QtCore import QRectF, QSize, Qt, QTimer
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QIcon,
    QImage,
    QKeySequence,
    QPainter,
    QPixmap,
    QShortcut,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from engine import (
    FONTS,
    Path,
    change,
    marks,
    match,
    pdf,
    place,
    remove_mark,
    save_copy,
    spans,
    tempfile,
)
from interactions import Selection

style = """
QWidget {font: 10pt 'Segoe UI'; color:#20344a; background:#ffffff}
QLabel {background:transparent}
QLabel#title {font: 600 21pt 'Segoe UI';color:#172f4b}
QLabel#brand {font: 700 12pt 'Segoe UI';color:#143583}
QPushButton,QLineEdit,QSpinBox,QDoubleSpinBox,QComboBox {background:white;border:1px solid #ced7e0;
border-radius:6px;padding:7px 10px}
QPushButton:hover {background:#eff8f6;border-color:#378876}
QPushButton#tool {text-align:left; padding:10px 12px; border:1px solid transparent;background:transparent}
QPushButton#tool:hover {background:#e7edf3}
QPushButton#tool:checked {background:#e1ecff;color:#1246c4;border-color:#b4ccff;font-weight:600}
QLabel#group {color:#566b7c;font-size:9pt;font-weight:600;padding:8px}
QPushButton#delete {color:#ac2637;border-color:#e9a3ad}
QPushButton#delete:hover {background:#ffe9ec}
QPushButton#delete:checked {background:#ac2637;color:white}
QPushButton#primary {color:white;background:#2454de;border-color:#2454de;font-weight:600;padding:8px 18px}
QPushButton#primary:hover {background:#153ead}
QPushButton:disabled,QPushButton#primary:disabled {color:#93a3b4;background:#edf1f6;border-color:#e4e6ec}
QScrollArea,QScrollArea>QWidget>QWidget {background:#e4e6ec;border:none}
QListWidget {background:#f1f3f8;border:none;border-radius:6px}
QListWidget::item:selected {background:#d9e6ff;color:#133c99;border:1px solid #426de5;border-radius:6px}
QLineEdit:focus {border:1px solid #2454de}
"""


def label(text, name=""):
    w = QLabel(text)
    w.setObjectName(name)
    w.setTextFormat(Qt.PlainText)
    w.setAlignment(Qt.AlignCenter)
    return w


def button(text, action, primary=False):
    w = QPushButton(text)
    if primary:
        w.setObjectName("primary")
    w.clicked.connect(lambda: action())
    w.setCursor(Qt.PointingHandCursor)
    w.setAutoDefault(False)
    return w


def row(layout, *widgets):
    h = QHBoxLayout()
    for w in widgets:
        if w is None:
            h.addStretch()
        else:
            h.addWidget(w)
    layout.addLayout(h)


class InlineEdit(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.selection = None
        self.line = QLineEdit(win.canvas)
        self.line.hide()
        self.line.returnPressed.connect(self.apply)
        self.family = QComboBox()
        self.family.addItems(list(FONTS))
        self.points = QDoubleSpinBox()
        self.points.setRange(1, 500)
        self.points.setSuffix(" pt")
        self.bold = QCheckBox("Bold")
        self.italic = QCheckBox("Italic")
        self.paint = button("Color", self.choose)
        self.fit = QCheckBox("Auto-fit")
        self.fit.setToolTip("Shrink longer text to the original width")
        self.fit.setChecked(True)
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        row(
            v,
            self.family,
            self.points,
            self.bold,
            self.italic,
            self.paint,
            self.fit,
            None,
            button("Cancel", self.cancel),
            button("Apply", self.apply, True),
        )
        for signal in (
            self.family.currentTextChanged,
            self.points.valueChanged,
            self.bold.toggled,
            self.italic.toggled,
            self.line.textChanged,
            self.fit.toggled,
        ):
            signal.connect(self.preview)
        self.setEnabled(False)
        self.hide()

    def start(self, k, pos=None):
        if k == -1:
            self.anchor = pos
            s = dict(font="Arial", size=11, flags=0, color=0x162739, text="")
        else:
            s = self.win.items[k]
        self.fit.setEnabled(k != -1)
        self.family.setCurrentText(match(s))
        self.points.setValue(s["size"])
        self.bold.setChecked(bool(s["flags"] & 16))
        self.italic.setChecked(bool(s["flags"] & 2))
        self.color = QColor("#%06x" % s["color"])
        self.line.setMaxLength(max(32767, len(s["text"])))
        self.line.setText(s["text"])
        self.selection = k
        self.initial = self.values()
        self.setEnabled(True)
        self.preview()
        self.line.show()
        self.line.raise_()
        self.line.setFocus()
        self.line.setCursorPosition(0)
        if pos is not None:
            self.line.setCursorPosition(
                self.line.cursorPositionAt(pos - self.line.pos())
            )
        self.win.status.setText(
            "Enter to apply   •   Esc to cancel   •   Ctrl+A to select this text"
        )

    def preview(self):
        if self.selection is None:
            return
        if self.selection == -1:
            h = self.points.value() * self.win.scale
            r = QRectF(self.anchor.x(), self.anchor.y() - h * 0.78, 50, h)
        else:
            r = self.win.canvas.boxes[self.selection]
        self.paint.setStyleSheet("border-bottom:4px solid " + self.color.name())
        px = max(10, round(self.points.value() * self.win.scale))
        font = QFont(self.family.currentText())
        font.setBold(self.bold.isChecked())
        font.setItalic(self.italic.isChecked())
        font.setPixelSize(px)
        width = QFontMetrics(font).horizontalAdvance(self.line.text())
        if (
            self.selection != -1
            and self.fit.isChecked()
            and width > r.width()
            and r.width() > r.height()
        ):
            px = max(10, round(px * r.width() / width))
            font.setPixelSize(px)
        metrics = QFontMetrics(font)
        h = max(
            round(r.height()) + 2 if r.width() > r.height() else 0, metrics.height() + 4
        )
        w = max(
            26, round(r.width()) + 7, metrics.horizontalAdvance(self.line.text()) + 12
        )
        x = max(0, round(r.left()) - 3)
        y = max(
            0,
            round(
                (r.center().y() if r.width() >= r.height() else r.top() + h / 2) - h / 2
            ),
        )
        bg = "#1b2c40" if self.color.lightness() > 150 else "#ffffff"
        self.line.setStyleSheet(f"""QLineEdit {{background:{bg};color:{self.color.name()};
            border:1px solid #008672;border-radius:2px;padding:0;
            font-family:"{font.family()}"; font-size:{px}px;
            font-weight:{700 if font.bold() else 400};font-style:{"italic" if font.italic() else "normal"};}}""")
        self.line.setGeometry(x, y, min(w, self.win.canvas.width() - x), h)

    def choose(self):
        c = QColorDialog.getColor(self.color, self)
        if c.isValid():
            self.color = c
            self.preview()
        self.line.setFocus()

    def values(self):
        return (
            self.line.text(),
            self.family.currentText(),
            self.points.value(),
            self.bold.isChecked(),
            self.italic.isChecked(),
            self.color.name(),
            self.fit.isChecked(),
        )

    def cancel(self):
        self.selection = None
        self.line.hide()
        self.setEnabled(False)
        self.win.instructions()

    def delete_text(self):
        self.line.clear()
        return self.apply()

    def apply(self):
        if self.selection is None:
            return True
        args = self.values()
        if args == self.initial:
            self.cancel()
            return True
        win = self.win
        try:
            if self.selection == -1:
                if not args[0].strip():
                    self.cancel()
                    return True
                xy = (self.anchor.x() / win.scale, self.anchor.y() / win.scale)
                result = place(win.data, win.n, "Add text", xy, args)
            else:
                result = change(win.data, win.n, self.selection, *args)
        except Exception as e:
            win.status.setText(str(e))
            self.line.setFocus()
            return False
        self.cancel()
        win.record(win.past)
        win.future.clear()
        win.data = result
        win.render()
        if not args[0].strip():
            win.status.setText(
                "Text deleted   •   Ctrl+Z to undo   •   Ctrl+S to save a copy"
            )
        return True


class ReaderView(QScrollArea):
    def __init__(self, win):
        super().__init__()
        self.win = win

    def wheelEvent(self, e):
        win = self.win
        if e.modifiers() & Qt.ControlModifier:
            win.zoom(1.15 if e.angleDelta().y() > 0 else 1 / 1.15)
            e.accept()
            return
        bar = self.verticalScrollBar()
        dy = e.angleDelta().y()
        if win.mode == "Read" and dy and not e.modifiers():
            if dy < 0 and bar.value() == bar.maximum() and win.n + 1 < win.count:
                win.page(win.n + 1)
                e.accept()
                return
            if dy > 0 and bar.value() == 0 and win.n > 0:
                win.page(win.n - 1)
                bar.setValue(bar.maximum())
                e.accept()
                return
        super().wheelEvent(e)


class Canvas(QLabel):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setMouseTracking(True)
        self.select = Selection(self)
        self.setFocusPolicy(Qt.StrongFocus)
        self.hit = None
        self.boxes = []
        self.drag = None
        self.targets = []
        self.markhit = None

    def contextMenuEvent(self, event):
        if self.win.mode != "Select & move":
            return super().contextMenuEvent(event)
        menu = QMenu(self)
        copy = menu.addAction("Copy selection")
        copy.setEnabled(bool(self.select.ids))
        paste = menu.addAction("Paste here")
        paste.setEnabled(self.select.clip is not None)
        action = menu.exec(event.globalPos())
        if action is copy:
            self.select.copy()
        elif action is paste:
            self.select.paste(
                (event.pos().x() / self.win.scale, event.pos().y() / self.win.scale)
            )

    def keyPressEvent(self, e):
        if self.win.mode == "Select & move" and self.select.key(e):
            return
        super().keyPressEvent(e)

    def mouseMoveEvent(self, e):
        if self.win.mode == "Select & move":
            return self.select.move(e)
        self.markhit = None
        if self.win.mode == "Read":
            self.hit = None
            self.setCursor(Qt.ClosedHandCursor if self.drag else Qt.OpenHandCursor)
            if self.drag:
                delta = e.globalPosition() - self.drag
                self.drag = e.globalPosition()
                for bar, step in [
                    (self.win.view.horizontalScrollBar(), delta.x()),
                    (self.win.view.verticalScrollBar(), delta.y()),
                ]:
                    bar.setValue(bar.value() - round(step))
            return
        if self.win.mode in ("Add text", "Add tick"):
            self.hit = None
            self.setCursor(Qt.CrossCursor)
            return
        if self.win.marktool.isChecked():
            self.hit = None
            self.markhit = next(
                (k for k, r in enumerate(self.targets) if r.contains(e.position())),
                None,
            )
            self.setCursor(
                Qt.PointingHandCursor if self.markhit is not None else Qt.CrossCursor
            )
            self.update()
            return
        self.hit = next(
            (k for k, r in enumerate(self.boxes) if r.contains(e.position())), None
        )
        self.setCursor(Qt.IBeamCursor if self.hit != None else Qt.ArrowCursor)
        self.update()

    def leaveEvent(self, e):
        self.update()

    def mouseReleaseEvent(self, e):
        if self.win.mode == "Select & move":
            return self.select.release(e)
        self.drag = None
        if self.win.mode == "Read":
            self.setCursor(Qt.OpenHandCursor)

    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton or not self.win.edit.apply():
            return
        if self.win.mode == "Select & move":
            return self.select.press(e)
        self.mouseMoveEvent(e)
        mode = self.win.mode
        if mode == "Read":
            self.drag = e.globalPosition()
            self.setCursor(Qt.ClosedHandCursor)
            return
        if mode == "Add text":
            self.win.edit.start(-1, e.position().toPoint())
            return
        if mode in ("Add tick", "Highlight"):
            if mode == "Highlight" and self.hit is None:
                return
            options = self.win.items[self.hit]["bbox"] if mode == "Highlight" else None
            xy = (e.position().x() / self.win.scale, e.position().y() / self.win.scale)
            try:
                result = place(self.win.data, self.win.n, mode, xy, options)
            except Exception as err:
                self.win.status.setText(str(err))
                return
            self.win.record(self.win.past)
            self.win.future.clear()
            self.win.data = result
            self.win.render()
            return
        if self.win.marktool.isChecked():
            if self.markhit is not None:
                self.win.delete_mark(self.markhit)
            return
        if self.hit is not None:
            self.win.edit.start(self.hit, e.position().toPoint())
            if self.win.erase.isChecked():
                self.win.edit.delete_text()
            self.hit = None
            self.update()

    def paintEvent(self, e):
        super().paintEvent(e)
        if self.win.mode == "Select & move":
            return self.select.paint()
        if self.win.found is not None:
            painter = QPainter(self)
            painter.setBrush(QColor(255, 177, 0, 95))
            painter.setPen(QColor("#bf7900"))
            painter.drawRect(self.win.found)
            painter.end()
        if self.win.marktool.isChecked():
            painter = QPainter(self)
            for k, r in enumerate(self.targets):
                active = k == self.markhit and self.underMouse()
                painter.setPen(QColor("#bb2034" if active else "#9babbf"))
                painter.setBrush(QColor(231, 43, 54, 65 if active else 0))
                painter.drawRoundedRect(r, 2, 2)
            painter.end()
            return
        if self.hit != None and self.underMouse():
            painter = QPainter(self)
            deleting = self.win.erase.isChecked()
            painter.setBrush(
                QColor(210, 30, 50, 55) if deleting else QColor(27, 170, 140, 45)
            )
            painter.setPen(QColor("#bc2436" if deleting else "#10997d"))
            painter.drawRect(self.boxes[self.hit])
            painter.end()


class Window(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("FolioShift PDF")
        self.setWindowIcon(QIcon(str(Path(__file__).with_name("folioshift.ico"))))
        self.resize(1240, 850)
        self.mode = "Read"
        self.found = None
        self.searchkey = None
        self.buttons = {}
        self.setAcceptDrops(True)
        self.data = self.saved = None
        self.past = []
        self.future = []
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 12, 16, 12)
        v.setSpacing(12)
        self.undo = button("Undo", lambda: self.history(self.past, self.future))
        self.redo = button("Redo", lambda: self.history(self.future, self.past))
        self.save = button("Save a copy", self.export, True)
        self.panel = QWidget()
        self.panel.setFixedWidth(178)
        rail = QVBoxLayout(self.panel)
        rail.setContentsMargins(0, 0, 5, 0)
        rail.setSpacing(4)
        for group, names in [
            ("VIEW", ["Read"]),
            ("EDIT PDF", ["Select & move", "Edit text", "Add text", "Delete text"]),
            ("MARK UP", ["Highlight", "Add tick", "Remove marks"]),
        ]:
            header = label(group, "group")
            header.setAlignment(Qt.AlignLeft)
            rail.addWidget(header)
            for name in names:
                b = button(name, lambda tool=name: self.select_tool(tool))
                b.setText(name.replace("&", "&&"))
                glyphs = {
                    "Read": "☷",
                    "Select & move": "✥",
                    "Edit text": "✎",
                    "Add text": "T+",
                    "Delete text": "T−",
                    "Highlight": "▰",
                    "Add tick": "✓",
                    "Remove marks": "⊟",
                }
                b.setText(glyphs[name] + "    " + b.text())
                b.setObjectName("tool")
                b.setCheckable(True)
                rail.addWidget(b)
                self.buttons[name] = b
        self.count_label = label("0 selected", "group")
        self.delete_group = button(
            "Delete selection", lambda: self.canvas.select.commit()
        )
        self.delete_group.setObjectName("delete")
        self.copy_group = button("Copy", lambda: self.canvas.select.copy())
        self.paste_group = button("Paste", lambda: self.canvas.select.paste())
        self.copy_group.setToolTip("Copy selected objects (Ctrl+C)")
        self.paste_group.setToolTip("Paste on this page (Ctrl+V)")
        self.clipbar = QWidget()
        cliprow = QHBoxLayout(self.clipbar)
        cliprow.setContentsMargins(0, 0, 0, 0)
        cliprow.addWidget(self.copy_group)
        cliprow.addWidget(self.paste_group)
        for control in [self.count_label, self.clipbar, self.delete_group]:
            rail.addWidget(control)
            control.hide()
        rail.addStretch()
        self.panel.hide()
        self.marktool = self.buttons["Remove marks"]
        self.erase = self.buttons["Delete text"]
        self.findbox = QLineEdit()
        self.findbox.setPlaceholderText("Find in document   Ctrl+F")
        self.findbox.setFixedWidth(210)
        self.findbox.returnPressed.connect(lambda: self.search(1))
        self.findbox.textEdited.connect(self.clear_search)
        self.findbar = QWidget()
        fb = QHBoxLayout(self.findbar)
        fb.setContentsMargins(0, 0, 0, 0)
        for widget in [
            self.findbox,
            button("Previous", lambda: self.search(-1)),
            button("Next", lambda: self.search(1)),
        ]:
            fb.addWidget(widget)
        self.findbar.hide()
        QShortcut(QKeySequence("Esc"), self, activated=self.escape)
        QShortcut(QKeySequence("Ctrl+F"), self, activated=self.focus_search)
        QShortcut(
            QKeySequence("PgDown"),
            self,
            activated=lambda: self.data and self.page(self.n + 1),
        )
        QShortcut(
            QKeySequence("PgUp"),
            self,
            activated=lambda: self.data and self.page(self.n - 1),
        )
        logo = label("")
        logo.setPixmap(self.windowIcon().pixmap(32, 32))
        self.pagesbutton = button("Pages", self.show_pages)
        self.pagesbutton.setCheckable(True)
        self.pagesbutton.hide()
        row(
            v,
            logo,
            label("FolioShift PDF", "brand"),
            button("Open PDF", self.pick),
            self.pagesbutton,
            None,
            self.findbar,
            None,
            self.undo,
            self.redo,
            self.save,
        )
        self.home = QWidget()
        h = QVBoxLayout(self.home)
        h.setSpacing(18)
        h.addStretch()
        h.addWidget(label("READ   /   EDIT   /   MARK UP", "brand"))
        h.addWidget(label("Drop a PDF here", "title"))
        h.addWidget(
            label("Open a document to read, search, edit text or mark up a form.")
        )
        row(h, None, button("Choose a PDF", self.pick, True), None)
        h.addWidget(
            label("Files stay on this computer. Image-only scans require OCR first.")
        )
        h.addStretch()
        v.addWidget(self.home, 1)
        self.view = ReaderView(self)
        self.view.setAlignment(Qt.AlignCenter)
        self.canvas = Canvas(self)
        self.view.setWidget(self.canvas)
        self.edit = InlineEdit(self)
        v.insertWidget(1, self.edit)
        body = QHBoxLayout()
        body.addWidget(self.panel)
        body.addWidget(self.view, 1)
        self.pages = QListWidget()
        self.pages.setFixedWidth(152)
        self.pages.setIconSize(QSize(92, 116))
        self.pages.setSpacing(5)
        self.pages.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.pages.itemClicked.connect(lambda item: self.page(self.pages.row(item)))
        self.pages.verticalScrollBar().valueChanged.connect(self.thumbnails)
        self.pages.hide()
        body.addWidget(self.pages)
        v.addLayout(body, 1)
        self.tools = QWidget()
        bar = QVBoxLayout(self.tools)
        bar.setContentsMargins(0, 0, 0, 0)
        self.num = QSpinBox()
        self.num.setKeyboardTracking(False)
        self.num.editingFinished.connect(self.finish_page_entry)
        self.num.valueChanged.connect(lambda x: self.page(x - 1))
        self.total = label("")
        self.percent = label("")
        row(
            bar,
            None,
            button("‹", lambda: self.page(self.n - 1)),
            self.num,
            self.total,
            button("›", lambda: self.page(self.n + 1)),
            None,
            button("−", lambda: self.zoom(0.8)),
            self.percent,
            button("+", lambda: self.zoom(1.25)),
            button("Fit width", lambda: self.zoom(0)),
            button("Fit page", lambda: self.zoom(-1)),
            None,
        )
        v.addWidget(self.tools)
        self.status = label("")
        v.addWidget(self.status)
        for w in (self.tools, self.view, self.status):
            w.hide()
        for w in (self.undo, self.redo, self.save):
            w.setEnabled(False)
        for key, fn in [
            ("Ctrl+O", self.pick),
            ("Ctrl+S", self.save.click),
            ("Ctrl+Z", self.undo.click),
            ("Ctrl+Y", self.redo.click),
        ]:
            QShortcut(QKeySequence(key), self, activated=fn)

    def keyPressEvent(self, event):
        if self.mode == "Select & move" and event.modifiers() & Qt.ControlModifier:
            if event.key() == Qt.Key_C:
                self.canvas.select.copy()
                return
            if event.key() == Qt.Key_V:
                self.canvas.select.paste()
                return
        super().keyPressEvent(event)

    def show_pages(self):
        self.pages.setVisible(self.pagesbutton.isChecked())
        if self.pagesbutton.isChecked():
            self.pages.scrollToItem(self.pages.item(self.n))
            QTimer.singleShot(0, self.thumbnails)

    def thumbnails(self):
        if not self.pages.isVisible() or self.pages.count() != self.count:
            return
        first = max(0, self.pages.verticalScrollBar().value() // 138 - 2)
        last = min(self.count, first + self.pages.height() // 120 + 8)
        with pdf.open(stream=self.data, filetype="pdf") as doc:
            for i in set(range(first, last)) | {self.n}:
                item = self.pages.item(i)
                if item.icon().isNull():
                    p = doc[i]
                    z = min(92 / p.rect.width, 116 / p.rect.height)
                    pix = p.get_pixmap(matrix=pdf.Matrix(z, z))
                    img = QImage(
                        pix.samples,
                        pix.width,
                        pix.height,
                        pix.stride,
                        QImage.Format_RGB888,
                    ).copy()
                    item.setIcon(QIcon(QPixmap.fromImage(img)))

    def select_tool(self, name):
        if name == "Delete text" and self.edit.selection is not None:
            self.edit.delete_text()
            name = self.mode
        elif not self.edit.apply():
            name = self.mode
        if self.readonly:
            name = "Read"
        self.mode = name
        self.canvas.select.reset()
        self.canvas.select.refresh()
        for control in (self.count_label, self.clipbar, self.delete_group):
            control.setVisible(name == "Select & move")
        if name == "Select & move":
            self.canvas.setFocus()
        for tool, b in self.buttons.items():
            b.setChecked(tool == name)
        self.canvas.hit = self.canvas.markhit = self.canvas.drag = None
        self.canvas.unsetCursor()
        self.edit.setVisible(name in ("Edit text", "Add text"))
        self.instructions()

    def escape(self):
        if not self.data:
            return
        if self.edit.selection is not None:
            self.edit.cancel()
            return
        if self.mode == "Select & move" and self.canvas.select.ids:
            self.canvas.select.reset()
            self.canvas.select.refresh()
            return
        self.clear_search()
        self.findbox.clearFocus()
        self.select_tool("Read")

    def focus_search(self):
        if self.data:
            self.findbox.setFocus()
            self.findbox.selectAll()

    def clear_search(self):
        self.searchkey = None
        self.found = None
        self.canvas.update()

    def search(self, step):
        if not self.edit.apply():
            return
        term = self.findbox.text().strip()
        if not term:
            self.focus_search()
            return
        key = (id(self.data), term)
        if self.searchkey != key:
            with pdf.open(stream=self.data, filetype="pdf") as doc:
                self.results = [
                    (p.number, r * p.rotation_matrix)
                    for p in doc
                    for r in p.search_for(term)
                ]
            self.searchkey = key
            self.index = next(
                (j for j, (n, r) in enumerate(self.results) if n >= self.n), 0
            )
            if step < 0:
                self.index -= 1
        else:
            self.index += step
        if not self.results:
            self.status.setText("No matches found")
            return
        self.index %= len(self.results)
        n, r = self.results[self.index]
        self.page(n)
        r = r * pdf.Matrix(self.scale, self.scale)
        self.found = QRectF(r.x0, r.y0, r.width, r.height)
        self.view.ensureVisible(round(r.x0), round(r.y0), 80, 100)
        self.canvas.update()
        self.status.setText(
            f"Match {self.index + 1} of {len(self.results)}   •   Enter for next   •   Esc to clear"
        )

    def delete_mark(self, k):
        try:
            result = remove_mark(self.data, self.n, self.drawings[k])
        except Exception as e:
            self.status.setText(str(e))
            return
        self.record(self.past)
        self.future.clear()
        self.data = result
        self.render()
        self.status.setText(
            "Mark removed   •   Click another mark or press Esc   •   Ctrl+Z to undo"
        )

    def pick(self):
        path = QFileDialog.getOpenFileName(self, "Open PDF", "", "PDF files (*.pdf)")[0]
        if path:
            self.load(path)

    def discard(self):
        if not self.edit.apply():
            return False
        return (
            self.data is self.saved
            or QMessageBox.question(
                self,
                "Unsaved edits",
                "Discard your unsaved changes?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            == QMessageBox.Yes
        )

    def closeEvent(self, e):
        if not self.discard():
            e.ignore()

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        self.load(e.mimeData().urls()[0].toLocalFile())

    def load(self, path):
        if not self.discard():
            return
        try:
            source = Path(path)
            data = source.read_bytes()
            with pdf.open(stream=data, filetype="pdf") as d:
                if d.needs_pass:
                    raise ValueError(
                        "This PDF requires a password. Open an unlocked copy."
                    )
                if not len(d) or not d.is_pdf:
                    raise ValueError("Choose a valid PDF with pages.")
                readonly = bool(
                    d.get_sigflags() > 0
                    or not d.permissions & pdf.PDF_PERM_MODIFY
                    or d.metadata.get("encryption")
                )
                count = len(d)
                scale = min(1.5, (self.width() - 235) / d[0].rect.width)
                spans(d[0])
            self.canvas.select.clip = None
            self.source = source
            self.data = self.saved = data
            self.past.clear()
            self.future.clear()
            self.n = 0
            self.scale = scale
            self.count = count
            self.num.blockSignals(True)
            self.num.setRange(1, count)
            self.num.blockSignals(False)
            self.total.setText("of " + str(count))
            self.home.hide()
            self.readonly = readonly
            for name, b in self.buttons.items():
                b.setEnabled(name == "Read" or not readonly)
            self.pagesbutton.show()
            self.pages.hide()
            self.pagesbutton.setChecked(False)
            self.pages.clear()
            for i in range(count):
                item = QListWidgetItem(str(i + 1), self.pages)
                item.setSizeHint(QSize(126, 128))
            self.panel.show()
            self.findbar.show()
            self.findbox.clear()
            self.clear_search()
            self.select_tool("Read")
            for w in (self.view, self.tools, self.status):
                w.show()
            self.save.setEnabled(not readonly)
            self.render()
            self.view.verticalScrollBar().setValue(0)
        except Exception as e:
            QMessageBox.warning(self, "Cannot open PDF", str(e))

    def finish_page_entry(self):
        if self.mode == "Select & move" and self.num.hasFocus():
            self.canvas.setFocus()

    def page(self, n):
        if 0 <= n < self.count and n != self.n:
            if not self.edit.apply():
                self.num.setValue(self.n + 1)
                return
            self.n = n
            self.render()
            self.view.verticalScrollBar().setValue(0)

    def zoom(self, f):
        if not self.edit.apply():
            return
        if f == -1:
            self.scale = min(
                (self.view.width() - 10) / self.width_pt,
                (self.view.height() - 10) / self.height_pt,
            )
        else:
            self.scale = (
                self.scale * f if f else (self.view.width() - 26) / self.width_pt
            )
        self.render()

    def record(self, stack):
        stack.append((self.data, self.n))
        while len(stack) > 1 and (
            len(stack) > 20 or sum(len(x[0]) for x in stack) > 150000000
        ):
            stack.pop(0)

    def history(self, a, b):
        if self.edit.selection is not None:
            self.edit.cancel()
            return
        if a:
            self.record(b)
            self.data, self.n = a.pop()
            self.render()

    def render(self):
        with pdf.open(stream=self.data, filetype="pdf") as d:
            page = d[self.n]
            self.found = None
            self.height_pt = page.rect.height
            self.width_pt = page.rect.width
            self.scale = min(
                max(0.15, self.scale), 6, 5000 / max(page.rect.width, page.rect.height)
            )
            m = pdf.Matrix(self.scale, self.scale)
            pix = page.get_pixmap(matrix=m, alpha=False)
            image = QImage(
                pix.samples, pix.width, pix.height, pix.stride, QImage.Format_RGB888
            ).copy()
            self.canvas.hit = None
            self.canvas.setPixmap(QPixmap.fromImage(image))
            self.canvas.setFixedSize(image.size())
            self.items = list(spans(page))
            self.drawings = marks(page)
            self.canvas.targets = []
            self.canvas.markhit = None
            for box, _, _ in self.drawings:
                r = (box + (-0.1, -0.1, 0.1, 0.1)) * page.rotation_matrix * m
                self.canvas.targets.append(
                    QRectF(r.x0, r.y0, r.width, r.height).adjusted(-3, -3, 3, 3)
                )
            self.canvas.boxes = []
            for s in self.items:
                r = pdf.Rect(s["bbox"]) * page.rotation_matrix * m
                self.canvas.boxes.append(QRectF(r.x0, r.y0, r.width, r.height))
            self.view_matrix = page.rotation_matrix * m
            self.canvas.select.load(page, m)
        self.pages.item(self.n).setIcon(QIcon())
        self.pages.setCurrentRow(self.n)
        self.thumbnails()
        self.num.blockSignals(True)
        self.num.setValue(self.n + 1)
        self.num.blockSignals(False)
        self.percent.setText(f"{self.scale * 75:.0f}%")
        self.undo.setEnabled(bool(self.past))
        self.redo.setEnabled(bool(self.future))
        self.instructions()
        self.caption()

    def instructions(self):
        self.canvas.update()
        tips = {
            "Select & move": "Drag a box or Ctrl+click   •   Ctrl+C to copy   •   Ctrl+V to paste   •   Right-click to paste here",
            "Read": "Drag to pan   •   Scroll to turn pages   •   Ctrl+F to find   •   Choose Edit text to make changes",
            "Edit text": "Click text to edit in place   •   Enter to apply   •   Esc to cancel",
            "Delete text": "Click text to delete it   •   Ctrl+Z to undo   •   Esc to read",
            "Add text": "Click a starting point and type   •   Enter to apply",
            "Add tick": "Click to place a tick or click an added tick to remove it   •   Esc to read",
            "Highlight": "Click a text line to toggle its highlight   •   Esc to read",
            "Remove marks": "Click an outlined drawing to remove it   •   Esc to read",
        }
        if getattr(self, "readonly", False):
            self.status.setText(
                "Read only   •   This file has a signature field or editing restrictions"
            )
        else:
            self.status.setText(tips[self.mode])

    def caption(self):
        self.setWindowTitle(
            ("* " if self.saved is not self.data else "")
            + self.source.name
            + "  —  FolioShift PDF"
        )

    def export(self):
        if not self.edit.apply():
            return
        name = self.source.with_name(self.source.stem + " - edited.pdf")
        path = QFileDialog.getSaveFileName(
            self, "Save a copy", str(name), "PDF files (*.pdf)"
        )[0]
        if path:
            try:
                save_copy(self.data, self.source, Path(path))
                self.saved = self.data
                self.caption()
                self.status.setText("Saved   •   " + Path(path).name)
            except Exception as e:
                QMessageBox.warning(self, "Could not save", str(e))


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(style)
    win = Window()
    if sys.argv[1:] == ["--self-test"]:
        with tempfile.TemporaryDirectory() as folder:
            src = Path(folder) / "input.pdf"
            target = Path(folder) / "output.pdf"
            d = pdf.open()
            d.new_page().insert_text((70, 100), "Original")
            d[0].draw_circle((40, 96), 7)
            d.new_page()
            d.save(src)
            d.close()
            win.load(src)
            assert win.mode == "Read"
            win.findbox.setText("Original")
            win.search(1)
            assert win.found is not None
            win.escape()
            win.select_tool("Select & move")
            win.canvas.select.ids = {0, 1}
            win.canvas.select.copy()
            win.page(1)
            win.canvas.select.paste()
            assert len(win.canvas.select.ids) == 2
            win.page(0)
            win.canvas.select.ids = {0, 1}
            win.canvas.select.commit((10, 10))
            assert win.past
            win.undo.click()
            win.marktool.click()
            win.delete_mark(0)
            assert not win.drawings
            win.escape()
            win.select_tool("Edit text")
            win.edit.start(0)
            win.edit.line.setText("Edited")
            win.edit.apply()
            win.edit.start(0)
            win.erase.click()
            assert not win.items
            win.undo.click()
            win.select_tool("Highlight")
            win.data = place(win.data, 0, "Highlight", (70, 100), win.items[0]["bbox"])
            win.data = place(win.data, 0, "Add tick", (40, 96))
            win.select_tool("Read")
            save_copy(win.data, src, target)
            with pdf.open(target) as check:
                assert len(list(check[0].annots())) == 2
                assert check[0].search_for("Edited") and not check[0].search_for(
                    "Original"
                )
        sys.exit(0)
    win.show()
    if len(sys.argv) > 1:
        QTimer.singleShot(0, lambda: win.load(sys.argv[1]))
    sys.exit(app.exec())
