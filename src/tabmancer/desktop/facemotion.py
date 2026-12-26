"""What a widget of still pictures and living faces (the List, the Board) has in common: each face as it is at this moment,
the messages that fly from one to another, the tick of your answer."""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import NamedTuple

from PySide6.QtCore import QPoint, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtWidgets import QWidget

from . import faces, jobgear, listdraw, listmotion, poses, spacepixels


class Drawn(NamedTuple):
    """A face as it was drawn: of what, where, and whether it was in the middle of something."""

    of: tuple
    at: QPoint
    picture: QPixmap
    moved: bool


class FaceMotion:
    """Mixed into the widget, which says what stands where (spots), what time it is (clock) and when to paint (runs)."""

    clock: Callable[[], float]
    motion: str
    now: float  # the beat's
    moving: list[tuple[listdraw.Seat, str]]
    spots: dict[str, tuple[listdraw.Seat, str]]  # the living faces in sight and their colours, by session
    turns: dict[str, tuple[str, float]]  # what one that changed did before, and since when
    notes: list[listmotion.Note]
    ticks: list[listmotion.Tick]
    runs: QTimer
    shots: dict[tuple, Drawn]  # each face as it was drawn last, by whose and where
    due: set[str]  # whose turn it is to be drawn anew

    def show_face(self, p: QPainter, seat: listdraw.Seat, tint: str) -> None:
        """A face in a beat: drawn anew when it is its turn or while it is about something, else as it was. With what they
        wear two neighbours overlap, so one that moves has both of them painted again."""
        now, ratio = self.clock(), self.devicePixelRatioF()  # type: ignore[attr-defined]
        moves = (now - self.turns.get(seat.key, ("", -99.0))[1] < poses.TURN or any(seat.key in (n.a, n.b) for n in self.notes)
                 or any(seat.key == tick.key for tick in self.ticks))
        place, made_of = (seat.key, seat.at.x(), seat.at.y()), (seat, tint, ratio)
        one = self.shots.get(place)
        if one is None or one.of != made_of or moves or one.moved or seat.key in self.due:
            box = self.round_of(seat).adjusted(-2, -2, 2, 2)
            picture = QPixmap(math.ceil(box.width() * ratio), math.ceil(box.height() * ratio))
            picture.setDevicePixelRatio(ratio)
            picture.fill(Qt.GlobalColor.transparent)
            painter = QPainter(picture)
            try:
                painter.setRenderHints(p.renderHints())
                painter.translate(-box.topLeft())
                self.draw_face(painter, seat, tint)
            finally:  # left open, it would end the program with the picture
                painter.end()
            one = self.shots[place] = Drawn(made_of, box.topLeft(), picture.copy(), moves)  # without what it was drawn with
        p.drawPixmap(one.at, one.picture)

    def forget_faces(self) -> None:
        """Those that are no longer where they were drawn."""
        here = {(seat.key, seat.at.x(), seat.at.y()) for seat, _ in self.moving}
        self.shots = {place: one for place, one in self.shots.items() if place in here}

    def draw_face(self, painter: QPainter, seat: listdraw.Seat, tint: str, alpha: float = 1.0) -> None:
        """A face as it is at this moment: its state's own way, the turn to it, a message that comes or leaves."""
        now = self.clock()
        before, when = self.turns.get(seat.key, ("", -99.0))
        came, way, went, out = self.mail_of(seat, now)
        pose = poses.pose(seat.head.state, seat.key, self.now, seen=seat.r, since=now - when, came=came, way=way, went=went, out=out)
        listdraw.draw_face(painter, seat, tint, self.now, q=pose, alpha=alpha, before=before, since=now - when)

    def draw_notes(self, painter: QPainter) -> None:
        for note in self.notes:
            if note.flies and note.a in self.spots and note.b in self.spots:
                (one, tint), (other, _) = self.spots[note.a], self.spots[note.b]
                listmotion.draw_note(painter, one.at, other.at, self.clock() - note.start, tint)
        for tick in self.ticks:
            if tick.key in self.spots:
                ratio = self.devicePixelRatioF() if isinstance(self, QWidget) else 1.0
                spacepixels.draw(painter, self.squares_of(tick), ratio)

    def squares_of(self, tick: listmotion.Tick) -> list[spacepixels.Square]:
        return tick.squares(self.spots[tick.key][0], self.clock(), self.motion != "full")

    def round_of(self, seat: listdraw.Seat) -> QRect:
        """What a beat paints again round a face: its ring too, where that turns, and what it wears."""
        turning = self.clock() - self.turns.get(seat.key, ("", -99.0))[1] < jobgear.LONG + 0.5  # longer: the last one too
        reach = seat.r * max(1.42 if seat.head.state in faces.TURNING else 1.28, faces.reach(seat.key, seat.head.lead, turning)) + 2
        return QRectF(seat.at.x() - reach, seat.at.y() - reach - 2, 2 * reach, 2 * reach + 2).toAlignedRect()

    def tell_of(self, a: str, b: str) -> None:
        """A message from one session to another ('' for you): it flies from face to face where both are in sight; the
        one it is for is glad of it in any case."""
        if self.motion != "full" or not self.isVisible() or b not in self.spots:  # type: ignore[attr-defined]
            return
        now = self.clock()
        flies = a in self.spots and sum(note.flies for note in self.notes) < listmotion.MANY
        self.notes.append(listmotion.Note(now if flies else now - listmotion.FLIES + poses.COMES, a, b, flies))
        self.runs.start()

    def mail_of(self, seat: listdraw.Seat, now: float) -> tuple[float, tuple[float, float], float, tuple[float, float]]:
        """What a face has to do with the messages on their way: how long ago one was there (under 0: it comes) and from
        which side, how long ago one left and to which."""
        came, way, went, out = 99.0, (0.0, 0.0), 99.0, (0.0, 0.0)
        for note in self.notes:
            there = now - note.start - listmotion.FLIES
            if note.b == seat.key and -poses.COMES < there < poses.FELT:
                other = self.spots.get(note.a)
                came, way = there, listmotion.toward(seat.at, other[0].at) if other is not None else (0.0, -1.0)
            if note.a == seat.key and note.flies and now - note.start < poses.SENT and note.b in self.spots:
                went, out = now - note.start, listmotion.toward(seat.at, self.spots[note.b][0].at)
        for tick in self.ticks:
            there = now - tick.start - (spacepixels.MEETS if self.motion == "full" else spacepixels.CALM_LANDS)
            if tick.key == seat.key and -poses.COMES < there < poses.FELT:
                came, way = there, (0.0, -1.0)
        return came, way, went, out
