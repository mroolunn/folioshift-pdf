"""FolioShift signature editor. The document receives only a finished mark."""

from PySide6.QtCore import QEvent, QSize, Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QStackedWidget,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from signature_canvas import InkPad, SignatureCanvas
from signature_crop import CropFrame
from signature_edit import SignatureEdit
from studio import icon


def _button(text, fn=None, art="", hint="", primary=False):
    btn = QPushButton(text)
    btn.setAutoDefault(False)
    btn.setCursor(Qt.PointingHandCursor)
    if primary:
        btn.setObjectName("primary")
    if art:
        btn.setIcon(icon(art, primary))
        btn.setIconSize(QSize(17, 17))
    if hint:
        btn.setToolTip(hint)
        btn.setAccessibleName(text or hint)
    if fn:
        btn.clicked.connect(lambda: fn())
    return btn


def _strip(*widgets):
    row = QHBoxLayout()
    row.setSpacing(6)
    for item in widgets:
        if item is None:
            row.addStretch()
        else:
            row.addWidget(item)
    return row


def _title(text, style="hint"):
    label = QLabel(text)
    label.setTextFormat(Qt.PlainText)
    label.setObjectName(style)
    return label


def _slider(layout, name, value, low=0, high=100, unit="%"):
    label = _title(name, "setting")
    amount = _title(f"{value}{unit}")
    slider = QSlider(Qt.Horizontal)
    slider.setRange(low, high)
    slider.setValue(value)
    slider.setAccessibleName(name)
    slider.amount = amount
    slider.valueChanged.connect(lambda v: amount.setText(f"{v}{unit}"))
    slider.sliderMoved.connect(lambda v: amount.setText(f"{v}{unit}"))
    layout.addLayout(_strip(label, None, amount))
    layout.addWidget(slider)
    return slider


class SignatureDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Add a signature  ·  FolioShift PDF")
        self.setAcceptDrops(True)
        self.setSizeGripEnabled(True)
        self.mark = None
        self.model = None
        self.zoom = 1
        dark = QApplication.instance().property("dark")
        edge = "#40536a" if dark else "#cfdae4"
        active = "#85e3c9" if dark else "#08695f"
        self.setStyleSheet(
            """
            QLabel#setting {font:600 10pt 'Segoe UI'}
            QLabel#sectionTitle {font:600 13pt 'Segoe UI'}
            QWidget#drop {border:2px dashed EDGE;border-radius:12px}
            QSlider::groove:horizontal {background:EDGE;height:4px;border-radius:2px}
            QSlider::sub-page:horizontal {background:ACTIVE;border-radius:2px}
            QSlider::handle:horizontal {background:ACTIVE;border:1px solid ACTIVE;
                width:12px;margin:-5px 0;border-radius:7px}
            QSlider:horizontal {min-height:18px}
            QPushButton#toggle:checked {border:1px solid ACTIVE}
        """.replace("EDGE", edge).replace("ACTIVE", active)
        )
        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 12, 16, 14)
        outer.setSpacing(10)
        self.tabs = QTabWidget()
        outer.addWidget(self.tabs, 1)
        self.stack = QStackedWidget()
        self.stack.addWidget(self._empty())
        self.stack.addWidget(self._editor())
        self.tabs.addTab(self.stack, icon("Image"), "From image")
        self.tabs.addTab(self._drawing(), icon("Sign"), "Draw by hand")
        self.width_box = QSpinBox()
        self.width_box.setRange(1, 5000)
        self.width_box.setValue(144)
        self.width_box.setSuffix(" pt")
        self.width_box.setAccessibleName("Signature width in PDF points")
        self.width_box.setToolTip(
            "72 points = 1 inch. Use + or − to resize on the page."
        )
        self.width_box.setButtonSymbols(QSpinBox.NoButtons)
        self.width_box.setFixedWidth(92)
        self.use = _button("Use signature", self.accept, "Sign", primary=True)
        outer.addLayout(
            _strip(
                _title("Width", "setting"),
                self.width_box,
                None,
                _title("Visual mark only  ·  No certificate"),
                None,
                _button("Cancel", self.reject),
                self.use,
            )
        )
        self.tabs.currentChanged.connect(self.sync)
        self.pad.changed.connect(self.sync)
        self.canvas.edited.connect(self.refresh)
        self.canvas.cropChanged.connect(self.update_crop)
        self.sync()
        for key, fn in (
            ("Ctrl+Z", self.undo),
            ("Ctrl+Y", self.redo_button.click),
            ("Delete", self.delete_selection),
            ("Ctrl+O", self.browse),
        ):
            QShortcut(QKeySequence(key), self, activated=fn)
        screen = self.screen().availableGeometry()
        self.resize(min(940, screen.width() - 48), min(590, screen.height() - 68))

    def _empty(self):
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.setContentsMargins(0, 12, 0, 0)
        drop = QWidget()
        drop.setObjectName("drop")
        outer.addWidget(drop)
        layout = QVBoxLayout(drop)
        layout.setSpacing(12)
        layout.addStretch()
        image = QLabel()
        image.setPixmap(icon("Image").pixmap(48, 48))
        load = _button("Choose image…", self.browse, "Open", primary=True)
        for w in (
            image,
            _title("Drop a signature image here", "sectionTitle"),
            _title("PNG, JPEG, WebP or BMP   ·   Up to 64 MB and 48 MP"),
            load,
        ):
            layout.addWidget(w, 0, Qt.AlignHCenter)
        layout.addSpacing(5)
        layout.addWidget(
            _title("Use dark ink on light paper for best results."), 0, Qt.AlignHCenter
        )
        layout.addWidget(
            _title("Edits stay on this computer. Your source file stays unchanged."),
            0,
            Qt.AlignHCenter,
        )
        layout.addStretch()
        return page

    def _drawing(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        self.pad = InkPad()
        self.undo_ink = _button("Undo stroke", self.pad.undo, "Undo")
        self.clear_ink = _button("Clear", lambda: self.pad.undo(True))
        layout.addLayout(
            _strip(
                _title("Draw with the mouse or pen above the guideline."),
                None,
                self.undo_ink,
                self.clear_ink,
            )
        )
        layout.addWidget(self.pad, 1)
        return page

    def _editor(self):
        page = QWidget()
        layout = QHBoxLayout(page)
        layout.setContentsMargins(0, 10, 0, 0)
        layout.setSpacing(16)
        left = QVBoxLayout()
        layout.addLayout(left, 1)
        self.undo_button = _button("", self.undo, "Undo", "Undo  ·  Ctrl+Z")
        self.redo_button = _button(
            "", lambda: self.change("redo"), "Redo", "Redo  ·  Ctrl+Y"
        )
        self.reset_button = _button(
            "Reset", lambda: self.change("reset"), hint="Return to the original image"
        )
        self.before = _button("Hold for original", hint="Press and hold to compare")
        self.before.pressed.connect(lambda: self.compare(True))
        self.before.released.connect(lambda: self.compare(False))
        left.addLayout(
            _strip(
                _button("Replace…", self.browse, "Open"),
                self.undo_button,
                self.redo_button,
                self.reset_button,
                None,
                self.before,
            )
        )
        self.view = QScrollArea()
        self.view.setWidgetResizable(True)
        self.view.setMinimumSize(270, 135)
        self.canvas = SignatureCanvas()
        self.view.setWidget(self.canvas)
        self.view.viewport().installEventFilter(self)
        left.addWidget(self.view, 1)
        self.background = QComboBox()
        self.background.addItems(["Transparency", "White paper", "Dark paper"])
        self.background.setAccessibleName("Preview background")
        self.background.currentIndexChanged.connect(self.set_background)
        self.fit = _button("Fit", lambda: self.set_zoom(1), hint="Fit preview")
        self.plus = _button(
            "", lambda: self.set_zoom(self.zoom * 1.5), "Plus", "Zoom in"
        )
        self.minus = _button(
            "", lambda: self.set_zoom(self.zoom / 1.5), "Minus", "Zoom out"
        )
        self.trim = QCheckBox("Trim margins")
        self.trim.setToolTip("Remove transparent borders before placing on the PDF")
        self.trim.setChecked(True)
        left.addLayout(
            _strip(
                self.background, None, self.minus, self.fit, self.plus, None, self.trim
            )
        )
        self.hint = _title("")
        self.hint.setMinimumHeight(34)
        self.hint.setWordWrap(True)
        self.hint.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        left.addWidget(self.hint)
        side = QScrollArea()
        side.setObjectName("rail")
        side.setWidgetResizable(True)
        side.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        controls = QWidget()
        side.setWidget(controls)
        rail = QVBoxLayout(controls)
        rail.setContentsMargins(0, 2, 6, 4)
        rail.setSpacing(6)
        self.auto = _button(
            "Remove background",
            self.toggle_auto,
            "Wand",
            "Toggle automatic removal. Manual edits are preserved.",
        )
        self.auto.setObjectName("toggle")
        self.auto.setCheckable(True)
        self.auto.setAccessibleName("Automatic background removal")
        rail.addWidget(_title("Background", "sectionTitle"))
        rail.addWidget(self.auto)
        self.strength = _slider(rail, "Strength", 50)
        self.strength.setTracking(False)
        self.strength.valueChanged.connect(self.adjust)
        rail.addSpacing(3)
        self.deselect = _button("Deselect", self.clear_selection)
        self.deselect.setObjectName("mini")
        self.deselect.setFixedHeight(24)
        rail.addLayout(
            _strip(_title("Manual tools", "sectionTitle"), None, self.deselect)
        )
        grid = QGridLayout()
        grid.setSpacing(5)
        rail.addLayout(grid)
        self.group = QButtonGroup(self)
        self.tool_buttons = {}
        for i, (name, text, art) in enumerate(
            [
                ("Wand", "Magic wand", "Wand"),
                ("Box", "Rectangle", "Box"),
                ("Lasso", "Lasso", "Lasso"),
                ("Erase", "Eraser", "Remove marks"),
                ("Restore", "Restore", "Restore"),
                ("Crop", "Crop", "Crop"),
            ]
        ):
            button = _button(text, lambda name=name: self.set_tool(name), art)
            button.setObjectName("toggle")
            button.setCheckable(True)
            self.group.addButton(button)
            self.tool_buttons[name] = button
            grid.addWidget(button, i // 2, i % 2)
        self.tool_buttons["Wand"].setChecked(True)
        self.options = QStackedWidget()
        rail.addWidget(self.options)
        wand = QWidget()
        wl = QVBoxLayout(wand)
        wl.setContentsMargins(0, 4, 0, 4)
        self.tolerance = _slider(wl, "Tolerance", 28)
        self.tolerance.valueChanged.connect(
            lambda v: setattr(self.canvas, "tolerance", v)
        )
        self.adjacent = QCheckBox("Contiguous pixels only")
        self.adjacent.setChecked(True)
        self.adjacent.toggled.connect(lambda v: setattr(self.canvas, "contiguous", v))
        wl.addWidget(self.adjacent)
        self.options.addWidget(wand)
        brush = QWidget()
        bl = QVBoxLayout(brush)
        bl.setContentsMargins(0, 4, 0, 4)
        self.size_slider = _slider(bl, "Brush size", 24, 1, 200, " px")
        self.size_slider.valueChanged.connect(
            lambda v: setattr(self.canvas, "diameter", v)
        )
        bl.addStretch()
        self.options.addWidget(brush)
        note = _title("Shift adds to the selection.\nAlt subtracts from it.")
        self.options.addWidget(note)
        crop_options = QWidget()
        crop_layout = QVBoxLayout(crop_options)
        crop_layout.setContentsMargins(0, 5, 0, 3)
        self.crop_size = _title("", "setting")
        crop_layout.addWidget(self.crop_size)
        crop_layout.addWidget(_title("Enter to apply   ·   Esc to cancel"))
        self.options.addWidget(crop_options)
        self.cancel_crop_button = _button("Cancel crop", self.cancel_crop)
        self.apply_crop_button = _button("Apply crop", self.apply_crop, primary=True)
        self.erase_area = _button(
            "Erase selected", lambda: self.change("cut"), hint="Delete selected pixels"
        )
        self.keep_area = _button(
            "Keep only",
            lambda: self.change("cut", True),
            hint="Erase outside the selection",
        )
        rail.addLayout(
            _strip(
                self.erase_area,
                self.keep_area,
                self.cancel_crop_button,
                self.apply_crop_button,
            )
        )
        self.cancel_crop_button.hide()
        self.apply_crop_button.hide()
        rail.addStretch()
        side.setFixedWidth(max(264, controls.minimumSizeHint().width() + 20))
        layout.addWidget(side)
        return page

    def eventFilter(self, obj, event):
        if (
            event.type() == QEvent.Resize
            and obj is self.view.viewport()
            and self.zoom > 1
        ):
            self.fit_canvas()
        return super().eventFilter(obj, event)

    def fit_canvas(self):
        if self.zoom <= 1 or not self.model:
            self.canvas.setMinimumSize(0, 0)
            return
        viewport = self.view.maximumViewportSize()
        w, h = self.model.original.size
        scale = (
            min((viewport.width() - 24) / w, (viewport.height() - 24) / h) * self.zoom
        )
        self.canvas.setMinimumSize(round(w * scale) + 24, round(h * scale) + 24)

    def set_zoom(self, value):
        self.zoom = max(1, min(8, value))
        self.fit_canvas()
        self.fit.setText("Fit" if self.zoom == 1 else f"{self.zoom:.1f}×")
        self.minus.setEnabled(self.zoom > 1)
        self.plus.setEnabled(self.zoom < 8)
        for bar in (self.view.horizontalScrollBar(), self.view.verticalScrollBar()):
            bar.setValue(bar.maximum() // 2)

    def set_background(self, n):
        self.canvas.background = n
        self.canvas.update()

    def set_tool(self, name):
        crop = name == "Crop"
        if crop and self.canvas.tool == "Crop":
            return
        if crop:
            self.previous_tool = self.canvas.tool
        selection = self.model.selection if self.model and crop else None
        self.canvas.frame = CropFrame(
            selection.getbbox() if selection is not None else None
        )
        self.canvas.path = []
        self.canvas.tool = name
        self.canvas.setCursor(Qt.CrossCursor)
        self.tool_buttons[name].setChecked(True)
        brush = name in ("Erase", "Restore")
        self.options.setCurrentIndex(
            {"Wand": 0, "Erase": 1, "Restore": 1, "Crop": 3}.get(name, 2)
        )
        for btn in (self.erase_area, self.keep_area, self.deselect):
            btn.setVisible(not crop)
        for btn in (self.cancel_crop_button, self.apply_crop_button):
            btn.setVisible(crop)
        for widget in (self.auto, self.strength, self.trim):
            widget.setEnabled(not crop)
        if brush:
            self.clear_selection()
        self.canvas.update()
        self.sync()

    def update_crop(self):
        box = self.canvas.frame.box
        width, height = self.model.image.size
        valid = box is not None and box != (0, 0, width, height)
        self.apply_crop_button.setEnabled(valid and self.canvas.frame.drag is None)
        if box:
            x0, y0, x1, y1 = box
            self.crop_size.setText(f"Crop   ·   {x1 - x0} × {y1 - y0} px")
            self.hint.setText(
                "Drag inside to move the frame. Drag an edge or a corner to resize it."
            )
        else:
            self.crop_size.setText(f"Image   ·   {width} × {height} px")
            self.hint.setText(
                "Drag a rectangle around the part of the image you want to keep."
            )

    def cancel_crop(self):
        if self.canvas.tool == "Crop":
            self.set_tool(self.previous_tool)

    def apply_crop(self):
        if self.canvas.tool != "Crop" or not self.apply_crop_button.isEnabled():
            return
        self.change("crop", self.canvas.frame.box)
        self.cancel_crop()

    def keyPressEvent(self, event):
        if self.tabs.currentIndex() == 0 and self.model and self.canvas.tool == "Crop":
            if event.key() == Qt.Key_Escape:
                self.cancel_crop()
                return
            if event.key() in (Qt.Key_Return, Qt.Key_Enter):
                self.apply_crop()
                return
        super().keyPressEvent(event)

    def compare(self, show):
        self.canvas.compare = show
        self.canvas.update()

    def browse(self):
        path = QFileDialog.getOpenFileName(
            self,
            "Choose a signature image",
            "",
            "Images (*.png *.jpg *.jpeg *.webp *.bmp)",
        )[0]
        if path:
            self.open_image(path)

    def dragEnterEvent(self, e):
        urls = e.mimeData().urls()
        if len(urls) == 1 and urls[0].isLocalFile():
            e.acceptProposedAction()

    def dropEvent(self, e):
        urls = e.mimeData().urls()
        if len(urls) == 1 and urls[0].isLocalFile():
            e.acceptProposedAction()
            self.open_image(urls[0].toLocalFile())

    def open_image(self, path):
        self.mark = None
        self.model = None
        self.canvas.bind(None)
        self.stack.setCurrentIndex(0)
        self.tabs.setCurrentIndex(0)
        self.sync()
        try:
            self.model = SignatureEdit(path)
        except Exception as exc:
            QMessageBox.warning(self, "Cannot open signature", str(exc))
            return False
        self.full_bounds = self.model.state.bounds
        self.before_crop_trim = None
        self.trim.setChecked(True)
        self.canvas.bind(self.model)
        self.stack.setCurrentIndex(1)
        self.set_zoom(1)
        self.set_tool("Wand")
        self.sync()
        return True

    def undo(self):
        if self.tabs.currentIndex() == 1:
            self.pad.undo()
        elif self.canvas.tool == "Crop":
            self.cancel_crop()
        else:
            self.change("undo")

    def delete_selection(self):
        if self.tabs.currentIndex() == 0 and not self.width_box.hasFocus():
            self.erase_area.click()

    def clear_selection(self):
        if self.model:
            self.model.selection = None
            self.refresh()

    def toggle_auto(self):
        self.change(
            "automatic", self.strength.value() if self.auto.isChecked() else None
        )

    def adjust(self, value):
        if self.model:
            self.change("automatic", value)

    def change(self, action, *args):
        if self.tabs.currentIndex() != 0 or not self.model:
            return
        old_bounds = self.model.state.bounds
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            getattr(self.model, action)(*args)
        finally:
            QApplication.restoreOverrideCursor()
        if old_bounds != self.model.state.bounds:
            # A hand-framed crop retains the user's chosen padding by default.
            if old_bounds == self.full_bounds:
                self.before_crop_trim = self.trim.isChecked()
            if self.model.state.bounds == self.full_bounds:
                self.trim.setChecked(self.before_crop_trim is not False)
            else:
                self.trim.setChecked(False)
            self.set_zoom(1)
        self.refresh()

    def refresh(self):
        self.canvas.refresh()
        self.sync()

    def sync(self):
        draw = self.tabs.currentIndex() == 1
        self.use.setEnabled(bool(self.pad.lines) if draw else False)
        self.clear_ink.setEnabled(bool(self.pad.lines))
        self.undo_ink.setEnabled(bool(self.pad.lines))
        if draw or not self.model:
            return
        strength = self.model.state.strength
        self.auto.setChecked(strength is not None)
        self.auto.setText(
            "Background removed" if strength is not None else "Remove background"
        )
        self.auto.setIcon(icon("Add tick" if strength is not None else "Wand"))
        self.strength.blockSignals(True)
        self.strength.setValue(strength if strength is not None else 50)
        self.strength.blockSignals(False)
        self.strength.amount.setText(f"{self.strength.value()}%")
        cropping = self.canvas.tool == "Crop"
        self.undo_button.setEnabled(cropping or bool(self.model.history))
        self.redo_button.setEnabled(not cropping and bool(self.model.future))
        self.reset_button.setEnabled(not cropping and bool(self.model.history))
        selected = self.model.selection is not None
        for button in (self.deselect, self.erase_area, self.keep_area):
            button.setEnabled(selected and not cropping)
        if cropping:
            self.update_crop()
            return
        visible = bool(self.model.image.getchannel("A").getbbox())
        self.use.setEnabled(visible and not selected)
        self.hint.setText(
            "No visible ink remains. Undo an edit or restore a stroke."
            if not visible
            else "Choose Erase selected, Keep only, Crop or Deselect for the green area."
            if selected
            else {
                "Wand": "Click a color to select it. Shift adds areas and Alt subtracts them.",
                "Box": "Drag a rectangle around the part you want to keep or erase.",
                "Lasso": "Trace a freehand outline. Release to close the selection.",
                "Erase": "Brush over stray marks to erase them. Undo reverses one stroke.",
                "Restore": "Brush to bring back pixels from the original image.",
            }[self.canvas.tool]
        )

    def accept(self):
        if not self.use.isEnabled():
            return
        width = self.width_box.value()
        try:
            self.mark = (
                self.pad.strokes(width)
                if self.tabs.currentIndex() == 1
                else self.model.export(width, self.trim.isChecked())
            )
        except ValueError as exc:
            self.hint.setText(str(exc))
            return
        if self.mark:
            super().accept()


def signature(parent):
    dialog = SignatureDialog(parent)
    try:
        return dialog.mark if dialog.exec() else None
    finally:
        dialog.deleteLater()
