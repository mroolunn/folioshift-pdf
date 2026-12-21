"""Cross-page round trips with a checked field and a drawn form row."""

import tempfile
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from editor import QApplication, Window, style
from engine import pdf, save_copy
from test_selection import sample


def run():
    app = QApplication.instance() or QApplication([])
    app.setStyle("Fusion")
    app.setStyleSheet(style)
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "sample.pdf"
        dest = Path(tmp) / "output.pdf"
        with pdf.open(stream=sample(), filetype="pdf") as doc:
            page = doc[0]
            w = next(page.widgets())
            w.field_value = True
            w.update()
            doc.save(src)
        win = Window()
        win.show()
        win.load(src)
        win.pagesbutton.click()
        win.select_tool("Select & move")
        app.processEvents()
        canvas = win.canvas
        sel = canvas.select
        sel.ids = {
            i
            for i, o in enumerate(sel.objects)
            if 170 < o.rect.y0 < 248 or o.rect.y0 > 415
        }
        sel.refresh()

        assert len(sel.ids) == 7
        QTest.keyClick(canvas, Qt.Key_C, Qt.ControlModifier)
        assert sel.clip and win.data == win.saved, win.status.text()
        win.page(1)
        win.pages.setFocus()
        QTest.keyClick(win.pages, Qt.Key_V, Qt.ControlModifier)
        assert len(sel.ids) == 7, (sel.ids, win.status.text())
        first = win.data
        win.undo.click()
        assert win.data == win.saved
        win.redo.click()
        assert win.data == first
        win.paste_group.click()
        assert len(sel.ids) == 7, win.status.text()
        save_copy(win.data, src, dest)
        with pdf.open(dest) as doc:
            original = doc[0]
            target = doc[1]
            assert len(original.search_for("Survey forms")) == 1
            assert len(target.search_for("Survey forms")) == 2
            assert len(list(target.annots())) == 2
            assert len(list(original.annots())) == 1
            fields = list(target.widgets())
            assert len(fields) == 2 and len({w.field_name for w in fields}) == 2
            assert all(w.field_value == "Yes" for w in fields)
            fields[0].field_value = False
            fields[0].update()
            assert next(original.widgets()).field_value == "Yes"
            assert [w.field_value for w in target.widgets()] == ["Off", "Yes"]
        win.undo.click()
        win.undo.click()
        sel.paste((210, 155))
        assert len(sel.ids) == 7, win.status.text()
        assert abs(min(sel.objects[i].rect.x0 for i in sel.ids) - 210) < 1
        QTest.keyClick(canvas, Qt.Key_Delete)
        assert not win.items[0]["text"].startswith("Survey")
        with pdf.open(stream=win.data, filetype="pdf") as d:
            assert not d[1].search_for("Survey forms") and d[0].search_for(
                "Survey forms"
            )
        print(
            "Cross-page copy, independent checked fields, repeated paste, undo, redo and delete passed"
        )


if __name__ == "__main__":
    run()
