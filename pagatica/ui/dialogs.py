"""Dialogs: About, Licences and the View Logs fallback."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)

from .. import APP_NAME, __version__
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


class FootnoteDialog(QDialog):
    """Asks for a new note, or shows one to change or remove. uses: how many numbers in the text
    lead to it, or None for a new note."""

    def __init__(self, note: str = "", uses: int | None = None, parent=None):
        super().__init__(parent)
        editing = uses is not None
        self.remove = False
        self.setWindowTitle("Edit Footnote" if editing else "Insert Footnote")
        self.resize(440, 240)
        layout = QVBoxLayout(self)
        label = QLabel("Note:")
        layout.addWidget(label)
        self.field = QPlainTextEdit(note)
        self.field.setTabChangesFocus(True)
        self.field.moveCursor(self.field.textCursor().MoveOperation.End)
        label.setBuddy(self.field)
        layout.addWidget(self.field)
        if editing and uses > 1:
            layout.addWidget(
                _detail(f"{uses} numbers in the text lead to this note. Remove takes them all out.")
            )
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.save_button = buttons.addButton(
            "Save" if editing else "Insert", QDialogButtonBox.ButtonRole.AcceptRole
        )
        self.save_button.setDefault(True)
        self.remove_button = None
        if editing:
            self.remove_button = buttons.addButton(
                "Remove", QDialogButtonBox.ButtonRole.DestructiveRole
            )
            self.remove_button.setToolTip("Remove the note and its number in the text")
            self.remove_button.clicked.connect(self._on_remove)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        # Return starts a new paragraph in the field.
        QShortcut(QKeySequence("Ctrl+Return"), self, self.save_button.click)
        self.field.textChanged.connect(self._refresh)
        self._refresh()
        self.field.setFocus()

    def note(self) -> str:
        return self.field.toPlainText()

    def _refresh(self):
        self.save_button.setEnabled(bool(self.note().strip()))

    def _on_remove(self):
        self.remove = True
        self.accept()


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
