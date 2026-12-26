import json
import sys

from PySide6.QtCore import QEvent, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QIcon,
    QImage,
    QKeySequence,
    QPainter,
    QPen,
    QPixmap,
    QShortcut,
)
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

import document_tools as docs
import engine
from actions import Actions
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
from form_fields import locked
from interactions import Selection
from studio import stylesheet
from workspace_ui import fit_header, setup

style = stylesheet()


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
        family = self.family.currentText()
        if engine.is_myanmar(self.line.text()):
            family = "Myanmar Text"
            if (
                self.family.findText(family) >= 0
                and self.family.currentText() != family
            ):
                self.family.setCurrentText(family)
        font = QFont(family)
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

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if getattr(self.win, "data", None) and self.win.fit_mode is not None:
            self.win.fit_timer.start(0)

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

    def event(self, e):
        if self.win.mode == "Fill form" and e.type() == QEvent.KeyPress:
            if e.key() in (Qt.Key_Tab, Qt.Key_Backtab) and self.win.fields:
                w = self.win
                backward = e.key() == Qt.Key_Backtab or bool(
                    e.modifiers() & Qt.ShiftModifier
                )
                i = w.field_index
                if i < 0 and backward:
                    i = 0
                for _ in range(len(w.fields)):
                    i += -1 if backward else 1
                    if not 0 <= i < len(w.fields):
                        w.field_index = -1
                        self.update()
                        return super().event(e)
                    if not w.fields[i][1]:
                        w.field_index = i
                        pt = w.fields[i][0].center()
                        w.view.ensureVisible(round(pt.x()), round(pt.y()), 80, 80)
                        self.update()
                        return True
            if (
                e.key() in (Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter)
                and self.win.field_index >= 0
            ):
                pt = self.win.fields[self.win.field_index][0].center() / self.win.scale
                self.win.click_tool("Fill form", (pt.x(), pt.y()))
                return True
        return super().event(e)

    def contextMenuEvent(self, event):
        if self.win.mode == "Read":
            menu = QMenu(self)
            pt = event.pos()
            k = next((i for i, r in enumerate(self.boxes) if r.contains(pt)), None)
            line = menu.addAction("Copy text")
            line.setEnabled(k is not None and self.win.copy_allowed)
            whole = menu.addAction("Copy page text")
            whole.setEnabled(self.win.copy_allowed and bool(self.win.items))
            action = menu.exec(event.globalPos())
            if action is line and k is not None and self.win.copy_allowed:
                QApplication.clipboard().setText(self.win.items[k]["text"])
            elif action is whole and self.win.copy_allowed:
                with pdf.open(stream=self.win.data, filetype="pdf") as d:
                    QApplication.clipboard().setText(d[self.win.n].get_text(sort=True))
            return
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
        if self.win.pending_sign and e.key() in (
            Qt.Key_Plus,
            Qt.Key_Equal,
            Qt.Key_Minus,
        ):
            self.win.pending_sign.resize(1 / 1.1 if e.key() == Qt.Key_Minus else 1.1)
            self.win.instructions()
            return
        if self.win.mode == "Select & move" and self.select.key(e):
            return
        super().keyPressEvent(e)

    def mouseMoveEvent(self, e):
        if self.win.mode == "Select & move":
            return self.select.move(e)
        self.markhit = None
        if self.win.pending_sign:
            self.win.pending_sign.position = e.position()
            self.update()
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
        if self.win.mode in (
            "Add text",
            "Add tick",
            "Sign",
            "Comment",
            "Fill form",
            "Image",
        ):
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
        if self.win.pending_sign:
            self.win.pending_sign.position = None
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
            xy = pdf.Point(
                e.position().x() / self.win.scale, e.position().y() / self.win.scale
            )
            for r, dest in self.win.internal_links:
                if xy in r:
                    self.win.page(dest)
                    return
            self.drag = e.globalPosition()
            self.setCursor(Qt.ClosedHandCursor)
            return
        if mode == "Add text":
            self.win.edit.start(-1, e.position().toPoint())
            return
        if mode in (
            "Add tick",
            "Fill form",
            "Comment",
            "Underline",
            "Strikeout",
            "Image",
            "Sign",
        ):
            xy = (e.position().x() / self.win.scale, e.position().y() / self.win.scale)
            if mode == "Fill form":
                self.win.field_index = next(
                    (
                        i
                        for i, (rect, _) in enumerate(self.win.fields)
                        if rect.contains(e.position())
                    ),
                    -1,
                )
                self.setFocus()
                self.update()
            self.win.click_tool(mode, xy)
            return
        if mode == "Highlight":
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
        if self.win.found is not None:
            painter = QPainter(self)
            painter.setBrush(QColor(255, 177, 0, 95))
            painter.setPen(QColor("#bf7900"))
            painter.drawRect(self.win.found)
            painter.end()
        if self.win.pending_sign:
            return self.win.pending_sign.paint(self, self.win.scale)
        if self.win.mode == "Select & move":
            return self.select.paint()
        if self.win.mode == "Fill form":
            painter = QPainter(self)
            for i, (rect, disabled) in enumerate(self.win.fields):
                color = QColor("#697c95" if disabled else "#08695f")
                painter.setPen(QPen(color, 2 if i == self.win.field_index else 1))
                color.setAlpha(28)
                painter.setBrush(color)
                painter.drawRoundedRect(rect, 2, 2)
            painter.end()
            return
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


