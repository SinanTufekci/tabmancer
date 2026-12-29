"""On trial: three more ways to open (loadspell.LOOK), each one scene from its start to the heads in their places.

"typed": an empty room and a cursor that writes a spell; what is read is written under it, a line a folder, a square a
session. The list in, that is Enter: the letters come apart into the faces, and the cursor is Tabmancer's eye.
"landing": it hangs up there, and a small spirit for each session read is drawn into its staff's flame, which grows. The
list in, it dives and lands with its staff on the floor; squares run out from there and each face they pass wakes.
"door": a large tab opens in the middle, and what is read comes out of it and waits outside, its folder's together. The
list in, they go to their places, and the tab closes: it is Tabmancer's head.

The rules of all three: the reading is not held up, the window is yours from the moment the list is in, the first face is
there 0.3 s after it and the last within 1 s, a key or a drag has all of it there at once."""

from __future__ import annotations

import math
import unicodedata
import zlib
from bisect import bisect_left, bisect_right
from dataclasses import dataclass, field, replace
from types import SimpleNamespace
from typing import TYPE_CHECKING

from PySide6.QtCore import QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QRegion

from ..bitart import GROUND, Frame
from ..store import SESSIONS_STEP
from . import bitfine
from .bitacts import eyes, hang
from .bitair import FPS, knelt
from .bitlooks import holding, raising
from .loading import BIG, BODY, Loading, Spot, Way, back, ease, hue_of, mix
from .loadspell import CELLS, SMOOTH, Gathering, Spell, soul
from .paint import clamp, mixed
from .stafflight import GLYPHS, HIT, LIT, SHADES, Thrown, _box, code_cells, code_spots, code_wide

if TYPE_CHECKING:
    from .graphspace import GraphSpace, Node

Piece = tuple[float, float, float, QColor]  # where, how large, its colour


def share(text: str, n: int = 0) -> float:
    """0 to 1, always the same for the same."""
    return (zlib.crc32(text.encode("utf-8", "surrogatepass")) >> 8 * n & 255) / 255


# --- what they have in common ------------------------------------------------------------------------------------


class Stay(Way):
    """No eight: it is at one place, and goes home from there once it is told how long it stays."""

    held_at = math.inf

    def at(self, t: float) -> Spot:
        return super().at(t) if t >= self.out_at else self.waits(t)

    def waits(self, t: float) -> Spot:
        return self.middle if self.held_at == math.inf else self.rests

    def trick(self, t: float) -> tuple[str, float]:
        return "", 0.0

    def hold(self, t: float, floor: Spot, rests: Spot, stays: float) -> None:
        self.held_from, self.held_at, self.rests = self.at(t), t, rests
        self.leave(t + stays, floor, rests, (0.0, -60.0))


class Opening(Spell):
    way_of: type[Stay] = Stay  # type: ignore[assignment]
    unseen = True  # Tabmancer, till the list is in

    def take_off(self) -> None:
        super().take_off()
        if self.way is not None:
            if self.unseen:  # nobody to wake up first
                self.way.start = self.way.in_at = self.t
            self.arrange()

    def arrange(self) -> None:
        """Where all of it goes in the room there is."""

    def ready(self) -> bool:
        return self.way is not None

    def gathers(self, space: GraphSpace) -> Gathering:
        raise NotImplementedError

    def hold(self, home: Spot) -> None:
        raise NotImplementedError

    def list_shown(self) -> None:
        win, way = self.win(), self.way
        space = win.teams.space
        if not (self.isVisible() and self.moves and self.over_space() and way is not None and self.ready()):
            Loading.list_shown(self)
            return
        self.in_at = self.t
        self.timer.setInterval(SMOOTH)
        self.gathering = self.gathers(space)
        if space.isVisible():
            space.gather_in_squares(self.gathering)
        self.hold(self.floor() or way.home)
        self.unlaid.clear()
        self.update()

    def come_down(self) -> None:
        way = self.way
        if way is not None and self.unseen and self.t < way.held_at + 0.4:
            way.start = math.inf  # nobody in the air: it is on its floor
        super().come_down()

    def resized(self) -> None:
        self.place()
        way, sky, home = self.way, self.sky(), self.floor()
        if way is None:
            return
        if sky is None or home is None or self.in_at is not None:
            self.come_down()
            return
        self.way = self.way_of(home, *sky, way.start)
        self.way.in_at = way.in_at
        self.souls.clear()
        self.arrange()
        self.update()

    def leave_marks(self, dt: float) -> None:
        """No trail."""

    def since(self) -> float:
        """Seconds since the list was in; less than 0: it is not."""
        return -1.0 if self.in_at is None else self.t - self.in_at

    def here(self, space: GraphSpace) -> Spot:
        """What to add to a place in the window for the same in the space."""
        at = space.mapFrom(self.win(), QPointF(0, 0))
        return at.x(), at.y()

    def draw_flight(self, p: QPainter) -> None:
        """On its way home."""
        x, y = self.way.at(self.t)
        vx, _ = self.way.velocity(self.t)
        turn = max(-40.0, min(40.0, vx * 0.075))
        edge = min(1.0, (self.t - self.way.out_at) / 0.16, max(0.0, self.way.down_at - self.t) / 0.16)
        pose = replace(holding(bitfine.Fine(lids=eyes("happy"), left=hang(30))), turn=turn, knees=0.4, left_foot=2.0, right_foot=1.5, beacon=1.0, chest=1.0)
        self.put(p, Frame(pose), x, y, self.lean * edge, self.scale(self.t), (1.0, int(self.t * 30), 1))

    def on_screen(self, x: float, y: float, k: float, pose: bitfine.Fine) -> Spot:
        """A design point of its head, how far that is from its middle."""
        at = bitfine.Drawing(pose).head.map(QPointF(x, y))
        return (at.x() - 55) * bitfine.SX * k, (BODY - 1) * k + (at.y() - GROUND) * bitfine.SY * k


