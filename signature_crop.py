"""A non-destructive crop frame, stored in image pixels at every zoom level."""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainterPath, QPen


class CropFrame:
    def __init__(self, box=None):
        self.box = box  # Pillow-style bounds, excluding the right and bottom edge.
        self.drag = None

    def rect(self, target, size):
        if not self.box:
            return QRectF()
        l, t, r, b = self.box
        sx, sy = target.width() / size[0], target.height() / size[1]
        return QRectF(
            target.left() + l * sx, target.top() + t * sy, (r - l) * sx, (b - t) * sy
        )

    def hit(self, pos, target, size):
        if not self.box:
            return "new"
        rect = self.rect(target, size)
        if not rect.adjusted(-7, -7, 7, 7).contains(pos):
            return "new"
        dx = pos.x() - rect.center().x()
        dy = pos.y() - rect.center().y()
        edge = ""
        if abs(abs(dy) - rect.height() / 2) <= 7:
            edge += "n" if dy < 0 else "s"
        if abs(abs(dx) - rect.width() / 2) <= 7:
            edge += "w" if dx < 0 else "e"
        return edge or "move"

    def cursor(self, pos, target, size):
        action = self.drag[0] if self.drag else self.hit(pos, target, size)
        if action == "new":
            return Qt.CrossCursor
        if action == "move":
            return Qt.SizeAllCursor
        if action in ("nw", "se"):
            return Qt.SizeFDiagCursor
        if action in ("ne", "sw"):
            return Qt.SizeBDiagCursor
        return Qt.SizeHorCursor if action in ("e", "w") else Qt.SizeVerCursor

    def begin(self, pos, pixel, target, size):
        action = self.hit(pos, target, size)
        if action == "new" and not target.contains(pos):
            return False
        self.drag = (action, pixel, self.box)
        return True

    def update(self, pixel, size):
        if not self.drag:
            return
        action, (x0, y0), start = self.drag
        x, y = pixel
        w, h = size
        if action == "new":
            # A tap outside an existing frame should not erase that frame.
            self.box = (
                (min(x0, x), min(y0, y), max(x0, x) + 1, max(y0, y) + 1)
                if x != x0 and y != y0
                else start
            )
            return
        l, t, r, b = start
        dx, dy = x - x0, y - y0
        if action == "move":
            dx = max(-l, min(w - r, dx))
            dy = max(-t, min(h - b, dy))
            self.box = (l + dx, t + dy, r + dx, b + dy)
            return
        # Pixel indices stop at w-1/h-1, but a frame's far edges are
        # exclusive. Snap all handles to the boundary when dragged to it.
        if "w" in action:
            l = 0 if x == 0 and dx < 0 else max(0, min(r - 1, l + dx))
        if "e" in action:
            r = w if x == w - 1 and dx > 0 else min(w, max(l + 1, r + dx))
        if "n" in action:
            t = 0 if y == 0 and dy < 0 else max(0, min(b - 1, t + dy))
        if "s" in action:
            b = h if y == h - 1 and dy > 0 else min(h, max(t + 1, b + dy))
        self.box = (l, t, r, b)

    def paint(self, painter, target, size):
        if not self.box:
            return
        painter.save()
        area = self.rect(target, size)
        shadow = QPainterPath()
        shadow.setFillRule(Qt.OddEvenFill)
        shadow.addRect(target)
        shadow.addRect(area)
        painter.fillPath(shadow, QColor(10, 29, 49, 147))
        painter.setClipRect(area)
        if area.width() > 55 and area.height() > 55:
            for n in (1, 2):
                x = area.left() + area.width() * n / 3
                y = area.top() + area.height() * n / 3
                for color, width in (
                    (QColor(0, 30, 45, 75), 1.5),
                    (QColor(255, 255, 255, 210), 0.8),
                ):
                    painter.setPen(QPen(color, width))
                    painter.drawLine(QPointF(x, area.top()), QPointF(x, area.bottom()))
                    painter.drawLine(QPointF(area.left(), y), QPointF(area.right(), y))
        painter.setClipping(False)
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(Qt.white, 3))
        painter.drawRect(area)
        painter.setPen(QPen(QColor("#08695f"), 1.6))
        painter.drawRect(area)
        painter.setBrush(Qt.white)
        for x in (area.left(), area.center().x(), area.right()):
            for y in (area.top(), area.center().y(), area.bottom()):
                if x == area.center().x() and (
                    y == area.center().y() or area.width() < 36
                ):
                    continue
                if y == area.center().y() and area.height() < 36:
                    continue
                painter.drawRoundedRect(QRectF(x - 4, y - 4, 8, 8), 1.5, 1.5)
        painter.restore()
