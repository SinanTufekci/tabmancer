"""Where the whole space is arranged from (spacearrange): a small panel over the bar down on the right, with a map of your
own space for each arrangement, and the same as a menu. The one under the pointer or the arrow keys is shown on the big
map meanwhile; leaving it puts everyone back, a click keeps it."""

from __future__ import annotations

from functools import partial

from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QSlider, QVBoxLayout, QWidget

from . import listdraw, look
from .actmenu import Menu
from .spaceacts import ActButton
from .spacearrange import NAMES, TIPS, Ahead
from .spaceshapes import BACK_WORDS, PICTURE, shape_icon
from .spaceshapes import NAMES as SHAPE_NAMES
from .spaceshapes import TIPS as SHAPE_TIPS
from .spacetune import SAVE_MS, slider_style
from .spacewhole import KEPT, ROOMS, SUITS, WHOLE

WORDS = {SUITS: "As it suits", KEPT: "As it stands"}
EACH_TIPS = {SUITS: "Each team as this arrangement has it best: a grid of grids, a column of columns; else as it stands",
             KEPT: "Each team keeps the shape it has"}
ROOM_WORDS, ROOM_ENDS = "Room between teams", ("Closer", "Wider")
ROOM_TIP = "How far apart the teams stand, in every arrangement: - and + move it too"
ROOM_NOT_YET = ROOM_TIP + "\nPick an arrangement below; then this moves the teams too"
BACK_TIP = "Everyone back where they stood before the space was arranged"
TILE, WORDS_TALL, BETWEEN, COLUMNS = QSize(119, 76), 19, 4, 2
ROOM = 8.0  # round the small map in its tile
CELLS = {  # the menu's pictures: teams as squares (x, y, side), the lone ones small
    "grid": [(-6, -4.5, 5), (0.5, -4.5, 5), (-6, 2.5, 5), (0.5, 2.5, 5), (7, -4, 2), (7, 0, 2), (7, 4, 2)],
    "round": [(0, 0, 3), (-8, 0, 4.5), (8, 0, 4.5), (-3.4, -5.4, 4), (3.4, 5.4, 4), (3.4, -5.4, 4), (-3.4, 5.4, 4)],
    "columns": [(-7, -4.5, 5), (-7, 2.5, 5), (0, -4.5, 5), (0, 2.5, 5), (7, -5, 2), (7, -1.5, 2), (7, 2, 2), (7, 5.5, 2)],
    "rows": [(-7, -5, 4), (-1, -5, 4), (5, -5, 4), (-4, 0.5, 4), (2, 0.5, 4), (-7, 5.6, 2), (-3, 5.6, 2), (1, 5.6, 2), (5, 5.6, 2)],
    "needs": [(0, 0, 5), (-5.5, 0, 3.6), (5.5, 0, 3.6), (0, -5.5, 3), (0, 5.5, 3), (-9.4, -4, 1.6), (9.4, 4, 1.6), (-9.4, 4, 1.6), (9.4, -4, 1.6)],
    "projects": [(-6.5, -3, 5), (-6.5, 3, 2), (-3.4, 3, 2), (5, -3, 5), (3.4, 3, 2), (6.6, 3, 2)],
    "middle": [(0, 0, 8), (-7.5, -4, 3.4), (7.5, -4, 3.4), (-7.5, 3.5, 3.4), (7.5, 3.5, 3.4)],
    "tight": [(-3, -3, 5.4), (3, -3, 5.4), (-3, 3, 5.4), (3, 3, 5.4)],
}


def whole_icon(kind: str) -> QIcon:
    made = QIcon()
    for ratio in (1, 2):
        pixmap = QPixmap(PICTURE * ratio)
        pixmap.fill(Qt.GlobalColor.transparent)
        pixmap.setDevicePixelRatio(ratio)
        p = QPainter(pixmap)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        for x, y, side in CELLS[kind]:
            p.fillRect(QRectF(PICTURE.width() / 2 + x - side / 2, PICTURE.height() / 2 + y - side / 2, side, side),
                       QColor(look.TEXT if side >= 4 else look.QUIET))
        p.end()
        made.addPixmap(pixmap)
    return made