# --- typed -------------------------------------------------------------------------------------------------------

SPELL, UNIT = "❯ wake --all", 3
EACH = 0.036  # seconds a letter of it
LINES, LINE = 6, 23.0  # folders written out, and pixels from one line to the next
NAMES = 186.0  # pixels for a folder's name, its squares from there on
INK = QColor(mixed(SHADES[2].name(), "#0b0c0f", 0.25))
OUT, ROBOT = 0.10, 0.46  # seconds from Enter: its body begins to be there, and is
GROWN = 1.7  # its size as it comes out of there
PIECES_MOST = 460  # squares on their way at once, all the faces together


def plain(text: str) -> str:
    """As the squares can write it."""
    small = unicodedata.normalize("NFKD", text.casefold().replace("ı", "i"))
    return "".join(c for c in small if c in GLYPHS).strip()


@dataclass
class Line:
    text: str
    x: float  # its left end
    y: float
    begins: float
    colour: QColor
    unit: int = 2
    each: float = 0.012
    until: float = 0.0  # where its next square goes
    picture: QImage | None = None
    cells: list[tuple[int, int, int]] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.wide = code_wide(self.text, self.unit) if self.text else 0
        self.cells = code_cells(self.text, code_spots(self.text, self.x + self.wide / 2, self.y, self.unit), self.unit)

    @property
    def ends(self) -> float:
        return self.begins + self.each * len(self.text)

    def letters(self, t: float) -> int:
        return max(0, min(len(self.text), int((t - self.begins) / self.each) + 1)) if t >= self.begins else 0

    def end(self, t: float) -> Spot:
        n = self.letters(t)
        return self.x + (code_wide(self.text[:n], self.unit) + self.unit * 2 if n else 0), self.y

    def area(self) -> QRect:
        return QRectF(self.x - 2, self.y - 4 * self.unit - 1, self.wide + 8 * self.unit, 8 * self.unit + 3).toAlignedRect()

    def draw(self, p: QPainter, t: float) -> None:
        n = self.letters(t)
        if n < len(self.text) or self.unit > 2:
            for i, x, y in self.cells:
                if i < n:
                    p.fillRect(x, y, self.unit, self.unit, LIT if t - self.begins - i * self.each < 0.10 else self.colour)
            return
        box = self.area()
        if self.picture is None:
            self.picture = QImage(box.size(), QImage.Format.Format_ARGB32_Premultiplied)
            self.picture.fill(0)
            q = QPainter(self.picture)
            for _, x, y in self.cells:
                q.fillRect(x - box.x(), y - box.y(), self.unit, self.unit, self.colour)
            q.end()
        p.drawImage(box.topLeft(), self.picture)


