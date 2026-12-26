"""Window controls shared by the standalone view and tabbed workspace."""

from pathlib import Path

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QLineEdit,
    QListWidget,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from about import show_about
from app_version import VERSION
from home_view import build_home
from studio import decorate, icon, style_header_icons, switch_theme


class Thumbnails(QListWidget):
    """Drag onto a page to move there. The PDF is always the source of truth."""

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setDragDropMode(QAbstractItemView.InternalMove)
        self.setDefaultDropAction(Qt.MoveAction)
        self.setDragDropOverwriteMode(False)
        self.setToolTip("Click to navigate or drag a page onto its new position")

    def dropEvent(self, event):
        if self.win.readonly or event.source() is not self:
            event.ignore()
            return
        pos = event.position().toPoint()
        target = self.indexAt(pos).row()
        if target < 0:
            event.ignore()
            return
        source = self.currentRow()
        # Prevent Qt moving the list model again after our command.
        event.ignore()
        if source >= 0 and source != target:
            self.win.page(source)
            if self.win.n == source:
                self.win.apply_organize("move", target)


def fit_header(win):
    """Switch to icon controls before the search field crowds Save a copy."""
    small = win.width() < 1000
    tiny = win.width() < 870
    win.wordmark.setVisible(not tiny or not win.data)
    win.format_label.setVisible(not small or not win.data)
    for btn, caption in ((win.open_button, "Open PDF"), (win.pagesbutton, "Pages")):
        if btn.property("compact") == small:
            continue
        btn.setProperty("compact", small)
        btn.setText("" if small else caption)
        btn.setStyleSheet("padding:2px;min-width:26px" if small else "")
    win.findbox.setPlaceholderText(
        "Find" if win.width() < 1060 else "Find in PDF   Ctrl+F"
    )


