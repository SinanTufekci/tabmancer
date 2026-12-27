"""What moves in the window's List besides a face's own ways: rows on their way to a new place, a team that opens (its
faces go from its row to rows of their own) or folds, a message from one face to another. Each is a picture of its
time: given how long ago it began, where everything stands. The widget (table.py) says when; nothing here keeps time."""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter

from . import listdraw, look, spacepixels
from .listdraw import Seat, See
from .listrows import Row
from .paint import clamp, mixed, tinted
from .poses import FELT, smooth

MOVE = 0.55  # seconds a row takes to its new place, a team to open
FEW = 4  # more rows than this come or go at once: another filter, not something that happened: they are just there
FLIES, FADES = 1.15, 0.35  # a message's way, and how long the dots of it stay
MANY = 5  # so many messages in the air at the most: the faces of any more are glad of them all the same
FAR = 60.0  # the row that goes furthest, if further than this, is lifted a little over those that make room for it
TICK_CELL, TICK_OVER = 4.0, 27.0  # your answer's squares, and how far over the face they come together
APART = 24.0  # two faces nearer in height than this stand side by side

Face = Callable[[QPainter, Seat, Row, float], None]  # draws one: the painter, where, its row, how much of it is there


def between(a: float, b: float, u: float) -> float:
    return a + (b - a) * u


# --- rows on their way --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Glide:
    """The list changed: what it was (each row, and where it began), since when, which teams open or fold."""

    start: float
    was: Mapping[str, tuple[Row, float]]
    turned: frozenset[str] = frozenset()  # their names

    def part(self, now: float) -> float:
        """How far along it is, 0 to 1."""
        return smooth((now - self.start) / MOVE)

    def top(self, key: str, top: float, now: float) -> float:
        """Where a row that belongs at top begins now."""
        return between(self.was[key][1], top, self.part(now)) if key in self.was else top


def glide(was: Mapping[str, tuple[Row, float]], rows: Sequence[Row], tops: Sequence[float], now: float) -> Glide | None:
    """The way from one list to the next; None where nothing moved, or too much changed for a way to say anything."""
    turned = frozenset(row.team for row in rows if row.kind in ("team", "open_team") and row.key in was
                       and was[row.key][0].kind in ("team", "open_team") and was[row.key][0].kind != row.kind)
    here = {row.key: row for row in rows}

    def theirs(row: Row) -> bool:
        return row.kind == "member" and row.team in turned

    changed = [row for key, row in here.items() if key not in was and not theirs(row)]
    changed += [row for key, (row, _) in was.items() if key not in here and not theirs(row)]
    if len(changed) > FEW or not was:
        return None
    moved = any(row.key in was and abs(was[row.key][1] - top) >= 1 for row, top in zip(rows, tops, strict=False))
    return Glide(now, was, turned) if turned or moved or changed else None


def draw_glide(p: QPainter, on: Glide, now: float, rows: Sequence[Row], tops: Sequence[float], offset: float, high: float,
               see: See, face: Face) -> None:
    """The list under way: every row in sight where it is by now. The one that goes furthest passes over the others."""
    u, wide = on.part(now), see.columns.wide
    here = {row.key for row in rows}
    things: list[tuple[float, float, Row, float]] = []  # how far it goes, where it is, the row, how much of it is there
    for row, top in zip(rows, tops, strict=False):
        if row.kind == "member" and row.team in on.turned:
            continue
        came = row.key not in on.was
        things.append((0.0 if came else abs(on.was[row.key][1] - top), on.top(row.key, top, now), row, u if came else 1.0))
    for key, (row, top) in on.was.items():
        if key not in here and not (row.kind == "member" and row.team in on.turned) and u < 0.5:
            things.append((0.0, top, row, 1 - 2 * u))
    things.sort(key=lambda thing: (thing[3] == 1.0, thing[0]))
    far_ones = [far for far, *_ in things[-2:]]
    lifted = things[-1][2] if not on.turned and far_ones and far_ones[-1] > max(FAR, 1.2 * far_ones[0]) else None
    for _far, top, row, share in things:
        if row.kind in ("team", "open_team") and row.team in on.turned:
            _turning(p, on, u, rows, tops, row, top - offset, high, see, face)
            continue
        box = QRectF(0, round(top - offset), wide, row.height)
        if box.bottom() <= 0 or box.top() >= high:
            continue
        p.save()
        if share == 1.0:
            p.fillRect(box, QColor(look.GROUND))
        if row is lifted and row.kind == "session":
            p.setOpacity(clamp((1 - u) / 0.15) * clamp(u / 0.15))
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            listdraw.plate(p, box.adjusted(listdraw.IN, 0, -listdraw.IN, 0), look.HOVER, look.LINE)
        p.setOpacity(share)
        listdraw.draw_row(p, row, box, see)
        p.restore()
        for seat in listdraw.seats(row, box, see.columns):
            face(p, seat, row, share)