class Pieces(Gathering):
    """The faces out of what was written: some squares of each fly in from the letters, the rest come up between them."""

    def __init__(self, space: GraphSpace, after: float, middle: QPointF, souls: dict[str, tuple[QPointF, str, bool]], pool: list[Piece]) -> None:
        super().__init__(space, after, middle, souls)
        self.pool = pool
        self.left: list[Piece] = pool
        self.made: dict[str, QImage] = {}
        self.ways: dict[str, list[tuple[float, float, int, int, QColor, Piece | None]]] = {}
        self.began = 0.0

    def begin(self, now: float) -> None:
        super().begin(now)
        self.began = now + self.after
        many = min(40, min(PIECES_MOST, len(self.pool)) // max(1, len(self.heads)))  # each face its share of them
        order = sorted(range(len(self.pool)), key=lambda i: zlib.crc32(b"%d" % i))
        taken = 0
        for key, (begins, there) in self.heads.items():
            n = self.space.space.nodes[key]
            _, cells, _ = self.pictures[key] = self.cut(n)
            ways = []
            for i, (cx, cy, colour) in enumerate(sorted(cells, key=lambda c: zlib.crc32(b"%d %d" % c[:2]))):
                piece = None
                if i < many and taken < len(order):
                    piece = self.pool[order[taken]]
                    taken += 1
                last = there + 0.30 * i / len(cells)
                ways.append((last, max(begins, last - 0.30), cx, cy, colour, piece))
            self.ways[key] = ways
            self.made[key] = QImage(CELLS, CELLS, QImage.Format.Format_ARGB32_Premultiplied)
            self.made[key].fill(0)
        self.left = [self.pool[i] for i in order[taken:]]

    def draw(self, p: QPainter, now: float) -> None:
        p.save()
        p.resetTransform()
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        u = (now - self.began) / 0.26
        if u < 1:  # what no face needs falls out of its line
            for i, (x, y, side, colour) in enumerate(self.left):
                v = clamp(u * 1.3 - 0.3 * (i % 7) / 7)
                if v < 1:
                    _box(p, x + (i % 5 - 2) * 4 * v, y + 24 * v * v, side * (1 - v) + 0.4, colour)
        for key in self.heads:
            n = self.space.space.nodes.get(key)
            if n is not None:
                self.draw_pieces(p, n, now)
        for key, (begins, there) in self.heads.items():
            n = self.space.space.nodes.get(key)
            if n is not None and begins <= now < there + 0.16 and (come := self.souls.get(n.session)) is not None:
                self.draw_soul(p, n, self.space.to_screen(n.x, n.y), come, begins, there, now)
        p.restore()

    def draw_pieces(self, p: QPainter, n: Node, now: float) -> None:
        small, _, half = self.pictures[n.key]
        s, at, made = self.space.cam.s, self.space.to_screen(n.x, n.y), self.made[n.key]
        half *= s
        side, ways = 2 * half / CELLS, self.ways[n.key]
        done = bisect_right(ways, now, key=lambda w: w[0])
        for _, _, i, j, _, _ in ways[:done]:
            made.setPixelColor(i, j, small.pixelColor(i, j))
        p.setOpacity(n.shade)
        if done:
            p.drawImage(QRectF(at.x() - half, at.y() - half, 2 * half, 2 * half), made, QRectF(0, 0, CELLS, CELLS))
        for last, begins, i, j, colour, piece in ways[done:]:
            x, y = at.x() - half + (i + 0.5) * side, at.y() - half + (j + 0.5) * side
            if piece is None:
                if now > last - 0.07:
                    _box(p, x, y, side * 0.7, LIT)
                continue
            u = clamp((now - begins) / (last - begins))
            v = u * u * (3 - 2 * u)
            x0, y0, size, hue = piece
            bend = 0.18 * (1 if i % 2 else -1)
            bx, by = (x0 + x) / 2 - (y - y0) * bend, (y0 + y) / 2 + (x - x0) * bend
            _box(p, (1 - v) ** 2 * x0 + 2 * v * (1 - v) * bx + v * v * x, (1 - v) ** 2 * y0 + 2 * v * (1 - v) * by + v * v * y,
                 mix(size, side, v), hue if v < 0.35 else LIT if v < 0.8 else colour)
        p.setOpacity(1.0)


class Typed(Opening):
    def arrange(self) -> None:
        way = self.way
        x, y = way.middle
        wide = min(440.0, 2 * way.wide + 40)
        self.x0, self.right = x - wide / 2, x + wide / 2
        self.fits = max(0, min(LINES, int((2 * way.tall - 84) / LINE)))
        self.y0 = y - (62 + (self.fits + 1) * LINE) / 2
        self.spell = Line(SPELL, self.x0, self.y0, way.start + 0.10, SHADES[1], UNIT, EACH)
        self.count = Line("", self.x0, self.y0 + 38, self.spell.ends + 0.05, INK)
        self.rows: dict[str, Line] = {}
        self.more: Line | None = None
        self.folders: set[str] = set()
        self.typed: list[Line] = [self.spell]
        self.touched = QRegion(self.rect())  # what is written since the last frame
        self.eye: Spot = self.spell.end(0)

    # --- what was read ---

    def writes(self, text: str, y: float, colour: QColor) -> Line:
        line = Line(text, self.x0, y, max(self.t, self.typed[-1].ends, self.count.begins + 0.15), colour)
        line.until = self.x0 + NAMES
        self.typed.append(line)
        return line

    def lay(self) -> None:
        if self.in_at is not None:
            return
        while self.unlaid:
            read = self.unlaid.popleft()
            self.folders.add(read.project)
            line = self.rows.get(read.project)
            if line is None and len(self.rows) < self.fits and read.project:
                name = plain(read.project)
                while name and code_wide(name) > NAMES - 26:
                    name = name[:-1]
                hue = QColor(mixed(hue_of(read.project), "#d8dce4", 0.25))
                line = self.rows[read.project] = self.writes(name or "-", self.y0 + 66 + len(self.rows) * LINE, hue)
            if line is None:
                line = self.more
                if line is None:
                    line = self.more = self.writes("", self.y0 + 66 + self.fits * LINE, INK)
            step = 15.0 if read.open else 7.0
            if line.until + step > self.right - (0 if read.open else 60):
                continue
            when = max(self.t, line.ends)
            self.souls.append((when, line.until + step / 2, line.y, hue_of(read.project), read.open, read.session))
            line.until += step
        if self.more is not None and (over := len(self.folders) - len(self.rows)) and self.more.text != (text := f"+ {over} more"):
            self.more = self.again(self.more, text)
        reading = self.step == SESSIONS_STEP
        text = (f"reading {self.done_files} of {self.of}" if self.of else "reading") if reading else "joining the teams"
        if text != self.count.text:
            self.count = self.again(self.count, text, None if reading == self.count.text.startswith("reading") or not self.count.text else self.t)

    def again(self, line: Line, text: str, begins: float | None = None) -> Line:
        """The same line with other words: those there stay."""
        made = replace(line, text=text, begins=line.begins if begins is None else begins, picture=None)
        self.touched += line.area()
        self.touched += made.area()
        if line in self.typed:
            self.typed[self.typed.index(line)] = made
        return made

    # --- the list in ---

    def pool(self) -> list[Piece]:
        found: list[Piece] = []
        for line in (*self.typed, self.count):
            n = line.letters(self.t) if line is not self.spell else len(line.text)
            half = line.unit / 2
            found += [(x + half, y + half, float(line.unit), line.colour) for i, x, y in line.cells if i < n]
        return found + [(x, y, 4.0, QColor(hue)) for when, x, y, hue, is_open, _ in self.souls if not is_open and when <= self.t]

    def gathers(self, space: GraphSpace) -> Gathering:
        self.eye = self.cursor()
        dx, dy = self.here(space)
        souls = {whose: (QPointF(x + dx, y + dy), hue, True) for when, x, y, hue, is_open, whose in self.souls if is_open and when <= self.t}
        pool = [(x + dx, y + dy, side, colour) for x, y, side, colour in self.pool()]
        return Pieces(space, 0.0, QPointF(self.eye[0] + dx, self.eye[1] + dy), souls, pool)

    def hold(self, home: Spot) -> None:
        x, y = self.on_screen(45, 41, GROWN, self.stands())
        middle = self.way.middle
        spot = (max(middle[0] - self.way.wide, min(middle[0] + self.way.wide, self.eye[0] - x)), self.eye[1] - y)
        self.way.hold(self.t, home, spot, 0.95)

    def scale(self, t: float) -> float:
        way = self.way
        if way is None or t >= way.down_at:
            return 1.0
        return GROWN if t <= way.out_at else mix(GROWN, 1.0, ease((t - way.out_at) / (way.down_at - way.out_at)))

    def stands(self) -> bitfine.Fine:
        """Out of the cursor: it looks at you, is glad, and its staff goes up."""
        u = self.since()
        up = ease((u - ROBOT) / 0.18) * (1 - ease((u - 0.82) / 0.12))
        pose = raising(up, self.t)
        return replace(pose, lids=eyes("open") if u < ROBOT + 0.06 else eyes("happy"), look=(0.0, 0.0), tilt=0.0, lean=0.0, head_y=0.0,
                       knees=0.35, left_foot=2.0, right_foot=1.5, flare=1 + 0.6 * up)

    # --- drawn ---

    def cursor(self) -> Spot:
        """Where the next letter goes."""
        line = self.typed[0]
        for one in (*self.typed[1:], self.count):
            if one.text and one.begins <= self.t and one.begins >= line.begins:
                line = one
        x, y = line.end(self.t)
        return x + 4, y

    def souls_reach(self) -> QRegion:
        if self.in_at is not None or self.way is None:
            return QRegion()
        found, self.touched = self.touched, QRegion()
        for line in (*self.typed, self.count):
            if line.begins - 0.1 <= self.t <= line.ends + 0.2:
                found += line.area()
        x, y = self.cursor()
        found += QRect(round(x) - 10, round(y) - 14, 26, 28)
        beat = int(self.t * 5)
        for i, (when, x, y, _, is_open, _) in enumerate(self.souls):
            if -0.05 < self.t - when < 0.4 or is_open and i % 7 in (beat % 7, (beat - 1) % 7):
                found += QRect(round(x) - 8, round(y) - 8, 16, 16)
        return found

    def fading(self) -> list[QRect]:
        rects = Loading.fading(self)
        return [*rects, QRectF(self.x0 - 10, self.y0 - 20, self.right - self.x0 + 20, 90 + LINE * (self.fits + 1)).toAlignedRect()] if self.way is not None else rects

    def draw_dots(self, p: QPainter, region: QRegion, since: float) -> None:
        if self.way is None or self.in_at is not None:
            return
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        for line in (*self.typed, self.count):
            if line.text and region.intersects(line.area()):
                line.draw(p, self.t)
        for i, (when, x, y, hue, is_open, _) in enumerate(self.souls):
            age = self.t - when
            if age < 0 or not region.intersects(QRect(round(x) - 8, round(y) - 8, 16, 16)):
                continue
            if is_open:
                bob = 1 if int(self.t * 5 + i) % 7 == 0 else 0
                soul(p, x, y - bob, 1 if age < 0.09 else 2, LIT if age < 0.13 else QColor(mixed(hue, LIT.name(), 0.15)), int(self.t * 5 + i) % 7 < 3)
            else:
                _box(p, x, y, 6 if age < 0.10 else 4, LIT if age < 0.10 else QColor(mixed(hue, "#0b0c0f", 0.35)))
        busy = any(one.begins <= self.t < one.ends + 0.4 for one in (*self.typed, self.count))
        if busy or self.t % 0.9 < 0.5:
            x, y = self.cursor()
            tall = 21 if len(self.typed) == 1 and not self.count.letters(self.t) else 16
            p.fillRect(round(x), round(y - tall / 2), 9 if tall > 16 else 7, tall, LIT)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

    def draw_bit(self, p: QPainter) -> None:
        way, u = self.way, self.since()
        if way is None or u < 0:
            return
        if self.t >= way.out_at:
            if self.t < way.down_at:
                self.draw_flight(p)
            return
        (x, y), k, pose = way.rests, GROWN, self.stands()
        if u >= OUT:
            p.save()
            if u < ROBOT:
                p.setClipRegion(self.there(x, y, (u - OUT) / (ROBOT - OUT)), Qt.ClipOperation.IntersectClip)
            self.put(p, Frame(pose), x, y, 0.0, k, (0.8 * ease((u - ROBOT) / 0.1), int(self.t * 30), 1) if u > ROBOT else None)
            p.restore()
        if u < ROBOT:  # the cursor: two of them, and they are its eyes
            v = ease(u / 0.16)
            p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
            for side in (45, 65):
                dx, dy = self.on_screen(side, 41, k, pose)
                wide, tall = mix(9, 6.9 * bitfine.SX * k, v), mix(20, 12.4 * bitfine.SY * k, v)
                at = QPointF(mix(self.eye[0] + 4, x + dx, v), mix(self.eye[1], y + dy, v))
                p.fillRect(QRectF(at.x() - wide / 2, at.y() - tall / 2, wide, tall).toRect(), QColor(mixed(LIT.name(), QColor(*bitfine.EYE).name(), v)))
            p.setRenderHint(QPainter.RenderHint.Antialiasing)

    def there(self, x: float, y: float, u: float) -> QRegion:
        """What of it is there: squares, from its eyes outward."""
        side, found = 7, QRegion()
        for j in range(-11, 10):
            for i in range(-10, 11):
                far = math.hypot(i, j + 2) / 15
                if far * 0.72 + 0.28 * share(f"{i} {j}") < u:
                    found += QRect(round(x) + i * side, round(y) + j * side, side, side)
        return found

    def reach(self) -> QRegion:
        found = super().reach()
        if self.in_at is not None and self.way is not None and self.t < self.way.out_at + 0.05:
            x, y = self.way.rests
            found += QRect(round(x) - 90, round(y) - 100, 180, 180)
            if self.since() < 0.2:
                found += QRectF(QPointF(*self.eye), QPointF(x, y)).normalized().adjusted(-30, -30, 30, 30).toAlignedRect()
        return found


# --- landing -----------------------------------------------------------------------------------------------------

DIVES, KNEELS = 0.20, 0.80  # seconds from the list in to the floor, and there
RUNS = 0.36  # the squares' way to the farthest face
CIRCLES = 9  # open ones that go round the flame before they are drawn in
COMING_MOST = 70


class Dive(Stay):
    """Up over the middle, where it hangs; then down, faster and faster."""

    def top(self, t: float) -> Spot:
        x, y = self.middle
        return x + 10 * math.sin(t * 1.3), y - self.tall * 0.62 + 5 * math.sin(t * 2.1)

    def waits(self, t: float) -> Spot:
        if t >= self.held_at:
            u = clamp((t - self.held_at) / DIVES)
            v = u * u * (1.9 - 0.9 * u) - 0.10 * math.sin(math.pi * min(1.0, u * 2.4)) * (u < 1 / 2.4)
            (ax, ay), (bx, by) = self.held_from, self.rests
            return mix(ax, bx, max(0.0, v)), mix(ay, by, v)
        u = clamp((t - self.start) / (self.in_at - self.start))
        x, y = self.top(t)
        k = 1 - (1 - u) ** 3
        return mix(self.home[0], x, ease(u)), mix(self.home[1], y, k)


class Wave(Gathering):
    """Out from where it landed: squares jump off the floor, one here and one there, and a face is there once they are past."""

    def __init__(self, space: GraphSpace, near: QPointF) -> None:
        super().__init__(space, DIVES, near, {})
        self.hops: list[tuple[float, float, float, float, float]] = []  # when, where, how high, how large

    def begin(self, now: float) -> None:
        self.middle = self.clear_spot(self.middle)
        x0, y0 = self.middle.toTuple()
        heads = {n.key: self.space.to_screen(n.x, n.y) for n in self.space.space.alive() if n.key != "you"}
        far = {key: math.hypot(at.x() - x0, (at.y() - y0) * 1.25) for key, at in heads.items()}
        most = max([240.0, *far.values()])
        hit = now + self.after
        soon = max(0.0, RUNS * min(far.values(), default=0.0) / most - 0.04)  # the nearest one does not wait for it
        for key, d in far.items():
            there = hit + 0.05 + RUNS * d / most - soon
            self.heads[key] = there - 0.05, there
        for i in range(-int(x0) // 21, int(self.space.width() - x0) // 21 + 1):
            for j in range(-int(y0) // 21, int(self.space.height() - y0) // 21 + 1):
                a, b, c = (share(f"{i},{j}", n) for n in range(3))
                x, y = (i + a - 0.5) * 21, (j + b - 0.5) * 21
                d = math.hypot(x, y * 1.25)
                if c < 0.42 and 26 < d < most + 60:
                    self.hops.append((hit + RUNS * d / most + 0.17 * share(f"{i},{j}", 3) - 0.05, x0 + x, y0 + y, 5 + 11 * b * (1 - 0.6 * d / most), 3.0 + 3.4 * a))
        self.hops.sort()

    def clear_spot(self, near: QPointF) -> QPointF:
        """Its feet where nobody's face or name is, over the row nearest to the middle."""
        s, taken = self.space.cam.s, []
        for n in self.space.space.alive():
            at, r = self.space.to_screen(n.x, n.y), n.radius * self.space.cam.s
            taken += [QRectF(at.x() - r - 4, at.y() - r - 4, 2 * r + 8, 2 * r + 8), QRectF(at.x() - 58, at.y() + n.radius * s, 116, 34)]
        best, least = near, math.inf
        for i in range(-9, 10):
            for j in range(-6, 8):
                x, y = near.x() + i * 26, near.y() + j * 24
                if not (60 < x < self.space.width() - 60 and 80 < y < self.space.height() - 70):
                    continue
                box = QRectF(x - 40, y - 62, 80, 66)
                cost = math.hypot(i * 26, j * 24) + sum(both.width() * both.height() for one in taken if not (both := box.intersected(one)).isEmpty()) * 0.6
                if cost < least:
                    best, least = QPointF(x, y), cost
        return best

    def draw(self, p: QPainter, now: float) -> None:
        p.save()
        p.resetTransform()
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        for when, x, y, high, side in self.hops[bisect_left(self.hops, (now - 0.20,)):bisect_left(self.hops, (now,))]:
            u = (now - when) / 0.20
            _box(p, x, y - high * 4 * u * (1 - u), side * (1 - u) ** 0.6 + 0.4, SHADES[min(6, 1 + int(u * 6))])
        p.restore()
        super().draw(p, now)


class Landing(Opening):
    way_of = Dive
    unseen = False

    def arrange(self) -> None:
        self.fed, self.full = 0, 0.0  # spirits in its flame, and how large it is for them
        self.circling: list[tuple[float, str]] = []
        self.thrown = Thrown(1.1)

    def ready(self) -> bool:
        return self.t > self.way.start + 0.12

    # --- what was read ---

    def lay(self) -> None:
        if self.in_at is not None:
            return
        (x, y), wide, tall = self.way.middle, self.way.wide, self.way.tall
        while self.unlaid:
            read = self.unlaid.popleft()
            if len(self.souls) >= COMING_MOST and not read.open:
                self.fed += 1
                continue
            a, b = share(read.session), share(read.session, 1)
            side = 1 if share(read.session, 2) < 0.5 else -1
            self.souls.append((self.t, x + side * wide * (0.18 + 0.95 * a), y + tall * (0.25 + 0.75 * b), hue_of(read.project), read.open, read.session))

    def takes_long(self, i: int) -> float:
        return 0.75 + 0.55 * share(self.souls[i][5], 2)

    def soul_at(self, i: int, t: float) -> tuple[float, float, float]:
        """Up off the floor and round into the flame."""
        when, x0, y0, _, is_open, whose = self.souls[i]
        fx, fy = self.flame
        u = clamp((t - when) / self.takes_long(i))
        v = u * u * (2.2 - 1.2 * u)
        turn = 1.9 * v * (1 if x0 < fx else -1)
        dx, dy = (x0 - fx) * (1 - v), (y0 - fy) * (1 - v)
        x, y = dx * math.cos(turn) - dy * math.sin(turn), dx * math.sin(turn) + dy * math.cos(turn)
        if is_open:
            wide, a = 34 + 16 * share(whose, 1), math.tau * share(whose) + t * 2.6
            x, y = x + v * wide * math.cos(a), y + v * wide * 0.45 * math.sin(a)
        gone = ease(self.since() / 0.13)
        return fx + x * (1 - gone), fy + y * (1 - gone), -1.0

    def fly(self, dt: float) -> QRegion:
        self.flame = self.flame_spot()
        if self.in_at is None:
            kept, seen = [], sum(1 for one in self.souls if one[4])
            for i, one in enumerate(self.souls):
                there = self.t >= one[0] + self.takes_long(i)
                if there and (not one[4] or seen > CIRCLES):
                    seen -= one[4]
                    self.fed += 1
                    self.lamp = self.t
                else:
                    kept.append(one)
            self.souls = kept
        elif self.souls and self.since() > 0.14:
            self.souls.clear()
        self.full = mix(self.full, 1 - math.exp(-self.fed / 70), 1 - math.exp(-dt * 6))
        found = super().fly(dt)
        if self.way is not None and self.blow is None and self.in_at is not None and self.since() >= DIVES:
            self.blow = (self.t, *self.foot())
        return found

    def gathers(self, space: GraphSpace) -> Gathering:
        x, y = self.way.middle
        dx, dy = self.here(space)
        return Wave(space, QPointF(x + dx, y + dy + 20))

    def hold(self, home: Spot) -> None:
        space = self.gathering.space
        dx, dy = self.here(space)
        x, y = self.gathering.middle.toTuple()
        self.way.hold(self.t, home, (x - dx, y - dy - (BODY - 1) * BIG), DIVES + KNEELS)

    # --- drawn ---

    def pose(self) -> bitfine.Fine:
        way, t = self.way, self.t
        d = 1 if way.side > 0 else -1
        if t < way.held_at + DIVES:
            falls = ease((t - way.held_at) / 0.12)
            pose = raising(ease((t - way.start) / 0.5), t)
            large = 1 + 1.0 * self.full + 0.4 * max(0.0, 1 - (t - self.lamp) / 0.2)
            return replace(pose, knees=0.4 + 0.5 * falls, left_foot=2.0, right_foot=1.5, flare=large, lids=eyes("focused") if falls else eyes("happy" if self.t % 3.1 < 0.8 else "open"),
                           turn=10.0 * d, body=7.0 * d, blown=(0.0, -0.9 * falls) if falls else (0.1 * math.sin(t * 2), 0.1), left=hang(52 + 20 * falls))
        s = t - way.held_at - DIVES
        kneels = SimpleNamespace(land_for=KNEELS * FPS, land_bounce=(KNEELS - s) * FPS, land_cool=1.0, direction=d, waiting=False)
        made, _ = knelt(kneels)  # type: ignore[arg-type]
        return bitfine.Fine(**{**made, "flare": made["flare"] + 1.6 * max(0.0, 1 - s / 0.3)})

    def flame_spot(self) -> Spot:
        (x, y), k = self.way.at(self.t), self.scale(self.t)
        flame, _ = bitfine.staff_ends(self.pose())
        return x + (flame.x() - bitfine.BOX[0] / 2) * k, y + (BODY - 1) * k + (flame.y() - bitfine.BOX[1] + 1) * k

    def souls_reach(self) -> QRegion:
        found = QRegion()
        if self.way is None:
            return found
        if self.t < self.way.held_at + 0.3:
            x, y = self.flame
            found += QRect(round(x) - 64, round(y) - 40, 128, 80)
        for i in range(len(self.souls)):
            x, y, _ = self.soul_at(i, self.t)
            found += QRect(round(x) - 9, round(y) - 9, 18, 18)
        return found

    def fading(self) -> list[QRect]:
        return Loading.fading(self)

    def draw_dots(self, p: QPainter, region: QRegion, since: float) -> None:
        if self.way is None or not self.souls:
            return
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        for i, (when, _, _, hue, is_open, _) in enumerate(self.souls):
            x, y, _ = self.soul_at(i, self.t)
            age = self.t - when
            if is_open:
                soul(p, x, y, 1 if age < 0.09 else 2, QColor(mixed(hue, LIT.name(), 0.2)), int(self.t * 8 + i) % 2)
            else:
                _box(p, x, y, 5 if age < 0.12 else mix(4.5, 3, clamp(age / self.takes_long(i))), LIT if age < 0.12 else QColor(mixed(hue, LIT.name(), 0.15)))
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

    def draw_bit(self, p: QPainter) -> None:
        way, t = self.way, self.t
        if way is None:
            return
        if t < way.start or t >= way.down_at:
            Loading.draw_bit(self, p)
        elif t >= way.out_at:
            self.draw_flight(p)
        else:
            x, y = way.at(t)
            Loading.put(p, Frame(self.pose()), x, y, 0.0, self.scale(t), (0.8, int(t * 30), 1) if t < way.held_at else None)
        if self.blow is not None and t < self.blow[0] + HIT:
            p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
            self.thrown.draw(p, self.blow[1], self.blow[2], t - self.blow[0])
            p.setRenderHint(QPainter.RenderHint.Antialiasing)


# --- door --------------------------------------------------------------------------------------------------------

DOOR = 4.0  # how large the tab is, times Tabmancer's head
OPENS, CLOSES = 0.26, 0.36
STEPS_OUT = 0.24  # out of the door and down in front of it; then to its place
WALKS = 0.36
BLOCKS, BLOCK = 5, 66.0  # folders on each side, and pixels from one to the next


class Door(Opening):
    def arrange(self) -> None:
        _, y = self.way.middle
        self.large = min(DOOR, self.way.wide / 60, self.way.tall / 30)
        self.ground = y + 21 * self.large * bitfine.SY + 12
        self.first = 24 * self.large * 1.0 + 34  # from the middle to the first folder
        self.folders: dict[str, int] = {}
        self.blocks: dict[int, list[int]] = {}  # at each place, so many open and closed: more folders than places share them
        self.sides = max(1, min(BLOCKS, int((self.way.wide + 70 - self.first) / BLOCK)))
        self.out_last = -9.0

    # --- what was read ---

    def lay(self) -> None:
        if self.in_at is not None or self.t < self.way.start + OPENS:
            return
        while self.unlaid:
            read = self.unlaid.popleft()
            n = self.folders.setdefault(read.project, len(self.folders)) % (2 * self.sides)
            opened, shut = there = self.blocks.setdefault(n, [0, 0])
            side = 1 if n % 2 else -1
            x = self.way.middle[0] + side * (self.first + (n // 2 + 0.5) * BLOCK)
            if read.open:
                if opened >= 12:
                    continue
                spot = x + (opened % 4 - 1.5) * 14, self.ground - opened // 4 * 14
                there[0] += 1
            else:
                if shut >= 28:
                    continue
                spot = x + (shut % 7 - 3) * 7.5, self.ground + 16 + shut // 7 * 7.5
                there[1] += 1
            self.souls.append((self.t, *spot, hue_of(read.project), read.open, read.session))
            self.out_last = self.t

    def soul_at(self, i: int, t: float) -> tuple[float, float, float]:
        """Out of the door, down in front of it, and over to its place in small hops."""
        when, x1, y1, _, _, whose = self.souls[i]
        age, a = t - when, share(whose)
        mx = self.way.middle[0]
        x0, y0 = mx + (a - 0.5) * 60, self.ground - 14 * self.large * bitfine.SY
        side = 1 if x1 > mx else -1
        xd, yd = mx + side * (18 + 50 * a), self.ground + 12 + 12 * share(whose, 1)
        if age < STEPS_OUT:
            u = age / STEPS_OUT
            return mix(x0, xd, u), mix(y0, yd, u) - 60 * u * (1 - u), 1.0
        u = clamp((age - STEPS_OUT) / WALKS)
        return mix(xd, x1, ease(u)), mix(yd, y1, ease(u)) - abs(math.sin(u * math.pi * 3)) * 5 * (u < 1), 1.0

    def gathers(self, space: GraphSpace) -> Gathering:
        dx, dy = self.here(space)
        souls = {one[5]: (QPointF(x + dx, y + dy), one[3], one[4]) for i, one in enumerate(self.souls) for x, y, _ in (self.soul_at(i, self.t),)}
        x, _ = self.way.middle
        return Gathering(space, 0.0, QPointF(x + dx, self.ground + dy), souls)

    def hold(self, home: Spot) -> None:
        x, _ = self.way.middle
        self.way.hold(self.t, home, (x, self.ground - (BODY - 1) * BIG), 0.92)

    def scale(self, t: float) -> float:
        return BIG if self.way is not None and t <= self.way.out_at else super().scale(t)

    # --- drawn ---

    def door(self) -> tuple[float, float, float]:
        """How large it is, how far open (its height), and its foot."""
        t, way = self.t, self.way
        u = self.since()
        if u >= 0:
            k = ease(u / CLOSES)
            foot_small = way.rests[1] + self.on_screen(55, 60, BIG, self.stands())[1]
            return mix(self.large, BIG, k), 1.0, mix(self.ground, foot_small, ease(u / (CLOSES * 0.8))) - 16 * math.sin(math.pi * clamp(u / CLOSES))
        gives = max(0.0, 1 - (t - self.out_last) / 0.16)
        return self.large, max(0.04, back((t - way.start) / OPENS)) * (1 + 0.025 * gives), self.ground

    def stands(self) -> bitfine.Fine:
        """Its head on: it looks round, is glad and lifts its staff."""
        u = self.since() - CLOSES
        lands = math.exp(-max(0.0, u) * 9) * math.cos(max(0.0, u) * 21) if u >= 0 else 0.0
        up = ease((u - 0.12) / 0.16) * (1 - ease((u - 0.44) / 0.1))
        return replace(raising(up, self.t), squash=1 - 0.12 * lands, lids=eyes("wide") if u < 0.10 else eyes("happy"), look=(0.0, 0.0), tilt=0.0, lean=0.0, head_y=2.0 * lands, flare=1 + 0.6 * up)

    def draw_door(self, p: QPainter) -> None:
        k, high, foot = self.door()
        x, u = self.way.middle[0], self.since()
        peeks = u > 0.10 or 0.9 < (self.t - self.way.start) % 2.6 < 1.7 and self.t - self.way.start > 1.5
        side = 1 if (self.t - self.way.start) % 5.2 < 2.6 else -1
        pose = bitfine.Fine(lids=eyes("wide") if u >= 0 else eyes("open"), look=(0.0, 0.0) if u >= 0 else (4.0 * side, 1.0), off=not peeks)
        drawing = bitfine.Drawing(pose)
        under = drawing.head.map(QPointF(55, 60)).y()
        p.save()
        p.translate(x, foot)
        p.scale(1.0, high)
        p.translate(0, (GROUND - under) * bitfine.SY * k)
        drawing.begin(p, k)
        drawing.head_and_face(p)
        p.restore()
        p.restore()

    def door_box(self) -> QRect:
        x, half = self.way.middle[0], 48 * self.large * bitfine.SX
        return QRectF(x - half, self.ground - 66 * self.large * bitfine.SY, 2 * half, 72 * self.large * bitfine.SY).toAlignedRect()

    def souls_reach(self) -> QRegion:
        found = QRegion()
        if self.way is None:
            return found
        if self.t < self.way.out_at + 0.05:
            found += self.door_box()
        if self.in_at is not None:
            return found
        beat = int(self.t * 5)
        for i, (when, *_) in enumerate(self.souls):
            if self.t - when < STEPS_OUT + WALKS + 0.1 or i % 7 in (beat % 7, (beat - 1) % 7):
                x, y, _ = self.soul_at(i, self.t)
                found += QRect(round(x) - 9, round(y) - 9, 18, 18)
        return found

    def draw_dots(self, p: QPainter, region: QRegion, since: float) -> None:
        """The door is under them, and over Tabmancer's shoulders (draw_bit)."""

    def draw_bit(self, p: QPainter) -> None:
        way, u = self.way, self.since()
        if way is None:
            return
        if self.t >= way.out_at:
            if self.t < way.down_at:
                self.draw_flight(p)
            return
        if u >= 0.06:
            x, y = way.rests
            p.save()
            if u < CLOSES:  # its shoulders: its head is on its way
                neck = y + self.on_screen(55, 58, BIG, self.stands())[1]
                p.setClipRect(QRectF(x - 90, neck, 180, 90), Qt.ClipOperation.IntersectClip)
            Loading.put(p, Frame(self.stands()), x, y, 0.0, BIG)
            p.restore()
        if u < CLOSES:
            self.draw_door(p)
        if u < 0:
            self.draw_waiting(p)

    def draw_waiting(self, p: QPainter) -> None:
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        for i, (when, _, _, hue, is_open, _) in enumerate(self.souls):
            x, y, _ = self.soul_at(i, self.t)
            age = self.t - when
            if is_open:
                walks = age < STEPS_OUT + WALKS
                bob = 0 if walks else 1 if int(self.t * 5 + i) % 7 == 0 else 0
                soul(p, x, y - bob, 1 if age < 0.07 else 2, LIT if age < 0.12 else QColor(mixed(hue, LIT.name(), 0.15)), int(age * 14) % 2 if walks else int(self.t * 5 + i) % 7 < 3)
            else:
                _box(p, x, y, 5 if age < STEPS_OUT else 4, LIT if age < 0.10 else QColor(mixed(hue, "#0b0c0f", 0.3)))
        p.setRenderHint(QPainter.RenderHint.Antialiasing)


__all__ = ["Door", "Landing", "Typed"]
