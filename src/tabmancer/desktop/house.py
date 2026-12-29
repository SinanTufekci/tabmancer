"""The one frame of tabmancer's small windows (House): a title line with Bit at its end, what the window holds, and a
foot that says what will happen now, with the buttons that do it, each naming its key. It stands without a title bar
of its own over the darkened window (Veil).

What it holds is made of a few parts, so that a tick, a row and a field look and work the same in every window:
Rows (real columns, ticks and the sessions' faces, drawn; keys and clicks), Pick (one of a few words), Field, entry
and page."""

from __future__ import annotations

import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass

from PySide6.QtCore import QEvent, QModelIndex, QObject, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QFontMetricsF,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QStandardItem,
    QStandardItemModel,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractItemView,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListView,
    QSizePolicy,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from .. import bitmoves
from ..backgroundwords import CONFIRM_SECONDS
from ..sessions import Session
from . import bitfine, bitpet, faces, look, poses, teamgraph
from .formparts import screen_room
from .listrows import state_of
from .loading import hue_of
from .paint import mixed, tinted

ROW = Qt.ItemDataRole.UserRole + 1  # a row's Line
SIDE, GAP = 20, 10  # the window's own margins; between its cards
TICKED, EDGE = "#e8e8ec", "#33333b"
START_INK, START_KEY = "#1a0f0a", "#5e2d1c"  # on the orange button: its words, its key
DARK = 190  # of 255: how dark the window behind it goes
TICK_WIDE, FACE_WIDE = 25, 32  # what a tick and a face take before a row's first column
FRAME_MS = 66  # Bit in the corner


# --- Drawing ----------------------------------------------------------------------------------------------


def say(p: QPainter, x: float, middle: float, words: str, ink: str, size: float = 9.6, bold: bool = False, *,
        mono: bool = False, room: float = 1e9, right: bool = False,
        cut: Qt.TextElideMode = Qt.TextElideMode.ElideRight) -> float:
    """Words on one line round `middle`, cut to `room` with '…'; how wide they came. right: they end at x."""
    font = look.font(size, bold) if mono else look.ui_font(size, bold)
    metrics = QFontMetricsF(font)
    if metrics.horizontalAdvance(words) > room:
        words = metrics.elidedText(words, cut, max(0.0, room))
    wide = metrics.horizontalAdvance(words)
    p.setFont(font)
    p.setPen(QColor(ink))
    p.drawText(QPointF(round(x - wide if right else x), round(middle + (metrics.ascent() - metrics.descent()) / 2)),
               words)
    return wide


def box(p: QPainter, r: QRectF, fill: str, edge: str = "", radius: float = look.RADIUS) -> None:
    p.setPen(QPen(QColor(edge), 1) if edge else Qt.PenStyle.NoPen)
    p.setBrush(QColor(fill) if fill else Qt.BrushStyle.NoBrush)
    p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5) if edge else r, radius, radius)


def tick(p: QPainter, at: QPointF, on: bool, *, one: bool = False, off: bool = False) -> None:
    """A box ticked or not; one: a round one, for one of several. off: not to be changed now."""
    ink = look.DIM if off else TICKED
    if one:
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(ink if on else look.DIM), 1.4))
        p.drawEllipse(at, 6, 6)
        if on:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(ink))
            p.drawEllipse(at, 3, 3)
        return
    r = QRectF(at.x() - 6.5, at.y() - 6.5, 13, 13)
    box(p, r, ink if on else "", "" if on else look.DIM, look.RADIUS_SMALL)
    if on:
        p.setPen(QPen(QColor(look.GROUND), 1.9, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                      Qt.PenJoinStyle.RoundJoin))
        p.setBrush(Qt.BrushStyle.NoBrush)
        path = QPainterPath(QPointF(r.x() + 3.2, r.y() + 6.8))
        path.lineTo(r.x() + 5.7, r.y() + 9.2)
        path.lineTo(r.x() + 9.9, r.y() + 4.1)
        p.drawPath(path)


@dataclass(frozen=True)
class Face:
    """A session's or a member's head, still."""

    cli: str = "claude"
    tint: str = "#59b6d9"
    state: str = "waiting"
    lead: bool = False
    key: str = ""  # whose it is, for the marks of its own (facemarks): "team/member" or a session's id


