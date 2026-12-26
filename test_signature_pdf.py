"""Verify image signatures against rendered pages and decoded PDF image streams."""

import unittest
from io import BytesIO

from PIL import Image, ImageDraw
from pypdf import PdfReader

from document_tools import annotate
from engine import pdf


def make_page(rotation=0, cropped=False, field=False):
    with pdf.open() as doc:
        page = doc.new_page(width=480, height=675)
        page.draw_rect(page.rect, color=None, fill=(0.55, 0.55, 0.55))
        if cropped:
            page.set_cropbox(pdf.Rect(71, 33, 342, 465))
        if field:
            widget = pdf.Widget()
            widget.field_type = pdf.PDF_WIDGET_TYPE_TEXT
            widget.field_name = "Name"
            widget.field_value = "Retain this value"
            widget.rect = pdf.Rect(31, 60, 123, 85)
            page.add_widget(widget)
        page.set_rotation(rotation)
        return doc.tobytes()


class SignatureImageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Asymmetric marks reveal mirroring, rotation errors, and flattened alpha.
        image = Image.new("RGBA", (160, 80), (225, 244, 18, 0))
        draw = ImageDraw.Draw(image)
        draw.rectangle((0, 0, 39, 19), fill=(18, 65, 168, 255))
        draw.rectangle((120, 60, 159, 79), fill=(189, 22, 51, 128))
        stream = BytesIO()
        image.save(stream, "PNG")
        cls.png = stream.getvalue()
        cls.alpha = image.getchannel("A").tobytes()

    def place(self, data, xy=(36, 52), width=120):
        return annotate(data, 0, "Signature image", xy, (self.png, width))

    def test_visible_position_aspect_orientation_and_blending(self):
        for angle in (0, 90, 180, 270):
            for cropped in (False, True):
                with self.subTest(angle=angle, cropped=cropped):
                    data = self.place(make_page(angle, cropped))
                    with pdf.open(stream=data, filetype="pdf") as doc:
                        page = doc[0]
                        self.assertEqual(page.rotation, angle)
                        if cropped:
                            self.assertEqual(page.cropbox, pdf.Rect(71, 33, 342, 465))
                        (image,) = page.get_image_info()
                        box = pdf.Rect(image["bbox"]) * page.rotation_matrix
                        for actual, expected in zip(box, (36, 52, 156, 112)):
                            self.assertAlmostEqual(actual, expected, places=2)
                        pix = page.get_pixmap()
                        for xy, expected in [
                            ((50, 59), (18, 65, 168)),
                            ((140, 105), (165, 81, 96)),
                            ((90, 80), pix.pixel(10, 10)),
                        ]:
                            for actual, value in zip(pix.pixel(*xy), expected):
                                self.assertAlmostEqual(actual, value, delta=2)

    def test_transparent_pixels_do_not_retain_hidden_color(self):
        reader = PdfReader(BytesIO(self.place(make_page())))
        (ref,) = reader.pages[0]["/Resources"]["/XObject"].values()
        image = ref.get_object()
        self.assertEqual(image["/SMask"].get_data(), self.alpha)
        rgb = image.get_data()
        self.assertEqual(len(rgb), 3 * len(self.alpha))
        for i, alpha in enumerate(self.alpha):
            if alpha == 0:
                self.assertEqual(rgb[3 * i : 3 * i + 3], bytes(3))

    def test_rotated_field_is_protected_and_preserved(self):
        data = make_page(rotation=90, cropped=True, field=True)
        # The widget occupies x=347..372, y=31..123 in the visible crop.
        with self.assertRaisesRegex(ValueError, "field"):
            self.place(data, (250, 45))
        result = self.place(data)
        fields = PdfReader(BytesIO(result)).get_fields()
        self.assertEqual(fields["Name"]["/V"], "Retain this value")

    def test_reject_nonpositive_nonfinite_or_off_page_placement(self):
        data = make_page(rotation=90, cropped=True)
        for width in (0, -1, float("inf"), float("nan")):
            with self.subTest(width=width), self.assertRaises(ValueError):
                self.place(data, width=width)
        for xy in [
            (-1, 20),
            (20, -1),
            (313, 20),
            (20, 212),
            (float("nan"), 20),
            (20, float("inf")),
        ]:
            with self.subTest(xy=xy), self.assertRaises(ValueError):
                self.place(data, xy)


if __name__ == "__main__":
    unittest.main()
