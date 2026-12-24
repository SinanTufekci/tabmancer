"""Bit by the clock while the window is away: the window minimised or in the tray, Bit peeks over the taskbar's
edge at its right end (by the clock), its antenna and head down to its eyes in sight. A session needing you: it
climbs up onto the edge (past it and back on a bounce, none while calm) and calls, a bubble over it saying how
many need you, and goes back down once nobody does. A click on Bit brings the window forward (forward); a click
beside it goes to whatever is under it.

No icon lookup: the taskbar's edge is where the screen's free area ends (QScreen.availableGeometry against its
geometry). Windows 11 keeps its taskbar at the bottom; anywhere, Bit peeks up from the free area's bottom, at its
right end (its left end when the taskbar is on the left, whose clock is at its bottom). Out of sight while a
full-screen app or a presentation runs or the screen is locked (busy, read every BUSY_MS while it would be in
sight), with b away, and with Bit's panel closed (the window says: set_away).

Two small windows over everything, neither in the taskbar nor taking the focus: Bit, its shape its own pixels in
sight (a click beside them goes through), and its bubble, which never takes a click. Cheap: a still picture
while nothing happens; the frame timer runs only while Bit climbs, calls or blinks. View ▸ Reduce motion off:
stills alone, up calling or down peeking as the news says."""

from __future__ import annotations

import ctypes
import random
import sys

from PySide6.QtCore import QPoint, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QFontMetrics,
    QGuiApplication,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPixmap,
    QRegion,
    QScreen,
)
from PySide6.QtWidgets import QWidget

from .. import bitmoves
from . import bitfine, bitpet, look

PEEK_SHOW = 30  # rows of Bit in sight while it peeks: its antenna, and its head down to its eyes
CLIMB_UP = bitpet.SPRITE_H - PEEK_SHOW  # pixels it climbs to stand on the edge
BOUNCE = 6  # pixels past the edge on the way up (not while calm)...
ROOM = BOUNCE + 2  # ...so its window is this much taller than Bit
CLIMB = 10  # frames a climb up or down takes
OVER = 0.7  # of a climb up: on the way past the edge (by BOUNCE), the rest back down onto it
BY_CLOCK = 24  # pixels between the free area's end (the clock's side) and Bit
BUSY_MS = 2_000  # a full-screen app looked for this often while Bit would be in sight
BUBBLE_GAP = 4  # between the bubble and Bit's antenna
BUBBLE_PAD = (8, 4)
QUIET = (1, 2, 3, 4, 7)  # SHQueryUserNotificationState: not present (locked, a screen saver), busy (full screen),
# a full-screen Direct3D app, presentation mode, a full-screen Store app: no Bit by the clock
ON_TOP = (Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
          | Qt.WindowType.WindowDoesNotAcceptFocus | Qt.WindowType.NoDropShadowWindowHint)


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
    """Where Bit peeks from on a screen (its geometry, and its free area: no taskbar): the free area's end across
    by the clock (the first column past it on the right, its first one on the left), the first row below the free
    area (the taskbar's top edge, or the screen's bottom), and whether that end is the left one."""
    left = free.left() > screen.left()  # the taskbar on the left: its clock at its bottom, by the free area's left
    return (free.left() if left else free.right() + 1), free.bottom() + 1, left


def needing(waiting: int) -> str:
    return "1 session needs you" if waiting == 1 else f"{waiting} sessions need you"


class Bubble(QWidget):
    """What Bit says by the clock (how many need you): over everything, never taking a click."""

    def __init__(self) -> None:
        super().__init__(None, ON_TOP | Qt.WindowType.WindowTransparentForInput)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setFont(look.ui_font(9.5))
        self.words = ""

    def say(self, words: str, over: QRect, left: bool) -> None:
        """words over Bit (over: its pixels on the screen), its end on Bit's side away from the screen's edge."""
        size = QFontMetrics(self.font()).size(0, words)
        wide, high = size.width() + 2 * BUBBLE_PAD[0], size.height() + 2 * BUBBLE_PAD[1]
        x = over.left() if left else over.right() + 1 - wide
        self.setGeometry(x, over.top() - BUBBLE_GAP - high, wide, high)
        if words != self.words:
            self.words = words
            self.update()
        self.show()

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(look.qcolor(look.RED))
        painter.setBrush(look.qcolor(look.PANEL))
        painter.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), look.RADIUS, look.RADIUS)
        painter.setPen(look.qcolor(look.TEXT))
        painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.words)
        painter.end()