def face_of(session: Session, tint: str = "", lead: bool = False) -> Face:
    """A session's own face, as the List shows it; tint: its team's colour, else its project's."""
    return Face(session.cli, tint or hue_of(session.project), state_of(session), lead, session.session_id)


def head(p: QPainter, at: QPointF, r: float, face: Face) -> None:
    pose = poses.still(face.state, r)
    faces.head(p, at, r, face.cli, face.tint, face.state, 255, lead=face.lead, seen=r, q=pose, key=face.key)
    faces.eyes(p, at, r, face.state, 255, key=face.key, seen=r, q=pose)


# --- Rows -------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Cell:
    words: str
    ink: str = look.TEXT
    bold: bool = False
    mono: bool = False
    share: float | None = None  # a bar before the words: how full, 0 to 1


@dataclass(frozen=True)
class Col:
    """A column: wide pixels, or 0 for what is left (several of them share it)."""

    title: str = ""
    wide: int = 0
    right: bool = False


@dataclass(frozen=True)
class Line:
    key: str
    cells: tuple[Cell | str, ...]
    sub: str = ""  # a second, quieter line
    on: bool | None = None  # ticked, not ticked; None: no tick at all
    face: Face | None = None
    off: bool = False  # shown, but not to be ticked or chosen

    def words(self) -> str:
        """All of it in words, for a screen reader."""
        cells = [cell.words if isinstance(cell, Cell) else cell for cell in self.cells]
        ticked = {True: "ticked", False: "not ticked", None: ""}[self.on]
        return ", ".join(part for part in (*cells, self.sub, ticked) if part)


class Drawn(QStyledItemDelegate):
    """A row as it is drawn: picked, its tick, its face, its cells in their columns, its second line."""

    BAR = 40.0  # a share's bar

    def __init__(self, rows: Rows) -> None:
        super().__init__(rows)
        self.rows = rows

    def sizeHint(self, _option: QStyleOptionViewItem, index: QModelIndex) -> QSize:
        return QSize(10, Rows.TWO_LINES if index.data(ROW).sub else self.rows.tall)

    def paint(self, p: QPainter, option: QStyleOptionViewItem, index: QModelIndex) -> None:
        line: Line = index.data(ROW)
        rows = self.rows
        r = QRectF(option.rect).adjusted(0, 1, 0, -1)
        picked = bool(option.state & QStyle.StateFlag.State_Selected)
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if picked or option.state & QStyle.StateFlag.State_MouseOver:
            box(p, r, look.RAISED if picked else look.HOVER, "", look.RADIUS_SMALL)
        if picked:
            edge = QColor(rows.accent if rows.hasFocus() else look.EDGE_STRONG)
            p.fillRect(QRectF(r.x(), r.y() + 5, 2.5, r.height() - 10), edge)
        x, middle = r.x() + rows.INSET, r.center().y()
        first = middle - 9 if line.sub else middle
        if line.on is not None:
            tick(p, QPointF(x + 6.5, first), line.on, one=rows.one, off=line.off)
            x += TICK_WIDE
        if line.face is not None:
            head(p, QPointF(x + 11, middle), 11 if line.sub else 10, line.face)
            x += FACE_WIDE
        for col, cell, (left, wide) in zip(rows.cols, line.cells, rows.places(x), strict=False):
            self.cell(p, cell if isinstance(cell, Cell) else Cell(cell), col, left, wide, first, line.off)
        if line.sub:
            say(p, x, middle + 10, line.sub, look.DIM if line.off else look.QUIET, 9.2, room=r.right() - x - 12)
        p.restore()

    def cell(self, p: QPainter, cell: Cell, col: Col, left: float, wide: float, middle: float, off: bool) -> None:
        ink = look.DIM if off else cell.ink
        if cell.share is not None:
            p.fillRect(QRectF(left, middle - 2, self.BAR, 4), QColor(look.TRACK))
            p.fillRect(QRectF(left, middle - 2, self.BAR * min(1.0, max(0.0, cell.share)), 4), QColor(ink))
            left, wide = left + self.BAR + 8, wide - self.BAR - 8
        say(p, left + wide if col.right else left, middle, cell.words, ink, 9.2 if cell.mono else 9.8, cell.bold,
            mono=cell.mono, room=wide, right=col.right)


