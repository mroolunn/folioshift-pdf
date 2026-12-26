"""Independent round trips for form fields and page operations.

Run with python test_audit.py after installing pypdf and reportlab.
All documents are synthetic and kept in memory or a temporary directory.
"""

import tempfile
import unittest
from io import BytesIO
from pathlib import Path

from pypdf import PdfReader, PdfWriter
from pypdf.generic import ArrayObject, DictionaryObject, NameObject, TextStringObject
from reportlab.pdfgen import canvas

from document_tools import change_pages, create_document, extract
from engine import change, pdf, place, save_copy


def form_pdf():
    """Two pages, one shared field, and a checkbox with a non-Yes on state."""
    output = BytesIO()
    c = canvas.Canvas(output, pagesize=(540, 680))
    form = c.acroForm
    c.drawString(45, 620, "Field checks")
    for name, y, flags in [
        ("Reviewed", 534, ""),
        ("Locked", 499, "readOnly"),
        ("Special", 464, ""),
    ]:
        form.checkbox(name=name, x=46, y=y, size=18, fieldFlags=flags)
    form.textfield(name="Item", x=46, y=400, width=220, height=24, maxlen=10)
    form.choice(
        name="Size",
        x=46,
        y=345,
        width=200,
        height=25,
        options=["Small", "Medium", "Large"],
        value="Medium",
    )
    for index, value in enumerate(("A", "B")):
        form.radio(
            name="Priority",
            value=value,
            selected=index == 0,
            x=46 + index * 100,
            y=290,
            size=20,
        )
    c.showPage()
    c.drawString(45, 620, "Linked checkbox")
    form.checkbox(name="Second", x=46, y=534, size=18, fieldFlags="")
    c.showPage()
    c.save()

    writer = PdfWriter(clone_from=PdfReader(BytesIO(output.getvalue())))
    fields = writer.root_object["/AcroForm"]["/Fields"]
    refs = {ref.get_object()["/T"]: ref for ref in fields}
    for appearance in refs["Special"].get_object()["/AP"].values():
        states = appearance.get_object()
        states[NameObject("/Acknowledged")] = states.pop("/Yes")

    # Model two widgets that represent a single field across separate pages.
    kids = ArrayObject([refs["Reviewed"], refs["Second"]])
    parent = DictionaryObject(
        {
            NameObject("/FT"): NameObject("/Btn"),
            NameObject("/T"): TextStringObject("Reviewed"),
            NameObject("/V"): NameObject("/Off"),
            NameObject("/Kids"): kids,
        }
    )
    parent_ref = writer._add_object(parent)
    for ref in kids:
        widget = ref.get_object()
        for key in ("/T", "/FT", "/V", "/DV", "/Ff"):
            widget.pop(key, None)
        widget[NameObject("/Parent")] = parent_ref
        fields.remove(ref)
    fields.append(parent_ref)
    result = BytesIO()
    writer.write(result)
    return result.getvalue()


def chapter_pdf():
    with pdf.open() as doc:
        for i in range(4):
            page = doc.new_page()
            page.insert_text((72, 72), f"Chapter {i + 1}")
        doc.set_toc([[1, f"Chapter {i + 1}", i + 1] for i in range(4)])
        doc[0].insert_link(
            {
                "kind": pdf.LINK_GOTO,
                "from": pdf.Rect(70, 50, 180, 75),
                "page": 2,
                "to": pdf.Point(72, 72),
            }
        )
        return doc.tobytes()


class TextOrderTests(unittest.TestCase):
    def test_flat_text_keeps_middle_line_in_order(self):
        raw = BytesIO()
        writer = canvas.Canvas(raw, pagesize=(400, 500))
        for i, text in enumerate(["First", "Middle", "Last"]):
            writer.drawString(40, 450 - i * 50, text)
        writer.showPage()
        writer.save()
        data = change(
            raw.getvalue(), 0, 1, "Edited", "Arial", 12, False, False, "#000000", True
        )
        with pdf.open(stream=data, filetype="pdf") as d:
            self.assertEqual(d[0].get_text().splitlines(), ["First", "Edited", "Last"])
        text = PdfReader(BytesIO(data)).pages[0].extract_text()
        self.assertLess(text.index("First"), text.index("Edited"))
        self.assertLess(text.index("Edited"), text.index("Last"))


