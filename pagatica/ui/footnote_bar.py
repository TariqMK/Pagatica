"""The strip under the editor for the footnote at the cursor: its note, Edit and Remove."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy

from ..formatting import Footnote


class FootnoteBar(QFrame):
    edit_requested = Signal()
    remove_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("footnoteBar")
        row = QHBoxLayout(self)
        row.setContentsMargins(16, 10, 16, 10)
        row.setSpacing(6)
        self.name = QLabel(objectName="fieldLabel")
        self.note = QLabel(objectName="meta")
        self.note.setTextFormat(Qt.TextFormat.PlainText)
        self.note.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.edit = QPushButton("Edit…", objectName="small")
        self.edit.setToolTip("Change the note")
        self.edit.setAccessibleName("Edit footnote")
        self.edit.clicked.connect(lambda: self.edit_requested.emit())
        self.remove = QPushButton("Remove", objectName="small")
        self.remove.setAccessibleName("Remove footnote")
        self.remove.clicked.connect(lambda: self.remove_requested.emit())
        row.addWidget(self.name)
        row.addSpacing(4)
        row.addWidget(self.note, 1)
        row.addWidget(self.edit)
        row.addWidget(self.remove)
        self._text = ""

    def show_footnote(self, footnote: Footnote) -> None:
        many = footnote.uses > 1
        self.name.setText(f"Footnote, used {footnote.uses} times" if many else "Footnote")
        self.remove.setToolTip(
            f"Remove the note and its {footnote.uses} numbers in the text"
            if many
            else "Remove the note and its number in the text"
        )
        self._text = " ".join(footnote.note.split()) or "No note yet"
        self.note.setToolTip(footnote.note)
        self._fit()

    def _fit(self) -> None:
        self.note.setText(
            self.note.fontMetrics().elidedText(
                self._text, Qt.TextElideMode.ElideRight, self.note.width()
            )
        )

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.layout().activate()  # The label has its new width before the text is cut to fit
        self._fit()
