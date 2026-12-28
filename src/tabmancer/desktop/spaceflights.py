"""What flies in the space (graphspace): messages between dots, your answers, a burst's sparks, and the halo rings:
thin and crisp all of it, nothing that lights the ground behind a dot or a team.

A message goes along the link of its two dots as a body of squares (flowing has whose turn it is and where each is).
One between two teams (or a lone session and a member) makes no link, which would pull the two together: it goes the
way a link would. How each of yours goes, pixelown has (goes, mark_of, unwound).
Your answer or OK while motion is reduced or special ways are off, and a refusal always, is a small picture of squares
(spacepixels, UserShot): over its receiver's head, or a tick that drops into the bubble it answers. It is drawn over
everything, words too (draw_yours); its receiver out of the open sky, or under a panel, it stands at the sky's edge
nearest to it and drops its way.
Mail nobody read yet stays as a small letter at its dot (set_mail), in every motion setting. No motion: nothing goes.

Flights is GraphSpace's part for it: launching (send, shoot_to_session, the _spawn_ effects), stepping them each
frame (step_flights), where they are on the screen (flight_rects) and drawing them (draw_rings under the dots,
draw_flights over them). The space gives it its nodes and links, its camera and its clock.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from types import MappingProxyType
from typing import TYPE_CHECKING, NamedTuple

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QPainter, QPainterPath, QPen, QPixmap, QPolygonF

from . import (
    faces,
    flowing,
    jobgear,
    look,
    pixelflow,
    pixelheads,
    pixelown,
    poses,
    reacts,
    spacepixels,
    traces,
)
from .paint import clamp, ease_out, mixed, tinted
from .pixelflow import weighs
from .spacemessages import Note, Spoken, Unread, pair, yours
from .teamgraph import GLOW_SECONDS, YOU

if TYPE_CHECKING:
    from .graphspace import Bubble, Camera, Link, Node, Space

WAY_POINTS = 24  # a way is this many straight pieces
SHOT_ECHO = 600.0  # seconds: a prompt sent from here flew at once; its session's own word of it, by then, does not
YOURS_IN_AIR = 24  # pictures of yours at the most, all receivers together; and to one head, those that wait for their turn:
YOURS_WAIT = 2
YOURS_GAP = 0.75  # seconds between two to one head: the picture before has dropped in as the next one's squares come
TOLD_FOR = 1.15  # seconds a bubble says your answer, then it folds into its head
FOLDS = 0.28
LOOKS = 0.35  # seconds before a message is there its receiver looks at it...
GLAD = 0.40  # ...and after it, a short glad blink
LETTER = 5.8  # half as wide as a letter is, in world units (never under LETTER_LEAST pixels)
LETTER_LEAST = 4.2
NOTES_FLY = 3  # so many of the notes one reading brings are seen to come, one behind the other

Point = tuple[float, float]


def _draw_star(p: QPainter, spot: QPointF, arm: float, colour: str, alpha: float, rot: float = 0.0) -> None:
    if alpha <= 2 or arm <= 0.4:
        return
    p.save()
    p.translate(spot)
    p.rotate(rot)
    p.setPen(Qt.PenStyle.NoPen)
    thin = arm * 0.22
    poly = QPolygonF([
        QPointF(0, -arm), QPointF(thin, -thin), QPointF(arm, 0), QPointF(thin, thin),
        QPointF(0, arm), QPointF(-thin, thin), QPointF(-arm, 0), QPointF(-thin, -thin),
    ])
    p.setBrush(tinted(colour, alpha))
    p.drawPolygon(poly)
    p.restore()


class Passing(NamedTuple):
    """The way between two that no link ties, as _link_path takes one."""

    a: str
    b: str
    kind: str = "cross"


def _draw_letter(p: QPainter, spot: QPointF, half: float, colour: str, alpha: float, tilt: float = 0.0) -> None:
    """A small closed letter in a team's colour."""
    if alpha <= 2:
        return
    p.save()
    p.translate(spot)
    p.rotate(tilt)
    tall = half * 0.7
    box = QRectF(-half, -tall, 2 * half, 2 * tall)
    p.setPen(QPen(tinted(look.GROUND, alpha), half * 0.42))
    p.setBrush(tinted(mixed(colour, "#ffffff", 0.72).name(), alpha))
    p.drawRoundedRect(box, half * 0.22, half * 0.22)
    p.setPen(Qt.PenStyle.NoPen)
    p.drawRoundedRect(box, half * 0.22, half * 0.22)
    p.setPen(QPen(tinted(mixed(colour, look.GROUND, 0.25).name(), alpha), half * 0.24, Qt.PenStyle.SolidLine,
                  Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPolyline(QPolygonF([QPointF(-half * 0.82, -tall * 0.62), QPointF(0, tall * 0.22),
                              QPointF(half * 0.82, -tall * 0.62)]))
    p.restore()


@dataclass
class UserShot:
    """Your answer to a session's question, a permission given or one refused, as a small picture on its way to it."""

    a: str
    b: str
    start: float
    picture: tuple[str, ...]
    seed: int
    kind: str  # "answer", "given", "refused"
    still: bool = False  # calm motion, or a refusal: it only comes up where it stands
    ox: float = 0.0  # where it leaves from when there is no dot for you
    oy: float = 0.0
    landed: bool = False
    gone: bool = False  # its receiver is

    @property
    def cell(self) -> float:
        return spacepixels.CELL if self.kind == "answer" else spacepixels.SMALL

    @property
    def lands(self) -> float:
        return self.start + (spacepixels.CALM_LANDS if self.still else spacepixels.LANDS)


@dataclass
class Answered:
    """A question you answered: its bubble stays till your tick drops into it, says the answer for a moment, and
    folds into its head."""

    words: str  # yours, "" when they are not known
    lands: float
    folds: bool = True  # else it only goes (calm, no motion)
    says: float = TOLD_FOR  # seconds
    signed: float = 0.0  # from when after it the tick stands in it
    knocked: float = math.inf  # from when its "?" is out of it: your squares stand over it then, and drop in as the tick
    going: flowing.Going | None = None  # your answer on its way: lands is known once its own way is

    @property
    def leaves(self) -> float:
        return self.lands + self.says

    @property
    def over(self) -> float:
        """Once it has folded and its head was glad of it for a moment."""
        return self.leaves + (FOLDS + GLAD if self.folds else 0.0)


@dataclass
class SmokePuff:
    """A twinkling spark of a burst (a session opening, a letter there): a small star, no cloud round it."""

    x: float
    y: float
    vx: float
    vy: float
    r: float
    grow: float
    born: float
    life: float
    colour: str


@dataclass
class SpaceRing:
    """Time-bounded expanding or contracting luminous halo ring in world coordinates."""

    x: float
    y: float
    r0: float
    r1: float
    born: float
    life: float
    colour: str
    width: float = 1.6
    alpha: float = 210.0
    dashed: bool = False
    key: str = ""  # if non-empty, tracks the live node's (x, y) while layout settles


class Flights:
    """GraphSpace's messages in flight, your answers, bursts of sparks, and the halo rings."""

    # the space's own, which these use
    mode: str
    space: Space
    cam: Camera
    now: Callable[[], float]
    rng: random.Random
    unlit: QTimer
    watched: tuple[float, float] | None  # where Bit is on its way down, at the first reading
    bubbles: dict[str, Bubble]
    cache: tuple[QPixmap, ...] | None
    unsaid: QTimer  # calm, no motion: an answered question's bubble goes

    if TYPE_CHECKING:
        def lively(self) -> bool: ...
        def tint(self, team: str) -> str: ...
        def colour_of(self, n: Node) -> str: ...
        def tie(self, a: str, b: str, kind: str, alpha: float) -> Link: ...
        def redraw(self) -> None: ...
        def wake(self, physics: bool = True) -> None: ...
        def world(self, p: QPainter) -> None: ...
        def to_screen(self, x: float, y: float) -> QPointF: ...
        def to_world(self, point: QPointF) -> tuple[float, float]: ...
        def view_height(self) -> float: ...
        def width(self) -> int: ...
        def aura_rect(self, n: Node) -> QRect: ...
        def open_sky(self) -> QRectF: ...
        def devicePixelRatioF(self) -> float: ...
        def can_move(self) -> bool: ...
        def mapToGlobal(self, spot: QPoint) -> QPoint: ...
        def update(self, *where) -> None: ...
        def _link_path(self, link: Link | Passing, a: Node, b: Node) -> QPainterPath: ...

    mail: Mapping[str, int] = MappingProxyType({})  # the dots with mail not read yet (set_mail)
    # Told of each message as it leaves (Bit's bitpet.Pet.mail): its kind ("team", "cross", "you": yours, "back": to
    # you), its sender's dot, whom it is for in words, and where it and its receiver are on the screen (None: not seen).
    on_mail: Callable[[str, str, str, Callable[[], QPoint | None], Callable[[], QPoint | None]], None] | None = None

    flows: flowing.Flows  # the messages

    def clear_flights(self) -> None:
        """Nothing in the air: at the start, and when the motion setting goes to calm or none."""
        self.flows = flowing.Flows(self)  # type: ignore[arg-type]
        self.talk = reacts.Talk()  # what the heads still feel of them
        self.scenes = getattr(self, "scenes", None) or pixelheads.Scenes(self)  # type: ignore[arg-type]
        self.scenes.clear()
        self.flows.scenes += [traces.Traces(self), self.scenes]  # type: ignore[arg-type]  # what the messages leave lies under the rest
        self.flows.pickers.insert(0, self.scenes.pick)
        self.flows.telling.update(pixelheads.TELLING)
        self.user_shots: list[UserShot] = []  # your answers as pictures, on their way or being taken in
        self.answered: dict[str, Answered] = {}  # the questions you answered whose bubbles still stand
        self.sprung: frozenset[str] = frozenset()  # YOU while your squares move it: drawn anew each frame
        self.smoke: list[SmokePuff] = []  # the sparks of bursts
        # Your shots flown as you sent them, their sessions not told of them yet: when each was sent.
        self._shots_owed: dict[str, list[float]] = {}
        self.wrote: dict[str, float] = getattr(self, "wrote", None) or {}  # when you last wrote to each since the window is there (epoch seconds)
        self.space_rings: list[SpaceRing] = []  # lifecycle halo rings (spawn, leave, needs ping, team join)
        self._last_flight_rects: list[QRect] = []  # previous frame's dirty rects to avoid particle smears

    def send(self, a: str, b: str, said: Spoken | None = None) -> None:
        """A message from a to b, seen on its way; from YOU: yours. said: what it is."""
        nodes, now = self.space.nodes, self.now()
        if a == b or b not in nodes or nodes[b].gone is not None or self.mode == "off":
            return
        if a == YOU:
            owed = [sent for sent in self._shots_owed.pop(b, []) if sent > now - SHOT_ECHO]
            if owed[1:]:  # one word of its session is one shot's
                self._shots_owed[b] = owed[1:]
            if owed or now - self._last_user_shot.get(b, -math.inf) < 3.0:
                return  # sent from here, flown then: this is its session telling of it
            self.launch_yours(nodes[b], self.dawns(said) if said is not None else None, now)
            return
        if a not in nodes:
            return
        src, dst = nodes[a], nodes[b]
        across = YOU not in (a, b) and (src.team != dst.team or not src.team)
        if not across and src.gone is None:
            self.tie(a, b, "you" if YOU in (a, b) else "lead" if src.lead or dst.lead else "bus", 0.0)
        self.flow(a, b, said, now)

    def flow(self, a: str, b: str, said: Spoken | None, now: float) -> None:
        """A message as a body of squares: seen where the space is, else only told of."""
        going = self.flows.send(a, b, said, now) if self.can_move() else None
        if going is not None and a == YOU:
            self.scenes.answers(going)
        if going is not None and not self.lively():
            self.put_out()
        self.tell_mail(a, b, going)
        self.wake(physics=False)

    def put_out(self) -> None:
        """Calm: a still body goes in its time."""
        rests = self.flows.rests(self.now())
        if rests is not None:
            self.unlit.start(int(rests * 1000) + 30)
        self.redraw()

    def tell_mail(self, a: str, b: str, flying: flowing.Going | None = None) -> None:
        """A message leaving, for whoever listens (on_mail)."""
        nodes = self.space.nodes
        if self.on_mail is None or b not in nodes:
            return
        src, dst = nodes.get(a), nodes[b]
        kind = "you" if a == YOU else "back" if b == YOU else "cross" if (
            src is None or not src.team or src.team != dst.team) else "team"

        def on_screen(x: float, y: float) -> QPoint | None:
            return self.mapToGlobal(self.to_screen(x, y).toPoint()) if self.can_move() else None

        def there() -> QPoint | None:
            n = nodes.get(b)
            return on_screen(n.x, n.y) if n is not None else None

        def where() -> QPoint | None:
            if flying is None or flying.landed or not flying.nose or not self.can_move():
                return None
            return self.mapToGlobal(QPointF(*flying.nose).toPoint())

        self.on_mail(kind, a, (dst.team or dst.project or dst.name) if kind == "cross" else dst.name, where, there)

    def way_of(self, a: str, b: str) -> list[Point]:
        """The way from one dot to another: their link's, else the one a link between teams would go (_link_path:
        clear of the dots and words in between)."""
        src, dst = self.space.nodes.get(a), self.space.nodes.get(b)
        if src is None or dst is None:
            return []
        ends = pair(a, b)
        link = self.space.links.get(ends) or Passing(*ends)
        path = self._link_path(link, self.space.nodes[link.a], self.space.nodes[link.b])
        if path.elementCount() <= 2:  # straight
            return [(src.x, src.y), (dst.x, dst.y)]
        spots = [path.pointAtPercent(i / WAY_POINTS) for i in range(WAY_POINTS + 1)]
        way = [(spot.x(), spot.y()) for spot in spots]
        return way if link.a == a else way[::-1]

    def set_mail(self, waiting: dict[str, int]) -> None:
        """The dots with mail not read yet (a dot's key: how many): a small letter at each until it is read."""
        if waiting == self.mail:
            return
        before, self.mail = self.mail, dict(waiting)
        self.cache = None  # it is in the still picture
        now = self.now()
        for key in before.keys() | waiting.keys():
            n = self.space.nodes.get(key)
            if n is None or before.get(key, 0) == waiting.get(key, 0):
                continue
            self.update(self.mail_rect(n))
            if self.scenes.on:  # they stand in a stack beside it
                continue
            if key not in waiting and n.gone is None and n.live and self.lively() and self.can_move():  # read
                x, y = self.mail_spot(n)
                colour = self.colour_of(n)
                self._emit_burst_particles(x, y, now, (colour, "#ffffff"), embers=5, speed=(12.0, 26.0),
                                           ember_life=(0.28, 0.46))
                self.wake(physics=False)

    notes: tuple[Note, ...] = ()  # those left for you that you have not dealt with, the oldest first
    notes_met: set[str] | None = None  # those that were here before; None: none was read yet
    notes_fly: frozenset[str] = frozenset()  # those of the last reading that come as messages

    def set_notes(self, notes: Iterable[Note]) -> None:
        """The notes that wait for you. A new one sets out with the reading it came with (notes_leave), so that its session
        has its dot; one you have dealt with goes at once."""
        self.notes = tuple(notes)
        if self.notes_met is not None:
            self.scenes.know_yours(self.notes_unread(self.notes_met))
            self.set_mail({key: many for key, many in self.mail.items() if key != YOU} | self.notes_count())

    def notes_count(self) -> dict[str, int]:
        return {YOU: len(self.notes)} if self.notes else {}

    def notes_unread(self, only: set[str] | None = None) -> list[Unread]:
        """They as the mail beside your ring; only: of these."""
        keys = {n.session: n.key for n in self.space.alive() if n.session}
        return [Unread((note.id, "", 0.0), keys.get(note.session, ""), weighs(note.letters), note.at, note.needs, note.id not in self.notes_fly)
                for note in self.notes if only is None or note.id in only]

    def notes_new(self) -> list[Spoken]:
        """Those that came with this reading, as messages: what needs something goes as a question, what tells as plain words. Of
        many at once only some fly, those that come to lie on top of what is seen of the stack; the others are there."""
        met, keys = self.notes_met, {n.session: n.key for n in self.space.alive() if n.session}
        new = [] if met is None else [(k, note) for k, note in enumerate(self.notes) if note.id not in met and note.session in keys]
        first = max(0, sum(k < pixelheads.MOST for k, _note in new) - NOTES_FLY)
        fly = [note for _k, note in new[first:first + NOTES_FLY]]
        self.notes_fly = frozenset(note.id for note in fly)
        return [Spoken(keys[note.session], YOU, "question" if note.needs else "plain", weighs(note.letters), note=True) for note in fly]

    def notes_leave(self, new: Iterable[Spoken]) -> None:
        for said in new:
            self.send(said.a, YOU, said)
        self.notes_met = (self.notes_met or set()) | {note.id for note in self.notes}

    def mail_spot(self, n: Node) -> Point:
        """Over its dot to the left, clear of what it wears: its open light is on the right."""
        reach = n.radius + 2.0  # beside its context's bar
        x, y = jobgear.ASIDE.get(faces.wearing(n.key, n.lead), (0.0, 0.0))
        return n.x - reach * 0.8 - 3.5 + x, n.y - reach * 0.8 - 1.5 + y

    def mail_rect(self, n: Node) -> QRect:
        spot, reach = self.to_screen(*self.mail_spot(n)), 2.6 * self.letter_half() * self.cam.s + 4
        return QRectF(spot.x() - reach, spot.y() - reach, 2 * reach, 2 * reach).toAlignedRect()

    def letter_half(self) -> float:
        return max(LETTER, LETTER_LEAST / max(0.05, self.cam.s))

    def shoot_to_many(self, sessions: list[str], words: str = "") -> None:
        """One message of yours to all of these at once; those that are not on the map do not count."""
        here = {n.session for n in self.space.alive()}
        there = [session_id for session_id in dict.fromkeys(sessions) if session_id and session_id in here]
        for nth, session_id in enumerate(there):
            self.shoot_to_session(session_id, words, len(there), nth)

    def shoot_to_session(self, session_id: str, words: str = "", many: int = 1, nth: int = 0) -> bool:
        """Your message to a session, sent from here: it leaves at once. words: how it goes is told from them
        (pixelown), and nothing of them is kept."""
        if not session_id or self.mode == "off":
            return False
        target = next((n for n in self.space.alive() if n.session == session_id), None)
        if target is None:
            return False
        now = self.now()
        self._last_user_shot[target.key] = now
        self._shots_owed.setdefault(target.key, []).append(now)
        said = yours(target.key, words, many, nth)
        self.launch_yours(target, self.dawns(said) if words else said, now)
        return True

    def dawns(self, said: Spoken) -> Spoken:
        """Yours, with what only the map knows of it: that it is your first word to it today, or wakes one long asleep. By
        morning all of them are asleep, so the day comes first; to one you never wrote to yet it is said only of a word
        that is nothing else."""
        now = self.now() + self.scenes.ahead
        wrote, self.wrote[said.b] = max(self.scenes.known.written.get(said.b, -1.0), self.wrote.get(said.b, -1.0)), now
        if said.own not in ("", "long") or not self.scenes.told:
            return said
        first = wrote >= 0 and datetime.fromtimestamp(wrote).date() < datetime.fromtimestamp(now).date()
        if first and wrote > 0:
            return said._replace(own="morning")
        if self.scenes.sleeps(said.b):
            return said._replace(own="wake")
        return said._replace(own="morning") if first and not said.own else said

    def launch_yours(self, target: Node, said: Spoken | None, now: float) -> None:
        """A message of yours to a dot, along your link to it where there is a dot for you."""
        you = self.space.nodes.get(YOU)
        if you is not None and you.gone is None:
            self.tie(YOU, target.key, "you", 0.12)
        self.flow(YOU, target.key, said, now)

    def show_answer(self, target: Node, now: float, kind: str) -> UserShot | None:
        """Your answer, OK or refusal as a picture (UserShot.kind); None when it is not seen on its way."""
        you = self.space.nodes.get(YOU)
        ox, oy = (you.x, you.y) if you is not None and you.gone is None else self.to_world(
            QPointF(self.width() / 2.0, max(24.0, self.view_height() - 28.0)))
        ours = [shot for shot in self.user_shots if shot.b == target.key]
        if (not self.can_move() or sum(shot.start > now for shot in ours) >= YOURS_WAIT
                or sum(not shot.landed for shot in self.user_shots) >= YOURS_IN_AIR):  # out of sight, or many at once: none pile up
            self.wake(physics=False)
            return None
        start = max([now, *(shot.start + YOURS_GAP for shot in ours)])  # one after the other over one head
        shot = UserShot(YOU, target.key, start, spacepixels.CROSS if kind == "refused" else spacepixels.TICK,
                        self.rng.randrange(1 << 30), kind, kind == "refused" or not self.lively(), ox, oy)
        self.user_shots.append(shot)
        self.spring(now)
        self.wake(physics=False)
        return shot

    def answer(self, key: str, kind: str, words: str = "") -> None:
        """You answered a session's question ("answer", in these words), gave it a permission ("given") or refused it
        ("refused")."""
        n, now = self.space.nodes.get(key), self.now()
        if n is None or n.gone is not None:
            return
        going = self.goes(key, kind, words, now) if kind != "refused" else None
        if going is not None:
            if kind == "answer" and key in self.bubbles:
                self.answered[key] = Answered(words, math.inf, says=pixelown.SAYS, signed=0.12, going=going)
            self.redraw()
            return
        shot = self.show_answer(n, now, kind) if self.mode != "off" else None
        if kind != "answer" or key not in self.bubbles or not self.can_move():
            return
        said = self.answered[key] = Answered(words, now if shot is None else shot.lands, self.lively())
        if not self.lively():
            self.unsaid.start(int((said.over - now) * 1000) + 30)
        self.redraw()

    def goes(self, key: str, kind: str, words: str, now: float) -> flowing.Going | None:
        """Your answer or your OK as a body of squares; None: a picture (calm, those turned off, no room)."""
        if not self.can_move() or not self.lively() or not flowing.specials_on():
            return None
        return self.flows.send(YOU, key, Spoken(YOU, key, "own", weighs(len(words)), own="answer" if kind == "answer" else "ok"), now)

    def answers_come(self, now: float) -> None:
        """When each of your answers drops into its bubble, as soon as its own way is known; from then the bubble says it."""
        for said in self.answered.values():
            if (going := said.going) is None:
                continue
            if going.flow is not None and going.broken is None:
                said.lands, said.knocked = going.flow.lands + pixelown.DROPS, going.flow.lands - pixelown.KNOCKS
            elif going not in self.flows.going:  # it was not seen on its way
                said.lands = min(said.lands, now)
            if now >= said.lands:
                said.going, self.cache = None, None

    def mark_of(self, g: flowing.Going) -> Point | None:
        """The place of its own a message of yours goes by, from its receiver's middle on the screen: the top of the
        bubble it answers, the bar before one that waited, where one word to several opens."""
        n = self.space.nodes[g.b]
        spot, r = self.to_screen(n.x, n.y), n.radius * self.cam.s
        if g.special == "own.answer" and (bubble := self.bubbles.get(g.b)) is not None:
            return bubble.box.left() + 10.0 - spot.x(), bubble.box.top() - 4.0 - spot.y()
        if g.special == "own.morning":
            return 0.0, -self.scenes.stage.hat(g.b) - 12.0 * self.flows.size()
        if g.special in ("own.picture", "own.wake"):
            size, start = self.flows.size(), self.way_of(g.a, g.b)
            x = self.to_screen(*start[0]).x() if start else self.width() / 2
            heads = [(at.x(), at.y(), o.radius * self.cam.s) for o in self.space.alive() if o is not n for at in (self.to_screen(o.x, o.y),)]
            side = pixelown.side_of((spot.x(), spot.y()), r, x, heads, self.width(), size)
            return (side * 0.9 * r, -0.46 * r) if g.special == "own.wake" else (side * (r + 34.0 * size), -4.0 * size)
        if g.special == "own.ok":  # clear of the words under it
            way = self.way_of(g.a, g.b)
            words = self.scenes.stage.words(g.b)
            if len(way) < 2 or words is None:
                return None
            line, far = pixelflow.Line(pixelown.rounded([(q.x(), q.y()) for q in (self.to_screen(x, y) for x, y in way)])), r + pixelown.BEFORE
            left, top, right, bottom = words
            while far < line.long - 40:
                x, y = line.at(line.long - far)[:2]
                if not (left - 16 < x < right + 16 and top - 16 < y < bottom + 16):
                    break
                far += 3
            return x - spot.x(), y - spot.y()
        if g.special.startswith("own.many"):
            you = self.space.nodes.get(YOU)
            heads = [(at.x(), at.y(), o.radius * self.cam.s) for e in self.flows.going if e.turn == g.turn
                     and (o := self.space.nodes.get(e.b)) is not None for at in (self.to_screen(o.x, o.y),)]
            foot = QPointF(self.width() / 2, max(24.0, self.view_height() - 28.0)) if you is None else self.to_screen(you.x, you.y)
            x, y = pixelown.burst_spot((foot.x(), foot.y()), heads)
            return x - spot.x(), y - spot.y()
        return None

    def unwound(self, now: float) -> list[pixelflow.Flow]:
        """The messages your ring is in pieces for."""
        return [flow for g, flow in self.flows.moving() if g.a == YOU and pixelown.apart(flow, now)]

    def draw_unwound(self, p: QPainter, n: Node, flows: list[pixelflow.Flow], now: float) -> None:
        """You while your ring is in pieces."""
        spot, scale = self.to_screen(n.x, n.y), self.flows.size()
        squares, middle = pixelown.ring_of(flows, (spot.x(), spot.y()), n.radius * self.cam.s, now, scale)
        faces.you(p, QPointF(n.x, n.y), n.radius, 255.0 * n.shade, ring=False, middle=middle)
        pixelflow.paint(p, squares)

    def spring(self, now: float) -> None:
        """While your squares move your dot it is drawn anew each frame, and the rest stays as it stands."""
        moves = self.lively() and (bool(self.unwound(now)) or any(not shot.still and now < shot.start + 1.0 for shot in self.user_shots))
        moved = frozenset({YOU}) if moves else frozenset()
        if moved != self.sprung:
            if (you := self.space.nodes.get(YOU)) is not None:
                self.update(self.aura_rect(you))
            self.sprung = moved
            self.cache = None

    def left_of_you(self, now: float) -> float:
        """How much of your dot is left while a picture is made of it, 0 to 1."""
        return min((spacepixels.yours(now - shot.start) for shot in self.user_shots if shot.start <= now and not shot.still), default=1.0)

    def picture_at(self, shot: UserShot) -> tuple[Point, Point]:
        """Where a picture of yours stands and what it drops into, on the screen: over its head (over the bubble it
        answers, or one that is in its way), inside the open sky, never on the head itself."""
        n = self.space.nodes[shot.b]
        spot, r = self.to_screen(n.x, n.y), n.radius * self.cam.s
        half = spacepixels.high(shot.picture, shot.cell) / 2
        x, y, into = spot.x(), spot.y() - r - (27.0 if n.lead else 17.0) - half, (spot.x(), spot.y() - 0.1 * r)
        bubble = self.bubbles.get(shot.b)
        if bubble is not None and shot.kind == "answer":
            x, y = bubble.box.center().x(), bubble.box.top() - 9.0 - half
            into = bubble.box.center().x(), bubble.box.center().y()
        elif bubble is not None and bubble.box.adjusted(-half, -half, half, half).contains(QPointF(x, y)):
            y = bubble.box.top() - 9.0 - half
        sky = self.open_sky()
        room = half + 4.0
        at_x = min(max(x, sky.left() + room), max(sky.left() + room, sky.right() - room))
        at_y = min(max(y, sky.top() + room), max(sky.top() + room, sky.bottom() - room))
        if (at_x, at_y) != (x, y) and math.hypot(at_x - spot.x(), at_y - spot.y()) < r + half + 6.0:  # no room over it
            at_x = spot.x() + (r + half + 12.0) * (1.0 if spot.x() < sky.center().x() else -1.0)
        return (at_x, at_y), into

    def squares_of(self, shot: UserShot, now: float) -> list[spacepixels.Square]:
        """Its squares on the screen now."""
        if shot.b not in self.space.nodes:
            return []
        over, into = self.picture_at(shot)
        t = now - shot.start
        if shot.still:
            return spacepixels.standing(t, shot.picture, over, None if shot.kind == "refused" else into, cell=shot.cell)
        src = self.space.nodes.get(shot.a)
        you = self.to_screen(src.x, src.y) if src is not None and src.gone is None else self.to_screen(shot.ox, shot.oy)
        part = None
        if any(other is not shot and abs(other.start - shot.start) < 0.1 for other in self.user_shots):  # to several
            part = math.atan2(over[1] - you.y(), over[0] - you.x()) / math.tau, 0.3
        return spacepixels.squares(t, shot.picture, shot.seed, (you.x(), you.y()), over, into, cell=shot.cell, part=part)

    @staticmethod
    def rim(n: Node | None) -> float:
        """How far from a dot's middle what flies leaves it and comes to it: its state's ring, your own rim."""
        if n is None or n.gone is not None:
            return 0.0
        return n.radius + 2.0 if n.key == YOU else faces.ring_at(n.radius, n.cli)

    def gaze_of(self, key: str, now: float) -> tuple[float, float, float] | None:
        """Where a head looks for a message of its own, and how glad it is: a unit step from it toward the nearest one
        coming in, and 0 to 1 and back once it is there; up at the squares of yours; else toward Bit coming down, the
        awake ones (watch). None: nothing comes, or nobody is in to look."""
        n = self.space.nodes.get(key)
        if n is None or key == YOU or not n.live or n.gone is not None or not self.lively():
            return None
        flows = [(flow.lands, g.nose, flow.whence) for g, flow in self.flows.moving() if g.b == key and -LOOKS <= now - flow.lands < GLAD]
        said = self.answered.get(key)
        if said is not None and said.folds and now >= said.leaves + FOLDS / 2:  # your answer is in
            return 0.0, -1.0, 1.0
        for shot in self.user_shots:
            t = now - shot.start
            if shot.b != key or shot.still or not 0.3 < t < spacepixels.MEETS:
                continue
            you = self.space.nodes.get(YOU)
            x, y = 0.3 * ((you.x if you is not None else shot.ox) - n.x) * self.cam.s if t < 0.8 else 0.0, -60.0
            far = math.hypot(x, y)
            return x / far, y / far, 0.0
        if flows:
            lands, nose, whence = min(flows, key=lambda c: abs(now - c[0]))
            spot = self.to_screen(n.x, n.y)
            if nose is not None and now < lands:
                x, y = nose[0] - spot.x(), nose[1] - spot.y()
                far = max(1e-4, math.hypot(x, y))
                return x / far, y / far, 0.0
            return *whence, math.sin(math.pi * clamp((now - lands) / GLAD))
        if self.watched is None or n.state not in faces.ALIVE:
            return None
        far = max(1e-4, math.hypot(self.watched[0] - n.x, self.watched[1] - n.y))
        return (self.watched[0] - n.x) / far, (self.watched[1] - n.y) / far, 0.0

    def minds(self, key: str, now: float) -> bool:
        """Whether a message comes to this head or was just there, or it sends one: it moves for it."""
        n = self.space.nodes.get(key)
        if n is None or key == YOU or not n.live or not self.lively():
            return False
        return any((g.b == key and -poses.COMES < now - flow.lands < poses.FELT) or (g.a == key and -poses.LEAVES < now - flow.leaves < poses.SENT)
                   for g, flow in self.flows.moving())

    def _add_ring(self, ring: SpaceRing) -> None:
        if len(self.space_rings) < 48:
            self.space_rings.append(ring)

    def _add_smoke(self, puff: SmokePuff) -> None:
        if len(self.smoke) < 160:
            self.smoke.append(puff)

    def _emit_burst_particles(self, x: float, y: float, now: float, colours: tuple[str, ...], *,
                              embers: int, speed: tuple[float, float], ember_life: tuple[float, float],
                              upward_vy: float = 0.0, rim: float = 2.0) -> None:
        """Sparks that go out from a spot, or from the ring round it (`rim`): none over a face."""
        for i in range(embers):
            ang = (2.0 * math.pi * i / max(1, embers)) + self.rng.uniform(-0.35, 0.35)
            spd = self.rng.uniform(*speed)
            self._add_smoke(SmokePuff(
                x + math.cos(ang) * rim, y + math.sin(ang) * rim,
                math.cos(ang) * spd, math.sin(ang) * spd + upward_vy,
                r=self.rng.uniform(0.95, 1.55), grow=-0.35,
                born=now, life=self.rng.uniform(*ember_life),
                colour=colours[i % len(colours)]
            ))

    def _spawn_arrival_fx(self, node: Node, now: float, *, resumed: bool = False) -> None:
        """Luminous warp-in bloom + stardust burst when a live session opens or resumes."""
        col = self.colour_of(node)
        bright = mixed(col, "#ffffff", 0.52).name()
        r = node.radius
        self._add_ring(SpaceRing(
            node.x, node.y, r * 0.35, r + 22.0, now, 0.62,
            col, width=1.8, alpha=215.0, key=node.key,
        ))
        self._add_ring(SpaceRing(
            node.x, node.y, r * 0.55, r + 14.0, now + 0.08, 0.46,
            bright, width=1.3, alpha=210.0, key=node.key,
        ))
        self._emit_burst_particles(
            node.x, node.y, now, (bright, col, "#f4b962"),
            embers=5 if resumed else 6,
            speed=(16.0, 34.0), ember_life=(0.36, 0.56), rim=self.rim(node),
        )

    def _spawn_departure_fx(self, node: Node, now: float, *, dormant_only: bool = False) -> None:
        """Graceful stardust dissolve when a live session closes or leaves the space."""
        col = self.colour_of(node)
        muted = mixed(col, look.MUTED, 0.48).name()
        r = node.radius
        if dormant_only:
            self._add_ring(SpaceRing(
                node.x, node.y, r + 1.0, r + 15.0, now, 0.52,
                muted, width=1.3, alpha=160.0, dashed=True, key=node.key,
            ))
        else:
            self._add_ring(SpaceRing(
                node.x, node.y, r + 10.0, max(1.5, r * 0.2), now, 0.48,
                muted, width=1.4, alpha=165.0, key="",
            ))
        self._emit_burst_particles(
            node.x, node.y, now, (muted, col, look.MUTED),
            embers=4,
            speed=(8.0, 18.0), ember_life=(0.34, 0.52), upward_vy=-6.0,
        )

    def _spawn_needs_ping(self, node: Node, now: float) -> None:
        """Dual-wave red radar beckon when a live session transitions to needs-you."""
        r = node.radius
        bright_red = mixed(look.RED, "#ffffff", 0.38).name()
        self._add_ring(SpaceRing(
            node.x, node.y, r + 1.5, r + 25.0, now, 0.72,
            look.RED, width=1.9, alpha=230.0, key=node.key,
        ))
        self._add_ring(SpaceRing(
            node.x, node.y, r + 1.5, r + 17.0, now + 0.16, 0.52,
            bright_red, width=1.3, alpha=205.0, key=node.key,
        ))
        self._emit_burst_particles(
            node.x, node.y, now, (bright_red, look.RED),
            embers=4,
            speed=(18.0, 32.0), ember_life=(0.30, 0.44), rim=self.rim(node),
        )

    def _spawn_active_pulse(self, node: Node, state: str, now: float) -> None:
        """Crisp blue/cyan ignition ring when a session starts working or a background command."""
        col = look.CYAN if state == "aside" else look.BLUE
        r = node.radius
        self._add_ring(SpaceRing(
            node.x, node.y, r + 1.0, r + 16.0, now, 0.50,
            col, width=1.6, alpha=190.0, dashed=(state == "aside"), key=node.key,
        ))

    def _spawn_team_join_fx(self, node: Node, now: float) -> None:
        """Cohesive convergence + expansion fusion ring when a session joins or forms a team."""
        col = self.tint(node.team)
        bright = mixed(col, "#ffffff", 0.45).name()
        r = node.radius
        self._add_ring(SpaceRing(
            node.x, node.y, r + 16.0, r + 2.0, now, 0.32,
            bright, width=1.4, alpha=185.0, key=node.key,
        ))
        self._add_ring(SpaceRing(
            node.x, node.y, r + 2.0, r + 21.0, now + 0.14, 0.54,
            col, width=1.8, alpha=215.0, key=node.key,
        ))
        self._emit_burst_particles(
            node.x, node.y, now, (bright, col),
            embers=5,
            speed=(14.0, 28.0), ember_life=(0.34, 0.52), rim=self.rim(node),
        )

    def flying(self, now: float) -> bool:
        """A message on its way, yours too, a burst's sparks, or a glowing link."""
        return (
            self.flows.busy() or bool(self.talk.heads(now)) or bool(self.scenes.heads(now))
            or bool(self.user_shots)  # one frame more lets go those that were over while nobody looked
            or (self.lively() and bool(self.answered))
            or any(now - sp.born < sp.life for sp in self.smoke)
            or any(sr.born + sr.life > now for sr in self.space_rings)
            or (self.lively() and any(0.0 <= now - link.lit_at < GLOW_SECONDS for link in self.space.links.values()))
        )

    def step_flights(self, now: float, dt: float) -> None:
        """One frame of all that flies: moved on, landed, and what is over let go."""
        for shot in self.user_shots:
            n = self.space.nodes.get(shot.b)
            shot.gone = n is None or n.gone is not None
            if now >= shot.lands and not shot.landed:
                shot.landed = True
                if shot.kind == "answer":
                    self.cache = None  # its bubble says the answer from here
        self.let_go(now)
        self.flows.step(now)
        self.talk.note(self.flows.going)
        self.talk.step(now)
        self.answers_come(now)
        drag = math.exp(-dt * 2.1)
        for sp in self.smoke:
            sp.x += sp.vx * dt
            sp.y += sp.vy * dt
            sp.vx *= drag
            sp.vy *= drag
        for sr in self.space_rings:
            if sr.key:
                n = self.space.nodes.get(sr.key)
                if n is not None:
                    sr.x, sr.y = n.x, n.y
        self.user_shots = [s for s in self.user_shots if not s.gone and s.lands > now]
        self.spring(now)
        self.smoke = [sp for sp in self.smoke if now - sp.born < sp.life]
        self.space_rings = [sr for sr in self.space_rings if sr.born + sr.life > now]

    def let_go(self, now: float) -> None:
        """The answered questions' bubbles that have had their time go; one that asks again has its new question."""
        for key, said in list(self.answered.items()):
            n = self.space.nodes.get(key)
            if now >= said.over or n is None or n.gone is not None or n.state == "asks":
                del self.answered[key]
                self.cache = None

    def flight_rects(self) -> list:
        out, s, now = [], self.cam.s, self.now()
        for shot in self.user_shots:
            out += [QRectF(sq.x - sq.size / 2 - 3, sq.y - sq.size / 2 - 3, sq.size + 6, sq.size + 6).toAlignedRect()
                    for sq in self.squares_of(shot, now)]
        for key in self.sprung:
            if (n := self.space.nodes.get(key)) is not None:
                out.append(self.aura_rect(n))
        for key in self.answered:
            if (bubble := self.bubbles.get(key)) is not None and (n := self.space.nodes.get(key)) is not None:
                spot = self.to_screen(n.x, n.y)
                out.append(bubble.reach().united(QRectF(spot.x() - 2, spot.y() - 2, 4, 4)).toAlignedRect())
        for key in {s.b for s in self.user_shots} | self.answered.keys():
            if self.gaze_of(key, now) is not None or self.minds(key, now):  # it moves
                out.append(self.aura_rect(self.space.nodes[key]))
        for sp in self.smoke:
            age = max(0.0, now - sp.born)
            rad = max(2.0, sp.r + sp.grow * age)
            spot = self.to_screen(sp.x, sp.y)
            reach = (rad * 1.45 + 4.0) * s + 4.0
            out.append(QRectF(spot.x() - reach, spot.y() - reach, 2 * reach, 2 * reach).toAlignedRect())
        for sr in self.space_rings:
            if now < sr.born or now - sr.born >= sr.life:
                continue
            n = self.space.nodes.get(sr.key) if sr.key else None
            cx, cy = (n.x, n.y) if n is not None else (sr.x, sr.y)
            spot = self.to_screen(cx, cy)
            reach = (max(sr.r0, sr.r1) + sr.width + 6.0) * s + 4.0
            out.append(QRectF(spot.x() - reach, spot.y() - reach, 2 * reach, 2 * reach).toAlignedRect())
        if self.lively():
            for link in self.space.links.values():
                if 0.0 <= now - link.lit_at < GLOW_SECONDS:
                    a, b = self.space.nodes.get(link.a), self.space.nodes.get(link.b)
                    if a is not None and b is not None:
                        pa, pb = self.to_screen(a.x, a.y), self.to_screen(b.x, b.y)
                        reach = 32.0 * s + 8.0
                        out.append(QRectF(pa, pb).normalized().adjusted(-reach, -reach, reach, reach).toAlignedRect())
        return out + self.flows.rects()

    def draw_mail(self, p: QPainter) -> None:
        """Mail not read yet, in the world's coordinates: it stands still, so it is in the still picture."""
        if self.scenes.on:  # they stand in a stack beside it
            return
        half = self.letter_half()
        for key, many in self.mail.items():
            n = self.space.nodes.get(key)
            if n is None or n.gone is not None:
                continue
            x, y = self.mail_spot(n)
            for k in range(min(3, many) - 1, -1, -1):  # up to three on a pile
                _draw_letter(p, QPointF(x - k * half * 0.42, y - k * half * 0.42), half, self.colour_of(n), 235 * n.shade,
                             tilt=-8.0)

    def draw_rings(self, p: QPainter, now: float, clip_world: QRectF | None = None) -> None:
        """The halo rings in the world's coordinates, and what of the messages goes beneath the heads."""
        nodes = self.space.nodes
        for sr in self.space_rings:
            if now < sr.born or now - sr.born >= sr.life:
                continue
            n = nodes.get(sr.key) if sr.key else None
            cx, cy = (n.x, n.y) if n is not None else (sr.x, sr.y)
            frac = (now - sr.born) / max(1e-4, sr.life)
            e = ease_out(frac)
            rad = sr.r0 + (sr.r1 - sr.r0) * e
            if rad <= 0.2:
                continue
            reach = max(sr.r0, sr.r1) + sr.width + 6.0
            if clip_world is not None and not clip_world.intersects(QRectF(cx - reach, cy - reach, 2 * reach, 2 * reach)):
                continue
            fade = (1.0 - frac) ** 1.35
            alpha = sr.alpha * fade
            if alpha <= 1.0:
                continue
            spot = QPointF(cx, cy)
            p.setBrush(Qt.BrushStyle.NoBrush)
            pen = QPen(tinted(sr.colour, alpha), sr.width,
                       Qt.PenStyle.DashLine if sr.dashed else Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            if sr.dashed:
                pen.setDashPattern([3.2, 3.8])
            p.setPen(pen)
            p.drawEllipse(spot, rad, rad)
        self.flows.draw(p, now, over=False)

    def draw_flights(self, p: QPainter, now: float) -> None:
        """The sparks of bursts, and what of the messages goes over the heads."""
        self.world(p)
        p.setPen(Qt.PenStyle.NoPen)
        for sp in self.smoke:
            age = now - sp.born
            if age < 0.0 or age >= sp.life:
                continue
            frac = age / sp.life
            vis = min(1.0, frac / 0.08) * ((1.0 - frac) ** 1.45)
            rad = max(0.8, sp.r + sp.grow * age)
            spot = QPointF(sp.x, sp.y)
            _draw_star(p, spot, rad * 2.5, mixed(sp.colour, "#ffffff", 0.55).name(), 235 * vis, rot=age * 110.0)
        self.flows.draw(p, now, over=True)

    def draw_yours(self, p: QPainter, now: float) -> None:
        """Your answers' pictures, over everything, in screen pixels."""
        if not self.user_shots:
            return
        p.save()
        p.resetTransform()
        p.setOpacity(1.0)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        for shot in self.user_shots:
            spacepixels.draw(p, self.squares_of(shot, now), self.devicePixelRatioF())
        p.restore()
