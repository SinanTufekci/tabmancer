"""An update's card (UpdateCard), in the empty part of the window's right column: that a newer version is out, how far
the update is (updating.Progress), what is new, and what to do about it. It stands on the bar under it and grows up from
there; nothing else moves or dims, and the window is worked in as before.

Put away with Later, Hide or Esc, the update goes on; the window opens the card again when it is ready, or when asked
(Help ▸ Check for updates). While an update is under way the card has Bit in it (Scene), and the window's own Bit is out
of sight (seated)."""

from __future__ import annotations

import math
import webbrowser
from dataclasses import dataclass

from PySide6.QtCore import QEasingCurve, QPointF, QRect, QRectF, QSize, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import QApplication, QGraphicsOpacityEffect, QLabel, QPushButton, QWidget

from .. import __version__, updates, updating
from . import look
from .statslook import DIM, INK, SEMI, SOFT, font
from .updatescene import STAGES, Scene

WIDE = 296  # as wide as the panel over it
PAD = 16
GROWS_MS, WORDS_MS = 340, 220
BUTTON_H = 27
OVER = ("", "failed", "cancelled")  # nothing under way: an update can be begun
WORKSHOP = "#0e0e11"  # the scene's ground, a shade under the card's


@dataclass(frozen=True)
class Telling:
    """What the card says at one stage. The first button is the one meant."""

    title: str
    under: str = ""
    why: str = ""  # what went wrong
    command: str = ""  # to run by hand
    lines: tuple[str, ...] = ()
    parts: tuple[updating.Part, ...] = ()
    buttons: tuple[str, ...] = ()
    beside: tuple[str, ...] = ()  # small ones, beside the title


def small_ones(parts: tuple[updating.Part, ...]) -> tuple[updating.Part, ...]:
    """What uv downloads, in as few words as it takes: tabmancer, Qt (it comes in four), and how many others."""
    out: list[updating.Part] = []
    for name, whose in (("tabmancer", lambda n: n == "tabmancer"), ("Qt", lambda n: n.startswith(("pyside6", "shiboken6"))),
                        ("", lambda n: n != "tabmancer" and not n.startswith(("pyside6", "shiboken6")))):
        some = [p for p in parts if whose(p.name.lower())]
        if some:
            told = name or (some[0].name if len(some) == 1 else f"{len(some)} small ones")
            out.append(updating.Part(told, round(sum(p.mb for p in some), 1), all(p.done for p in some)))
    return tuple(out)


def telling(now: updating.Progress, command: str, *, open_news: bool = False, can: bool = True, waits: str = "") -> Telling:
    """The words of a stage. can: whether tabmancer can upgrade this install by itself, else the command is shown.
    waits: what a version that is ready waits for, before it goes in by itself."""
    version = now.version
    offer = ("Update", "What is new", "Later") if can else ("Copy", "What is new", "Later")
    if now.stage == "preparing":
        return Telling("Getting it ready", "" if now.parts else "You can go on working. The window restarts by itself.", parts=small_ones(now.parts),
                       beside=("Hide", "Cancel") if now.can_cancel else ("Hide",))
    if now.stage == "trying":
        return Telling("Trying it out", "It is started once on the side. Then the window restarts.", beside=("Hide", "Cancel"))
    if now.stage in ("ready", "restart_waits"):
        there = now.stage == "restart_waits" or not now.can_cancel  # pip and pipx have put it in place by now
        return Telling(f"{version} is in place" if there else f"{version} is ready",
                       waits or "Your terminals stay open.",
                       lines=now.news if open_news else (), buttons=("Restart now", "What is new", "Later"))
    if now.stage == "swapping":
        if now.asked:
            return Telling("Putting it in place", "The window comes back by itself.")
        return Telling("Putting it in place", "You can go on working.", beside=("Hide",))
    if now.stage == "restarting":
        return Telling("Restarting", "The window comes back by itself.")
    if now.stage == "failed":
        if now.touched and now.command.startswith("https:"):  # the Windows setup's: no command, the setup again
            return Telling(f"{version} could not be put in place", "This one still runs. Get the setup, quit tabmancer and run it.",
                           now.why, buttons=("Get the setup", "Later"))
        if now.touched:
            return Telling(f"{version} could not be put in place", "This one still runs. To do it by hand, close it and run:",
                           now.why, now.command, buttons=("Copy", "Later"))
        if now.command:  # trying again would not help
            return Telling("The update did not come through", "Nothing was changed. To do it by hand:", now.why, now.command,
                           buttons=("Copy", "Later"))
        return Telling("The update did not come through", "Nothing was changed.", now.why, buttons=("Try again", "Later"))
    under = "Called off. Nothing was changed." if now.stage == "cancelled" else f"You have {__version__}"
    return Telling(f"tabmancer {version} is out", under, command="" if can else command, buttons=offer)


