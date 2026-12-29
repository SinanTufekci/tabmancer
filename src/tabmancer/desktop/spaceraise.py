"""Closed sessions brought back in Space: Tabmancer's staff comes down, and each face comes together again out of small
squares that rise from under it. It trembles once, opens its eyes and has its colour again.

The sessions open by themselves meanwhile and wait for nothing here: this only holds back how they look. A session that is
slow has some of its squares wait under it; one that does not come falls apart again, and stands there closed as before."""

from __future__ import annotations

import math
import random
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

from PySide6.QtCore import QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter

from . import faces, look
from .bitlooks import SPIRIT
from .paint import clamp, ease_out, mixed
from .poses import smooth

if TYPE_CHECKING:
    from .graphspace import GraphSpace, Member, Node

SPOOKY = True  # the sweet fright in it: eyes that open in the spirits' green, small ghosts, a breath of dark. False: none of it
GATHERS = 0.72  # seconds from a face's first square to its last
LAST_IN = 0.22  # those that waited come in, once its session is open
TREMBLES, FALLS = 0.2, 0.55
SOUL = 0.75  # its eyes from the spirits' green to their own colour
WAITS = 8.0  # after the staff came down, its session still not open: it falls apart again
APART, IN_ALL = 0.24, 2.0  # from one face to the next, and from the first to the last at the most
TRAVELS = 0.14  # the light from the staff to the first one
KEPT = 25.0  # it is awake here, though the last reading had it closed: so long at the most
OPEN = "open"  # under it till a reading says more
DARK, DARK_S = 0.2, 0.55
GHOSTS, GHOST_S = 3, 1.25  # so many faces have a small ghost among their squares
LEDGE = 11  # squares to each side of where it stands
GHOST = (".###.", "#####", "#o#o#", "#####", "#.#.#")
LIGHT, LIT, EYES = QColor(*SPIRIT), QColor(232, 255, 246), QColor(faces.FACE)
SHADES = 5  # a square goes from the spirits' green to its own colour in so many steps


@dataclass(frozen=True, slots=True)
class Square:
    x: float  # where it belongs, from the face's middle
    y: float
    shades: tuple[QColor, ...]
    late: float
    side: float  # where it comes from
    low: float
    turn: float
    waits: bool


@dataclass
class Rising:
    """One face on its way back."""

    session: str
    sets_off: float
    ghost: bool = False
    opened: float = math.inf  # its session is open since
    woke: float = math.inf
    lost: float = math.inf
    r: float = 0.0
    unit: float = 1.0
    picture: QImage | None = None
    squares: list[Square] = field(default_factory=list)

    @property
    def whole(self) -> float:
        return max(self.sets_off + GATHERS, self.opened + LAST_IN)

    def asleep(self) -> bool:
        return self.woke == math.inf


