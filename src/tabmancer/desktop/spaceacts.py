"""The buttons at a head in Space (spacecanvas.NodeActionPill) and the shapes beside them (spaceshapes.ShapeRow): small
pictures drawn in thin lines, their word and key shown over them the moment the pointer is there; and where the menu
opens so that it hides the least."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field

from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFontMetrics, QIcon, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QLabel, QPushButton, QWidget

from . import look

TALL, SMALL = 24, 26  # a button's height; how wide one is that is only a picture
SIDE = 14.0  # a picture's own square
EDGE, EDGE_ON = look.LINE, look.EDGE_STRONG
MAIN, MAIN_EDGE, MAIN_ON = "#33333c", "#474752", "#41414c"

Line = tuple[tuple[float, float], ...]
LINES: dict[str, tuple[Line, ...]] = {  # in a square of 14; one that ends where it began is closed
    "focus": (((1.5, 2.5), (12.5, 2.5), (12.5, 11.5), (1.5, 11.5), (1.5, 2.5)), ((4, 5.5), (6, 7.3), (4, 9.1)), ((7.8, 9), (10.2, 9))),
    "resume": (((4, 2.5), (4, 11.5), (11, 7), (4, 2.5)),),
    "reply": (((1.5, 2.5), (12.5, 2.5), (12.5, 9.5), (6, 9.5), (3.5, 11.8), (3.5, 9.5), (1.5, 9.5), (1.5, 2.5)),),
    "handover": (((1.5, 4), (5.5, 4), (5.5, 10), (1.5, 10), (1.5, 4)), ((8.5, 2.5), (12.5, 2.5), (12.5, 11.5), (8.5, 11.5)),
                 ((5.5, 7), (11, 7)), ((9.5, 5.5), (11, 7), (9.5, 8.5))),
    "summary": (((2, 3.5), (12, 3.5)), ((2, 7), (12, 7)), ((2, 10.5), (8, 10.5))),
    "introduce": (((1.5, 4.5), (5.5, 4.5), (5.5, 9.5), (1.5, 9.5), (1.5, 4.5)), ((8.5, 4.5), (12.5, 4.5), (12.5, 9.5), (8.5, 9.5), (8.5, 4.5)),
                  ((5.5, 7), (8.5, 7)), ((5, 2.5), (9, 2.5))),
    "arrange": (((6, 6), (8, 6), (8, 8), (6, 8), (6, 6)), *(((x, y), (x + 1, y), (x + 1, y + 1), (x, y + 1), (x, y))
                                                             for x, y in ((6.5, 1.5), (6.5, 11.5), (1.5, 6.5), (11.5, 6.5)))),
    "pin": (((4.5, 1.5), (9.5, 1.5)), ((5.5, 1.5), (5.5, 5.5), (3.5, 8), (10.5, 8), (8.5, 5.5), (8.5, 1.5)), ((7, 8), (7, 12.5))),
    "unlink": (((5, 4), (1.5, 4), (1.5, 10), (5, 10)), ((9, 4), (12.5, 4), (12.5, 10), (9, 10)), ((5.5, 11.5), (8.5, 2.5))),
    "close": (((3, 3), (11, 11)), ((11, 3), (3, 11))),
    "team": (((2, 3), (2, 11), (6.5, 7), (2, 3)), ((7.5, 3), (7.5, 11), (12, 7), (7.5, 3))),
    "back": (((4.5, 2), (1.5, 5), (4.5, 8)), ((1.5, 5), (9.5, 5), (12.5, 8), (9.5, 11), (5, 11))),
    # the menus' own (actmenu)
    "add": (((7, 2.5), (7, 11.5)), ((2.5, 7), (11.5, 7))),
    "edit": (((2, 12), (2.8, 9), (9.5, 2.3), (11.7, 4.5), (5, 11.2), (2, 12)),),
    "bin": (((2, 3.8), (12, 3.8)), ((3.4, 3.8), (4, 12), (10, 12), (10.6, 3.8)), ((5.5, 3.8), (5.5, 2), (8.5, 2), (8.5, 3.8))),
    "hide": (((2, 12), (12, 2)), ((2, 7), (5, 3.8), (9, 3.8)), ((12, 7), (9, 10.2), (5, 10.2))),
    "colour": (((7, 1.5), (10.8, 7), (10.8, 9.8), (8.8, 12.2), (5.2, 12.2), (3.2, 9.8), (3.2, 7), (7, 1.5)),),
    "work": (((1.5, 10), (12.5, 10)), ((3, 10), (3, 6.8), (5, 3.8), (9, 3.8), (11, 6.8), (11, 10)), ((7, 3.8), (7, 6.8))),
    "fit": (((1.5, 4.5), (1.5, 1.5), (4.5, 1.5)), ((9.5, 1.5), (12.5, 1.5), (12.5, 4.5)),
            ((12.5, 9.5), (12.5, 12.5), (9.5, 12.5)), ((4.5, 12.5), (1.5, 12.5), (1.5, 9.5))),
    "tidy": tuple(((x, y), (x + 3, y), (x + 3, y + 3), (x, y + 3), (x, y)) for x in (2, 9) for y in (2, 9)),
    "whole": (((1.5, 1.5), (7.5, 1.5), (7.5, 7.5), (1.5, 7.5), (1.5, 1.5)), ((10, 1.5), (12.5, 1.5), (12.5, 4), (10, 4), (10, 1.5)),
              ((10, 7), (12.5, 7), (12.5, 12.5), (10, 12.5), (10, 7)), ((1.5, 10), (7.5, 10), (7.5, 12.5), (1.5, 12.5), (1.5, 10))),
    "list": (((2, 3), (12, 3)), ((2, 7), (12, 7)), ((2, 11), (12, 11))),
    "tune": (((2, 4), (12, 4)), ((2, 10), (12, 10)), ((5, 2.4), (5, 5.6)), ((9, 8.4), (9, 11.6))),
    "mail": (((1.5, 3), (12.5, 3), (12.5, 11), (1.5, 11), (1.5, 3)), ((1.5, 3.5), (7, 7.5), (12.5, 3.5))),
    "link": (((5, 4), (1.5, 4), (1.5, 10), (5, 10)), ((9, 4), (12.5, 4), (12.5, 10), (9, 10)), ((4.5, 7), (9.5, 7))),
}


def draw_lines(p: QPainter, name: str, middle: QPointF, colour: str) -> None:
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.translate(middle.x() - SIDE / 2, middle.y() - SIDE / 2)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor(colour), 1.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.SquareCap, Qt.PenJoinStyle.MiterJoin))
    for line in LINES[name]:
        points = QPolygonF([QPointF(x, y) for x, y in line])
        if line[0] == line[-1]:
            p.drawPolygon(points)
        else:
            p.drawPolyline(points)
    p.restore()


class Tag(QLabel):
    """What the picture under the pointer is: its word and key, light on dark ground, over the button."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("canvas-act-tag")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setFont(look.ui_font(8.6, bold=True))
        self.setStyleSheet(f"QLabel {{ background: {look.TEXT}; color: {look.GROUND}; border: none;"
                           f" border-radius: {look.RADIUS_SMALL}px; padding: 3px 7px; }}")
        self.over: QWidget | None = None
        self.hide()

    def show_over(self, button: QWidget, words: str) -> None:
        self.over = button
        self.setText(words)
        self.adjustSize()
        room, at = self.parentWidget().rect(), button.mapTo(self.parentWidget(), QPoint(button.width() // 2, 0))
        y = at.y() - self.height() - 5
        if y < 4:
            y = at.y() + button.height() + 5
        self.move(max(4, min(room.width() - self.width() - 4, at.x() - self.width() // 2)), y)
        self.show()
        self.raise_()

    def leave(self, button: QWidget) -> None:
        if self.over is button:
            self.over = None
            self.hide()


class ActButton(QPushButton):
    """A thing to do at a head. bare: only its picture, its word on hover; its text() is the word either way."""

    def __init__(self, word: str, tip: str, lines: str = "", *, key: str = "", kind: str = "", picture: QIcon | None = None,
                 bare: bool = True, wide: int = SMALL) -> None:
        super().__init__(word)
        self.lines, self.key, self.kind, self.picture, self.wide = lines, key, kind, picture, wide
        self.bare, self.colour = bare, ""  # colour: its own, for what it has to say
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setFont(look.ui_font(9.0, bold=kind == "main"))
        self.setToolTip(tip)
        self.setFixedHeight(TALL)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)

    def set_bare(self, bare: bool) -> None:
        if bare != self.bare:
            self.bare = bare
            self.updateGeometry()
            self.update()

    def set_colour(self, colour: str) -> None:
        if colour != self.colour:
            self.colour = colour
            self.setFont(look.ui_font(9.0, bold=self.kind == "main" or bool(colour)))
            self.updateGeometry()
            self.update()

    def sizeHint(self) -> QSize:
        if self.bare:
            return QSize(self.wide, TALL)
        return QSize(QFontMetrics(self.font()).horizontalAdvance(self.text()) + (round(SIDE) + 6 if self.lines else 0) + 20, TALL)

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def said(self) -> str:
        return f"{self.text()} · {self.key}" if self.key else self.text()

    def _tag(self) -> Tag | None:
        """One for all the buttons of a canvas: its own child, over the menu."""
        menu = self.parentWidget()
        while menu is not None and menu.objectName() != "canvas-node-action-pill":
            menu = menu.parentWidget()
        ground = menu.parentWidget() if menu is not None else None
        if ground is None:
            return None
        return ground.findChild(Tag, options=Qt.FindChildOption.FindDirectChildrenOnly) or Tag(ground)

    def event(self, event) -> bool:
        kind = event.type()
        if self.bare and kind in (QEvent.Type.Enter, QEvent.Type.Leave, QEvent.Type.Hide) and (tag := self._tag()) is not None:
            if kind == QEvent.Type.Enter:
                tag.show_over(self, self.said())
            else:
                tag.leave(self)
        return super().event(event)

    def paintEvent(self, event) -> None:
        on, able = self.underMouse() and self.isEnabled(), self.isEnabled()
        main = self.kind == "main"
        ground = (MAIN_ON if on or self.isDown() else MAIN) if main else look.LIFTED if on or self.isDown() else look.RAISED
        edge = (EDGE_ON if on else MAIN_EDGE) if main else EDGE_ON if on else EDGE
        ink = self.colour or (look.MUTED if self.kind == "danger" else look.TEXT)
        if not able:
            ink = look.DIM
        elif on and self.kind == "danger":
            ink = look.RED
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(edge), 1.0))
        p.setBrush(QColor(ground))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), look.RADIUS_SMALL, look.RADIUS_SMALL)
        middle = QPointF(self.width() / 2, self.height() / 2)
        if self.picture is not None:
            size = self.iconSize()
            self.picture.paint(p, QRect(round(middle.x() - size.width() / 2), round(middle.y() - size.height() / 2), size.width(), size.height()))
        elif self.bare:
            draw_lines(p, self.lines, middle, ink)
        else:
            wide = QFontMetrics(self.font()).horizontalAdvance(self.text())
            x = middle.x() - (wide + (SIDE + 6 if self.lines else 0)) / 2
            if self.lines:
                draw_lines(p, self.lines, QPointF(x + SIDE / 2, middle.y()), ink)
                x += SIDE + 6
            p.setPen(QColor(ink))
            p.setFont(self.font())
            p.drawText(QRectF(x, 0, wide + 4, self.height()), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.text())
        p.end()


