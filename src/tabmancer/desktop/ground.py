"""The floor of the space (graphspace) as messages use it: what every effect of the ground stands on, and no effect.

- Taken: what stands on the map (words, titles, questions, heads), as one coarse grid. Made once for where all that
  stands and kept (Keeper); every question to it after that is cheap: is this free, where is free ground of this size
  nearest to here, which way from one head to another runs over nobody's words.
- Way: such a way, and the floor's squares under it.
- Squares: how a square of the floor is painted: its colour, how high it stands, how much of it is seen.
- Stage: one scene at a time in all of the space. What else is said meanwhile, and what follows within a minute, is a
  small sign on its own link. It has no clock: it is told the time, and tells when it wants to be asked again (after:
  None while nobody talks, so nothing runs then). With motion reduced a scene is one still picture.

Taken, Way and Stage are numbers in, numbers out: no window. All places are the screen's, in pixels."""

from __future__ import annotations

import functools
import math
from bisect import bisect_left
from collections.abc import Callable, Hashable, Iterable, Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from PySide6.QtGui import QColor, QPainter

from . import look
from .paint import clamp, mixed

if TYPE_CHECKING:
    from .graphspace import GraphSpace

Spot = tuple[float, float]
Box = tuple[float, float, float, float]  # left, top, right, bottom
Head = tuple[str, float, float, float]  # whose, its middle, its radius

CELL = 6  # pixels: the grid of what is taken; a box takes every cell it touches
NEAR_RIM = 6.0  # a way begins and ends this far from a head's rim

# --- what is taken -------------------------------------------------------------------------------------


