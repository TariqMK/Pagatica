"""Pagatica's main window: four stages (Write, Design, Check, Publish) for one book."""

from __future__ import annotations

import html
import logging
import re
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QByteArray, QEvent, QSize, Qt, QTime, QTimer, QUrl
from PySide6.QtGui import (
    QAction,
    QActionGroup,
    QDesktopServices,
    QFont,
    QImage,
    QImageReader,
    QKeySequence,
    QUndoCommand,
    QUndoStack,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QButtonGroup,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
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

from .. import APP_NAME, app_log, formatting, matter, pictures, update_check
from ..book import (
    IMPORT_SUFFIXES,
    MARKDOWN,
    PROJECT_SUFFIX,
    SECTION,
    TEXT,
    Book,
    Chapter,
    ProjectError,
    chapter_labels,
    count_words,
    import_chapter,
    load_project,
    natural_key,
    save_project,
)
from ..check import ERROR, check_book, image_size
from ..convert import chapter_body
from ..epub import is_rtl
from ..feedback import report_url
from ..fonts import DEFAULT_FONT, DEFAULT_NAME, DEFAULT_SUMMARY, FONTS, get_font
from ..paths import file_manager_name
from ..profiles import Design, ProfileStore, clean_name
from ..recovery import Recovery
from ..settings import Settings, SettingsStore, add_recent
from ..styles import (
    LAYOUT,
    PREVIEW_MARGINS,
    SCENE_TEXT,
    STYLES,
    get_style,
    layout_steps,
    preview_css,
    preview_heading_px,
)
from . import plain_cover, theme
from .cards import (
    CHAPTER_EXCERPT,
    CHAPTER_GROUP,
    CHAPTER_MISSING,
    CHAPTER_NUMBER,
    GROUP_ALONE,
    GROUP_END,
    GROUP_INSIDE,
    GROUP_START,
    ChapterCardDelegate,
    FontCard,
    LengthBar,
    ReaderView,
    RemoveButton,
    Segmented,
    StripTile,
    StyleCard,
    excerpt_of,
    status_dot,
)
from .dialogs import AboutDialog, FootnoteDialog, LogPathDialog, TextDialog, third_party_text
from .find_bar import FindBar, Finder
from .footnote_bar import FootnoteBar
from .picture_bar import PictureBar
from .spell import SpellCheck
from .symbols import SymbolPanel
from .widgets import (
    CHAPTER_ID,
    CHAPTER_WORDS,
    ChapterEditor,
    ColourDot,
    CoverView,
    FormatBar,
    MarkdownHighlighter,
    PageView,
    StillCombo,
    picture_files,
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
RECOVERY_MS = 10_000  # Unsaved changes are never older than this in the recovery copy
PICTURE_FILTER = f"Pictures ({' '.join('*' + ext for ext in pictures.IMAGE_TYPES)})"
LAYOUT_ROWS = [  # Choice, label and tooltip, in the order shown in Design
    ("gap", "Space between paragraphs", ""),
    ("indent", "First-line indent", "The first paragraph after a heading or a break has none"),
    ("line", "Line spacing", ""),
    ("align", "Text alignment", ""),
    ("hyphens", "Hyphenation", "Splits long words at the end of a line. The preview can't show it"),
    ("margins", "Side margins", "Added to the margins of the reading app"),
    ("heading_size", "Heading size", ""),
    ("heading_align", "Heading position", ""),
    ("heading_space", "Space around headings", ""),
    ("scene", "Scene break", "The mark shown for * * * on a line of its own"),
]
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


STAGES = [("write", "Write"), ("design", "Design"), ("check", "Check"), ("publish", "Publish")]
WORDS_PER_MINUTE = 230


def reading_time(words: int) -> str:
    if words == 0:
        return "no reading time"
    minutes = max(1, round(words / WORDS_PER_MINUTE))
    return f"about {minutes} min"


def _name(ch: Chapter) -> str:
    kind = "section" if matter.is_section(ch) else "chapter"
    return ch.title.strip() or f"Untitled {kind}"


def count_pictures(book: Book) -> int:
    return sum(
        len(re.findall(r"!\[[^\]]*\]\(", c.text)) for c in book.chapters if c.format == MARKDOWN
    )


def _label(text: str = "", name: str = "", wrap: bool = False) -> QLabel:
    label = QLabel(text)
    if name:
        label.setObjectName(name)
    label.setWordWrap(wrap)
    return label


def _clear(layout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        if item.widget():
            item.widget().deleteLater()
        elif item.layout():
            _clear(item.layout())


class MainWindow(QMainWindow):
    def __init__(self, store: SettingsStore, settings: Settings, notices: list[str] | None = None):
        super().__init__()
        self.store, self.settings = store, settings
        self.profiles = ProfileStore(store.data_dir)
        self.profile: str | None = None  # The profile the book's design came from
        self.book = Book()
        self.project_path: Path | None = None
        self.current_id: str | None = None
        self.stage = "write"
        self.undo_stack = QUndoStack(self)
        self._loading = False
        self._opening = False  # True while a whole book loads
        self._threads = []
        self._dlg = None
        self._worker = None
        self._rev = 0  # Goes up with every change, so a check knows if it is out of date
        self._check = None  # (issues, built, rev, time) of the last check
        self._checking = False
        self._check_worker = None
        self._epubcheck = ""
        self._last_export = ""

        theme.set_appearance(settings.appearance)
        theme.install(QApplication.instance())
        self.setWindowTitle("Untitled book[*]")
        self.setWindowIcon(theme.app_icon())
        self.setAcceptDrops(True)
        self.resize(1320, 840)
        self.setMinimumSize(980, 620)

        self.preview_timer = QTimer(self, singleShot=True, interval=250)
        self.preview_timer.timeout.connect(self.refresh_preview)
        self.fit_timer = QTimer(self, singleShot=True, interval=250)
        self.fit_timer.timeout.connect(self.refit_preview)
        self._drawn_for = (0, 0)  # The text width and page width the preview was drawn for
        self._refitted = False
        self.words_timer = QTimer(self, singleShot=True, interval=400)
        self.words_timer.timeout.connect(self.refresh_counts)

        self.picture_folder = ""  # Where the last picture came from, until the app closes
        self._picture_edit = None  # The last change from the picture bar, to join undo steps

        self.recovery = Recovery(store.data_dir)
        self.recovery_timer = QTimer(self, singleShot=True, interval=RECOVERY_MS)
        self.recovery_timer.timeout.connect(self.write_recovery)

        self._build_actions()
        self._build_ui()
        self.finder = Finder(self, self.find_bar)
        self.spell = SpellCheck(self, store.data_dir)
        self._build_menus()
        self.apply_theme()
        QApplication.styleHints().colorSchemeChanged.connect(lambda _s: self.apply_theme())

        if settings.window_geometry:
            self.restoreGeometry(QByteArray.fromBase64(settings.window_geometry.encode()))
        if settings.write_splitter:
            self.splitter.restoreState(QByteArray.fromBase64(settings.write_splitter.encode()))
        self.preview_action.setChecked(settings.show_preview)
        self.reader.set_device(settings.preview_device)
        self.reader.set_text_size(settings.preview_text_size)

        self.load_book(Book(), None)
        self.set_stage(settings.stage if settings.stage in dict(STAGES) else "write")
        if self.profiles.problem:
            notices = [*(notices or []), self.profiles.problem]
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
        self.find_action = a("Find and Replace…", lambda: self.finder.open(), K.Find)
        self.find_next_action = a("Find Next", lambda: self.find_step(1), K.FindNext)
        self.find_previous_action = a("Find Previous", lambda: self.find_step(-1), K.FindPrevious)
        self.spelling_action = a("Check Spelling While Typing", self.toggle_spelling)
        self.spelling_action.setCheckable(True)
        self.spelling_action.setChecked(self.settings.check_spelling)
        self.page_actions = {
            key: a(page.name, lambda _c=False, k=key: self.add_page(k))
            for key, page in matter.PAGES.items()
        }

        self.add_action = a(
            "New Chapter",
            self.add_chapter,
            "Ctrl+Shift+N",
            "plus",
            "Add a chapter after the selected one",
        )
        self.section_action = a(
            "New Section",
            self.add_section,
            "Ctrl+Alt+N",
            "list",
            "Add a section after the selected chapter. It holds the chapters that follow it",
        )
        self.section_here_action = a("Start Section Here", self.start_section_here)
        self.section_here_action.setToolTip("Put this chapter and those after it in a new section")
        self.remove_action = a("Remove Chapter", lambda: self.ask_remove(), "Ctrl+Backspace")
        self.up_action = a("Move Chapter Up", lambda: self.move_chapter(-1), "Ctrl+Alt+Left")
        self.down_action = a("Move Chapter Down", lambda: self.move_chapter(1), "Ctrl+Alt+Right")
        self.details_action = a("Book Details", self.show_details, "Ctrl+Shift+D")
        self.check_action = a(
            "Check Book",
            self.check_now,
            "Ctrl+Shift+K",
            "book-check",
            "Check the book for problems before you export",
        )
        self.preview_action = a(
            "Show Preview While Writing",
            self.toggle_preview,
            "Ctrl+Alt+P",
            "panel-right",
            "Show or hide the reader beside the editor",
        )
        self.preview_action.setCheckable(True)

        self.stage_group = QActionGroup(self)
        self.stage_actions: dict[str, QAction] = {}
        for n, (key, label) in enumerate(STAGES, 1):
            act = a(label, lambda _c=False, k=key: self.set_stage(k), f"Ctrl+{n}")
            act.setCheckable(True)
            self.stage_group.addAction(act)
            self.stage_actions[key] = act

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
        self.font_choices = [(DEFAULT_FONT, DEFAULT_NAME, DEFAULT_SUMMARY)] + [
            (key, f.name, f.summary) for key, f in FONTS.items()
        ]
        for key, name, summary in self.font_choices:
            act = QAction(name, self, checkable=True)
            act.setToolTip(summary)
            act.triggered.connect(lambda _c=False, k=key: self.set_font(k))
            self.font_group.addAction(act)
            self.font_actions[key] = act

        self.appearance_group = QActionGroup(self)
        self.appearance_actions: dict[str, QAction] = {}
        for key, label in theme.APPEARANCES:
            act = QAction(label, self, checkable=True)
            act.triggered.connect(lambda _c=False, k=key: self.set_appearance(k))
            self.appearance_group.addAction(act)
            self.appearance_actions[key] = act
        self.appearance_actions[theme.appearance()].setChecked(True)

        self._build_format_actions()
        self.symbol_panel: SymbolPanel | None = None  # Made when first opened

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
        self.underline_action = a(
            "Underline",
            lambda: self.format_text(F.toggle_emphasis, F.UNDERLINE),
            "Ctrl+U",
            "underline",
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
        self.align_actions: dict[str, QAction] = {}
        for side, name, keys in (
            (F.LEFT, "Align Left", "Ctrl+Shift+L"),
            (F.CENTER, "Centre", "Ctrl+Shift+E"),
            (F.RIGHT, "Align Right", "Ctrl+Shift+R"),
        ):
            act = a(
                name,
                lambda _c=False, s=side: self.format_text(F.set_alignment, s),
                keys,
                f"text-align-{side}",
            )
            act.setCheckable(True)
            self.align_actions[side] = act
        self.break_action = a(
            "Scene Break",
            lambda: self.format_text(F.insert_scene_break),
            "Ctrl+Shift+Return",
            "separator-horizontal",
        )
        self.link_action = a("Link…", self.insert_link, "Ctrl+K", "link")
        self.footnote_action = a("Footnote…", self.edit_footnote, "Ctrl+Alt+F", "superscript")
        self.picture_action = a("Picture…", self.insert_picture, "Ctrl+Shift+P", "image")
        self.symbol_action = a("Symbol…", self.show_symbols, "Ctrl+Shift+Y", "omega")
        self.format_actions = [
            self.bold_action,
            self.italic_action,
            self.underline_action,
            *self.heading_actions,
            self.quote_action,
            self.bullets_action,
            self.numbers_action,
            *self.align_actions.values(),
            self.break_action,
            self.link_action,
            self.footnote_action,
            self.picture_action,
            self.symbol_action,
        ]
        for act in self.format_actions:
            tip = act.text().rstrip("…")
            keys = act.shortcut().toString(QKeySequence.SequenceFormat.NativeText)
            if act is self.footnote_action:
                tip = "Add a footnote, or edit the one at the cursor"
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
        edit.addSeparator()
        edit.addActions([self.find_action, self.find_next_action, self.find_previous_action])
        edit.addSeparator()
        edit.addAction(self.spelling_action)

        fmt = bar.addMenu("F&ormat")
        fmt.addActions([self.bold_action, self.italic_action, self.underline_action])
        fmt.addSeparator()
        fmt.addActions(self.heading_actions)
        fmt.addSeparator()
        fmt.addActions([self.quote_action, self.bullets_action, self.numbers_action])
        fmt.addSeparator()
        fmt.addActions(list(self.align_actions.values()))
        fmt.addSeparator()
        fmt.addActions(
            [
                self.break_action,
                self.link_action,
                self.footnote_action,
                self.picture_action,
                self.symbol_action,
            ]
        )

        book = bar.addMenu("&Book")
        book.addActions([self.details_action, self.add_action])
        book.addActions([self.section_action, self.section_here_action])
        self.page_menu = book.addMenu("Add Page")
        self._fill_page_menu(self.page_menu)
        self.tile_menu = QMenu(self)
        self.tile_menu.addActions([self.section_action, self.section_here_action])
        self._fill_page_menu(self.tile_menu)
        self.page_tile.setMenu(self.tile_menu)
        book.addAction(self.remove_action)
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
        view.addActions(list(self.stage_actions.values()))
        view.addSeparator()
        view.addAction(self.preview_action)
        view.addSeparator()
        appearance_menu = view.addMenu("Appearance")
        appearance_menu.addActions(list(self.appearance_actions.values()))

        help_menu = bar.addMenu("&Help")
        help_menu.addActions([self.report_action, self.logs_action, self.update_action])
        help_menu.addSeparator()
        help_menu.addActions([self.licences_action, self.about_action])

    def _build_ui(self):
        central = QWidget(objectName="central")
        outer = QVBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.setCentralWidget(central)

        # Top bar: name and version, the four stages, and Export
        top = QFrame(objectName="topBar")
        top.setFixedHeight(56)
        row = QHBoxLayout(top)
        row.setContentsMargins(18, 0, 14, 0)
        left = QWidget()
        lrow = QHBoxLayout(left)
        lrow.setContentsMargins(0, 0, 0, 0)
        lrow.setSpacing(8)
        wordmark = _label(APP_NAME, "wordmark")
        wordmark.setFont(theme.ui_font(delta=1, weight=QFont.Weight.DemiBold))
        lrow.addWidget(wordmark)
        self.version_button = QToolButton(objectName="versionButton")
        self.version_button.setText(update_check.display_version())
        self.version_button.setToolTip("Check for updates")
        self.version_button.setAccessibleName(f"Version {update_check.display_version()}")
        self.version_button.setAccessibleDescription("Check GitHub for a newer release.")
        self.version_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.version_button.clicked.connect(self.check_updates)
        lrow.addWidget(self.version_button)
        lrow.addStretch()
        self.stages = Segmented(STAGES, "stageSwitch")
        self.stages.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.stages.changed.connect(self.set_stage)
        right = QWidget()
        rrow = QHBoxLayout(right)
        rrow.setContentsMargins(0, 0, 0, 0)
        rrow.addStretch()
        self.export_button = QPushButton("Export EPUB", objectName="primary")
        self.export_button.setToolTip("Export the book as an EPUB file")
        self.export_button.clicked.connect(self.export)
        rrow.addWidget(self.export_button)
        row.addWidget(left, 1)
        row.addWidget(self.stages, 0, Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(right, 1)
        outer.addWidget(top)

        self.page = PageView()
        self.page.setObjectName("page")
        self.page.setAccessibleName("Reader preview")
        self.page.anchorClicked.connect(self.on_preview_link)
        self.page.picture_clicked.connect(self.select_picture)
        self.page.picture_placed.connect(self.on_picture_dragged)
        self.page.picture_sized.connect(self.on_picture_resized)
        self.page.width_changed.connect(self.fit_timer.start)
        self.reader = ReaderView(self.page)
        self.reader.device_changed.connect(self.on_device_changed)
        self.reader.text_size_changed.connect(self.on_text_size_changed)
        self.desk = self.reader

        self.stage_stack = QStackedWidget(objectName="stages")
        self.write_page = self._build_write()
        self.design_page = self._build_design()
        self.check_page = self._build_check()
        self.publish_page = self._build_publish()
        for page in (self.write_page, self.design_page, self.check_page, self.publish_page):
            self.stage_stack.addWidget(page)
        outer.addWidget(self.stage_stack, 1)

        self.statusBar().setSizeGripEnabled(False)
        self.statusBar().hide()
        self.note_undo = QPushButton("Undo")
        self.note_undo.setCursor(Qt.CursorShape.PointingHandCursor)
        self.note_undo.clicked.connect(self.undo_stack.undo)
        self.note_undo.hide()
        self.statusBar().addPermanentWidget(self.note_undo)
        self.note_timer = QTimer(self, singleShot=True, interval=8000)
        self.note_timer.timeout.connect(self.end_note)
        self.undo_stack.indexChanged.connect(self.end_undo_note)

    # ---- Write --------------------------------------------------------------------------------

    def _build_write(self) -> QWidget:
        page = QWidget(objectName="writePage")
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)

        strip = QFrame(objectName="strip")
        s = QHBoxLayout(strip)
        s.setContentsMargins(18, 6, 18, 4)
        s.setSpacing(12)
        self.strip_cover = CoverView(60, 90, clickable=True)
        self.strip_cover.setToolTip("Book details")
        self.strip_cover.setAccessibleName("Book details")
        self.strip_cover.clicked.connect(self.show_details)
        s.addWidget(self.strip_cover, 0, Qt.AlignmentFlag.AlignVCenter)
        self.strip_rule = rule = QFrame(objectName="vrule")
        rule.setFixedSize(1, 88)
        s.addWidget(rule, 0, Qt.AlignmentFlag.AlignVCenter)

        self.chapter_list = QListWidget(objectName="chapterStrip")
        self.chapter_list.setFlow(QListWidget.Flow.LeftToRight)
        self.chapter_list.setWrapping(False)
        self.chapter_list.setFrameShape(QFrame.Shape.NoFrame)
        self.chapter_list.setFixedHeight(128)
        self.chapter_list.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.chapter_list.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.chapter_list.setUniformItemSizes(True)
        self.card_delegate = ChapterCardDelegate(self.chapter_list)
        self.chapter_list.setItemDelegate(self.card_delegate)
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
        self.remove_button = RemoveButton(self.chapter_list)
        self.remove_button.remove_requested.connect(
            lambda row: self.ask_remove(self.chapter_list.item(row).data(CHAPTER_ID))
        )
        self.chapter_list.viewport().setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.chapter_list.setMouseTracking(True)
        self.chapter_list.setAttribute(Qt.WidgetAttribute.WA_MacShowFocusRect, False)
        s.addWidget(self.chapter_list, 10)  # Takes the room first, up to its maximum width

        # New chapter and Import, as labelled cards the size of a chapter card, after the last
        # chapter. With no chapters they hide, with the cards and the rule, because the empty
        # page below offers the same two actions.
        self.strip_tiles = QWidget()
        tiles = QHBoxLayout(self.strip_tiles)
        tiles.setSpacing(10)
        tiles.setContentsMargins(0, 0, 0, 22)
        self.add_tile = StripTile("New\nchapter")
        self.import_tile = StripTile("Import\nfiles")
        for tile, action in (
            (self.add_tile, self.add_action),
            (self.import_tile, self.import_action),
        ):
            tile.setToolTip(action.toolTip() or action.text())
            tile.setAccessibleName(action.text().rstrip("…"))
            tile.clicked.connect(action.trigger)
            tiles.addWidget(tile, 0, Qt.AlignmentFlag.AlignVCenter)
        self.page_tile = StripTile("Section\nor page")
        self.page_tile.setToolTip(
            "Add a section to hold chapters, a title page, a dedication or another page"
        )
        self.page_tile.setAccessibleName("Add Section or Page")
        self.page_tile.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        tiles.insertWidget(1, self.page_tile, 0, Qt.AlignmentFlag.AlignVCenter)
        s.addWidget(self.strip_tiles)
        s.addStretch(1)

        info = QVBoxLayout()
        info.setSpacing(3)
        info.addStretch()
        self.chapter_heading = _label("", "stripTitle")
        self.chapter_heading.setFont(theme.ui_font(weight=QFont.Weight.Medium))
        self.chapter_heading.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.chapter_meta = _label("", "meta")
        self.chapter_meta.setAlignment(Qt.AlignmentFlag.AlignRight)
        info.addWidget(self.chapter_heading)
        info.addWidget(self.chapter_meta)
        info.addSpacing(22)
        s.addLayout(info)
        v.addWidget(strip)

        self.write_body = QStackedWidget()
        self.splitter = QSplitter(Qt.Orientation.Horizontal, objectName="writeSplitter")
        self.splitter.setHandleWidth(1)
        self.splitter.setChildrenCollapsible(False)
        holder = QWidget(objectName="editorHolder")
        hv = QVBoxLayout(holder)
        hv.setContentsMargins(20, 18, 18, 18)
        hv.addWidget(self._build_editor())
        holder.setMinimumWidth(420)
        self.write_slot = QWidget()
        self.write_slot.setMinimumWidth(320)
        self.write_slot_layout = QVBoxLayout(self.write_slot)
        self.write_slot_layout.setContentsMargins(0, 0, 0, 0)
        self.splitter.addWidget(holder)
        self.splitter.addWidget(self.write_slot)
        self.splitter.setStretchFactor(0, 1)
        self.splitter.setStretchFactor(1, 0)
        self.splitter.setSizes([820, 460])
        self.editor_page = self.splitter
        self.empty_page = self._build_empty()
        self.write_body.addWidget(self.splitter)
        self.write_body.addWidget(self.empty_page)
        v.addWidget(self.write_body, 1)
        return page

    def _build_editor(self) -> QWidget:
        card = QFrame(objectName="editorCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(1, 1, 1, 1)
        layout.setSpacing(0)
        self.chapter_title = QLineEdit(objectName="chapterTitle")
        self.chapter_title.setFrame(False)
        self.chapter_title.setPlaceholderText("Chapter title")
        title_font = theme.ui_font(delta=9, weight=QFont.Weight.Medium)
        self.chapter_title.setFont(theme.with_symbols(title_font))
        self.chapter_title.setAccessibleName("Chapter title")
        self.chapter_title.textEdited.connect(self.on_chapter_title_edited)
        self.chapter_title.returnPressed.connect(lambda: self.editor.setFocus())

        self.format_bar = self._build_format_bar()
        bar_row = QFrame(objectName="formatRow")
        self.format_row = QHBoxLayout(bar_row)
        self.format_row.setContentsMargins(20, 8, 20, 8)
        self.format_row.addWidget(self.format_bar)
        self.format_row.addStretch()
        layout.addWidget(bar_row)
        self.find_bar = FindBar()
        self.find_bar.hide()
        layout.addWidget(self.find_bar)

        self.title_row = QHBoxLayout()
        self.title_row.setContentsMargins(28, 22, 28, 0)
        self.title_row.addWidget(self.chapter_title)
        layout.addLayout(self.title_row)

        self.editor = ChapterEditor()
        self.editor.setObjectName("editor")
        self.editor.setAccessibleName("Chapter text")
        self.highlighter = MarkdownHighlighter(self.editor.document())
        self.editor.column_changed.connect(self.on_column_changed)
        self.editor.textChanged.connect(self.on_text_changed)
        self.editor.cursorPositionChanged.connect(self.refresh_heading_button)
        self.editor.cursorPositionChanged.connect(self.refresh_picture_bar)
        self.editor.cursorPositionChanged.connect(self.refresh_footnote_bar)
        self.editor.menu_opening.connect(self.fill_footnote_menu)
        # Queued: a drop must finish before the text changes or a message opens.
        queued = Qt.ConnectionType.QueuedConnection
        self.editor.pictures_added.connect(self.add_pictures, queued)
        self.editor.image_pasted.connect(self.paste_image, queued)
        layout.addWidget(self.editor, 1)

        self.picture_bar = PictureBar()
        self.picture_bar.changed.connect(self.on_picture_changed)
        self.picture_bar.move_requested.connect(self.move_picture)
        self.picture_bar.replace_requested.connect(self.replace_picture)
        self.picture_bar.remove_requested.connect(self.remove_picture)
        self.picture_bar.hide()
        layout.addWidget(self.picture_bar)

        self.footnote_bar = FootnoteBar()
        self.footnote_bar.edit_requested.connect(self.edit_footnote)
        self.footnote_bar.remove_requested.connect(self.remove_footnote)
        self.footnote_bar.hide()
        layout.addWidget(self.footnote_bar)

        footer = QFrame(objectName="editorFooter")
        row = QHBoxLayout(footer)
        row.setContentsMargins(16, 6, 18, 8)
        self.format_combo = QComboBox(objectName="quietCombo")
        self.format_combo.addItem("Markdown", MARKDOWN)
        self.format_combo.addItem("Plain text", TEXT)
        self.format_combo.setToolTip("How Pagatica reads this chapter's text")
        self.format_combo.activated.connect(self.on_format_changed)
        self.saved_label = _label("", "meta")
        self.picture_warning = QPushButton(objectName="warning")
        self.picture_warning.setCursor(Qt.CursorShape.PointingHandCursor)
        self.picture_warning.clicked.connect(self.go_to_missing_picture)
        self.picture_warning.hide()
        row.addWidget(self.format_combo)
        row.addWidget(self.picture_warning)
        row.addStretch()
        self.spelling_label = _label("", "meta")
        row.addWidget(self.spelling_label)
        row.addSpacing(12)
        row.addWidget(self.saved_label)
        layout.addWidget(footer)
        return card

    def _build_format_bar(self) -> QToolBar:
        bar = FormatBar("Format", objectName="formatBar")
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
        bar.addActions([self.bold_action, self.italic_action, self.underline_action])
        bar.addSeparator()
        bar.addActions([self.quote_action, self.bullets_action, self.numbers_action])
        bar.addSeparator()
        bar.addActions(list(self.align_actions.values()))
        bar.addSeparator()
        bar.addActions(
            [
                self.break_action,
                self.link_action,
                self.footnote_action,
                self.picture_action,
                self.symbol_action,
            ]
        )
        return bar

    def _build_empty(self) -> QWidget:
        page = QWidget(objectName="emptyPage")
        layout = QVBoxLayout(page)
        layout.addStretch(2)
        inner = QVBoxLayout()
        inner.setSpacing(8)
        headline = QLabel("Start your book")
        headline.setFont(theme.ui_font(delta=10, weight=QFont.Weight.Medium))
        headline.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        body = _label(
            "Write a chapter here, or import Markdown and text files.\n"
            "Each file becomes a chapter. You can also drop files on this window.",
            "secondary",
            wrap=True,
        )
        body.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        inner.addWidget(headline)
        inner.addWidget(body)
        inner.addSpacing(16)
        buttons = QHBoxLayout()
        buttons.addStretch()
        new = QPushButton("New Chapter", objectName="primary")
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

    # ---- Design -------------------------------------------------------------------------------

    def _section(self, layout: QVBoxLayout, title: str, caption: str = "") -> None:
        head = QHBoxLayout()
        t = _label(title, "sectionTitle")
        t.setFont(theme.ui_font(delta=2, weight=QFont.Weight.Medium))
        head.addWidget(t)
        head.addStretch()
        if caption:
            head.addWidget(_label(caption, "meta"))
        layout.addLayout(head)

    def _build_design(self) -> QWidget:
        page = QWidget(objectName="designPage")
        row = QHBoxLayout(page)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        scroll = QScrollArea(objectName="plainScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget(objectName="designContent")
        v = QVBoxLayout(content)
        v.setContentsMargins(28, 24, 28, 28)
        v.setSpacing(12)

        v.addLayout(self._build_profile_bar())
        v.addSpacing(12)

        self._section(v, "Reading style", "Paragraphs, spacing and type size")
        grid = QGridLayout()
        grid.setSpacing(12)
        self.style_cards: dict[str, StyleCard] = {}
        self.style_card_group = QButtonGroup(self)
        for i, (key, style) in enumerate(STYLES.items()):
            card = StyleCard(style)
            card.clicked.connect(lambda _c=False, k=key: self.set_style(k))
            self.style_card_group.addButton(card)
            self.style_cards[key] = card
            grid.addWidget(card, i // 2, i % 2)
        v.addLayout(grid)
        v.addSpacing(12)

        self._section(v, "Layout", "Starts from the reading style")
        v.addLayout(self._build_layout_rows())
        v.addSpacing(12)

        self._section(v, "Font", "Carried inside the book")
        fonts = QGridLayout()
        fonts.setSpacing(10)
        self.font_cards: dict[str, FontCard] = {}
        self.font_card_group = QButtonGroup(self)
        for i, (key, name, summary) in enumerate(self.font_choices):
            family = theme.book_font_family(key) if key else theme.serif_family()
            card = FontCard(key, name, summary, family or theme.serif_family())
            card.clicked.connect(lambda _c=False, k=key: self.set_font(k))
            self.font_card_group.addButton(card)
            self.font_cards[key] = card
            fonts.addWidget(card, i // 4, i % 4)
        v.addLayout(fonts)
        v.addSpacing(12)

        self._section(v, "The book by chapter length")
        self.length_bar = LengthBar()
        self.length_bar.chapter_clicked.connect(self.preview_chapter_from_bar)
        v.addWidget(self.length_bar)
        self.length_caption = _label("", "meta")
        v.addWidget(self.length_caption)
        v.addStretch()
        scroll.setWidget(content)
        row.addWidget(scroll, 1)

        self.design_slot = QWidget(objectName="designSlot")
        self.design_slot.setFixedWidth(420)
        self.design_slot_layout = QVBoxLayout(self.design_slot)
        self.design_slot_layout.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.design_slot)
        return page

    def _build_profile_bar(self) -> QHBoxLayout:
        """The saved designs: choose one, save this one, or change the chosen one."""
        row = QHBoxLayout()
        row.setSpacing(8)
        title = _label("Profile", "sectionTitle")
        title.setFont(theme.ui_font(delta=2, weight=QFont.Weight.Medium))
        row.addWidget(title)
        row.addSpacing(8)
        self.profile_combo = StillCombo()
        self.profile_combo.setAccessibleName("Design profile")
        self.profile_combo.setToolTip("A reading style, layout and font you saved under a name")
        self.profile_combo.setMinimumWidth(150)
        self.profile_combo.setMaximumWidth(280)
        self.profile_combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.profile_combo.activated.connect(
            lambda i: self.apply_profile(self.profile_combo.itemText(i))
        )
        row.addWidget(self.profile_combo, 1)
        self.save_profile_button = QPushButton("Save As…")
        self.save_profile_button.setToolTip("Save this style, layout and font as a new profile")
        self.save_profile_button.clicked.connect(self.save_profile_as)
        row.addWidget(self.save_profile_button)
        self.update_profile_button = QPushButton("Update")
        self.update_profile_button.setToolTip("Save your changes to the chosen profile")
        self.update_profile_button.clicked.connect(self.update_profile)
        row.addWidget(self.update_profile_button)
        self.profile_more = QPushButton("More")
        menu = QMenu(self.profile_more)
        menu.addAction("Rename…", self.rename_profile)
        menu.addAction("Delete…", self.delete_profile)
        self.profile_more.setMenu(menu)
        row.addWidget(self.profile_more)
        row.addStretch()
        return row

    def _build_layout_rows(self) -> QGridLayout:
        """One row of steps for each layout choice, and a button that clears them all."""
        rows = QGridLayout()
        rows.setHorizontalSpacing(16)
        rows.setVerticalSpacing(8)
        rows.setColumnStretch(2, 1)
        self.layout_controls: dict[str, Segmented] = {}
        for i, (choice, name, tip) in enumerate(LAYOUT_ROWS):
            choices = [(k, label) for k, (label, _v) in LAYOUT[choice].items()]
            # More than four in one row would make the page wider than the smallest window.
            steps = Segmented(choices, "pill", columns=3 if len(choices) > 4 else 0)
            for button in steps.buttons.values():
                button.setAccessibleName(f"{name}: {button.text()}")
            label = _label(name, "fieldLabel")
            for w in (steps, label):
                w.setToolTip(tip)
            steps.changed.connect(lambda step, c=choice: self.set_layout_step(c, step))
            self.layout_controls[choice] = steps
            rows.addWidget(label, i, 0)
            rows.addWidget(steps, i, 1)
        self.reset_layout_button = QPushButton()
        self.reset_layout_button.clicked.connect(self.reset_layout)
        rows.addWidget(self.reset_layout_button, len(LAYOUT_ROWS), 1, Qt.AlignmentFlag.AlignLeft)
        return rows

    # ---- Check --------------------------------------------------------------------------------

    def _build_check(self) -> QWidget:
        page = QWidget(objectName="checkPage")
        row = QHBoxLayout(page)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)

        side = QFrame(objectName="sidePanel")
        side.setFixedWidth(280)
        sv = QVBoxLayout(side)
        sv.setContentsMargins(20, 24, 20, 20)
        sv.setSpacing(12)
        summary = QFrame(objectName="card")
        cv = QVBoxLayout(summary)
        cv.setContentsMargins(16, 16, 16, 16)
        cv.setSpacing(4)
        self.check_headline = _label("Not checked yet", wrap=True)
        self.check_headline.setFont(theme.ui_font(delta=4, weight=QFont.Weight.Medium))
        self.check_counts = _label("", "meta", wrap=True)
        cv.addWidget(self.check_headline)
        cv.addWidget(self.check_counts)
        cv.addSpacing(10)
        bars = QHBoxLayout()
        bars.setSpacing(6)
        self.check_bars: dict[str, QFrame] = {}
        for key, label in (("chapters", "Chapters"), ("file", "File"), ("cover", "Cover")):
            col = QVBoxLayout()
            col.setSpacing(4)
            bar = QFrame(objectName="statusBar")
            bar.setFixedHeight(6)
            self.check_bars[key] = bar
            col.addWidget(bar)
            col.addWidget(_label(label, "meta"))
            bars.addLayout(col)
        cv.addLayout(bars)
        sv.addWidget(summary)
        self.check_again = QPushButton("Check Again")
        self.check_again.clicked.connect(self.check_now)
        sv.addWidget(self.check_again)
        self.check_time = _label("", "meta", wrap=True)
        sv.addWidget(self.check_time)
        sv.addWidget(
            _label(
                "Pagatica checks the book, then runs EPUBCheck, the official EPUB checker many "
                "stores use. A store may still have rules of its own.",
                "meta",
                wrap=True,
            )
        )
        sv.addStretch()
        row.addWidget(side)

        scroll = QScrollArea(objectName="plainScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget(objectName="checkContent")
        self.check_list = QVBoxLayout(content)
        self.check_list.setContentsMargins(28, 24, 28, 28)
        self.check_list.setSpacing(6)
        scroll.setWidget(content)
        row.addWidget(scroll, 1)
        return page

    # ---- Publish ------------------------------------------------------------------------------

    def _build_publish(self) -> QWidget:
        page = QWidget(objectName="publishPage")
        row = QHBoxLayout(page)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)

        desk = QFrame(objectName="coverDesk")
        desk.setFixedWidth(300)
        dv = QVBoxLayout(desk)
        dv.setContentsMargins(24, 36, 24, 24)
        dv.setSpacing(10)
        self.big_cover = CoverView(160, 240, pages=True)
        dv.addWidget(self.big_cover, 0, Qt.AlignmentFlag.AlignHCenter)
        dv.addSpacing(12)
        self.cover_colours = QWidget()  # Only for the plain cover
        dots = QHBoxLayout(self.cover_colours)
        dots.setContentsMargins(0, 0, 0, 4)
        dots.setSpacing(3)
        dots.addStretch()
        self.cover_colour_group = QButtonGroup(self)
        for key, look in plain_cover.COLOURS.items():
            dot = ColourDot(key, look)
            self.cover_colour_group.addButton(dot)
            dots.addWidget(dot)
        dots.addStretch()
        self.cover_colour_group.buttonClicked.connect(lambda dot: self.set_cover_colour(dot.key))
        dv.addWidget(self.cover_colours)
        buttons = QHBoxLayout()
        buttons.addStretch()
        choose = QPushButton("Choose Cover…")
        choose.clicked.connect(self.choose_cover)
        self.remove_cover_button = QPushButton("Remove")
        self.remove_cover_button.clicked.connect(self.remove_cover)
        buttons.addWidget(choose)
        buttons.addWidget(self.remove_cover_button)
        buttons.addStretch()
        dv.addLayout(buttons)
        self.cover_info = _label("", "meta", wrap=True)
        self.cover_info.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        dv.addWidget(self.cover_info)
        dv.addStretch()
        row.addWidget(desk)

        scroll = QScrollArea(objectName="plainScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget(objectName="publishContent")
        form = QVBoxLayout(content)
        form.setContentsMargins(32, 28, 32, 28)
        form.setSpacing(4)
        heading = QLabel("Book details")
        heading.setFont(theme.ui_font(delta=8, weight=QFont.Weight.Medium))
        form.addWidget(heading)
        form.addWidget(_label("What readers and stores show about the book", "meta"))
        form.addSpacing(18)

        self.title_edit = QLineEdit(placeholderText="The Harbour Keeper")
        self.subtitle_edit = QLineEdit(placeholderText="Optional")
        self.author_edit = QLineEdit(placeholderText="Mara Ellison")
        self.author_edit.setToolTip("Separate several authors with a semicolon")
        self.language_combo = QComboBox(editable=True)
        for name, code in LANGUAGES:
            self.language_combo.addItem(f"{name}, {code}")
        self.language_combo.setToolTip("Pick a language or type a code such as en-GB")
        self.language_combo.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.language_combo.setMinimumContentsLength(12)
        self.publisher_edit = QLineEdit(placeholderText="Optional")
        self.description_edit = QPlainTextEdit(objectName="field")
        self.description_edit.setPlaceholderText(
            "Optional. Readers and stores show this as the book's blurb."
        )
        self.description_edit.setFixedHeight(120)
        self.description_edit.setTabChangesFocus(True)

        def field(label: str, widget: QWidget, hint: str = "") -> QVBoxLayout:
            box = QVBoxLayout()
            box.setSpacing(5)
            name = _label(label, "fieldLabel")
            name.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
            box.addWidget(name)
            box.addWidget(widget)
            if hint:
                box.addWidget(_label(hint, "meta", wrap=True))
            box.addSpacing(12)
            return box

        form.addLayout(field("Title", self.title_edit))
        form.addLayout(
            field(
                "Subtitle",
                self.subtitle_edit,
                "Shown under the title. Pagatica doesn't add it to a cover picture.",
            )
        )
        form.addLayout(
            field("Authors", self.author_edit, "Separate several authors with a semicolon")
        )
        pair = QHBoxLayout()
        pair.setSpacing(14)
        pair.addLayout(field("Language", self.language_combo), 1)
        pair.addLayout(field("Publisher", self.publisher_edit), 1)
        form.addLayout(pair)
        form.addLayout(field("Description", self.description_edit))
        form.addStretch()
        holder = QHBoxLayout()
        wrap = QWidget()
        wrap.setLayout(form)
        wrap.setMaximumWidth(640)
        holder.addWidget(wrap, 1)
        holder.addStretch(0)
        content.setLayout(holder)
        scroll.setWidget(content)
        row.addWidget(scroll, 1)

        side = QFrame(objectName="sidePanel")
        side.setFixedWidth(300)
        sv = QVBoxLayout(side)
        sv.setContentsMargins(20, 28, 20, 20)
        sv.setSpacing(12)
        card = QFrame(objectName="card")
        cv = QVBoxLayout(card)
        cv.setContentsMargins(16, 16, 16, 16)
        cv.setSpacing(4)
        self.export_name = _label("", wrap=True)
        self.export_name.setFont(theme.ui_font(weight=QFont.Weight.Medium))
        cv.addWidget(self.export_name)
        reflow = _label("EPUB 3 · reflowable", "meta")
        reflow.setToolTip("Reading apps set the pages to fit the screen and the reader's settings.")
        cv.addWidget(reflow)
        cv.addSpacing(10)
        self.summary_lines = []
        for _ in range(5):
            line = _label("", "summary")
            line.setTextFormat(Qt.TextFormat.RichText)
            self.summary_lines.append(line)
            cv.addWidget(line)
        sv.addWidget(card)
        self.publish_button = QPushButton("Export EPUB…", objectName="primary")
        self.publish_button.setMinimumHeight(40)
        self.publish_button.clicked.connect(self.export)
        sv.addWidget(self.publish_button)
        self.export_note = _label(
            "Opens in Apple Books, Kobo, Google Play Books and most other readers.",
            "meta",
            wrap=True,
        )
        sv.addWidget(self.export_note)
        sv.addStretch()
        backup = _label(
            "Keep a copy of the project and the EPUB on another drive or in a cloud folder.",
            "backupNote",
            wrap=True,
        )
        sv.addWidget(backup)
        row.addWidget(side)

        self.title_edit.textEdited.connect(self.on_details_edited)
        self.subtitle_edit.textEdited.connect(self.on_details_edited)
        self.author_edit.textEdited.connect(self.on_details_edited)
        self.publisher_edit.textEdited.connect(self.on_details_edited)
        self.description_edit.textChanged.connect(self.on_details_edited)
        self.language_combo.currentTextChanged.connect(self.on_details_edited)
        return page

    # ---- Stages -------------------------------------------------------------------------------

    def set_stage(self, key: str):
        if key not in dict(STAGES):
            return
        self.stage = key
        self.settings.stage = key
        self.stages.set_current(key)
        self.stage_actions[key].setChecked(True)
        pages = {
            "write": self.write_page,
            "design": self.design_page,
            "check": self.check_page,
            "publish": self.publish_page,
        }
        self.stage_stack.setCurrentWidget(pages[key])
        self.export_button.setVisible(key != "publish")
        self.page.pictures_move = key == "write"
        if key == "write":
            self.write_slot_layout.addWidget(self.reader)
            self.reader.setVisible(self.preview_action.isChecked())
            self.write_slot.setVisible(self.preview_action.isChecked())
        elif key == "design":
            self.design_slot_layout.addWidget(self.reader)
            self.reader.setVisible(True)
            self.refresh_design()
        elif key == "check":
            if not self._check_fresh():
                self.run_check()
        elif key == "publish":
            self.refresh_publish()
        self.refresh_format_actions()
        self.refresh_preview()
        self.focus_stage()

    def focus_stage(self):
        """Where typing goes in each stage: the editor in Write, else the stage's own button.
        Without this the first control in the window, the version button, takes the focus."""
        if self.stage == "write" and self.current_id:
            self.editor.setFocus()
        else:
            self.stages.buttons[self.stage].setFocus()

    def _check_fresh(self) -> bool:
        return self._check is not None and self._check[2] == self._rev

    def set_appearance(self, key: str):
        """Light, dark or follow the system, chosen in View > Appearance and remembered."""
        theme.set_appearance(key)
        self.settings.appearance = theme.appearance()
        self.appearance_actions[theme.appearance()].setChecked(True)
        self.apply_theme()
        for widget in QApplication.topLevelWidgets():
            if widget.isWindow() and widget.isVisible():
                theme.set_windows_title_bar(widget)

    def apply_theme(self):
        """Our own light and dark colours, chosen in View > Appearance or by the system."""
        theme.install(QApplication.instance())
        c = theme.colors()
        ink_soft = theme.css(theme.mix(c.hair, c.ink, 0.28))
        button_hover = theme.css(theme.mix(c.button, c.bg, 0.15))
        scroll = theme.css(theme.qc(c.ink, 0.18))
        scroll_hover = theme.css(theme.qc(c.ink, 0.32))
        tool_hover = theme.css(theme.qc(c.ink, 0.06))
        tool_down = theme.css(theme.qc(c.ink, 0.11))
        warn_edge = theme.css(theme.mix(c.warn_bg, c.warn, 0.45))
        error_edge = theme.css(theme.mix(c.error_bg, c.error, 0.45))
        self.setStyleSheet(f"""
            QMainWindow, #central, #stages, #writePage, #designPage, #checkPage, #publishPage,
            #designContent, #checkContent, #publishContent, #editorHolder, #emptyPage {{
                background: {c.bg}; color: {c.ink}; }}
            QLabel {{ color: {c.ink}; background: transparent; }}
            #meta, #secondary, #fieldLabel {{ color: {c.muted}; }}
            #fieldLabel {{ font-weight: 500; }}
            #summary {{ color: {c.ink2}; }}
            #topBar {{ background: {c.bar}; border-bottom: 1px solid {c.hair}; }}
            #stageSwitch, #pill {{ background: {c.seg}; border-radius: 10px; }}
            #stageSwitch QPushButton, #pill QPushButton {{
                border: none; border-radius: 7px; padding: 6px 18px; color: {c.muted};
                background: transparent; font-weight: 500; }}
            #pill QPushButton {{ padding: 4px 12px; font-weight: 400; }}
            #stageSwitch QPushButton:hover, #pill QPushButton:hover {{ color: {c.ink}; }}
            #stageSwitch QPushButton:checked, #pill QPushButton:checked {{
                background: {c.seg_on}; color: {c.ink}; }}
            #stageSwitch QPushButton:focus, #pill QPushButton:focus {{
                outline: none; }}
            QPushButton {{ background: {c.card}; color: {c.ink}; border: 1px solid {c.hair};
                border-radius: 8px; padding: 6px 14px; }}
            QPushButton:hover {{ border-color: {ink_soft}; }}
            QPushButton:focus {{ border-color: {c.accent}; outline: none; }}
            QPushButton:disabled {{ color: {c.muted}; }}
            QPushButton#primary {{ background: {c.button}; color: {c.button_text}; border: none;
                padding: 7px 18px; font-weight: 500; }}
            QPushButton#primary:hover {{ background: {button_hover}; }}
            QPushButton#primary:focus {{ border: 2px solid {c.accent}; }}
            QLineEdit, QPlainTextEdit#field, QComboBox {{
                background: {c.card}; color: {c.ink}; border: 1px solid {c.hair};
                border-radius: 8px; padding: 6px 10px; }}
            QLineEdit:focus, QPlainTextEdit#field:focus, QComboBox:focus {{
                border-color: {c.accent}; }}
            QComboBox::drop-down {{ border: none; width: 22px; }}
            QComboBox QAbstractItemView {{ background: {c.card}; color: {c.ink};
                border: 1px solid {c.hair}; selection-background-color: {c.seg}; }}
            #quietCombo {{ border: none; background: transparent; color: {c.muted};
                padding: 2px 6px; }}
            #quietCombo:hover {{ color: {c.ink}; }}
            #strip {{ background: {c.strip}; border-bottom: 1px solid {c.hair}; }}
            #vrule {{ background: {c.hair}; }}
            #chapterStrip {{ background: transparent; border: none; }}
            #pictureBar, #footnoteBar {{ background: {c.bar}; border-top: 1px solid {c.hair}; }}
            #pictureBar QPushButton#small, #footnoteBar QPushButton#small {{ padding: 4px 9px; }}
            #fieldLabel[missing="true"] {{ color: {c.error}; }}
            #warning {{ background: transparent; border: 1px solid transparent; color: {c.error};
                padding: 2px 6px; }}
            #warning:hover {{ background: {tool_hover}; }}
            #warning:focus {{ border-color: {c.accent}; }}
            #tile::menu-indicator {{ image: none; width: 0; }}
            #findBar {{ background: {c.bar}; border-bottom: 1px solid {c.hair}; }}
            #findBar QPushButton#small {{ padding: 5px 10px; }}
            #findBar QCheckBox {{ color: {c.ink2}; }}
            #tile {{ border: none; background: transparent; padding: 14px 0 10px 0; }}
            #editorCard {{ background: {c.card}; border: 1px solid {c.hair}; border-radius: 12px; }}
            #formatRow {{ background: transparent; border-bottom: 1px solid {c.hair}; }}
            #chapterTitle, #editor {{ background: {c.card}; color: {c.ink}; border: none;
                padding: 0; }}
            #editorFooter {{ background: transparent; border-top: 1px solid {c.hair}; }}
            #formatBar {{ background: transparent; border: none; spacing: 2px; }}
            #formatBar QToolButton {{ border: 1px solid transparent; border-radius: 6px;
                padding: 4px; color: {c.ink}; }}
            #formatBar QToolButton:hover {{ background: {tool_hover}; }}
            #formatBar QToolButton:pressed, #formatBar QToolButton:checked {{
                background: {tool_down}; }}
            #formatBar QToolButton:disabled {{ background: transparent; color: {c.muted}; }}
            #formatBar #qt_toolbar_ext_button {{ padding: 0; min-width: {FormatBar.MORE - 2}px; }}
            #formatBar::separator {{ background: {c.hair}; width: 1px; margin: 4px 6px; }}
            #symbolPanel {{ background: {c.card}; border: 1px solid {c.hair}; }}
            #symbolList {{ background: transparent; }}
            #symbolPanel QToolButton {{ border: 1px solid transparent; border-radius: 6px;
                background: transparent; color: {c.ink}; }}
            #symbolPanel QToolButton:focus {{ background: {c.seg}; border-color: {c.accent}; }}
            #headingButton {{ padding: 4px 8px; background: {c.seg}; }}
            #headingButton::menu-indicator {{ image: none; width: 0; }}
            #desk {{ background: qradialgradient(cx:0.5, cy:0.42, radius:0.85, fx:0.5, fy:0.4,
                stop:0 {c.desk_top}, stop:1 {c.desk_bottom}); }}
            #coverDesk {{ background: qradialgradient(cx:0.5, cy:0.3, radius:0.9, fx:0.5, fy:0.25,
                stop:0 {c.desk_top}, stop:1 {c.desk_bottom}); border-right: 1px solid {c.hair}; }}
            #page {{ background: {c.paper}; color: {c.paper_ink}; border: none; }}
            #writeSplitter::handle {{ background: {c.hair}; }}
            #designSlot {{ border-left: 1px solid {c.hair}; }}
            #sidePanel {{ background: {c.bar}; border-left: 1px solid {c.hair};
                border-right: 1px solid {c.hair}; }}
            #card {{ background: {c.card}; border: 1px solid {c.hair}; border-radius: 12px; }}
            #issue {{ background: {c.warn_bg}; border: 1px solid {warn_edge};
                border-radius: 10px; }}
            #issueError {{ background: {c.error_bg}; border: 1px solid {error_edge};
                border-radius: 10px; }}
            #okRow {{ border-top: 1px solid {c.hair}; }}
            #okMark {{ color: {c.ok}; font-weight: 600; }}
            #backupNote {{ color: {c.ink2}; background: {c.card}; border-left: 2px solid {c.accent};
                padding: 10px 12px; }}
            QScrollArea#plainScroll {{ background: transparent; border: none; }}
            QSlider::groove:horizontal {{ height: 3px; background: {c.line}; border-radius: 1px; }}
            QSlider::sub-page:horizontal {{ background: {c.accent}; border-radius: 1px; }}
            QSlider::handle:horizontal {{ background: {c.card}; border: 1px solid {ink_soft};
                width: 14px; height: 14px; margin: -6px 0; border-radius: 7px; }}
            QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
            QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
            QScrollBar::handle {{ background: {scroll}; border-radius: 3px; }}
            QScrollBar::handle:hover {{ background: {scroll_hover}; }}
            QScrollBar::handle:vertical {{ min-height: 32px; }}
            QScrollBar::handle:horizontal {{ min-width: 32px; }}
            QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
            QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
            QToolTip {{ background: {c.card}; color: {c.ink}; border: 1px solid {c.hair};
                padding: 4px 6px; }}
            QMenu {{ background: {c.card}; color: {c.ink}; border: 1px solid {c.hair};
                padding: 4px; }}
            QMenu::item {{ padding: 5px 22px 5px 22px; border-radius: 5px; }}
            QMenu::item:selected {{ background: {c.seg}; }}
            QMenu::item:disabled {{ color: {c.muted}; }}
            QMenu::separator {{ height: 1px; background: {c.hair}; margin: 4px 6px; }}
            #versionButton {{ border: 1px solid transparent; border-radius: 5px;
                padding: 1px 5px; color: {c.muted}; background: transparent; }}
            #versionButton:hover {{ background: {tool_hover}; }}
            #versionButton:focus {{ border-color: {c.accent}; }}
            #versionButton[newer="true"] {{ color: {c.accent_ink}; }}
            QStatusBar {{ background: {c.bar}; color: {c.ink}; border-top: 1px solid {c.hair}; }}
        """)
        for action in (
            *[act for act in self.format_actions if act.data()],
            self.add_action,
            self.section_action,
            self.import_action,
            self.check_action,
            self.preview_action,
            self.export_action,
        ):
            action.setIcon(theme.icon(action.data(), c.ink2))
        self.heading_button.setIcon(theme.icon("heading", c.ink2, size=16))
        self.format_bar.more.setIcon(theme.icon("chevrons-right", c.ink2, size=16))
        self.add_tile.setIcon(self.add_action.icon())
        self.import_tile.setIcon(self.import_action.icon())
        self.page_tile.setIcon(theme.icon("book-open", c.ink2))
        self.finder.changed()
        self.highlighter.rehighlight()
        for w in (self.strip_cover, self.big_cover, self.reader.frame):
            w.update()
        self.chapter_list.viewport().update()
        for card in (*self.style_cards.values(), *self.font_cards.values()):
            card.update()
        self.length_bar.update()
        if self._check is not None:
            self.show_check_result()
        self.refresh_preview()

    # ---- Book state -------------------------------------------------------------------------

    def set_dirty(self, dirty: bool = True):
        if dirty and self._opening:
            return  # Loading a book is not an edit
        if dirty:
            self._rev += 1
            if not self.recovery_timer.isActive():
                self.recovery_timer.start()
        else:
            self.recovery_timer.stop()
            self.recovery.clear()
            self.recovery.opened(self.project_path)
        self.setWindowModified(dirty)
        self.refresh_saved()

    def refresh_saved(self):
        if not hasattr(self, "saved_label"):
            return
        if self.isWindowModified():
            text = "Not saved yet" if self.project_path is None else "Edited"
        else:
            text = "Saved" if self.project_path else ""
        self.saved_label.setText(text)
        self.saved_label.setToolTip("")

    def write_recovery(self):
        if self.isWindowModified() and self.recovery.write(self.book, self.project_path):
            self.saved_label.setToolTip(
                f"Recovery copy kept at {QTime.currentTime().toString('HH:mm')}. "
                "Pagatica offers it if it closes before you save."
            )

    def offer_recovery(self):
        """After a crash: offers the newest changes that were never saved."""
        for found in self.recovery.find():
            box = QMessageBox(self)
            box.setIcon(QMessageBox.Icon.Question)
            box.setWindowTitle("Recover Changes")
            when = found.saved_at.strftime("%d %B, %H:%M").lstrip("0")
            box.setText(f"Recover unsaved changes to “{found.book.display_title()}”?")
            more = f"Pagatica closed before they were saved. They are from {when}."
            if found.project_changed:
                more += " The project file has changed since, so they open as a new book."
            elif found.project:
                more += " Your project file stays as it is until you save."
            box.setInformativeText(more)
            yes = box.addButton("Recover", QMessageBox.ButtonRole.AcceptRole)
            no = box.addButton("Don't Recover", QMessageBox.ButtonRole.DestructiveRole)
            box.addButton("Ask Me Later", QMessageBox.ButtonRole.RejectRole)
            box.setDefaultButton(yes)
            box.exec()
            if box.clickedButton() is no:
                self.recovery.discard(found)
                continue
            if box.clickedButton() is yes and self.maybe_save():
                self.recover(found)
                return
            found.lock.unlock()

    def recover(self, found):
        log.info("Recovered unsaved changes from %s", found.path.name)
        self.load_book(found.book, None if found.project_changed else found.project)
        self.set_dirty()
        if self.recovery.write(self.book, self.project_path):  # Now this window's own copy
            found.path.unlink(missing_ok=True)
        found.lock.unlock()

    def say(self, message: str, undo: bool = False):
        """A short note at the bottom of the window, with an Undo button for the last change."""
        self.statusBar().show()
        self.statusBar().showMessage(message)
        self.note_undo.setVisible(undo)
        if hasattr(self, "_reveal_button"):  # From an export's note
            self._reveal_button.hide()
        self.note_timer.start()

    def end_note(self):
        self.note_timer.stop()
        self.statusBar().clearMessage()
        self.statusBar().hide()

    def end_undo_note(self, *_):
        """Another change or an undo came after the note, so its Undo button no longer fits it."""
        if not self.note_undo.isHidden():
            self.note_undo.hide()
            self.end_note()

    def update_title(self):
        self.setWindowTitle(f"{self.book.display_title()}[*]")
        self.setWindowFilePath(str(self.project_path) if self.project_path else "")

    def load_book(self, book: Book, path: Path | None):
        self._opening = True
        self._rev += 1  # A different book: any check is out of date
        self._clear_report()
        self._loading = True
        self.book, self.project_path = book, path
        self.profile = None
        self.undo_stack.clear()
        self.title_edit.setText(book.title)
        self.subtitle_edit.setText(book.subtitle)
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
        self._opening = False
        self.set_dirty(False)
        filled = matter.follow_details(book)
        if filled:
            self._pages_changed(filled)
            self.set_dirty()
            self.say("The title page was blank. Pagatica filled it in from the book details.")
        self.spell.refresh()
        if self.stage == "check":
            self.run_check()

    def chapter(self, chapter_id: str | None) -> Chapter | None:
        return next((c for c in self.book.chapters if c.id == chapter_id), None)

    def apply_chapters(self, chapters, select_id: str | None):
        """Shows this chapter list (used by undo, redo, and every add, remove and move)."""
        self.book.chapters = list(chapters)
        lst = self.chapter_list
        lst.blockSignals(True)
        lst.clear()
        for ch in self.book.chapters:
            item = QListWidgetItem(_name(ch))
            item.setData(CHAPTER_ID, ch.id)
            item.setData(CHAPTER_WORDS, ch.word_count())
            item.setData(CHAPTER_EXCERPT, self._excerpt(ch))
            item.setToolTip(f"{_name(ch)} · {ch.word_count():,} words")
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsDragEnabled)
            lst.addItem(item)
        lst.blockSignals(False)
        self.refresh_cards()
        lst.setMaximumWidth(max(1, lst.count()) * (ChapterCardDelegate.CARD.width() + 12) + 6)
        if select_id and self.chapter(select_id):
            self.select_chapter(select_id)
        elif self.book.chapters:
            self.select_chapter(self.book.chapters[0].id)
        else:
            self.show_empty()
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
        self.chapter_title.setPlaceholderText(f"{self._noun(ch)} title")
        if self.editor.toPlainText() != ch.text or self.editor.property("chapter") != ch.id:
            self.editor.setPlainText(ch.text)
            self.editor.setProperty("chapter", ch.id)
        automatic = matter.is_automatic(ch)
        self.editor.set_automatic(automatic)
        if matter.is_section(ch):
            self.editor.setPlaceholderText(
                "A section needs no text. Anything you write here goes under its title. "
                "The chapters after it, up to the next section, are in it."
            )
        self.format_combo.setCurrentIndex(0 if ch.format == MARKDOWN else 1)
        self.format_combo.setVisible(not automatic)
        self.highlighter.enabled = ch.format == MARKDOWN
        self.highlighter.rehighlight()
        self._loading = False
        self.finder.changed()
        self.refresh_format_actions()
        self.write_body.setCurrentWidget(self.editor_page)
        self.refresh_counts()
        self.refresh_preview()
        self.update_actions()

    def show_details(self):
        self.set_stage("publish")
        self.title_edit.setFocus()

    def show_empty(self):
        self.current_id = None
        self.write_body.setCurrentWidget(self.empty_page)
        self.refresh_counts()
        self.refresh_preview()
        self.update_actions()

    def update_actions(self):
        has = self.current_id is not None
        idx = self.current_index()
        self.remove_action.setEnabled(has)
        ch = self.chapter(self.current_id)
        self.remove_action.setText(f"Remove {self._noun(ch) if ch else 'Chapter'}")
        self.up_action.setText(f"Move {self._noun(ch) if ch else 'Chapter'} Up")
        self.down_action.setText(f"Move {self._noun(ch) if ch else 'Chapter'} Down")
        self.refresh_format_actions()
        self.up_action.setEnabled(matter.stepped(self.book.chapters, idx, -1) is not None)
        self.down_action.setEnabled(matter.stepped(self.book.chapters, idx, 1) is not None)
        self.section_here_action.setEnabled(bool(ch) and not ch.kind)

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
            item.setText(_name(ch))
        self.set_dirty()
        self.words_timer.start()
        self.preview_timer.start()

    def on_text_changed(self):
        if self._loading:
            return
        ch = self.chapter(self.current_id)
        if not ch:
            return
        text = self.editor.toPlainText()
        if text == ch.text:
            return  # Qt also signals when only the highlighting changed
        ch.text = text
        self.finder.changed()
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

    # ---- Finding and spelling ---------------------------------------------------------------

    def find_step(self, way: int):
        if self.finder.is_open():
            self.finder.step(way)
        else:
            self.finder.open()

    def toggle_spelling(self, on: bool):
        self.settings.check_spelling = on
        self.spell.refresh()

    def refresh_spelling_label(self):
        names = self.spell.names
        text = ""
        if self.settings.check_spelling and not names:
            text = "No spelling dictionary for this language"
        self.spelling_label.setText(text)

    # ---- Formatting -------------------------------------------------------------------------

    def on_column_changed(self, side: int):
        self.title_row.setContentsMargins(side + 4, 22, side, 0)

    def refresh_format_actions(self):
        """Formatting writes Markdown, so it is only on for a Markdown chapter that is open."""
        ch = self.chapter(self.current_id)
        markdown = self._markdown_chapter() is not None
        on = markdown and self.stage == "write"
        for act in self.format_actions:
            act.setEnabled(on)
        self.heading_button.setEnabled(on)
        # A symbol is an ordinary character, so plain text chapters can have it too
        self.symbol_action.setEnabled(self._takes_symbols() and self.stage == "write")
        self.editor.takes_pictures = markdown
        self.refresh_picture_bar()
        self.refresh_footnote_bar()
        automatic = bool(ch) and matter.is_automatic(ch)
        why = "Pagatica fills in this page" if automatic else "Formatting is for Markdown chapters"
        self.format_bar.setToolTip("" if on else why)
        self.refresh_heading_button()

    def refresh_heading_button(self):
        level = formatting.heading_level(self.editor.textCursor().block().text())
        level = min(level, len(self.heading_actions) - 1)
        for i, act in enumerate(self.heading_actions):
            act.setChecked(i == level)
        self.heading_button.setText(self.heading_actions[level].text())
        side = formatting.alignment(*self._selection()) if self._markdown_chapter() else ""
        for key, act in self.align_actions.items():
            act.setChecked(key == side)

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

    def _takes_symbols(self) -> bool:
        ch = self.chapter(self.current_id)
        return ch is not None and not matter.is_automatic(ch)

    def show_symbols(self):
        """Opens the symbols under their button, or under » when the button is hidden there."""
        if not self._takes_symbols():
            return
        if self.symbol_panel is None:
            self.symbol_panel = SymbolPanel(self)
            self.symbol_panel.chosen.connect(self.insert_symbol)
        button = self.format_bar.widgetForAction(self.symbol_action)
        self.symbol_panel.open_under(button if button.isVisible() else self.format_bar.more)

    def insert_symbol(self, symbol: str):
        """Puts the symbol at the cursor, in place of any selected text."""
        if self._takes_symbols():
            self.editor.textCursor().insertText(symbol)
            self.editor.ensureCursorVisible()
        self.editor.setFocus()

    def edit_footnote(self):
        """Adds a footnote, or opens the one at the cursor to change or remove it."""
        if not self._markdown_chapter():
            return
        text, start, end = self._selection()
        old = formatting.footnote_at(text, start, end)
        dialog = FootnoteDialog(old.note, old.uses, self) if old else FootnoteDialog(parent=self)
        if dialog.exec():
            note = dialog.note()
            if not old:
                self._apply_edit(text, formatting.insert_footnote(text, start, end, note))
            elif dialog.remove:
                self._apply_edit(text, formatting.remove_footnote(text, start, end, old.label))
            elif note != old.note:
                self._apply_edit(
                    text, formatting.update_footnote(text, start, end, old.label, note)
                )
        dialog.deleteLater()
        self.editor.setFocus()

    def remove_footnote(self):
        """Takes out the footnote at the cursor: the note and every number that leads to it."""
        if not self._markdown_chapter():
            return
        text, start, end = self._selection()
        old = formatting.footnote_at(text, start, end)
        if old:
            self._apply_edit(text, formatting.remove_footnote(text, start, end, old.label))

    def refresh_footnote_bar(self):
        if self._loading:
            return
        old = formatting.footnote_at(*self._selection()) if self._markdown_chapter() else None
        was_hidden = self.footnote_bar.isHidden()
        if old:
            self.footnote_bar.show_footnote(old)
        self.footnote_bar.setVisible(old is not None)
        if old and was_hidden:  # The bar takes room from the editor and could cover the line
            QTimer.singleShot(0, self.editor.ensureCursorVisible)

    def fill_footnote_menu(self, menu: QMenu, cursor):
        """Puts Edit and Remove at the top of the right-click menu of a footnote."""
        if not self._markdown_chapter():
            return
        text = self.editor.toPlainText()
        at = cursor.position()
        pos = _py_index(text, at)
        if not formatting.footnote_at(text, pos, pos):
            return
        first = menu.actions()[0] if menu.actions() else None
        for name, run in (
            ("Edit Footnote…", self.edit_footnote),
            ("Remove Footnote", self.remove_footnote),
        ):
            act = QAction(name, menu)
            act.triggered.connect(lambda _c=False, fn=run: (self._put_cursor(at), fn()))
            menu.insertAction(first, act)
        menu.insertSeparator(first)

    def _apply_edit(self, old: str, edit: formatting.Edit, focus: bool = True, join: bool = False):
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
        if join:
            cur.joinPreviousEditBlock()
        else:
            cur.beginEditBlock()
        if old != new:
            cur.setPosition(_qt_pos(old, lead))
            cur.setPosition(_qt_pos(old, len(old) - trail), cur.MoveMode.KeepAnchor)
            cur.insertText(new[lead : len(new) - trail])
        cur.setPosition(_qt_pos(new, edit.start))
        cur.setPosition(_qt_pos(new, edit.end), cur.MoveMode.KeepAnchor)
        cur.endEditBlock()
        self.editor.setTextCursor(cur)
        if focus:
            self.editor.setFocus()
        self.refresh_heading_button()
        self.refresh_picture_bar()
        self.refresh_footnote_bar()

    # ---- Pictures ---------------------------------------------------------------------------

    def _markdown_chapter(self) -> Chapter | None:
        ch = self.chapter(self.current_id)
        text = ch and ch.format == MARKDOWN and not matter.is_automatic(ch)
        return ch if text else None

    def _choose_pictures(self, title: str, many: bool) -> list[Path]:
        ch = self._markdown_chapter()
        folder = self.picture_folder
        if not folder and ch and ch.base_dir and ch.base_dir.is_dir():
            folder = str(ch.base_dir)
        pick = QFileDialog.getOpenFileNames if many else QFileDialog.getOpenFileName
        names, _ = pick(self, title, folder or self.start_folder(), PICTURE_FILTER)
        paths = [Path(n) for n in (names if many else [names]) if n]
        if paths:
            self.picture_folder = str(paths[0].parent)
        return self._readable(paths)

    def _readable(self, paths: list[Path]) -> list[Path]:
        """Leaves out files that aren't pictures the book can use, and says which."""
        good = [
            p
            for p in paths
            if p.suffix.lower() in pictures.IMAGE_TYPES and QImageReader(str(p)).canRead()
        ]
        bad = [p.name for p in paths if p not in good]
        if bad:
            log.warning("Pictures that can't be read: %d", len(bad))
            QMessageBox.warning(
                self, "Picture", "Can't read these as pictures:\n\n" + "\n".join(bad[:12])
            )
        return good

    def insert_picture(self):
        if self._markdown_chapter():
            self.place_pictures(self._choose_pictures("Insert Picture", many=True))

    def add_pictures(self, paths: list):
        self.place_pictures(self._readable(paths))

    def place_pictures(self, paths: list[Path]):
        """Puts pictures at the cursor, centred, and opens the picture bar on the last one."""
        ch = self._markdown_chapter()
        if not ch or not paths:
            return
        pics = [
            pictures.Picture(pictures.source_for(p, ch.base_dir), position=pictures.CENTER)
            for p in paths
        ]
        text, start, _end = self._selection()
        self._apply_edit(text, pictures.insert(text, start, pics))
        log.info("Inserted %d picture(s)", len(pics))
        self._picture_edit = None
        self._show_picture_in_preview()

    def paste_image(self, image: QImage):
        """Saves a copied picture as a file next to the chapter, then places it."""
        ch = self._markdown_chapter()
        if not ch:
            return
        if ch.base_dir is None:
            box = QMessageBox(self)
            box.setWindowTitle("Paste Picture")
            box.setText("Save the book before you paste a picture.")
            box.setInformativeText("Pagatica keeps pasted pictures in a folder beside the book.")
            save = box.addButton("Save…", QMessageBox.ButtonRole.AcceptRole)
            box.addButton(QMessageBox.StandardButton.Cancel)
            box.exec()
            if box.clickedButton() is not save or not self.save() or ch.base_dir is None:
                return
        folder = ch.base_dir / "pictures"
        n = 1
        while (path := folder / f"pasted-{n}.png").exists():
            n += 1
        try:
            folder.mkdir(parents=True, exist_ok=True)
            saved = image.save(str(path), "PNG")
        except OSError:
            saved = False
        if not saved:
            log.warning("Pasted picture not saved to %s", path)
            QMessageBox.warning(self, "Paste Picture", f"Can't save the picture in {folder}.")
            return
        log.info("Saved a pasted picture to %s", path)
        self.place_pictures([path])

    def _picture_here(self) -> tuple[str, int, pictures.Picture | None]:
        text = self.editor.toPlainText()
        pos = _py_index(text, self.editor.textCursor().position())
        return text, pos, pictures.picture_at(text, pos) if self._markdown_chapter() else None

    def refresh_picture_bar(self):
        if self._loading:
            return
        text, pos, pic = self._picture_here()
        was_hidden = self.picture_bar.isHidden()
        self.picture_bar.setVisible(pic is not None)
        self.page.selected_line = self.editor.textCursor().blockNumber() if pic else None
        self.page.viewport().update()
        if pic is None:
            return
        path = pictures.path_for(pic.src, self._markdown_chapter().base_dir)
        self.picture_bar.show_picture(
            pic,
            path.name if path else pic.src[:80],
            path is None or not path.is_file(),
            pictures.can_move(text, pos, -1),
            pictures.can_move(text, pos, 1),
        )
        if was_hidden:  # The bar takes room from the editor and could cover the line
            QTimer.singleShot(0, self.editor.ensureCursorVisible)

    def on_picture_changed(self, field: str, value):
        text, pos, pic = self._picture_here()
        if pic is None:
            return
        new = replace(pic, **{field: value})
        if field == "width" and not new.position:
            new = replace(new, position=pictures.CENTER)
        # Dragging the slider or typing a caption is one undo step, not one for each move.
        doc = self.editor.document()
        join = field != "position" and self._picture_edit == (field, doc.revision())
        self._apply_edit(text, pictures.update(text, pos, new), focus=False, join=join)
        self._picture_edit = (field, doc.revision())

    def move_picture(self, step: int):
        text, pos, pic = self._picture_here()
        if pic:
            self._apply_edit(text, pictures.move(text, pos, step), focus=False)
            self._show_picture_in_preview()

    def replace_picture(self):
        ch = self._markdown_chapter()
        if not ch or not self._picture_here()[2]:
            return
        paths = self._choose_pictures("Choose Picture", many=False)
        if paths:
            self.on_picture_changed("src", pictures.source_for(paths[0], ch.base_dir))

    def remove_picture(self):
        text, pos, pic = self._picture_here()
        if pic:
            self._apply_edit(text, pictures.remove(text, pos))

    def _show_picture_in_preview(self):
        self.refresh_preview()
        self.page.scrollToAnchor(f"picture-{self.editor.textCursor().blockNumber()}")

    def on_preview_link(self, url: QUrl):
        """A click on a picture in the preview selects it in the text, with its controls. A click
        in the Contents page opens that chapter. A footnote's number leads to the note and back."""
        if url.hasFragment() and not url.scheme() and not url.path():
            self.page.scrollToAnchor(url.fragment())
            return
        if url.scheme() == "chapter":
            self.select_chapter(url.path())
            return
        if url.scheme() != "picture" or self.stage != "write" or not self.current_id:
            return
        self.select_picture(int(url.path()))

    def select_picture(self, line: int):
        block = self.editor.document().findBlockByNumber(line)
        if block.isValid():
            self._put_cursor(block.position())

    def on_picture_dragged(self, line: int, target: int | None, after: bool, side: str):
        if self._markdown_chapter():
            text = self.editor.toPlainText()
            self._apply_edit(text, pictures.place(text, line, target, after, side))
            self.refresh_preview()

    def on_picture_resized(self, line: int, percent: int):
        self.select_picture(line)
        text, pos, pic = self._picture_here()
        if pic is None:
            return
        side = pic.position or pictures.CENTER
        if side == pictures.FULL and percent < pictures.MAX_WIDTH:
            side = pictures.CENTER
        self._apply_edit(
            text, pictures.update(text, pos, replace(pic, position=side, width=percent))
        )
        self.refresh_preview()

    def _put_cursor(self, qt_pos: int):
        cur = self.editor.textCursor()
        cur.setPosition(qt_pos)
        self.editor.setTextCursor(cur)
        self.editor.centerCursor()
        self.editor.setFocus()

    def _missing_pictures(self, ch: Chapter) -> list[tuple[int, str]]:
        return pictures.missing(ch.text, ch.base_dir) if ch.format == MARKDOWN else []

    def refresh_missing_pictures(self):
        """Marks each chapter card, and the editor's footer, while a picture's file is missing."""
        for row, ch in enumerate(self.book.chapters):
            item = self.chapter_list.item(row)
            if not item:
                continue
            gone = self._missing_pictures(ch)
            tip = f"{_name(ch)} · {ch.word_count():,} words"
            if gone:
                tip += "\nPictures not found: " + ", ".join(name for _pos, name in gone[:6])
            item.setData(CHAPTER_MISSING, len(gone))
            item.setToolTip(tip)
            if ch.id == self.current_id:
                n = len(gone)
                self.picture_warning.setText(
                    f"Picture not found: {gone[0][1]}" if n == 1 else f"{n} pictures not found"
                )
                self.picture_warning.setToolTip(
                    "Readers won't see this. Select to go to it.\n"
                    + "\n".join(name for _pos, name in gone[:12])
                )
                self.picture_warning.setVisible(n > 0)

    def go_to_missing_picture(self):
        ch = self.chapter(self.current_id)
        gone = self._missing_pictures(ch) if ch else []
        if gone:
            self._put_cursor(_qt_pos(ch.text, gone[0][0]))

    def on_details_edited(self, *_):
        if self._loading:
            return
        b = self.book
        before = replace(b, chapters=[])
        b.title = self.title_edit.text()
        b.subtitle = self.subtitle_edit.text()
        b.author = self.author_edit.text()
        b.language = language_code(self.language_combo.currentText()) or "en"
        b.publisher = self.publisher_edit.text()
        b.description = self.description_edit.toPlainText()
        self._pages_changed(matter.follow_details(b, before))
        self.refresh_cover()
        self.update_title()
        self.set_dirty()
        self.preview_timer.start()
        self.spell.timer.start()

    def _pages_changed(self, pages: list[Chapter]):
        """Shows pages whose text Pagatica has just made again from the book's details."""
        if not pages:
            return
        if any(ch.id == self.current_id for ch in pages):
            self.open_chapter(self.current_id)
        self.refresh_cards()
        self.refresh_counts()

    def _excerpt(self, ch: Chapter) -> str:
        if matter.is_automatic(ch):
            return " · ".join(name for _i, name in matter.contents_entries(self.book))
        return excerpt_of(ch.text)

    def refresh_cards(self):
        """Every card's words, opening, number and section, after a change to more than one
        chapter."""
        n = 0
        inside = matter.inside_section(self.book.chapters)
        for row, ch in enumerate(self.book.chapters):
            item = self.chapter_list.item(row)
            n += not ch.kind
            if item:
                item.setData(CHAPTER_WORDS, ch.word_count())
                item.setData(CHAPTER_EXCERPT, self._excerpt(ch))
                number = "Section" if matter.is_section(ch) else "" if ch.kind else str(n)
                item.setData(CHAPTER_NUMBER, number)
                more = inside[row + 1 : row + 2] == [True]
                if matter.is_section(ch):
                    group = GROUP_START if more else GROUP_ALONE
                else:
                    group = "" if not inside[row] else GROUP_INSIDE if more else GROUP_END
                item.setData(CHAPTER_GROUP, group)

    def refresh_counts(self):
        chapters = self.book.chapters
        total = self.book.word_count()
        idx = self.current_index()
        ch = self.chapter(self.current_id)
        if ch:
            words = count_words(ch.text)
            item = self.chapter_list.currentItem()
            if item:
                item.setData(CHAPTER_WORDS, words)
                item.setData(CHAPTER_EXCERPT, self._excerpt(ch))
            before = sum(c.word_count() for c in chapters[:idx])
            start = round(100 * before / total) if total else 0
            self.chapter_heading.setText(f"{self._place_name(idx)} · {_name(ch)}")
            self.chapter_meta.setText(
                f"{words:,} word{'s' if words != 1 else ''} · {reading_time(words)}"
                f" · starts at {start}%"
                if not matter.is_automatic(ch)
                else "Follows your chapter titles"
            )
            if matter.is_section(ch):
                held = chapters[idx + 1 : matter.section_end(chapters, idx)]
                n = sum(not c.kind for c in held)
                words += sum(c.word_count() for c in held)
                self.chapter_meta.setText(
                    f"{n} chapter{'s' if n != 1 else ''} · "
                    f"{words:,} word{'s' if words != 1 else ''}"
                    if held
                    else "New chapters go in it"
                )
            for row, other in enumerate(chapters):
                if matter.is_automatic(other) and (card := self.chapter_list.item(row)):
                    card.setData(CHAPTER_EXCERPT, self._excerpt(other))
        else:
            n = self._chapter_count()
            self.chapter_heading.setText(self.book.display_title())
            self.chapter_meta.setText(f"{n} chapter{'s' if n != 1 else ''} · {total:,} words")
        self.refresh_missing_pictures()
        # With no chapters the strip shows only the cover and the title: the empty page below
        # says what to do and offers the same two actions.
        for part in (self.strip_rule, self.chapter_list, self.strip_tiles, self.chapter_meta):
            part.setVisible(bool(chapters))
        # As wide as its cards, so New chapter and Import follow the last card; it scrolls
        # when the window is too narrow for them all.
        card = self.card_delegate.sizeHint(None, None).width()
        self.chapter_list.setMaximumWidth(card * len(chapters) + 4)
        self.length_bar.set_chapters(
            [(c.id, c.title, c.word_count()) for c in chapters], self.current_id
        )
        self.length_caption.setText(
            f"{self._chapter_count()} chapters · {total:,} words · {reading_time(total)} to read."
            " Select a chapter to show it on the reader."
            if chapters
            else "Chapters appear here as you add them."
        )
        if self.stage == "publish":
            self.refresh_publish()

    def _chapter_count(self) -> int:
        return sum(not c.kind for c in self.book.chapters)

    def _place_name(self, idx: int) -> str:
        page = matter.page_of(self.book.chapters[idx])
        if page:
            return "Front matter" if page.front else "Back matter"
        if matter.is_section(self.book.chapters[idx]):
            flags = [matter.is_section(c) for c in self.book.chapters]
            return f"Section {sum(flags[: idx + 1])} of {sum(flags)}"
        n = sum(not c.kind for c in self.book.chapters[: idx + 1])
        return f"Chapter {n} of {self._chapter_count()}"

    def refresh_cover(self):
        b = self.book
        self.strip_cover.set_book(b)
        self.big_cover.set_book(b)
        self.remove_cover_button.setEnabled(b.cover is not None)
        self.cover_colours.setVisible(b.cover is None)
        look = plain_cover.colour(b)
        for dot in self.cover_colour_group.buttons():
            dot.setChecked(dot.look is look)
        if b.cover is None:
            self.cover_info.setText(
                f"Plain cover in {look.name}, made from the book details. To use your own, choose "
                "a JPEG or PNG, ideally 1600 × 2560 px."
            )
        elif not b.cover.is_file():
            self.cover_info.setText(f"{b.cover.name} can't be found. Choose the cover again.")
        else:
            size = image_size(b.cover)
            dims = f"{size[0]} × {size[1]} px" if size else "size unknown"
            self.cover_info.setText(f"{b.cover.name}, {dims}")
        if self.current_id is None:
            self.refresh_counts()
        if self.stage == "publish":
            self.refresh_publish()

    def preview_family(self) -> str:
        style = get_style(self.book.style)
        return theme.book_font_family(self.book.font) or (
            theme.serif_family() if style.family == "serif" else theme.sans_family()
        )

    def refresh_style_ui(self):
        style = get_style(self.book.style)
        self.style_actions[style.key].setChecked(True)
        for cover in (self.strip_cover, self.big_cover):
            cover.update()  # A plain cover uses the book's font
        font = get_font(self.book.font)
        key = font.key if font else DEFAULT_FONT
        self.font_actions[key].setChecked(True)
        family = theme.book_font_family(self.book.font) if font else None
        for k, card in self.style_cards.items():
            card.family = family or theme.serif_family()
            card.setChecked(k == style.key)
            card.update()
        for k, card in self.font_cards.items():
            card.setChecked(k == key)
        self.card_delegate.family = self.preview_family()
        self.chapter_list.viewport().update()
        self.refresh_profiles()
        for choice, step in layout_steps(style.key, self.book.layout).items():
            self.layout_controls[choice].set_current(step)
        for choice in ("align", "heading_align"):
            side = "Right" if is_rtl(self.book.language) else "Left"
            self.layout_controls[choice].buttons["left"].setText(side)
        self.reset_layout_button.setText(f"Reset to {style.name}")
        self.reset_layout_button.setEnabled(bool(self.book.layout))
        name = f"{style.name}, adjusted" if self.book.layout else style.name
        self.reader.caption.setText(f"{name} · {font.name if font else DEFAULT_NAME}")

    def refresh_design(self):
        self.refresh_style_ui()
        self.refresh_counts()

    def refresh_publish(self):
        b = self.book
        self.export_name.setText(f"{safe_filename(b.display_title())}.epub")
        n = len(b.chapters)
        count = self._chapter_count()
        pictures = count_pictures(b)
        font = get_font(b.font)
        style = get_style(b.style)
        c = theme.colors()
        if not n:
            status = f"<span style='color:{c.muted}'>Add a chapter to export.</span>"
        elif not self._check_fresh():
            status = f"<span style='color:{c.muted}'>Not checked since the last change</span>"
        else:
            issues = self._check[0]
            errors = sum(i.level == ERROR for i in issues)
            warnings = len(issues) - errors
            if errors:
                status = (
                    f"<span style='color:{c.error}'>✕</span> {errors} problem"
                    f"{'s' if errors != 1 else ''} to fix"
                )
            else:
                extra = f", {warnings} warning{'s' if warnings != 1 else ''}" if warnings else ""
                status = f"<span style='color:{c.ok}'>✓</span> Checked{extra}"
        lines = [
            f"{count} chapter{'s' if count != 1 else ''} · {b.word_count():,} words",
            f"{pictures} picture{'s' if pictures != 1 else ''} · "
            + ("cover" if b.cover else "plain cover"),
            f"{style.name} · " + (f"{font.name}, carried inside" if font else DEFAULT_NAME),
            status,
        ]
        if self._last_export:
            lines.append(f"<span style='color:{c.muted}'>{_html(self._last_export)}</span>")
        for label, text in zip(self.summary_lines, lines + [""] * 5, strict=False):
            label.setText(text)
            label.setVisible(bool(text))
        self.publish_button.setEnabled(n > 0)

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
        own = get_style(key).steps()
        self.book.layout = {k: v for k, v in self.book.layout.items() if own[k] != v}
        self.refresh_style_ui()
        self.set_dirty()
        self.refresh_preview()

    # ---- Design profiles ----------------------------------------------------------------------

    def refresh_profiles(self):
        design = Design.of(self.book)
        if self.profile not in self.profiles.profiles:
            self.profile = self.profiles.matching(design)
        names = self.profiles.names()
        combo = self.profile_combo
        if [combo.itemText(i) for i in range(combo.count())] != names:
            combo.clear()
            combo.addItems(names)
        combo.setPlaceholderText("Choose a profile" if names else "No profiles yet")
        combo.setEnabled(bool(names))
        combo.setCurrentIndex(names.index(self.profile) if self.profile else -1)
        changed = bool(self.profile) and self.profiles.profiles[self.profile] != design
        self.update_profile_button.setEnabled(changed)
        self.profile_more.setEnabled(bool(self.profile))

    def apply_profile(self, name: str):
        design = self.profiles.profiles.get(name)
        if not design:
            return
        self.profile = name
        if design != Design.of(self.book):
            log.info("Design profile applied: %s, %s", design.style, design.font or "default")
            design.apply(self.book)
            self.set_dirty()
        self.refresh_style_ui()
        self.refresh_preview()

    def _ask_profile_name(self, title: str, name: str = "") -> str:
        text, ok = QInputDialog.getText(self, title, "Profile name:", text=name)
        return clean_name(text) if ok else ""

    def _confirm(self, title: str, text: str, more: str, action: str) -> bool:
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(title)
        box.setText(text)
        box.setInformativeText(more)
        yes = box.addButton(action, QMessageBox.ButtonRole.AcceptRole)
        box.setDefaultButton(box.addButton(QMessageBox.StandardButton.Cancel))
        box.exec()
        return box.clickedButton() is yes

    def _change_profiles(self, change, *args) -> bool:
        try:
            change(*args)
        except OSError as exc:
            log.warning("Couldn't save the design profiles: %s", exc)
            why = exc.strerror or "the file can't be written"
            QMessageBox.warning(self, "Design Profiles", f"Can't save your profiles: {why}.")
            return False
        return True

    def save_profile_as(self):
        name = self._ask_profile_name("Save Design Profile")
        if not name:
            return
        old = self.profiles.find(name)
        if old and not self._confirm(
            "Save Design Profile",
            f"Replace the profile “{old}”?",
            "Books that already use it keep their design.",
            "Replace",
        ):
            return
        if self._change_profiles(self.profiles.save, name, Design.of(self.book)):
            self.profile = name
            self.refresh_profiles()
            self.say(f"Saved the profile “{name}”")

    def update_profile(self):
        name = self.profile
        if name and self._change_profiles(self.profiles.save, name, Design.of(self.book)):
            self.refresh_profiles()
            self.say(f"Updated the profile “{name}”")

    def rename_profile(self):
        old = self.profile
        name = self._ask_profile_name("Rename Design Profile", old) if old else ""
        if not name or name == old:
            return
        if self.profiles.find(name) not in (None, old):
            QMessageBox.warning(
                self, "Rename Design Profile", f"There is already a profile named “{name}”."
            )
            return
        if self._change_profiles(self.profiles.rename, old, name):
            self.profile = name
            self.refresh_profiles()

    def delete_profile(self):
        name = self.profile
        if name and self._confirm(
            "Delete Design Profile",
            f"Delete the profile “{name}”?",
            "Books that use it keep their design. You can't undo this.",
            "Delete",
        ):
            if self._change_profiles(self.profiles.delete, name):
                self.profile = None
                self.refresh_profiles()

    def set_layout_step(self, choice: str, step: str):
        """Keeps only what differs from the reading style, so the rest follows a new style."""
        layout = {k: v for k, v in self.book.layout.items() if k != choice}
        if step != get_style(self.book.style).steps()[choice]:
            layout[choice] = step
        self._set_layout(layout)

    def reset_layout(self):
        self._set_layout({})

    def _set_layout(self, layout: dict[str, str]):
        if layout == self.book.layout:
            return
        log.info("Layout: %s", ", ".join(f"{k} {v}" for k, v in layout.items()) or "as the style")
        self.book.layout = layout
        self.refresh_style_ui()
        self.set_dirty()
        self.refresh_preview()

    def preview_chapter(self) -> Chapter | None:
        return self.chapter(self.current_id) or (
            self.book.chapters[0] if self.book.chapters else None
        )

    def preview_chapter_from_bar(self, chapter_id: str):
        self.select_chapter(chapter_id)
        self.refresh_counts()

    def refresh_preview(self):
        if not hasattr(self, "reader") or self.reader.isHidden():
            return
        style = get_style(self.book.style)
        book_family = theme.book_font_family(self.book.font)
        family = self.preview_family()
        spacing = theme.line_spacing(book_family) if book_family else 1.2
        _paper, ink = theme.paper_colors()
        size = 15.0 * self.settings.preview_text_size / 100
        doc = self.page.document()
        layout, rtl = self.book.layout, is_rtl(self.book.language)
        self.reader.frame.set_margins(PREVIEW_MARGINS[layout_steps(style.key, layout)["margins"]])
        doc.setDefaultStyleSheet(
            preview_css(style.key, family, size, spacing, layout, rtl)
            + f"body, p.contents a {{ color: {ink.name()}; }}"
        )
        self._drawn_for = (self.page.text_width(), self.page.width())
        self._refitted = False
        ch = self.preview_chapter()
        if ch:
            inside = matter.inside_section(self.book.chapters)
            entries = [
                (f"chapter:{self.book.chapters[i].id}", name, inside[i])
                for i, name in matter.contents_entries(self.book)
            ]
            body = chapter_body(
                ch, preview=True, preview_width=self.page.text_width(), contents=entries
            ).html
            # Qt draws <hr> as a full-width rule, so the book's scene break takes its place.
            scene = layout_steps(style.key, layout)["scene"]
            mark = SCENE_TEXT.get(scene) or (
                f'<img src="scene:{scene}/{size * style.size_em:.1f}/{ink.name()[1:]}"/>'
            )
            body = body.replace("<hr/>", f'<p class="scene" align="center">{mark}</p>')
        else:
            b = self.book
            lines = "".join(
                f"<p class='first' align='center'>{_html(line)}</p>"
                for line in (b.subtitle.strip(), b.author)
                if line
            )
            body = f"<p>&nbsp;</p><p>&nbsp;</p><h1>{_html(b.display_title())}</h1>{lines}"
        scroll = self.page.verticalScrollBar().value()
        sides = {}
        if ch and ch.format == MARKDOWN:
            sides = {n: pic.position for n, pic in pictures.picture_lines(ch.text)}
        self.page.show_chapter(f"<html><body>{body}</body></html>", sides)
        justify = layout_steps(style.key, layout)["align"] == "justify"
        self.page.set_type(preview_heading_px(style.key, size, layout), justify)
        self.page.verticalScrollBar().setValue(scroll)

    def refit_preview(self):
        """Draws the preview again if its width is no longer the one it was drawn for.

        Drawing hides the scroll bar for a moment, which also counts as a change of width. Drawing
        again for that would never end, and each time drop a picture or selection being dragged."""
        text_width, page_width = self._drawn_for
        if self.page.text_width() == text_width:
            return
        if self._refitted and self.page.width() == page_width:
            return  # The page needs the scroll bar at one width and not at the other
        self.refresh_preview()
        self._refitted = True

    def on_device_changed(self, key: str):
        self.settings.preview_device = key
        self.refresh_preview()

    def on_text_size_changed(self, percent: int):
        self.settings.preview_text_size = percent
        self.preview_timer.start()

    # ---- Chapters ---------------------------------------------------------------------------

    def push_chapters(self, text: str, after: list[Chapter], select_after: str | None):
        self.undo_stack.push(
            SetChapters(self, text, self.book.chapters, after, select_after, self.current_id)
        )

    def add_chapter(self):
        n = self._chapter_count() + 1
        ch = Chapter(
            title=f"Chapter {n}", base_dir=self.project_path.parent if self.project_path else None
        )
        chapters = list(self.book.chapters)
        idx = self.current_index()
        chapters.insert(matter.chapter_place(chapters, idx), ch)
        self.push_chapters("Add Chapter", chapters, ch.id)
        log.info("Added a chapter (%d chapters)", len(chapters))
        self.chapter_title.setFocus()
        self.chapter_title.selectAll()

    def add_section(self):
        chapters = self.book.chapters
        self._insert_section(matter.section_place(chapters, self.current_index()))

    def start_section_here(self):
        """Puts a section in front of the open chapter, so the chapter is the first one in it."""
        ch = self.chapter(self.current_id)
        if ch and not ch.kind:
            self._insert_section(self.current_index())

    def _insert_section(self, at: int):
        self.set_stage("write")
        chapters = list(self.book.chapters)
        n = sum(matter.is_section(c) for c in chapters) + 1
        base = self.project_path.parent if self.project_path else None
        section = Chapter(title=f"Section {n}", base_dir=base, kind=SECTION)
        chapters.insert(at, section)
        self.push_chapters("Add Section", chapters, section.id)
        log.info("Added a section (%d sections)", n)
        self.chapter_title.setFocus()
        self.chapter_title.selectAll()

    def _fill_page_menu(self, menu: QMenu):
        for front in (True, False):
            menu.addSection("Before the chapters" if front else "After the chapters")
            menu.addActions(
                [self.page_actions[k] for k, p in matter.PAGES.items() if p.front == front]
            )

    def add_page(self, kind: str):
        """Adds a page of front or back matter, or goes to the one the book already has."""
        self.set_stage("write")
        for ch in self.book.chapters:
            if ch.kind == kind:
                self.select_chapter(ch.id)
                return
        ch = matter.new_page(kind, self.book)
        ch.base_dir = self.project_path.parent if self.project_path else None
        chapters = list(self.book.chapters)
        chapters.insert(matter.place_for(chapters, kind), ch)
        self.push_chapters(f"Add {ch.title}", chapters, ch.id)
        log.info("Added a page: %s", kind)
        self.editor.setFocus()

    def _noun(self, ch: Chapter) -> str:
        return "Section" if matter.is_section(ch) else "Page" if matter.page_of(ch) else "Chapter"

    def ask_remove(self, chapter_id: str | None = None):
        """Removes a chapter or page after a question. Without an id, the open one."""
        ch = self.chapter(chapter_id or self.current_id)
        if not ch:
            return
        noun, words = self._noun(ch), ch.word_count()
        box = QMessageBox(self)
        box.setWindowTitle(f"Remove {noun}")
        box.setText(f"Remove “{_name(ch)}” from the book?")
        about = f"It has {words:,} word{'s' if words != 1 else ''}. " if words else ""
        if matter.is_section(ch):
            about += "Its chapters stay in the book. "
        box.setInformativeText(f"{about}You can undo this until you close the book.")
        yes = box.addButton(f"Remove {noun}", QMessageBox.ButtonRole.DestructiveRole)
        box.setDefaultButton(box.addButton(QMessageBox.StandardButton.Cancel))
        box.exec()
        if box.clickedButton() is yes:
            self.remove_chapter(ch.id)

    def remove_chapter(self, chapter_id: str | None = None):
        ch = self.chapter(chapter_id or self.current_id)
        if not ch:
            return
        chapters = list(self.book.chapters)
        idx = chapters.index(ch)
        chapters.pop(idx)
        if ch.id != self.current_id:
            select = self.current_id
        else:
            select = chapters[min(idx, len(chapters) - 1)].id if chapters else None
        self.push_chapters(f"Remove {self._noun(ch)}", chapters, select)
        log.info("Removed a chapter (%d left)", len(chapters))
        self.say(f"Removed “{_name(ch)}”.", undo=True)

    def move_chapter(self, step: int):
        chapters = matter.stepped(self.book.chapters, self.current_index(), step)
        if chapters:
            noun = self._noun(self.chapter(self.current_id))
            self.push_chapters(f"Move {noun}", chapters, self.current_id)

    def on_rows_moved(self):
        order = [
            self.chapter_list.item(r).data(CHAPTER_ID) for r in range(self.chapter_list.count())
        ]
        if order == [c.id for c in self.book.chapters]:
            return
        by_id = {c.id: c for c in self.book.chapters}
        after = [by_id[i] for i in order]
        ch = by_id.get(self.current_id)  # A drag starts by selecting the card
        if ch and matter.is_section(ch):
            chapters = self.book.chapters
            following = after[after.index(ch) + 1 :]
            before = chapters.index(following[0]) if following else len(chapters)
            after = matter.dropped_section(chapters, chapters.index(ch), before)
            if after == chapters:  # Nothing to change, so put the card back
                changed = self.isWindowModified()
                self.apply_chapters(chapters, ch.id)
                self.set_dirty(changed)
                return
        noun = self._noun(ch) if ch else "Chapter"
        self.push_chapters(f"Move {noun}", after, self.current_id)

    def chapter_menu(self, pos):
        item = self.chapter_list.itemAt(pos)
        if not item:
            return
        self.select_chapter(item.data(CHAPTER_ID))
        menu = QMenu(self)
        menu.addActions([self.up_action, self.down_action])
        menu.addSeparator()
        if self.section_here_action.isEnabled():
            menu.addAction(self.section_here_action)
            menu.addSeparator()
        menu.addAction(self.remove_action)
        menu.exec(self.chapter_list.viewport().mapToGlobal(pos))

    def go_to_chapter(self, where: str):
        ch = self._chapter_for(where)
        if ch:
            self.select_chapter(ch.id)

    # ---- Files ------------------------------------------------------------------------------

    def start_folder(self) -> str:
        folder = self.settings.last_folder
        return folder if folder and Path(folder).is_dir() else str(Path.home())

    def remember_folder(self, path: Path):
        # The path may name a file that isn't written yet (Export remembers before it writes).
        self.settings.last_folder = str(path if path.is_dir() else path.parent)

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

    def set_cover_colour(self, key: str):
        if key == self.book.cover_colour:
            return
        self.book.cover_colour = key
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
                self._relink(ch)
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

    def _relink(self, ch: Chapter):
        """Pictures added before the first save get addresses relative to the project."""
        if ch.format != MARKDOWN:
            return
        new = pictures.relink(ch.text, ch.base_dir)
        if new == ch.text:
            return
        if ch.id == self.current_id:
            pos = _py_index(ch.text, self.editor.textCursor().position())
            pos = min(pos, len(new))
            self._apply_edit(ch.text, formatting.Edit(new, pos, pos), focus=False)
        ch.text = new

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

    def check_now(self):
        """Check Book: open the Check stage and check the book again."""
        self._check = None
        if self.stage == "check":
            self.run_check()
        else:
            self.set_stage("check")

    def run_check(self):
        if self._checking:
            return
        self._checking = True
        log.info("Check Book started (%d chapters)", len(self.book.chapters))
        self.check_headline.setText("Checking…")
        self.check_counts.setText("Building the book to check the EPUB file too.")
        self.check_again.setEnabled(False)
        worker = CheckWorker(self.book)
        # Connect to the window's own methods, never to a lambda: PySide6 runs a lambda on the
        # worker's thread, and building widgets there aborts the app.
        self._check_started_rev = self._rev
        worker.progress.connect(self.on_check_progress)
        worker.finished.connect(self.on_check_done)
        worker.failed.connect(self.on_check_failed)
        self._check_worker = worker
        self._threads.append(start(worker, self))

    def on_check_progress(self, done: int, total: int, what: str):
        self.check_counts.setText(what if total < 0 else f"{what} ({done + 1} of {total})")

    def on_check_done(self, result):
        if self.stage == "check" and self._check_started_rev != self._rev:
            self._checking = False  # The book changed while it was checked: don't show this
            QTimer.singleShot(0, self.run_check)
            return
        self.on_check_finished(result, self._check_started_rev)

    def _clear_report(self):
        """Forgets the last check, so one book's problems never show under another."""
        self._check = None
        _clear(self.check_list)
        self.check_time.setText("")
        for bar in self.check_bars.values():
            bar.setStyleSheet(f"background: {theme.colors().line}; border-radius: 3px;")

    def on_check_failed(self, message: str):
        self._checking = False
        self.check_again.setEnabled(True)
        self.check_headline.setText("The check didn't finish")
        self.check_counts.setText(message)
        log.warning("Check Book failed: %s", message)

    def on_check_finished(self, result, rev: int | None = None):
        self._checking = False
        self.check_again.setEnabled(True)
        issues, built, self._epubcheck = result
        log.info(
            "Check Book finished: %d problems, %d warnings",
            sum(i.level == ERROR for i in issues),
            sum(i.level != ERROR for i in issues),
        )
        self._check = (issues, built, self._rev if rev is None else rev, QTime.currentTime())
        self.show_check_result()

    def _area(self, issue) -> str:
        """Which part of the report an issue belongs to: book, cover, a chapter or the file."""
        if not issue.where:
            return "cover" if "cover" in issue.message.lower() else "book"
        if self._chapter_for(issue.where):
            return "chapter"
        return "file"

    def _chapter_for(self, where: str) -> Chapter | None:
        for ch, label in zip(self.book.chapters, chapter_labels(self.book), strict=True):
            if label == where:
                return ch
        return None

    def _issue_row(self, issue) -> QFrame:
        row = QFrame(objectName="issueError" if issue.level == ERROR else "issue")
        h = QHBoxLayout(row)
        h.setContentsMargins(14, 10, 10, 10)
        h.setSpacing(12)
        c = theme.colors()
        h.addWidget(status_dot(c.error if issue.level == ERROR else c.warn), 0)
        text = QVBoxLayout()
        text.setSpacing(2)
        text.addWidget(_label(issue.message, wrap=True))
        kind = "Problem, stops the export" if issue.level == ERROR else "Warning"
        if issue.source:
            kind = f"{issue.source} {'problem' if issue.level == ERROR else 'warning'}"
        text.addWidget(_label(f"{kind}" + (f" · {issue.where}" if issue.where else ""), "meta"))
        h.addLayout(text, 1)
        area = self._area(issue)
        if area == "cover":
            button = QPushButton("Choose Cover…")
            button.clicked.connect(self.choose_cover)
        elif area == "book":
            button = QPushButton("Edit Details")
            button.clicked.connect(self.show_details)
        elif area == "chapter":
            ch = self._chapter_for(issue.where)
            button = QPushButton(f"Go to {self._noun(ch) if ch else 'Chapter'}")
            button.clicked.connect(lambda _c=False, w=issue.where: self.go_to_chapter(w))
        else:
            button = None
        if button:
            h.addWidget(button, 0, Qt.AlignmentFlag.AlignVCenter)
        return row

    def _ok_row(self, text: str, meta: str = "") -> QFrame:
        row = QFrame(objectName="okRow")
        h = QHBoxLayout(row)
        h.setContentsMargins(4, 8, 4, 8)
        h.setSpacing(10)
        mark = _label("✓", "okMark")
        mark.setFixedWidth(14)
        h.addWidget(mark)
        h.addWidget(_label(text, wrap=True), 1)
        if meta:
            m = _label(meta, "meta")
            h.addWidget(m)
        return row

    def _report_heading(self, text: str) -> None:
        head = _label(text, "sectionTitle")
        head.setFont(theme.ui_font(delta=2, weight=QFont.Weight.Medium))
        self.check_list.addSpacing(10)
        self.check_list.addWidget(head)
        self.check_list.addSpacing(2)

    def show_check_result(self):
        if self._check is None:
            return
        issues, built, _rev, when = self._check
        c = theme.colors()
        errors = [i for i in issues if i.level == ERROR]
        warnings = [i for i in issues if i.level != ERROR]
        if errors:
            self.check_headline.setText(
                f"Fix {len(errors)} problem{'s' if len(errors) != 1 else ''} before export"
            )
        elif not self.book.chapters:
            self.check_headline.setText("Add a chapter first")
        else:
            self.check_headline.setText("Ready to export")
        self.check_counts.setText(
            f"{len(warnings)} warning{'s' if len(warnings) != 1 else ''}"
            f" · {len(errors)} problem{'s' if len(errors) != 1 else ''}"
        )
        stale = "" if self._check_fresh() else " The book changed since; check again."
        self.check_time.setText(f"Checked at {when.toString('HH:mm')}.{stale}")

        by_area: dict[str, list] = {"book": [], "cover": [], "chapter": [], "file": []}
        for issue in errors + warnings:
            by_area[self._area(issue)].append(issue)

        def level(items, missing=False) -> str:
            if missing:
                return c.line
            if any(i.level == ERROR for i in items):
                return c.error
            return c.warn if items else c.ok

        self.check_bars["chapters"].setStyleSheet(
            f"background: {level(by_area['chapter'] + by_area['book'])}; border-radius: 3px;"
        )
        self.check_bars["file"].setStyleSheet(
            f"background: {level(by_area['file'], missing=not built)}; border-radius: 3px;"
        )
        self.check_bars["cover"].setStyleSheet(
            f"background: {level(by_area['cover'])}; border-radius: 3px;"
        )

        _clear(self.check_list)
        self._report_heading("Book")
        for issue in by_area["book"] + by_area["cover"]:
            self.check_list.addWidget(self._issue_row(issue))
        if not by_area["book"]:
            self.check_list.addWidget(self._ok_row("Title, author and language"))
        if not by_area["cover"]:
            self.check_list.addWidget(
                self._ok_row("Cover" if self.book.cover else "Plain cover, from the book details")
            )

        self._report_heading("Chapters")
        flagged = {}
        for issue in by_area["chapter"]:
            ch = self._chapter_for(issue.where)
            flagged.setdefault(ch.id if ch else "", []).append(issue)
        n = 0
        for ch in self.book.chapters:
            n += not ch.kind
            number = "" if ch.kind else f"{n}  "
            for issue in flagged.get(ch.id, []):
                self.check_list.addWidget(self._issue_row(issue))
            if ch.id not in flagged:
                pics = len(re.findall(r"!\[[^\]]*\]\(", ch.text)) if ch.format == MARKDOWN else 0
                extra = f" · {pics} picture{'s' if pics != 1 else ''}" if pics else ""
                self.check_list.addWidget(
                    self._ok_row(
                        f"{number}{_name(ch)}{extra}",
                        ""
                        if matter.is_automatic(ch) or (matter.is_section(ch) and not ch.text)
                        else f"{ch.word_count():,}",
                    )
                )
        if not self.book.chapters:
            self.check_list.addWidget(_label("The book has no chapters yet.", "meta"))

        self._report_heading("EPUB file")
        if not built:
            self.check_list.addWidget(
                _label("Pagatica builds and checks the file once the book has a chapter.", "meta")
            )
        else:
            for issue in by_area["file"]:
                self.check_list.addWidget(self._issue_row(issue))
            if not by_area["file"]:
                self.check_list.addWidget(self._ok_row("Package, contents list and reading order"))
                self.check_list.addWidget(
                    self._ok_row("Every page is valid XHTML, and every link finds its file")
                )
            if not self._epubcheck.startswith("EPUBCheck ") or not self._epubcheck[10:11].isdigit():
                self.check_list.addWidget(_label(self._epubcheck, "meta", wrap=True))
            elif not any(i.source for i in issues):
                self.check_list.addWidget(
                    self._ok_row(f"{self._epubcheck} found no problems and no warnings")
                )
        self.check_list.addStretch()
        if self.stage == "publish":
            self.refresh_publish()

    def export(self):
        errors = [i for i in check_book(self.book) if i.level == ERROR]
        if errors:
            self.check_now()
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
        self.note_timer.stop()
        self.note_undo.hide()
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
        self._last_export = f"Exported {result.path.name}, {size_text}"
        if self.stage == "publish":
            self.refresh_publish()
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
        self.settings.show_preview = checked
        if self.stage == "write":
            self.reader.setVisible(checked)
            self.write_slot.setVisible(checked)
        if checked:
            self.refresh_preview()

    # ---- Window events ----------------------------------------------------------------------

    def showEvent(self, event):
        super().showEvent(event)
        if not getattr(self, "_shown", False):  # Focus can only be set once the window is shown
            self._shown = True
            self.spell.refresh()
            QTimer.singleShot(0, self.focus_stage)

    def changeEvent(self, event):
        super().changeEvent(event)
        # A picture may have been moved, put back or deleted while another app was in front.
        if event.type() == QEvent.Type.ActivationChange and self.isActiveWindow():
            self.refresh_missing_pictures()
            self.refresh_picture_bar()
            self.preview_timer.start()

    def _takes_pictures(self, mime) -> bool:
        writing = self.stage == "write" and self._markdown_chapter() is not None
        return writing and bool(picture_files(mime))

    def dragEnterEvent(self, event):
        if self._takes_pictures(event.mimeData()):
            event.acceptProposedAction()
            return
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
        if self._takes_pictures(event.mimeData()):
            event.acceptProposedAction()
            QTimer.singleShot(0, lambda: self.add_pictures(paths))
            return
        projects = [p for p in paths if p.suffix.lower() == PROJECT_SUFFIX]
        if projects:
            if self.maybe_save():
                self.open_project(projects[0])
        else:
            self.import_files(paths)
        event.acceptProposedAction()

    def closeEvent(self, event):
        if not self.maybe_save():
            event.ignore()
            return
        s = self.settings
        s.window_geometry = bytes(self.saveGeometry().toBase64()).decode()
        s.write_splitter = bytes(self.splitter.saveState().toBase64()).decode()
        self.store.save(s)
        self.recovery_timer.stop()
        self.recovery.clear()
        if self._check_worker:
            self._check_worker.cancel()
        for thread in self._threads:
            try:
                thread.quit()
                thread.wait(5000)
            except RuntimeError:  # Finished and already deleted
                pass
        log.info("Window closed")
        event.accept()


def _py_index(text: str, pos: int) -> int:
    """Qt counts text in UTF-16 units; Python counts characters. They differ for emoji."""
    return len(text.encode("utf-16-le")[: pos * 2].decode("utf-16-le", "ignore"))


def _qt_pos(text: str, index: int) -> int:
    return len(text[:index].encode("utf-16-le")) // 2


def _html(text: str) -> str:
    return html.escape(text)