class Window(Actions, QWidget):
    def __init__(self):
        super().__init__()
        setup(self, label, button, Canvas, ReaderView, InlineEdit)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "controls"):
            fit_header(self)
            if (
                self.panel.isVisible()
                and event.size().height() < event.oldSize().height()
            ):
                self.panel.ensureWidgetVisible(self.buttons[self.mode], 0, 12)

    def recent_menu(self):
        if not self.workspace:
            return
        m = QMenu(self)
        for path in self.workspace.recents:
            m.addAction(str(path).replace("&", "&&")).setData(str(path))
        m.addSeparator()
        clear = m.addAction("Clear this session's history")
        sel = m.exec(self.recent.mapToGlobal(self.recent.rect().bottomLeft()))
        if sel is clear:
            self.workspace.recents.clear()
            self.recent.hide()
        elif sel:
            self.route_open(sel.data())

    def navigate(self):
        if not self.data or not self.edit.apply():
            return
        menu = QMenu(self)
        with pdf.open(stream=self.data, filetype="pdf") as doc:
            for level, title, num in doc.get_toc():
                if num > 0:
                    text = "  " * min(level - 1, 5) + title.replace("&", "&&")
                    menu.addAction(text).setData((num - 1, None))
            if menu.isEmpty():
                menu.addAction("No bookmarks").setEnabled(False)
            menu.addSeparator()
            notes = 0
            for page in doc:
                for annot in page.annots():
                    note = annot.info.get("content", "")
                    if note:
                        title = self.fontMetrics().elidedText(
                            note.replace("\n", " "), Qt.ElideRight, 320
                        )
                        menu.addAction(
                            f"Page {page.number + 1} · " + title.replace("&", "&&")
                        ).setData((page.number, note))
                        notes += 1
            if not notes:
                menu.addAction("No comments").setEnabled(False)
        choice = menu.exec(self.browse.mapToGlobal(self.browse.rect().bottomLeft()))
        if choice:
            n, note = choice.data()
            self.page(n)
            if note:
                box = QMessageBox(self)
                box.setWindowTitle(f"Comment · Page {n + 1}")
                box.setTextFormat(Qt.PlainText)
                box.setText(note)
                box.exec()

    def toggle_panel(self):
        self.panel.setVisible(self.panel.isHidden())

    def open_copy(self):
        if self.last_copy:
            self.route_open(self.last_copy)

    def route_open(self, path, initial=None, inputs=()):
        if self.workspace:
            self.workspace.open_doc(path, initial, inputs)
        else:
            self.load(path, initial, inputs)

    def refit(self):
        if not self.data or self.fit_mode is None or self.edit.selection is not None:
            return
        width = self.view.width() - 22
        height = self.view.height() - 12
        scale = (
            width / self.width_pt
            if self.fit_mode == 0
            else min(width / self.width_pt, height / self.height_pt)
        )
        scale = max(0.15, min(scale, 6, 5000 / max(self.width_pt, self.height_pt)))
        if abs(scale - self.scale) > 0.0001:
            self.scale = scale
            self.render()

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
        self.fit_timer.start(0)
        if self.pagesbutton.isChecked():
            self.pages.scrollToItem(self.pages.item(self.n))
            QTimer.singleShot(0, self.thumbnails)

    def thumbnails(self):
        if not self.pages.isVisible() or self.pages.count() != self.count:
            return
        if not self.count:
            return
        stride = self.pages.item(0).sizeHint().height() + 2 * self.pages.spacing()
        first = max(0, self.pages.verticalScrollBar().value() // stride - 2)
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
                    self.cached_icons.add(i)

    def select_tool(self, name):
        if name == "Delete text" and self.edit.selection is not None:
            self.edit.delete_text()
            name = self.mode
        elif not self.edit.apply():
            for tool, b in self.buttons.items():
                b.setChecked(tool == self.mode)
            return
        if self.readonly:
            name = "Read"
        self.mode = name
        if name != "Sign":
            self.pending_sign = None
        self.canvas.select.reset()
        self.canvas.select.refresh()
        for control in (self.count_label, self.clipbar, self.delete_group):
            control.setVisible(name == "Select & move")
        if name in ("Select & move", "Fill form", "Read"):
            self.canvas.setFocus()
        for tool, b in self.buttons.items():
            b.setChecked(tool == name)
        self.canvas.hit = self.canvas.markhit = self.canvas.drag = None
        self.canvas.unsetCursor()
        self.edit.setVisible(name in ("Edit text", "Add text"))
        if self.panel.isVisible():
            self.panel.ensureWidgetVisible(self.buttons[name], 0, 16)
        self.instructions()

    def escape(self):
        if not self.data:
            return
        if self.pending_sign:
            self.select_tool("Read")
            return
        if self.worker is not None:
            self.clear_search()
            self.status.setText("Search cancelled")
            return
        if self.edit.selection is not None:
            self.edit.cancel()
            return
        if self.findbox.hasFocus():
            self.clear_search()
            self.findbox.clear()
            self.canvas.setFocus()
            self.instructions()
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
        self.cancel_worker()
        self.searchkey = None
        self.hit_rect = None
        self.found = None
        self.canvas.update()

    def search(self, step):
        if self.placing_signature():
            return
        if not self.edit.apply():
            return
        term = self.findbox.text().strip()
        if not term:
            self.focus_search()
            return
        key = (id(self.data), term)
        if self.searchkey != key:
            if self.count >= 40:
                return self.start_search(term, step, key)
            try:
                hits = docs.find_hits(self.data, term)
            except Exception as e:
                self.status.setText(str(e))
                return
            return self.use_hits(hits, step, key)
        self.index += step
        self.show_hit()

    def use_hits(self, hits, step, key):
        self.results = [(n, pdf.Rect(r)) for n, r in hits]
        self.searchkey = key
        self.index = next(
            (j for j, (n, r) in enumerate(self.results) if n >= self.n), 0
        )
        if step < 0:
            self.index -= 1
        self.show_hit()

    def show_hit(self):

        if not self.results:
            self.status.setText("No matches found")
            return
        self.index %= len(self.results)
        n, r = self.results[self.index]
        self.page(n)
        self.hit_rect = (n, r)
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
            self.route_open(path)

    def discard(self):
        if not self.edit.apply():
            return False
        if self.data is self.saved:
            return True
        choice = QMessageBox.question(
            self,
            "Unsaved changes",
            f"Save a copy of {self.source.name} before closing?",
            QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel,
            QMessageBox.Save,
        )
        if choice == QMessageBox.Save:
            return bool(self.export())
        return choice == QMessageBox.Discard

    def closeEvent(self, e):
        if not self.discard():
            e.ignore()
        else:
            self.cancel_worker()

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        for url in e.mimeData().urls():
            if url.isLocalFile():
                self.route_open(url.toLocalFile())

    def load(self, path, initial=None, inputs=()):
        if not self.discard():
            return
        try:
            source = Path(path)
            data = initial if initial is not None else source.read_bytes()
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
                self.copy_allowed = bool(d.permissions & pdf.PDF_PERM_COPY)
                self.print_allowed = bool(d.permissions & pdf.PDF_PERM_PRINT)
                count = len(d)
                scale = min(1.5, (self.width() - 235) / d[0].rect.width)
                list(spans(d[0]))
            self.canvas.select.clip = None
            self.source = source
            self.input_paths = (
                {Path(path) for path in inputs} if initial is not None else {source}
            )
            self.data = data
            self.last_copy = None
            self.copy_info.hide()
            self.fit_mode = 0
            self.saved = data if initial is None else None
            self.current_doc = None
            self.field_index = -1
            self.past.clear()
            self.future.clear()
            self.n = 0
            self.scale = scale
            self.count = count
            self.home.hide()
            fit_header(self)
            self.readonly = readonly
            for name, b in self.buttons.items():
                b.setEnabled(name == "Read" or not readonly)
            for widget in self.controls:
                widget.show()
            self.printbutton.setEnabled(self.print_allowed)
            self.organizer.setEnabled(not readonly)
            self.convert.setEnabled(not readonly)
            self.pages.setDragEnabled(not readonly)
            self.pages.hide()
            self.pagesbutton.setChecked(False)
            self.pages.clear()

            self.findbox.clear()
            self.clear_search()
            self.select_tool("Read")
            for w in (self.view, self.tools, self.status):
                w.show()
            self.save.setEnabled(not readonly)
            self.render()
            self.view.verticalScrollBar().setValue(0)
            self.fit_timer.start(0)
            self.canvas.setFocus()
            return True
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
            self.field_index = -1
            self.render()
            self.view.verticalScrollBar().setValue(0)

    def zoom(self, f):
        if not self.edit.apply():
            return
        if f in (-1, 0):
            self.fit_mode = f
            self.refit()
        else:
            self.fit_mode = None
            xbar, ybar = self.view.horizontalScrollBar(), self.view.verticalScrollBar()
            center_x = (xbar.value() + self.view.viewport().width() / 2) / self.scale
            center_y = (ybar.value() + self.view.viewport().height() / 2) / self.scale
            self.scale *= f
            self.render()
            xbar.setValue(
                round(center_x * self.scale - self.view.viewport().width() / 2)
            )
            ybar.setValue(
                round(center_y * self.scale - self.view.viewport().height() / 2)
            )

    def record(self, stack):
        stack.append((self.data, self.n))
        while len(stack) > 1 and (
            len(stack) > 20 or sum(len(x[0]) for x in stack) > 150000000
        ):
            stack.pop(0)

    def history(self, a, b):
        if self.placing_signature():
            return
        if self.edit.selection is not None:
            self.edit.cancel()
            return
        if a:
            self.record(b)
            self.data, self.n = a.pop()
            self.render()

    def render(self):
        same_doc = self.data is self.current_doc
        same_page = same_doc and self.last_page == self.n
        old_ids = self.canvas.select.ids.copy() if same_page else set()
        if not same_doc:
            self.clear_search()
            self.current_doc = self.data
            for i in getattr(self, "cached_icons", set()):
                if i < self.pages.count():
                    self.pages.item(i).setIcon(QIcon())
            self.cached_icons = set()
        self.last_page = self.n
        with pdf.open(stream=self.data, filetype="pdf") as d:
            if self.pages.count() != len(d):
                self.count = len(d)
                self.pages.blockSignals(True)
                self.pages.clear()
                for i in range(self.count):
                    item = QListWidgetItem(str(i + 1), self.pages)
                    item.setSizeHint(QSize(116, 128))
                self.pages.blockSignals(False)
                self.num.blockSignals(True)
                self.num.setRange(1, self.count)
                self.num.blockSignals(False)
                self.total.setText("of " + str(self.count))
            page = d[self.n]
            self.found = None
            self.height_pt = page.rect.height
            self.width_pt = page.rect.width
            self.scale = min(
                max(0.15, self.scale), 6, 5000 / max(page.rect.width, page.rect.height)
            )
            m = pdf.Matrix(self.scale, self.scale)
            if self.hit_rect and self.hit_rect[0] == self.n:
                r = self.hit_rect[1] * m
                self.found = QRectF(r.x0, r.y0, r.width, r.height)
            dpr = self.devicePixelRatioF()
            factor = min(
                dpr, 6400 / (self.scale * max(page.rect.width, page.rect.height))
            )
            pix = page.get_pixmap(
                matrix=pdf.Matrix(self.scale * factor, self.scale * factor), alpha=False
            )
            image = QImage(
                pix.samples, pix.width, pix.height, pix.stride, QImage.Format_RGB888
            ).copy()
            self.canvas.hit = None
            image.setDevicePixelRatio(factor)
            self.canvas.setPixmap(QPixmap.fromImage(image))
            self.canvas.setFixedSize(
                round(pix.width / factor), round(pix.height / factor)
            )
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
            self.internal_links = [
                (l["from"], l["page"])
                for l in page.get_links()
                if l["kind"] == pdf.LINK_GOTO and l.get("page", -1) >= 0
            ]
            fields = []
            for field in page.widgets():
                r = field.rect * self.view_matrix
                fields.append((QRectF(r.x0, r.y0, r.width, r.height), locked(d, field)))
            self.fields = sorted(fields, key=lambda f: (round(f[0].top()), f[0].left()))
            if self.field_index >= len(fields):
                self.field_index = -1
            self.canvas.select.load(page, m)
            if old_ids:
                self.canvas.select.ids = {
                    i for i in old_ids if i < len(self.canvas.select.objects)
                }
                self.canvas.select.refresh()
        if not same_page:
            self.fit_timer.start(0)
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
        if self.mode == "Sign" and self.pending_sign:
            self.status.setText(
                f"{self.pending_sign.size:.0f} pt  •  Click the top left to place  •  + / − resize  •  Esc to cancel"
            )
            return
        tips = {
            "Fill form": "Click a highlighted field  •  Tab to move  •  Space or Enter to fill",
            "Comment": "Click anywhere to add a sticky note",
            "Sign": "Click to place a handwritten mark  •  No certificate will be applied",
            "Image": "Click the top left corner for an image",
            "Underline": "Click text to underline it  •  Ctrl+Z to undo",
            "Strikeout": "Click text to strike it out  •  Ctrl+Z to undo",
            "Select & move": "Drag a box or Ctrl+click   •   Ctrl+C to copy   •   Ctrl+V to paste   •   Right-click to paste here",
            "Read": "Drag to pan   •   Scroll to turn pages   •   Ctrl+F to find   •   Choose Edit text to make changes",
            "Edit text": "Click text to edit in place   •   Enter to apply   •   Esc to cancel",
            "Delete text": "Click text to delete it   •   Ctrl+Z to undo   •   Esc to read",
            "Add text": "Click a starting point and type   •   Enter to apply",
            "Add tick": "Click a checkbox to toggle its value  •  Click flat paper to draw a tick",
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
        dirty = self.saved is not self.data
        self.doc_name.setText(("Unsaved  ·  " if dirty else "") + self.source.name)
        self.doc_name.setToolTip(str(self.source))
        if self.last_copy:
            self.copy_info.setText(
                self.fontMetrics().elidedText(
                    "Open · " + self.last_copy.name, Qt.ElideMiddle, 141
                )
            )
            self.copy_info.setToolTip("Open saved copy: " + str(self.last_copy))
            self.copy_info.show()
        self.setWindowTitle(
            ("* " if self.saved is not self.data else "")
            + self.source.name
            + "  —  FolioShift PDF"
        )

    def export(self):
        if self.placing_signature():
            return
        if not self.data or self.readonly or not self.edit.apply():
            return
        name = self.source.with_name(self.source.stem + " - edited.pdf")
        path = QFileDialog.getSaveFileName(
            self, "Save a copy", str(name), "PDF files (*.pdf)"
        )[0]
        if path:
            try:
                self.protect_inputs(Path(path))
                save_copy(self.data, self.source, Path(path))
                self.saved = self.data
                self.last_copy = Path(path)
                self.caption()
                self.status.setText("Saved   •   " + Path(path).name)
                return True
            except Exception as e:
                QMessageBox.warning(self, "Could not save", str(e))


class Workspace(QTabWidget):
    """Each tab owns its input bytes, undo stack and background search."""

    def __init__(self):
        super().__init__()
        self.recents = []
        self.setDocumentMode(True)
        self.setTabsClosable(True)
        self.setMovable(True)
        self.setTabBarAutoHide(True)
        self.tabCloseRequested.connect(self.close_tab)
        self.currentChanged.connect(self.sync_title)
        self.home()
        self.setWindowIcon(self.widget(0).windowIcon())
        available = self.screen().availableGeometry()
        self.resize(
            min(1210, available.width() - 32), min(790, available.height() - 64)
        )
        QShortcut(QKeySequence("Ctrl+T"), self, activated=self.home)
        QShortcut(
            QKeySequence("Ctrl+W"),
            self,
            activated=lambda: self.close_tab(self.currentIndex()),
        )

    def home(self):
        for i in range(self.count()):
            if not self.widget(i).data:
                self.setCurrentIndex(i)
                self.widget(i).recent.setVisible(bool(self.recents))
                return self.widget(i)
        view = Window()
        view.workspace = self
        view.recent.setVisible(bool(self.recents))
        view.windowTitleChanged.connect(lambda _t: self.sync_title())
        self.addTab(view, "Home")
        self.setCurrentWidget(view)
        return view

    def sync_title(self, *_):
        for i in range(self.count()):
            view = self.widget(i)
            if view.data:
                name = ("* " if view.data is not view.saved else "") + view.source.name
                self.setTabText(
                    i,
                    self.fontMetrics()
                    .elidedText(name, Qt.ElideMiddle, 200)
                    .replace("&", "&&"),
                )
                self.setTabToolTip(i, str(view.source))
        if self.currentWidget():
            self.setWindowTitle(self.currentWidget().windowTitle())

    def open_doc(self, path, initial=None, inputs=()):
        view = self.home()
        if view.load(path, initial, inputs) and initial is None:
            self.recents = [Path(path)] + [x for x in self.recents if x != Path(path)][
                :7
            ]
        self.sync_title()

    def close_tab(self, i):
        view = self.widget(i)
        if view is None or not view.discard():
            return
        view.cancel_worker()
        self.removeTab(i)
        view.deleteLater()
        if not self.count():
            self.home()

    def closeEvent(self, event):
        for i in range(self.count()):
            view = self.widget(i)
            if view.data is not view.saved or view.edit.selection is not None:
                self.setCurrentIndex(i)
                if not view.discard():
                    event.ignore()
                    return
        for i in range(self.count()):
            self.widget(i).cancel_worker()
        event.accept()


def find_worker():
    # QProcess supplies anonymous pipes even in a windowed Windows build.
    if sys.stdin is None or sys.stdout is None:
        import ctypes
        import msvcrt
        import os

        get_handle = ctypes.windll.kernel32.GetStdHandle
        get_handle.restype = ctypes.c_void_p
        src = os.fdopen(
            msvcrt.open_osfhandle(get_handle(-10), os.O_RDONLY | os.O_BINARY), "rb"
        )
        dst = os.fdopen(
            msvcrt.open_osfhandle(get_handle(-11), os.O_WRONLY | os.O_BINARY), "wb"
        )
    else:
        src, dst = sys.stdin.buffer, sys.stdout.buffer
    term = json.loads(src.readline())
    hits = docs.find_hits(src.read(), term)
    dst.write(b"FOLIO_RESULTS:" + json.dumps(hits).encode())
    dst.flush()


if __name__ == "__main__":
    if sys.argv[1:] == ["--find-worker"]:
        find_worker()
        sys.exit(0)
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(style)
    if sys.argv[1:] == ["--self-test"]:
        win = Window()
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
            win.saved = win.data
            assert win.load(target)
            win.select_tool("Add text")
            phrase = "မြန်မာစာ"
            win.record_data(
                place(
                    win.data,
                    1,
                    "Add text",
                    (65, 120),
                    (phrase, "Myanmar Text", 14, False, False, "#142d52", False),
                )
            )
            win.apply_organize("blank")
            assert win.count == 3
            win.undo.click()
            assert win.count == 2
            out = Path(folder) / "myanmar.pdf"
            save_copy(win.data, target, out)
            with pdf.open(out) as check:
                assert check[1].search_for(phrase)

            # Exercise the bundled decoders, transparency and PDF insertion.
            from PIL import Image, ImageDraw
            from signature_ui import SignatureDialog
            from signature_preview import SignaturePreview

            sig = SignatureDialog(win)
            test_image = Image.new("RGB", (160, 80), "white")
            ImageDraw.Draw(test_image).line(
                [(25, 51), (85, 21), (116, 55)], fill="#153478", width=4
            )
            for fmt in ("png", "jpg", "bmp", "webp"):
                path = Path(folder) / ("mark." + fmt)
                test_image.save(path)
                assert sig.open_image(path)
            sig.auto.click()
            assert sig.model.image.getpixel((0, 0))[3] == 0
            sig.model.select("Box", [(16, 10), (139, 68)])
            sig.refresh()
            sig.tool_buttons["Crop"].click()
            sig.apply_crop_button.click()
            assert sig.model.image.size == (124, 59) and not sig.trim.isChecked()
            sig.use.click()
            win.pending_sign = SignaturePreview(sig.mark)
            win.select_tool("Sign")
            win.click_tool("Sign", (70, 220))
            assert win.pending_sign is None and win.mode == "Read"
            signed = Path(folder) / "visual-mark.pdf"
            save_copy(win.data, target, signed)
            with pdf.open(signed) as check:
                assert any(
                    img[1] and img[2:4] == (124, 59)
                    for img in check[win.n].get_images()
                )

            from about import documents
            from time import monotonic, sleep

            docs_to_check = documents()
            assert len(docs_to_check) >= 10
            for doc_path in docs_to_check.values():
                assert doc_path.read_text(encoding="utf-8-sig").strip()
            # Run a real Qt child search, including from a one-file bootloader.
            volume = Path(folder) / "many.pdf"
            with pdf.open() as check:
                for n in range(42):
                    check.new_page().insert_text((60, 90), f"Example {n}")
                check.save(volume)
            win.saved = win.data
            assert win.load(volume)
            win.findbox.setText("Example")
            win.search(1)
            deadline = monotonic() + 30
            while win.worker is not None and monotonic() < deadline:
                app.processEvents()
                sleep(0.01)
            assert (
                win.worker is None and len(win.results) == 42 and win.found is not None
            )
        sys.exit(0)
    win = Workspace()
    win.show()
    for path in sys.argv[1:]:
        QTimer.singleShot(0, lambda path=path: win.open_doc(path))
    sys.exit(app.exec())