def setup(self, label, button, Canvas, ReaderView, InlineEdit):
    self.setWindowTitle("FolioShift PDF")
    self.setWindowIcon(QIcon(str(Path(__file__).with_name("folioshift.ico"))))
    self.resize(1210, 790)
    self.mode = "Read"
    self.pending_sign = None
    self.found = self.searchkey = self.worker = None
    self.data = self.saved = self.last_copy = None
    self.current_doc = None
    self.fit_mode = 0
    self.workspace = None
    self.past = []
    self.future = []
    self.buttons = {}
    self.fields = []
    self.readonly = True
    self.setAcceptDrops(True)
    self.fit_timer = QTimer(self)
    self.fit_timer.setSingleShot(True)
    self.fit_timer.timeout.connect(self.refit)
    v = QVBoxLayout(self)
    v.setContentsMargins(0, 0, 0, 0)
    v.setSpacing(0)

    def bar(name):
        w = QWidget()
        w.setObjectName(name)
        layout = QHBoxLayout(w)
        layout.setContentsMargins(14, 9, 14, 9)
        layout.setSpacing(6)
        v.addWidget(w)
        return w, layout

    def action(key, title, fn, compact=True, primary=False):
        return decorate(button(title, fn, primary), key, title, compact)

    head, top = bar("strip")
    head.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
    head.setMinimumWidth(740)
    logo = button("", lambda: show_about(self))
    logo.setToolTip(f"FolioShift PDF {VERSION} · Help and licenses (F1)")
    logo.setAccessibleName("FolioShift PDF help and licenses")
    logo.setObjectName("mini")
    logo.setFixedSize(32, 32)
    logo.setIcon(self.windowIcon())
    logo.setIconSize(QSize(28, 28))
    top.addWidget(logo)
    self.wordmark = label("FolioShift", "brand")
    self.format_label = label("PDF", "format")
    self.format_label.setFixedHeight(21)
    top.addWidget(self.wordmark)
    top.addWidget(self.format_label)
    top.addSpacing(5)

    def separator():
        rule = label("", "divider")
        rule.setFixedSize(1, 21)
        top.addWidget(rule)
        return rule

    first_rule = separator()
    self.collapse = action("Panel", "Toggle tools", self.toggle_panel)
    self.open_button = action("Open", "Open PDF", self.pick, False)
    self.pagesbutton = action("Pages", "Pages", self.show_pages, False)
    self.new_tab = action(
        "Plus", "New tab (Ctrl+T)", lambda: self.workspace and self.workspace.home()
    )
    self.browse = action("Bookmarks", "Bookmarks and comments", self.navigate)
    self.pagesbutton.setCheckable(True)
    self.undo = action(
        "Undo", "Undo (Ctrl+Z)", lambda: self.history(self.past, self.future)
    )
    self.redo = action(
        "Redo", "Redo (Ctrl+Y)", lambda: self.history(self.future, self.past)
    )
    self.printbutton = action("Print", "Print preview", self.print_pdf)
    self.save = action("Save", "Save a copy", self.export, False, True)
    self.theme = action("Theme", "Switch light / dark theme", switch_theme)
    for w in (
        self.open_button,
        self.new_tab,
        self.pagesbutton,
        self.browse,
    ):
        top.addWidget(w)
    top.addStretch()
    self.findbox = QLineEdit()
    self.findbox.addAction(icon("Find"), QLineEdit.LeadingPosition)
    self.findbox.setAccessibleName("Find in document")
    self.findbox.setToolTip("Find in PDF (Ctrl+F)")
    self.findbox.setClearButtonEnabled(True)
    self.findbox.setMinimumWidth(112)
    self.findbox.setMaximumWidth(310)
    self.findbox.returnPressed.connect(lambda: self.search(1))
    self.findbox.textEdited.connect(self.clear_search)
    self.findbar = QWidget()
    fb = QHBoxLayout(self.findbar)
    fb.setContentsMargins(0, 0, 0, 0)
    fb.setSpacing(2)
    fb.addWidget(self.findbox, 1)
    fb.addWidget(action("Left", "Previous match", lambda: self.search(-1)))
    fb.addWidget(action("Right", "Next match", lambda: self.search(1)))
    top.addWidget(self.findbar, 1)
    top.addStretch()
    for w in (self.undo, self.redo, self.printbutton):
        top.addWidget(w)
    second_rule = separator()
    for w in (self.theme, self.collapse, self.save):
        top.addWidget(w)
    style_header_icons(head)
    self.home = build_home(self, label, button, action)
    v.addWidget(self.home, 1)
    self.view = ReaderView(self)
    self.view.setAlignment(Qt.AlignCenter)
    self.canvas = Canvas(self)
    self.view.setWidget(self.canvas)
    self.edit = InlineEdit(self)
    self.edit.layout().setContentsMargins(14, 7, 14, 7)
    v.addWidget(self.edit)
    body = QHBoxLayout()
    body.setSpacing(0)
    self.panel = QScrollArea()
    self.panel.setObjectName("rail")
    self.panel.setWidgetResizable(True)
    self.panel.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    self.panel.setFixedWidth(190)
    tools = QWidget()
    self.panel.setWidget(tools)
    rail = QVBoxLayout(tools)
    rail.setContentsMargins(9, 7, 8, 10)
    rail.setSpacing(2)
    self.count_label = label("0 selected", "group")
    self.delete_group = button("Delete selection", lambda: self.canvas.select.commit())
    self.delete_group.setObjectName("delete")
    self.copy_group = button("Copy", lambda: self.canvas.select.copy())
    self.paste_group = button("Paste", lambda: self.canvas.select.paste())
    self.copy_group.setToolTip("Copy selected objects (Ctrl+C)")
    self.paste_group.setToolTip("Paste on this page (Ctrl+V)")
    self.clipbar = QWidget()
    cliprow = QHBoxLayout(self.clipbar)
    cliprow.setContentsMargins(0, 0, 0, 0)
    cliprow.addWidget(self.copy_group)
    cliprow.addWidget(self.paste_group)
    for group, names in [
        ("Document", ["Read", "Select & move", "Organize", "Export"]),
        (
            "Text and images",
            ["Edit text", "Add text", "Image", "Delete text", "Remove marks"],
        ),
        ("Forms", ["Fill form", "Add tick", "Sign"]),
        ("Markup", ["Highlight", "Comment", "Underline", "Strikeout"]),
    ]:
        header = label(group, "group")
        header.setAlignment(Qt.AlignLeft)
        rail.addWidget(header)
        for name in names:
            if name in ("Organize", "Export"):
                if name == "Organize":
                    b = self.organizer = action(
                        "Organize", "Organize pages", self.organize, False
                    )
                else:
                    b = self.convert = action(
                        "Export", "Export", self.export_more, False
                    )
            else:
                b = button(
                    " " + name.replace("&", "&&"),
                    lambda k=name: (
                        self.begin_signature() if k == "Sign" else self.select_tool(k)
                    ),
                )
                decorate(b, name, name)
                b.setCheckable(True)
                self.buttons[name] = b
            b.setObjectName("tool")
            rail.addWidget(b)
            if name == "Select & move":
                for control in (self.count_label, self.clipbar, self.delete_group):
                    rail.addWidget(control)
                    control.hide()
    rail.addStretch()
    self.marktool = self.buttons["Remove marks"]
    self.erase = self.buttons["Delete text"]
    self.pages = Thumbnails(self)
    self.pages.setAccessibleName("Page thumbnails")
    self.pages.setFixedWidth(156)
    self.pages.setIconSize(QSize(88, 112))
    self.pages.setSpacing(4)
    self.pages.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
    self.pages.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    self.pages.itemClicked.connect(lambda item: self.page(self.pages.row(item)))
    self.pages.itemActivated.connect(lambda item: self.page(self.pages.row(item)))
    self.pages.verticalScrollBar().valueChanged.connect(self.thumbnails)
    self.pages.hide()
    body.addWidget(self.pages)
    body.addWidget(self.view, 1)
    body.addWidget(self.panel)
    v.addLayout(body)
    self.tools, bottom = bar("foot")
    bottom.setContentsMargins(12, 6, 12, 6)
    self.num = QSpinBox()
    self.num.setAccessibleName("Current page")
    self.num.setKeyboardTracking(False)
    self.num.setButtonSymbols(QSpinBox.NoButtons)
    self.num.editingFinished.connect(self.finish_page_entry)
    self.num.valueChanged.connect(lambda x: self.page(x - 1))
    self.total = label("")
    self.percent = label("")
    self.doc_name = label("", "hint")
    self.doc_name.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
    self.doc_name.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    self.copy_info = button("Saved copy", self.open_copy)
    self.copy_info.hide()
    self.copy_info.setMaximumWidth(168)
    bottom.addWidget(self.doc_name, 1)
    bottom.addWidget(self.copy_info)
    for w in (
        action("Left", "Previous page", lambda: self.page(self.n - 1)),
        self.num,
        self.total,
        action("Right", "Next page", lambda: self.page(self.n + 1)),
    ):
        bottom.addWidget(w)
    bottom.addStretch()
    for w in (
        action("Minus", "Zoom out", lambda: self.zoom(0.8)),
        self.percent,
        action("Plus", "Zoom in", lambda: self.zoom(1.25)),
        button("Fit width", lambda: self.zoom(0)),
        button("Fit page", lambda: self.zoom(-1)),
    ):
        bottom.addWidget(w)
    self.status = label("", "hint")
    self.status.setFixedHeight(31)
    self.status.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
    v.addWidget(self.status)
    self.controls = (
        first_rule,
        second_rule,
        self.open_button,
        self.panel,
        self.collapse,
        self.findbar,
        self.view,
        self.pagesbutton,
        self.browse,
        self.new_tab,
        self.tools,
        self.undo,
        self.redo,
        self.status,
        self.save,
        self.printbutton,
    )
    for w in self.controls:
        w.hide()
    for w in (self.undo, self.redo, self.save):
        w.setEnabled(False)
    for key, fn in [
        ("F1", lambda: show_about(self)),
        ("Esc", self.escape),
        ("Ctrl+F", self.focus_search),
        ("PgDown", lambda: self.data and self.page(self.n + 1)),
        ("PgUp", lambda: self.data and self.page(self.n - 1)),
        ("Ctrl+O", self.pick),
        ("Ctrl+S", self.save.click),
        ("Ctrl+P", lambda: self.print_pdf(False)),
        ("Ctrl+Shift+P", self.print_pdf),
        ("Ctrl+Z", self.undo.click),
        ("Ctrl+Y", self.redo.click),
        ("Ctrl+0", lambda: self.data and self.zoom(-1)),
    ]:
        shortcut = QShortcut(QKeySequence(key), self, activated=fn)
        shortcut.setContext(Qt.WidgetWithChildrenShortcut)
    fit_header(self)
