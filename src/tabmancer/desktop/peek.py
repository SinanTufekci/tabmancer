"""Bit by the clock while the window is away, minimised or in the tray. It comes from where the window was by jetpack,
lands at the taskbar's right end (by the clock) and holds on to its edge there, its head down to its eyes in sight. News:
it climbs up onto the edge, with a card that says it. One needs you: it calls, and calls again every CALL_S; answered, it
nods and goes back down. All done, a limit reached, the week ready: once each. In the night, with nothing at work, it
sleeps there. The pointer on it: who needs you and what for, a click on one its tab; a click on Bit the window, and Bit
goes down behind the edge.

No icon lookup: the taskbar's edge is where the screen's free area ends (QScreen.availableGeometry against its
geometry), on the screen the window is on. Windows 11 keeps its taskbar at the bottom; anywhere, Bit holds on to the free
area's bottom, at its right end (its left end when the taskbar is on the left, whose clock is at its bottom): with none
there, or one that hides itself, the screen's own. Out of sight while a full-screen app or a
presentation runs or the screen is locked (busy, read every BUSY_MS while it would be in sight), with b away, and with
Bit's panel closed (the window says: set_away).

Three small windows over everything, none in the taskbar nor taking the focus: Bit, what it says (never takes a click)
and the list under the pointer. A click beside Bit's own pixels goes to what is under it: Windows does so by itself where
a window is clear, elsewhere the window has their shape. Cheap: a still picture while nothing happens; the frame timer
runs only while something moves. Calm: no flight, no bounce, no waving. View ▸ Reduce motion off: stills alone."""

from __future__ import annotations

import ctypes
import math
import random
import sys
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from datetime import datetime

from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QBitmap,
    QColor,
    QContextMenuEvent,
    QFont,
    QFontMetrics,
    QGuiApplication,
    QImage,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPen,
    QRegion,
    QScreen,
)
from PySide6.QtWidgets import QMenu, QWidget

from .. import bitart, bitmoves
from . import bitacts, bitbody, bitfine, bitpet, bitsays, bitspeech, look, peeknews
from .bitacts import ease, eyes, hang, mix, reach
from .peeknews import Say, Who

LOW, NIGHT_LOW, LEAN_LOW, UP, GONE = 30.0, 32.0, 34.0, 48.0, -42.0  # pixels of Bit over the edge: holding on, asleep,
# holding on with a worry, standing on the edge, and behind it
AIR = (57, 100, 50)  # its window round where it stands: to either side, over it, and under it (its flames)
HANDS = 8  # of that under it while it is there: its hands on the edge
BY_CLOCK = 24  # pixels between the free area's end (the clock's side) and Bit
CARD_UP, NOTE_OUT = 66, 8  # a card's foot over the edge; how far it stands out past Bit
BUSY_MS = 1_000  # a full-screen app looked for this often while Bit would be in sight
CALL_S, CALLS_FOR = bitpet.CALL_GAP_MS / 1000, 1.7  # from one call to the next, and how long one is
CARD_S = 14.0  # who needs you and what for stands so long, then how many alone
NOTES = {"yes": 1.6, "done": 8.0, "stopped": 9.0, "week": 60.0}  # how long each part lasts
SAID = {"week": 14.0}  # how long its card stands, where that is not as long
SETTLED_S = 20.0  # nobody at work for so long: all done, not a pause between two turns
STALE_S = 600.0  # a note that had to wait longer than this is not said any more
NIGHT = (23, 7)
SLEEPY_S = 60.0  # quiet for so long at night before it falls asleep
FLIGHT_MS = 16
DOWN_S = 0.5  # down behind the edge, the window back
LINGER_MS = 350  # the pointer off Bit or its list: the list stays so long, to get from one to the other
QUIET = (1, 2, 3, 4, 7)  # SHQueryUserNotificationState: not present (locked, a screen saver), busy (full screen),
# a full-screen Direct3D app, presentation mode, a full-screen Store app: no Bit by the clock
ON_TOP = (Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
          | Qt.WindowType.WindowDoesNotAcceptFocus | Qt.WindowType.NoDropShadowWindowHint)
CARD_SOFT, CARD_LINE, CARD_LIT = bitspeech.SOFT, "#d3cdc1", "#e2dccf"  # on its card's cream: quiet words, a line, the row under the pointer
ROW, TAIL, RIM = 31, 9, 3  # pixels of its card: a row, its tail under it, and round it all
UNDER = TAIL + 2 * RIM  # its tail with its last square and its rim
LEAST, MOST = 190, 300  # how wide a card with rows is
DONE_EDGE, STOP_EDGE = "#3f8f5f", "#6b5a34"
NO_PEN = Qt.PenStyle.NoPen


def busy() -> bool:
    """Whether a full-screen app or a presentation runs, or the screen is locked: Windows says so
    (SHQueryUserNotificationState). Elsewhere, or when it cannot say, never."""
    if sys.platform != "win32":
        return False
    state = ctypes.c_int(0)
    try:
        failed = ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(state))
    except (AttributeError, OSError):
        return False
    return failed == 0 and state.value in QUIET


