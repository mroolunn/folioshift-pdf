"""Exercise signing from the desktop controls through saving a copy."""

import os
from io import BytesIO
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image, ImageDraw
from PySide6.QtCore import QPoint, QPointF, Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from editor import Window, style
from engine import pdf
from signature_edit import SignatureEdit
from signature_ui import SignatureDialog


class SignatureUITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyle("Fusion")
        cls.app.setStyleSheet(style)

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.source = self.root / "source.pdf"
        with pdf.open() as doc:
            page = doc.new_page()
            page.draw_rect(page.rect, fill=(0.8, 0.8, 0.8))
            doc.save(self.source)
        self.path = self.root / "လက်မှတ်.png"
        image = Image.new("RGB", (180, 80), "white")
        ImageDraw.Draw(image).line(
            [(10, 45), (77, 20), (115, 50), (166, 22)], fill="#0a2e70", width=5
        )
        image.save(self.path)
        self.original = self.path.read_bytes()
        self.win = Window()
        self.win.setAttribute(Qt.WA_DontShowOnScreen, True)
        self.win.show()
        self.addCleanup(self.clean)
        self.assertTrue(self.win.load(self.source))
        self.app.processEvents()

    def clean(self):
        self.win.saved = self.win.data
        self.win.select_tool("Read")
        self.win.close()
        self.win.deleteLater()
        self.app.processEvents()

    def dialog(self):
        dlg = SignatureDialog(self.win)
        self.addCleanup(dlg.reject)
        dlg.setAttribute(Qt.WA_DontShowOnScreen, True)
        dlg.show()
        self.app.processEvents()
        return dlg

    def test_editor_controls(self):
        dlg = self.dialog()
        self.assertFalse(dlg.use.isEnabled())
        self.assertTrue(dlg.open_image(self.path))
        dlg.strength.setValue(42)
        self.assertEqual(dlg.model.image.getpixel((1, 1))[3], 0)
        dlg.auto.click()
        self.assertEqual(dlg.model.image.getpixel((1, 1))[3], 255)
        dlg.undo_button.click()
        self.assertEqual(dlg.strength.amount.text(), "42%")
        dlg.redo_button.click()
        dlg.plus.click()
        self.app.processEvents()
        self.assertGreater(dlg.zoom, 1)
        dlg.fit.click()
        self.app.processEvents()
        dlg.tool_buttons["Box"].click()
        c = dlg.canvas
        a = c.target().topLeft().toPoint() + QPoint(2, 2)
        QTest.mousePress(c, Qt.LeftButton, pos=a)
        QTest.mouseRelease(c, Qt.LeftButton, pos=a + QPoint(35, 35))
        self.assertTrue(dlg.erase_area.isEnabled())
        self.assertFalse(dlg.use.isEnabled())
        dlg.erase_area.click()
        self.assertTrue(dlg.use.isEnabled())
        self.assertEqual(dlg.model.image.getpixel((3, 3))[3], 0)
        self.assertEqual(self.path.read_bytes(), self.original)
        dlg.reset_button.click()
        self.assertEqual(dlg.model.image.getpixel((3, 3))[3], 255)

    def test_empty_image_and_failed_reload_disable_use(self):
        dlg = self.dialog()
        self.assertTrue(dlg.open_image(self.path))
        dlg.model.select("Box", [(0, 0), (179, 79)])
        dlg.refresh()
        dlg.erase_area.click()
        self.assertFalse(dlg.use.isEnabled())
        dlg.undo_button.click()
        self.assertTrue(dlg.use.isEnabled())
        with patch.object(QMessageBox, "warning") as warn:
            self.assertFalse(dlg.open_image(self.source))
            warn.assert_called_once()
        self.assertFalse(dlg.use.isEnabled())
        self.assertIsNone(dlg.canvas.model)
        self.assertIsNone(dlg.mark)

    def test_draw_pad_keeps_scale_on_resize_and_places_ink(self):
        dlg = self.dialog()
        dlg.tabs.setCurrentIndex(1)
        self.assertFalse(dlg.use.isEnabled())
        pad = dlg.pad
        QTest.mousePress(pad, Qt.LeftButton, pos=QPoint(30, 40))
        QTest.mouseRelease(pad, Qt.LeftButton, pos=QPoint(255, 59))
        strokes = pad.strokes(144)
        dlg.resize(dlg.width() + 220, dlg.height())
        self.app.processEvents()
        self.assertEqual(strokes, pad.strokes(144))
        dlg.use.click()
        with patch("actions.signature", return_value=dlg.mark):
            self.win.buttons["Sign"].click()
        self.win.click_tool("Sign", (70, 70))
        with pdf.open(stream=self.win.data, filetype="pdf") as doc:
            page = doc[0]
            self.assertEqual(len(list(page.annots())), 1)
            self.assertFalse(page.get_images())

    def start_sign(self):
        edit = SignatureEdit(self.path)
        edit.automatic(50)
        with patch("actions.signature", return_value=edit.export(120)):
            self.win.buttons["Sign"].click()
        self.assertEqual(self.win.mode, "Sign")

    def test_replacement_cancel_and_escape_disarm_preview(self):
        initial = self.win.data
        self.start_sign()
        with patch.object(QFileDialog, "getSaveFileName") as save:
            self.win.export()
            save.assert_not_called()
            self.assertIn("preview", self.win.status.text())
        with patch("actions.signature", return_value=None):
            self.win.buttons["Sign"].click()
        self.assertIsNone(self.win.pending_sign)
        self.assertEqual(self.win.mode, "Read")
        self.start_sign()
        self.win.escape()
        self.assertIsNone(self.win.pending_sign)
        self.assertEqual(self.win.data, initial)
        self.assertFalse(self.win.past)

    def test_search_cannot_change_the_page_during_placement(self):
        volume = self.root / "Many pages.pdf"
        with pdf.open() as doc:
            for n in range(45):
                doc.new_page().insert_text((40, 40), f"Section {n}")
            doc.save(volume)
        self.assertTrue(self.win.load(volume))
        self.win.findbox.setText("Section 42")
        self.win.search(1)
        self.assertIsNotNone(self.win.worker)
        self.start_sign()
        self.assertIsNone(self.win.worker)
        self.win.search(1)
        self.app.processEvents()
        self.assertIsNone(self.win.worker)
        self.assertEqual(self.win.n, 0)
        self.assertIsNotNone(self.win.pending_sign)
        self.win.escape()
        self.assertEqual(self.win.mode, "Read")

    def crop_dialog(self):
        dialog = self.dialog()
        self.assertTrue(dialog.open_image(self.path))
        self.app.processEvents()
        dialog.tool_buttons["Crop"].click()
        return dialog

    def drag_crop(self, dialog, first, last):
        canvas = dialog.canvas
        target = canvas.target()
        w, h = dialog.model.image.size

        def at(x, y):
            return (
                target.topLeft()
                + QPointF(
                    (x + 0.5) * target.width() / w, (y + 0.5) * target.height() / h
                )
            ).toPoint()

        QTest.mousePress(canvas, Qt.LeftButton, pos=at(*first))
        QTest.mouseMove(canvas, at(*last))
        QTest.mouseRelease(canvas, Qt.LeftButton, pos=at(*last))
        self.app.processEvents()
        return canvas.frame.box

    def test_crop_preview_resize_move_and_undo(self):
        d = self.crop_dialog()
        self.assertFalse(d.use.isEnabled())
        self.assertFalse(d.apply_crop_button.isEnabled())
        self.assertEqual(self.drag_crop(d, (150, 64), (20, 10)), (20, 10, 151, 65))
        self.assertIn("131 × 55", d.crop_size.text())
        self.assertEqual(self.drag_crop(d, (80, 40), (84, 42)), (24, 12, 155, 67))
        self.assertEqual(self.drag_crop(d, (155, 67), (182, 82)), (24, 12, 180, 80))
        self.assertEqual(d.model.image.size, (180, 80))
        d.canvas.grab()
        QTest.keyClick(d.canvas, Qt.Key_Return)
        self.assertEqual(d.model.image.size, (156, 68))
        self.assertEqual(d.canvas.source.size().toTuple(), (156, 68))
        self.assertTrue(d.use.isEnabled())
        self.assertFalse(d.trim.isChecked())
        d.undo_button.click()
        self.assertEqual(d.canvas.source.size().toTuple(), (180, 80))
        self.assertTrue(d.trim.isChecked())
        d.redo_button.click()
        self.assertEqual(d.canvas.source.size().toTuple(), (156, 68))
        d.use.click()
        with Image.open(BytesIO(d.mark.png)) as png, Image.open(self.path) as source:
            self.assertEqual(png.size, (156, 68))
            self.assertEqual(
                png.convert("RGB").tobytes(), source.crop((24, 12, 180, 80)).tobytes()
            )
        self.assertEqual(self.path.read_bytes(), self.original)

    def test_crop_cancel_selection_and_zoom(self):
        d = self.crop_dialog()
        self.drag_crop(d, (11, 11), (150, 60))
        QTest.keyClick(d.canvas, Qt.Key_Escape)
        self.assertTrue(d.isVisible())
        self.assertIsNone(d.canvas.frame.box)
        self.assertFalse(d.model.history)
        self.assertEqual(d.model.image.size, (180, 80))
        d.auto.click()
        d.model.select("Box", [(2, 1), (170, 70)])
        d.refresh()
        d.tool_buttons["Crop"].click()
        self.assertEqual(d.canvas.frame.box, (2, 1, 171, 71))
        d.cancel_crop_button.click()
        self.assertIsNotNone(d.model.selection)
        d.tool_buttons["Crop"].click()
        d.plus.click()
        self.app.processEvents()
        self.assertEqual(d.canvas.frame.box, (2, 1, 171, 71))
        d.apply_crop_button.click()
        self.assertEqual(d.model.image.size, (169, 70))
        self.assertEqual(d.zoom, 1)
        self.assertIsNone(d.model.selection)
        d.use.click()
        with Image.open(BytesIO(d.mark.png)) as png:
            self.assertEqual(png.size, (169, 70))
            self.assertEqual(png.getpixel((0, 0)), (0, 0, 0, 0))

    def test_crop_cannot_submit_stale_or_blank_area(self):
        d = self.crop_dialog()
        self.drag_crop(d, (48, 12), (164, 65))
        self.assertTrue(d.open_image(self.path))
        self.assertIsNone(d.canvas.frame.box)
        self.assertEqual(d.canvas.tool, "Wand")
        self.assertEqual(d.model.image.size, (180, 80))
        d.auto.click()
        d.tool_buttons["Crop"].click()
        self.drag_crop(d, (15, 1), (80, 10))
        d.apply_crop_button.click()
        self.assertFalse(d.use.isEnabled())
        d.undo_button.click()
        self.assertTrue(d.use.isEnabled())
        self.assertEqual(d.model.image.size, (180, 80))

    def test_modal_to_placement_to_saved_pdf(self):
        win = self.win
        initial = win.data

        def choose_image():
            dlg = self.app.activeModalWidget()
            try:
                dlg.open_image(self.path)
                dlg.auto.click()
                dlg.width_box.setValue(110)
                dlg.use.click()
            finally:
                if dlg.isVisible():
                    dlg.reject()

        QTimer.singleShot(0, choose_image)
        win.buttons["Sign"].click()
        self.assertEqual(win.mode, "Sign")
        self.assertIs(win.data, initial)
        QTest.keyClick(win.canvas, Qt.Key_Plus)
        self.assertAlmostEqual(win.pending_sign.size, 121)
        win.click_tool("Sign", (win.width_pt - 12, 35))
        self.assertEqual(win.mode, "Sign")
        self.assertIs(win.data, initial)
        pos = QPoint(round(85 * win.scale), round(120 * win.scale))
        QTest.mouseMove(win.canvas, pos)
        win.canvas.grab()
        QTest.mouseClick(win.canvas, Qt.LeftButton, pos=pos)
        self.assertEqual(win.mode, "Read")
        self.assertIsNone(win.pending_sign)
        self.assertIn(self.path, win.input_paths)
        with self.assertRaises(ValueError):
            win.protect_inputs(self.path)
        placed = win.data
        self.assertNotEqual(placed, initial)
        win.undo.click()
        self.assertEqual(win.data, initial)
        win.redo.click()
        self.assertEqual(win.data, placed)
        out = self.root / "with-mark.pdf"
        with patch.object(
            QFileDialog, "getSaveFileName", return_value=(str(out), "PDF")
        ):
            self.assertTrue(win.export())
        with pdf.open(out) as doc:
            page = doc[0]
            box = pdf.Rect(page.get_image_info()[0]["bbox"])
            self.assertAlmostEqual(box.width, 121, places=2)
            self.assertAlmostEqual(box.x0, 85, delta=1)
            self.assertGreater(page.get_images()[0][1], 0)
        self.assertEqual(self.source.read_bytes(), initial)
        self.assertEqual(self.path.read_bytes(), self.original)


if __name__ == "__main__":
    unittest.main()