def _turning(p: QPainter, on: Glide, u: float, rows: Sequence[Row], tops: Sequence[float], row: Row, y: float, high: float,
             see: See, face: Face) -> None:
    """A team that opens or folds, as one block: its faces between their places side by side and rows of their own; the
    words of the one go before those of the other come."""
    opens = row.kind == "open_team"
    f = u if opens else 1 - u  # how far open it is
    before = on.was[row.key][0]
    closed, head = (before, row) if opens else (row, before)
    listed = list(zip(rows, tops, strict=False)) if opens else list(on.was.values())
    top = next(top for one, top in listed if one.key == row.key)
    crew = [(one, start - top) for one, start in listed if one.kind == "member" and one.team == row.team]
    full = max([head.height, *(start + one.height for one, start in crew)])
    wide, y = see.columns.wide, round(y)
    block = QRectF(0, y, wide, between(closed.height, full, f))
    if block.bottom() <= 0 or block.top() >= high:
        return
    p.save()
    p.setClipRect(block, Qt.ClipOperation.IntersectClip)
    p.fillRect(block, QColor(look.GROUND))
    listdraw.draw_block(p, row, block, see, between(closed.height, head.height, f))
    folded = QRectF(0, y, wide, closed.height)
    ways = [smooth(clamp(f * 1.35 - 0.35 * n / len(crew))) for n in range(len(crew))]  # its faces go one after another
    for one, start, share in ((closed, 0.0, 1 - 2.5 * f), (head, 0.0, 2.2 * f - 0.8),
                              *((one, start, (v - 0.7) / 0.3) for (one, start), v in zip(crew, ways, strict=True))):
        box = QRectF(0, y + start, wide, one.height)
        if share > 0 and box.bottom() > 0 and box.top() < high:  # a row's words come as its face is nearly there
            p.save()
            p.setOpacity(share)
            listdraw.draw_row(p, one, box, see, block=False)
            p.restore()
    side = {seat.head.name: seat for seat in listdraw.seats(closed, folded, see.columns)}
    for (one, start), v in zip(crew, ways, strict=True):
        for goal in listdraw.seats(one, QRectF(0, y + start, wide, one.height), see.columns):
            seat = side.pop(goal.head.name, None)
            if seat is None:  # it was counted, not shown
                face(p, goal, one, v)
                continue
            at = QPointF(between(seat.at.x(), goal.at.x(), v), between(seat.at.y(), goal.at.y(), v ** 0.8))
            face(p, Seat(goal.key, goal.head, at, between(seat.r, goal.r, v), mark=goal.mark), one, 1.0)
    for seat in side.values():  # it has no row of its own
        if f < 0.5:
            face(p, seat, closed, 1 - 2 * f)
    p.restore()


# --- your answer --------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Tick:
    """You answered a session's question: a tick of squares goes from the button to its face, as in Space; what you refused
    is a cross that only stands over it. at: where the button was, from the face."""

    start: float
    key: str
    at: QPointF
    refused: bool = False

    def squares(self, face: Seat, now: float, still: bool) -> list[spacepixels.Square]:
        head = (face.at.x(), face.at.y())
        over = (head[0], max(TICK_CELL * 3, head[1] - TICK_OVER))
        if still or self.refused:
            return spacepixels.standing(now - self.start, spacepixels.CROSS if self.refused else spacepixels.TICK, over, head, cell=TICK_CELL)
        begin = (head[0] + self.at.x(), head[1] + self.at.y())
        return spacepixels.squares(now - self.start, spacepixels.TICK, 5, begin, over, head, cell=TICK_CELL)

    def over_with(self, now: float) -> bool:
        return now - self.start > spacepixels.MEETS + FELT


# --- a message ----------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Note:
    """A message between two sessions ('' for you). flies: it is seen on its way; else its receiver alone feels it."""

    start: float
    a: str
    b: str
    flies: bool = True

    def over(self, now: float) -> bool:
        return now - self.start > FLIES + FELT


def way(a: QPointF, b: QPointF, u: float) -> QPointF:
    """How it goes: over the heads that stand side by side; from row to row, out to the left and along the margin."""
    if abs(a.y() - b.y()) < APART:
        bend = QPointF((a.x() + b.x()) / 2, a.y() - 2 * (20 + min(14.0, abs(a.x() - b.x()) * 0.05)))
    else:
        bend = QPointF(min(a.x(), b.x()) - 2 * (18 + min(16.0, abs(a.y() - b.y()) * 0.06)), (a.y() + b.y()) / 2)
    v = 1 - u
    return a * (v * v) + bend * (2 * u * v) + b * (u * u)


def reach_of(a: QPointF, b: QPointF) -> QRectF:
    """The room its way takes."""
    spots = [way(a, b, k / 8) for k in range(9)]
    left, top = min(s.x() for s in spots), min(s.y() for s in spots)
    return QRectF(left, top, max(s.x() for s in spots) - left, max(s.y() for s in spots) - top).adjusted(-6, -6, 6, 6)


def toward(a: QPointF, b: QPointF) -> tuple[float, float]:
    """A step of one from a to b."""
    gone = b - a
    long = math.hypot(gone.x(), gone.y()) or 1.0
    return gone.x() / long, gone.y() / long


def draw_note(p: QPainter, a: QPointF, b: QPointF, since: float, tint: str) -> None:
    """Seven squares one after another, on a way of small dots that go when it is there."""
    if not 0 <= since < FLIES + FADES:
        return
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
    here = clamp(since / 0.25) * (1 - clamp((since - FLIES) / FADES))
    steps = max(6, int(math.hypot(a.x() - b.x(), a.y() - b.y()) / 7))
    for k in range(1, steps):
        s = way(a, b, k / steps)
        if min(math.hypot(s.x() - end.x(), s.y() - end.y()) for end in (a, b)) > 17:
            p.fillRect(QRectF(round(s.x()) - 1, round(s.y()) - 1, 2, 2), tinted(tint, 105 * here))
    bright = mixed(tint, "#ffffff", 0.55).name()
    for k in range(7):
        u = smooth((since - k * 0.045) / (FLIES - 0.3))
        if 0.01 < u < 0.99:
            s, side = way(a, b, u), 4 if k < 3 else 3 if k < 5 else 2
            p.fillRect(QRectF(round(s.x() - side / 2), round(s.y() - side / 2), side, side),
                       tinted(bright if k < 3 else tint, 255 - 22 * k))
    p.restore()
