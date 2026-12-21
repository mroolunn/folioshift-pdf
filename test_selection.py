"""Windows smoke tests with a synthetic two-page form. No private fixtures."""

import tempfile
from pathlib import Path

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest

from editor import QApplication, Window, style
from engine import pdf, place, save_copy


def sample():
    doc = pdf.open()
    p = doc.new_page(width=540, height=680)
    p.insert_text(
        (42, 55), "FIELDWORK    /    01", fontsize=10, color=(0.14, 0.32, 0.85)
    )
    p.insert_text(
        (42, 105),
        "Site visit checklist",
        fontname="hebo",
        fontsize=30,
        color=(0.06, 0.12, 0.27),
    )
    p.insert_text(
        (42, 137), "Select the materials you will bring to the site.", fontsize=13
    )
    for i, txt in enumerate(
        ["Printed field maps", "Survey forms", "Safety equipment", "First aid kit"]
    ):
        y = 195 + i * 38
        p.draw_rect((45, y - 12, 59, y + 2), color=(0.2, 0.3, 0.45), width=0.8)
        p.insert_text((75, y), txt, fontsize=14)
    p.draw_line((43, 345), (485, 345), color=(0.76, 0.80, 0.87))
    p.insert_text((43, 384), "Notes", fontname="hebo", fontsize=16)
    w = pdf.Widget()
    w.field_type = pdf.PDF_WIDGET_TYPE_CHECKBOX
    w.field_name = "review"
    w.rect = pdf.Rect(45, 425, 59, 439)
    p.add_widget(w)
    p.insert_text((75, 437), "Reviewed", fontsize=14)
    doc.new_page(width=540, height=680).insert_text(
        (42, 75), "Follow-up actions", fontsize=24
    )
    return place(doc.tobytes(), 0, "Add tick", (52, 190))


def run():
    app = QApplication.instance() or QApplication([])
    app.setStyle("Fusion")
    app.setStyleSheet(style)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "Visit checklist.pdf"
        path.write_bytes(sample())
        win = Window()
        win.show()
        win.load(path)
        app.processEvents()
        win.pagesbutton.click()
        win.buttons["Select & move"].click()
        app.processEvents()
        c = win.canvas
        sel = c.select

        def pt(x, y):
            return QPoint(round(x * win.scale), round(y * win.scale))

        def drag(a, b):
            QTest.mousePress(c, Qt.LeftButton, pos=pt(*a))
            QTest.mouseMove(c, pt(*b))
            QTest.mouseRelease(c, Qt.LeftButton, pos=pt(*b))
            app.processEvents()

        drag((30, 164), (235, 249))
        assert len(sel.ids) == 5, [
            (sel.objects[i].kind, sel.objects[i].rect) for i in sel.ids
        ]
        if __name__ == "__main__" and "--preview" in __import__("sys").argv:
            win.grab().save("preview.png")
        drag((88, 190), (238, 190))
        assert win.past, win.status.text()
        assert len(sel.ids) == 5, sel.ids
        with pdf.open(stream=win.data, filetype="pdf") as d:
            assert d[0].search_for("Survey forms")[0].x0 > 220
            assert len(list(d[0].widgets())) == 1
            page = d[0]
            assert next(page.annots()).vertices[0][0][0] > 190
        QTest.keyClick(c, Qt.Key_Delete)
        assert win.data != win.saved and len(win.past) == 2, win.status.text()
        with pdf.open(stream=win.data, filetype="pdf") as d:
            assert not d[0].search_for("Survey forms")
            assert not list(d[0].annots())
            assert d[0].search_for("Safety equipment")
        win.undo.click()
        win.undo.click()
        assert win.data == path.read_bytes()
        QTest.mouseClick(c, Qt.LeftButton, pos=pt(50, 432))
        QTest.mouseClick(c, Qt.LeftButton, Qt.ControlModifier, pos=pt(80, 432))
        assert len(sel.ids) == 2
        drag((80, 432), (160, 432))
        dest = Path(tmp) / "result.pdf"
        save_copy(win.data, path, dest)
        with pdf.open(dest) as d:
            assert next(d[0].widgets()).rect.x0 > 120, win.status.text()
            assert d[0].search_for("Reviewed")[0].x0 > 150
        assert len(sel.ids) == 2
        win.delete_group.click()
        with pdf.open(stream=win.data, filetype="pdf") as d:
            assert not list(d[0].widgets())
        print("Group interaction, mixed PDF content, undo and save passed")


if __name__ == "__main__":
    run()