class AuditTests(unittest.TestCase):
    def assert_form(self, data, expected):
        """Require the field tree, all widgets and active appearances to agree."""
        reader = PdfReader(BytesIO(data))
        fields = reader.get_fields() or {}
        self.assertEqual({k: f.get("/V") for k, f in fields.items()}, expected)
        names = []
        for page in reader.pages:
            for ref in page.get("/Annots", []):
                widget = ref.get_object()
                self.assertEqual(widget["/Subtype"], "/Widget")
                owner = widget.get("/Parent", widget).get_object()
                name = owner["/T"]
                names.append(name)
                self.assertEqual(widget.get("/V", owner.get("/V")), expected[name])
                normal = widget["/AP"]["/N"]
                if owner["/FT"] == "/Btn":
                    on = expected[name] if expected[name] in normal else "/Off"
                    self.assertEqual(widget["/AS"], on)
                    normal = normal[on]
                self.assertTrue(normal.get_data())
        self.assertEqual(set(names), set(expected))
        return names

    def test_saved_values_and_appearances(self):
        data = form_pdf()
        with tempfile.TemporaryDirectory() as tmp:
            original = Path(tmp) / "original.pdf"
            copy = Path(tmp) / "filled.pdf"
            original.write_bytes(data)
            data = place(data, 0, "Add tick", (55, 137))
            data = place(data, 0, "Fill form", (55, 207))
            data = place(data, 0, "Fill form", (156, 380))
            data = place(data, 0, "Fill form", (90, 268), "Sample")
            data = place(data, 0, "Fill form", (90, 322), "Large")
            save_copy(data, original, copy)
            expected = {
                "Reviewed": "/Yes",
                "Special": "/Acknowledged",
                "Locked": "/Off",
                "Priority": "/B",
                "Item": "Sample",
                "Size": "Large",
            }
            names = self.assert_form(copy.read_bytes(), expected)
            self.assertEqual(names.count("Reviewed"), 2)
            # Toggle the same field from its second widget, on a rotated page.
            data, _ = change_pages(copy.read_bytes(), 1, "right")
            data = place(data, 1, "Fill form", (680 - 137, 55))
            self.assert_form(data, {**expected, "Reviewed": "/Off"})

    def test_reject_invalid_input(self):
        data = form_pdf()
        for tool, point, value in [
            ("Fill form", (55, 172), None),
            ("Add tick", (55, 172), None),
            ("Fill form", (90, 268), "too long to fit"),
            ("Fill form", (90, 322), "Unavailable"),
        ]:
            with self.subTest(tool=tool, point=point), self.assertRaises(ValueError):
                place(data, 0, tool, point, value)

    def test_deleted_page_drops_private_fields_but_retains_shared_widget(self):
        data = place(form_pdf(), 0, "Fill form", (90, 268), "Private")
        data = place(data, 0, "Fill form", (55, 137))
        data, index = change_pages(data, 0, "delete")
        self.assertEqual(index, 0)
        self.assertEqual(self.assert_form(data, {"Reviewed": "/Yes"}), ["Reviewed"])
        with self.assertRaises(ValueError):
            change_pages(data, 0, "delete")

    def test_move_preserves_destinations_and_blank_insert(self):
        data, index = change_pages(chapter_pdf(), 0, "move", 2)
        self.assertEqual(index, 2)
        with pdf.open(stream=data, filetype="pdf") as doc:
            self.assertEqual([row[2] for row in doc.get_toc()], [3, 1, 2, 4])
            self.assertEqual(doc[index].get_links()[0]["page"], 1)
        data, index = change_pages(data, index, "blank")
        with pdf.open(stream=data, filetype="pdf") as doc:
            self.assertEqual(len(doc), 5)
            self.assertEqual(doc[index].get_text(), "")
        with self.assertRaises(ValueError):
            change_pages(data, 0, "move", 5)

    def test_merge_and_extract(self):
        data = chapter_pdf()
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "chapters.pdf"
            src.write_bytes(data)
            combined = create_document([src, src])
        with pdf.open(stream=combined, filetype="pdf") as doc:
            self.assertEqual(len(doc), 8)
            self.assertEqual(doc[4].get_links()[0]["page"], 6)
            self.assertEqual([row[2] for row in doc.get_toc()], list(range(1, 9)))
        section = extract(combined, 4, 6)
        with pdf.open(stream=section, filetype="pdf") as doc:
            self.assertEqual(len(doc), 3)
            self.assertEqual(doc[0].get_links()[0]["page"], 2)
            self.assertEqual([row[2] for row in doc.get_toc()], [1, 2, 3])
        with self.assertRaises(ValueError):
            extract(data, 2, 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