class Peek(QWidget):
    """Bit by the clock: its own life (bitpet.Life, standing in one place), told what the window's Bit is told
    (tell, set_mood: bitpet.Pet passes them on) and whether the window is away (set_away)."""

    forward = Signal()  # a click on Bit: the window in front again

    def __init__(self, accent: str, seed: int | None = None) -> None:
        super().__init__(None, ON_TOP)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle("Bit")
        self.accent = bitpet.rgb(accent)
        self.life = bitpet.Life(random.Random(seed))
        self.sprites = bitpet.Sprites(most=80)
        self.way = "pixels"
        self.motion = "full"
        self.away = False  # the window minimised or in the tray, Bit's panel open (the window says)
        self.screen_now: QScreen | None = None  # the window's screen, where its taskbar is
        self.left = False  # Bit at the free area's left end (a taskbar on the left)
        self.up = False  # where it climbs to: up on the edge while one needs you, else peeking
        self.lift = 0.0  # pixels above peeking (CLIMB_UP: on the edge; more, on a bounce)
        self.climb = 0  # frames into a climb under way (none: 0)
        self.key: tuple | None = None
        self.pixmap: QPixmap | None = None
        self.top = 0  # where Bit's picture starts down its window
        self.bubble = Bubble()
        self.resize(bitpet.SPRITE_W, bitpet.SPRITE_H + ROOM)
        self.ticker = QTimer(self)
        self.ticker.setInterval(bitpet.FRAME_MS)
        self.ticker.timeout.connect(self.step)
        self.blinker = bitpet.single(self, self.blink)
        self.caller = bitpet.single(self, self.call)
        self.watch = QTimer(self)  # a full-screen app, a taskbar moved: looked for while Bit would be in sight
        self.watch.setInterval(BUSY_MS)
        self.watch.timeout.connect(self.place)

    # --- what it is told -------------------------------------------------------------------------

    def tell(self, way: str, motion: str) -> None:
        """b's choice and View ▸ Reduce motion, as the window's Bit has them."""
        self.way, self.motion = way, motion
        self.life.calm = way == "calm" or motion == "calm"
        self.hold_still()
        self.place()

    def set_mood(self, working: int, waiting: int) -> None:
        """What the sessions do: one needing you, Bit climbs up and calls; nobody, it goes back down."""
        life = self.life
        life.working, life.waiting = working, waiting
        up = waiting > 0
        if up != self.up:
            self.up = up
            if not up:
                life.rest()  # its call off
            self.climb = 1 if self.lively() else 0  # still or out of sight: there at once
            if not self.climb:
                self.lift = CLIMB_UP if up else 0.0
                if up:
                    life.call()
            self.hold_still()
        self.place()

    def set_away(self, away: bool, screen: QScreen | None = None) -> None:
        """The window minimised or in the tray with Bit's panel open (Bit by the clock), or in sight (none)."""
        self.away = away
        self.screen_now = screen
        self.place()

    # --- where and whether -----------------------------------------------------------------------

    def wanted(self) -> bool:
        return self.away and self.way != "away"

    def lively(self) -> bool:
        return self.wanted() and self.motion != "off" and self.isVisible()

    def place(self) -> None:
        """In sight or not (the window away, b, a full-screen app), and where (the screen's free area: a taskbar
        moved or the screen changed moves it), drawn again."""
        if not self.wanted():
            self.watch.stop()
            self.out_of_sight()
            return
        if not self.watch.isActive():
            self.watch.start()
        if busy():
            self.out_of_sight()
            return
        screen = self.screen_now or QGuiApplication.primaryScreen()
        if screen is None:
            self.out_of_sight()
            return
        across, bottom, self.left = edge(screen.geometry(), screen.availableGeometry())
        x = across + BY_CLOCK if self.left else across - BY_CLOCK - bitpet.SPRITE_W
        spot = QRect(x, bottom - self.height(), bitpet.SPRITE_W, self.height())
        if self.geometry() != spot:
            self.setGeometry(spot)
        self.show()
        self.draw()
        self.go()

    def out_of_sight(self) -> None:
        for timer in (self.ticker, self.blinker, self.caller):
            timer.stop()
        if self.climb:  # a climb cut short: where it was going
            self.climb = 0
            self.lift = CLIMB_UP if self.up else 0.0
            if self.up and self.life.waiting:
                self.life.call()
        self.hide()
        self.bubble.hide()

    def close_all(self) -> None:
        """The window gone for good: Bit by the clock and its bubble too."""
        self.away = False
        self.watch.stop()
        self.out_of_sight()
        self.bubble.close()
        self.bubble.deleteLater()
        self.close()
        self.deleteLater()

    # --- its life --------------------------------------------------------------------------------

    def hold_still(self) -> None:
        """Motion off: no climb nor move plays. Up, a call held, its arms up; down, it stands, eyes open."""
        if self.motion != "off":
            return
        life = self.life
        self.climb = 0
        self.lift = CLIMB_UP if self.up else 0.0
        if self.up and life.waiting:
            if life.action != "call":
                life.call()
            life.beat = bitpet.CALL_HELD
        else:
            if not life.resting():
                life.rest()
            life.eyes = "normal"
        life.eyes_left, life.blend_from = 0, None
        life.height = life.velocity = life.antenna = life.antenna_speed = 0.0

    def go(self) -> None:
        """The frame timer while Bit climbs or moves; still, a single shot for its next blink or call."""
        if not self.lively():
            for timer in (self.ticker, self.blinker, self.caller):
                timer.stop()
            return
        if self.climb or self.life.moving():
            if not self.ticker.isActive():
                self.ticker.start()
            return
        self.ticker.stop()
        if not self.blinker.isActive():
            self.blinker.start(self.life.rng.randint(*bitpet.BLINK_MS))
        if self.up and self.life.waiting:
            if not self.caller.isActive():
                self.caller.start(bitpet.CALL_GAP_MS)
        else:
            self.caller.stop()

    def step(self) -> None:
        self.life.advance(0.0)
        if self.climb:
            done = min(1.0, self.climb / CLIMB)
            if self.up and not self.life.calm:
                past = CLIMB_UP + BOUNCE
                self.lift = (past * bitmoves.ease(done / OVER) if done < OVER
                             else past - BOUNCE * bitmoves.ease((done - OVER) / (1 - OVER)))
            elif self.up:
                self.lift = CLIMB_UP * bitmoves.ease(done)
            else:
                self.lift = CLIMB_UP * (1 - bitmoves.ease(done))
            self.climb += 1
            if done >= 1.0:
                self.climb = 0
                self.lift = CLIMB_UP if self.up else 0.0
                if self.up and self.life.waiting:
                    self.life.call()  # up on the edge: a call
        self.draw()
        self.go()

    def blink(self) -> None:
        if self.life.resting():
            self.life.blink()
        self.go()

    def call(self) -> None:
        if self.up and self.life.waiting and not self.climb and self.life.action in bitpet.STILL:
            self.life.call()
        self.go()

    # --- drawn -----------------------------------------------------------------------------------

    def draw(self) -> None:
        """Bit as its life has it, as far up as it climbed (what is below its window's bottom, the taskbar's edge,
        out of sight); its shape its pixels in sight. Up and calling: its bubble over it."""
        key, pixmap = self.sprites.get(self.life.picture(self.accent), ratio=self.devicePixelRatioF())
        top = self.height() - PEEK_SHOW - round(self.lift)
        if key != self.key or top != self.top:
            self.key, self.pixmap, self.top = key, pixmap, top
            shape = self.sprites.mask(key).translated(0, top).intersected(QRegion(self.rect()))
            self.setMask(shape)
            self.update()
        if self.up and not self.climb and self.life.waiting and self.isVisible():
            self.bubble.say(needing(self.life.waiting), self.on_screen(), self.left)
        else:
            self.bubble.hide()

    def on_screen(self) -> QRect:
        """Bit's picture on the screen (its bubble goes over it, still while its arms move)."""
        return QRect(self.mapToGlobal(QPoint(0, self.top)), QSize(bitpet.SPRITE_W, bitpet.SPRITE_H))

    def paintEvent(self, event: QPaintEvent) -> None:
        if self.pixmap is not None:
            painter = QPainter(self)
            painter.drawPixmap(bitfine.around(QRect(0, self.top, bitpet.SPRITE_W, bitpet.SPRITE_H)), self.pixmap)
            painter.end()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.mask().contains(event.position().toPoint()):
            self.forward.emit()
        else:
            event.ignore()
