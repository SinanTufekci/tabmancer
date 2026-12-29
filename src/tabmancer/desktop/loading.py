"""The first reading on the window: Tabmancer hangs over the empty Space, what is read goes into its staff's flame, and the
list in, it lands and the faces wake (landing.py). The window is yours from that moment; a key or a drag has every face
there and sends it home at once.

The panels show quiet bars till they know something, the top bar how many transcripts are read. All of it is drawn over
the window and takes no click; only the few pixels that change are drawn again (the reading's thread shares the GIL with
this one). With no motion, calm, no Bit or no room there is no flight: the bars and the count, and the heads are there.

A reading that failed: why, and Try again, where Up Next is (Failure). It stays till a reading goes through."""

from __future__ import annotations

import math
import time
import zlib
from collections import deque
from typing import TYPE_CHECKING

from PySide6.QtCore import QEvent, QObject, QPoint, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QRegion
from PySide6.QtWidgets import QApplication, QFrame, QLabel, QPushButton, QVBoxLayout, QWidget

from .. import bitart, bitmoves
from ..store import SESSIONS_STEP, Read
from . import bitfine, landing, look, teamgraph
from .bitbody import DT, Body
from .graphspace import LONE_TINT, LONE_TINTS
from .landing import Dive, Spot, Wave, ease, mix, share, soul
from .paint import clamp, mixed, tinted
from .stafflight import HIT, LIT, Thrown, _box

if TYPE_CHECKING:
    from .main import MainWindow

FAILED = "Could not read your sessions"
FAILED_SUB = "Nothing was changed. It tries again by itself too."
TRY_AGAIN, TRYING = "Try again", "Trying again…"
READING = "Reading…"

FRAME_MS = 33
LONGEST_FRAME = 0.05  # seconds: the thread held up longer than this, the flight goes on from where it was, no leap
WAKING = 0.23  # on its floor, waking up, before it goes up
WIDE, TALL = 330.0, 150.0  # half the width and height of the room the scene takes, where there is so much...
LEAST_WIDE, LEAST_TALL = 120.0, 52.0  # ...and the least it is played in
BIG = 1.35  # Bit's size in the air
BODY = 22.0  # from its feet to its middle, at size 1
SMOOTH = 16  # ms a frame from the list in till it is over
CIRCLES = 9  # open sessions' spirits that go round the flame before they are drawn in
COMING_MOST = 70  # spirits on their way at once: of more, the closed ones are in the flame at once
FILLS = 70.0  # spirits in the flame, and it is some two thirds as large as it gets
HEADS_IN = 0.60  # seconds after the list is in: the bars are gone
BAR, BAR_LIGHT = "#1e1e24", "#26262d"


def transcripts_words(done: int, of: int) -> str:
    return f"{done} of {of} transcripts" if of else "Scanning your agent workspaces…"


def hue_of(project: str) -> str:
    """A project's colour, as Space has it for a session of no team."""
    return LONE_TINTS[zlib.crc32(project.encode("utf-8", "surrogatepass")) % len(LONE_TINTS)] if project else LONE_TINT


def on_floor(action: str, beat: int) -> bitart.Frame:
    return bitmoves.frame(action, bitmoves.Context(beat=beat, frame=beat))