class Rows(QListView):
    """Rows in real columns: ↑↓ pick, round the list, Space or a click on the tick ticks, Enter or a double click chooses; any other
    key is the window's. More than `most` of them scroll here, so that the window stays on its screen.
    one: round ticks, one of them on; a click anywhere on such a row ticks it.
    whole: the same with several ticks, and a double click there is two clicks: it chooses nothing."""

    ticked = Signal(str)
    chosen = Signal(str)
    picked = Signal(str)
    TWO_LINES = 48
    INSET = 14  # before a row's tick
    BETWEEN = 14  # two columns
    MOVES = (Qt.Key.Key_Up, Qt.Key.Key_Down, Qt.Key.Key_Home, Qt.Key.Key_End, Qt.Key.Key_PageUp, Qt.Key.Key_PageDown)

    def __init__(self, cols: Iterable[Col], accent: str, *, one: bool = False, whole: bool = False, most: int = 9,
                 tall: int = 32) -> None:
        super().__init__()
        self.whole = whole
        self.cols, self.accent, self.one, self.most, self.tall = tuple(cols), accent, one, most, tall
        self.setModel(QStandardItemModel(self))
        self.setItemDelegate(Drawn(self))
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setMouseTracking(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setStyleSheet("QListView { background: transparent; outline: none; }" + scroll_qss())
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.selectionModel().currentChanged.connect(self.moved)

    def moved(self, now: QModelIndex, _was: QModelIndex) -> None:
        if now.isValid():
            self.picked.emit(now.data(ROW).key)

    def fill(self, lines: Iterable[Line]) -> None:
        """These rows; the picked one stays picked, by its key, else the one now in its place."""
        was, at = self.line(), max(0, self.currentIndex().row())
        lines = list(lines)
        model = self.model()
        self.selectionModel().blockSignals(True)
        model.clear()
        for line in lines:
            item = QStandardItem(line.words())
            item.setData(line, ROW)
            model.appendRow(item)
        if lines:
            again = next((i for i, line in enumerate(lines) if was is not None and line.key == was.key), None)
            self.setCurrentIndex(model.index(min(at, len(lines) - 1) if again is None else again, 0))
        self.selectionModel().blockSignals(False)
        now = self.line()
        if now is not None and (was is None or now.key != was.key):
            self.picked.emit(now.key)
        self.show_most(self.most)
        self.viewport().update()

    def show_most(self, most: int) -> None:
        """So many rows in sight at the most; the others scroll."""
        shown = range(min(most, self.model().rowCount()))
        self.setFixedHeight(sum(self.sizeHintForRow(i) for i in shown) + 2)
        self.scrollTo(self.currentIndex())

    def lines(self) -> list[Line]:
        return [self.model().index(i, 0).data(ROW) for i in range(self.model().rowCount())]

    def line(self) -> Line | None:
        return self.currentIndex().data(ROW) if self.currentIndex().isValid() else None

    def go_to(self, key: str) -> None:
        for i, line in enumerate(self.lines()):
            if line.key == key:
                self.setCurrentIndex(self.model().index(i, 0))

    def places(self, x: float) -> list[tuple[float, float]]:
        """Where each column stands and how wide it is, its first one from x on."""
        gaps = self.BETWEEN * (len(self.cols) - 1)
        left = self.viewport().width() - x - 12 - gaps - sum(col.wide for col in self.cols)
        share = max(0.0, left / max(1, sum(not col.wide for col in self.cols)))
        out = []
        for col in self.cols:
            wide = col.wide or share
            out.append((x, wide))
            x += wide + self.BETWEEN
        return out

    def keyPressEvent(self, event: QKeyEvent) -> None:
        line, key = self.line(), event.key()
        ends = {Qt.Key.Key_Up: 0, Qt.Key.Key_Down: self.model().rowCount() - 1}
        if line is not None and self.currentIndex().row() == ends.get(key):  # round the list
            self.setCurrentIndex(self.model().index(ends[Qt.Key.Key_Down] - ends[key], 0))
        elif key in self.MOVES:
            super().keyPressEvent(event)
        elif event.isAutoRepeat() and key in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            event.accept()  # held down: one press, not the answer to what the first one asks
        elif line is not None and not line.off and line.on is not None and key == Qt.Key.Key_Space:
            self.ticked.emit(line.key)
        elif line is not None and not line.off and key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.chosen.emit(line.key)
        else:
            event.ignore()

    def line_at(self, event: QMouseEvent) -> Line | None:
        index = self.indexAt(event.position().toPoint())
        return index.data(ROW) if index.isValid() and event.button() == Qt.MouseButton.LeftButton else None

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        super().mouseReleaseEvent(event)
        line = self.line_at(event)
        on_tick = event.position().x() < self.INSET + TICK_WIDE - 3
        if line is not None and line.on is not None and not line.off and (self.one or self.whole or on_tick):
            self.ticked.emit(line.key)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        line = self.line_at(event)
        if line is not None and not line.off and not self.whole:
            self.chosen.emit(line.key)


class Titles(QWidget):
    """The columns' names over their rows, each exactly over its column. before: what stands before the first one, a
    tick or a face (TICK_WIDE, FACE_WIDE)."""

    def __init__(self, rows: Rows, before: int) -> None:
        super().__init__()
        self.rows, self.before = rows, before
        self.setFixedHeight(20)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        for col, (x, wide) in zip(self.rows.cols, self.rows.places(Rows.INSET + self.before), strict=True):
            say(p, x + wide if col.right else x, 10, col.title, look.DIM, 8.8, room=wide, right=col.right)
        p.end()


# --- Fields -----------------------------------------------------------------------------------------------


class Pick(QWidget):
    """One of a few words, side by side: a click or ←→ picks; the picked one edged in the accent. Too many for the
    width go on in the next line."""

    changed = Signal(str)
    HIGH, APART, DOWN = 28, 6, 34

    def __init__(self, choices: Iterable[tuple[str, str]], value: str, accent: str = look.ACCENT) -> None:
        super().__init__()
        self.choices, self.value, self.accent = list(choices), value, accent
        self.hot: str | None = None  # the one under the pointer; '' may be a choice's own key
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(self.HIGH)
        self.tell()

    def tell(self) -> None:
        self.setAccessibleDescription(next((words for key, words in self.choices if key == self.value), ""))

    def places(self) -> list[tuple[str, str, QRectF]]:
        metrics = QFontMetricsF(look.ui_font(9.6, bold=True))
        x, y, out = 0.0, 0.0, []
        for key, words in self.choices:
            wide = round(metrics.horizontalAdvance(words)) + 24
            if x and x + wide > self.width():
                x, y = 0.0, y + self.DOWN
            out.append((key, words, QRectF(x, y, wide, self.HIGH)))
            x += wide + self.APART
        return out

    def resizeEvent(self, _event) -> None:
        self.setFixedHeight(round(self.places()[-1][2].bottom()) if self.choices else 0)

    def pick(self, key: str) -> None:
        if key != self.value:
            self.value = key
            self.tell()
            self.update()
            self.changed.emit(key)

    def at(self, spot: QPointF) -> str | None:
        return next((key for key, _, r in self.places() if r.contains(spot)), None)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        key = self.at(event.position())
        if key is not None:
            self.pick(key)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        hot = self.at(event.position())
        if hot != self.hot:
            self.hot = hot
            self.update()

    def leaveEvent(self, _event) -> None:
        self.hot = None
        self.update()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        step = {Qt.Key.Key_Left: -1, Qt.Key.Key_Right: 1}.get(event.key())
        keys = [key for key, _ in self.choices]
        if step is None or not keys:
            event.ignore()
            return
        self.pick(keys[(keys.index(self.value) + step) % len(keys)] if self.value in keys else keys[0])

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        for key, words, r in self.places():
            on, lit = key == self.value, key in (self.value, self.hot)
            box(p, r, look.LIFTED if lit else look.RAISED, self.accent if on else look.LINE, look.RADIUS_SMALL)
            say(p, r.x() + 12, r.center().y(), words, look.TEXT if lit else look.QUIET, 9.6, on)
        if self.hasFocus():
            for key, _, r in self.places():
                if key == self.value:
                    p.fillRect(QRectF(r.x() + 12, r.bottom() - 4, r.width() - 24, 1), QColor(look.QUIET))
        p.end()


class Field(QWidget):
    """A name, and beside it what is filled in or picked; under that a quiet word (say), or what is wrong (wrong)."""

    def __init__(self, name: str, *holds: QWidget, about: str = "", wide: int = 118) -> None:
        super().__init__()
        line = QHBoxLayout(self)
        line.setContentsMargins(9, 3, 9, 3)
        line.setSpacing(8)
        named = words(name, look.QUIET)
        named.setFixedWidth(wide)
        named.setMinimumHeight(Pick.HIGH)
        named.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        line.addWidget(named, 0, Qt.AlignmentFlag.AlignTop)
        right = QVBoxLayout()
        right.setSpacing(3)
        line.addLayout(right, 1)
        beside = QHBoxLayout()
        beside.setSpacing(8)
        right.addLayout(beside)
        for held in holds:
            held.setAccessibleName(name)
            fixed = held.sizePolicy().horizontalPolicy() == QSizePolicy.Policy.Fixed
            beside.addWidget(held, 0 if fixed else 1)
        self.about = words("", look.QUIET, 9)
        right.addWidget(self.about)
        self.say(about)

    def say(self, text: str, ink: str = look.QUIET) -> None:
        self.about.setText(text)
        self.about.setStyleSheet(f"color:{ink}; background:transparent;")
        self.about.setVisible(bool(text))

    def wrong(self, text: str) -> None:
        self.say(text, look.RED)


def scroll_qss() -> str:
    """A thin scroll bar, as every list and page in these windows has."""
    return (
        "QScrollBar:vertical { background:transparent; width:8px; margin:2px; }"
        f"QScrollBar::handle:vertical {{ background:{look.EDGE_STRONG}; border-radius:2px; min-height:24px; }}"
        "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height:0; }"
        "QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background:none; }"
    )


def words(text: str = "", ink: str = look.QUIET, size: float = 9.6, bold: bool = False, *, wrap: bool = True) -> QLabel:
    out = QLabel(text)
    out.setTextFormat(Qt.TextFormat.PlainText)
    out.setFont(look.ui_font(size, bold))
    out.setStyleSheet(f"color:{ink}; background:transparent;")
    out.setWordWrap(wrap)
    return out


def entry(text: str = "", hint: str = "", *, mono: bool = False, wide: int = 0, accent: str = look.ACCENT) -> QLineEdit:
    """A line to type in."""
    out = QLineEdit(text)
    out.setPlaceholderText(hint)
    out.setFont(look.font(9.2) if mono else look.ui_font(9.8))
    out.setFixedHeight(Pick.HIGH)
    out.setStyleSheet(f"QLineEdit {{ color:{look.TEXT}; background:{look.GROUND}; border:1px solid {look.LINE};"
                      f" border-radius:{look.RADIUS_SMALL}px; padding:0 8px; }}"
                      f"QLineEdit:focus {{ border-color:{accent}; }}")
    if wide:
        out.setFixedWidth(wide)
    return out


def page(text: str = "", *, edit: bool = False, html: bool = False, high: int = 0, mono: bool = False,
         accent: str = look.ACCENT) -> QTextEdit:
    """A page of words, to read or (edit) to change; Tab goes on to the next thing."""
    out = QTextEdit()
    if html:
        out.setHtml(text)
    else:
        out.setPlainText(text)
    out.setReadOnly(not edit)
    out.setTabChangesFocus(True)
    out.setAcceptRichText(False)
    out.setFont(look.font(9.2) if mono else look.ui_font(9.8))
    out.setFrameShape(QFrame.Shape.NoFrame)
    out.document().setDocumentMargin(8)
    focus = f"QTextEdit:focus {{ border-color:{accent}; }}" if edit else ""
    out.setStyleSheet(f"QTextEdit {{ color:{look.TEXT}; background:{look.GROUND}; border:1px solid {look.LINE};"
                      f" border-radius:{look.RADIUS_SMALL}px; }}{focus}{scroll_qss()}")
    if high:
        out.setFixedHeight(high)
    return out


# --- The frame --------------------------------------------------------------------------------------------


class Act(QAbstractButton):
    """A button that names its key: 'Open  Enter'. kind: start (the one in the accent), danger (red words), plain."""

    def __init__(self, text: str, key: str = "", kind: str = "plain", accent: str = look.ACCENT) -> None:
        super().__init__()
        self.kind, self.key, self.accent = kind, key, accent
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # the keys are the window's: Enter is what the start button says
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setText(text)

    def setText(self, text: str) -> None:
        super().setText(text)
        self.setAccessibleName(f"{text}, {self.key}" if self.key else text)
        self.updateGeometry()
        self.update()

    def sizeHint(self) -> QSize:
        wide = QFontMetricsF(look.ui_font(9.8, bold=True)).horizontalAdvance(self.text())
        if self.key:
            wide += 8 + QFontMetricsF(look.ui_font(8.8)).horizontalAdvance(self.key)
        return QSize(round(wide) + 32, 32)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        """A double click is one click: its second half would answer the question its first one asks (Twice)."""
        event.accept()

    def enterEvent(self, _event) -> None:
        self.update()

    def leaveEvent(self, _event) -> None:
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r, start, hot = QRectF(self.rect()), self.kind == "start", self.underMouse()
        if not self.isEnabled():
            fill, ink, quiet = look.CARD, look.DIM, look.DIM
        elif start:
            fill, ink, quiet = mixed(self.accent, "#ffffff", 0.12).name() if hot else self.accent, START_INK, START_KEY
        else:
            fill = look.LIFTED if hot else look.RAISED
            ink, quiet = look.RED if self.kind == "danger" else look.TEXT, look.QUIET
        box(p, r, fill, "" if start and self.isEnabled() else look.LINE, look.RADIUS_SMALL)
        middle = r.center().y() + self.isDown()
        x = 24 + say(p, 16, middle, self.text(), ink, 9.8, bold=True)
        if self.key:
            say(p, x, middle, self.key, quiet, 8.8)
        p.end()


class Twice(QObject):
    """What cannot be undone, asked in one way in every window: the first press turns the button into its own question
    ('Really delete X?') and the foot says, in amber, what goes and what stays; the same again within CONFIRM_SECONDS
    does it. Another row (back), or the time, takes the question back.

    ask: the question, '' when there is nothing to do; says: the foot's words meanwhile; do: what it does; rest: draws
    the button and the foot as they are otherwise; harmless: nothing is lost by it now, so it is done at once."""

    def __init__(self, house: House, act: Act, ask: Callable[[], str], says: Callable[[], str], do: Callable[[], object],
                 rest: Callable[[], object], harmless: Callable[[], bool] = lambda: False) -> None:
        super().__init__(house)
        self.house, self.act, self.ask, self.says, self.do, self.rest = house, act, ask, says, do, rest
        self.harmless, self.armed, self.kind = harmless, False, act.kind
        self.clock = QTimer(self)
        self.clock.setSingleShot(True)
        self.clock.setInterval(CONFIRM_SECONDS * 1000)
        self.clock.timeout.connect(self.back)
        act.clicked.connect(self.press)

    def by_key(self, event: QKeyEvent) -> None:
        """Its key: a held one comes again by itself after half a second, and that is no second press.
        With its button off it does nothing, as a click there."""
        if self.act.isEnabled() and not event.isAutoRepeat():
            self.press()

    def press(self) -> None:
        """A click on the button, or its key (by_key)."""
        if self.armed:
            self.disarm()
            self.do()
        elif self.harmless():
            self.do()
        elif question := self.ask():
            self.armed, self.act.kind = True, "danger"
            self.act.setText(question)
            self.house.tell(self.says(), look.AMBER)
            self.clock.start()

    def disarm(self) -> None:
        self.armed, self.act.kind = False, self.kind
        self.clock.stop()

    def back(self) -> None:
        if self.armed:
            self.disarm()
            self.rest()


class Bit(QWidget):
    """Bit at the end of the title line, doing what the window is about; with motion off one picture of it."""

    SIZE = 0.8

    def __init__(self, move: str) -> None:
        super().__init__()
        self.move_of, self.began = move, time.monotonic()
        self.setFixedSize(round(74 * self.SIZE), round(56 * self.SIZE))
        self.clock = QTimer(self)
        self.clock.setInterval(FRAME_MS)
        self.clock.timeout.connect(self.update)

    def do(self, move: str) -> None:
        """Another move, from its beginning."""
        if move != self.move_of:
            self.move_of, self.began = move, time.monotonic()
            self.update()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if (pet := bitpet.host_of(self)) is not None:
            pet.lend(self)  # one Bit: it is in here now
        if teamgraph.motion() != "off":
            self.clock.start()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        self.clock.stop()
        if (pet := bitpet.host_of(self)) is not None:
            pet.give_back(self)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.translate(self.width() / 2, self.height() - 2)
        beat = int((time.monotonic() - self.began) * 30) if self.clock.isActive() else 0
        bitfine.paint(p, bitmoves.frame(self.move_of, bitmoves.Context(beat)), self.SIZE, shadow=False, beat=beat)
        p.end()


class Card(QFrame):
    """A box in the window: a title and a quiet word on it, then what it holds."""

    def __init__(self, title: str = "", about: str = "") -> None:
        super().__init__()
        self.setObjectName("house-card")
        self.setStyleSheet(f"QFrame#house-card {{ background:{look.CARD}; border:1px solid {look.LINE};"
                           f" border-radius:{look.RADIUS}px; }}")
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(5, 5, 5, 5)
        self.box.setSpacing(2)
        self.top = QHBoxLayout()
        self.title = words(title, look.TEXT, 10, bold=True, wrap=False)
        self.about = words(about, look.QUIET, 9.2, wrap=False)
        if title:
            self.top.setContentsMargins(8, 4, 8, 2)
            self.top.setSpacing(8)
            self.top.addWidget(self.title)
            self.top.addWidget(self.about)
            self.top.addStretch(1)
            self.box.addLayout(self.top)

    def add(self, widget: QWidget, stretch: int = 0) -> QWidget:
        self.box.addWidget(widget, stretch)
        return widget

    def rows(self, rows: Rows, before: int = 0) -> Rows:
        """Rows with their columns' names over them; before: what stands before the first one (a tick, a face)."""
        if any(col.title for col in rows.cols):
            self.add(Titles(rows, before))
        self.add(rows)
        return rows


class Veil(QWidget):
    """Over the window while one of these stands on it: darkened, and still under the pointer."""

    def __init__(self, window: QWidget) -> None:
        super().__init__(window)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        window.installEventFilter(self)
        self.setGeometry(window.rect())

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.Resize and watched is self.parent():
            self.setGeometry(self.parentWidget().rect())
        return super().eventFilter(watched, event)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.fillRect(self.rect(), tinted("#050506", DARK))
        p.end()


class House(QDialog):
    """The frame: its title and what it is about, Bit; the body (add); the foot: what will happen now (tell) over the
    keys, and the buttons at the right (act). Window-modal, never waited on; Esc closes it."""

    def __init__(self, parent: QWidget | None, title: str, about: str = "", *, bit: str = "", wide: int = 720,
                 accent: str = look.ACCENT) -> None:
        super().__init__(parent)
        self.accent, self.wide, self.veil = accent, wide, None
        self.setWindowTitle(title)
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint)
        self.setObjectName("house")
        self.setStyleSheet(f"QDialog#house {{ background:{look.GROUND}; border:1px solid {EDGE}; }}")
        inside = QVBoxLayout(self)
        inside.setContentsMargins(SIDE, 14, SIDE, 14)
        inside.setSpacing(GAP)
        top = QHBoxLayout()
        top.setSpacing(10)
        self.title = words(title, look.TEXT, 13, bold=True, wrap=False)
        self.about = words(about, look.QUIET, 9.8)
        top.addWidget(self.title, 0, Qt.AlignmentFlag.AlignVCenter)
        top.addWidget(self.about, 1, Qt.AlignmentFlag.AlignVCenter)
        self.bit = Bit(bit) if bit else None
        if self.bit is not None:
            top.addWidget(self.bit, 0, Qt.AlignmentFlag.AlignBottom)
        inside.addLayout(top)
        self.body = QVBoxLayout()
        self.body.setSpacing(GAP)
        inside.addLayout(self.body, 1)
        rule = QFrame()
        rule.setFixedHeight(1)
        rule.setStyleSheet(f"background:{look.LINE};")
        inside.addWidget(rule)
        foot = QHBoxLayout()
        foot.setSpacing(8)
        self.told = QWidget()  # with room for two lines and the keys from the start: the window never grows by its words
        told = QVBoxLayout(self.told)
        told.setContentsMargins(0, 0, 0, 0)
        told.setSpacing(1)
        self.now, self.keys = words("", look.GREEN, 9.8, bold=True), words("", look.DIM, 9)
        told.addStretch(1)
        told.addWidget(self.now)
        told.addWidget(self.keys)
        told.addStretch(1)
        self.now.setText("x\nx")
        self.two_lines = self.now.sizeHint().height()
        self.now.setText("")
        self.make_room()
        foot.addWidget(self.told, 1)
        self.acts = QHBoxLayout()
        self.acts.setSpacing(8)
        foot.addLayout(self.acts)
        inside.addLayout(foot)
        self.finished.connect(self.unveil)

    def add(self, widget: QWidget, stretch: int = 0) -> QWidget:
        self.body.addWidget(widget, stretch)
        return widget

    def act(self, text: str, key: str = "", kind: str = "plain", do: Callable[[], object] | None = None) -> Act:
        made = Act(text, key, kind, self.accent)
        self.acts.addWidget(made)
        if do is not None:
            made.clicked.connect(lambda: do())
        return made

    def make_room(self) -> None:
        """The keys' line at its own height: an arrow in it comes from another font, on a Mac a higher one."""
        keys = max(self.keys.sizeHint().height(), self.keys.fontMetrics().lineSpacing())
        self.told.setMinimumHeight(self.two_lines + keys + 3)

    def tell(self, text: str, ink: str = look.GREEN, keys: str | None = None) -> None:
        """What will happen now, or (in another ink) what is still needed; keys: the quiet line under it."""
        self.now.setText(text)
        self.now.setStyleSheet(f"color:{ink}; background:transparent;")
        self.now.setVisible(bool(text))
        if keys is not None:
            self.keys.setText(keys)
            self.keys.setVisible(bool(keys))
            self.make_room()

    def fit(self) -> None:
        """As high as it needs at its width, and never larger than its screen: its lists give way first."""
        room = screen_room(self)
        self.setFixedWidth(min(self.wide, room.width()))
        for _ in range(40):
            self.settle()
            asks = self.layout().totalHeightForWidth(self.width())
            if asks <= room.height() or not self.give_way():
                break
        self.setFixedHeight(min(asks, room.height()))

    def settle(self) -> None:
        """Everything in it laid out at its real width, from the inside out: picks that stood in two lines while they were
        narrow take one, and what holds them hears of it now, not with the next event."""
        self.layout().activate()
        for held in reversed(self.findChildren(QWidget)):
            if held.layout() is not None:
                held.layout().activate()
        self.layout().activate()

    def give_way(self) -> bool:
        """One row less in sight in the list that shows most; whether there was one to give."""
        lists = [rows for rows in self.findChildren(Rows) if rows.isVisibleTo(self)]
        shown = {rows: min(rows.most, rows.model().rowCount()) for rows in lists}
        longest = max(shown, key=shown.__getitem__, default=None)
        if longest is None or shown[longest] <= 3:
            return False
        longest.most = shown[longest] - 1
        longest.show_most(longest.most)
        return True

    def setVisible(self, shown: bool) -> None:
        """Shown, the keys go where the form said. Qt gives them back to the widget that had them when it was hidden, and
        knows it by its address alone: once that one is gone, a new label at the same address took them from the form."""
        meant = self.focusWidget() if shown else None
        super().setVisible(shown)
        has = self.focusWidget()
        if meant is not None and has is not meant and (has is None or has.focusPolicy() == Qt.FocusPolicy.NoFocus):
            meant.setFocus()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        window = self.parentWidget().window() if self.parentWidget() is not None else None
        if window is not None and self.veil is None:
            self.veil = Veil(window)
            self.veil.show()
            self.veil.raise_()
        self.fit()
        if window is not None:
            self.stand(window)

    def stand(self, window: QWidget) -> None:
        """In the middle of its window, and whole on the screen."""
        screen, at = self.screen().availableGeometry(), window.frameGeometry().center()
        x = min(max(at.x() - self.width() // 2, screen.left()), screen.right() - self.width())
        y = min(max(at.y() - self.height() // 2, screen.top()), screen.bottom() - self.height())
        self.move(x, y)

    def unveil(self, _result: int = 0) -> None:
        if self.veil is not None:
            self.veil.hide()
            self.veil.deleteLater()
            self.veil = None

    def mousePressEvent(self, event: QMouseEvent) -> None:
        """Without a title bar it is moved by any place on it that holds nothing."""
        if event.button() == Qt.MouseButton.LeftButton and self.windowHandle() is not None:
            self.windowHandle().startSystemMove()
        super().mousePressEvent(event)