class Raising:
    """The faces on their way back in a space, and the light of the staff that calls them."""

    def __init__(self, space: GraphSpace) -> None:
        self.space = space
        self.rising: dict[str, Rising] = {}  # by session, in the order they rise
        self.kept: dict[str, float] = {}  # awake here before a reading says so: till when
        self.stands: Callable[[], QPointF | None] = lambda: None  # where its feet are, in the space; None: it is not here (any more)
        self.over: Callable[[], None] = lambda: None
        self.strike = math.inf  # when the staff comes down
        self.struck = False
        self.feet: QPointF | None = None
        self.stale: list[int] = []  # layers of the still picture (GraphSpace.cache) yet to be drawn again
        self.left = math.inf  # since when it is not there any more

    # --- which, and when ------------------------------------------------------------------------------------

    def node(self, session: str) -> Node | None:
        return next((n for n in self.space.space.alive() if n.session == session), None) if session else None

    def can(self, sessions: Iterable[str]) -> list[str]:
        """Those of them that stand here closed, and in sight."""
        if not (self.space.lively() and self.space.can_move()):
            return []
        ground, found = QRectF(self.space.rect()), []
        for session in dict.fromkeys(sessions):
            n = self.node(session)
            if n is not None and not n.live and session not in self.rising and ground.contains(self.space.to_screen(n.x, n.y)):
                found.append(session)
        return found

    def by_middle(self, sessions: list[str]) -> list[str]:
        """The ones to stand by, the best first: a team's lead, else the one in their middle."""
        ways = {s: n for s in sessions if (n := self.node(s)) is not None}
        if not ways:
            return []
        x, y = (sum(at) / len(ways) for at in zip(*((n.x, n.y) for n in ways.values()), strict=True))
        one_team = len({n.team for n in ways.values()}) == 1
        return sorted(ways, key=lambda s: (not (one_team and ways[s].lead), math.dist((ways[s].x, ways[s].y), (x, y))))

    def begin(self, sessions: list[str], after: float, stands: Callable[[], QPointF | None] | None = None) -> None:
        """These come back once the staff is down, in so many seconds: those near it first, a team's lead after its members.
        While it stands there for others: these at once."""
        now, more = self.space.now(), bool(self.rising)
        if not more:
            self.strike, self.struck, self.left = now + after, False, math.inf
            self.stands, self.feet = stands or (lambda: None), None
        ways = {s: n for s in sessions if (n := self.node(s)) is not None}
        if not ways:
            return
        x, y = (sum(at) / len(ways) for at in zip(*((n.x, n.y) for n in ways.values()), strict=True))
        far = {s: math.dist((n.x, n.y), (x, y)) for s, n in ways.items()}
        last = {n.team: max(far[s] for s, m in ways.items() if m.team == n.team) for n in ways.values() if n.team}
        order = sorted(ways, key=lambda s: (last[ways[s].team] + 0.1 if ways[s].lead and ways[s].team else far[s], s))
        apart, first = min(APART, IN_ALL / max(1, len(order) - 1)), max(self.strike, now) + TRAVELS
        for i, session in enumerate(order):
            self.kept.pop(session, None)
            self.rising[session] = Rising(session, first + i * apart, SPOOKY and i < GHOSTS)
        self.lift_out()

    def came(self, sessions: Iterable[str]) -> None:
        """These are open now."""
        for session in sessions:
            if (one := self.rising.get(session)) is not None:
                one.opened = min(one.opened, self.space.now())

    def busy(self) -> bool:
        return bool(self.rising or self.stale)

    def hides(self, n: Node) -> bool:
        """Whether its head is drawn here."""
        return bool(self.rising) and (one := self.rising.get(n.session)) is not None and one.asleep()

    def wakes(self, n: Node) -> bool:
        """Whether it has just come back this way."""
        return n.session in self.kept

    def soul(self, n: Node, now: float) -> float:
        """How much of the spirits' green is in its eyes."""
        one = self.rising.get(n.session) if SPOOKY and self.rising else None
        return 0.0 if one is None or one.asleep() else 1 - smooth((now - one.woke - 0.25) / (SOUL - 0.25))

    def held(self, members: list[Member], now: float) -> list[Member]:
        """The members as they are to look: closed until their squares are in, open from then on though the reading is older."""
        if not self.rising and not self.kept:
            return members
        out = []
        for m in members:
            one = self.rising.get(m.session)
            if one is not None and one.asleep():
                if m.live:
                    self.came((m.session,))
                    n = self.node(m.session)
                    if n is None:
                        m = replace(m, live=False, state="idle")
                    else:  # its words too: they change with its face
                        m = replace(m, live=False, state=n.state, model=n.model, colour=n.colour, mark=n.mark, activity=n.activity, context=n.context)
            elif m.session in self.kept:
                if m.live or now > self.kept[m.session]:
                    if one is None:
                        del self.kept[m.session]
                else:
                    m = replace(m, live=True, state="idle", model=OPEN, colour=look.MUTED, mark="", activity="", context=None)
            out.append(m)
        return out

    def clear(self) -> None:
        """All of it at once: out of sight, or no motion is wanted."""
        if not self.rising:
            return
        self.rising.clear()
        self.lift_out()
        self.ended()
        self.space.set_members(*self.space.last_set)

    def ended(self) -> None:
        self.strike, self.feet = math.inf, None
        self.over()

    def lift_out(self) -> None:
        """The still picture again, without the heads drawn here."""
        space = self.space
        if space.cache is not None:
            space.cache = space.cache[0], space.layer(space.draw_over, space.now()), space.cache[2]
        space.update()

    def freshen(self, now: float) -> list[QRect]:
        """The next of the still picture's layers that are from before one woke."""
        if not self.stale:
            return []
        space, which = self.space, self.stale.pop(0)
        if space.cache is None:  # all of it is drawn again anyway
            self.stale = []
            return []
        layers = list(space.cache)
        layers[which] = space.layer((space.draw_under, space.draw_over, space.draw_tops)[which], now)
        space.cache = tuple(layers)
        return [] if self.stale else [space.rect()]

    # --- a frame ----------------------------------------------------------------------------------------------

    def step(self, now: float) -> list[QRect]:
        """One frame on: where the space is to be drawn anew."""
        fresh = self.freshen(now)
        if not self.rising:
            return fresh
        at = self.stands()
        if not self.struck and (at is None or now >= self.strike):
            if at is None:  # it was taken away, or never came: they come back without it
                early = self.strike - now
                for one in self.rising.values():
                    one.sets_off -= max(0.0, early)
                self.strike, self.left = min(self.strike, now), -math.inf
            self.struck = True
        if self.struck and self.feet is not None and at is None and self.left == math.inf:
            self.left = now
        if at is not None and self.left == math.inf:
            self.feet = at
        woke = gone = False
        for session, one in list(self.rising.items()):
            if self.node(session) is None:
                del self.rising[session]
                gone = True
            elif one.asleep() and one.lost == math.inf:
                if one.opened == math.inf and now > max(self.strike, one.sets_off) + WAITS:
                    one.lost = now
                elif now >= one.whole + TREMBLES:
                    one.woke, self.kept[session], woke = now, now + KEPT, True
            elif now > (one.lost + FALLS if one.asleep() else one.woke + SOUL):
                del self.rising[session]
                gone = gone or one.asleep()  # its closed head is in the still picture again
        if woke:
            still = self.space.cache
            self.space.set_members(*self.space.last_set)
            if self.space.cache is None and still is not None:  # its layers one a frame, not all of them in this one
                self.space.cache, self.stale = still, [0, 1, 2]
        elif gone:
            self.lift_out()
        if not self.rising:
            self.ended()
            return [self.space.rect()]
        if (uncut := next((one for one in self.rising.values() if one.picture is None), None)) is not None:
            self.cut(uncut, self.node(uncut.session))  # one a frame, before its squares are wanted
        if SPOOKY and self.struck and self.feet is not None and now < self.strike + DARK_S + 0.03:
            return [self.space.rect()]
        areas = [QRectF(x - side, y - side, 2 * side, 2 * side).toAlignedRect() for x, y, side, _, _ in self.lights(now)]
        areas += fresh
        areas += [self.area(n) for session in self.rising if (n := self.node(session)) is not None]
        if self.feet is not None:
            x, y = self.feet.x(), self.feet.y()
            areas.append(QRectF(x - 7 * LEDGE - 8, y - 14, 14 * LEDGE + 16, 26).toAlignedRect())
        return areas

    def area(self, n: Node) -> QRect:
        spot, r = self.space.to_screen(n.x, n.y), n.radius * self.space.cam.s
        return QRectF(spot.x() - 2.2 * r - 4, spot.y() - 3.4 * r - 4, 4.4 * r + 8, 6.4 * r + 8).toAlignedRect()

    # --- drawing ----------------------------------------------------------------------------------------------

    def cut(self, one: Rising, n: Node) -> None:
        """Its closed face in squares; where many come back, fewer to each."""
        r = one.r = n.radius * 0.84  # as large as a closed one stands here (graphspace.CLOSED)
        wide, fine = math.ceil(r * 1.75), 3
        picture = QImage(2 * wide * fine, 2 * wide * fine, QImage.Format.Format_ARGB32_Premultiplied)
        picture.fill(0)
        p = QPainter(picture)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.scale(fine, fine)
        faces.closed(p, QPointF(wide, wide), r, n.cli, self.space.closed_ink(n), 255.0, seen=r * self.space.cam.s, lead=n.lead, key=n.key)
        p.end()
        unit = one.unit = r / (6.5 if len(self.rising) <= 4 else 5.0 if len(self.rising) <= 10 else 3.5)
        rng, many = random.Random(n.key), int(2 * wide / unit)
        for i in range(many):
            for j in range(many):
                x, y = (i + 0.5) * unit, (j + 0.5) * unit
                colour = picture.pixelColor(int(x * fine), int(y * fine))
                if colour.alpha() < 90:
                    continue
                up = clamp((wide + r - y) / (2 * r))
                shades = tuple(mixed(LIGHT.name(), colour.name(), k / (SHADES - 1)) for k in range(SHADES))
                one.squares.append(Square(x - wide, y - wide, shades, up * 0.26 + rng.random() * 0.10, rng.uniform(-0.85, 0.85) * r,
                                          r * rng.uniform(2.0, 2.7), rng.uniform(0, math.tau), up > 0.58 and rng.random() < 0.5))
        one.picture = picture

    def draw(self, p: QPainter, now: float) -> None:
        """All of it, over the heads and under the words."""
        if not self.rising:
            return
        space = self.space
        space.world(p)
        for session, one in self.rising.items():
            n = self.node(session)
            if n is not None and n.gone is None and one.asleep():
                p.save()
                self.draw_face(p, one, n, now)
                p.restore()
        p.setPen(Qt.PenStyle.NoPen)
        for session, one in self.rising.items():
            if (n := self.node(session)) is not None:
                self.draw_sparks(p, one, n, now)
                if one.ghost:
                    self.draw_ghost(p, one, n, now)
        p.resetTransform()
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        if self.feet is not None:
            self.draw_light(p, now)
            self.draw_ledge(p, now)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

    def draw_dark(self, p: QPainter, now: float) -> None:
        """The staff comes down: a breath of dark over the space."""
        gone = (now - self.strike) / DARK_S
        if SPOOKY and self.struck and self.feet is not None and 0 < gone < 1:
            p.fillRect(self.space.rect(), QColor(4, 6, 10, round(255 * DARK * math.sin(math.pi * gone ** 0.6))))

    def draw_face(self, p: QPainter, one: Rising, n: Node, now: float) -> None:
        if one.picture is None:  # not cut yet: as it stands there closed
            faces.closed(p, QPointF(n.x, n.y), n.radius * 0.84, n.cli, self.space.closed_ink(n), 255.0 * n.shade,
                         seen=n.radius * 0.84 * self.space.cam.s, lead=n.lead, key=n.key)
            return
        r, t, whole = one.r, now - one.sets_off, one.whole
        box = one.picture.width() / 6
        lost = clamp((now - one.lost) / FALLS)
        pale = 1 - 0.68 * smooth(t / 0.25)
        pale += (1 - pale) * smooth(lost)
        p.setOpacity(n.shade * (0.0 if now >= whole - 0.02 else pale))
        p.drawImage(QRectF(n.x - box, n.y - box, 2 * box, 2 * box), one.picture)
        p.setOpacity(n.shade)
        if now >= whole - 0.02:
            k = clamp((now - whole) / TREMBLES)
            p.drawImage(QRectF(n.x - box + r * 0.075 * math.sin(k * math.tau * 3) * (1 - 0.4 * k), n.y - box, 2 * box, 2 * box), one.picture)
            return
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        late = now - whole + LAST_IN  # those that waited are called in
        for s in one.squares:
            go = t - s.late
            if go <= 0:
                continue
            k = min(1.0, go / 0.36)
            if s.waits and k > 0.42:
                k = 0.42 if late <= 0 else max(0.42, min(1.0, late / LAST_IN))
            e = 1 - (1 - k) ** 2.6
            if e > 0.995:
                x, y = s.x, s.y
            else:
                x = s.side + (s.x - s.side) * e + math.sin(s.turn + now * 5) * r * 0.10 * (1 - e)
                y = s.low + (s.y - s.low) * e + math.sin(s.turn * 2 + now * 4) * r * 0.05 * (1 - e)
            side = one.unit * (0.62 + 0.42 * e)
            shade = clamp((k - 0.45) / 0.55)
            if lost:
                y += r * (0.5 + 0.9 * abs(math.sin(s.turn))) * lost ** 1.7
                x += math.cos(s.turn) * r * 0.5 * lost
                side *= 1 - lost
                shade = min(shade, 1 - lost)
            p.fillRect(QRectF(n.x + x - side / 2, n.y + y - side / 2, side, side), s.shades[int(shade * (SHADES - 1) + 0.5)])

    def draw_sparks(self, p: QPainter, one: Rising, n: Node, now: float) -> None:
        """A few small lights going up past it."""
        t, r = now - one.sets_off, one.r
        end = min(one.lost, one.whole + 0.45, one.woke + 0.4) - one.sets_off
        if not r or not 0 < t < end:
            return
        for i in range(6):
            a = (t * 0.85 + i / 6) % 1
            seen = min(1.0, a * 5) * (1 - a) * clamp(t / 0.2) * clamp((end - t) / 0.35)
            if seen < 0.03:
                continue
            x = n.x + (-1 if i % 2 else 1) * r * (1.15 + 0.18 * (i % 3)) + math.sin(a * 7 + i) * 1.5
            side = max(one.unit, r / 7) * (1.0 if i % 3 else 1.3)
            p.setOpacity(0.9 * seen)
            p.fillRect(QRectF(x - side / 2, n.y + r * (1.2 - 2.5 * a) - side / 2, side, side), LIT if i % 3 == 0 else LIGHT)
        p.setOpacity(1.0)

    def draw_ghost(self, p: QPainter, one: Rising, n: Node, now: float) -> None:
        """One of them has eyes: up past the face, and away over it."""
        u = (now - one.sets_off - 0.08) / GHOST_S
        if not 0 < u < 1 or not one.r or one.lost < now:
            return
        r, side = one.r, 1 if one.squares and one.squares[0].turn > math.pi else -1
        unit = r / 8
        x = n.x + side * r * (1.0 + 0.25 * math.sin(u * 7)) - 2.5 * unit
        y = n.y + r * (1.5 - 3.4 * ease_out(u)) - 2.5 * unit
        p.setOpacity(0.92 * clamp(u / 0.12) * clamp((1 - u) / 0.4) * n.shade)
        for j, row in enumerate(GHOST):
            for i, what in enumerate(row):
                if what == "." or (j == 4 and (i + int(u * 9)) % 2):
                    continue
                p.fillRect(QRectF(x + i * unit, y + j * unit, unit * 1.04, unit * 1.04), EYES if what == "o" else LIT if j == 0 else LIGHT)
        p.setOpacity(1.0)

    def draw_light(self, p: QPainter, now: float) -> None:
        """From where the staff came down to under each face."""
        for x, y, side, seen, colour in self.lights(now):
            p.setOpacity(seen)
            p.fillRect(QRectF(x - side / 2, y - side / 2, side, side), colour)
        p.setOpacity(1.0)

    def lights(self, now: float) -> Iterator[tuple[float, float, float, float, QColor]]:
        """Each square of it: its middle, its side, how clear, its colour."""
        if not self.struck or self.feet is None:
            return
        x0, y0 = self.feet.x() + 24, self.feet.y() + 1
        for session, one in self.rising.items():
            begin = max(self.strike, one.sets_off - 0.55)
            long = max(0.08, one.sets_off - begin)
            if not begin <= now < one.sets_off + 0.2 or (n := self.node(session)) is None:
                continue
            to = self.space.to_screen(n.x, n.y)
            low = to.y() + n.radius * self.space.cam.s * 1.5
            for i in range(8):
                k = (now - begin) / long - i * 0.05
                if 0 < k < 1:
                    e, side = k * k * (3 - 2 * k), 5.0 - i * 0.42
                    yield x0 + (to.x() - x0) * e, y0 + (low - y0) * e + 10 * math.sin(math.pi * e), side, 1 - i * 0.11, LIT if i < 2 else LIGHT

    def draw_ledge(self, p: QPainter, now: float) -> None:
        """What it stands on in the air: a line of squares, that runs out where the staff strikes, and is short while it waits."""
        t = now - self.strike + 0.1
        seen = clamp(t / 0.08) * (1 - smooth((now - self.left) / 0.3))
        if seen <= 0:
            return
        reach = int(3 + (LEDGE - 3) * smooth(t / 0.22) * (1 - 0.6 * smooth((t - 0.9) / 0.4)))
        for i in range(-reach, reach + 1):
            hop = 9 * math.sin(math.pi * clamp((now - self.strike - abs(i) * 0.014) / 0.24))
            p.setOpacity(seen * clamp(1.05 - abs(i) / (reach + 1)))
            p.fillRect(QRectF(self.feet.x() + i * 7 - 2.5, self.feet.y() + 2 - hop, 5, 4 if i % 4 else 5), LIGHT if i % 3 else LIT)
        p.setOpacity(1.0)


__all__ = ["LIGHT", "SPOOKY", "WAITS", "Raising", "Rising"]
