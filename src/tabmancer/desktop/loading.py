"""The first reading on the window (Sinan's pick, 2026-12-24: the eight). Bit goes up from its floor and flies a figure
eight over the empty Space; every session read is left where it is as a dot in its project's colour, and two thin threads
in those colours trail behind it. The list in, each dot flies to its place and is that session's head (GraphSpace.gather),
Bit ends the eight it is in and lands; the window is yours from that moment. A key or a drag sends it down at once.

The panels show quiet bars till they know something, the top bar how many transcripts are read. All of it is drawn over
the window and takes no click; only the few pixels that change are drawn again (the reading's thread shares the GIL with
this one). With no motion, calm, no Bit or no room there is no flight: the bars and the count, and the heads are there.

A reading that failed: why, and Try again, where Up Next is (Failure). It stays till a reading goes through."""

from __future__ import annotations

import bisect
import functools
import math
import time
import zlib
from collections import deque
from typing import TYPE_CHECKING

from PySide6.QtCore import QEvent, QObject, QPoint, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap, QPolygonF, QRegion
from PySide6.QtWidgets import QApplication, QFrame, QLabel, QPushButton, QVBoxLayout, QWidget

from .. import bitart, bitmoves
from ..store import SESSIONS_STEP, Read
from . import bitpet, look, teamgraph
from .graphspace import LONE_TINT, LONE_TINTS
from .paint import clamp, tinted

if TYPE_CHECKING:
    from .main import MainWindow

FAILED = "Could not read your sessions"
FAILED_SUB = "Nothing was changed. It tries again by itself too."
TRY_AGAIN, TRYING = "Try again", "Trying again…"
READING = "Reading…"

FRAME_MS = 33
LONGEST_FRAME = 0.05  # seconds: the thread held up longer than this, the flight goes on from where it was, no leap
WAKING = 0.23  # on its floor, waking up, before it goes up
LAP = 2.5  # seconds for one eight
WIDE, TALL = 330.0, 150.0  # the eight's half width and half height, where there is room...
LEAST_WIDE, LEAST_TALL = 120.0, 52.0  # ...and the least it is flown in
BIG = 1.35  # Bit's size in the air
BODY = 22.0  # from its feet to its middle, at size 1
UP_SECONDS = 0.62
HANG = 5200.0  # its weight, against which it leans into a turn
TRAIL_SECONDS = 2.1
QUICK = 1.0  # a reading shorter than this lays no dots: the heads grow at their places
LAY_EVERY = 0.10  # seconds between two open sessions' dots, for those read before it was up
DUST_APART, DUST_MOST = 5.0, 160  # the other transcripts' dots: none on another, and no more than this
HUE_LASTS = 0.22  # seconds a colour stays in the threads, however fast the files go by
BARS_GO, HEADS_IN = 0.35, 0.60  # seconds after the list is in: the quiet bars gone, the heads at their places
BAR, BAR_LIGHT = "#1e1e24", "#26262d"


def transcripts_words(done: int, of: int) -> str:
    return f"{done} of {of} transcripts" if of else "Scanning your agent workspaces…"


def ease(t: float) -> float:
    t = clamp(t)
    return t * t * (3 - 2 * t)


def back(t: float) -> float:
    """Over its size a little, then back to it."""
    t = clamp(t) - 1
    return 1 + 2.2 * t ** 3 + 1.2 * t ** 2


