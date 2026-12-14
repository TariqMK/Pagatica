"""Dialogs: the book check report, About, Licences and the View Logs fallback."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont, QGuiApplication
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QStyle,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
)

from .. import APP_NAME, __version__
from ..check import ERROR, Issue
from ..paths import asset, file_manager_name
from . import theme


def _headline(text: str) -> QLabel:
    label = QLabel(text)
    label.setFont(theme.ui_font(delta=3, weight=QFont.Weight.DemiBold))
    label.setWordWrap(True)
    return label


def _detail(text: str) -> QLabel:
    label = QLabel(text)
    label.setWordWrap(True)
    label.setStyleSheet(f"color: {theme.css(theme.secondary_text())};")
    return label


class CheckReportDialog(QDialog):
    """Lists problems (which stop an export) and warnings, each with its chapter."""

    go_to_chapter = Signal(str)  # The 'where' text of an issue
    export_requested = Signal()

    def __init__(
        self,
        issues: list[Issue],
        parent=None,
        *,
        can_export: bool = True,
        checked_file: bool = True,
    ):
        super().__init__(parent)
        self.setWindowTitle("Check Book")
        self.setMinimumWidth(640)
        errors = [i for i in issues if i.level == ERROR]
        warnings = [i for i in issues if i.level != ERROR]

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 16)
        layout.setSpacing(8)
        if not issues:
            layout.addWidget(_headline("No problems found"))
            what = (
                "The book and the EPUB file it makes pass every check."
                if checked_file
                else "The book passes every check."
            )
            layout.addWidget(
                _detail(
                    what + " Pagatica checks the common EPUB problems; "
                    "a store may run stricter checks."
                )
            )
        else:
            parts = []
            if errors:
                parts.append(f"{len(errors)} problem{'s' if len(errors) != 1 else ''}")
            if warnings:
                parts.append(f"{len(warnings)} warning{'s' if len(warnings) != 1 else ''}")
            layout.addWidget(_headline(" and ".join(parts)))
            layout.addWidget(
                _detail(
                    "Fix the problems before you export. Warnings don't stop the export."
                    if errors
                    else "The book can be exported. Double-click a warning to go to it."
                )
            )
            tree = QTreeWidget()
            tree.setRootIsDecorated(False)
            tree.setHeaderLabels(["Issue", "Where"])
            tree.setUniformRowHeights(False)
            tree.setWordWrap(True)
            style = self.style()
            err_icon = style.standardIcon(QStyle.StandardPixmap.SP_MessageBoxCritical)
            warn_icon = style.standardIcon(QStyle.StandardPixmap.SP_MessageBoxWarning)
            for issue in errors + warnings:
                item = QTreeWidgetItem([issue.message, issue.where])
                item.setIcon(0, err_icon if issue.level == ERROR else warn_icon)
                item.setToolTip(0, issue.message)
                item.setData(
                    0,
                    Qt.ItemDataRole.AccessibleTextRole,
                    f"{'Problem' if issue.level == ERROR else 'Warning'}: {issue.message}",
                )
                tree.addTopLevelItem(item)
            header = tree.header()
            header.setStretchLastSection(False)
            header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
            header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
            tree.setTextElideMode(Qt.TextElideMode.ElideMiddle)
            # As tall as its rows (up to 10), so one warning isn't lost in an empty list.
            row = tree.sizeHintForRow(0) if tree.topLevelItemCount() else 24
            rows = min(len(issues), 10)
            tree.setFixedHeight(header.sizeHint().height() + row * rows + 2 * tree.frameWidth() + 4)
            tree.itemDoubleClicked.connect(lambda item, _c: self._go(item.text(1)))
            layout.addSpacing(8)
            layout.addWidget(tree, 1)

        buttons = QDialogButtonBox()
        close = buttons.addButton(QDialogButtonBox.StandardButton.Close)
        close.setAutoDefault(False)
        close.clicked.connect(self.reject)
        if can_export and not errors:
            export = buttons.addButton("Export EPUB…", QDialogButtonBox.ButtonRole.AcceptRole)
            export.setDefault(True)
            export.clicked.connect(self._export)
        layout.addSpacing(8)
        layout.addWidget(buttons)

    def _go(self, where: str) -> None:
        if where:
            self.go_to_chapter.emit(where)
            self.accept()

    def _export(self) -> None:
        self.accept()
        self.export_requested.emit()


def third_party_text() -> str:
    path = asset("THIRD-PARTY-LICENSES.txt")
    if path.exists():
        return path.read_text(encoding="utf-8")
    return (
        "This is a run from source. Release builds include the full licence texts of every "
        "bundled component here.\n\n"
        "Pagatica uses:\n"
        "- Qt for Python (PySide6), LGPL v3\n"
        "- Python-Markdown, BSD 3-Clause\n"
        "- truststore, MIT\n"
        "- Python, PSF License\n\n"
        "Lucide icons, ISC License:\n\n" + asset("icons", "LICENSE.txt").read_text(encoding="utf-8")
    )


class TextDialog(QDialog):
    def __init__(self, title: str, text: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(640, 520)
        layout = QVBoxLayout(self)
        view = QPlainTextEdit(text)
        view.setReadOnly(True)
        view.setFont(theme.mono_font())
        layout.addWidget(view)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)


class AboutDialog(QDialog):
    def __init__(self, parent=None, on_licences=None):
        super().__init__(parent)
        self.setWindowTitle(f"About {APP_NAME}")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 24, 32, 20)
        layout.setSpacing(4)
        icon = QLabel()
        icon.setPixmap(theme.app_icon().pixmap(64, 64))
        icon.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        layout.addWidget(icon)
        layout.addSpacing(8)
        name = _headline(APP_NAME)
        name.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        layout.addWidget(name)
        version = _detail(f"Version {__version__}")
        version.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        layout.addWidget(version)
        layout.addSpacing(12)
        about = QLabel(
            "Makes EPUB books from Markdown, plain text and chapters you write here. "
            "Works offline. Your books never leave this computer."
        )
        about.setWordWrap(True)
        about.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        about.setMaximumWidth(320)
        layout.addWidget(about, 0, Qt.AlignmentFlag.AlignHCenter)
        layout.addSpacing(12)
        licence = _detail("Free software under the GNU General Public License v3.")
        licence.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        layout.addWidget(licence)
        layout.addSpacing(16)
        row = QHBoxLayout()
        row.addStretch()
        if on_licences:
            licences = QPushButton("Licences")
            licences.clicked.connect(on_licences)
            row.addWidget(licences)
        ok = QPushButton("Close")
        ok.setDefault(True)
        ok.clicked.connect(self.accept)
        row.addWidget(ok)
        row.addStretch()
        layout.addLayout(row)


class LogPathDialog(QDialog):
    """Shown when the file manager can't open: the path, with a Copy Path button."""

    def __init__(self, path: Path, parent=None):
        super().__init__(parent)
        self.setWindowTitle("View Logs")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 16)
        layout.addWidget(_headline(f"Couldn't open {file_manager_name()}"))
        layout.addWidget(_detail("The log file is here:"))
        path_label = QLabel(str(path))
        path_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        path_label.setFont(theme.mono_font())
        path_label.setWordWrap(True)
        layout.addWidget(path_label)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        copy = buttons.addButton("Copy Path", QDialogButtonBox.ButtonRole.ActionRole)
        copy.clicked.connect(lambda: QGuiApplication.clipboard().setText(str(path)))
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
