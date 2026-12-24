"""The strip under the editor that places the picture at the cursor: side, size, order, words."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QSlider,
    QVBoxLayout,
)

from ..pictures import CENTER, FULL, LEFT, MAX_WIDTH, MIN_WIDTH, RIGHT, Picture
from .cards import Segmented

SIDES = [(LEFT, "Left"), (CENTER, "Centre"), (RIGHT, "Right"), (FULL, "Full width")]
STEP = 5


class PictureBar(QFrame):
    changed = Signal(str, object)  # Field of Picture, new value
    move_requested = Signal(int)
    replace_requested = Signal()
    remove_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("pictureBar")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 10, 16, 10)
        layout.setSpacing(8)

        self.name = QLabel(objectName="fieldLabel")
        self.name.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.up = self._button("Move Up", "Put the picture before the paragraph above it")
        self.down = self._button("Move Down", "Put the picture after the paragraph below it")
        self.replace = self._button("Replace…", "Choose another file and keep the placing")
        self.remove = self._button("Remove", "Take the picture out of the text. The file stays.")
        self.up.clicked.connect(lambda: self.move_requested.emit(-1))
        self.down.clicked.connect(lambda: self.move_requested.emit(1))
        self.replace.clicked.connect(self.replace_requested)
        self.remove.clicked.connect(self.remove_requested)
        top = QHBoxLayout()
        top.setSpacing(6)
        top.addWidget(self.name, 1)
        for b in (self.up, self.down, self.replace, self.remove):
            top.addWidget(b)
        layout.addLayout(top)

        self.sides = Segmented(SIDES, "pill")
        self.sides.setToolTip("Text runs beside a picture on the left or right")
        self.sides.changed.connect(lambda key: self.changed.emit("position", key))
        self.smaller = self._button("−", "Smaller")
        self.bigger = self._button("+", "Bigger")
        self.size = QSlider(Qt.Orientation.Horizontal)
        self.size.setRange(MIN_WIDTH, MAX_WIDTH)
        self.size.setSingleStep(STEP)
        self.size.setPageStep(10)
        self.size.setMinimumWidth(50)
        self.size.setAccessibleName("Picture width")
        self.size.setToolTip("Width, as a share of the text")
        self.size.valueChanged.connect(self._sized)
        self.percent = QLabel(objectName="meta")
        self.percent.setMinimumWidth(self.percent.fontMetrics().horizontalAdvance("100%") + 2)
        self.smaller.clicked.connect(lambda: self.size.setValue(self.size.value() - STEP))
        self.bigger.clicked.connect(lambda: self.size.setValue(self.size.value() + STEP))
        place = QHBoxLayout()
        place.setSpacing(6)
        place.addWidget(self.sides)
        place.addSpacing(6)
        place.addWidget(self.smaller)
        place.addWidget(self.size, 1)
        place.addWidget(self.bigger)
        place.addWidget(self.percent)
        layout.addLayout(place)

        self.alt = QLineEdit()
        self.alt.setPlaceholderText("Description, read aloud")
        self.alt.setAccessibleName("Picture description")
        self.alt.setToolTip("What the picture shows, for readers who can't see it")
        self.alt.textEdited.connect(lambda t: self.changed.emit("alt", t))
        self.caption = QLineEdit()
        self.caption.setPlaceholderText("Caption, shown under it")
        self.caption.setAccessibleName("Picture caption")
        self.caption.textEdited.connect(lambda t: self.changed.emit("caption", t))
        words = QHBoxLayout()
        words.setSpacing(8)
        words.addWidget(self.alt)
        words.addWidget(self.caption)
        layout.addLayout(words)

    def _button(self, text: str, tip: str) -> QPushButton:
        b = QPushButton(text, objectName="small")
        b.setToolTip(tip)
        b.setAccessibleName(tip if len(text) == 1 else text.rstrip("…"))
        return b

    def _sized(self, value: int) -> None:
        self.percent.setText(f"{value}%")
        self.changed.emit("width", value)

    def show_picture(self, pic: Picture, name: str, missing: bool, up: bool, down: bool) -> None:
        self.name.setText(f"Not found: {name}" if missing else name)
        self.name.setToolTip(self.name.text())
        if self.name.property("missing") != missing:
            self.name.setProperty("missing", missing)
            self.name.style().unpolish(self.name)
            self.name.style().polish(self.name)
        self.replace.setText("Find File…" if missing else "Replace…")
        self.up.setEnabled(up)
        self.down.setEnabled(down)
        if pic.position:
            self.sides.set_current(pic.position)
        else:  # A plain Markdown picture: nothing chosen yet
            self.sides.group.setExclusive(False)
            for b in self.sides.buttons.values():
                b.setChecked(False)
            self.sides.group.setExclusive(True)
        width = MAX_WIDTH if pic.position == FULL else pic.width
        self.size.blockSignals(True)
        self.size.setValue(width)
        self.size.blockSignals(False)
        self.percent.setText(f"{width}%" if pic.position else "Auto")
        for w in (self.smaller, self.size, self.bigger):
            w.setEnabled(pic.position != FULL)
        for edit, text in ((self.alt, pic.alt), (self.caption, pic.caption)):
            if edit.text() != text:  # Setting the same text would move the cursor while typing
                edit.setText(text)
