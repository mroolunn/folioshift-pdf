"""Synthetic Windows regression tests. No personal files or additional test packages."""

import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtWidgets import QApplication

from engine import change, pdf, place, save_copy, spans
from group_clipboard import capture, paste_group
from selection import inventory, transform


def page_data():
    with pdf.open() as doc:
        page = doc.new_page()
        page.insert_text((50, 55), "First line")
        page.insert_text((50, 120), "Second line")
        page.insert_text((50, 190), "Last line")
        doc.new_page()
        return doc.tobytes()


def options(text):
    return text, "Arial", 15, False, False, "#162739", False


def objects(data, number):
    with pdf.open(stream=data, filetype="pdf") as doc:
        page = doc[number]
        return inventory(page, list(spans(page)))


class EngineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QApplication.instance() or QApplication([])

    def test_replacement_order_and_export(self):
        data = change(page_data(), 0, 1, *options("Updated"))
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "untitled.pdf"
            target = root / "copy.pdf"
            target.write_bytes(b"existing file")
            save_copy(data, source, target)
            self.assertFalse(source.exists())
            self.assertLess(target.stat().st_size, len(data))
            with pdf.open(target) as doc:
                self.assertEqual(
                    doc[0].get_text().splitlines(),
                    ["First line", "Updated", "Last line"],
                )
            with self.assertRaises(ValueError):
                save_copy(data, target, target)

    def test_reject_overlapping_text(self):
        with self.assertRaisesRegex(ValueError, "existing text"):
            place(page_data(), 0, "Add text", (51, 55), options("On top"))
        result = place(page_data(), 0, "Add text", (50, 250), options("Fits"))
        with pdf.open(stream=result, filetype="pdf") as doc:
            self.assertTrue(doc[0].search_for("Fits"))

    def test_myanmar_reopen_and_extend_subset(self):
        data = change(page_data(), 0, 0, *options("မြန်မာစာ"))
        phrase = "ကျောင်း၊ မြို့၊ ငွေကျပ် ၁၂,၃၄၅"
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "copy.pdf"
            save_copy(data, Path(tmp) / "original.pdf", path)
            edited = change(path.read_bytes(), 0, 1, *options(phrase))
            expected = change(data, 0, 1, *options(phrase))
            save_copy(edited, path, Path(tmp) / "new.pdf")
            with (
                pdf.open(Path(tmp) / "new.pdf") as doc,
                pdf.open(stream=expected, filetype="pdf") as full,
            ):
                page = doc[0]
                self.assertEqual(
                    page.get_text().splitlines(), ["မြန်မာစာ", phrase, "Last line"]
                )
                self.assertTrue(page.search_for("မြန်မာစာ"))
                self.assertTrue(page.search_for(phrase))
                # Text can extract correctly while unembedded glyphs appear blank.
                self.assertEqual(
                    page.get_pixmap().samples, full[0].get_pixmap().samples
                )

    def test_highlight_follows_paste_move_delete(self):
        for phrase in ("Map", "မြန်မာစာ"):
            with self.subTest(phrase=phrase):
                data = change(page_data(), 0, 0, *options(phrase))
                with pdf.open(stream=data, filetype="pdf") as doc:
                    box = next(spans(doc[0]))["bbox"]
                data = place(data, 0, "Highlight", (50, 55), box)
                data = transform(data, 0, objects(data, 0)[:1], (120, 0))
                group = capture(
                    data, 0, [o for o in objects(data, 0) if o.rect.x0 > 150]
                )
                data, _ = paste_group(data, 1, group, [])
                with pdf.open(stream=data, filetype="pdf") as doc:
                    for page in doc:
                        annot = next(page.annots())
                        self.assertEqual(annot.type[0], pdf.PDF_ANNOT_HIGHLIGHT)
                        self.assertAlmostEqual(annot.vertices[0][0], 170, places=1)
                        self.assertAlmostEqual(
                            page.search_for(phrase)[0].x0, 170, places=1
                        )
                data = transform(data, 1, objects(data, 1))
                with pdf.open(stream=data, filetype="pdf") as doc:
                    self.assertFalse(list(doc[1].annots()))
                    self.assertFalse(doc[1].get_text())
                    self.assertTrue(doc[0].search_for(phrase))

    def test_direct_edit_retargets_and_deletes_highlight(self):
        data = page_data()
        with pdf.open(stream=data, filetype="pdf") as doc:
            box = next(spans(doc[0]))["bbox"]
        data = place(data, 0, "Highlight", (50, 55), box)
        data = change(data, 0, 0, *options("OK"))
        with pdf.open(stream=data, filetype="pdf") as doc:
            page = doc[0]
            mark = next(page.annots())
            self.assertAlmostEqual(
                mark.vertices[3][0], page.search_for("OK")[0].x1, places=2
            )
            index = next(i for i, s in enumerate(spans(page)) if s["text"] == "OK")
        removed = change(data, 0, index, *options(""))
        with pdf.open(stream=removed, filetype="pdf") as doc:
            self.assertFalse(list(doc[0].annots()))
            self.assertFalse(doc[0].search_for("OK"))

    def test_move_does_not_rewrite_checkbox_state(self):
        with pdf.open() as doc:
            page = doc.new_page()
            for i in range(2):
                widget = pdf.Widget()
                widget.field_name = f"Confirm{i}"
                widget.field_type = pdf.PDF_WIDGET_TYPE_CHECKBOX
                widget.rect = pdf.Rect(20, 40 + i * 50, 40, 60 + i * 50)
                page.add_widget(widget)
            data = doc.tobytes()
        filled = place(data, 0, "Add tick", (30, 50))
        moved = transform(filled, 0, objects(filled, 0)[:1], (100, 0))
        with pdf.open(stream=moved, filetype="pdf") as doc:
            page = doc[0]
            first = next(page.widgets())
            self.assertAlmostEqual(first.rect.x0, 120, places=1)
            owner = int(doc.xref_get_key(first.xref, "Parent")[1].split()[0])
            self.assertEqual(doc.xref_get_key(owner, "V"), ("name", "/Yes"))
            self.assertEqual(doc.xref_get_key(first.xref, "AS"), ("name", "/Yes"))
        removed = transform(moved, 0, objects(moved, 0)[:1])
        with pdf.open(stream=removed, filetype="pdf") as doc:
            self.assertEqual([w.field_name for w in doc[0].widgets()], ["Confirm1"])


if __name__ == "__main__":
    unittest.main()