def touched_down(eyes: str) -> bitart.Frame:
    return bitart.Frame(bitart.Pose(
        squash=0.88, eyes=eyes, left=bitart.Arm("hang", 26.0), right=bitart.Arm("hang", 26.0), antenna=8.0))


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
        self.way: Dive | None = None
        self.down = False  # landed told
        self.body, self.owed = Body(), 0.0  # its weight, and the time its body is behind
        self.pose = bitfine.Fine()
        self.unlaid: deque[Read] = deque()  # read, no spirit yet: Bit is not on its way up
        self.souls: list[tuple[float, float, float, str, bool, str]] = []  # when, from where, the project's colour, open, whose
        self.fed, self.full, self.fed_at = 0, 0.0, -math.inf  # spirits in the flame, how large it is for them, the last one
        self.flame: Spot = (0.0, 0.0)
        self.blow: tuple[float, float, float] | None = None  # its staff's foot on the floor: when, where
        self.thrown = Thrown(1.1)
        self.wave: Wave | None = None
        self.in_at: float | None = None  # when the list was in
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
        if read is not None and self.flies and not self.error and not self.down:
            self.unlaid.append(read)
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
        self.souls.clear()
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
        """The list is in, the window about to show it: the bar goes from what is read to how it is, by itself."""
        self.win().canvas.top_hud.set_reading("")
        if self.failure is not None:
            self.failure.hide()
            self.failure.deleteLater()
            self.failure = None
        self.error = ""

    def list_shown(self) -> None:
        """The window shows the list: Bit lands and the faces wake (over a list you read, or not up yet: it goes home at
        once), the quiet bars go."""
        self.in_at = self.t
        win = self.win()
        if not self.isVisible() or not self.moves:
            self.skip()
            return
        space, way = win.teams.space, self.way
        if way is not None and self.over_space() and self.t > way.start + 0.12:
            at = space.mapFrom(win, QPointF(*way.middle))
            self.wave = Wave(space, QPointF(at.x(), at.y() + 20))
        if space.isVisible():
            space.gather(self.wave)
        if self.wave is not None and (self.wave.heads or not space.space.alive()):
            foot = space.mapTo(win, self.wave.foot)
            way.dive(self.t, (foot.x(), foot.y() - (BODY - 1) * BIG), self.floor() or way.home)
        else:
            self.come_down()
        self.unlaid.clear()
        self.timer.start(SMOOTH)
        self.update()

    def over_space(self) -> bool:
        win = self.win()
        return win.workspace_mode == "canvas" and win.canvas.mode == "space"

    # --- up, round and down ----------------------------------------------------------------------------------

    def sky(self) -> tuple[Spot, float, float] | None:
        """The scene's middle, half its width and half its height in the room there is; None where there is too little."""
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

    def come_down(self) -> None:
        """Home now; every face is there."""
        if self.wave is not None and self.wave.space.gathering is self.wave:
            self.wave.over()
            self.wave.space.gathered_till = self.wave.space.now()
        self.souls.clear()
        home = self.floor()
        if self.way is not None and home is not None and self.t > self.way.start:
            self.way.land(self.t, home)
        elif not self.down:
            self.touch_down()

    def touch_down(self) -> None:
        self.way, self.flies, self.down = None, False, True
        self.win().teams.space.watch(None)
        self.souls.clear()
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
        moved = QRegion()
        if self.way is not None:
            moved = self.fly(dt)
        since = self.t - self.in_at if self.in_at is not None else -1.0
        if self.in_at is not None and since - dt < HEADS_IN:  # the bars and the top bar going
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
        self.way = Dive(home, *sky, self.t + WAKING)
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
            way.aim(home)  # its floor may have moved while it stood there
        if t >= way.start:
            self.hold_itself(dt)
            self.flame = self.at_its(0)
            self.take_in()
            self.draw_in(dt)
        if self.blow is None and way.held_at + landing.DIVES <= t < way.out_at:
            self.blow = (t, *self.at_its(1))
        if self.in_at is not None and self.over_space():
            space = self.win().teams.space
            space.watch(space.mapFrom(self.win(), QPointF(*way.at(t))) if t < way.down_at - 0.1 else None)
        return self.reach()

    def hold_itself(self, dt: float) -> None:
        """Its body after the pose it is to have, as everywhere else (bitbody)."""
        assert self.way is not None
        self.owed += dt
        fed = max(0.0, 1 - (self.t - self.fed_at) / 0.2)
        wanted, wind, hard = landing.pose(self.way, self.t, self.full, fed)
        while self.owed >= DT - 1e-6:
            self.owed -= DT
            self.body.step(wanted, hard=hard, wind=wind)
        self.pose = self.body.show(wanted)

    def at_its(self, end: int) -> Spot:
        """Where its staff's flame (0) or its foot (1) is."""
        assert self.way is not None
        (x, y), k = self.way.at(self.t), self.scale(self.t)
        at = bitfine.staff_ends(self.pose)[end]
        return x + (at.x() - bitfine.BOX[0] / 2) * k, y + (BODY - 1) * k + (at.y() - bitfine.BOX[1] + 1) * k

    def reach(self) -> QRegion:
        """Where Bit, the spirits and what jumps off the floor are."""
        found, way = QRegion(), self.way
        if way is None:
            return found
        (x, y), r = way.at(self.t), math.ceil(46 * self.scale(self.t))
        found += QRect(round(x) - r, round(y) - r, 2 * r, 2 * r)
        if way.start <= self.t < way.held_at + 0.6:  # its flame, larger than elsewhere
            x, y = self.flame
            found += QRect(round(x) - 44, round(y) - 44, 88, 72)
        for i in range(len(self.souls)):
            x, y = self.soul_at(i)
            found += QRect(round(x) - 9, round(y) - 9, 18, 18)
        if self.blow is not None and self.t < self.blow[0] + HIT + 0.05:
            found += self.thrown.area(*self.blow[1:])
        return found

    def scale(self, t: float) -> float:
        way = self.way
        if way is None or t < way.start or t >= way.down_at:
            return 1.0
        if t > way.out_at:
            return mix(BIG, 1.0, ease((t - way.out_at) / (way.down_at - way.out_at)))
        return mix(1.0, BIG, ease((t - way.start) / 0.4))

    # --- what was read -------------------------------------------------------------------------------------

    def take_in(self) -> None:
        """A spirit for each session read, up off the floor under it."""
        if self.way is None or self.in_at is not None or self.t >= self.way.out_at:
            return
        (x, y), wide, tall = self.way.middle, self.way.wide, self.way.tall
        late = 0.5 if len(self.unlaid) > 8 else 0.0  # many at once (read before it was up): one after the other
        while self.unlaid:
            read = self.unlaid.popleft()
            if len(self.souls) >= COMING_MOST and not read.open or len(self.souls) >= 2 * COMING_MOST:
                self.fed += 1
                continue
            side = 1 if share(read.session, 2) < 0.5 else -1
            at = x + side * wide * (0.04 + 1.1 * share(read.session)), y + tall * (0.2 + 0.85 * share(read.session, 1))
            self.souls.append((self.t + late * share(read.session, 3), *at, hue_of(read.project), read.open, read.session))

    def takes(self, i: int) -> float:
        """Seconds it is on its way."""
        return 0.75 + 0.55 * share(self.souls[i][5], 2)

    def draw_in(self, dt: float) -> None:
        """Those that are there go into the flame; of the open ones a few go round it first."""
        if self.in_at is None:
            kept, opened = [], sum(1 for one in self.souls if one[4])
            for i, one in enumerate(self.souls):
                if self.t >= one[0] + self.takes(i) and (not one[4] or opened > CIRCLES):
                    opened -= one[4]
                    self.fed += 1
                    self.fed_at = self.t
                else:
                    kept.append(one)
            self.souls = kept
        elif self.t - self.in_at > 0.14:
            self.souls.clear()
        self.full = mix(self.full, 1 - math.exp(-self.fed / FILLS), 1 - math.exp(-dt * 6))

    def soul_at(self, i: int) -> Spot:
        """On its way round into the flame; the list in, all of them at once."""
        when, x0, y0, _, is_open, whose = self.souls[i]
        fx, fy = self.flame
        u = clamp((self.t - when) / self.takes(i))
        v = u * u * (2.2 - 1.2 * u)
        turn = 1.9 * v * (1 if x0 < fx else -1)
        dx, dy = (x0 - fx) * (1 - v), (y0 - fy) * (1 - v)
        x, y = dx * math.cos(turn) - dy * math.sin(turn), dx * math.sin(turn) + dy * math.cos(turn)
        if is_open:
            wide, a = 34 + 16 * share(whose, 1), math.tau * share(whose) + self.t * 2.6
            x, y = x + v * wide * math.cos(a), y + v * wide * 0.45 * math.sin(a)
        left = 1.0 if self.in_at is None else 1 - ease((self.t - self.in_at) / 0.13)
        return fx + x * left, fy + y * left

    # --- the window under it -------------------------------------------------------------------------------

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
        return [rect for rect, _, _ in self.quiet()]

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
        """Another size: it hangs in the room there is now, what is on its way there comes anew; landed already: home."""
        self.place()
        way, sky, home = self.way, self.sky(), self.floor()
        if way is not None and self.t < way.out_at:
            if sky is None or home is None:
                self.touch_down()
            elif self.in_at is not None:
                self.come_down()
            else:
                self.way = Dive(home, *sky, way.start)
                self.souls.clear()
        self.update()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.last = None
        self.timer.start()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        self.timer.stop()
        if self.in_at is not None and not self.down and hasattr(self.win(), "teams"):  # the window put away in the middle
            # of it; where it is going for good there is a bare widget left of it, and nobody to tell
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
        self.draw_souls(p)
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

    def draw_souls(self, p: QPainter) -> None:
        if self.way is None or not self.souls:
            return
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        for i, (when, _, _, hue, is_open, _) in enumerate(self.souls):
            (x, y), age = self.soul_at(i), self.t - when
            if age < 0:
                continue
            if is_open:
                soul(p, x, y, 1 if age < 0.09 else 2, QColor(mixed(hue, LIT.name(), 0.2)), int(self.t * 8 + i) % 2)
            else:
                _box(p, x, y, 5 if age < 0.12 else mix(4.5, 3, clamp(age / self.takes(i))), LIT if age < 0.12 else QColor(mixed(hue, LIT.name(), 0.15)))
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

    def draw_bit(self, p: QPainter) -> None:
        way, t = self.way, self.t
        if way is None:
            return
        if t < way.start or t >= way.down_at:
            x, y = way.home if t < way.start else way.floor
            frame = on_floor("wake", min(20, int((t - way.start + WAKING) * 50))) if t < way.start else (
                touched_down("worried" if self.error else "happy"))
            self.put(p, frame, x, y, 0.0, 1.0)
            return
        x, y = way.at(t)
        burns = t < way.held_at or t >= way.out_at
        self.put(p, bitart.Frame(self.pose), x, y, 0.0, self.scale(t), (0.8, int(t * 30), 1) if burns else None)
        if self.blow is not None and t < self.blow[0] + HIT:
            p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
            self.thrown.draw(p, self.blow[1], self.blow[2], t - self.blow[0])
            p.setRenderHint(QPainter.RenderHint.Antialiasing)

    @staticmethod
    def put(p: QPainter, frame: bitart.Frame, x: float, y: float, angle: float, k: float,
            jet: bitfine.Jet | None = None) -> None:
        """Bit with its middle at (x, y); jet: in the air, its jetpack burning."""
        p.save()
        p.translate(x, y)
        if angle:
            p.rotate(angle)
        p.translate(0, (BODY - 1) * k)
        bitfine.paint(p, frame, k, jet=jet, shadow=jet is None)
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