class Parts(QWidget):
    """What is downloaded, on a line: a tick for what is here, a dot that goes to and fro for what is on its way."""

    def __init__(self, parent: QWidget, moves: bool) -> None:
        super().__init__(parent)
        self.parts: tuple[updating.Part, ...] = ()
        self.t = 0.0
        self.moves = moves
        self.timer = QTimer(self)
        self.timer.setInterval(40)
        self.timer.timeout.connect(self.step)

    def set_parts(self, parts: tuple[updating.Part, ...]) -> None:
        self.parts = parts
        self.setAccessibleName(", ".join(f"{p.name} {'here' if p.done else 'on its way'}" for p in parts))
        self.go()
        self.update()

    def go(self) -> None:
        if self.moves and self.isVisible() and any(not p.done for p in self.parts):
            self.timer.start()
        else:
            self.timer.stop()

    def step(self) -> None:
        self.t += 0.04
        self.update()

    def showEvent(self, _event) -> None:
        self.go()

    def hideEvent(self, _event) -> None:
        self.timer.stop()

    def paintEvent(self, _event: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setFont(font(12))
        x, y = 0.0, 14.0
        for part in self.parts:
            if part.done:
                p.setPen(QPen(QColor(INK), 1.6))
                p.drawPolyline([QPointF(x, y - 4), QPointF(x + 2.6, y - 1.4), QPointF(x + 7.4, y - 7.6)])
            else:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(INK))
                p.drawEllipse(QPointF(x + 3 + (2 * math.sin(self.t * 7) if self.moves else 0), y - 4.4), 2, 2)
            x += 12
            words = part.name + (f" {part.mb:.0f} MB" if part.mb >= 1 and not part.done else "")
            p.setPen(QColor(INK if part.done else SOFT))
            p.drawText(QPointF(x, y), words)
            x += QFontMetricsF(p.font()).horizontalAdvance(words) + 13
        p.end()


class Lines(QWidget):
    """What is new, a dot before each line."""

    def __init__(self, parent: QWidget, lines: tuple[str, ...], wide: int) -> None:
        super().__init__(parent)
        self.dots: list[int] = []
        y = 0
        for words in lines:
            label = QLabel(words, self)
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setWordWrap(True)
            label.setFont(font(13))
            label.setStyleSheet("color:#c9ccd3; background:transparent;")
            high = label.heightForWidth(wide - 14)
            label.setGeometry(14, y, wide - 14, high)
            self.dots.append(y + 9)
            y += high + 5
        self.setFixedSize(wide, max(0, y - 5))

    def paintEvent(self, _event: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(DIM))
        for y in self.dots:
            p.drawEllipse(QPointF(3, y), 2, 2)
        p.end()


def button_style(kind: str) -> str:
    edge = f"border-radius:{look.RADIUS_SMALL}px; border:none;"
    if kind == "meant":
        return (f"QPushButton {{ background:{INK}; color:{look.GROUND}; padding:0 12px; {edge} }}"
                f"QPushButton:hover {{ background:#ffffff; }}")
    if kind == "raised":
        return (f"QPushButton {{ background:{look.LIFTED}; color:{SOFT}; padding:0 12px; {edge} }}"
                f"QPushButton:hover {{ color:{INK}; }}")
    return (f"QPushButton {{ background:transparent; color:{SOFT}; padding:0 6px; {edge} }}"
            f"QPushButton:hover {{ color:{INK}; }}")