def edge(screen: QRect, free: QRect) -> tuple[int, int, bool]:
    """Where Bit holds on on a screen (its geometry, and its free area: no taskbar): the free area's end across
    by the clock (the first column past it on the right, its first one on the left), the first row below the free
    area (the taskbar's top edge, or the screen's bottom), and whether that end is the left one."""
    left = free.left() > screen.left()  # the taskbar on the left: its clock at its bottom, by the free area's left
    return (free.left() if left else free.right() + 1), free.bottom() + 1, left


def spring(now: float, speed: float, goal: float, stiff: float, soft: float) -> tuple[float, float]:
    """A frame of the way to a height, past it and back where soft is under 1."""
    h = 1 / bitpet.FPS / 4
    for _ in range(4):
        speed += (stiff * stiff * (goal - now) - 2 * soft * stiff * speed) * h
        now += speed * h
    return now, speed


def box(p: QPainter, at: QRectF, round_: float, fill: str, line: str = "") -> None:
    p.setPen(QPen(QColor(line), 1) if line else NO_PEN)
    p.setBrush(QColor(fill))
    p.drawRoundedRect(at.adjusted(0.5, 0.5, -0.5, -0.5) if line else at, round_, round_)


@dataclass
class Flight:
    """From where the window was to the edge: a low arc, quick in its middle."""

    start: QPointF
    end: QPointF
    began: float

    @property
    def long(self) -> float:
        return max(1.3, min(2.0, 1.1 + math.dist(self.start.toTuple(), self.end.toTuple()) / 1600))

    def share(self, now: float) -> float:
        return max(0.0, min(1.0, (now - self.began) / self.long))

    def at(self, now: float) -> QPointF:
        k = ease(self.share(now))
        rise = min(70.0, 24 + 0.12 * abs(self.end.x() - self.start.x()))
        return QPointF(mix(self.start.x(), self.end.x(), k), mix(self.start.y(), self.end.y() - 6, k) - rise * math.sin(math.pi * k))