class Taken:
    """What stands on the map. A row of the grid is one whole number, a bit for each cell: a box is asked for, and a
    free place looked for along a whole row, in a few steps."""

    def __init__(self, sky: Box, words: Iterable[Box] = (), heads: Iterable[Head] = ()) -> None:
        """sky: the ground no panel lies on; words: all that is to stay readable; heads: everybody's."""
        self.sky = sky
        self.heads = tuple(heads)
        self.columns = max(0, int((sky[2] - sky[0]) // CELL))
        self.lines = max(0, int((sky[3] - sky[1]) // CELL))
        self.words = [0] * self.lines
        for box in words:
            self._take(self.words, box)
        self.all = list(self.words)
        for _, x, y, r in self.heads:
            self._take(self.all, (x - r, y - r, x + r, y + r))
        self._spread: dict[tuple[int, int, int, int], list[int]] = {}

    def _span(self, low: float, high: float, start: float, most: int) -> tuple[int, int]:
        """The cells from low to high, first and one past the last."""
        return max(0, math.floor((low - start) / CELL)), min(most, math.ceil((high - start) / CELL))

    def _take(self, rows: list[int], box: Box) -> None:
        a, b = self._span(box[0], box[2], self.sky[0], self.columns)
        c, d = self._span(box[1], box[3], self.sky[1], self.lines)
        if a < b:
            bits = ((1 << (b - a)) - 1) << a
            for j in range(c, d):
                rows[j] |= bits

    def inside(self, box: Box) -> bool:
        return (box[0] >= self.sky[0] and box[1] >= self.sky[1]
                and box[2] <= self.sky[2] and box[3] <= self.sky[3])

    def _hit(self, rows: list[int], box: Box) -> bool:
        a, b = self._span(box[0], box[2], self.sky[0], self.columns)
        c, d = self._span(box[1], box[3], self.sky[1], self.lines)
        if a >= b:
            return False
        bits = ((1 << (b - a)) - 1) << a
        return any(row & bits for row in rows[c:d])

    def on_words(self, box: Box) -> bool:
        """Whether a box touches a word (to a cell: rather yes than no)."""
        return self._hit(self.words, box)

    def is_free(self, box: Box) -> bool:
        return self.inside(box) and not self._hit(self.all, box)

    def near(self, reach: tuple[int, int, int, int], but: Sequence[str] = (), clear: float = 0.0) -> Callable[[float, float], bool]:
        """Asks whether something drawn at a spot, so many cells to its left, over it, to its right and under it, would
        touch a word there, or the spot is on a head (`clear` pixels round it with it; but: whose heads do not count).
        Off the open sky it would. The words are worked out once for a reach."""
        rows = self._spread.get(reach)
        if rows is None:
            rows = self._spread[reach] = self._spread_words(reach)
        rows = list(rows)
        for key, x, y, r in self.heads:
            if key not in but:
                r += clear
                a, b = self._span(x - r, x + r, self.sky[0], self.columns)
                c, d = self._span(y - r, y + r, self.sky[1], self.lines)
                if a < b:
                    bits, thin = ((1 << (b - a)) - 1) << a, ((1 << max(1, b - a - 2)) - 1) << (a + 1)
                    for j in range(c, d):
                        rows[j] |= thin if j in (c, d - 1) else bits  # round enough
        x0, y0, columns, lines = self.sky[0], self.sky[1], self.columns, self.lines

        def on(x: float, y: float) -> bool:
            i, j = int((x - x0) // CELL), int((y - y0) // CELL)
            return not (0 <= i < columns and 0 <= j < lines) or bool(rows[j] >> i & 1)

        return on

    def _spread_words(self, reach: tuple[int, int, int, int]) -> list[int]:
        left, over, right, under = reach
        wide = []
        full = (1 << self.columns) - 1
        for row in self.words:
            out = row
            for k in range(1, left + 1):
                out |= row << k
            for k in range(1, right + 1):
                out |= row >> k
            wide.append(out & full)
        return [functools.reduce(int.__or__, wide[max(0, j - over):j + under + 1], 0) for j in range(self.lines)]

    def free_near(self, x: float, y: float, wide: float, tall: float, far: float = math.inf, *,
                  off: Sequence[Box] = (), cost: Callable[[float, float], float] | None = None) -> Box | None:
        """The free ground of this size whose middle is nearest to a spot (to a cell), at most so far from it; None when
        there is none, or none with a cell to spare. off: more that it keeps off (a way); cost: what a middle there costs, in place of how far it is (never
        less than that)."""
        n, m = math.ceil(wide / CELL) + 1, math.ceil(tall / CELL) + 1  # wherever in a cell it begins
        if n > self.columns or m > self.lines:
            return None
        rows = self.all
        if off:
            rows = list(rows)
            for box in off:
                self._take(rows, box)
        fits = (1 << (self.columns - n + 1)) - 1
        left, top = self.sky[0] + n * CELL / 2, self.sky[1] + m * CELL / 2  # the middle of the first place
        want = round((x - left) / CELL)
        best, least = None, far
        for j in sorted(range(self.lines - m + 1), key=lambda j: abs(top + j * CELL - y)):
            my = top + j * CELL
            if abs(my - y) > least:
                break  # every row from here on is farther
            taken = 0
            for row in rows[j:j + m]:
                taken |= row
            free = ~taken & ((1 << self.columns) - 1)
            size = 1
            while size < n and free:  # a bit stays where n free ones begin
                step = min(size, n - size)
                free &= free >> step
                size += step
            free &= fits
            for i in self._from(free, want, int((least + CELL) // CELL) + 1 if least < math.inf else self.columns):
                mx = left + i * CELL
                away = math.hypot(mx - x, my - y)
                price = away if cost is None else max(away, cost(mx, my))
                if price < least or (best is None and price <= least):
                    best, least = (mx, my), price
                elif away >= least:
                    break
        if best is None:
            return None
        return best[0] - wide / 2, best[1] - tall / 2, best[0] + wide / 2, best[1] + tall / 2

    def _from(self, free: int, want: int, most: int) -> Iterable[int]:
        """The set bits, the nearest to `want` first."""
        want = max(0, min(self.columns - 1, want))
        up, down = free >> want, free & ((1 << want) - 1)
        above = want + (up & -up).bit_length() - 1 if up else None
        under = down.bit_length() - 1 if down else None
        while above is not None or under is not None:
            if under is None or (above is not None and above - want <= want - under):
                if above - want > most:
                    return
                yield above
                up = free >> (above + 1)
                above = above + (up & -up).bit_length() if up else None
            else:
                if want - under > most:
                    return
                yield under
                down = free & ((1 << under) - 1)
                under = down.bit_length() - 1 if down else None


class Keeper:
    """The one Taken of a map: made when it is first asked for, again only when what it was made for is another
    (state: whatever tells one layout and view from the next)."""

    def __init__(self) -> None:
        self.state: Hashable = None
        self.taken: Taken | None = None

    def get(self, state: Hashable, make: Callable[[], Taken]) -> Taken:
        if self.taken is None or state != self.state:
            self.state, self.taken = state, make()
        return self.taken

    def drop(self) -> None:
        self.taken = None


def heads_in(sp: GraphSpace) -> list[Head]:
    """Everybody's head in the space, on the screen."""
    s = sp.cam.s
    return [(n.key, at.x(), at.y(), n.radius * s) for n in sp.space.alive() for at in (sp.to_screen(n.x, n.y),)]


def taken_in(sp: GraphSpace) -> Taken:
    """What stands in the space now: its words, titles, questions and bars as they were drawn last, its heads, and the
    small map in its corner. To be made as a scene begins and kept until it ends."""
    sky = sp.open_sky()
    words = [(q.left(), q.top(), q.right(), q.bottom()) for q in (*sp.words_now(), sp.corner) if not q.isEmpty()]
    return Taken((sky.left(), sky.top(), sky.right(), sky.bottom()), words, heads_in(sp))


# --- the way from one to another -----------------------------------------------------------------------

BOWS = (0.0, 8.0, -8.0, 16.0, -16.0, 26.0, -26.0, 38.0, -38.0, 52.0, -52.0, 68.0, -68.0, 86.0, -86.0)  # pixels
LEANS = (0.0, -0.25, 0.25)  # a bow's top nearer to the one or the other, a share of the way
STEPS = 40  # points a way is made of
LOOKED_AT = 3  # one in so many of them is asked for while a way is looked for
FOOTPRINT = (2, 3, 2, 1)  # cells: what stands on a way reaches so far to its left, over it, to its right, under it
HEAD_CLEAR = 11.0  # pixels between a way and a head it passes
HIT, LEAN = 5.0, 8.0  # what a point on a word or a head costs, in pixels of bow; what a lean does


class Way:
    """A line on the screen, each point with how far along it is."""

    def __init__(self, points: Sequence[Spot]) -> None:
        self.points = tuple(points)
        far, out = 0.0, []
        for i, spot in enumerate(self.points):
            far += math.dist(spot, self.points[i - 1]) if i else 0.0
            out.append(far)
        self.along = tuple(out)
        self.long = far

    def at(self, d: float) -> tuple[float, float, float, float]:
        """The place so far along, and which way it goes there (a unit's length)."""
        if len(self.points) < 2:
            x, y = self.points[0] if self.points else (0.0, 0.0)
            return x, y, 1.0, 0.0
        d = max(0.0, min(self.long, d))
        i = max(1, min(len(self.points) - 1, bisect_left(self.along, d)))
        (ax, ay), (bx, by) = self.points[i - 1], self.points[i]
        long = (self.along[i] - self.along[i - 1]) or 1.0
        u = (d - self.along[i - 1]) / long
        return ax + (bx - ax) * u, ay + (by - ay) * u, (bx - ax) / long, (by - ay) / long

    def through(self, to: Callable[[float, float], Spot]) -> Way:
        """The same way in other numbers. A scene keeps its way in the map's own (GraphSpace.to_world) and has it on the
        screen (to_screen) for each view: it goes along with a drag and is not looked for again."""
        return Way([to(x, y) for x, y in self.points])

    def cells(self, half: float, side: int, start: Spot = (0.0, 0.0)) -> list[tuple[int, int, float, float]]:
        """The floor's squares within `half` of it, the farthest up first, as they are painted: column, row, how far
        along, how far aside. side: how wide a square is; start: where the floor's first one has its middle."""
        got: dict[tuple[int, int], tuple[float, float]] = {}
        step = side / 2
        aside = [k * step for k in range(-int(half // step), int(half // step) + 1)]
        for n in range(int(self.long // step) + 1):
            x, y, dx, dy = self.at(n * step)
            for off in aside:
                cell = round((x - dy * off - start[0]) / side), round((y + dx * off - start[1]) / side)
                if cell not in got or abs(off) < got[cell][1]:
                    got[cell] = n * step, abs(off)
        return sorted(((i, j, d, off) for (i, j), (d, off) in got.items()), key=lambda c: (c[1], c[0]))


def way_between(a: Head, b: Head, taken: Taken, bow: float = 0.0, line: Sequence[Spot] = ()) -> Way:
    """From one head's rim to another's, over no words and through no other head, as near as it can to bowing `bow`
    pixels to one side (0: straight). line: the link's own way, taken when it is clear."""
    (ka, ax, ay, ar), (kb, bx, by, br) = a, b
    ar, br = ar + NEAR_RIM, br + NEAR_RIM

    def between(points: Iterable[Spot]) -> list[Spot]:
        return [q for q in points if (q[0] - ax) ** 2 + (q[1] - ay) ** 2 > ar * ar
                and (q[0] - bx) ** 2 + (q[1] - by) ** 2 > br * br]

    far = math.hypot(bx - ax, by - ay)
    if far <= ar + br:  # they all but touch
        return Way([((ax + bx) / 2, (ay + by) / 2)])
    mx, my = (ax + bx) / 2, (ay + by) / 2
    on = taken.near(FOOTPRINT, (ka, kb), HEAD_CLEAR)

    def hits(points: Iterable[Spot], most: float = math.inf) -> int:
        """How many of them lie on something; no more are asked for once there are `most`."""
        n = 0
        for x, y in points:
            if on(x, y):
                n += 1
                if n >= most:
                    break
        return n

    def curve(turn: Spot, shares: Iterable[tuple[float, float, float]]) -> list[Spot]:
        cx, cy = turn
        return between((p * ax + q * cx + r * bx, p * ay + q * cy + r * by) for p, q, r in shares)

    if line and not bow and len(own := between(line)) > 1 and not hits(own, 1):
        return Way(own)
    nx, ny = (ay - by) / far, (bx - ax) / far
    best, least = None, math.inf
    for out in sorted(BOWS, key=lambda out: abs(abs(out) - bow)):
        for lean in LEANS if out else (0.0,):
            cost = abs(abs(out) - bow) * 0.5 + abs(lean) * LEAN
            if cost >= least:
                continue
            turn = mx + nx * out * 2 + (bx - ax) * lean, my + ny * out * 2 + (by - ay) * lean
            cost += HIT * LOOKED_AT * hits(curve(turn, _SHARES[1::LOOKED_AT]), (least - cost) / (HIT * LOOKED_AT))
            if cost < least:
                best, least = turn, cost
    return Way(curve(best, _SHARES) or [(mx, my)])


# what the one's end, the bow's top and the other's end count for, at each point of a way
_SHARES = tuple(((1 - u) ** 2, 2 * u * (1 - u), u * u) for u in (i / STEPS for i in range(STEPS + 1)))

# --- the squares ---------------------------------------------------------------------------------------

SIDE, SIDES = 7.0, (6, 9)  # a square's side at zoom 1, and at any
SHADES = 24  # steps between the ground and a colour
FOOT_SHADE = 0.5  # the front of a square that stands, under its top
ANSWER = 0.32  # an answer is this much lighter


def side_at(zoom: float) -> int:
    return max(SIDES[0], min(SIDES[1], round(SIDE * zoom)))


@functools.lru_cache(maxsize=64)
def shades(colour: str) -> tuple[QColor, ...]:
    """A team's colours: from the ground's to its own, in SHADES steps."""
    return tuple(mixed(look.GROUND, colour, k / SHADES) for k in range(SHADES + 1))


@functools.lru_cache(maxsize=64)
def lighter(colour: str, share: float = ANSWER) -> str:
    return mixed(colour, "#ffffff", share).name()


class Squares:
    """The painter of one frame's squares: into a painter that draws in the screen's pixels, unsmoothed. Nothing is
    painted over a word."""

    def __init__(self, p: QPainter, taken: Taken) -> None:
        self.p, self.taken = p, taken

    def put(self, x: float, y: float, size: float, up: float, colour: str, seen: float, top: str = "",
            flies: bool = False) -> None:
        """A square with its corner at (x, y), standing `up` pixels high; seen: 0 to 1, how much of its colour.
        top: another colour on top of it; flies: in the air, with nothing under it."""
        shade = round(clamp(seen) * SHADES)
        left, foot, wide, high = round(x), round(y), round(size), max(0, round(up))
        if not shade or wide < 1:
            return
        if self.taken.on_words((left, foot - high, left + wide, foot + wide)):
            return
        self.p.fillRect(left, foot - high, wide, wide, shades(top or colour)[shade])
        if high and not flies:
            self.p.fillRect(left, foot - high + wide, wide, high, shades(colour)[round(shade * FOOT_SHADE)])


# --- whose turn it is ----------------------------------------------------------------------------------

FOLLOWS = 60.0  # seconds: what the same one says to the same one within this is a sign only
WAITS = 5.0  # an answer, and what is special, waits this long at most for the scene before it to end
STALE = 20.0  # a message older than this when it is told of is not shown at all
SIGN = 1.0  # seconds a sign takes
STILL, STILL_SIGN = 3.0, 1.5  # with motion reduced: how long the one still picture stands, and a sign


@dataclass(eq=False)
class Said:
    """A message, as the ground is told of it."""

    a: str  # whose it is and whom it is for: their dots
    b: str
    at: float  # when, in the clock the Stage is told
    size: int = 0  # how many letters it has: how large or slow its scene is
    kind: str = ""  # which effect: whoever plays it knows them
    answer: bool = False  # to something b said to a
    to: tuple[str, ...] = ()  # said to several at once (b is '' then): their dots
    special: bool = False  # your own, or the first between two teams: neither a sign for following soon nor for coming in between
    start: float = 0.0  # set by the Stage: since when its scene or its sign is there
    long: float = 0.0  # and how long that takes
    kept: dict = field(default_factory=dict)  # what its effect worked out for it (its way, its ground)

    def share(self, now: float) -> float:
        return clamp((now - self.start) / self.long) if self.long > 0 else 1.0


class Stage:
    """One scene at a time. What is said meanwhile is a sign on its own link; so is what follows within a minute from
    the same one to the same one. The answer to the scene that plays, and what is special, wait for its end (one of
    them, the special before the answer)."""

    def __init__(self, long_of: Callable[[Said], float], still: bool = False) -> None:
        """long_of: how many seconds a message's scene takes."""
        self.long_of = long_of
        self.still = still
        self.scene: Said | None = None
        self.next: Said | None = None
        self.signs: list[Said] = []
        self.last: dict[tuple[str, str], float] = {}

    def say(self, said: Said, now: float) -> str:
        """Told of a message: what becomes of it: 'scene', 'waits', 'sign', or '' (too old)."""
        self.step(now)
        if now - said.at > STALE:
            return ""
        before = self.last.get((said.a, said.b), -math.inf)
        self.last[said.a, said.b] = now
        if not said.special and now - before < FOLLOWS:
            return self._sign(said, now)
        if self.scene is None:
            self._begin(said, now)
            return "scene"
        answers = said.b == self.scene.a and (said.a == self.scene.b or said.a in self.scene.to)
        if (said.special or answers) and self._left(now) <= WAITS and (
                self.next is None or (said.special and not self.next.special)):
            if self.next is not None:
                self._sign(self.next, now)
            self.next = said
            return "waits"
        return self._sign(said, now)

    def _left(self, now: float) -> float:
        return self.scene.start + self.scene.long - now if self.scene is not None else 0.0

    def _begin(self, said: Said, now: float) -> None:
        said.start, said.long = now, STILL if self.still else self.long_of(said)
        self.scene = said

    def _sign(self, said: Said, now: float) -> str:
        """One sign for each link and way: another on it begins it anew."""
        said.start, said.long = now, STILL_SIGN if self.still else SIGN
        self.signs = [s for s in self.signs if (s.a, s.b) != (said.a, said.b)] + [said]
        return "sign"

    def step(self, now: float) -> None:
        """What is over goes, and what waited begins."""
        if self.scene is not None and self._left(now) <= 0:
            self.scene = None
            if self.next is not None:
                said, self.next = self.next, None
                self._begin(said, now)
        if self.signs:
            self.signs = [s for s in self.signs if now < s.start + s.long]
        if self.last and self.scene is None and not self.signs:
            self.last = {k: at for k, at in self.last.items() if now - at < FOLLOWS}

    def after(self, now: float) -> float | None:
        """In how many seconds it is to be drawn again: 0 for the next frame, None for not at all, as nobody talks.
        With motion reduced: when a still picture goes."""
        self.step(now)
        there = [*self.signs, *((self.scene,) if self.scene is not None else ())]
        if not there:
            return None
        return max(0.0, min(s.start + s.long for s in there) - now) if self.still else 0.0

    def calm(self, still: bool, now: float) -> None:
        """Motion reduced from now on, or moving again: what plays ends."""
        if still != self.still:
            self.still = still
            self.clear()

    def clear(self) -> None:
        """Another map, or nobody looks: nothing plays and nothing waits."""
        self.scene = self.next = None
        self.signs = []

    def forget(self, key: str) -> None:
        """This dot is gone, and all that was said to it or by it."""
        if self.scene is not None and key in (self.scene.a, self.scene.b):
            self.scene = None
        if self.next is not None and key in (self.next.a, self.next.b):
            self.next = None
        self.signs = [s for s in self.signs if key not in (s.a, s.b)]
        self.last = {k: at for k, at in self.last.items() if key not in k}


def sign_on(way: Way, share: float, still: bool = False) -> list[tuple[float, float, float]]:
    """The sign: three squares in the middle of a link, one after the other towards whom it is for: where each has
    its middle, and how much of it is there."""
    out = []
    for n in range(3):
        x, y, _, _ = way.at(way.long / 2 + (n - 1) * (SIDE + 2))
        u = clamp((share - 0.17 * n) / 0.62)
        out.append((x, y, 1.0 if still else math.sin(math.pi * u) ** 2))
    return out