class Maps(QWidget):
    """The arrangements side by side, each a small map of the space as it would be."""

    looked = Signal(object)  # the one the pointer or the keys are on; None: none any more
    chosen = Signal(str)

    def __init__(self, ahead: Ahead, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.ahead, self.on = ahead, ""
        self.setObjectName("canvas-arrange-maps")
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        rows = -(-len(WHOLE) // COLUMNS)
        self.setFixedSize(COLUMNS * (TILE.width() + BETWEEN) - BETWEEN, rows * (TILE.height() + BETWEEN) - BETWEEN)
        ahead.ready.connect(self.redraw)

    def redraw(self, _kind: str = "") -> None:
        self.update()

    def box(self, kind: str) -> QRect:
        row, column = divmod(WHOLE.index(kind), COLUMNS)
        return QRect(QPoint(column * (TILE.width() + BETWEEN), row * (TILE.height() + BETWEEN)), TILE)

    def at(self, point: QPoint) -> str:
        return next((kind for kind in WHOLE if self.box(kind).contains(point)), "")

    def look_at(self, kind: str) -> None:
        if kind != self.on:
            self.on = kind
            self.update()
            self.looked.emit(kind or None)

    def step(self, dx: int, dy: int) -> None:
        """The arrow keys: from the first one on, round the edges."""
        if not self.on:
            self.look_at(WHOLE[0])
            return
        rows = -(-len(WHOLE) // COLUMNS)
        row, column = divmod(WHOLE.index(self.on), COLUMNS)
        self.look_at(WHOLE[(row + dy) % rows * COLUMNS + (column + dx) % COLUMNS])

    def mouseMoveEvent(self, event) -> None:
        if kind := self.at(event.position().toPoint()):  # between two of them the last one stays
            self.look_at(kind)

    def leaveEvent(self, event) -> None:
        super().leaveEvent(event)
        self.look_at("")

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and (kind := self.at(event.position().toPoint())):
            self.chosen.emit(kind)

    def event(self, event) -> bool:
        if event.type() == QEvent.Type.ToolTip:
            self.setToolTip(TIPS.get(self.at(event.pos()), ""))
        return super().event(event)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
        p.setFont(look.ui_font(8.6))
        for kind in WHOLE:
            box, on = QRectF(self.box(kind)), kind == self.on
            p.setPen(QPen(QColor(look.EDGE_STRONG if on else look.LINE), 1.0))
            p.setBrush(QColor(look.LIFTED if on else look.RAISED))
            p.drawRoundedRect(box.adjusted(0.5, 0.5, -0.5, -0.5), look.RADIUS_SMALL, look.RADIUS_SMALL)
            self.draw_map(p, kind, box.adjusted(ROOM, ROOM - 1, -ROOM, -WORDS_TALL - 4))
            p.setPen(QColor(look.TEXT if on else look.MUTED))
            p.drawText(QRectF(box.left(), box.bottom() - WORDS_TALL - 1, box.width(), WORDS_TALL), Qt.AlignmentFlag.AlignCenter, NAMES[kind])

    def draw_map(self, p: QPainter, kind: str, room: QRectF) -> None:
        """Where everyone would be, in their colours: empty till it is worked out."""
        told, new = self.ahead.told, self.ahead.shown.get(kind)
        if told is None or new is None:
            return
        at = told.at | new
        nodes = [(self.ahead.space.space.nodes[key], spot) for key, spot in at.items() if key in self.ahead.space.space.nodes]
        if not nodes:
            return
        left, right = min(x for _, (x, _) in nodes), max(x for _, (x, _) in nodes)
        top, bottom = min(y for _, (_, y) in nodes), max(y for _, (_, y) in nodes)
        scale = min(room.width() / max(1.0, right - left), room.height() / max(1.0, bottom - top), 0.2)
        p.save()
        for node, (x, y) in nodes:
            colour = QColor(self.ahead.space.colour_of(node))
            spot = QPointF(room.center().x() + (x - (left + right) / 2) * scale, room.center().y() + (y - (top + bottom) / 2) * scale)
            if node.live or node.key == "YOU":
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(colour)
                r = 2.3 if node.lead else 1.6
            else:
                p.setPen(QPen(colour, 0.8))
                p.setBrush(Qt.BrushStyle.NoBrush)
                r = 1.2
            p.drawEllipse(spot, r, r)
        p.restore()


class Pick(ActButton):
    """One of the shapes for every team: the one picked has the accent round it."""

    def __init__(self, shape: str, accent: str) -> None:
        worded = shape in WORDS
        super().__init__(WORDS.get(shape) or SHAPE_NAMES[shape], EACH_TIPS.get(shape) or SHAPE_TIPS[shape], bare=not worded,
                         picture=None if worded else shape_icon(shape), wide=PICTURE.width() + 9)
        self.accent = accent
        self.setCheckable(True)
        if not worded:
            self.setIconSize(PICTURE)

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if self.isChecked():
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(QPen(QColor(self.accent), 1.2))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(0.6, 0.6, -0.6, -0.6), look.RADIUS_SMALL, look.RADIUS_SMALL)


class ArrangePanel(QWidget):
    looked = Signal(object)  # an arrangement to be shown on the map; None: none any more
    chosen = Signal(str)  # one kept
    back_asked = Signal()
    roomed = Signal(int)  # the room between the teams, while its slider moves
    room_kept = Signal()  # and once it is let go

    def __init__(self, owner: QWidget, ahead: Ahead, accent: str) -> None:
        super().__init__(owner, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint | Qt.WindowType.NoDropShadowWindowHint)
        self.setObjectName("canvas-arrange")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)  # for its round corners
        self.ahead = ahead
        column = QVBoxLayout(self)
        column.setContentsMargins(10, 9, 10, 10)
        column.setSpacing(5)
        column.addWidget(self.words("Each team", look.QUIET, 8.8))
        self.each: dict[str, Pick] = {}
        for row in ((SUITS, KEPT), tuple(SHAPE_NAMES)):
            line = QHBoxLayout()
            line.setSpacing(3)
            for shape in row:
                b = self.each[shape] = Pick(shape, accent)
                b.clicked.connect(partial(self.pick_each, shape))
                line.addWidget(b)
            line.addStretch(1)
            column.addLayout(line)
        column.addSpacing(3)
        column.addLayout(self.room_row())
        column.addSpacing(3)
        column.addWidget(self.words("The whole space", look.QUIET, 8.8))
        self.maps = Maps(ahead, self)
        self.maps.looked.connect(self.looked)
        self.maps.chosen.connect(self.keep)
        column.addWidget(self.maps)
        self.pins = QCheckBox("Move the pinned too")
        self.pins.setFont(look.ui_font(9))
        self.pins.setStyleSheet(f"QCheckBox {{ color: {look.TEXT}; spacing: 6px; padding-top: 2px; }}")
        self.pins.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.pins.setToolTip("Off: they stay where you pinned them and their team with them, and the others leave them their place")
        self.pins.toggled.connect(lambda on: self.ahead.ask(along=on) if self.isVisible() else None)
        self.back = ActButton(BACK_WORDS, BACK_TIP, "back", bare=False)
        self.back.clicked.connect(self.go_back)
        last = QHBoxLayout()
        last.addWidget(self.pins)
        last.addStretch(1)
        last.addWidget(self.back)
        column.addLayout(last)

    def room_row(self) -> QVBoxLayout:
        made = QVBoxLayout()
        made.setSpacing(1)
        self.settling = QTimer(self)  # with the keys it is let go a moment after the last one
        self.settling.setSingleShot(True)
        self.settling.setInterval(SAVE_MS)
        self.settling.timeout.connect(self.keep_room)
        self.room = QSlider(Qt.Orientation.Horizontal)
        self.room.setObjectName("canvas-arrange-room")
        self.room.setRange(0, len(ROOMS) - 1)
        self.room.setPageStep(1)
        self.room.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # the arrows are the maps'
        self.room.setStyleSheet(slider_style("#canvas-arrange-room"))
        self.room.setValue(self.ahead.space.room)
        self.room.valueChanged.connect(self.move_room)
        self.room.sliderReleased.connect(self.keep_room)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.room_parts = (self.words(ROOM_ENDS[0], look.MUTED, 9), self.room, self.words(ROOM_ENDS[1], look.MUTED, 9))
        for part in self.room_parts:
            row.addWidget(part, 1 if part is self.room else 0)
        made.addWidget(self.words(ROOM_WORDS, look.QUIET, 8.8))
        made.addLayout(row)
        return made

    def move_room(self, room: int) -> None:
        self.roomed.emit(room)
        if not self.room.isSliderDown():
            self.settling.start()

    def keep_room(self) -> None:
        self.settling.stop()
        self.room_kept.emit()

    @staticmethod
    def words(said: str, colour: str, size: float) -> QLabel:
        label = QLabel(said)
        label.setFont(look.ui_font(size))
        label.setStyleSheet(f"color: {colour};")
        return label

    def open_at(self, room: QRect, over: int, pinned: int, can_go_back: bool) -> None:
        """room: the canvas on the screen; over: how far from its foot the bar's top is. In its right corner, where it
        hides the least of the map."""
        self.ahead.ask(along=self.pins.isChecked() and pinned > 0)
        self.pins.setVisible(pinned > 0)
        self.back.setEnabled(can_go_back)
        self.show_each()
        for part in self.room_parts:
            part.setToolTip(ROOM_TIP if self.ahead.space.arranged_as() else ROOM_NOT_YET)
        self.room.blockSignals(True)
        self.room.setValue(self.ahead.space.room)
        self.room.blockSignals(False)
        self.maps.on = ""
        self.adjustSize()
        screen = self.parentWidget().screen().availableGeometry()
        x, y = room.right() + 1 - self.width() - 12, room.bottom() + 1 - over - self.height() - 8
        self.move(max(screen.left(), min(x, screen.right() + 1 - self.width())), max(screen.top(), min(y, screen.bottom() + 1 - self.height())))
        self.show()
        self.setFocus()

    def show_each(self) -> None:
        for shape, b in self.each.items():
            b.setChecked(shape == self.ahead.each)

    def pick_each(self, shape: str, _checked: bool = False) -> None:
        self.ahead.ask(each=shape)
        self.show_each()
        self.maps.update()

    def keep(self, kind: str) -> None:
        self.chosen.emit(kind)
        self.close()

    def go_back(self) -> None:
        self.back_asked.emit()
        self.close()

    def keyPressEvent(self, event) -> None:
        way = {Qt.Key.Key_Left: (-1, 0), Qt.Key.Key_Right: (1, 0), Qt.Key.Key_Up: (0, -1), Qt.Key.Key_Down: (0, 1)}.get(event.key())
        if way is not None:
            self.maps.step(*way)
        elif event.key() in (Qt.Key.Key_Plus, Qt.Key.Key_Equal, Qt.Key.Key_Minus):
            self.room.setValue(self.room.value() + (-1 if event.key() == Qt.Key.Key_Minus else 1))
        elif event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if self.maps.on:
                self.keep(self.maps.on)
        elif event.key() == Qt.Key.Key_Escape:
            self.close()
        else:
            super().keyPressEvent(event)

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        self.keep_room()
        self.maps.look_at("")

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        listdraw.plate(p, QRectF(self.rect()), look.GROUND, look.EDGE_STRONG)


class ArrangeMenu(Menu):
    """The same in the ground's menu: the arrangements by name, for the teams as last picked in the panel."""

    looked = Signal(object)
    chosen = Signal(str)

    def __init__(self, parent: QWidget | None, ahead: Ahead) -> None:
        super().__init__(parent)
        self.on: str | None = None
        self.kinds = {}
        for kind in WHOLE:
            item = self.act(NAMES[kind], tip=TIPS[kind])
            item.setIcon(whole_icon(kind))
            self.kinds[item] = kind
        self.aboutToShow.connect(ahead.ask)
        self.aboutToHide.connect(lambda: self.look_at(None))
        self.hovered.connect(lambda item: self.look_at(self.kinds.get(item)))
        self.triggered.connect(lambda item: self.chosen.emit(self.kinds[item]) if item in self.kinds else None)

    def look_at(self, kind: str | None) -> None:
        if kind != self.on:
            self.on = kind
            self.looked.emit(kind)

    def leaveEvent(self, event: QEvent) -> None:
        super().leaveEvent(event)
        self.look_at(None)