class Bubble(QWidget):
    """A card over Bit with what it says: over everything, never taking a click."""

    takes_clicks = False

    def __init__(self) -> None:
        super().__init__(None, ON_TOP if self.takes_clicks else ON_TOP | Qt.WindowType.WindowTransparentForInput)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, not self.takes_clicks)
        self.setFont(look.ui_font(9))
        self.what: Say | None = None
        self.wanted = False
        self.much = 0.0  # how far it has come into sight
        self.lit = -1  # the row under the pointer
        self.point = 0  # where its tail is across it

    def letters(self, size: int, bold: bool = False) -> QFont:
        font = QFont(self.font())
        font.setPixelSize(size)
        font.setWeight(QFont.Weight.DemiBold if bold else QFont.Weight.Normal)
        return font

    def room(self, what: Say) -> tuple[int, int]:
        """How wide and high its body is, its tail not counted."""
        if what.rows:
            return self.across(what), 10 + ROW * len(what.rows) + (19 if what.foot else 0)
        title = QFontMetrics(self.letters(12, True)).horizontalAdvance(what.title)
        if what.small:
            return title + 24, 28
        wide = max(title, QFontMetrics(self.letters(11)).horizontalAdvance(what.words)) + 26
        return max(150, wide), 42 + (9 if what.share is not None else 0)

    def across(self, what: Say) -> int:
        """As wide as its rows' words need, in bounds."""
        most = 0
        for who in what.rows:
            how, wants, code = peeknews.wanted(who.words)
            title = QFontMetrics(self.letters(12, True)).horizontalAdvance(f"{who.name} {how}")
            most = max(most, title, QFontMetrics(self.code() if code else self.letters(11)).horizontalAdvance(wants))
        return max(LEAST, min(MOST, most + 38 + 14 + (70 if self.takes_clicks else 0)))

    @staticmethod
    def code() -> QFont:
        font = look.font(8)
        font.setPixelSize(11)
        return font

    def say(self, what: Say | None, right: int = 0, foot: int = 0, left: bool = False, free: QRect | None = None,
            bit: int | None = None) -> None:
        """This, its lower right corner there (left: its lower left one), inside the free area, its tail over bit (where Bit
        is across the screen; none: over the middle of its own); None: it goes."""
        self.wanted = what is not None
        if what is None:
            return
        wide, high = self.room(what)
        x = right if left else right - wide
        if free is not None:
            x = max(free.left() + 4, min(free.right() - 3 - wide, x))
        self.setGeometry(x - RIM, foot - high - RIM, wide + 2 * RIM, high + UNDER + RIM)
        point = (bit if bit is not None else x + wide // 2) - self.x()
        if what != self.what or point != self.point:
            self.what, self.lit, self.point = what, -1, point
            self.update()

    def step(self, at_once: bool = False) -> bool:
        """A frame of coming or going; whether there is more to come."""
        goal = 1.0 if self.wanted else 0.0
        if self.much != goal:
            self.much = goal if at_once else max(0.0, min(1.0, self.much + (0.17 if self.wanted else -0.2)))
            self.update()
        if self.much > 0 and not self.isVisible():
            self.show()
        elif self.much <= 0 and self.isVisible():
            self.hide()
        return self.much != goal

    def gone(self) -> None:
        self.wanted, self.much = False, 0.0
        self.hide()

    def paintEvent(self, event: QPaintEvent) -> None:
        if self.what is None:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        k = ease(self.much)
        p.setOpacity(ease(self.much * 1.4))
        tip = QPointF(self.point, self.height() - 2 * RIM)  # it grows out of Bit, as in the window
        p.translate(tip)
        p.scale(0.25 + 0.75 * k, 0.25 + 0.75 * k)
        p.translate(-tip)
        self.draw(p, self.what, self.width() - 2 * RIM, self.height() - RIM - UNDER)
        p.end()

    def words(self, p: QPainter, x: float, y: float, words: str, size: int, ink: str, wide: float, *, bold: bool = False,
              code: bool = False) -> None:
        font = self.code() if code else self.letters(size, bold)
        p.setFont(font)
        p.setPen(QColor(ink))
        cut = QFontMetrics(font).elidedText(words.replace("\n", " "), Qt.TextElideMode.ElideRight, int(wide))
        p.drawText(QRectF(x, y, wide + 2, size * 1.5), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, cut)

    def draw(self, p: QPainter, what: Say, wide: int, high: int) -> None:
        bitspeech.fill(p, bitspeech.pixels(QRect(RIM, RIM, wide, high), QPointF(self.point, RIM + high + TAIL)))
        p.translate(RIM, RIM)
        if what.small:
            self.words(p, 12, 5, what.title, 12, bitspeech.on_cream(what.tone or CARD_SOFT), wide - 20, bold=True)
            return
        for i, who in enumerate(what.rows):
            y = 5 + ROW * i
            if i == self.lit:
                p.fillRect(QRectF(4, y, wide - 8, ROW - 1), QColor(CARD_LIT))
            bitspeech.head(p, QPointF(20, y + 15.5), 9.5, who)
            side = 74 if i == self.lit else 0
            how, wants, code = peeknews.wanted(who.words)
            bold = QFontMetrics(self.letters(12, True))
            tail = min(bold.horizontalAdvance(how), wide - 52 - side)
            name = min(bold.horizontalAdvance(who.name), max(24, wide - 52 - side - tail - 4))
            self.words(p, 38, y, who.name, 12, bitspeech.on_cream(who.tint) if who.tint else bitspeech.INK, name, bold=True)
            tone = bitspeech.INK if who.state == "asks" else bitspeech.on_cream(look.RED)
            self.words(p, 38 + name + 4, y, how, 12, tone, tail, bold=True)
            if wants:
                self.words(p, 38, y + 14, wants, 11, CARD_SOFT, wide - 50, code=code)
            if side:
                self.words(p, wide - 78, y + 0.5, "open its tab", 11, bitspeech.on_cream(look.BLUE), 70)
        if what.foot:
            p.fillRect(QRectF(10, high - 22, wide - 20, 1), QColor(CARD_LINE))
            self.words(p, 12, high - 20.5, what.foot, 11, CARD_SOFT, wide - 24)
        if what.title:
            self.words(p, 12, 4, what.title, 12, bitspeech.on_cream(what.tone) if what.tone else bitspeech.INK, wide - 22, bold=True)
            self.words(p, 12, 19.5, what.words, 11, CARD_SOFT, wide - 22)
        if what.share is not None:
            p.fillRect(QRectF(12, 39, wide - 24, 4), QColor(CARD_LINE))
            p.fillRect(QRectF(12, 39, (wide - 24) * what.share, 4), QColor(bitspeech.on_cream(look.AMBER)))


class Listing(Bubble):
    """Who needs you, under the pointer: a click on one, its tab."""

    takes_clicks = True
    pointed = Signal(bool)
    picked = Signal(str)  # a session's id; "": beside them, the window

    def __init__(self) -> None:
        super().__init__()
        self.setMouseTracking(True)

    def row(self, at: QPointF) -> int:
        i = int((at.y() - RIM - 5) // ROW)
        return i if self.what is not None and 0 <= i < len(self.what.rows) and RIM <= at.x() < self.width() - RIM else -1

    def event(self, event: QEvent) -> bool:
        if event.type() in (QEvent.Type.Enter, QEvent.Type.Leave):
            self.pointed.emit(event.type() == QEvent.Type.Enter)
            if event.type() == QEvent.Type.Leave and self.lit >= 0:
                self.lit = -1
                self.update()
        return super().event(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if (row := self.row(event.position())) != self.lit:
            self.lit = row
            self.update()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.what is not None:
            row = self.row(event.position())
            self.picked.emit(self.what.rows[row].session if row >= 0 else "")


class Peek(QWidget):
    """Bit by the clock: told what the window's Bit is told (tell, set_mood, week: bitpet.Pet passes them on), who needs
    you (know) and whether the window is away (set_away)."""

    forward = Signal()  # a click on Bit: the window in front again
    opened = Signal(str)  # a click on one that needs you: its tab
    home = Signal(bool)  # the window is back and Bit gone from here: whether it was seen to go
    names_asked = Signal()  # Names at the taskbar flipped in its menu
    says_changed = Signal(bool)  # what it speaks of flipped there; whether that is kept
    wrapped = Signal()  # a click while it holds the week's present: the window, and Wrapped

    def __init__(self, accent: str, seed: int | None = None) -> None:
        super().__init__(None, ON_TOP)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle("Tabmancer")
        self.accent, self.menu_look = bitpet.rgb(accent), look.sheet(accent)
        self.menu: QMenu | None = None
        self.rng = random.Random(seed)
        self.time: Callable[[], float] = time.monotonic
        self.clock: Callable[[], datetime] = datetime.now
        self.way, self.motion = "pixels", "full"
        self.names = False  # who needs you and what for may stand over other programs (peeknews.names_on)
        self.offs = bitsays.offs()  # what it does not speak of
        self.away = False  # the window minimised or in the tray, Bit's panel open (the window says)
        self.screen_now: QScreen | None = None  # the window's screen, where its taskbar is
        self.left = False  # Bit at the free area's left end (a taskbar on the left)
        self.bare = False  # no taskbar under it (at a side, or one that hides itself): it stands on the screen's own bottom
        # what it knows
        self.working = self.waiting = 0
        self.needs: tuple[Who, ...] = ()
        self.busy_ones: set[str] = set()  # at work now, and those that were since it last said all is done
        self.worked: set[str] = set()
        self.notes: list[tuple[str, Say | None, float]] = []  # what is still to say: its part, its card, since when
        # what it does
        self.body = bitbody.Body()
        self.part, self.began = "quiet", 0.0
        self.called = -1e9  # when it last began to call
        self.newest = -1e9  # when the last one began to need you
        self.quiet_since = 0.0
        self.glance: tuple[float, float, float] = (0.0, 0.0, 0.0)  # where its eyes go, and until when
        self.high, self.speed = GONE, 0.0
        self.flight: Flight | None = None
        self.leaving = False
        self.half = False  # in the air its place changes at every tick, the rest of it at every second one
        self.frame = bitart.Frame(bitfine.Fine(), [])
        self.bubble, self.list = Bubble(), Listing()
        self.on_it = False  # the pointer on Bit or its list
        self.list.pointed.connect(self.point)
        self.list.picked.connect(self.pick)
        self.resize(2 * AIR[0], AIR[1] + HANDS)
        self.ticker = QTimer(self)
        self.ticker.setTimerType(Qt.TimerType.PreciseTimer)
        self.ticker.setInterval(bitpet.FRAME_MS)
        self.ticker.timeout.connect(self.step)
        self.nudger = bitpet.single(self, self.nudge)  # still: when something is next to happen
        self.settling = bitpet.single(self, self.all_done)
        self.linger = bitpet.single(self, self.unpoint)
        self.watch = QTimer(self)  # a full-screen app, a taskbar moved: looked for while Bit would be in sight
        self.watch.setInterval(BUSY_MS)
        self.watch.timeout.connect(self.place)
        if (app := QGuiApplication.instance()) is not None:
            app.screenRemoved.connect(self.screen_gone)
            app.applicationStateChanged.connect(self.program_left)

    # --- what it is told -------------------------------------------------------------------------

    def tell(self, way: str, motion: str) -> None:
        """b's choice and View ▸ Reduce motion, as the window's Bit has them."""
        self.way, self.motion = way, motion
        self.place()

    def know(self, needs: Iterable[Who], working: Iterable[str], names: bool) -> None:
        """Who needs you, who is at work, in the background too (their sessions' ids), and whether names may stand here."""
        needs = tuple(needs)
        if {who.session for who in needs} - {who.session for who in self.needs}:
            self.newest = self.time()
        self.needs, self.names, self.busy_ones = needs, names, set(working)
        self.offs = bitsays.offs()

    def set_mood(self, working: int, waiting: int) -> None:
        """What the sessions do: one needing you, it climbs up and calls; nobody any more, a nod and back down."""
        before, self.working, self.waiting = self.waiting, working, waiting
        now = self.time()
        if waiting > before:
            self.newest = now
            self.called = -1e9  # it calls for each new one
            self.notes = [note for note in self.notes if note[0] != "yes"]
        elif before and not waiting and self.isVisible():
            self.notes.insert(0, ("yes", None, now))
        if not self.away:
            self.worked.clear()  # you saw it in the window
        self.worked |= self.busy_ones
        if working and self.part != "done":
            self.notes = [note for note in self.notes if note[0] != "done"]
        if working or waiting or self.busy_ones or not self.worked:
            self.settling.stop()
        elif not self.settling.isActive():
            self.settling.start(round(SETTLED_S * 1000))
        self.place()

    def all_done(self) -> None:
        finished, self.worked = len(self.worked), set()
        if finished and not self.working and not self.waiting:
            self.note("done", peeknews.done_say(finished, DONE_EDGE))

    def stopped(self, session) -> None:
        """One a usage limit stopped, or that lost its connection."""
        self.worked.discard(session.session_id)
        self.note("stopped", peeknews.stopped_say(session, STOP_EDGE))

    def week(self) -> None:
        """The week is ready: it stands there with the present till you take it, a minute at most."""
        self.note("week", peeknews.WEEK)

    def note(self, part: str, say: Say) -> None:
        if self.away and all(part != waits for waits, _say, _since in self.notes):
            self.notes.append((part, say, self.time()))
            self.place()

    def set_away(self, away: bool, screen: QScreen | None = None, start: QPoint | None = None) -> None:
        """The window minimised or in the tray with Bit's panel open (Bit by the clock, come from start on the screen by
        jetpack), or in sight (Bit goes down behind the edge)."""
        before, self.away = self.away, away
        self.screen_now = screen
        if away and not before:
            self.leaving, self.worked = False, set(self.busy_ones)
            self.quiet_since = self.time()
            self.place(start)
        elif before and not away:
            self.notes.clear()
            self.settling.stop()
            self.leave()
        else:
            self.place()

    # --- where and whether -----------------------------------------------------------------------

    def wanted(self) -> bool:
        return self.away and self.way != "away"

    def still(self) -> bool:
        return self.motion == "off"

    def calm(self) -> bool:
        return self.way == "calm" or self.motion != "full"

    def screen_gone(self, screen: QScreen) -> None:
        """The window's screen unplugged while the window is away: Bit goes on by the clock of the one that is left."""
        if self.screen_now == screen:
            self.screen_now = None
            self.place()

    def spot(self) -> QPoint | None:
        """Where it stands: its middle, on the edge."""
        screen = self.screen_now or QGuiApplication.primaryScreen()
        if screen is None:
            return None
        across, bottom, self.left = edge(screen.geometry(), screen.availableGeometry())
        self.bare = bottom > screen.geometry().bottom()
        aside = BY_CLOCK + bitpet.SPRITE_W // 2
        return QPoint(across + aside if self.left else across - aside, bottom)

    def place(self, start: QPoint | None = None) -> None:
        """In sight or not (the window away, b, a full-screen app), and where (the screen's free area: a taskbar moved or
        the screen changed moves it), drawn again. start: it comes from there."""
        if self.leaving:
            return
        if not self.wanted():
            self.watch.stop()
            self.out_of_sight()
            return
        if not self.watch.isActive():
            self.watch.start()
        spot = None if busy() else self.spot()
        if spot is None:
            self.out_of_sight()
            return
        if not self.isVisible():
            self.high, self.speed, self.flight = GONE, 0.0, None
            self.began = self.time()
            self.body = bitbody.Body()
            if start is not None and not self.calm():
                self.flight = Flight(QPointF(start), QPointF(spot), self.time())
        elif self.flight is not None:
            self.flight.end = QPointF(spot)
        self.settle_in(spot)
        if not self.isVisible() or not self.bare:
            self.show()
            self.raise_()  # its hands are over the taskbar, which comes up over it at a click; one that hides itself may
        self.step()

    def settle_in(self, spot: QPoint) -> None:
        """Its window round where it stands, or where it flies."""
        wide, over, under = AIR
        if self.flight is not None:
            spot = self.flight.at(self.time()).toPoint()
        where = QRect(spot.x() - wide, spot.y() - over, 2 * wide, over + (under if self.flight is not None else HANDS))
        if self.bare and (screen := self.screen_now or QGuiApplication.primaryScreen()) is not None:
            where.setBottom(min(where.bottom(), screen.geometry().bottom()))  # not onto a screen below this one
        if self.geometry() != where:
            self.setGeometry(where)

    def leave(self) -> None:
        """The window is back: Bit goes down behind the edge, at once where nothing may move."""
        self.watch.stop()
        self.bubble.gone()
        self.list.gone()
        self.on_it = False
        if not self.isVisible() or self.calm() or self.flight is not None:
            self.out_of_sight()
            self.home.emit(False)
            return
        self.leaving, self.began, self.speed = True, self.time(), self.high  # speed: how high it was as it went
        self.step()

    def out_of_sight(self) -> None:
        if self.menu is not None:
            self.menu.close()
        for timer in (self.ticker, self.nudger, self.linger):
            timer.stop()
        self.flight, self.leaving, self.on_it = None, False, False
        self.hide()
        self.bubble.gone()
        self.list.gone()

    def close_all(self) -> None:
        """The window gone for good: Bit by the clock and what it says too."""
        self.away = False
        self.watch.stop()
        self.settling.stop()
        self.out_of_sight()
        for window in (self.bubble, self.list, self):
            window.close()
            window.deleteLater()

    # --- its life --------------------------------------------------------------------------------

    def turn_to(self, now: float) -> None:
        """Which part it plays: one that needs you before all else, then what is to be said, then the night."""
        if self.waiting:
            wants = "needs"
        else:
            if self.notes and self.notes[0][0] == self.part and now - self.began >= NOTES[self.part]:
                self.notes.pop(0)
            self.notes = [note for note in self.notes if note[0] == self.part or now - note[2] < STALE_S]
            wants = self.notes[0][0] if self.notes else "night" if self.sleepy(now) else "quiet"
        if wants != self.part:
            if wants == "quiet" or self.part == "needs":
                self.quiet_since = now
            self.part, self.began = wants, now

    def sleepy(self, now: float) -> bool:
        late, early = NIGHT
        hour = self.clock().hour
        return not self.working and (hour >= late or hour < early) and now - self.quiet_since >= SLEEPY_S and not self.on_it

    def act(self, name: str, t: float, to_go: float = 99.0, call: str = "wave", *, red: bool = False, **more) -> bitart.Frame:
        """One of its moves as it is t seconds into it, with some of it otherwise (more)."""
        context = bitmoves.Context()
        context.beat, context.frame, context.beacon_red = round(t * bitpet.FPS), round(t * bitpet.FPS), red
        context.beacon = 0.65 + 0.35 * math.sin(t * 7) if red and not self.calm() else 0.95 if red else 0.6
        made = bitacts.frame(name, bitacts.Now(t=t, left=to_go, lived=t, call=call), context)
        return bitart.Frame(replace(bitfine.fine(made.pose), **more), made.effects)

    def pose(self, now: float) -> tuple[bitart.Frame, float, bool]:
        """How it is this frame, how high it is to be, and whether it goes on moving by itself."""
        t, calm = now - self.began, self.calm()
        gaze = self.glance[:2] if now < self.glance[2] else (0.0, 0.0)
        if self.leaving:
            return self.act("look", 0.0, lids=eyes("happy"), tilt=0.0), GONE, False
        if self.part == "needs":
            since = now - self.called
            if self.still():
                return self.act("call", 0.52, red=True), UP, False
            if since < CALLS_FOR:
                first = self.called - self.began < 1.0
                return self.act("call", since, CALLS_FOR - since, "point" if first else "wave", red=True), UP, True
            if self.on_it and not calm:
                return self.act("tap", t, red=True, look=(-2.6, -2.4), lids=eyes("open"), left=hang(12), right=hang(12)), UP, True
            return self.act("look", 0.0, red=True, lids=eyes("wide"), look=(-2.5, -2.2)), UP, False
        if self.part == "yes":
            left = NOTES["yes"] - t
            return self.act("yes", t if not calm else 0.0, max(0.05, left) if not calm else 1.0), UP, True
        if self.part == "done":
            moves = not calm and t < 3.6
            return (self.act("cheer", t, 3.6 - t) if moves else self.act("look", 0.0, lids=eyes("happy"), blush=True)), UP, moves
        if self.part == "stopped":
            moves = not calm and t < 4.0
            return (self.act("worried", t) if moves else self.act("look", 0.0, lids=eyes("worried"), look=(-2.0, -1.4))), LEAN_LOW, moves
        if self.part == "week":
            swing = 2.4 * math.sin(t * 3.4) if not calm and t < 5.0 else 0.0
            return self.act("wave", 0.0, prop="present", prop_at=(55.0, 63.0), left=reach(43, 64), right=reach(67, 64), lids=eyes("happy"),
                            blush=True, squash=1.0, head_y=0.0, tilt=swing), UP, not calm and t < 5.0
        if self.part == "night":
            u = t % 40.0
            moves = not calm and u < 8.8  # two breaths, then still for a while
            frame = self.act("sleep", t if moves else 0.0, sitting=False, tilt=-5.0, lean=0.0,
                             head_y=1.0 - math.sin(t * math.tau / 4.0) * (1.0 if moves else 0.0))
            return bitart.Frame(frame.pose, frame.effects if moves or calm else []), NIGHT_LOW, moves
        if self.on_it:
            gaze = (-1.8, -2.4)
        return self.act("look", 0.0, lids=eyes("open"), tilt=0.0, look=(gaze[0], 0.5 + gaze[1])), LOW, False

    def in_the_air(self, now: float) -> bitart.Frame:
        """Under its jetpack: into the wind, its eyes on where it goes; the last of it upright, its arms out."""
        k = self.flight.share(now)
        way = 1 if self.flight.end.x() >= self.flight.start.x() else -1
        lean = 15 * way * math.sin(math.pi * k) ** 0.6 * min(1.0, abs(self.flight.end.x() - self.flight.start.x()) / 160)
        t = now - self.flight.began
        landing = ease((k - 0.78) / 0.2)
        return self.act("look", 0.0, lean=lean, turn=lean * 1.4, body=lean * 0.9, tilt=-lean * 0.38, left=hang(mix(30, 44, landing)),
                        right=hang(mix(30, 44, landing)), knees=0.3 * (1 - landing), lids=eyes("happy"), look=(2.0 * way, 1.6 * landing),
                        antenna=-lean * 1.1, head_y=0.6 * math.sin(t * 6))

    def says(self, now: float) -> Say | None:
        """What its card says now."""
        t = now - self.began
        if self.part == "needs":
            return peeknews.needs_say(self.waiting, self.needs, look.RED, names=self.names and now - max(self.newest, self.began) < CARD_S,
                                      short=True)
        if self.part in NOTES and self.notes and t < SAID.get(self.part, NOTES[self.part]) - 0.3:
            return self.notes[0][1]
        return None

    def step(self) -> None:
        """A frame: everything a little on, drawn, and the timer stopped once nothing moves any more."""
        now = self.time()
        if self.flight is not None:
            self.fly(now)
            return
        self.turn_to(now)
        if self.part == "needs" and not self.leaving and now - self.called >= CALL_S - 0.05 and not self.calm() and self.high > LOW - 8:
            self.called = now
        self.frame, goal, moving = self.pose(now)
        if self.still():
            self.body.snap(self.frame.pose)
            self.high, self.speed = goal, 0.0
        elif self.leaving:
            self.body.step(self.frame.pose)
            k = (now - self.began) / DOWN_S
            self.high = self.speed + 5 * math.sin(math.pi * min(1.0, k / 0.4)) - (self.speed - GONE) * max(0.0, (k - 0.2) / 0.8) ** 2
        else:
            self.body.step(self.frame.pose)
            soft = 1.0 if self.calm() else 0.58 if goal > LOW else 0.8
            self.high, self.speed = spring(self.high, self.speed, goal, 17.0, soft)
        resting = not self.leaving and abs(self.high - goal) < 0.12 and abs(self.speed) < 1.5
        if resting:
            self.high, self.speed = goal, 0.0
        if self.leaving:
            if now - self.began >= DOWN_S:
                self.out_of_sight()
                self.home.emit(True)
                return
        else:
            moving = self.talk(now) or moving
        self.shape()
        self.update()
        if moving or self.leaving or not resting or not (self.body.settled or self.still()):
            self.run(bitpet.FRAME_MS)
        else:
            self.ticker.stop()
            self.nudger.start(self.next_ms(now))

    def fly(self, now: float) -> None:
        """A frame in the air; there, it lets itself down and catches the edge."""
        spot = self.spot()
        self.half = not self.half
        if self.half:
            if busy():  # one filled the screen meanwhile
                self.out_of_sight()
                return
            self.frame = self.in_the_air(now)
            self.body.step(self.frame.pose)
        if spot is None or self.flight.share(now) >= 1.0:
            self.flight, self.high, self.speed, self.began = None, UP + 5, 0.0, now
            if spot is not None:
                self.settle_in(spot)
        else:
            self.settle_in(spot)
        self.shape()
        self.update()
        self.run(bitpet.FRAME_MS if self.flight is None else FLIGHT_MS)

    def run(self, every: int) -> None:
        self.nudger.stop()
        if self.ticker.interval() != every:
            self.ticker.setInterval(every)
        if not self.ticker.isActive():
            self.ticker.start()

    def talk(self, now: float) -> bool:
        """Its card, or the list under the pointer, over it; whether one of them is on its way in or out."""
        spot = self.spot()
        free = (self.screen_now or QGuiApplication.primaryScreen()).availableGeometry()
        out = bitpet.SPRITE_W // 2 + NOTE_OUT
        where = (spot.x() - out if self.left else spot.x() + out, spot.y() - (CARD_UP if self.part != "stopped" else CARD_UP - 14),
                 self.left, free, spot.x())
        shown = self.says(now)
        if shown is not None and self.offs & {shown.kind, bitsays.CLOCK}:
            shown = None  # not spoken of: Bit's own moves alone
        listed = None
        if self.on_it and (shown is None or self.part == "needs"):
            listed = (peeknews.needs_say(self.waiting, self.needs, look.RED, names=self.names, short=False) if self.part == "needs"
                      else peeknews.rest_say(self.working))
        self.list.say(listed, *where)
        self.bubble.say(shown if listed is None else None, *where)
        if listed is not None:
            self.bubble.much = 0.0  # one in the other's place
        more = self.list.step(self.still() or shown is not None)
        return self.bubble.step(self.still()) or more

    def next_ms(self, now: float) -> int:
        """Still: how long till something is next to happen."""
        t = now - self.began
        waits = []
        if self.part == "needs":
            if not self.calm():
                waits.append(self.called + CALL_S - now)
            if self.names and (left := CARD_S - (now - max(self.newest, self.began))) > 0:
                waits.append(left)
        elif self.part in NOTES:
            waits += [left for left in (SAID.get(self.part, NOTES[self.part]) - 0.3 - t, NOTES[self.part] - t) if left > 0]
        elif self.part == "night" and not self.calm():
            waits.append(40.0 - t % 40.0)
        if now < self.glance[2]:
            waits.append(self.glance[2] - now)
        elif self.part == "quiet" or (self.part == "needs" and not self.still()):
            waits.append(self.rng.randint(*bitpet.BLINK_MS) / 1000)
        return max(20, round(1000 * min(waits, default=60.0)) + 5)

    def nudge(self) -> None:
        """Still for a while: a blink, or a look to a side; and whatever was due."""
        now = self.time()
        if not self.still() and self.part in ("quiet", "needs") and now >= self.glance[2]:
            if self.part == "quiet" and not self.calm() and not self.on_it and self.rng.random() < 0.4:
                self.glance = (self.rng.choice((-2.8, 2.8)), self.rng.uniform(-1.0, 0.6), now + self.rng.uniform(0.9, 1.7))
            else:
                self.body.blink()
        self.step()

    # --- the pointer -----------------------------------------------------------------------------

    def point(self, on: bool) -> None:
        """The pointer came onto Bit or its list, or left it: the list stays a moment, to get from one to the other."""
        if not on:
            self.linger.start(LINGER_MS)
            return
        self.linger.stop()
        if not self.on_it and self.isVisible() and self.flight is None and not self.leaving:
            self.on_it = True
            self.step()

    def unpoint(self) -> None:
        self.on_it = False
        if self.isVisible() and not self.leaving:
            self.quiet_since = self.time()
            self.step()

    def pick(self, session: str) -> None:
        if session:
            self.on_it = False
            self.opened.emit(session)
            self.step()
        else:
            self.forward.emit()

    def enterEvent(self, event: QEvent) -> None:
        self.point(True)

    def leaveEvent(self, event: QEvent) -> None:
        self.point(False)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton or self.leaving or not self.on_bit(event.position().toPoint()):
            event.ignore()
            return
        (self.wrapped if self.part == "week" else self.forward).emit()

    def build_menu(self) -> QMenu:
        """A right click on it: the window, what it speaks of, and whether names stand here."""
        menu = QMenu(self)
        menu.setStyleSheet(self.menu_look)
        menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        menu.addAction("Open tabmancer").triggered.connect(lambda: self.forward.emit())
        menu.addSeparator()
        bitpet.speech_menu(menu.addMenu("Speech"), self.flipped)
        names = menu.addAction("Names at the taskbar")
        names.setCheckable(True)
        names.setChecked(self.names)
        names.triggered.connect(lambda: self.names_asked.emit())
        return menu

    def flipped(self, saved: bool) -> None:
        self.offs = bitsays.offs()
        self.says_changed.emit(saved)
        if self.isVisible() and not self.leaving:
            self.step()

    def contextMenuEvent(self, event: QContextMenuEvent) -> None:
        if self.leaving or not self.on_bit(event.pos()):
            event.ignore()
            return
        self.unpoint()  # not its list too
        self.menu = self.build_menu()
        self.menu.aboutToHide.connect(self.menu_gone)
        self.menu.popup(event.globalPos())
        self.menu.activateWindow()  # Bit's window never has the focus: a click in another program closes it (program_left)

    def menu_gone(self) -> None:
        self.menu = None

    def program_left(self, state: Qt.ApplicationState) -> None:
        if self.menu is not None and state != Qt.ApplicationState.ApplicationActive:
            self.menu.close()

    # --- drawn -----------------------------------------------------------------------------------

    def drawn(self) -> QImage:
        image = QImage(self.size(), QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(Qt.GlobalColor.transparent)
        p = QPainter(image)
        try:
            self.draw(p)
        finally:  # left open, it would end the program with the picture
            p.end()
        return image

    def on_bit(self, at: QPoint) -> bool:
        """Whether Bit is there, or its hands, not the clear part of its window."""
        return self.rect().contains(at) and self.drawn().pixelColor(at).alpha() > 40

    def shape(self) -> None:
        """Where a clear part of a window takes the click: the window in Bit's own shape, its soft edge with it."""
        if sys.platform == "win32":
            return
        own = QRegion(QBitmap.fromImage(self.drawn().createAlphaMask()))
        self.setMask(own | own.translated(1, 0) | own.translated(-1, 0) | own.translated(0, 1) | own.translated(0, -1))

    def draw(self, p: QPainter) -> None:
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        frame = bitart.Frame(bitart.themed(self.body.show(self.frame.pose), self.accent), self.frame.effects)
        wide, over, _under = AIR
        p.save()
        if self.flight is not None:
            now = self.time()
            k, way = self.flight.share(now), 1 if self.flight.end.x() >= self.flight.start.x() else -1
            p.translate(wide, over)
            bitfine.paint(p, frame, 1.0, jet=(1.12 if k < 0.8 else 0.8, round(now * bitpet.FPS) % 4, way), shadow=False)
        else:
            p.setClipRect(QRectF(0, 0, 2 * wide, over))
            p.translate(wide, over + UP - 1 - self.high)
            bitfine.paint(p, frame, 1.0, shadow=self.high > UP - 2, beat=0 if self.calm() else round(self.time() * bitpet.FPS))
        p.restore()
        if self.flight is None:
            self.draw_hands(p, ease((41 - self.high) / 9) if self.high > 12 else 0.0)

    def draw_hands(self, p: QPainter, much: float) -> None:
        """Its two hands on the taskbar's edge, holding on."""
        if much <= 0.02:
            return
        wide, over, _under = AIR
        for side in (-1, 1):
            x, y = wide + side * 25, over + (-5.5 if self.bare else 1.5) - 7 * (1 - much)  # down onto it, and up off it
            p.save()
            p.setOpacity(much)
            p.setClipRect(QRectF(0, 0, 2 * wide, over + (0 if self.bare else 6.5)))
            box(p, QRectF(x - 6.5, y - 4.6, 13, 9.6), 4.6, "#0e1117")
            box(p, QRectF(x - 5.3, y - 3.4, 10.6, 7.2), 3.6, "#d6dbe1")
            box(p, QRectF(x - 5.3, y - 3.4, 10.0, 5.4), 2.7, "#fcfdff")
            for finger in (-1.7, 1.7):
                p.fillRect(QRectF(x + finger - 0.35, y - 0.4, 0.7, 3.4), QColor("#aeb7c2"))
            p.restore()

    def paintEvent(self, event: QPaintEvent) -> None:
        p = QPainter(self)
        self.draw(p)
        p.end()