# --- where the menu opens ---------------------------------------------------------------------------------------


@dataclass
class Ground:
    """What is to be seen round a head, on the canvas."""

    head: QRectF  # the head itself, with what stands over it (its bar of context, its question)
    words: QRectF  # its name and the line under it
    heads: list[QRectF] = field(default_factory=list)  # the others, their names, the teams' names, questions
    links: list[QPointF] = field(default_factory=list)  # a spot every LINK_STEP pixels along every link
    told: bool = False  # whether the head's own line says what it does
    asks: bool = False  # it waits for you
    says: str = ""  # what is written at it
    crowd: bool = False  # so many round it that more spots are worth a look
    faces: list[QRectF] = field(default_factory=list)  # the other heads: none is to be passed on the way to the menu


LINK_STEP = 8.0
GAP = 6
FREE, FREE_MOST = 99, 125.0  # best_way's number for a spot found between the others, and how far off its head, in pixels


def spots(ground: Ground, w: int, h: int) -> list[tuple[float, float]]:
    """Where the menu's corner could be, the best liked first: over the head, under its words, beside it."""
    head, x = ground.head, ground.head.center().x()
    low = max(head.bottom(), ground.words.bottom()) + GAP
    up, across = head.top() - h - GAP, (x - w / 2, x - 14, x - w + 14, x - 0.27 * w, x - 0.73 * w)
    side = max(head.right(), ground.words.right()) + GAP + 2, min(head.left(), ground.words.left()) - w - GAP - 2
    out = [*((left, up) for left in across), *((left, low) for left in across),
           *((left, head.center().y() - h / 2) for left in side)]
    if ground.crowd:  # a little farther off, and between those
        out += [(x - w * share, top) for top in (up - 14, low + 10) for share in (0.5, 0.06, 0.94, 0.27, 0.73)]
        out += [(left + way * more, head.center().y() - h * share) for left, way in zip(side, (1, -1), strict=True) for more in (0, 16)
                for share in (0.1, 0.9)]
    return out


