"""Interactive surface for signature selections, brush strokes and ink."""

from PIL import Image
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QWidget

from signature_crop import CropFrame


def qimage(image):
    w, h = image.size
    return QImage(image.tobytes(), w, h, w * 4, QImage.Format_RGBA8888).copy()


class SignatureCanvas(QWidget):
    edited = Signal()
    cropChanged = Signal()

    def __init__(self):
        super().__init__()
        self.setMouseTracking(True)
        self.setCursor(Qt.CrossCursor)
        self.setAccessibleName("Signature image preview")
        self.model = None
        self.frame = CropFrame()
        self.tool = "Wand"
        self.tolerance = 28
        self.contiguous = True
        self.diameter = 24
        self.background = 0
        self.compare = False
        self.path = []
        self.hover = None
        self.tile = QPixmap(24, 24)
        self.tile.fill(QColor("#fcfdfd"))
        p = QPainter(self.tile)
        for n in (0, 12):
            p.fillRect(n, n, 12, 12, QColor("#e4ebee"))
        p.end()

    def bind(self, model):
        self.model = model
        self.frame = CropFrame()
        self.source_bounds = None
        self.source = QImage()
        self.compare = False
        self.hover = None
        self.refresh()

    def refresh(self):
        self.path = []
        if self.model and self.model.state.bounds != self.source_bounds:
            self.source = qimage(self.model.original)
            self.source_bounds = self.model.state.bounds
        self.preview = qimage(self.model.image) if self.model else QImage()
        self.overlay = QImage()
        if self.model and self.model.selection is not None:
            overlay = Image.new("RGBA", self.model.original.size, (0, 171, 151, 0))
            overlay.putalpha(self.model.selection.point([0] * 255 + [107]))
            self.overlay = qimage(overlay)
        self.update()

    def target(self):
        if not self.model:
            return QRectF()
        w, h = self.model.original.size
        scale = max(0.001, min((self.width() - 24) / w, (self.height() - 24) / h))
        return QRectF(
            (self.width() - w * scale) / 2,
            (self.height() - h * scale) / 2,
            w * scale,
            h * scale,
        )

    def pixel(self, pos):
        box = self.target()
        w, h = self.model.original.size
        return (
            max(0, min(w - 1, int((pos.x() - box.x()) * w / box.width()))),
            max(0, min(h - 1, int((pos.y() - box.y()) * h / box.height()))),
        )

    def mousePressEvent(self, e):
        if (
            self.compare
            or e.button() != Qt.LeftButton
            or not self.model
            or (self.tool != "Crop" and not self.target().contains(e.position()))
        ):
            return
        point = self.pixel(e.position())
        if self.tool == "Crop":
            self.frame.begin(e.position(), point, self.target(), self.model.image.size)
            return
        self.combine = (
            "add"
            if e.modifiers() & Qt.ShiftModifier
            else "subtract"
            if e.modifiers() & Qt.AltModifier
            else "replace"
        )
        if self.tool == "Wand":
            self.model.select(
                self.tool, [point], self.tolerance, self.contiguous, self.combine
            )
            self.edited.emit()
        else:
            self.path = [point]
            self.update()

    def mouseMoveEvent(self, e):
        if not self.model:
            return
        self.hover = e.position()
        if self.tool == "Crop":
            if self.frame.drag and e.buttons() & Qt.LeftButton:
                self.frame.update(self.pixel(e.position()), self.model.image.size)
                self.cropChanged.emit()
            self.setCursor(
                self.frame.cursor(e.position(), self.target(), self.model.image.size)
            )
        if self.path and e.buttons() & Qt.LeftButton:
            point = self.pixel(e.position())
            if self.path[-1] != point:
                self.path.append(point)
        self.update()

    def leaveEvent(self, e):
        self.hover = None
        self.update()

    def mouseReleaseEvent(self, e):
        if self.tool == "Crop" and self.frame.drag and e.button() == Qt.LeftButton:
            self.frame.update(self.pixel(e.position()), self.model.image.size)
            self.frame.drag = None
            self.cropChanged.emit()
            self.update()
            return
        if e.button() != Qt.LeftButton or not self.path:
            return
        self.path.append(self.pixel(e.position()))
        if self.tool in ("Erase", "Restore"):
            self.model.brush(self.path, self.diameter, self.tool == "Restore")
        else:
            self.model.select(self.tool, self.path, combine=self.combine)
        self.path = []
        self.edited.emit()

    def paintEvent(self, e):
        if not self.model:
            return
        p = QPainter(self)
        rect = self.target()
        p.setRenderHints(QPainter.SmoothPixmapTransform | QPainter.Antialiasing)
        if not self.background:
            p.drawTiledPixmap(rect.toAlignedRect(), self.tile)
        else:
            p.fillRect(rect, QColor("#ffffff" if self.background == 1 else "#182a40"))
        p.drawImage(rect, self.source if self.compare else self.preview)
        if self.tool != "Crop" and not self.compare and not self.overlay.isNull():
            p.drawImage(rect, self.overlay)
        p.setPen(QPen(QColor("#93a8b8"), 1))
        p.drawRect(rect)
        if self.tool == "Crop":
            if not self.compare:
                self.frame.paint(p, rect, self.model.image.size)
            p.end()
            return
        p.setClipRect(rect)
        scale = rect.width() / self.model.original.width
        brush = self.tool in ("Erase", "Restore")
        radius = max(1, self.diameter * scale / 2)
        if self.path:

            def screen(point):
                return rect.topLeft() + QPointF(point[0] + 0.5, point[1] + 0.5) * scale

            outline = QPainterPath()
            if self.tool == "Box":
                outline.addRect(
                    QRectF(screen(self.path[0]), screen(self.path[-1])).normalized()
                )
            else:
                outline.moveTo(screen(self.path[0]))
                for xy in self.path[1:]:
                    outline.lineTo(screen(xy))
            if brush:
                color = QColor("#8874e2bf" if self.tool == "Restore" else "#99f37954")
                p.setPen(
                    QPen(color, 2 * radius, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
                )
            else:
                outline.closeSubpath()
                p.setPen(QPen(QColor("#007565"), 1.5, Qt.DashLine))
                p.setBrush(QColor(0, 170, 150, 62))
            p.drawPath(outline)
        if brush and self.hover is not None and not self.compare:
            for width, color in ((3, Qt.white), (1, Qt.black)):
                p.setPen(QPen(color, width))
                p.drawEllipse(self.hover, radius, radius)
        p.end()


class InkPad(QWidget):
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.lines = []
        self.drawing = False
        self.setMinimumSize(280, 130)
        self.setCursor(Qt.CrossCursor)
        self.setAccessibleName("Draw a signature here")

    def drawing_area(self):
        # Freeze the logical surface on the first stroke. Resizing the
        # dialog scales both axes by the same factor.
        w, h = self.surface if self.lines else (self.width(), self.height())
        scale = min(self.width() / w, self.height() / h)
        return QRectF(
            (self.width() - w * scale) / 2,
            (self.height() - h * scale) / 2,
            w * scale,
            h * scale,
        )

    def normalized(self, event):
        area = self.drawing_area()
        return (
            max(0, min(1, (event.position().x() - area.x()) / area.width())),
            max(0, min(1, (event.position().y() - area.y()) / area.height())),
        )

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self.drawing_area().contains(e.position()):
            if not self.lines:
                self.surface = (self.width(), self.height())
            self.drawing = True
            self.lines.append([self.normalized(e)])

    def mouseMoveEvent(self, e):
        if self.drawing and e.buttons() & Qt.LeftButton:
            self.lines[-1].append(self.normalized(e))
            self.update()

    def mouseReleaseEvent(self, e):
        if self.drawing and e.button() == Qt.LeftButton:
            self.drawing = False
            self.lines[-1].append(self.normalized(e))
            if len(set(self.lines[-1])) < 2:
                self.lines.pop()
            self.changed.emit()
            self.update()

    def undo(self, clear=False):
        self.drawing = False
        if self.lines:
            del self.lines[0 if clear else -1 :]
            self.changed.emit()
            self.update()

    def strokes(self, width):
        if not self.lines:
            return []
        xs, ys = zip(*(point for line in self.lines for point in line))
        left, top = min(xs), min(ys)
        # Limit tall, narrow strokes instead of stretching them across the page.
        w, h = self.surface
        factor = width / max(1, (max(xs) - left) * w, (max(ys) - top) * h)
        return [
            [((x - left) * w * factor, (y - top) * h * factor) for x, y in line]
            for line in self.lines
        ]

    def paintEvent(self, e):
        p = QPainter(self)
        area = self.drawing_area()
        p.translate(area.topLeft())
        p.fillRect(QRectF(0, 0, area.width(), area.height()), Qt.white)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor("#b6c5d4"), 1, Qt.DashLine))
        y = int(area.height() * 0.76)
        p.drawLine(18, y, int(area.width()) - 18, y)
        p.setPen(QPen(QColor("#0d295e"), 3, Qt.SolidLine, Qt.RoundCap))
        for line in self.lines:
            for a, b in zip(line, line[1:]):
                p.drawLine(
                    QPointF(a[0] * area.width(), a[1] * area.height()),
                    QPointF(b[0] * area.width(), b[1] * area.height()),
                )
        p.end()