def mix(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def hue_of(project: str) -> str:
    """A project's colour, as Space has it for a session of no team."""
    return LONE_TINTS[zlib.crc32(project.encode("utf-8")) % len(LONE_TINTS)] if project else LONE_TINT


Spot = tuple[float, float]


def curve(p0: Spot, v0: Spot, p1: Spot, v1: Spot, took: float, u: float) -> Spot:
    """From p0 to p1 in `took` seconds, leaving at the speed v0 and coming in at v1 (a cubic Hermite)."""
    a, b, c, d = 2 * u ** 3 - 3 * u ** 2 + 1, u ** 3 - 2 * u ** 2 + u, -2 * u ** 3 + 3 * u ** 2, u ** 3 - u ** 2
    return (a * p0[0] + b * took * v0[0] + c * p1[0] + d * took * v1[0],
            a * p0[1] + b * took * v0[1] + c * p1[1] + d * took * v1[1])


class Way:
    """Where Bit is at each moment: up from its floor, eights, home. It leaves the eight only at its far end on the
    floor's side, on the way up: so the eight it is in when the list comes is always ended, and none after it begun."""

    STEPS = 720

    def __init__(self, home: Spot, middle: Spot, wide: float, tall: float, start: float) -> None:
        self.middle, self.wide, self.tall = middle, wide, tall
        self.side = 1.0 if home[0] <= middle[0] else -1.0  # its floor at the right: the eight the other way round
        n = self.STEPS
        steps = [math.hypot(*self.slope(math.tau * i / n)) * math.tau / n / self.pace(math.tau * i / n)
                 for i in range(n)]
        self.speed = sum(steps) / LAP  # pixels a second, at pace 1
        self.when = [0.0]
        for step in steps:
            self.when.append(self.when[-1] + step / self.speed)
        self.start, self.home = start, home
        self.in_at = start + UP_SECONDS  # in the eight from here on
        self.out_at = self.down_at = math.inf  # out of it, and on its floor: known once it is told to land
        self.out_from: tuple[Spot, Spot] = ((0.0, 0.0), (0.0, 0.0))
        self.floor = home

    @staticmethod
    def pace(f: float) -> float:
        """Slower over the tops, faster through the middle and falling: it has weight."""
        return (1.0 - 0.34 * math.exp(-((math.sin(2 * f) + 1) / 0.55) ** 2)
                + 0.20 * math.exp(-(math.sin(f) / 0.45) ** 2) + 0.12 * max(0.0, math.sin(2 * f)))

    def place(self, f: float) -> Spot:
        return self.middle[0] + self.side * self.wide * math.sin(f), self.middle[1] + self.tall * math.sin(2 * f)

    def slope(self, f: float) -> Spot:
        return self.side * self.wide * math.cos(f), 2 * self.tall * math.cos(2 * f)

    def moving(self, f: float) -> Spot:
        x, y = self.slope(f)
        v = self.speed * self.pace(f) / max(1e-6, math.hypot(x, y))
        return x * v, y * v

    def time_of(self, f: float) -> float:
        """Seconds into a lap it is at this phase."""
        return self.when[int(f / math.tau * self.STEPS)]

    def phase(self, t: float) -> float:
        t = (t - self.in_at) % LAP
        i = max(0, min(self.STEPS - 1, bisect.bisect_right(self.when, t) - 1))
        a, b = self.when[i], self.when[i + 1]
        return math.tau * (i + (t - a) / max(1e-9, b - a)) / self.STEPS

    def at(self, t: float) -> Spot:
        if t >= self.down_at:
            return self.floor
        if t >= self.out_at:
            took = self.down_at - self.out_at
            (x, y), v = self.out_from
            return curve((x, y), v, self.floor, (-self.side * 120.0, 190.0), took, (t - self.out_at) / took)
        if t < self.in_at:
            return curve(self.home, (self.side * 260.0, -120.0), self.place(0.0), self.moving(0.0), UP_SECONDS,
                         clamp((t - self.start) / UP_SECONDS))
        return self.place(self.phase(t))

    def velocity(self, t: float, over: float = 0.058) -> Spot:
        (ax, ay), (bx, by) = self.at(t - over), self.at(t + over)
        return (bx - ax) / (2 * over), (by - ay) / (2 * over)

    def push(self, t: float, over: float = 0.058) -> Spot:
        """Its acceleration, a moment's mean."""
        (ax, ay), (x, y), (bx, by) = self.at(t - over), self.at(t), self.at(t + over)
        return (ax - 2 * x + bx) / over ** 2, (ay - 2 * y + by) / over ** 2

    def finish(self, t: float, floor: Spot) -> None:
        """The list is in: home at the end of the eight it is in."""
        if self.out_at < math.inf:
            return
        out = 1.5 * math.pi - 0.04
        lap = max(0, math.ceil((t - self.in_at - self.time_of(out)) / LAP))
        self.leave(self.in_at + lap * LAP + self.time_of(out), floor, self.place(out), self.moving(out))

    def land(self, t: float, floor: Spot) -> None:
        """Home now, from wherever it is."""
        if t < self.out_at:
            self.leave(t, floor, self.at(t), self.velocity(t, 0.01))

    def leave(self, t: float, floor: Spot, spot: Spot, moving: Spot) -> None:
        self.out_at, self.out_from = t, (spot, moving)
        self.aim(floor)

    def aim(self, floor: Spot) -> None:
        """Its floor, moved or known at last: down there from where it leaves the eight."""
        self.floor = floor
        self.down_at = self.out_at + max(0.62, min(0.95, math.dist(self.out_from[0], floor) / 840.0))

    def trick(self, t: float) -> tuple[str, float]:
        """What it does for show at t, and how far into it: through the crossing a roll, over the far loop a flip, a
        wave on the way; one an eight, never the same twice running."""
        lap = math.floor((t - self.in_at) / LAP)
        if lap < 0:
            return "", 0.0
        what = ("roll", "flip", "wave")[lap % 3]
        a, b = {"roll": (0.80, 1.24), "flip": (0.60, 0.92), "wave": (0.30, 0.62)}[what]
        begins, ends = (self.in_at + lap * LAP + self.time_of(x * math.pi) for x in (a, b))
        if begins <= t <= ends and begins < self.out_at:
            return what, (t - begins) / (ends - begins)
        return "", 0.0


@functools.lru_cache(maxsize=96)
def _body(turn: int, look_x: int, look_y: int, eyes: str, arms: int):
    """Bit in the air in one stance, its flames not yet (some 13 ms each: few stances, each made once)."""
    pose = bitmoves.steady(bitart.Pose(
        lift=9.5, squash=1.04, turn=float(turn % 360), tilt=look_x * 5.0, tucked=True, left_foot=2.4, right_foot=1.8,
        left=bitart.Arm("raise", -24.0) if arms < 0 else bitart.Arm("hang", float(arms)),
        right=bitart.Arm("hang", 36.0 if arms < 0 else float(arms)),
        eyes=eyes, look=(look_x * 1.8, look_y * 1.0), antenna=-look_x * 12.0, beacon=1.0, chest=1.0))
    return pose, bitpet._base_sprite(bitart.Frame(pose), True)[0]


@functools.lru_cache(maxsize=192)
def flier(turn: int, look_x: int, look_y: int, eyes: str, arms: int, flames: int) -> QPixmap:
    """Bit in the air, its jetpack burning. arms: how far out they hang, -1 one waving."""
    pose, image = _body(turn, look_x, look_y, eyes, arms)
    image = image.copy()
    bitpet._paint_jetpack(image, pose, (1.0, flames, 1))
    made = QPixmap.fromImage(image)
    made.setDevicePixelRatio(float(bitpet.RENDER_SCALE))
    return made


@functools.lru_cache(maxsize=64)
def on_floor(action: str, beat: int) -> QPixmap:
    return bitpet.sprite(bitmoves.frame(action, bitmoves.Context(beat=beat, frame=beat)))


@functools.lru_cache(maxsize=2)
def touched_down(eyes: str) -> QPixmap:
    return bitpet.sprite(bitart.Frame(bitmoves.steady(bitart.Pose(
        squash=0.88, eyes=eyes, left=bitart.Arm("hang", 26.0), right=bitart.Arm("hang", 26.0), antenna=8.0))))


class Loading(QWidget):
    """The first reading, drawn over the whole window till the list is in and Bit is on its floor again."""

    retry = Signal()  # Try again
    landed = Signal()  # Bit is on its floor: the window's own from here (at once where it does not fly)
    over = Signal()  # nothing left to draw

    def __init__(self, window: MainWindow, with_bit: bool = True) -> None:
        super().__init__(window)
        self.setObjectName("loading")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.step, self.done_files, self.of = SESSIONS_STEP, 0, 0
        self.error = ""
        self.flies = with_bit and teamgraph.motion() == "full"
        self.moves = teamgraph.motion() == "full"
        self.t = 0.0
        self.last: float | None = None
        self.way: Way | None = None
        self.down = False  # landed told
        self.lean = 0.0  # degrees off upright, going into a turn
        self.trail: deque[tuple[float, Spot, Spot, str]] = deque()  # (when, left and right flame, colour)
        self.first_read: float | None = None
        self.unlaid: deque[Read] = deque()  # read, no dot yet: Bit is not in the eight
        self.dots: list[tuple[float, float, float, float, str]] = []  # (when, x, y, size, colour)
        self.spots: dict[str, Spot] = {}  # a session's dot: where its head comes from
        self.last_dot = (-1e9, (-1e9, -1e9))
        self.hues: list[str] = []  # the projects read, the last one last
        self.hue, self.hue_since = LONE_TINT, -1e9
        self.in_at: float | None = None  # when the list was in
        self.top_was: tuple[QRect, QPixmap] | None = None
        self.top_now: tuple[QRect, QPixmap] | None = None
        self.drawn = QRegion()  # what the last frame drew that moves
        self.pressed: QPoint | None = None
        self.listening: QObject | None = None
        self.failure: Failure | None = None
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.setInterval(FRAME_MS)
        self.timer.timeout.connect(self.on_frame)
        window.installEventFilter(self)
        self.setGeometry(window.rect())
        self.raise_()
        self.show()

    def win(self) -> MainWindow:
        return self.parentWidget()  # type: ignore[return-value]

    # --- what it is told ------------------------------------------------------------------------------------

    def told(self, step: str, done: int, of: int, read: Read | None = None) -> None:
        """A step of the reading (DashboardStore.progress): how many transcripts, and whose was the last."""
        if self.in_at is not None:
            return
        if step == SESSIONS_STEP:
            self.done_files, self.of = done, of
        self.step = step
        if self.first_read is None:
            self.first_read = time.monotonic()
        if read is not None and self.flies and not self.error and not self.down:
            self.unlaid.append(read)
            hue = hue_of(read.project)
            if not self.hues or self.hues[-1] != hue:
                self.hues.append(hue)
        if not self.timer.isActive():
            self.say_words()

    def words(self) -> str:
        """The top bar's, in place of the counts it does not have yet."""
        if self.error:
            return "Not read"
        return f"Reading {self.done_files} of {self.of}" if self.of else READING

    def say_words(self) -> None:
        self.win().canvas.top_hud.set_reading(self.words())

    def failed(self, error: str) -> None:
        """The reading failed: why, and Try again. A later one failing too: the same panel, its words anew."""
        self.error = error
        self.unlaid.clear()
        self.dots.clear()
        self.spots.clear()
        canvas = self.win().canvas
        if self.failure is None and canvas.activity_hud.isVisible() and not canvas.activity_hud.collapsed:
            self.win().pet.wait_on(canvas.activity_hud, 0.85)  # on the panel that says why
            self.win().pet.life.look("worried", 150)
        self.come_down()
        if self.failure is None:
            self.failure = Failure(self.win())
            self.failure.again.clicked.connect(self.try_again)
        self.failure.say(error)
        self.place()
        self.failure.show()
        self.failure.raise_()
        self.say_words()
        self.update()

    def try_again(self) -> None:
        if self.failure is not None:
            self.failure.again.setText(TRYING)
            self.failure.again.setEnabled(False)
        self.retry.emit()

    def list_read(self) -> None:
        """The list is in, the window about to show it: the top bar as it is now, for the way to the new one."""
        top = self.win().canvas.top_hud
        if self.moves and self.isVisible() and top.isVisible():
            self.top_was = (self.rect_of(top), top.grab())
        top.set_reading("")
        if self.failure is not None:
            self.failure.hide()
            self.failure.deleteLater()
            self.failure = None
        self.error = ""

    def list_shown(self) -> None:
        """The window shows the list: the dots go home as its heads, Bit ends its eight (over a list you read: it
        comes down at once), the quiet bars go."""
        self.in_at = self.t
        win = self.win()
        if not self.isVisible() or not self.moves:
            self.skip()
            return
        if self.top_was is not None and win.canvas.top_hud.isVisible():
            top = win.canvas.top_hud
            self.top_now = (self.rect_of(top), top.grab())
        space = win.teams.space
        if space.isVisible():
            quick = self.first_read is None or time.monotonic() - self.first_read < QUICK
            space.gather({} if quick else {sid: space.mapFrom(win, QPointF(*spot)) for sid, spot in self.spots.items()})
        if self.over_space():
            self.finish()
        else:
            self.come_down()
        self.unlaid.clear()
        if not self.timer.isActive():
            self.timer.start()
        self.update()

    def over_space(self) -> bool:
        win = self.win()
        return win.workspace_mode == "canvas" and win.canvas.mode == "space"

    # --- up, round and down ----------------------------------------------------------------------------------

    def sky(self) -> tuple[Spot, float, float] | None:
        """The eight's middle, half width and half height in the room there is; None where there is too little."""
        win = self.win()
        if win.workspace_mode == "canvas":
            canvas = win.canvas
            room = self.rect_of(canvas)
            left, right = room.left(), room.right()
            if canvas.left_hud.isVisible() and not canvas.left_hud.collapsed:
                left = self.rect_of(canvas.left_hud).right()
            if canvas.activity_hud.isVisible() and not canvas.activity_hud.collapsed:
                right = self.rect_of(canvas.activity_hud).left()
            top, bottom = room.top() + 56, self.rect_of(canvas.bottom_hud).top()
        else:
            room = self.rect_of(win.docks["Sessions"].widget())
            left, right, top, bottom = room.left(), room.right(), room.top(), room.bottom()
        wide = min(WIDE, (right - left) / 2 - min(90.0, (right - left) * 0.12))
        tall = min(TALL, (bottom - top) / 2 - 78.0)
        if wide < LEAST_WIDE or tall < LEAST_TALL:
            return None
        return ((left + right) / 2, top + (bottom - top) * 0.47), wide, tall

    def floor(self) -> Spot | None:
        """Bit's middle on its floor."""
        feet = self.win().pet.rest_spot()
        return None if feet is None else (feet.x(), feet.y() - BODY)

    def finish(self) -> None:
        home = self.floor()
        if self.way is not None and home is not None:
            self.way.finish(self.t, home)
        elif not self.down:
            self.touch_down()

    def come_down(self) -> None:
        home = self.floor()
        if self.way is not None and home is not None and self.t > self.way.start:
            self.way.land(self.t, home)
        elif not self.down:
            self.touch_down()

    def touch_down(self) -> None:
        self.way, self.flies, self.down = None, False, True
        self.win().teams.space.watch(None)
        self.trail.clear()
        self.update(self.drawn)
        self.landed.emit()

    def skip(self) -> None:
        """All of it at its end now."""
        self.timer.stop()
        if not self.down:
            self.touch_down()
        self.hush()
        self.hide()
        self.over.emit()

    def on_frame(self) -> None:
        now = time.monotonic()
        dt = min(LONGEST_FRAME, now - self.last) if self.last is not None else 0.0
        self.last = now
        self.advance(dt)

    def advance(self, dt: float) -> None:
        """A frame, dt seconds on."""
        self.t += dt
        if self.in_at is None:
            self.say_words()
        if self.way is None and self.flies:
            self.take_off()
        elif not (self.flies or self.down):
            self.touch_down()
        self.follow_top()
        moved = QRegion()
        if self.way is not None:
            moved = self.fly(dt)
        since = self.t - self.in_at if self.in_at is not None else -1.0
        if self.in_at is not None and since - dt < HEADS_IN:  # the bars, the dots and the top bar going
            for rect in self.fading():
                moved += rect
        self.update(self.drawn + moved)
        self.drawn = moved
        if self.down and since >= HEADS_IN:
            self.skip()
        elif self.down and self.in_at is None:
            self.timer.setInterval(100)  # only the count left to say

    def take_off(self) -> None:
        home, sky = self.floor(), self.sky()
        if sky is None or home is None:
            if self.t > 0.5 or sky is None:
                self.touch_down()
            return
        self.way = Way(home, *sky, self.t + WAKING)
        window = self.win().windowHandle()
        if window is not None:  # a key, a drag: heard where the window system tells them, so nothing else is looked at
            self.listening = window
            window.installEventFilter(self)

    def fly(self, dt: float) -> QRegion:
        way, t = self.way, self.t
        assert way is not None
        if t >= way.down_at + 0.14:
            self.touch_down()
            return QRegion()
        if t - dt < way.out_at <= t and (home := self.floor()) is not None:
            way.aim(home)  # its floor may have moved while it flew the rest of the eight
        if way.start <= t < way.down_at:
            (ax, ay), vx = way.push(t), way.velocity(t)[0]
            want = math.degrees(math.atan2(ax * 0.55 + vx * 2.0, max(900.0, HANG - ay * 0.55)))
            was, self.lean = self.lean, max(-62.0, min(62.0, mix(self.lean, want, 1 - math.exp(-dt / 0.067))))
            edge = min(1.0, (t - way.start) / 0.16, (way.down_at - t) / 0.16)
            if t > way.start + 0.05:
                for part in (0.5, 1.0):
                    self.trail.append((t - dt * (1 - part), *self.flames(t - dt * (1 - part), mix(was, self.lean, part) * edge),
                                       self.hue_now()))
            self.lay()
        while self.trail and self.t - self.trail[0][0] > TRAIL_SECONDS:
            self.trail.popleft()
        if self.in_at is not None and self.over_space():
            space = self.win().teams.space
            space.watch(space.mapFrom(self.win(), QPointF(*way.at(t))) if t < way.down_at - 0.1 else None)
        return self.reach()

    def reach(self) -> QRegion:
        """Where the threads, Bit and the dots just laid are."""
        found = QRegion()
        points = [(a, b) for _, a, b, _ in self.trail]
        for i in range(0, len(points), 8):
            some = [p for pair in points[i:i + 9] for p in pair]
            xs, ys = [x for x, _ in some], [y for _, y in some]
            found += QRect(math.floor(min(xs)) - 4, math.floor(min(ys)) - 4,
                           math.ceil(max(xs) - min(xs)) + 9, math.ceil(max(ys) - min(ys)) + 9)
        if self.way is not None:
            x, y = self.way.at(self.t)
            r = math.ceil(46 * self.scale(self.t))
            found += QRect(round(x) - r, round(y) - r, 2 * r, 2 * r)
        for when, x, y, size, _ in reversed(self.dots):
            if self.t - when > 0.4:
                break
            found += QRect(round(x - size) - 3, round(y - size) - 3, round(2 * size) + 6, round(2 * size) + 6)
        return found

    def scale(self, t: float) -> float:
        way = self.way
        if way is None or t < way.start or t >= way.down_at:
            return 1.0
        if t > way.out_at:
            return mix(BIG, 1.0, ease((t - way.out_at) / (way.down_at - way.out_at)))
        return mix(1.0, BIG, ease((t - way.start) / 0.4))

    def turned(self, t: float) -> float:
        """Its yaw: toward where it goes, all the way round in a roll."""
        assert self.way is not None
        vx, _ = self.way.velocity(t)
        what, u = self.way.trick(t)
        turn = max(-46.0, min(46.0, vx * 0.075))
        return turn + (math.copysign(360 * ease(u), vx) if what == "roll" else 0.0)

    def flames(self, t: float, lean: float) -> tuple[Spot, Spot]:
        """Where its two flames end: where the threads begin."""
        assert self.way is not None
        (x, y), k = self.way.at(t), self.scale(t)
        what, u = self.way.trick(t)
        flip = what == "flip"
        wide = 6.5 * k * math.cos(math.radians(self.turned(t)))
        far = 13 * k * (1 - math.sin(math.pi * u) if flip else 1.0)  # head over heels: through its middle, no bump
        up, a = math.radians(lean), math.radians(lean - (360 * ease(u) if flip else 0.0))
        cx, cy = x - math.sin(up) * far, y + math.cos(up) * far
        return (cx - math.cos(a) * wide, cy - math.sin(a) * wide), (cx + math.cos(a) * wide, cy + math.sin(a) * wide)

    # --- what was read -------------------------------------------------------------------------------------

    def hue_now(self) -> str:
        """The threads' colour: the project being read; the list in, through the last ones once more."""
        if self.hues and self.t - self.hue_since >= HUE_LASTS:
            self.hue_since = self.t
            if self.in_at is None:
                self.hue = self.hues[-1]
            else:
                self.hues.insert(0, self.hues.pop())
                self.hue = self.hues[-1]
        return self.hue

    def lay(self) -> None:
        """A dot for each session read, where Bit is: an open one's larger, the others' as dust, some of them."""
        way = self.way
        if way is None or self.t < way.in_at - 0.12 or self.t > way.out_at or self.in_at is not None:
            return
        x, y = self.way.at(self.t)
        while self.unlaid:
            read = self.unlaid[0]
            when, spot = self.last_dot
            if read.open and self.t - when < LAY_EVERY:
                return
            self.unlaid.popleft()
            r = zlib.crc32(read.session.encode("utf-8"))
            at = (x + r % 9 - 4, y + 13 * BIG + r // 9 % 9 - 4)
            self.spots[read.session] = at
            if read.open:
                self.dots.append((self.t, *at, 5.0, hue_of(read.project)))
                self.last_dot = (self.t, at)
            elif len(self.dots) < DUST_MOST and math.dist(at, spot) > DUST_APART:
                self.dots.append((self.t, *at, 1.5, hue_of(read.project)))
                self.last_dot = (when, at)

    # --- the window under it -------------------------------------------------------------------------------

    def follow_top(self) -> None:
        """The top bar gets its last width a moment after the list is in: its picture as it is by now, or both show."""
        if self.top_now is None:
            return
        top = self.win().canvas.top_hud
        if self.rect_of(top) != self.top_now[0]:
            self.update(self.top_now[0])
            self.top_now = (self.rect_of(top), top.grab())

    def rect_of(self, widget: QWidget) -> QRect:
        return QRect(widget.mapTo(self.win(), QPoint(0, 0)), widget.size())

    def quiet(self) -> list[tuple[QRect, str, bool]]:
        """The panels that have nothing to say yet: where, their title, and whether folded to a pill."""
        win = self.win()
        if win.workspace_mode != "canvas":
            return []
        canvas = win.canvas
        return [(self.rect_of(hud), title, hud.collapsed)
                for hud, title in ((canvas.left_hud, "PROJECTS"), (canvas.activity_hud, "UP NEXT")) if hud.isVisible()]

    def fading(self) -> list[QRect]:
        out = [rect for rect, _, _ in self.quiet()]
        out += [at[0] for at in (self.top_was, self.top_now) if at is not None]
        out += [QRect(round(x - s) - 3, round(y - s) - 3, round(2 * s) + 6, round(2 * s) + 6)
                for _, x, y, s, _ in self.dots]
        return out

    def place(self) -> None:
        self.setGeometry(self.win().rect())
        if self.failure is not None:
            win = self.win()
            canvas = win.canvas if win.workspace_mode == "canvas" else None
            if canvas is not None and canvas.activity_hud.isVisible() and not canvas.activity_hud.collapsed:
                box = self.rect_of(canvas.activity_hud)
                self.failure.put(box.left(), box.top(), box.width())
            else:
                room = self.rect_of(canvas if canvas is not None else win.docks["Sessions"].widget())
                wide = min(440, room.width() - 24)
                self.failure.put(room.center().x() - wide // 2, room.top() + max(60, room.height() // 3), wide)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        kind = event.type()
        if watched is self.listening:
            if kind == QEvent.Type.KeyPress:
                self.come_down()
            elif kind == QEvent.Type.MouseButtonPress:
                self.pressed = event.position().toPoint()  # type: ignore[attr-defined]
            elif kind == QEvent.Type.MouseButtonRelease:
                self.pressed = None
            elif (kind == QEvent.Type.MouseMove and self.pressed is not None
                  and (event.position().toPoint() - self.pressed).manhattanLength()  # type: ignore[attr-defined]
                  >= QApplication.startDragDistance()):
                self.pressed = None
                self.come_down()
        elif kind == QEvent.Type.Resize and watched is self.parentWidget():
            self.resized()
        return False

    def resized(self) -> None:
        """Another size: the eight in the room there is now, from the same place in it; the threads anew."""
        self.place()
        way, sky, home = self.way, self.sky(), self.floor()
        if way is not None and self.t < way.out_at:
            if sky is None or home is None:
                self.touch_down()
            else:
                self.way = Way(home, *sky, way.start)
                if self.in_at is not None:
                    self.way.finish(self.t, home)
            self.trail.clear()
            self.dots.clear()
        self.update()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.last = None
        self.timer.start()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        self.timer.stop()
        if self.in_at is not None and not self.down:  # the window put away in the middle of it
            self.touch_down()

    def hush(self) -> None:
        """Nothing listened to any more."""
        if self.listening is not None:
            self.listening.removeEventFilter(self)
            self.listening = None

    # --- drawn ----------------------------------------------------------------------------------------------

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        since = self.t - self.in_at if self.in_at is not None else -1.0
        self.draw_quiet(p, event.region(), since)
        self.draw_top(p, since)
        self.draw_dots(p, event.region(), since)
        self.draw_trail(p)
        self.draw_bit(p)

    def draw_quiet(self, p: QPainter, region: QRegion, since: float) -> None:
        a, ink = 1 - ease((since - 0.10) / 0.24), 1 - ease(since / 0.14)
        if a < 0.004:
            return
        for box, title, folded in self.quiet():
            if not region.intersects(box):
                continue
            if self.error and title == "UP NEXT" and not folded:  # the failure's panel stands here
                p.fillRect(box, QColor(look.GROUND))
                continue
            p.setPen(QPen(tinted(look.LINE, 255 * a), 1))
            p.setBrush(tinted(look.CARD, 255 * a))
            p.drawRoundedRect(QRectF(box).adjusted(0.5, 0.5, -0.5, -0.5), look.RADIUS, look.RADIUS)
            p.setFont(look.font(8.2, bold=True))
            p.setPen(tinted(look.MUTED, 255 * ink))
            p.drawText(QPointF(box.left() + 12, box.top() + (21 if folded else 24)), title)
            if folded:
                continue
            if title == "PROJECTS":
                tokens = QRectF(box.left() + 10, box.bottom() - 165, box.width() - 20, 155)
                if self.win().canvas.left_hud.tokens_folded or tokens.top() < box.top() + 150:
                    tokens = QRectF()
                bottom = tokens.top() - 14 if not tokens.isNull() else box.bottom() - 50.0
                self.bars(p, QRectF(box.left() + 26, box.top() + 58, box.width() - 60, bottom - box.top() - 58), 28.0, ink)
                if not tokens.isNull():
                    p.setPen(QPen(tinted(look.LINE, 255 * a), 1))
                    p.setBrush(tinted(look.GROUND, 255 * a))
                    p.drawRoundedRect(tokens, look.RADIUS_SMALL, look.RADIUS_SMALL)
                    p.setPen(tinted(look.MUTED, 255 * ink))
                    p.drawText(QPointF(tokens.left() + 17, tokens.top() + 21), "TOKENS")
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(tinted(BAR, 255 * ink))
                    step = min(28.0, (tokens.width() - 34) / 7)
                    for i in range(7):
                        p.drawRoundedRect(QRectF(tokens.left() + 17 + i * step, tokens.bottom() - 34, step * 0.6, 6), 2, 2)
            else:
                self.bars(p, QRectF(box.left() + 14, box.top() + 58, box.width() - 80, box.height() - 62), 24.0, ink)

    @staticmethod
    def bars(p: QPainter, box: QRectF, step: float, ink: float) -> None:
        p.setPen(Qt.PenStyle.NoPen)
        i = 0
        while box.top() + i * step + 8 <= box.bottom():
            p.setBrush(tinted(BAR_LIGHT if i % 3 == 0 else BAR, 255 * ink))
            wide = box.width() * (0.42 + zlib.crc32(b"%d" % i) % 40 / 100)
            p.drawRoundedRect(QRectF(box.left(), box.top() + i * step, wide, 8), 2, 2)
            i += 1

    def draw_top(self, p: QPainter, since: float) -> None:
        """The top bar widening from the few words it had to all it has to say."""
        k = ease(since / 0.30)
        if self.top_was is None or self.top_now is None or since < 0 or k >= 1:
            return
        (small, was), (big, now) = self.top_was, self.top_now
        real = self.rect_of(self.win().canvas.top_hud)  # under the picture, wider or narrower till the next frame
        p.fillRect(small.united(big).united(real), QColor(look.GROUND))
        box = QRectF(mix(small.left(), big.left(), k), big.top(), mix(small.width(), big.width(), k), big.height())
        p.setPen(QPen(QColor(look.LINE), 1))
        p.setBrush(QColor(look.CARD))
        p.drawRoundedRect(box.adjusted(0.5, 0.5, -0.5, -0.5), look.RADIUS, look.RADIUS)
        p.save()
        p.setClipRect(box)
        for (rect, picture), seen in (((small, was), 1 - ease(k * 2)), ((big, now), ease(k * 2 - 1))):
            if seen > 0:
                p.setOpacity(seen)
                p.drawPixmap(rect.topLeft(), picture)
        p.restore()

    def draw_dots(self, p: QPainter, region: QRegion, since: float) -> None:
        gone = 1 - ease(since / 0.12) if since >= 0 else 1.0  # the heads are there from the first frame on, growing
        dust = 1 - ease(since / 0.30)
        if dust <= 0:
            return
        p.setPen(Qt.PenStyle.NoPen)
        box = QRectF(region.boundingRect()).adjusted(-8, -8, 8, 8)
        for when, x, y, size, hue in self.dots:
            seen = 255 * gone if size > 2 else 165 * dust
            if seen > 1 and box.contains(x, y):
                r = size * back((self.t - when) / 0.30)
                p.setBrush(tinted(hue, seen))
                p.drawEllipse(QPointF(x, y), r, r)

    def draw_trail(self, p: QPainter) -> None:
        """Two thin threads, one from each flame, thinner and fainter the longer ago; they cross where it rolled."""
        points = list(self.trail)
        p.setBrush(Qt.BrushStyle.NoBrush)
        i = len(points) - 1
        while i > 0:
            j = i - 1  # a run of the same colour, three steps at the most
            while j > 0 and i - j < 3 and points[j][3] == points[i][3]:
                j -= 1
            left = 1 - (self.t - points[i][0]) / TRAIL_SECONDS
            colour = tinted(points[i][3], 235 * max(0.0, left) ** 1.1)
            if colour.alpha() > 3:
                pen = QPen(colour, 0.6 + 2.5 * left ** 1.5)
                pen.setCapStyle(Qt.PenCapStyle.FlatCap)
                p.setPen(pen)
                for side in (1, 2):
                    p.drawPolyline(QPolygonF([QPointF(*points[n][side]) for n in range(j, i + 1)]))
            i = j

    def draw_bit(self, p: QPainter) -> None:
        way, t = self.way, self.t
        if way is None:
            return
        if t < way.start or t >= way.down_at:
            x, y = way.home if t < way.start else way.floor
            picture = on_floor("wake", min(20, int((t - way.start + WAKING) * 50))) if t < way.start else (
                touched_down("worried" if self.error else "happy"))
            self.put(p, picture, x, y, 0.0, 1.0)
            return
        (x, y), (vx, vy) = way.at(t), way.velocity(t + 0.14)
        far = math.hypot(vx, vy) or 1.0
        what, u = way.trick(t)
        turn = self.turned(t)
        if what == "wave":
            turn *= 1 - math.sin(math.pi * u)
        turn = round(turn / 24) * 24 if what == "roll" else round(turn / 15) * 15
        ahead, down = vx / far, vy / far
        eyes = "star" if what in ("roll", "flip") else "happy" if what == "wave" else "open"
        arms = -1 if what == "wave" else 62 if what else 40
        flat = what == "roll"  # a turn's stances are many: one look for all of them
        picture = flier(turn % 360, 0 if flat else round(ahead * 1.2), 0 if flat else round(down * 0.9), eyes, arms,
                        int(t * 12) % 4)
        edge = min(1.0, (t - way.start) / 0.16, (way.down_at - t) / 0.16)
        spin = -360 * ease(u) if what == "flip" else 0.0
        self.put(p, picture, x, y, self.lean * edge + spin, self.scale(t))

    @staticmethod
    def put(p: QPainter, picture: QPixmap, x: float, y: float, angle: float, k: float) -> None:
        """Bit with its middle at (x, y)."""
        w, h = bitpet.SPRITE_W, bitpet.SPRITE_H
        p.save()
        p.translate(x, y)
        if angle:
            p.rotate(angle)
        p.drawPixmap(QRectF(-w / 2 * k, (BODY - h) * k, w * k, h * k), picture, QRectF(picture.rect()))
        p.restore()


class Failure(QFrame):
    """Why the sessions could not be read, and Try again."""

    def __init__(self, window: QWidget) -> None:
        super().__init__(window)
        self.setObjectName("loading-failed")
        self.setStyleSheet(
            f"QFrame#loading-failed {{ background:{look.CARD}; border:1px solid {look.EDGE_STRONG};"
            f" border-radius:{look.RADIUS_SMALL}px; }} QLabel {{ background:transparent; border:none; }}")
        column = QVBoxLayout(self)
        column.setContentsMargins(16, 14, 16, 14)
        column.setSpacing(8)
        self.title, self.why, self.sub = QLabel(FAILED), QLabel(""), QLabel(FAILED_SUB)
        for label, font, colour in ((self.title, look.ui_font(11, bold=True), look.TEXT),
                                    (self.why, look.font(8.4), look.AMBER), (self.sub, look.ui_font(9), look.MUTED)):
            label.setFont(font)
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setWordWrap(True)
            label.setStyleSheet(f"color:{colour};")
            column.addWidget(label)
        self.why.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.again = QPushButton(TRY_AGAIN)
        self.again.setObjectName("tryagain")
        self.again.setFont(look.ui_font(9.5, bold=True))
        self.again.setCursor(Qt.CursorShape.PointingHandCursor)
        self.again.setStyleSheet(
            f"QPushButton {{ color:{look.TEXT}; background:{look.LIFTED}; border:1px solid {look.MUTED};"
            f" border-radius:{look.RADIUS_SMALL}px; padding:5px 14px; }}"
            f"QPushButton:hover {{ border-color:{look.TEXT}; }} QPushButton:disabled {{ color:{look.MUTED}; }}")
        column.addWidget(self.again, 0, Qt.AlignmentFlag.AlignLeft)

    def say(self, error: str) -> None:
        self.why.setText(error.replace("\\", "\\\u200b").replace("/", "/\u200b"))  # a long path breaks at its folders
        self.again.setText(TRY_AGAIN)
        self.again.setEnabled(True)

    def put(self, x: int, y: int, wide: int) -> None:
        self.setFixedWidth(wide)
        self.setGeometry(x, y, wide, self.layout().heightForWidth(wide))
