"""Exercise the signature editor with synthetic shapes, including Qt pointer events."""

import os
import tempfile
import unittest
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw, PngImagePlugin
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from signature_canvas import InkPad, SignatureCanvas
from signature_edit import SignatureEdit

_PAPER = (248, 245, 241, 255)
_INK = (10, 25, 104, 255)


class SignatureEditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "private-input.png"
        source = Image.new("RGBA", (128, 80), _PAPER)
        pen = ImageDraw.Draw(source)
        pen.rectangle((15, 20, 40, 24), fill=_INK)
        pen.rectangle((74, 48, 99, 52), fill=_INK)
        pen.point((107, 61), fill=(9, 25, 115, 143))
        pen.point((1, 1), fill=(241, 53, 26, 0))
        metadata = PngImagePlugin.PngInfo()
        metadata.add_text("Author", "SYNTHETIC_PRIVATE_TAG")
        source.save(self.path, pnginfo=metadata)
        self.edit = SignatureEdit(self.path)

    def test_manual_erase_restore_and_brush_endpoints(self):
        m = self.edit
        line = [(15, 22), (38, 22)]
        m.brush(line, 3)
        for x in (15, 27, 38):
            self.assertEqual(m.image.getpixel((x, 22)), (0, 0, 0, 0))
        self.assertEqual(m.image.getpixel((27, 24)), _INK)
        m.brush(line, 3, restore=True)
        self.assertEqual(m.image.tobytes(), m.original.tobytes())

    def test_single_pixel_brush_tap(self):
        m = self.edit
        m.brush([(20, 22)], 1)
        self.assertEqual(m.image.getpixel((20, 22)), (0, 0, 0, 0))
        self.assertEqual(m.image.getpixel((21, 22)), _INK)
        m.brush([(20, 22)], 1, restore=True)
        self.assertEqual(m.image.getpixel((20, 22)), _INK)

    def test_manual_layers_survive_strength_changes(self):
        m = self.edit
        m.brush([(26, 21)], 3)
        m.automatic(40)
        m.brush([(64, 60)], 3, restore=True)
        m.automatic(85)
        self.assertEqual(m.image.getpixel((64, 60)), _PAPER)
        self.assertEqual(m.image.getpixel((26, 21)), (0, 0, 0, 0))
        self.assertEqual(m.image.getpixel((68, 64)), (0, 0, 0, 0))
        self.assertEqual(m.image.getpixel((90, 50)), _INK)
        self.assertEqual(m.image.getpixel((107, 61)), (9, 25, 115, 143))
        self.assertEqual(m.original.getpixel((26, 21)), _INK)
        n = len(m.history)
        m.automatic(85)
        self.assertEqual(len(m.history), n)

    def test_box_lasso_and_wand_combinations(self):
        m = self.edit
        m.select("Box", [(43, 28), (10, 18)])
        self.assertEqual(m.selection.getbbox(), (10, 18, 44, 29))
        m.select("Lasso", [(70, 40), (104, 40), (104, 60), (70, 60)], combine="add")
        self.assertEqual(m.selection.getpixel((30, 21)), 255)
        self.assertEqual(m.selection.getpixel((85, 50)), 255)
        m.select("Wand", [(30, 21)], tolerance=0, combine="subtract")
        self.assertEqual(m.selection.getpixel((30, 21)), 0)
        self.assertEqual(m.selection.getpixel((12, 19)), 255)
        self.assertEqual(m.selection.getpixel((85, 50)), 255)
        m.cut()
        self.assertIsNone(m.selection)
        self.assertEqual(m.image.getpixel((30, 21)), _INK)
        self.assertEqual(m.image.getpixel((85, 50)), (0, 0, 0, 0))
        m.undo()
        m.select("Wand", [(30, 21)], tolerance=0, contiguous=False)
        m.cut(keep=True)
        self.assertEqual(m.image.getpixel((30, 21)), _INK)
        self.assertEqual(m.image.getpixel((85, 50)), _INK)
        self.assertEqual(m.image.getpixel((60, 26)), (0, 0, 0, 0))

    def test_invalid_lasso_does_not_leave_a_stale_cut_target(self):
        m = self.edit
        m.select("Box", [(10, 10), (55, 55)])
        expected = m.selection.tobytes()
        for combine in ("add", "subtract"):
            m.select("Lasso", [(4, 5)], combine=combine)
            self.assertEqual(m.selection.tobytes(), expected)
        m.select("Lasso", [(4, 5), (8, 5)])
        self.assertIsNone(m.selection)
        m.cut()
        self.assertFalse(m.history)

    def test_subtract_from_empty_is_empty(self):
        m = self.edit
        m.select("Box", [(18, 14), (55, 55)], combine="subtract")
        self.assertIsNone(m.selection)
        m.cut()
        self.assertFalse(m.history)

    def test_undo_redo_reset_and_new_branch(self):
        m = self.edit
        m.automatic(55)
        cleaned = m.image.tobytes()
        m.brush([(25, 22)], 4)
        erased = m.image.tobytes()
        m.reset()
        self.assertEqual(m.image.tobytes(), m.original.tobytes())
        m.undo()
        self.assertEqual(m.image.tobytes(), erased)
        m.undo()
        self.assertEqual(m.image.tobytes(), cleaned)
        m.redo()
        self.assertEqual(m.image.tobytes(), erased)
        m.undo()
        m.select("Box", [(72, 42), (110, 58)])
        m.cut()
        self.assertFalse(m.future)
        m.redo()
        self.assertEqual(m.image.getpixel((25, 22)), _INK)
        self.assertEqual(m.image.getpixel((88, 50)), (0, 0, 0, 0))
        for k in range(m.limit + 3):
            m.brush([(k + 5, 4)], 2)
        self.assertEqual(len(m.history), m.limit)

    def test_export_alpha_trim_source_and_metadata(self):
        m = self.edit
        original_bytes = self.path.read_bytes()
        m.automatic(50)
        m.brush([(25, 22)], 3)
        result = m.export(111.5, trim=False)
        self.assertEqual(result.width, 111.5)
        self.assertEqual(result.path, self.path)
        self.assertNotIn(b"SYNTHETIC_PRIVATE_TAG", result.png)
        self.assertNotIn(self.path.name.encode(), result.png)
        with Image.open(BytesIO(result.png)) as png:
            self.assertEqual(png.format, "PNG")
            self.assertEqual(png.mode, "RGBA")
            self.assertEqual(png.size, m.original.size)
            self.assertFalse(png.info)
            self.assertEqual(png.getpixel((1, 1)), (0, 0, 0, 0))
            self.assertEqual(png.getpixel((25, 22)), (0, 0, 0, 0))
            self.assertEqual(png.getpixel((107, 61)), (9, 25, 115, 143))
        with Image.open(BytesIO(m.export(111.5).png)) as trimmed:
            self.assertLess(trimmed.width, m.original.width)
            self.assertLess(trimmed.height, m.original.height)
            self.assertTrue(trimmed.getchannel("A").getbbox())
        self.assertEqual(self.path.read_bytes(), original_bytes)
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_empty_signature_is_not_exported(self):
        m = self.edit
        m.select("Box", [(0, 0), (127, 79)])
        m.cut()
        for trim in (True, False):
            with self.subTest(trim=trim), self.assertRaises(ValueError):
                m.export(120, trim=trim)

    def test_crop_preserves_original_and_edited_pixels(self):
        m = self.edit
        self.assertEqual(m.state.bounds, (0, 0, 128, 80))
        original = m.original.copy()
        m.automatic(55)
        m.brush([(24, 22)], 3)
        m.brush([(21, 27)], 1, restore=True)
        m.select("Box", [(70, 45), (93, 51)])
        edited = m.image.copy()
        box = (12, 15, 42, 30)
        m.crop(box)
        self.assertIsNone(m.selection)
        self.assertEqual(m.state.bounds, box)
        self.assertEqual(m.state.overrides.size, (30, 15))
        self.assertEqual(m.original.tobytes(), original.crop(box).tobytes())
        self.assertEqual(m.image.tobytes(), edited.crop(box).tobytes())
        self.assertEqual(m.original.getpixel((12, 7)), _INK)
        self.assertEqual(m.image.getpixel((12, 7)), (0, 0, 0, 0))
        m.brush([(12, 7)], 1, restore=True)
        m.automatic(85)
        self.assertEqual(m.image.getpixel((12, 7)), _INK)
        self.assertEqual(m.image.getpixel((9, 12)), _PAPER)
        self.assertEqual(m.image.getpixel((8, 12)), (0, 0, 0, 0))
        m.select("Wand", [(12, 7)], tolerance=0)
        self.assertEqual(m.selection.size, m.image.size)
        m.cut()
        self.assertEqual(m.image.getpixel((12, 7)), (0, 0, 0, 0))
        self.assertEqual(m.state.bounds, box)

    def test_nested_crops_history_branch_and_reset(self):
        m = self.edit

        def snapshot():
            return (
                m.state.bounds,
                m.state.strength,
                m.state.overrides.size,
                m.original.tobytes(),
                m.image.tobytes(),
            )

        initial = snapshot()
        m.automatic(42)
        m.brush([(83, 50)], 3)
        full = snapshot()
        m.crop((60, 35, 125, 75))
        first = snapshot()
        m.crop((11, 9, 42, 25))
        nested = snapshot()
        self.assertEqual(m.state.bounds, (71, 44, 102, 60))
        self.assertEqual(m.image.size, (31, 16))
        self.assertEqual(m.image.getpixel((12, 6)), (0, 0, 0, 0))
        m.reset()
        self.assertEqual(snapshot(), initial)
        for expected in (nested, first, full):
            m.undo()
            self.assertEqual(snapshot(), expected)
        for expected in (first, nested, initial):
            m.redo()
            self.assertEqual(snapshot(), expected)
        m.undo()
        m.crop((0, 1, 30, 16))
        self.assertFalse(m.future)
        self.assertEqual(m.state.bounds, (71, 45, 101, 60))
        m.redo()
        self.assertEqual(m.original.size, (30, 15))

    def test_crop_exact_export_excludes_outside_pixels_and_private_data(self):
        m = self.edit
        original_bytes = self.path.read_bytes()
        m.automatic(50)
        box = (8, 15, 58, 36)
        expected = m.image.crop(box)
        m.crop(box)
        exported = m.export(96, trim=False)
        with Image.open(BytesIO(exported.png)) as saved:
            self.assertEqual(saved.size, (50, 21))
            self.assertEqual(saved.tobytes(), expected.tobytes())
            self.assertFalse(saved.info)
            self.assertFalse(saved.getexif())
        self.assertNotIn(b"SYNTHETIC_PRIVATE_TAG", exported.png)
        self.assertNotIn(self.path.name.encode(), exported.png)
        self.assertEqual(self.path.read_bytes(), original_bytes)
        with Image.open(BytesIO(m.export(96, trim=True).png)) as trimmed:
            self.assertLess(trimmed.width, expected.width)
            self.assertLess(trimmed.height, expected.height)
        self.assertEqual(m.image.size, expected.size)

    def test_crop_rejects_invalid_boxes_and_ignores_full_extent(self):
        m = self.edit
        m.crop((10, 10, 40, 40))
        m.brush([(8, 12)], 3)
        m.undo()
        state, history, future = m.state, len(m.history), len(m.future)
        for box in (
            None,
            (0, 0, 20),
            (0, 0, 30, "3"),
            (0.5, 1, 9, 10),
            (False, 0, 2, 2),
            (-1, 0, 30, 30),
            (0, -1, 30, 30),
            (0, 0, 31, 30),
            (0, 0, 30, 31),
            (8, 4, 8, 6),
            (3, 5, 9, 5),
            (15, 15, 2, 2),
        ):
            with self.subTest(box=box), self.assertRaises(ValueError):
                m.crop(box)
        m.crop((0, 0, 30, 30))
        self.assertIs(m.state, state)
        self.assertEqual((len(m.history), len(m.future)), (history, future))
        m.crop((29, 29, 30, 30))
        self.assertEqual(m.state.bounds, (39, 39, 40, 40))
        self.assertEqual(m.image.size, (1, 1))

    def test_canvas_pointer_mapping_brush_and_compare_lock(self):
        canvas = SignatureCanvas()
        canvas.setAttribute(Qt.WA_DontShowOnScreen, True)
        canvas.resize(408, 264)  # Three display units per source pixel.
        canvas.bind(self.edit)
        canvas.edited.connect(canvas.refresh)
        canvas.show()
        self.addCleanup(canvas.close)
        self.app.processEvents()
        self.assertEqual(canvas.pixel(QPointF(12, 12)), (0, 0))
        self.assertEqual(canvas.pixel(QPointF(204, 132)), (64, 40))
        self.assertEqual(canvas.pixel(QPointF(500, 290)), (127, 79))
        canvas.tool = "Erase"
        canvas.diameter = 3
        start, end = QPoint(13 + 16 * 3, 13 + 22 * 3), QPoint(13 + 39 * 3, 13 + 22 * 3)
        QTest.mouseClick(canvas, Qt.LeftButton, pos=QPoint(3, 3))
        canvas.compare = True
        QTest.mouseClick(canvas, Qt.LeftButton, pos=start)
        self.assertFalse(self.edit.history)
        canvas.compare = False
        QTest.mousePress(canvas, Qt.LeftButton, pos=start)
        QTest.mouseRelease(canvas, Qt.LeftButton, pos=end)
        for x in (16, 27, 39):
            self.assertEqual(self.edit.image.getpixel((x, 22))[3], 0)
        canvas.tool = "Restore"
        QTest.mouseClick(canvas, Qt.LeftButton, pos=end)
        self.assertEqual(self.edit.image.getpixel((39, 22)), _INK)
        self.assertEqual(canvas.preview.pixelColor(39, 22).getRgb(), _INK)

    def test_ink_pad_discards_taps_preserves_aspect_and_undoes(self):
        pad = InkPad()
        pad.setAttribute(Qt.WA_DontShowOnScreen, True)
        pad.resize(400, 200)
        pad.show()
        self.addCleanup(pad.close)
        self.app.processEvents()
        QTest.mouseClick(pad, Qt.LeftButton, pos=QPoint(40, 40))
        self.assertFalse(pad.strokes(120))
        QTest.mousePress(pad, Qt.LeftButton, pos=QPoint(30, 15))
        QTest.mouseRelease(pad, Qt.LeftButton, pos=QPoint(50, 175))
        start, end = pad.strokes(120)[0]
        self.assertEqual(start, (0, 0))
        self.assertAlmostEqual(end[0], 15)
        self.assertAlmostEqual(end[1], 120)
        pad.undo()
        self.assertFalse(pad.strokes(120))


if __name__ == "__main__":
    unittest.main(verbosity=2)
