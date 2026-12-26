"""A pending signature follows the pointer until the user places or cancels it."""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPen

from signature_edit import SignatureImage


class SignaturePreview:
    def __init__(self, mark):
        self.position = None
        self.mark = mark
        self.path = None
        self.image = None
        self.factor = 1.0
        if isinstance(mark, SignatureImage):
            self.path = mark.path
            self.image = QImage.fromData(mark.png)
            self.width = mark.width
            self.height = mark.width * self.image.height() / self.image.width()
        else:
            xs, ys = zip(*(point for line in mark for point in line))
            self.width = max(xs)
            self.height = max(ys)
        self.original_size = (
            self.width if self.image else max(1, self.width, self.height)
        )
        self.size = self.original_size

    def resize(self, ratio):
        self.size = min(5000, max(1, self.size * ratio))
        self.factor = self.size / self.original_size

    def payload(self):
        if self.image:
            return "Signature image", (self.mark.png, self.size)
        return "Sign", [
            [(x * self.factor, y * self.factor) for x, y in line] for line in self.mark
        ]

    def paint(self, canvas, scale):
        if self.position is None:
            return
        p = QPainter(canvas)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        p.translate(self.position)
        ratio = scale * self.factor
        bounds = QRectF(0, 0, self.width * ratio, self.height * ratio)
        inside = QRectF(canvas.rect()).contains(bounds.translated(self.position))
        p.setPen(QPen(QColor("#00786c" if inside else "#bf3243"), 1, Qt.DashLine))
        p.drawRect(bounds.adjusted(-2, -2, 2, 2))
        p.setOpacity(0.85)
        if self.image:
            p.drawImage(bounds, self.image)
        else:
            p.setPen(QPen(QColor("#0d295e"), 1.4 * scale, Qt.SolidLine, Qt.RoundCap))
            for line in self.mark:
                for a, b in zip(line, line[1:]):
                    p.drawLine(QPointF(*a) * ratio, QPointF(*b) * ratio)
        p.end()
