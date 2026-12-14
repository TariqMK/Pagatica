"""Pagatica's main window: book sidebar, chapter editor and live page preview."""

from __future__ import annotations

import html
import logging
import re
from pathlib import Path

from PySide6.QtCore import QByteArray, QEvent, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import (
    QAction,
    QActionGroup,
    QDesktopServices,
    QFont,
    QKeySequence,
    QUndoCommand,
    QUndoStack,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QProgressDialog,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QStackedWidget,
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .. import APP_NAME, app_log, formatting, update_check
from ..book import (
    IMPORT_SUFFIXES,
    MARKDOWN,
    PROJECT_SUFFIX,
    TEXT,
    Book,
    Chapter,
    ProjectError,
    count_words,
    import_chapter,
    load_project,
    natural_key,
    save_project,
)
from ..check import ERROR, check_book, image_size
from ..convert import chapter_body
from ..feedback import report_url
from ..fonts import DEFAULT_FONT, DEFAULT_NAME, DEFAULT_SUMMARY, FONTS, get_font
from ..paths import file_manager_name
from ..settings import Settings, SettingsStore, add_recent
from ..styles import STYLES, get_style, preview_css
from . import theme
from .dialogs import AboutDialog, CheckReportDialog, LogPathDialog, TextDialog, third_party_text
from .widgets import (
    CHAPTER_ID,
    CHAPTER_WORDS,
    ChapterDelegate,
    ChapterEditor,
    CoverView,
    MarkdownHighlighter,
    PageView,
)
from .workers import CheckWorker, ExportWorker, UpdateWorker, start

log = logging.getLogger(__name__)

LANGUAGES = [
    ("English", "en"), ("English (UK)", "en-GB"), ("English (US)", "en-US"),
    ("Arabic", "ar"), ("Chinese (Simplified)", "zh-Hans"), ("Chinese (Traditional)", "zh-Hant"),
    ("Danish", "da"), ("Dutch", "nl"), ("Finnish", "fi"), ("French", "fr"), ("German", "de"),
    ("Hebrew", "he"), ("Hindi", "hi"), ("Italian", "it"), ("Japanese", "ja"), ("Korean", "ko"),
    ("Norwegian", "nb"), ("Polish", "pl"), ("Portuguese", "pt"), ("Russian", "ru"),
    ("Spanish", "es"), ("Swedish", "sv"), ("Turkish", "tr"), ("Urdu", "ur"), ("Welsh", "cy"),
]  # fmt: skip
IMPORT_FILTER = "Markdown and text (*.md *.markdown *.mdown *.mkd *.txt *.text);;All files (*)"
PROJECT_FILTER = f"Pagatica projects (*{PROJECT_SUFFIX});;All files (*)"
COVER_FILTER = "Pictures (*.jpg *.jpeg *.png);;All files (*)"


def language_label(code: str) -> str:
    for name, c in LANGUAGES:
        if c.lower() == code.lower():
            return f"{name}, {c}"
    return code


def language_code(text: str) -> str:
    text = text.strip()
    return text.rsplit(",", 1)[-1].strip() if "," in text else text


def safe_filename(title: str) -> str:
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", title).strip().strip(".")
    return re.sub(r"\s+", " ", name)[:120] or "Untitled book"


class SetChapters(QUndoCommand):
    """One undoable change to which chapters the book has and their order."""

    def __init__(self, window: MainWindow, text: str, before, after, select_after, select_before):
        super().__init__(text)
        self.window, self.before, self.after = window, list(before), list(after)
        self.select_after, self.select_before = select_after, select_before

    def redo(self):
        self.window.apply_chapters(self.after, self.select_after)

    def undo(self):
        self.window.apply_chapters(self.before, self.select_before)


class BookHeader(QFrame):
    """The cover, title and author at the top of the sidebar. Selecting it opens Book Details."""

    def __init__(self, on_click, parent=None):
        super().__init__(parent)
        self.setObjectName("bookHeader")
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName("Book details")
        self.on_click = on_click
        row = QHBoxLayout(self)
        row.setContentsMargins(12, 12, 12, 12)
        row.setSpacing(12)
        self.cover = CoverView(44, 66)
        row.addWidget(self.cover, 0, Qt.AlignmentFlag.AlignTop)
        text = QVBoxLayout()
        text.setSpacing(2)
        self.title = QLabel()
        self.title.setFont(theme.ui_font(weight=QFont.Weight.DemiBold))
        self.title.setWordWrap(True)
        self.author = QLabel(objectName="secondaryLabel")
        self.author.setWordWrap(True)
        self.meta = QLabel(objectName="metaLabel")
        text.addStretch()
        text.addWidget(self.title)
        text.addWidget(self.author)
        text.addSpacing(4)
        text.addWidget(self.meta)
        text.addStretch()
        row.addLayout(text, 1)

    def set_selected(self, selected: bool) -> None:
        self.setProperty("selected", selected)
        self.style().unpolish(self)
        self.style().polish(self)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.on_click()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.on_click()
        else:
            super().keyPressEvent(event)


class MainWindow(QMainWindow):
    def __init__(self, store: SettingsStore, settings: Settings, notices: list[str] | None = None):
        super().__init__()
        self.store, self.settings = store, settings
        self.book = Book()
        self.project_path: Path | None = None
        self.current_id: str | None = None  # None shows Book Details
        self.undo_stack = QUndoStack(self)
        self._loading = False
        self._threads = []
        self._dlg = None
        self._worker = None

        self.setWindowTitle("Untitled book[*]")
        self.setWindowIcon(theme.app_icon())
        self.setUnifiedTitleAndToolBarOnMac(True)
        self.setAcceptDrops(True)
        self.resize(1280, 800)
        self.setMinimumSize(900, 560)

        self.preview_timer = QTimer(self, singleShot=True, interval=250)
        self.preview_timer.timeout.connect(self.refresh_preview)
        self.words_timer = QTimer(self, singleShot=True, interval=400)
        self.words_timer.timeout.connect(self.refresh_counts)

        self._build_actions()
        self._build_ui()
        self._build_menus()
        self._build_toolbar()
        self.apply_theme()
        QApplication.styleHints().colorSchemeChanged.connect(lambda _s: self.apply_theme())

        if settings.window_geometry:
            self.restoreGeometry(QByteArray.fromBase64(settings.window_geometry.encode()))
        if settings.splitter_state:
            self.splitter.restoreState(QByteArray.fromBase64(settings.splitter_state.encode()))
        self.preview_action.setChecked(settings.show_preview)
        self.desk.setVisible(settings.show_preview)

        self.load_book(Book(), None)
        for notice in notices or []:
            QTimer.singleShot(0, lambda n=notice: QMessageBox.warning(self, APP_NAME, n))

    # ---- Building the window ----------------------------------------------------------------

    def _action(self, text, slot=None, shortcut=None, icon=None, tip=None) -> QAction:
        action = QAction(text, self)
        if slot:
            action.triggered.connect(slot)
        if shortcut is not None:
            action.setShortcut(QKeySequence(shortcut))
        if icon:
            action.setData(icon)
        if tip:
            action.setToolTip(tip)
        return action

    def _build_actions(self):
        K = QKeySequence.StandardKey
        a = self._action
        self.new_action = a("New Book", self.new_book, K.New)
        self.open_action = a("Open…", self.open_project_dialog, K.Open)
        self.save_action = a("Save", self.save, K.Save)
        self.save_as_action = a("Save As…", self.save_as, K.SaveAs)
        self.close_action = a("Close Window", self.close, K.Close)
        self.import_action = a(
            "Import Chapters…",
            self.import_dialog,
            "Ctrl+Shift+I",
            "file-input",
            "Import Markdown or text files as chapters",
        )
        self.export_action = a(
            "Export EPUB…", self.export, "Ctrl+E", "file-down", "Export the book as an EPUB file"
        )
        self.quit_action = a("Quit", self.close, K.Quit)
        self.quit_action.setMenuRole(QAction.MenuRole.QuitRole)

        self.undo_action = self.undo_stack.createUndoAction(self, "Undo")
        self.redo_action = self.undo_stack.createRedoAction(self, "Redo")

        self.add_action = a(
            "New Chapter",
            self.add_chapter,
            "Ctrl+Shift+N",
            "plus",
            "Add a chapter after the selected one",
        )
        self.remove_action = a("Remove Chapter", self.remove_chapter, "Ctrl+Backspace")
        self.up_action = a("Move Chapter Up", lambda: self.move_chapter(-1), "Ctrl+Alt+Up")
        self.down_action = a("Move Chapter Down", lambda: self.move_chapter(1), "Ctrl+Alt+Down")
        self.details_action = a("Book Details", self.show_details, "Ctrl+Shift+D")
        self.check_action = a(
            "Check Book",
            self.check,
            "Ctrl+Shift+K",
            "book-check",
            "Check the book for problems before you export",
        )
        self.preview_action = a(
            "Show Preview",
            self.toggle_preview,
            "Ctrl+Alt+P",
            "panel-right",
            "Show or hide the page preview",
        )
        self.preview_action.setCheckable(True)

        self.style_group = QActionGroup(self)
        self.style_actions: dict[str, QAction] = {}
        for key, style in STYLES.items():
            act = QAction(style.name, self, checkable=True)
            act.setToolTip(style.summary)
            act.triggered.connect(lambda _c=False, k=key: self.set_style(k))
            self.style_group.addAction(act)
            self.style_actions[key] = act

        self.font_group = QActionGroup(self)
        self.font_actions: dict[str, QAction] = {}
        font_choices = [(DEFAULT_FONT, DEFAULT_NAME, DEFAULT_SUMMARY)] + [
            (key, f.name, f.summary) for key, f in FONTS.items()
        ]
        for key, name, summary in font_choices:
            act = QAction(name, self, checkable=True)
            act.setToolTip(summary)
            act.triggered.connect(lambda _c=False, k=key: self.set_font(k))
            self.font_group.addAction(act)
            self.font_actions[key] = act

        self._build_format_actions()

        self.logs_action = a("View Logs", self.view_logs)
        self.logs_action.setToolTip(f"Show the log file in {file_manager_name()}")
        self.report_action = a("Report a Problem…", self.report_problem)
        self.update_action = a("Check for Updates…", self.check_updates)
        self.licences_action = a("Licences", self.show_licences)
        self.about_action = a(f"About {APP_NAME}", self.show_about)
        self.about_action.setMenuRole(QAction.MenuRole.AboutRole)

    def _build_format_actions(self):
        """Buttons and shortcuts that write Markdown into the chapter for you."""
        a = self._action
        F = formatting
        self.bold_action = a(
            "Bold", lambda: self.format_text(F.toggle_emphasis, F.BOLD), "Ctrl+B", "bold"
        )
        self.italic_action = a(
            "Italic", lambda: self.format_text(F.toggle_emphasis, F.ITALIC), "Ctrl+I", "italic"
        )
        self.heading_actions: list[QAction] = []
        for level, name in enumerate(["Body Text", "Heading 1", "Heading 2", "Heading 3"]):
            act = a(name, lambda _c=False, lv=level: self.format_text(F.set_heading, lv))
            act.setShortcut(QKeySequence(f"Ctrl+Alt+{level}"))
            act.setCheckable(True)
            self.heading_actions.append(act)
        self.quote_action = a("Quote", lambda: self.format_text(F.toggle_quote), None, "text-quote")
        self.bullets_action = a(
            "Bulleted List",
            lambda: self.format_text(F.toggle_list, False),
            "Ctrl+Shift+8",
            "list",
        )
        self.numbers_action = a(
            "Numbered List",
            lambda: self.format_text(F.toggle_list, True),
            "Ctrl+Shift+7",
            "list-ordered",
        )
        self.break_action = a(
            "Scene Break",
            lambda: self.format_text(F.insert_scene_break),
            "Ctrl+Shift+Return",
            "separator-horizontal",
        )
        self.link_action = a("Link…", self.insert_link, "Ctrl+K", "link")
        self.format_actions = [
            self.bold_action,
            self.italic_action,
            *self.heading_actions,
            self.quote_action,
            self.bullets_action,
            self.numbers_action,
            self.break_action,
            self.link_action,
        ]
        for act in self.format_actions:
            tip = act.text().rstrip("…")
            keys = act.shortcut().toString(QKeySequence.SequenceFormat.NativeText)
            act.setToolTip(f"{tip} ({keys})" if keys else tip)

    def _build_menus(self):
        bar = self.menuBar()
        file = bar.addMenu("&File")
        file.addActions([self.new_action, self.open_action])
        self.recent_menu = file.addMenu("Open Recent")
        self.recent_menu.aboutToShow.connect(self.fill_recent_menu)
        file.addSeparator()
        file.addActions([self.close_action, self.save_action, self.save_as_action])
        file.addSeparator()
        file.addActions([self.import_action, self.export_action])
        file.addSeparator()
        file.addAction(self.quit_action)

        edit = bar.addMenu("&Edit")
        edit.addActions([self.undo_action, self.redo_action])

        fmt = bar.addMenu("F&ormat")
        fmt.addActions([self.bold_action, self.italic_action])
        fmt.addSeparator()
        fmt.addActions(self.heading_actions)
        fmt.addSeparator()
        fmt.addActions([self.quote_action, self.bullets_action, self.numbers_action])
        fmt.addSeparator()
        fmt.addActions([self.break_action, self.link_action])

        book = bar.addMenu("&Book")
        book.addActions([self.details_action, self.add_action, self.remove_action])
        book.addSeparator()
        book.addActions([self.up_action, self.down_action])
        book.addSeparator()
        style_menu = book.addMenu("Reading Style")
        style_menu.addActions(list(self.style_actions.values()))
        font_menu = book.addMenu("Font")
        font_menu.addActions(self._font_menu_actions())
        book.addSeparator()
        book.addActions([self.check_action, self.export_action])

        view = bar.addMenu("&View")
        view.addAction(self.preview_action)

        help_menu = bar.addMenu("&Help")
        help_menu.addActions([self.report_action, self.logs_action, self.update_action])
        help_menu.addSeparator()
        help_menu.addActions([self.licences_action, self.about_action])

    def _build_toolbar(self):
        tb = QToolBar("Toolbar", self)
        tb.setObjectName("toolbar")
        tb.setMovable(False)
        tb.setFloatable(False)
        tb.setIconSize(QSize(18, 18))
        tb.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        tb.setContextMenuPolicy(Qt.ContextMenuPolicy.PreventContextMenu)
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, tb)
        tb.addAction(self.add_action)
        tb.addAction(self.import_action)
        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        tb.addWidget(spacer)

        self.style_button = QToolButton()
        self.style_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.style_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.style_button.setToolTip("Reading style of the book")
        style_menu = QMenu(self.style_button)
        style_menu.addActions(list(self.style_actions.values()))
        self.style_button.setMenu(style_menu)
        tb.addWidget(self.style_button)

        self.font_button = QToolButton()
        self.font_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.font_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.font_button.setToolTip("Font of the book, embedded in the EPUB")
        font_menu = QMenu(self.font_button)
        font_menu.addActions(self._font_menu_actions())
        self.font_button.setMenu(font_menu)
        tb.addWidget(self.font_button)
        tb.addAction(self.check_action)
        tb.addAction(self.preview_action)
        tb.addSeparator()
        self.export_button = QToolButton()
        self.export_button.setDefaultAction(self.export_action)
        self.export_button.setText("Export EPUB")
        self.export_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.export_button.setObjectName("exportButton")
        tb.addWidget(self.export_button)
        self.toolbar = tb

    def _build_ui(self):
        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setObjectName("mainSplitter")
        self.splitter.setHandleWidth(1)
        self.splitter.setChildrenCollapsible(False)
        self.setCentralWidget(self.splitter)

        # Sidebar
        sidebar = QWidget(objectName="sidebar")
        sidebar.setMinimumWidth(220)
        sidebar.setMaximumWidth(360)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(8, 8, 8, 8)
        side.setSpacing(0)
        self.header = BookHeader(self.show_details)
        side.addWidget(self.header)
        side.addSpacing(16)
        section = QHBoxLayout()
        section.setContentsMargins(8, 0, 10, 0)
        self.chapters_label = QLabel("Chapters", objectName="sectionLabel")
        self.chapters_label.setFont(theme.ui_font(delta=-1, weight=QFont.Weight.DemiBold))
        self.total_label = QLabel(objectName="metaLabel")
        self.total_label.setFont(theme.mono_font(max(9.0, theme.ui_font().pointSizeF() - 2)))
        section.addWidget(self.chapters_label)
        section.addStretch()
        section.addWidget(self.total_label)
        side.addLayout(section)
        side.addSpacing(6)

        self.chapter_list = QListWidget(objectName="chapterList")
        self.chapter_list.setFrameShape(QFrame.Shape.NoFrame)
        self.chapter_list.setItemDelegate(ChapterDelegate(self.chapter_list))
        self.chapter_list.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.chapter_list.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.chapter_list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.chapter_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.chapter_list.customContextMenuRequested.connect(self.chapter_menu)
        self.chapter_list.currentItemChanged.connect(self.on_chapter_selected)
        self.chapter_list.model().rowsMoved.connect(
            lambda *_: QTimer.singleShot(0, self.on_rows_moved)
        )
        self.chapter_list.setAccessibleName("Chapters")
        self.chapter_list.setAttribute(Qt.WidgetAttribute.WA_MacShowFocusRect, False)
        side.addWidget(self.chapter_list, 1)

        self.version_button = QToolButton(objectName="versionButton")
        self.version_button.setText(update_check.display_version())
        self.version_button.setToolTip("Check for updates")
        self.version_button.setAccessibleName(f"Version {update_check.display_version()}")
        self.version_button.setAccessibleDescription("Check GitHub for a newer release.")
        self.version_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.version_button.clicked.connect(self.check_updates)
        foot = QHBoxLayout()
        foot.setContentsMargins(4, 8, 4, 0)
        name = QLabel(APP_NAME, objectName="metaLabel")
        foot.addWidget(name)
        foot.addWidget(self.version_button)
        foot.addStretch()
        side.addLayout(foot)

        # Centre: details, editor or the empty state
        self.stack = QStackedWidget(objectName="centre")
        self.details_page = self._build_details()
        self.editor_page = self._build_editor()
        self.empty_page = self._build_empty()
        for page in (self.details_page, self.editor_page, self.empty_page):
            self.stack.addWidget(page)

        # Preview
        self.desk = QWidget(objectName="desk")
        self.desk.setMinimumWidth(300)
        desk = QVBoxLayout(self.desk)
        desk.setContentsMargins(24, 24, 24, 12)
        desk.setSpacing(12)
        page_row = QHBoxLayout()
        page_row.addStretch()
        self.page = PageView()
        self.page.setObjectName("page")
        self.page.setMaximumWidth(460)
        self.page.setMinimumWidth(240)
        self.page.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.page.setAccessibleName("Page preview")
        page_row.addWidget(self.page, 10)
        page_row.addStretch()
        desk.addLayout(page_row, 1)
        self.page_caption = QLabel(objectName="metaLabel")
        self.page_caption.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        desk.addWidget(self.page_caption)

        self.splitter.addWidget(sidebar)
        self.splitter.addWidget(self.stack)
        self.splitter.addWidget(self.desk)
        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setStretchFactor(2, 0)
        self.splitter.setSizes([250, 600, 430])

        self.statusBar().setSizeGripEnabled(False)
        self.statusBar().hide()

    def _build_details(self) -> QWidget:
        scroll = QScrollArea(objectName="detailsScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        page = QWidget(objectName="detailsPage")
        outer = QHBoxLayout(page)
        outer.setContentsMargins(32, 32, 32, 32)
        outer.addStretch()
        column = QVBoxLayout()
        column.setSpacing(0)
        holder = QWidget()
        holder.setMaximumWidth(620)
        holder.setLayout(column)
        outer.addWidget(holder, 10)
        outer.addStretch()

        heading = QLabel("Book details")
        heading.setFont(theme.ui_font(delta=8, weight=QFont.Weight.Medium))
        column.addWidget(heading)
        column.addSpacing(24)

        # Cover on top with its controls beside it, the form below: fits any pane width.
        top = QHBoxLayout()
        top.setSpacing(20)
        self.big_cover = CoverView(128, 192)
        top.addWidget(self.big_cover, 0, Qt.AlignmentFlag.AlignTop)
        cover_col = QVBoxLayout()
        cover_col.setSpacing(8)
        cover_title = QLabel("Cover")
        cover_title.setFont(theme.ui_font(weight=QFont.Weight.DemiBold))
        self.cover_info = QLabel(objectName="metaLabel")
        self.cover_info.setWordWrap(True)
        choose = QPushButton("Choose Cover…")
        choose.clicked.connect(self.choose_cover)
        self.remove_cover_button = QPushButton("Remove Cover")
        self.remove_cover_button.clicked.connect(self.remove_cover)
        cover_col.addWidget(cover_title)
        cover_col.addWidget(self.cover_info)
        cover_col.addSpacing(4)
        for button in (choose, self.remove_cover_button):
            cover_col.addWidget(button, 0, Qt.AlignmentFlag.AlignLeft)
        cover_col.addStretch()
        top.addLayout(cover_col, 1)
        column.addLayout(top)
        column.addSpacing(28)

        form = QFormLayout()
        form.setVerticalSpacing(12)
        form.setHorizontalSpacing(12)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.title_edit = QLineEdit(placeholderText="The Harbour Keeper")
        self.author_edit = QLineEdit(placeholderText="Mara Ellison")
        self.author_edit.setToolTip("Separate several authors with a semicolon")
        self.language_combo = QComboBox(editable=True)
        for name, code in LANGUAGES:
            self.language_combo.addItem(f"{name}, {code}")
        self.language_combo.setToolTip("Pick a language or type a code such as en-GB")
        self.publisher_edit = QLineEdit(placeholderText="Optional")
        self.description_edit = QPlainTextEdit()
        self.description_edit.setPlaceholderText(
            "Optional. Readers and stores show this as the book's blurb."
        )
        self.description_edit.setFixedHeight(96)
        self.description_edit.setTabChangesFocus(True)
        self.style_combo = QComboBox()
        for key, style in STYLES.items():
            self.style_combo.addItem(style.name, key)
            self.style_combo.setItemData(
                self.style_combo.count() - 1, style.summary, Qt.ItemDataRole.ToolTipRole
            )
        form.addRow("Title", self.title_edit)
        form.addRow("Author", self.author_edit)
        hint = QLabel("Separate several authors with a semicolon", objectName="metaLabel")
        hint.setWordWrap(True)
        form.addRow("", hint)
        form.addRow("Language", self.language_combo)
        form.addRow("Publisher", self.publisher_edit)
        form.addRow("Description", self.description_edit)
        form.addRow("Reading style", self.style_combo)
        self.font_combo = QComboBox()
        for act_key, act in self.font_actions.items():
            self.font_combo.addItem(act.text(), act_key)
            self.font_combo.setItemData(
                self.font_combo.count() - 1, act.toolTip(), Qt.ItemDataRole.ToolTipRole
            )
            if act_key == DEFAULT_FONT:
                self.font_combo.insertSeparator(self.font_combo.count())
        form.addRow("Font", self.font_combo)
        self.font_combo.setToolTip(
            "Pagatica puts the font in the book. Some readers let people choose their own."
        )
        for combo in (self.language_combo, self.style_combo, self.font_combo):
            combo.setSizeAdjustPolicy(
                QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
            )
            combo.setMinimumContentsLength(12)
        column.addLayout(form)
        column.addStretch()

        self.title_edit.textEdited.connect(self.on_details_edited)
        self.author_edit.textEdited.connect(self.on_details_edited)
        self.publisher_edit.textEdited.connect(self.on_details_edited)
        self.description_edit.textChanged.connect(self.on_details_edited)
        self.language_combo.currentTextChanged.connect(self.on_details_edited)
        self.style_combo.activated.connect(lambda i: self.set_style(self.style_combo.itemData(i)))
        self.font_combo.activated.connect(lambda i: self.set_font(self.font_combo.itemData(i)))
        scroll.setWidget(page)
        return scroll

    def _build_editor(self) -> QWidget:
        page = QWidget(objectName="editorPage")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.chapter_title = QLineEdit(objectName="chapterTitle")
        self.chapter_title.setFrame(False)
        self.chapter_title.setPlaceholderText("Chapter title")
        self.chapter_title.setFont(theme.ui_font(delta=9, weight=QFont.Weight.Medium))
        self.chapter_title.setAccessibleName("Chapter title")
        self.chapter_title.textEdited.connect(self.on_chapter_title_edited)
        self.chapter_title.returnPressed.connect(lambda: self.editor.setFocus())
        self.title_row = QHBoxLayout()
        self.title_row.setContentsMargins(28, 28, 28, 4)
        self.title_row.addWidget(self.chapter_title)
        layout.addLayout(self.title_row)

        self.format_bar = self._build_format_bar()
        self.format_row = QHBoxLayout()
        self.format_row.setContentsMargins(24, 4, 24, 0)
        self.format_row.addWidget(self.format_bar)
        self.format_row.addStretch()
        layout.addLayout(self.format_row)

        self.editor = ChapterEditor()
        self.editor.setAccessibleName("Chapter text")
        self.highlighter = MarkdownHighlighter(self.editor.document())
        self.editor.column_changed.connect(self.on_column_changed)
        self.editor.textChanged.connect(self.on_text_changed)
        self.editor.cursorPositionChanged.connect(self.refresh_heading_button)
        layout.addWidget(self.editor, 1)

        footer = QFrame(objectName="editorFooter")
        row = QHBoxLayout(footer)
        row.setContentsMargins(20, 6, 20, 6)
        self.format_combo = QComboBox()
        self.format_combo.addItem("Markdown", MARKDOWN)
        self.format_combo.addItem("Plain text", TEXT)
        self.format_combo.setToolTip("How Pagatica reads this chapter's text")
        self.format_combo.activated.connect(self.on_format_changed)
        self.words_label = QLabel(objectName="metaLabel")
        self.words_label.setFont(theme.mono_font(max(9.0, theme.ui_font().pointSizeF() - 2)))
        row.addWidget(self.format_combo)
        row.addStretch()
        row.addWidget(self.words_label)
        layout.addWidget(footer)
        return page

    def _build_format_bar(self) -> QToolBar:
        bar = QToolBar("Format", objectName="formatBar")
        bar.setIconSize(QSize(16, 16))
        bar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        bar.setContextMenuPolicy(Qt.ContextMenuPolicy.PreventContextMenu)
        bar.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        self.heading_button = QToolButton(objectName="headingButton")
        self.heading_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.heading_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.heading_button.setToolTip("Heading or body text for this paragraph")
        self.heading_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        heading_menu = QMenu(self.heading_button)
        heading_menu.addActions(self.heading_actions)
        self.heading_button.setMenu(heading_menu)
        self.heading_button.setText("Body Text")
        widest = max(
            self.heading_button.fontMetrics().horizontalAdvance(x.text())
            for x in self.heading_actions
        )
        self.heading_button.setMinimumWidth(widest + 44)
        bar.addWidget(self.heading_button)
        bar.addSeparator()
        bar.addActions([self.bold_action, self.italic_action])
        bar.addSeparator()
        bar.addActions([self.quote_action, self.bullets_action, self.numbers_action])
        bar.addSeparator()
        bar.addActions([self.break_action, self.link_action])
        return bar

    def _build_empty(self) -> QWidget:
        page = QWidget(objectName="emptyPage")
        layout = QVBoxLayout(page)
        layout.addStretch(2)
        inner = QVBoxLayout()
        inner.setSpacing(8)
        headline = QLabel("Start your book")
        headline.setFont(theme.ui_font(delta=8, weight=QFont.Weight.Medium))
        headline.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        body = QLabel(
            "Write a chapter here, or import Markdown and text files.\n"
            "Each file becomes a chapter. You can also drop files on this window."
        )
        body.setObjectName("secondaryLabel")
        body.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        body.setWordWrap(True)
        inner.addWidget(headline)
        inner.addWidget(body)
        inner.addSpacing(16)
        buttons = QHBoxLayout()
        buttons.addStretch()
        new = QPushButton("New Chapter")
        new.setDefault(True)
        new.clicked.connect(self.add_chapter)
        imp = QPushButton("Import Files…")
        imp.clicked.connect(self.import_dialog)
        buttons.addWidget(new)
        buttons.addWidget(imp)
        buttons.addStretch()
        inner.addLayout(buttons)
        layout.addLayout(inner)
        layout.addStretch(3)
        return page

    def apply_theme(self):
        """Colours come from the system palette, so light and dark mode both work."""
        paper, ink = theme.paper_colors()
        secondary = theme.css(theme.secondary_text())
        line = theme.css(theme.hairline())
        fill = theme.hairline()
        fill.setAlphaF(0.07)
        hover = theme.css(fill)
        fill.setAlphaF(0.11)
        selected = theme.css(fill)
        self.setStyleSheet(f"""
            #desk {{ background: {theme.css(theme.desk_color())}; }}
            #page {{ background: {paper.name()}; color: {ink.name()};
                     border: 1px solid {line}; border-radius: 4px; }}
            #mainSplitter::handle {{ background: {line}; }}
            #editorPage, #detailsPage, #emptyPage, #chapterTitle, #detailsScroll {{
                background: palette(base); }}
            #formatBar {{ background: transparent; border: none; spacing: 2px; }}
            #formatBar QToolButton {{ border: 1px solid transparent; border-radius: 5px;
                                      padding: 3px; }}
            #formatBar QToolButton:hover {{ background: {hover}; }}
            #formatBar QToolButton:pressed {{ background: {selected}; }}
            #formatBar QToolButton:disabled {{ background: transparent; }}
            #headingButton {{ padding: 3px 6px; }}
            #headingButton::menu-indicator {{ image: none; width: 0; }}
            #editorFooter {{ background: palette(base); border-top: 1px solid {line}; }}
            #chapterList {{ background: transparent; }}
            #metaLabel, #secondaryLabel {{ color: {secondary}; }}
            #sectionLabel {{ color: {secondary}; }}
            #bookHeader {{ border-radius: 8px; }}
            #bookHeader:hover {{ background: {hover}; }}
            #bookHeader[selected="true"] {{ background: {selected}; }}
            #bookHeader:focus {{ border: 1px solid palette(highlight); }}
            #versionButton {{ border: 1px solid transparent; border-radius: 5px;
                              padding: 1px 5px; color: {secondary}; background: transparent; }}
            #versionButton:hover {{ background: {hover}; }}
            #versionButton:focus {{ border-color: palette(highlight); }}
            #versionButton[newer="true"] {{ color: palette(highlight); }}
        """)
        for action in (
            *[act for act in self.format_actions if act.data()],
            self.add_action,
            self.import_action,
            self.check_action,
            self.preview_action,
            self.export_action,
        ):
            action.setIcon(theme.icon(action.data()))
        self.style_button.setIcon(theme.icon("type"))
        self.font_button.setIcon(theme.icon("baseline"))
        self.heading_button.setIcon(theme.icon("heading", size=16))
        self.highlighter.rehighlight()
        self.header.cover.update()
        self.big_cover.update()
        self.refresh_preview()

    # ---- Book state -------------------------------------------------------------------------

    def set_dirty(self, dirty: bool = True):
        self.setWindowModified(dirty)

    def update_title(self):
        self.setWindowTitle(f"{self.book.display_title()}[*]")
        self.setWindowFilePath(str(self.project_path) if self.project_path else "")

    def load_book(self, book: Book, path: Path | None):
        self._loading = True
        self.book, self.project_path = book, path
        self.undo_stack.clear()
        self.title_edit.setText(book.title)
        self.author_edit.setText(book.author)
        self.language_combo.setCurrentText(language_label(book.language))
        self.publisher_edit.setText(book.publisher)
        self.description_edit.setPlainText(book.description)
        self.style_actions[get_style(book.style).key].setChecked(True)
        self._loading = False
        self.apply_chapters(book.chapters, book.chapters[0].id if book.chapters else None)
        self.refresh_style_ui()
        self.refresh_cover()
        self.update_title()
        self.set_dirty(False)

    def chapter(self, chapter_id: str | None) -> Chapter | None:
        return next((c for c in self.book.chapters if c.id == chapter_id), None)

    def apply_chapters(self, chapters, select_id: str | None):
        """Shows this chapter list (used by undo, redo, and every add, remove and move)."""
        self.book.chapters = list(chapters)
        lst = self.chapter_list
        lst.blockSignals(True)
        lst.clear()
        for ch in self.book.chapters:
            item = QListWidgetItem(ch.title or "Untitled chapter")
            item.setData(CHAPTER_ID, ch.id)
            item.setData(CHAPTER_WORDS, ch.word_count())
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsDragEnabled)
            lst.addItem(item)
        lst.blockSignals(False)
        if select_id and self.chapter(select_id):
            self.select_chapter(select_id)
        elif self.book.chapters:
            self.select_chapter(self.book.chapters[0].id)
        else:
            self.show_details() if self.book.title else self.show_empty()
        self.refresh_counts()
        self.set_dirty()

    def select_chapter(self, chapter_id: str):
        for row in range(self.chapter_list.count()):
            if self.chapter_list.item(row).data(CHAPTER_ID) == chapter_id:
                self.chapter_list.setCurrentRow(row)
                self.open_chapter(chapter_id)
                return

    def open_chapter(self, chapter_id: str):
        ch = self.chapter(chapter_id)
        if not ch:
            return
        self.current_id = chapter_id
        self._loading = True
        self.chapter_title.setText(ch.title)
        if self.editor.toPlainText() != ch.text or self.editor.property("chapter") != ch.id:
            self.editor.setPlainText(ch.text)
            self.editor.setProperty("chapter", ch.id)
        self.format_combo.setCurrentIndex(0 if ch.format == MARKDOWN else 1)
        self.highlighter.enabled = ch.format == MARKDOWN
        self.highlighter.rehighlight()
        self._loading = False
        self.refresh_format_actions()
        self.stack.setCurrentWidget(self.editor_page)
        self.header.set_selected(False)
        self.refresh_counts()
        self.refresh_preview()
        self.update_actions()

    def show_details(self):
        self.current_id = None
        self.chapter_list.blockSignals(True)
        self.chapter_list.clearSelection()
        self.chapter_list.setCurrentRow(-1)
        self.chapter_list.blockSignals(False)
        self.stack.setCurrentWidget(self.details_page)
        self.header.set_selected(True)
        self.refresh_preview()
        self.update_actions()

    def show_empty(self):
        self.current_id = None
        self.stack.setCurrentWidget(self.empty_page)
        self.header.set_selected(False)
        self.refresh_preview()
        self.update_actions()

    def update_actions(self):
        has = self.current_id is not None
        idx = self.current_index()
        self.remove_action.setEnabled(has)
        self.refresh_format_actions()
        self.up_action.setEnabled(has and idx > 0)
        self.down_action.setEnabled(has and 0 <= idx < len(self.book.chapters) - 1)

    def current_index(self) -> int:
        for i, ch in enumerate(self.book.chapters):
            if ch.id == self.current_id:
                return i
        return -1

    # ---- Reacting to edits ------------------------------------------------------------------

    def on_chapter_selected(self, current, _previous):
        if current is not None:
            self.open_chapter(current.data(CHAPTER_ID))

    def on_chapter_title_edited(self, text: str):
        ch = self.chapter(self.current_id)
        if not ch:
            return
        ch.title = text
        item = self.chapter_list.currentItem()
        if item:
            item.setText(text or "Untitled chapter")
        self.set_dirty()
        self.preview_timer.start()

    def on_text_changed(self):
        if self._loading:
            return
        ch = self.chapter(self.current_id)
        if not ch:
            return
        ch.text = self.editor.toPlainText()
        self.set_dirty()
        self.preview_timer.start()
        self.words_timer.start()

    def on_format_changed(self, index: int):
        ch = self.chapter(self.current_id)
        if not ch:
            return
        new = self.format_combo.itemData(index)
        if new != ch.format:
            log.info("Chapter format changed: %s -> %s", ch.format, new)
            ch.format = new
            self.highlighter.enabled = new == MARKDOWN
            self.highlighter.rehighlight()
            self.refresh_format_actions()
            self.set_dirty()
            self.refresh_preview()

    # ---- Formatting -------------------------------------------------------------------------

    def on_column_changed(self, side: int):
        self.title_row.setContentsMargins(side, 28, side, 4)
        self.format_row.setContentsMargins(side - 4, 4, side, 0)

    def refresh_format_actions(self):
        """Formatting writes Markdown, so it is only on for a Markdown chapter that is open."""
        ch = self.chapter(self.current_id)
        on = bool(ch) and ch.format == MARKDOWN
        for act in self.format_actions:
            act.setEnabled(on)
        self.heading_button.setEnabled(on)
        self.format_bar.setToolTip("" if on else "Formatting is for Markdown chapters")
        self.refresh_heading_button()

    def refresh_heading_button(self):
        level = formatting.heading_level(self.editor.textCursor().block().text())
        level = min(level, len(self.heading_actions) - 1)
        for i, act in enumerate(self.heading_actions):
            act.setChecked(i == level)
        self.heading_button.setText(self.heading_actions[level].text())

    def _selection(self) -> tuple[str, int, int]:
        """The chapter text and the selection, as Python string positions."""
        text = self.editor.toPlainText()
        cur = self.editor.textCursor()
        return text, _py_index(text, cur.selectionStart()), _py_index(text, cur.selectionEnd())

    def format_text(self, fn, *args):
        ch = self.chapter(self.current_id)
        if not ch or ch.format != MARKDOWN:
            return
        text, start, end = self._selection()
        self._apply_edit(text, fn(text, start, end, *args))

    def insert_link(self):
        ch = self.chapter(self.current_id)
        if not ch or ch.format != MARKDOWN:
            return
        text, start, end = self._selection()
        url, ok = QInputDialog.getText(self, "Insert Link", "Web address:", text="https://")
        if ok and url.strip() not in ("", "https://", "http://"):
            self._apply_edit(text, formatting.insert_link(text, start, end, url))
        self.editor.setFocus()

    def _apply_edit(self, old: str, edit: formatting.Edit):
        """Replaces only the part that changed, as one step for the editor's undo."""
        new = edit.text
        lead = 0
        limit = min(len(old), len(new))
        while lead < limit and old[lead] == new[lead]:
            lead += 1
        trail = 0
        while trail < limit - lead and old[-1 - trail] == new[-1 - trail]:
            trail += 1
        cur = self.editor.textCursor()
        cur.beginEditBlock()
        if old != new:
            cur.setPosition(_qt_pos(old, lead))
            cur.setPosition(_qt_pos(old, len(old) - trail), cur.MoveMode.KeepAnchor)
            cur.insertText(new[lead : len(new) - trail])
        cur.setPosition(_qt_pos(new, edit.start))
        cur.setPosition(_qt_pos(new, edit.end), cur.MoveMode.KeepAnchor)
        cur.endEditBlock()
        self.editor.setTextCursor(cur)
        self.editor.setFocus()
        self.refresh_heading_button()

    def on_details_edited(self, *_):
        if self._loading:
            return
        b = self.book
        b.title = self.title_edit.text()
        b.author = self.author_edit.text()
        b.language = language_code(self.language_combo.currentText()) or "en"
        b.publisher = self.publisher_edit.text()
        b.description = self.description_edit.toPlainText()
        self.refresh_cover()
        self.update_title()
        self.set_dirty()
        self.preview_timer.start()

    def refresh_counts(self):
        ch = self.chapter(self.current_id)
        if ch:
            words = count_words(ch.text)
            self.words_label.setText(f"{words:,} word{'s' if words != 1 else ''}")
            item = self.chapter_list.currentItem()
            if item:
                item.setData(CHAPTER_WORDS, words)
        n = len(self.book.chapters)
        self.total_label.setText(f"{self.book.word_count():,} words" if n else "")
        self.header.meta.setText(f"{n} chapter{'s' if n != 1 else ''}")

    def refresh_cover(self):
        b = self.book
        self.header.title.setText(b.display_title())
        self.header.author.setText(b.author.strip() or "No author yet")
        self.header.cover.set_book(b.title, b.author, b.cover)
        self.big_cover.set_book(b.title, b.author, b.cover)
        self.remove_cover_button.setEnabled(b.cover is not None)
        if b.cover is None:
            self.cover_info.setText("No cover yet. Use a JPEG or PNG, ideally 1600 × 2560 px.")
        elif not b.cover.is_file():
            self.cover_info.setText(f"{b.cover.name} can't be found. Choose the cover again.")
        else:
            size = image_size(b.cover)
            dims = f"{size[0]} × {size[1]} px" if size else "size unknown"
            self.cover_info.setText(f"{b.cover.name}, {dims}")

    def refresh_style_ui(self):
        style = get_style(self.book.style)
        self.style_button.setText(style.name)
        self.style_combo.setCurrentIndex(list(STYLES).index(style.key))
        self.style_actions[style.key].setChecked(True)
        font = get_font(self.book.font)
        key = font.key if font else DEFAULT_FONT
        self.font_actions[key].setChecked(True)
        self.font_button.setText(font.name if font else DEFAULT_NAME)
        self.font_combo.setCurrentIndex(self.font_combo.findData(key))
        detail = font.name if font else style.summary
        self.page_caption.setText(f"{style.name} · {detail}")

    def _font_menu_actions(self) -> list[QAction]:
        """Reader's default, a separator, then the bundled fonts."""
        sep = QAction(self)
        sep.setSeparator(True)
        acts = list(self.font_actions.values())
        return [acts[0], sep, *acts[1:]]

    def set_font(self, key: str):
        if key == self.book.font:
            return
        log.info("Font: %s -> %s", self.book.font or "default", key or "default")
        self.book.font = key
        self.refresh_style_ui()
        self.set_dirty()
        self.refresh_preview()

    def set_style(self, key: str):
        if key == self.book.style:
            return
        log.info("Reading style: %s -> %s", self.book.style, key)
        self.book.style = key
        self.refresh_style_ui()
        self.set_dirty()
        self.refresh_preview()

    def refresh_preview(self):
        if not hasattr(self, "page") or self.desk.isHidden():
            return
        style = get_style(self.book.style)
        book_family = theme.book_font_family(self.book.font)
        family = book_family or (
            theme.serif_family() if style.family == "serif" else theme.sans_family()
        )
        spacing = theme.line_spacing(book_family) if book_family else 1.2
        _paper, ink = theme.paper_colors()
        doc = self.page.document()
        doc.setDefaultStyleSheet(
            preview_css(style.key, family, 15.0, spacing) + f"body {{ color: {ink.name()}; }}"
        )
        ch = self.chapter(self.current_id)
        if ch:
            body = chapter_body(ch, preview=True).html
            # Qt draws <hr> as a full-width rule; a book marks a scene break with a centred ⁂.
            body = body.replace("<hr/>", '<p class="first" align="center">⁂</p>')
        else:
            b = self.book
            author = f"<p class='first' align='center'>{_html(b.author)}</p>" if b.author else ""
            body = f"<p>&nbsp;</p><p>&nbsp;</p><h1>{_html(b.display_title())}</h1>{author}"
        scroll = self.page.verticalScrollBar().value()
        self.page.setHtml(f"<html><body>{body}</body></html>")
        self.page.verticalScrollBar().setValue(scroll)

    # ---- Chapters ---------------------------------------------------------------------------

    def push_chapters(self, text: str, after: list[Chapter], select_after: str | None):
        self.undo_stack.push(
            SetChapters(self, text, self.book.chapters, after, select_after, self.current_id)
        )

    def add_chapter(self):
        n = len(self.book.chapters) + 1
        ch = Chapter(
            title=f"Chapter {n}", base_dir=self.project_path.parent if self.project_path else None
        )
        chapters = list(self.book.chapters)
        idx = self.current_index()
        chapters.insert(idx + 1 if idx >= 0 else len(chapters), ch)
        self.push_chapters("Add Chapter", chapters, ch.id)
        log.info("Added a chapter (%d chapters)", len(chapters))
        self.chapter_title.setFocus()
        self.chapter_title.selectAll()

    def remove_chapter(self):
        idx = self.current_index()
        if idx < 0:
            return
        chapters = list(self.book.chapters)
        removed = chapters.pop(idx)
        select = chapters[min(idx, len(chapters) - 1)].id if chapters else None
        self.push_chapters("Remove Chapter", chapters, select)
        log.info("Removed a chapter (%d left)", len(chapters))
        self.statusBar().show()
        self.statusBar().showMessage(
            f"Removed “{removed.title}”. Choose Edit > Undo Remove Chapter to bring it back.", 8000
        )
        QTimer.singleShot(8000, self.statusBar().hide)

    def move_chapter(self, step: int):
        idx = self.current_index()
        target = idx + step
        if idx < 0 or not 0 <= target < len(self.book.chapters):
            return
        chapters = list(self.book.chapters)
        chapters.insert(target, chapters.pop(idx))
        self.push_chapters("Move Chapter", chapters, self.current_id)

    def on_rows_moved(self):
        order = [
            self.chapter_list.item(r).data(CHAPTER_ID) for r in range(self.chapter_list.count())
        ]
        if order == [c.id for c in self.book.chapters]:
            return
        by_id = {c.id: c for c in self.book.chapters}
        self.push_chapters("Move Chapter", [by_id[i] for i in order], self.current_id)

    def chapter_menu(self, pos):
        item = self.chapter_list.itemAt(pos)
        if not item:
            return
        self.select_chapter(item.data(CHAPTER_ID))
        menu = QMenu(self)
        menu.addActions([self.up_action, self.down_action])
        menu.addSeparator()
        menu.addAction(self.remove_action)
        menu.exec(self.chapter_list.viewport().mapToGlobal(pos))

    def go_to_chapter(self, where: str):
        for ch in self.book.chapters:
            if ch.title.strip() == where:
                self.select_chapter(ch.id)
                return
        m = re.fullmatch(r"Chapter (\d+)", where)
        if m and 0 < int(m[1]) <= len(self.book.chapters):
            self.select_chapter(self.book.chapters[int(m[1]) - 1].id)

    # ---- Files ------------------------------------------------------------------------------

    def start_folder(self) -> str:
        folder = self.settings.last_folder
        return folder if folder and Path(folder).is_dir() else str(Path.home())

    def remember_folder(self, path: Path):
        self.settings.last_folder = str(path.parent if path.is_file() else path)

    def import_dialog(self):
        names, _ = QFileDialog.getOpenFileNames(
            self, "Import Chapters", self.start_folder(), IMPORT_FILTER
        )
        if names:
            self.import_files([Path(n) for n in names])

    def import_files(self, paths: list[Path]):
        paths = sorted(paths, key=natural_key)
        self.remember_folder(paths[0])
        imported, skipped = [], []
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            for path in paths:
                try:
                    imported.append(import_chapter(path))
                    log.info("Imported %s", path)
                except ProjectError as exc:
                    skipped.append(str(exc))
                    log.warning("Import skipped: %s", exc)
        finally:
            QApplication.restoreOverrideCursor()
        if imported:
            chapters = list(self.book.chapters)
            idx = self.current_index()
            at = idx + 1 if idx >= 0 else len(chapters)
            chapters[at:at] = imported
            label = "Import Chapter" if len(imported) == 1 else "Import Chapters"
            self.push_chapters(label, chapters, imported[0].id)
        if skipped:
            n = len(imported)
            QMessageBox.warning(
                self,
                "Import Chapters",
                f"Imported {n} chapter{'s' if n != 1 else ''}. "
                f"{len(skipped)} file{'s' if len(skipped) != 1 else ''} skipped:\n\n"
                + "\n".join(skipped[:12])
                + ("\n…" if len(skipped) > 12 else ""),
            )

    def choose_cover(self):
        name, _ = QFileDialog.getOpenFileName(
            self, "Choose Cover", self.start_folder(), COVER_FILTER
        )
        if not name:
            return
        path = Path(name)
        if path.suffix.lower() not in (".jpg", ".jpeg", ".png"):
            QMessageBox.warning(self, "Choose Cover", "The cover must be a JPEG or PNG picture.")
            return
        self.remember_folder(path)
        self.book.cover = path
        log.info("Cover set: %s", path)
        self.refresh_cover()
        self.set_dirty()

    def remove_cover(self):
        self.book.cover = None
        self.refresh_cover()
        self.set_dirty()

    def maybe_save(self) -> bool:
        """Asks to save unsaved changes. False means the user cancelled."""
        if not self.isWindowModified():
            return True
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setText(f"Do you want to save the changes to “{self.book.display_title()}”?")
        box.setInformativeText("Your changes will be lost if you don't save them.")
        box.setStandardButtons(
            QMessageBox.StandardButton.Save
            | QMessageBox.StandardButton.Discard
            | QMessageBox.StandardButton.Cancel
        )
        box.setDefaultButton(QMessageBox.StandardButton.Save)
        answer = box.exec()
        if answer == QMessageBox.StandardButton.Save:
            return self.save()
        return answer == QMessageBox.StandardButton.Discard

    def new_book(self):
        if self.maybe_save():
            log.info("New book")
            self.load_book(Book(), None)

    def open_project_dialog(self):
        if not self.maybe_save():
            return
        name, _ = QFileDialog.getOpenFileName(self, "Open", self.start_folder(), PROJECT_FILTER)
        if name:
            self.open_project(Path(name))

    def open_project(self, path: Path):
        try:
            book = load_project(path)
        except ProjectError as exc:
            log.warning("Open failed: %s", exc)
            QMessageBox.warning(self, "Open", str(exc))
            return
        log.info("Opened %s (%d chapters)", path, len(book.chapters))
        self.remember_folder(path)
        add_recent(self.settings, path)
        self.load_book(book, path)

    def fill_recent_menu(self):
        self.recent_menu.clear()
        recent = [Path(p) for p in self.settings.recent_projects if Path(p).exists()]
        for path in recent:
            act = self.recent_menu.addAction(path.stem)
            act.setToolTip(str(path))
            act.triggered.connect(
                lambda _c=False, p=path: self.maybe_save() and self.open_project(p)
            )
        if not recent:
            empty = self.recent_menu.addAction("No recent books")
            empty.setEnabled(False)
        else:
            self.recent_menu.addSeparator()
            clear = self.recent_menu.addAction("Clear Menu")
            clear.triggered.connect(lambda: self.settings.recent_projects.clear())

    def save(self) -> bool:
        if not self.project_path:
            return self.save_as()
        return self._save_to(self.project_path)

    def save_as(self) -> bool:
        suggested = (
            Path(self.start_folder()) / f"{safe_filename(self.book.display_title())}"
            f"{PROJECT_SUFFIX}"
        )
        name, _ = QFileDialog.getSaveFileName(self, "Save As", str(suggested), PROJECT_FILTER)
        if not name:
            return False
        path = Path(name)
        if path.suffix != PROJECT_SUFFIX:
            path = path.with_name(path.name + PROJECT_SUFFIX)
        return self._save_to(path)

    def _save_to(self, path: Path) -> bool:
        # Chapters written in the app resolve pictures next to the project file.
        for ch in self.book.chapters:
            if ch.base_dir is None:
                ch.base_dir = path.parent
        try:
            save_project(self.book, path)
        except ProjectError as exc:
            log.warning("Save failed: %s", exc)
            QMessageBox.warning(self, "Save", str(exc))
            return False
        log.info("Saved %s (%d chapters)", path, len(self.book.chapters))
        self.project_path = path
        self.remember_folder(path)
        add_recent(self.settings, path)
        self.update_title()
        self.set_dirty(False)
        return True

    # ---- Check and export -------------------------------------------------------------------

    def _progress(self, title: str, label: str, cancellable: bool) -> QProgressDialog:
        dlg = QProgressDialog(label, "Cancel" if cancellable else None, 0, 0, self)
        dlg.setWindowTitle(title)
        dlg.setWindowModality(Qt.WindowModality.WindowModal)
        dlg.setMinimumDuration(400)
        dlg.setAutoClose(False)
        dlg.setAutoReset(False)
        dlg.setMinimumWidth(380)
        return dlg

    def _run(self, worker, dlg: QProgressDialog):
        self._worker, self._dlg = worker, dlg
        worker.progress.connect(self.on_worker_progress)
        dlg.canceled.connect(worker.cancel)
        self._threads.append(start(worker, self))

    def on_worker_progress(self, done: int, total: int, what: str):
        if self._dlg:
            self._dlg.setMaximum(total)
            self._dlg.setValue(done)
            self._dlg.setLabelText(f"{what} ({done + 1} of {total})")

    def _close_progress(self):
        if self._dlg:
            self._dlg.reset()
            self._dlg.close()
            self._dlg.deleteLater()
            self._dlg = None

    def check(self):
        log.info("Check Book started (%d chapters)", len(self.book.chapters))
        worker = CheckWorker(self.book)
        worker.finished.connect(self.on_check_finished)
        worker.failed.connect(self.on_task_failed)
        self._run(worker, self._progress("Check Book", "Checking the book…", False))

    def on_check_finished(self, result):
        self._close_progress()
        issues, built = result
        log.info(
            "Check Book finished: %d problems, %d warnings",
            sum(i.level == ERROR for i in issues),
            sum(i.level != ERROR for i in issues),
        )
        dlg = CheckReportDialog(issues, self, checked_file=built)
        dlg.go_to_chapter.connect(self.go_to_chapter)
        dlg.export_requested.connect(lambda: QTimer.singleShot(0, self.export))
        dlg.open()

    def export(self):
        errors = [i for i in check_book(self.book) if i.level == ERROR]
        if errors:
            dlg = CheckReportDialog(
                check_book(self.book), self, can_export=False, checked_file=False
            )
            dlg.go_to_chapter.connect(self.go_to_chapter)
            dlg.open()
            return
        suggested = Path(self.start_folder()) / f"{safe_filename(self.book.display_title())}.epub"
        name, _ = QFileDialog.getSaveFileName(
            self, "Export EPUB", str(suggested), "EPUB books (*.epub)"
        )
        if not name:
            return
        path = Path(name)
        if path.suffix.lower() != ".epub":
            path = path.with_name(path.name + ".epub")
        self.remember_folder(path)
        log.info(
            "Export started: %s (%d chapters, style %s, font %s)",
            path,
            len(self.book.chapters),
            self.book.style,
            self.book.font or "default",
        )
        worker = ExportWorker(self.book, path)
        worker.finished.connect(self.on_export_finished)
        worker.failed.connect(self.on_task_failed)
        worker.cancelled.connect(self.on_export_cancelled)
        self._run(worker, self._progress("Export EPUB", "Preparing…", True))

    def on_export_finished(self, result):
        self._close_progress()
        size = result.size / 1_000_000
        size_text = f"{size:.1f} MB" if size >= 0.1 else f"{result.size // 1000 or 1} KB"
        message = (
            f"Exported {result.path.name}: {result.chapters} chapter"
            f"{'s' if result.chapters != 1 else ''}, {size_text}"
        )
        bar = self.statusBar()
        bar.show()
        bar.showMessage(message)
        if not hasattr(self, "_reveal_button"):
            self._reveal_button = QPushButton(f"Show in {file_manager_name()}")
            self._reveal_button.setFlat(True)
            bar.addPermanentWidget(self._reveal_button)
        try:
            self._reveal_button.clicked.disconnect()
        except (RuntimeError, TypeError):
            pass
        self._reveal_button.clicked.connect(lambda: app_log.reveal(result.path))
        self._reveal_button.show()
        QTimer.singleShot(15000, self._hide_status)
        if result.notes:
            box = QMessageBox(self)
            box.setIcon(QMessageBox.Icon.Information)
            box.setWindowTitle("Export EPUB")
            n = len(result.notes)
            box.setText(f"Exported with {n} warning{'s' if n != 1 else ''}")
            box.setInformativeText("The book was saved. Some parts were left out:")
            box.setDetailedText("\n".join(result.notes))
            box.open()

    def _hide_status(self):
        self.statusBar().clearMessage()
        self.statusBar().hide()

    def on_export_cancelled(self):
        self._close_progress()
        log.info("Export cancelled; no file written")

    def on_task_failed(self, message: str):
        self._close_progress()
        log.warning("Task failed: %s", message)
        QMessageBox.warning(self, APP_NAME, message)

    # ---- Help -------------------------------------------------------------------------------

    def check_updates(self):
        if not self.version_button.isEnabled():
            return
        self.version_button.setEnabled(False)
        self.version_button.setText("checking…")
        log.info("Update check started")
        worker = UpdateWorker()
        worker.finished.connect(self.on_update_result)
        worker.failed.connect(self.on_update_failed)
        self._update_worker = worker
        self._threads.append(start(worker, self))

    def _restore_version_button(self):
        self.version_button.setText(update_check.display_version())
        self.version_button.setEnabled(True)

    def on_update_result(self, info):
        self._restore_version_button()
        headline, detail = update_check.summary(info)
        log.info("Update check: latest %s, current %s (%s)", info.latest, info.current, headline)
        if info.newer:
            self.version_button.setProperty("newer", True)
            self.version_button.style().unpolish(self.version_button)
            self.version_button.style().polish(self.version_button)
            self.version_button.setToolTip(f"{info.latest} is available. Click for details.")
        box = QMessageBox(self)
        box.setWindowTitle("Check for updates")
        box.setText(headline)
        box.setInformativeText(detail)
        close = box.addButton(QMessageBox.StandardButton.Close)
        if info.offers_page:
            if info.notes:
                box.setDetailedText(info.notes)
            page = box.addButton("Open Release Page", QMessageBox.ButtonRole.AcceptRole)
            box.setDefaultButton(page)
        else:
            page = None
            box.setDefaultButton(close)
        box.exec()
        if page is not None and box.clickedButton() is page:
            QDesktopServices.openUrl(QUrl(info.url))

    def on_update_failed(self, message: str):
        self._restore_version_button()
        log.warning("Update check failed: %s", message)
        QMessageBox.warning(self, "Check for updates", message)

    def view_logs(self):
        path = app_log.log_path()
        if path is None:
            QMessageBox.warning(
                self,
                "View Logs",
                "There's no log file this session because Pagatica can't write to its data folder.",
            )
            return
        if not path.exists() or not app_log.reveal(path):
            LogPathDialog(path, self).exec()

    def report_problem(self):
        url = report_url()
        log.info("Report a Problem opened in the browser")
        QDesktopServices.openUrl(QUrl(url))

    def show_licences(self):
        TextDialog("Licences", third_party_text(), self).exec()

    def show_about(self):
        AboutDialog(self, on_licences=self.show_licences).exec()

    def toggle_preview(self, checked: bool):
        self.desk.setVisible(checked)
        self.settings.show_preview = checked
        if checked:
            self.refresh_preview()

    # ---- Window events ----------------------------------------------------------------------

    def dragEnterEvent(self, event):
        urls = event.mimeData().urls()
        ok = urls and all(
            u.isLocalFile()
            and Path(u.toLocalFile()).suffix.lower() in IMPORT_SUFFIXES | {PROJECT_SUFFIX}
            for u in urls
        )
        if ok:
            event.acceptProposedAction()

    def dropEvent(self, event):
        paths = [Path(u.toLocalFile()) for u in event.mimeData().urls()]
        projects = [p for p in paths if p.suffix.lower() == PROJECT_SUFFIX]
        if projects:
            if self.maybe_save():
                self.open_project(projects[0])
        else:
            self.import_files(paths)
        event.acceptProposedAction()

    def changeEvent(self, event):
        if event.type() == QEvent.Type.ApplicationPaletteChange:
            QTimer.singleShot(0, self.apply_theme)
        super().changeEvent(event)

    def closeEvent(self, event):
        if not self.maybe_save():
            event.ignore()
            return
        s = self.settings
        s.window_geometry = bytes(self.saveGeometry().toBase64()).decode()
        s.splitter_state = bytes(self.splitter.saveState().toBase64()).decode()
        self.store.save(s)
        log.info("Window closed")
        event.accept()


def _py_index(text: str, pos: int) -> int:
    """Qt counts text in UTF-16 units; Python counts characters. They differ for emoji."""
    return len(text.encode("utf-16-le")[: pos * 2].decode("utf-16-le", "ignore"))


def _qt_pos(text: str, index: int) -> int:
    return len(text[:index].encode("utf-16-le")) // 2


def _html(text: str) -> str:
    return html.escape(text)