def hidden(box: tuple[float, float, float, float], ground: Ground, others: list[tuple[float, float, float, float]],
           links: list[tuple[float, float]], least: float = math.inf) -> float:
    """How much of what is there a menu here (left, top, right, bottom) would hide: its own head and words first of all,
    then the others', then links. Not counted on once it is more than least."""
    x0, y0, x1, y1 = box

    def under(other: tuple[float, float, float, float]) -> float:
        return max(0.0, min(x1, other[2]) - max(x0, other[0])) * max(0.0, min(y1, other[3]) - max(y0, other[1]))

    own = under(edges(ground.head)) + under(edges(ground.words))
    cost = 20.0 * own + (4000.0 if own > 1.0 else 0.0)
    for other in others:
        if other[0] < x1 and x0 < other[2] and other[1] < y1 and y0 < other[3]:
            much = under(other)
            cost += much + (250.0 if much > 1.0 else 0.0)
    if cost < least:
        cost += 45.0 * sum(x0 <= x <= x1 and y0 <= y <= y1 for x, y in links)
    return cost


def edges(box: QRectF) -> tuple[float, float, float, float]:
    return box.left(), box.top(), box.right(), box.bottom()


def free_way(ground: Ground, w: int, h: int, room: QRect, sky: tuple[int, int] | None, now: QPoint | None = None) -> QPoint | None:
    """The nearest spot to a crowded head where a menu hides no face and no word, and is reached past nobody's face; None:
    there is none. now: where it is, and stays while that is one."""
    left, top, right, bottom = edges(ground.head)
    x_of, y_of = (left + right) / 2, (top + bottom) / 2
    low, high = (room.left(), room.right() + 1) if sky is None else (max(room.left(), sky[0]), min(room.right() + 1, sky[1]))
    reach = left - w - FREE_MOST, top - h - FREE_MOST, right + w + FREE_MOST, bottom + h + FREE_MOST
    there = [box for box in {edges(one) for one in (*ground.heads, ground.head, ground.words)}
             if box[0] < reach[2] and reach[0] < box[2] and box[1] < reach[3] and reach[1] < box[3]]
    faces = [edges(face) for face in ground.faces]

    def off(x: float, y: float) -> tuple[float, float]:
        """From the head's middle to the nearest of a menu there."""
        return max(x, min(x_of, x + w)) - x_of, max(y, min(y_of, y + h)) - y_of

    def good(x: float, y: float) -> bool:
        if x < low or x + w > high or y < room.top() or y + h > room.bottom() + 1:
            return False
        if any(box[0] < x + w and x < box[2] and box[1] < y + h and y < box[3] for box in there):
            return False
        dx, dy = off(x, y)
        far = math.hypot(dx, dy)
        way = [(x_of + dx * i / 12, y_of + dy * i / 12) for i in range(13)]
        return far <= FREE_MOST + (right - left) / 2 and not any(
            face[0] <= px <= face[2] and face[1] <= py <= face[3] for px, py in way for face in faces)

    if now is not None and good(now.x(), now.y()):
        return now
    across = {x_of - w / 2, *(math.ceil(box[2]) + 2 for box in there), *(math.floor(box[0]) - w - 2 for box in there)}
    down = {y_of - h / 2, *(math.ceil(box[3]) + 2 for box in there), *(math.floor(box[1]) - h - 2 for box in there)}
    ways = sorted((math.hypot(*off(round(x), round(y))), round(x), round(y)) for x in across for y in down)
    return next((QPoint(x, y) for _, x, y in ways if good(x, y)), None)


