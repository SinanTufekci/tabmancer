"""The shapes a team can be put into in the space (spaceformation.SHAPES) as they are picked: a row of tiny pictures,
dots with the lead the large one, in the actions at a head (spacecanvas.NodeActionPill), and the same in the menus."""

from __future__ import annotations

from functools import partial

from PySide6.QtCore import QPointF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QWidget

from . import look
from .spaceacts import ActButton

BACK = "back"  # beside the shapes: everyone where they were before
BACK_WORDS = "As it was"
BACK_TIP = "Everyone back where they stood before the shape"
NAMES = {"ring": "Ring", "fan": "Fan", "tree": "Tree", "row": "Row", "column": "Column", "grid": "Grid", "cloud": "Loose"}
TIPS = {
    "ring": "Ring: the members round the lead",
    "fan": "Fan: the members in an arc over the lead",
    "tree": "Tree: the lead over its members",
    "row": "Row: side by side; two rows when they are many",
    "column": "Column: one under another; two columns when they are many",
    "grid": "Grid: in rows and columns, the lead in the middle",
    "cloud": "Loose: a cloud round the lead, as a new team comes up",
}
PICTURE = QSize(22, 16)
# Where a picture's dots stand, from its middle in pixels: the lead first.
DOTS = {
    "ring": [(0, 0), (-7, 0), (-3.6, -5.4), (3.6, -5.4), (7, 0), (3.6, 5.4), (-3.6, 5.4)],
    "fan": [(0, 5), (-8.4, 1.6), (-5, -3.4), (0, -5.4), (5, -3.4), (8.4, 1.6)],
    "tree": [(0, -4.4), (-7.8, 4.4), (-2.6, 4.4), (2.6, 4.4), (7.8, 4.4)],
    "row": [(0, 0), (-8.6, 0), (-4.7, 0), (4.7, 0), (8.6, 0)],
    "column": [(0, -0.6), (0, -5.8), (0, 5.4)],
    "grid": [(0, 0), (-5.6, -5.2), (0, -5.2), (5.6, -5.2), (-5.6, 0), (5.6, 0), (-5.6, 5.2), (0, 5.2), (5.6, 5.2)],
    "cloud": [(-1.4, 0.6), (-8, -3.2), (1.6, -5.6), (7.4, -1.4), (4.2, 4.8), (-5.6, 5)],
}


def shape_icon(shape: str) -> QIcon:
    made = QIcon()
    for ratio in (1, 2):
        pixmap = QPixmap(PICTURE * ratio)
        pixmap.fill(Qt.GlobalColor.transparent)
        pixmap.setDevicePixelRatio(ratio)
        p = QPainter(pixmap)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        for i, (x, y) in enumerate(DOTS[shape]):
            p.setBrush(QColor(look.QUIET if i else look.TEXT))
            p.drawEllipse(QPointF(PICTURE.width() / 2 + x, PICTURE.height() / 2 + y), *((2.7, 2.7) if not i else (1.5, 1.5)))
        p.end()
        made.addPixmap(pixmap)
    return made


class ShapeRow(QWidget):
    """The shapes side by side, and the way back: pictures, each with its name on hover."""

    picked = Signal(str)  # one of SHAPES, or BACK

    def __init__(self, accent: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("canvas-shapes")
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(3)
        self.buttons: dict[str, QPushButton] = {}
        for shape in (*NAMES, BACK):
            b = ActButton(NAMES.get(shape, BACK_WORDS), TIPS.get(shape, BACK_TIP), "back" if shape == BACK else "",
                          picture=None if shape == BACK else shape_icon(shape), wide=PICTURE.width() + (4 if shape == BACK else 10))
            b.setIconSize(PICTURE)
            b.clicked.connect(partial(self.pick, shape))
            row.addWidget(b)
            self.buttons[shape] = b

    def pick(self, shape: str, _checked: bool = False) -> None:
        self.picked.emit(shape)

    def set_back(self, on: bool) -> None:
        """Whether there is a way back."""
        self.buttons[BACK].setEnabled(on)
