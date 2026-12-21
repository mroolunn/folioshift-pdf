"""Pointer and keyboard interaction for mixed selections."""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QApplication

from engine import pdf
from selection import inventory, transform


class Selection:
    def __init__(self, canvas):
        self.canvas = canvas
        self.win = canvas.win
        self.objects = []
        self.rects = []
        self.reset()

    def reset(self):
        self.ids = set()
        self.origin = None
        self.offset = QPointF()
        self.rubber = None
        self.moving = False
        self.hover = None
        self.canvas.update()

    def load(self, page, m):
        self.reset()
        matrix = page.rotation_matrix * m
        self.objects = inventory(page, self.win.items)
        self.rects = []
        for obj in self.objects:
            r = obj.rect * matrix
            self.rects.append(QRectF(r.x0, r.y0, r.width, r.height))
        self.refresh()

    def refresh(self):
        self.win.delete_group.setEnabled(bool(self.ids))
        self.win.count_label.setText(f"{len(self.ids)} selected")
        self.canvas.update()

    def at(self, pos):
        return next(
            (
                i
                for i, r in enumerate(self.rects)
                if r.adjusted(-2, -2, 2, 2).contains(pos)
            ),
            None,
        )

    def press(self, e):
        self.canvas.setFocus()
        self.origin = e.position()
        hit = self.at(self.origin)
        multi = e.modifiers() & (Qt.ControlModifier | Qt.ShiftModifier)
        if hit is not None:
            if multi:
                self.ids.symmetric_difference_update({hit})
            elif hit not in self.ids:
                self.ids = {hit}
            self.moving = hit in self.ids
        else:
            if not multi:
                self.ids.clear()
            self.base = self.ids.copy()
            self.rubber = QRectF(self.origin, self.origin)
        self.refresh()

    def move(self, e):
        pos = e.position()
        self.hover = self.at(pos)
        self.canvas.setCursor(
            Qt.SizeAllCursor if self.hover in self.ids else Qt.CrossCursor
        )
        if self.origin is not None:
            if self.moving:
                self.offset = pos - self.origin
            elif self.rubber is not None:
                self.rubber = QRectF(self.origin, pos).normalized()
                self.ids = self.base | {
                    i for i, r in enumerate(self.rects) if self.rubber.intersects(r)
                }
        self.refresh()

    def release(self, e):
        if self.origin is None:
            return
        self.move(e)
        diff = self.offset
        self.origin = self.rubber = None
        self.offset = QPointF()
        self.moving = False
        if diff.manhattanLength() > 3:
            self.commit((diff.x() / self.win.scale, diff.y() / self.win.scale))
        self.refresh()

    def commit(self, move=None):
        w = self.win
        if not self.ids or w.readonly or w.mode != "Select & move":
            return
        objects = [self.objects[i] for i in sorted(self.ids)]
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            result = transform(w.data, w.n, objects, move)
        except Exception as err:
            w.status.setText(str(err))
            return
        finally:
            QApplication.restoreOverrideCursor()
        w.record(w.past)
        w.future.clear()
        w.data = result
        w.render()
        if move:
            dx, dy = move
            for obj in objects:
                target = obj.rect * w.view_matrix
                target = target.tl + pdf.Point(dx, dy) * w.scale
                nearest = min(
                    (
                        (abs(r.x() - target.x) + abs(r.y() - target.y), i)
                        for i, r in enumerate(self.rects)
                        if self.objects[i].kind == obj.kind and i not in self.ids
                    ),
                    default=(99, None),
                )
                if nearest[0] < 5:
                    self.ids.add(nearest[1])
        self.refresh()
        w.status.setText(
            f"{len(objects)} objects {'moved' if move else 'deleted'}   •   Ctrl+Z to undo"
        )
        self.canvas.setFocus()

    def key(self, e):
        key = e.key()
        if key in (Qt.Key_Delete, Qt.Key_Backspace):
            self.commit()
        elif key == Qt.Key_A and e.modifiers() & Qt.ControlModifier:
            self.ids = set(range(len(self.objects)))
            self.refresh()
        elif key in (Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down):
            step = 10 if e.modifiers() & Qt.ShiftModifier else 1
            self.commit(
                {
                    Qt.Key_Left: (-step, 0),
                    Qt.Key_Right: (step, 0),
                    Qt.Key_Up: (0, -step),
                    Qt.Key_Down: (0, step),
                }[key]
            )
        else:
            return False
        return True

    def paint(self):
        painter = QPainter(self.canvas)
        if self.moving and self.offset.manhattanLength() > 3:
            painter.setOpacity(0.78)
            for i in self.ids:
                r = self.rects[i].adjusted(-1, -1, 1, 1)
                painter.drawPixmap(r.translated(self.offset), self.canvas.pixmap(), r)
            painter.setOpacity(1)
        painter.setPen(QPen(QColor("#205bda"), 1.4))
        painter.setBrush(QColor(32, 94, 244, 39))
        for i in self.ids:
            painter.drawRect(
                self.rects[i].translated(self.offset).adjusted(-1, -1, 1, 1)
            )
        painter.setPen(QPen(QColor("#095bd5"), 1, Qt.DashLine))
        if self.rubber is not None:
            painter.drawRect(self.rubber)
        elif self.hover is not None and not self.moving:
            painter.drawRect(self.rects[self.hover])
        painter.end()
