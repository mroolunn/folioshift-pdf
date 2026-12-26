"""Commands attached to the desktop document view."""

import json
import sys
from pathlib import Path

from PySide6.QtCore import QIODevice, QProcess, QRectF, QSaveFile
from PySide6.QtGui import QImage, QPainter
from PySide6.QtPrintSupport import QPrintDialog, QPrinter, QPrintPreviewDialog
from PySide6.QtWidgets import (
    QFileDialog,
    QInputDialog,
    QMenu,
    QMessageBox,
)

import document_tools as docs
import engine
from engine import pdf
from signature_preview import SignaturePreview
from signature_ui import signature


class Actions:
    def begin_signature(self):
        if self.readonly or not self.data or not self.edit.apply():
            self.buttons["Sign"].setChecked(self.mode == "Sign")
            return
        if self.pending_sign:
            self.select_tool("Read")
        if self.worker is not None:
            self.clear_search()
            self.instructions()
        mark = signature(self)
        if not mark:
            self.buttons["Sign"].setChecked(self.mode == "Sign")
            return
        self.pending_sign = SignaturePreview(mark)
        self.select_tool("Sign")
        self.canvas.setFocus()

    def placing_signature(self):
        if self.pending_sign is None:
            return False
        self.status.setText(
            "The signature is still a preview. Click the page to place it or press Esc to cancel."
        )
        self.canvas.setFocus()
        return True

    def protect_inputs(self, path):
        views = (
            [self]
            if self.workspace is None
            else [self.workspace.widget(i) for i in range(self.workspace.count())]
        )
        for view in views:
            for original in getattr(view, "input_paths", ()):
                if (
                    path.resolve() == original.resolve()
                    or path.exists()
                    and original.exists()
                    and path.samefile(original)
                ):
                    raise ValueError(
                        "Choose another name. This file is a source document in an open tab."
                    )

    def make_document(self, kind):
        paths = []
        if kind != "Blank":
            fmt = "PDF (*.pdf)" if kind == "Combine" else "Images (*.png *.jpg *.jpeg)"
            paths = QFileDialog.getOpenFileNames(
                self, "Choose files in page order", "", fmt
            )[0]
            if not paths:
                return
        try:
            data = docs.create_document(paths)
            self.route_open(Path.home() / (kind + " - untitled.pdf"), data, paths)
        except Exception as exc:
            QMessageBox.warning(self, "Cannot create PDF", str(exc))

    def record_data(self, data, n=None):
        if self.readonly or data == self.data:
            return
        self.record(self.past)
        self.future.clear()
        self.data = data
        if n is not None:
            self.n = n
        self.render()

    def click_tool(self, tool, xy):
        if self.readonly:
            return
        value = None
        try:
            if tool in ("Fill form", "Add tick"):
                field = engine.form_field(self.data, self.n, xy)
                if field:
                    if field["readonly"]:
                        raise ValueError("This field is read only.")
                    if (
                        field["kind"] not in ("radio", "checkbox")
                        and tool == "Add tick"
                    ):
                        raise ValueError("Use Fill form to edit this field.")
                    name = field["name"] or "Field"
                    if field["kind"] == "text":
                        dialog = (
                            QInputDialog.getMultiLineText
                            if field["multiline"]
                            else QInputDialog.getText
                        )
                        value, ok = dialog(
                            self, "Fill form", name, text=str(field["value"] or "")
                        )
                        if not ok:
                            return
                    if field["kind"] == "choice":
                        choices = field["choices"]
                        current = (
                            choices.index(field["value"])
                            if field["value"] in choices
                            else 0
                        )
                        if not choices:
                            raise ValueError("This field has no available choices.")
                        value, ok = QInputDialog.getItem(
                            self, "Fill form", name, choices, current, False
                        )
                        if not ok:
                            return
                elif tool == "Fill form":
                    raise ValueError(
                        "Select a highlighted field. Use Add text or Add tick on a flat form."
                    )
                data = engine.place(self.data, self.n, tool, xy, value)
            else:
                if tool == "Comment":
                    value, ok = QInputDialog.getMultiLineText(
                        self, "Add comment", "Note"
                    )
                    if not ok or not value.strip():
                        return
                elif tool in ("Underline", "Strikeout"):
                    if self.canvas.hit is None:
                        return
                    value = self.items[self.canvas.hit]["bbox"]
                elif tool == "Sign":
                    if not self.pending_sign:
                        self.begin_signature()
                        return
                    tool, value = self.pending_sign.payload()
                elif tool == "Image":
                    path = QFileDialog.getOpenFileName(
                        self, "Insert image", "", "Images (*.png *.jpg *.jpeg)"
                    )[0]
                    if not path:
                        return
                    width, ok = QInputDialog.getInt(
                        self, "Insert image", "Width in points", 144, 1, 5000
                    )
                    if not ok:
                        return
                    value = (path, width)
                data = docs.annotate(self.data, self.n, tool, xy, value)
            self.record_data(data)
            if tool in ("Sign", "Signature image"):
                if self.pending_sign.path is not None:
                    self.input_paths.add(self.pending_sign.path)
                self.select_tool("Read")
                self.status.setText(
                    "Signature placed  •  Ctrl+Z to undo  •  Save a copy to keep it"
                )
            if tool == "Image":
                self.input_paths.add(Path(value[0]))
            if tool in ("Fill form", "Add tick") and field:
                updated = engine.form_field(self.data, self.n, xy)
                text = (
                    str(updated["value"]) if field["kind"] == "checkbox" else "Updated"
                )
                self.status.setText(f"{field['name']}  ·  {text}  ·  Ctrl+Z to undo")
        except Exception as exc:
            self.status.setText(str(exc))

    def organize(self):
        if self.placing_signature():
            return
        if not self.data or self.readonly or not self.edit.apply():
            return
        m = QMenu(self)
        for key, text in [
            ("left", "Rotate left"),
            ("right", "Rotate right"),
            ("move", "Move to page…"),
            ("duplicate", "Duplicate page"),
            ("blank", "Insert blank page"),
            ("insert", "Insert PDF or images…"),
            ("delete", "Delete page"),
            ("extract", "Extract pages…"),
            ("split", "Split after this page…"),
        ]:
            a = m.addAction(text)
            a.setData(key)
            if key in ("move", "delete") and self.count < 2:
                a.setEnabled(False)
            if key == "split" and self.n == self.count - 1:
                a.setEnabled(False)
        chosen = m.exec(self.organizer.mapToGlobal(self.organizer.rect().bottomLeft()))
        if chosen:
            self.apply_organize(chosen.data())

    def apply_organize(self, op, arg=None):
        if not self.data or self.readonly or not self.edit.apply():
            return
        try:
            if op == "insert" and arg is None:
                arg = QFileDialog.getOpenFileNames(
                    self,
                    "Insert after current page",
                    "",
                    "PDF or image (*.pdf *.jpg *.jpeg *.png)",
                )[0]
                if not arg:
                    return
            if (
                op == "delete"
                and QMessageBox.question(
                    self,
                    "Delete page",
                    f"Remove page {self.n + 1}?",
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.No,
                )
                != QMessageBox.Yes
            ):
                return
            if op == "move" and arg is None:
                dest, ok = QInputDialog.getInt(
                    self, "Move page", "New page number", self.n + 1, 1, self.count
                )
                if not ok:
                    return
                arg = dest - 1
            if op == "extract":
                first, ok = QInputDialog.getInt(
                    self, "Extract pages", "From page", self.n + 1, 1, self.count
                )
                if not ok:
                    return
                last, ok = QInputDialog.getInt(
                    self, "Extract pages", "Through page", first, first, self.count
                )
                if not ok:
                    return
                return self.save_range(first - 1, last - 1)
            if op == "split":
                first = self.range_path(0, self.n)
                if not first:
                    return
                second = self.range_path(self.n + 1, self.count - 1)
                if not second:
                    return
                if (
                    first.resolve() == second.resolve()
                    or first.exists()
                    and second.exists()
                    and first.samefile(second)
                ):
                    raise ValueError(
                        "Choose two different filenames for the split PDFs."
                    )
                part1 = docs.extract(self.data, 0, self.n)
                part2 = docs.extract(self.data, self.n + 1, self.count - 1)
                engine.save_copy(part1, self.source, first)
                try:
                    engine.save_copy(part2, self.source, second)
                except Exception as e:
                    raise ValueError(
                        f"Saved {first.name}. Second file failed: {e}"
                    ) from e
                self.status.setText(f"Split into {first.name} and {second.name}")
                return
            data, n = docs.change_pages(self.data, self.n, op, arg)
            self.record_data(data, n)
            if op == "insert":
                self.input_paths.update(map(Path, arg))
            self.pagesbutton.setChecked(True)
            self.show_pages()
            self.status.setText(
                "Pages updated  ·  Ctrl+Z to undo  ·  Save a copy to keep changes"
            )
        except Exception as exc:
            self.status.setText(str(exc))

    def range_path(self, a, b):
        target = QFileDialog.getSaveFileName(
            self,
            "Extract pages",
            str(self.source.with_name(f"{self.source.stem} - {a + 1}-{b + 1}.pdf")),
            "PDF (*.pdf)",
        )[0]
        if not target:
            return False
        self.protect_inputs(Path(target))
        return Path(target)

    def save_range(self, a, b):
        target = self.range_path(a, b)
        if not target:
            return False
        engine.save_copy(docs.extract(self.data, a, b), self.source, target)
        self.status.setText(f"Extracted pages {a + 1}–{b + 1} to {Path(target).name}")
        return True

    def export_more(self):
        if self.placing_signature():
            return
        if not self.data or self.readonly or not self.edit.apply():
            return
        m = QMenu(self)
        for fmt, title in [
            ("png", "Current page as PNG"),
            ("jpg", "Current page as JPEG"),
            ("txt", "Document text (UTF-8)"),
            ("pdf", "Extract PDF pages…"),
        ]:
            m.addAction(title).setData(fmt)
        a = m.exec(self.convert.mapToGlobal(self.convert.rect().bottomLeft()))
        if not a:
            return
        ext = a.data()
        if ext == "pdf":
            return self.apply_organize("extract")
        target = QFileDialog.getSaveFileName(
            self,
            "Export",
            str(self.source.with_suffix("." + ext)),
            f"{ext.upper()} (*.{ext})",
        )[0]
        if not target:
            return
        try:
            path = Path(target)
            self.protect_inputs(path)
            if path.suffix.lower() != "." + ext or (
                path.exists() and self.source.exists() and path.samefile(self.source)
            ):
                raise ValueError(f"Choose a different .{ext} file.")
            with pdf.open(stream=self.data, filetype="pdf") as d:
                if ext == "txt":
                    content = "\n\f\n".join(p.get_text(sort=True) for p in d).encode(
                        "utf8"
                    )
                else:
                    p = d[self.n]
                    scale = min(2.5, 6000 / max(p.rect.width, p.rect.height))
                    content = p.get_pixmap(matrix=pdf.Matrix(scale, scale)).tobytes(ext)
            out = QSaveFile(target)
            if (
                not out.open(QIODevice.WriteOnly)
                or out.write(content) != len(content)
                or not out.commit()
            ):
                raise OSError(out.errorString())
            self.status.setText("Exported  ·  " + path.name)
        except Exception as e:
            QMessageBox.warning(self, "Export failed", str(e))

    def paint_document(self, printer):
        with pdf.open(stream=self.data, filetype="pdf") as doc:
            painter = QPainter()
            if not painter.begin(printer):
                raise OSError("Cannot start print job.")
            try:
                first, last = (printer.fromPage() or 1), (printer.toPage() or len(doc))
                if printer.printRange() == QPrinter.CurrentPage:
                    first = last = self.n + 1
                for i in range(first - 1, min(last, len(doc))):
                    if i != first - 1 and not printer.newPage():
                        raise OSError("Unable to print the next page.")
                    page = doc[i]
                    area = QRectF(printer.pageRect(QPrinter.DevicePixel))
                    if not printer.fullPage():
                        area.moveTo(0, 0)
                    ratio = min(
                        area.width() / page.rect.width, area.height() / page.rect.height
                    )
                    zoom = min(
                        ratio, 300 / 72, 5100 / max(page.rect.width, page.rect.height)
                    )
                    pix = page.get_pixmap(matrix=pdf.Matrix(zoom, zoom), alpha=False)
                    image = QImage(
                        pix.samples,
                        pix.width,
                        pix.height,
                        pix.stride,
                        QImage.Format_RGB888,
                    ).copy()
                    rect = QRectF(
                        0, 0, page.rect.width * ratio, page.rect.height * ratio
                    )
                    rect.moveCenter(area.center())
                    painter.drawImage(rect, image)
            finally:
                painter.end()

    def print_pdf(self, preview=True):
        if self.placing_signature():
            return
        if not self.data or not self.edit.apply():
            return
        if not self.print_allowed:
            self.status.setText("This PDF restricts printing.")
            return
        printer = QPrinter(QPrinter.HighResolution)
        printer.setDocName(self.source.stem)

        def paint(device):
            try:
                self.paint_document(device)
            except Exception as e:
                QMessageBox.warning(self, "Print failed", str(e))

        if preview:
            dlg = QPrintPreviewDialog(printer, self)
            dlg.paintRequested.connect(paint)
            dlg.exec()
        else:
            dlg = QPrintDialog(printer, self)
            dlg.setMinMax(1, self.count)
            dlg.setOption(QPrintDialog.PrintCurrentPage, True)
            if dlg.exec():
                paint(printer)

    def cancel_worker(self):
        job = getattr(self, "worker", None)
        if job is not None:
            self.worker = None
            job.kill()
            job.waitForFinished(2000)
            job.deleteLater()

    def start_search(self, term, step, key):
        # MuPDF document access stays in its own process, never crosses Qt threads.
        self.cancel_worker()
        proc = QProcess(self)
        self.worker = proc
        self.status.setText("Searching all pages…   ·   Esc to cancel")

        def done(code, exit_status):
            if self.worker is not proc:
                return
            self.worker = None
            proc.deleteLater()
            if key != (id(self.data), self.findbox.text().strip()):
                return
            try:
                if code or exit_status != QProcess.NormalExit:
                    raise ValueError()
                hits = json.loads(
                    bytes(proc.readAllStandardOutput()).split(b"FOLIO_RESULTS:")[-1]
                )
                self.use_hits(hits, step, key)
            except (ValueError, TypeError):
                self.status.setText("Unable to search this document.")

        def failed(err):
            if err == QProcess.FailedToStart and self.worker is proc:
                self.worker = None
                proc.deleteLater()
                self.status.setText(
                    "Could not start background search. Reopen FolioShift and try again."
                )

        proc.errorOccurred.connect(failed)
        proc.finished.connect(done)
        args = (
            []
            if getattr(sys, "frozen", False)
            else [str(Path(__file__).with_name("editor.py"))]
        )
        proc.start(sys.executable, args + ["--find-worker"])
        proc.write(json.dumps(term).encode() + b"\n")
        proc.write(self.data)
        proc.closeWriteChannel()
