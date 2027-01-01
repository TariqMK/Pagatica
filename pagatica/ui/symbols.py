"""The panel of symbols that are hard to find on a keyboard."""

from __future__ import annotations

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QLabel,
    QScrollArea,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..symbols import GROUPS
from . import theme

COLUMNS = 12
HEIGHT = 400  # The rest of the symbols scroll


class SymbolButton(QToolButton):
    """One symbol. Tells the panel when the mouse or the keyboard reaches it."""

    reached = Signal(str)
    moved = Signal(int, int)  # Rows down, columns across

    def __init__(self, symbol: str, name: str, parent: QWidget):
        super().__init__(parent)
        self.name = name
        self.setText(symbol)
        self.setAccessibleName(name)
        self.setFont(theme.with_symbols(theme.ui_font(delta=4)))
        self.setFixedSize(32, 32)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def enterEvent(self, event):
        super().enterEvent(event)
        self.setFocus()  # One highlight, shared by the mouse and the arrow keys

    def focusInEvent(self, event):
        super().focusInEvent(event)
        self.reached.emit(self.name)

    def keyPressEvent(self, event):
        key = event.key()  # Handled here: the scroll area would take the arrow keys for itself
        if key in SymbolPanel.STEPS:
            self.moved.emit(*SymbolPanel.STEPS[key])
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.click()
        else:
            super().keyPressEvent(event)


class SymbolPanel(QFrame):
    """Opens under its button. Choosing a symbol closes it; so do Esc and a click elsewhere."""

    chosen = Signal(str)
    STEPS = {
        Qt.Key.Key_Left: (0, -1),
        Qt.Key.Key_Right: (0, 1),
        Qt.Key.Key_Up: (-1, 0),
        Qt.Key.Key_Down: (1, 0),
    }

    def __init__(self, parent: QWidget):
        super().__init__(parent, Qt.WindowType.Popup)
        self.setObjectName("symbolPanel")
        self.setAccessibleName("Symbols")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(8)
        self.scroll = QScrollArea(objectName="plainScroll")
        self.scroll.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setWidgetResizable(True)
        inside = QWidget(objectName="symbolList")
        rows = QVBoxLayout(inside)
        rows.setContentsMargins(0, 0, 14, 0)  # Room for the scroll bar
        rows.setSpacing(4)
        self.rows: list[list[SymbolButton]] = []
        for title, symbols in GROUPS:
            rows.addWidget(QLabel(title, objectName="meta"))
            grid = QGridLayout()
            grid.setSpacing(2)
            for i, (symbol, name) in enumerate(symbols):
                button = SymbolButton(symbol, name, inside)
                button.clicked.connect(lambda _c=False, s=symbol: self._choose(s))
                grid.addWidget(button, i // COLUMNS, i % COLUMNS)
                if i % COLUMNS == 0:
                    self.rows.append([])
                self.rows[-1].append(button)
            rows.addLayout(grid)
            rows.addSpacing(4)
        self.scroll.setWidget(inside)
        self.scroll.setFixedSize(inside.sizeHint().width(), HEIGHT)
        layout.addWidget(self.scroll)
        self.name_label = QLabel(objectName="secondary")
        layout.addWidget(self.name_label)
        for button in self.buttons():
            button.reached.connect(self.name_label.setText)
            button.moved.connect(lambda down, across, b=button: self._step(b, down, across))

    def buttons(self) -> list[SymbolButton]:
        return [b for row in self.rows for b in row]

    def open_under(self, widget: QWidget) -> None:
        self.adjustSize()
        at = widget.mapToGlobal(QPoint(0, widget.height() + 4))
        room = widget.screen().availableGeometry()
        x = max(room.left(), min(at.x(), room.right() - self.width()))
        y = max(room.top(), min(at.y(), room.bottom() - self.height()))
        self.move(x, y)
        self.show()
        self._go_to(self.rows[0][0])

    def _go_to(self, button: SymbolButton) -> None:
        button.setFocus()
        self.scroll.ensureWidgetVisible(button, 0, 30)  # With the name of its group

    def _choose(self, symbol: str) -> None:
        self.close()
        self.chosen.emit(symbol)

    def _step(self, now: SymbolButton, down: int, across: int) -> None:
        r = next(i for i, row in enumerate(self.rows) if now in row)
        c = self.rows[r].index(now) + across
        r = min(max(r + down, 0), len(self.rows) - 1)
        self._go_to(self.rows[r][min(max(c, 0), len(self.rows[r]) - 1)])
