"""Desktop regressions with synthetic files and a virtual PDF printer."""

import os
import tempfile
import unittest
from pathlib import Path
from time import monotonic
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import Qt
from PySide6.QtPrintSupport import QPrinter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from editor import Workspace, style
from engine import pdf
from studio import switch_theme
from test_selection import sample


class DesktopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyle("Fusion")
        cls.app.setStyleSheet(style)

    def pump(self):
        for _ in range(5):
            self.app.processEvents()

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.root = Path(self.folder.name)
        self.src = self.root / "Source.pdf"
        self.src.write_bytes(sample())
        self.workspace = Workspace()
        self.workspace.setAttribute(Qt.WA_DontShowOnScreen, True)
        self.workspace.resize(1093, 550)
        self.workspace.show()
        self.workspace.open_doc(self.src)
        self.w = self.workspace.currentWidget()
        self.pump()

    def tearDown(self):
        for index in range(self.workspace.count()):
            self.workspace.widget(index).cancel_worker()
        self.workspace.hide()
        self.workspace.deleteLater()
        self.pump()
        self.folder.cleanup()

    def test_compact_work_area(self):
        w = self.w
        w.pagesbutton.click()
        self.workspace.resize(800, 490)
        self.pump()
        self.assertLess(w.pages.x(), w.view.x())
        self.assertLess(w.view.x(), w.panel.x())
        self.assertTrue(w.pagesbutton.accessibleName())
        self.assertFalse(w.pagesbutton.text())
        self.assertTrue(w.save.isVisible())
        self.assertTrue(w.findbox.isVisible())
        self.workspace.resize(1120, 640)
        self.pump()
        self.assertEqual(w.pagesbutton.text(), "Pages")
        self.assertEqual(w.open_button.text(), "Open PDF")
        self.assertTrue(w.wordmark.isVisible())

    def test_home_launches_and_recents(self):
        home = self.workspace.home()
        self.pump()
        self.assertTrue(home.recent.isVisible())
        self.assertFalse(home.open_button.isVisible())
        from PySide6.QtWidgets import QPushButton

        controls = {b.text(): b for b in home.home.findChildren(QPushButton)}
        with patch.object(home, "make_document") as create:
            for title, kind in [
                ("Blank PDF", "Blank"),
                ("Combine PDFs", "Combine"),
                ("Images to PDF", "Images"),
            ]:
                controls[title].click()
                create.assert_called_with(kind)
        with patch.object(
            QFileDialog, "getOpenFileName", return_value=(str(self.src), "")
        ):
            controls["Open PDF"].click()
        self.pump()
        self.assertTrue(home.open_button.isVisible())
        self.assertFalse(home.home.isVisible())
        self.assertEqual(home.source, self.src)

    def test_zoom_fit_search_and_theme(self):
        w = self.w
        w.select_tool("Select & move")
        w.canvas.select.ids = {0}
        w.zoom(1.25)
        self.assertEqual(w.canvas.select.ids, {0})
        w.zoom(0)
        w.pagesbutton.click()
        self.pump()
        self.assertEqual(w.view.horizontalScrollBar().maximum(), 0)
        w.findbox.setText("Survey")
        w.search(1)
        self.assertIsNotNone(w.found)
        w.zoom(1.1)
        self.assertIsNotNone(w.found)
        self.assertEqual(w.canvas.select.ids, {0})
        switch_theme()
        self.pump()
        self.assertTrue(self.app.property("dark"))
        switch_theme()
        self.assertTrue(w.view.isVisible())

    def test_form_tab_and_saved_copy(self):
        w = self.w
        w.select_tool("Fill form")
        QTest.keyClick(w.canvas, Qt.Key_Tab)
        self.assertEqual(w.field_index, 0)
        QTest.keyClick(w.canvas, Qt.Key_Space)
        target = self.root / "Filled.pdf"
        with patch.object(
            QFileDialog, "getSaveFileName", return_value=(str(target), "")
        ):
            self.assertTrue(w.export())
        self.assertEqual(w.last_copy, target)
        w.select_tool("Read")
        self.assertTrue(w.copy_info.isVisible())
        with pdf.open(target) as d:
            self.assertEqual(next(d[0].widgets()).field_value, "Yes")
        with pdf.open(self.src) as d:
            self.assertEqual(next(d[0].widgets()).field_value, "Off")
        w.open_copy()
        self.assertEqual(self.workspace.count(), 2)
        with self.assertRaises(ValueError):
            w.protect_inputs(target)

    def test_pages_history(self):
        w = self.w
        w.apply_organize("blank")
        self.assertEqual((w.count, w.n), (3, 1))
        w.apply_organize("move", 2)
        self.assertEqual(w.n, 2)
        w.undo.click()
        w.undo.click()
        self.assertEqual((w.count, w.n), (2, 0))
        w.redo.click()
        self.assertEqual((w.count, w.pages.count()), (3, 3))
        w.apply_organize("right")
        with pdf.open(stream=w.data, filetype="pdf") as d:
            self.assertEqual(d[w.n].rotation, 90)
        with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
            w.apply_organize("delete")
        self.assertEqual(w.count, 2)

    def test_split_cannot_overwrite_first_half(self):
        first = self.root / "first.pdf"
        second = self.root / "second.pdf"
        with patch.object(
            QFileDialog, "getSaveFileName", return_value=(str(first), "")
        ):
            self.w.apply_organize("split")
        self.assertFalse(first.exists())
        with patch.object(
            QFileDialog, "getSaveFileName", side_effect=[(str(first), ""), ("", "")]
        ):
            self.w.apply_organize("split")
        self.assertFalse(first.exists())
        with patch.object(
            QFileDialog,
            "getSaveFileName",
            side_effect=[(str(first), ""), (str(second), "")],
        ):
            self.w.apply_organize("split")
        with pdf.open(first) as a, pdf.open(second) as b:
            self.assertEqual((len(a), len(b)), (1, 1))
            self.assertTrue(a[0].search_for("Site visit"))
            self.assertTrue(b[0].search_for("Follow-up"))

    def test_signature_cannot_cover_fields(self):
        from document_tools import annotate

        with self.assertRaisesRegex(ValueError, "form field"):
            annotate(self.w.data, 0, "Sign", (42, 425), [[(0, 0), (25, 14)]])

    def test_print_range(self):
        dest = self.root / "printed.pdf"
        printer = QPrinter(QPrinter.HighResolution)
        printer.setOutputFormat(QPrinter.PdfFormat)
        printer.setOutputFileName(str(dest))
        printer.setFromTo(2, 2)
        self.w.paint_document(printer)
        with pdf.open(dest) as d:
            self.assertEqual(len(d), 1)
            self.assertTrue(d[0].get_images())

    def test_search_worker(self):
        src = self.root / "Volume.pdf"
        with pdf.open() as d:
            for i in range(45):
                d.new_page().insert_text((40, 50), f"Work item {i}")
            d.save(src)
        w = self.w
        w.load(src)
        w.findbox.setText("Work")
        w.search(1)
        self.assertIsNotNone(w.worker)
        w.escape()
        self.assertIsNone(w.worker)
        w.search(1)
        deadline = monotonic() + 20
        while w.worker and monotonic() < deadline:
            QTest.qWait(25)
        self.assertIsNone(w.worker)
        self.assertEqual(len(w.results), 45)
        self.assertIsNotNone(w.found)


if __name__ == "__main__":
    unittest.main()