def best_way(ground: Ground, w: int, h: int, room: QRect, sky: tuple[int, int] | None, keep: int = -1,
             now: QPoint | None = None) -> tuple[int, QPoint]:
    """Which of its spots hides the least, and where that is: whole inside the room, and between the side panels where the
    head is. keep: the one it is at now, held unless another is much better: a reading must not send it round the head.
    In a crowd where each of them hides somebody, a free one a little farther off (free_way; FREE); now: where that is."""
    if keep == FREE and ground.crowd and now is not None and free_way(ground, w, h, room, sky, now) == now:
        return FREE, now
    best, least = (0, QPoint()), math.inf
    x_of = ground.head.center().x()
    others, links = [edges(box) for box in ground.heads], [(spot.x(), spot.y()) for spot in ground.links]
    for way, (x, y) in enumerate(spots(ground, w, h)):
        x = max(room.left(), min(room.right() + 1 - w, x))
        if sky is not None and w <= sky[1] - sky[0] and sky[0] - 20 <= x_of <= sky[1] + 20:
            x = max(sky[0], min(sky[1] - w, x))
        y = max(room.top(), min(room.bottom() + 1 - h, y))
        more = 25.0 * way - (1500.0 if way == keep else 0.0)
        cost = hidden((x, y, x + w, y + h), ground, others, links, least - more) + more
        if cost < least:
            best, least = (way, QPoint(round(x), round(y))), cost
    if ground.crowd:
        x, y = best[1].x(), best[1].y()
        if any(box[0] < x + w and x < box[2] and box[1] < y + h and y < box[3] for box in others) and (
                spot := free_way(ground, w, h, room, sky)) is not None:
            return FREE, spot
    return best


def boxed(boxes: Sequence[QRectF]) -> QRectF:
    out = QRectF()
    for box in boxes:
        out = out.united(box)
    return out