class UpdateCard(QWidget):
    """The card. place(right, floor) says where its lower right corner is, in the window; the window tells it anew
    whenever its bars move."""

    restart = Signal()  # 'Restart now'
    later = Signal()  # 'Later'
    closed = Signal()  # put away: what is under way goes on
    seated = Signal(bool)  # Bit is in the card now (the window's own out of sight), or out of it
    moved = Signal()  # its place or its height is another
    needs = Signal()  # it is about to say other words: room() is another, and it asks for a corner() with that

    def __init__(self, parent: QWidget, accent: str, updater: updating.Updater | None = None, *, command: str = "",
                 motion: str = "full", with_bit: bool = True, new: tuple[str, tuple[str, ...]] | None = None) -> None:
        """updater: the window's; it outlives the card. new: (version, its lines), told once at a version's first start."""
        super().__init__(parent)
        self.setObjectName("bit-update-bubble")  # kept over the window's Bit (bitpet.Stage.raise_all)
        self.accent, self.updater, self.command = accent, updater, command
        self.motion, self.with_bit, self.new = motion, with_bit, new
        self.can = updates.upgrade_argv() is not None
        self.now = updater.progress if updater is not None else updating.Progress()
        self.waits = ""  # what a version that is ready waits for
        self.open_news = False
        self.folded = False  # Bit left the card at this stage: something needs it
        self.scene: Scene | None = None
        self.words: QWidget | None = None
        self.buttons: dict[str, QPushButton] = {}
        self.told: Telling | None = None
        self.right, self.floor, self.top = parent.width() - 12, parent.height() - 12, 64
        self.wide = min(WIDE, max(240, parent.width() - 24))
        self.high = 0  # of the words
        self.tall, self.whole = 0.0, 0  # whole: as tall as it is to be
        self.grower = QVariantAnimation(self)
        self.grower.setDuration(GROWS_MS)
        self.grower.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.grower.valueChanged.connect(self.grown)
        self.hide()

    # --- what it is told ------------------------------------------------------------------------------------------

    def open(self) -> None:
        self.folded = self.now.stage == "cancelled"  # called off a while ago
        self.tell(self.now)
        self.show()
        self.raise_()

    def tell(self, now: updating.Progress) -> None:
        """Where the update is."""
        if now.stage != self.now.stage:
            self.open_news = self.folded = False
            self.told = None  # the same words may come with Bit in the card, or without
        self.now = now
        self.build()
        if self.scene is not None:
            self.scene.tell(now)

    def place(self, right: int, floor: int, top: int = 64) -> None:
        """Its lower right corner, and how far up there is room (less than it takes: it goes without Bit)."""
        wide = min(WIDE, max(240, self.parentWidget().width() - 24))
        if (right, floor, top, wide) == (self.right, self.floor, self.top, self.wide):
            return
        again = wide != self.wide or self.seats(floor - top) != (self.scene is not None)
        self.right, self.floor, self.top, self.wide = right, floor, top, wide
        if again and self.words is not None:
            self.told = None
            self.build()
        self.set_place()

    def corner(self, right: int, floor: int, top: int) -> None:
        """The answer to needs: where it goes with the words it is building."""
        self.right, self.floor, self.top = right, floor, top

    def room(self) -> tuple[int, ...]:
        """How high it would be, the best first: with Bit in it, and its words alone."""
        return (Scene.HEIGHT + self.high, self.high) if self.seats(Scene.HEIGHT + self.high) else (self.high,)

    def seats(self, room: int) -> bool:
        """Whether Bit is in the card at this stage, with this much room for it."""
        return (self.new is None and self.with_bit and not self.folded and self.now.stage in STAGES
                and (self.now.stage != "cancelled" or self.motion == "full")  # it is there to get its old parts back
                and room >= Scene.HEIGHT + self.high)

    def can_go(self) -> bool:
        """Whether it can be put away now: not in the seconds the new version is put in place."""
        return not self.now.asked or self.now.stage == "failed"

    def wait_for(self, words: str) -> None:
        """What the version that is ready waits for, before it goes in by itself; "" for only your word."""
        if words != self.waits:
            self.waits = words
            self.build()

    def put_away(self) -> None:
        if not self.can_go():
            return
        self.grower.stop()
        self.seat(False)
        self.hide()
        self.closed.emit()
        self.deleteLater()

    def fold(self) -> None:
        """Bit out of the card till the next stage: a session needs you, and it goes there."""
        self.folded = True
        self.again()

    def set_motion(self, motion: str, with_bit: bool) -> None:
        """How much moves from now on, and whether there is a Bit at all."""
        if (motion, with_bit) == (self.motion, self.with_bit):
            return
        self.motion, self.with_bit = motion, with_bit
        if self.scene is not None:
            self.seat(False)
        self.again()

    def again(self) -> None:
        if self.words is not None:
            self.told = None
            self.build()

    def seat(self, on: bool) -> None:
        if on == (self.scene is not None):
            return
        if on:
            self.scene = Scene(self.accent, __version__, self.motion, self)
            self.scene.over.connect(self.fold)
            self.scene.tell(self.now)
            self.scene.show()
        else:
            self.scene.let_go()
            self.scene.hide()
            self.scene.deleteLater()
            self.scene = None
        self.seated.emit(on)

    def bit_at(self) -> QRect:
        """Where Bit's words point to while it is in the card, in the window: the card's upper edge."""
        return QRect(self.x() + self.wide // 2 - 40, self.y(), 80, 40)

    # --- how it is laid -------------------------------------------------------------------------------------------

    def telling(self) -> Telling:
        if self.new is not None:
            return Telling(f"New in {self.new[0]}", lines=self.new[1], buttons=("Got it",))
        return telling(self.now, self.command, open_news=self.open_news, can=self.can, waits=self.waits)

    def build(self) -> None:
        told = self.telling()
        if told == self.told:
            return
        same = (self.told is not None and self.told.title == told.title and self.told.parts and told.parts
                and self.told.beside == told.beside)
        self.told = told
        if same:  # another part came
            self.words.findChild(Parts).set_parts(told.parts)  # not one of the words before, on their way out
            return
        old, self.words = self.words, QWidget(self)
        if old is not None:
            old.hide()
            old.deleteLater()
        self.high = high = self.lay(told)
        self.needs.emit()
        self.seat(self.seats(self.floor - self.top))
        above = Scene.HEIGHT if self.scene is not None else 0
        if self.scene is not None:
            self.scene.setGeometry(1, 1, self.wide - 2, Scene.HEIGHT - 1)
        self.words.setGeometry(0, above, self.wide, high)
        self.words.show()
        if self.motion == "full" and old is not None:
            self.fade_in(self.words)
        self.grow_to(above + high)

    def lay(self, told: Telling) -> int:
        """The words and buttons, from the top down; how tall they are."""
        words, room = self.words, self.wide - 2 * PAD
        self.buttons = {}
        right = self.wide - PAD
        for name in reversed(told.beside):
            button = self.button(name, "raised" if name == "Cancel" else "")
            size = button.sizeHint().width()
            button.setGeometry(right - size, 9, size, BUTTON_H)
            right -= size + 4
        title = self.label(told.title, 15, INK, SEMI)
        title.setGeometry(PAD, 12, right - PAD, 20)
        y = 34
        if told.parts:
            parts = Parts(words, self.motion == "full")
            parts.setGeometry(PAD, y + 1, room, 20)
            parts.set_parts(told.parts)
            y += 20
        for text, colour in ((told.why, look.AMBER), (told.under, SOFT)):
            if text:
                label = self.label(text, 13, colour)
                label.setWordWrap(True)
                label.setToolTip(text if text == told.why else "")
                high = min(label.heightForWidth(room), 54)
                label.setGeometry(PAD, y, room, high)
                y += high + 1
        if told.command:
            line = self.label(told.command, 12, INK)
            line.setFont(look.font(8.4))
            line.setWordWrap(True)
            line.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            high = line.heightForWidth(room)
            line.setGeometry(PAD, y + 4, room, high)
            y += high + 6
        if told.lines:
            lines = Lines(words, told.lines, room)
            lines.move(PAD, y + 5)
            y += lines.height() + 9
        if not told.buttons:
            return y + 8
        x = PAD
        y += 10
        for i, name in enumerate(told.buttons):
            button = self.button(name, "" if i else "meant")
            size = button.sizeHint().width()
            button.setGeometry(x, y, size, BUTTON_H)
            x += size + (10 if not i else 6)
        return y + BUTTON_H + 12

    def label(self, words: str, px: int, colour: str, weight=None) -> QLabel:
        label = QLabel(words, self.words)
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setFont(font(px, weight) if weight is not None else font(px))
        label.setStyleSheet(f"color:{colour}; background:transparent;")
        return label

    def button(self, name: str, kind: str) -> QPushButton:
        button = QPushButton(name, self.words)
        button.setFont(font(13, SEMI) if kind == "meant" else font(13))
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # the window's keys stay the window's
        button.setStyleSheet(button_style(kind))
        button.clicked.connect(lambda: self.press(name))
        self.buttons[name] = button
        return button

    @staticmethod
    def fade_in(words: QWidget) -> None:
        seen = QGraphicsOpacityEffect(words)
        seen.setOpacity(0.0)
        words.setGraphicsEffect(seen)
        fade = QVariantAnimation(words)
        fade.setDuration(WORDS_MS)
        fade.setStartValue(0.0)
        fade.setEndValue(1.0)
        fade.valueChanged.connect(seen.setOpacity)
        fade.finished.connect(lambda: words.setGraphicsEffect(None))
        fade.start()

    def grow_to(self, whole: int) -> None:
        self.whole = whole
        self.grower.stop()
        if self.motion != "full":
            self.grown(whole)
            return
        self.grower.setStartValue(float(self.tall))
        self.grower.setEndValue(float(whole))
        self.grower.start()

    def grown(self, tall: float) -> None:
        self.tall = float(tall)
        self.set_place()

    def set_place(self) -> None:
        tall = round(self.tall)
        spot = QRect(self.right - self.wide, self.floor - tall, self.wide, tall)
        if spot != self.geometry():
            self.setGeometry(spot)
            self.moved.emit()

    def sizeHint(self) -> QSize:
        return QSize(self.wide, self.whole)

    # --- what is pressed ------------------------------------------------------------------------------------------

    def press(self, name: str) -> None:
        if name in ("Update", "Try again"):
            self.updater.start()
            self.tell(self.updater.progress)
        elif name == "Cancel":
            self.updater.cancel()
        elif name == "Restart now":
            self.restart.emit()
        elif name == "Copy":
            QApplication.clipboard().setText(self.told.command)
            button = self.buttons["Copy"]
            button.setText("Copied")
            QTimer.singleShot(1600, button, lambda: button.setText("Copy"))
        elif name == "Get the setup":
            webbrowser.open(self.now.command)
        elif name == "What is new":
            if self.now.news:
                self.open_news = not self.open_news
                self.build()
            else:  # its own words come with it: before that, they are on its page
                webbrowser.open(updates.release_url(self.now.version))
        else:  # Later, Hide, Got it
            if name == "Later":
                self.later.emit()
            self.put_away()

    def paintEvent(self, _event: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(look.LINE), 1))
        p.setBrush(QColor(look.CARD))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), look.RADIUS, look.RADIUS)
        if self.scene is not None:
            p.fillRect(QRectF(1, 1, self.width() - 2, Scene.HEIGHT - 1), QColor(WORKSHOP))
            p.fillRect(QRectF(1, Scene.HEIGHT, self.width() - 2, 1), QColor(look.LINE))
        p.end()
