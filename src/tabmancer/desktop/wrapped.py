"""W in the window: tabmancer Wrapped, your finished week as a show, and with every fourth the last four as one more.
Which show tells it is not chosen: they take turns (wrapdays.show_of; desktop/shows has them).

What is new plays, the week and then the month. Watched already, the window says when the next one comes, and plays the
last one again if you like.

You move it on: a scene plays to its stop and stays, alive, till a click, Space, Enter or →; ← goes a scene back, R plays
it again. N puts the names of teams and projects in, S saves the picture (A the tall one for a story), C copies it, V makes
the film, P takes it where you share it. Nothing is posted until you post it.

The week is told off the window's thread (wraptell.told); what was told stays for as long as the window is open."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from dataclasses import replace
from datetime import date

from PySide6.QtCore import QEvent, QPoint, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QImage, QKeyEvent, QMouseEvent, QPainter
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .. import card, errorlog, share, wrapdays, wrapstory
from ..actions import Note
from ..wrapstory import MONTH, SHOWS, WEEK, Story
from . import bitpet, faces, look, shows
from .handover import label
from .shows import STAGE, Show, pictures, waiting
from .stats import Worker

Tell = Callable[[date, str], Story]  # the last day and the period, on a thread of its own

FRAME_MS = 16
LONGEST = 0.05  # seconds: the thread held up longer, the film goes on from where it was, no leap
RUSH = 6.0  # a click while a scene still plays: it runs to its stop this much quicker
NOTE_COLOURS = {"information": look.TEXT, "warning": look.AMBER, "error": look.RED}
READING = {WEEK: "Reading your week…", MONTH: "Reading your last four weeks…"}
FIRST_TIME = "The first time it looks through all your weeks: about a minute."
FAILED, UNSHOWN = "This could not be read", "This one could not be shown"
TRY = "R tries again."
EMPTY = {WEEK: "Nothing ran that week", MONTH: "Nothing ran in four weeks"}
GO_ON, THE_END = "Click to go on", "The end   ·   R plays it again"
MONTH_TOO, MONTH_NOW = "Your month is here too", "Watch your month"
ASKS, AGAIN, MONTH_AGAIN = "Do you want to watch it again?", "Watch it again", "Your month again"
SAID: dict[tuple[date, str], Story] = {}  # told already, by the last day and the period


TELLING = threading.Lock()


def told_once(tell: Tell, last: date, period: str) -> Story:
    """A period's story, on a thread: read once, however many ask (the reading ahead on your day, then W)."""
    with TELLING:
        if (last, period) not in SAID:
            SAID[last, period] = tell(last, period)
        return SAID[last, period]


class Stage(QWidget):
    """The show, as large as fits, on its two clocks."""

    moved = Signal()  # another scene, or this one has come to its stop
    broke = Signal(str)  # a frame could not be drawn, and why
    over = Signal()  # a click after its end

    def __init__(self, still: bool = False, now: Callable[[], float] = time.monotonic) -> None:
        super().__init__()
        self.still, self.clock = still, now
        self.play: Show | None = None
        self.sign = ""  # on a board beside Bit (shows/waiting.py)
        self.words, self.more, self.mood = "", "", waiting.READING  # instead of a show: Bit, and these words (shows/waiting.py)
        self.scene, self.at, self.now, self.rush = 0, 0.0, 0.0, False
        self.last = now()
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.setInterval(FRAME_MS)
        self.timer.timeout.connect(self.tick)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMinimumSize(480, 270)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)

    def sizeHint(self) -> QSize:
        return QSize(*STAGE)

    # --- what it shows --------------------------------------------------------------------------------------

    def set(self, play: Show | None, words: str = "", more: str = "", *, mood: str = waiting.READING, sign: str = "", keep: bool = False) -> None:
        """Another show from its beginning (keep: the same one drawn anew, where it is), or words in its place."""
        self.play, self.words, self.more, self.mood, self.sign = play, words, more, mood, sign
        if not keep:
            self.now = 0.0
            self.go(0)
        self.run()
        self.update()

    def go(self, scene: int) -> None:
        """To the beginning of a scene; where nothing moves, to its stop."""
        self.scene = scene
        stops = self.play.stops if self.play else (0.0,)
        self.at = stops[scene] if self.still else stops[scene - 1] if scene else 0.0
        self.rush = False
        self.moved.emit()
        self.update()

    def rests(self) -> bool:
        return self.play is None or self.at >= self.play.stops[self.scene]

    def ended(self) -> bool:
        return self.play is not None and self.rests() and self.scene == len(self.play.stops) - 1

    def on(self) -> None:
        """A click: the next scene; while this one still plays, it hurries to its stop."""
        if self.play is None:
            return
        if self.ended():
            self.over.emit()
        elif self.rests():
            self.go(self.scene + 1)
        else:
            self.rush = True

    def back(self) -> None:
        if self.play is not None:
            self.go(max(0, self.scene - 1))

    # --- the clocks -----------------------------------------------------------------------------------------

    def run(self) -> None:
        moves = not self.still and self.isVisible()
        if moves and not self.timer.isActive():
            self.last = self.clock()
            self.timer.start()
        elif not moves:
            self.timer.stop()

    def tick(self) -> None:
        now = self.clock()
        dt, self.last = min(LONGEST, max(0.0, now - self.last)), now
        self.now += dt
        if self.play is not None and not self.rests():
            self.at = min(self.play.stops[self.scene], self.at + dt * (RUSH if self.rush else 1.0))
            if self.rests():
                self.rush = False
                self.moved.emit()
                self.ahead()
        self.update()

    def ahead(self) -> None:
        """While you read, a show may draw what its next scene needs (Show.ahead, where it has one)."""
        if (ready := getattr(self.play, "ahead", None)) is not None and not self.ended():
            QTimer.singleShot(120, self, lambda scene=self.scene + 1: ready(scene))

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.run()

    def hideEvent(self, event) -> None:
        self.timer.stop()
        super().hideEvent(event)

    # --- drawing, and the pointer ---------------------------------------------------------------------------

    def box(self) -> QRectF:
        k = min(self.width() / STAGE[0], self.height() / STAGE[1])
        w, h = STAGE[0] * k, STAGE[1] * k
        return QRectF((self.width() - w) / 2, (self.height() - h) / 2, w, h)

    def on_a_pixel(self, spot: QPointF) -> QPointF:
        """The nearest place that is a whole pixel of the screen: at 125 % the shows' squares are whole pixels then."""
        ratio, here = self.devicePixelRatioF(), QPointF(self.mapTo(self.window(), QPoint(0, 0)))
        at = (here + spot) * ratio
        return QPointF(round(at.x()), round(at.y())) / ratio - here

    @faces.framed
    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(look.GROUND))
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing
                         | QPainter.RenderHint.SmoothPixmapTransform)
        box = self.box()
        p.setClipRect(box)
        p.translate(self.on_a_pixel(box.topLeft()))
        p.scale(box.width() / STAGE[0], box.height() / STAGE[1])
        try:
            if self.play is not None:
                self.play.paint(p, self.at, self.now)
            else:
                waiting.paint(p, waiting.STILL if self.still else self.now, self.words, self.more, self.mood, self.sign)
        except Exception as error:
            if self.play is None:
                raise
            self.play = None  # not tried again sixty times a second
            errorlog.log_error("desktop.wrapped", error)
            why = f"{type(error).__name__}: {error}"
            QTimer.singleShot(0, self, lambda: self.broke.emit(why))
        finally:  # a painter left at work takes the whole program down with it
            p.end()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.on()


class Scenes(QWidget):
    """Where the film is: a short bar for each scene, the one playing filling up. A click goes to one."""

    picked = Signal(int)
    WIDE, GAP = 26, 5

    def __init__(self, stage: Stage) -> None:
        super().__init__()
        self.stage = stage
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(16)

    def count(self) -> int:
        return len(self.stage.play.stops) if self.stage.play else 0

    def sizeHint(self) -> QSize:
        return QSize(max(1, self.count() * (self.WIDE + self.GAP) - self.GAP), 16)

    def paintEvent(self, _event) -> None:
        if self.stage.play is None:
            return
        p = QPainter(self)
        stops, now = self.stage.play.stops, self.stage.scene
        for k in range(len(stops)):
            box = QRectF(k * (self.WIDE + self.GAP), 6, self.WIDE, 3)
            p.fillRect(box, QColor(look.LIFTED))
            begun = stops[k - 1] if k else 0.0
            much = 1.0 if k < now else 0.0 if k > now else (self.stage.at - begun) / max(0.01, stops[k] - begun)
            if much > 0:
                p.fillRect(QRectF(box.x(), box.y(), box.width() * min(1.0, much), box.height()), QColor(look.TEXT))

    def mousePressEvent(self, event: QMouseEvent) -> None:
        k = int(event.position().x() // (self.WIDE + self.GAP))
        if 0 <= k < self.count():
            self.picked.emit(k)


class Strip(QLabel):
    """What is too long to say beside the buttons, over the show's foot, till you click it or go on. (In the row it made the
    window wider than a small screen.)"""

    def __init__(self, stage: Stage) -> None:
        super().__init__(stage)
        self.scene = 0
        self.setTextFormat(Qt.TextFormat.RichText)
        self.setFont(look.ui_font(9.5))
        self.setWordWrap(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet(f"background:{look.RAISED}; padding:8px 12px;")
        self.hide()

    def say(self, html: str) -> None:
        self.setText(html)
        self.scene = self.stage().scene
        self.setVisible(bool(html))
        self.place()

    def stage(self) -> Stage:
        return self.parentWidget()

    def place(self) -> None:
        box = self.stage().box().toRect()
        high = self.heightForWidth(box.width())
        self.setGeometry(box.x(), box.bottom() + 1 - high, box.width(), high)

    def mousePressEvent(self, _event: QMouseEvent) -> None:
        self.hide()


class WrappedDialog(QDialog):
    """Esc (or W) closes it. Window-modal, never waited on. tell: the period's Story, called on a thread; made: a show by
    its key (shows.made)."""

    def __init__(self, parent: QWidget | None, tell: Tell, accent: str, *, today: date | None = None, still: bool = False,
                 first_time: bool = False, worker: Worker | None = None, keep: bool = True,
                 made: Callable[[str], Callable[[Story], Show]] = shows.made) -> None:
        super().__init__(parent)
        self.tell, self.accent, self.made = tell, accent, made
        self.today, self.keep = today or date.today(), keep  # keep: what is watched is kept (not in a made-up world)
        self.last = wrapdays.last(self.today)
        self.period, self.names = WEEK, False
        self.story: Story | None = None
        self.show_key = wrapdays.show_of(self.last)
        self.first_time = first_time
        self.telling: set[tuple[date, str]] = set()  # what a thread is on: asked for again meanwhile, it is not told twice
        self.failed: set[str] = set()  # the shows that could not be shown
        self.fresh = wrapdays.fresh(self.today) if keep else [WEEK, MONTH]
        self.filming: pictures.Filming | None = None
        self.worker = worker or Worker(self)
        self.setWindowTitle("tabmancer Wrapped")
        self.setObjectName("wrapped")
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.stage = Stage(still)
        self.scenes = Scenes(self.stage)
        self.strip = Strip(self.stage)
        self.stage.moved.connect(self.told_where)
        self.stage.moved.connect(self.watched)
        self.stage.over.connect(self.go_on)
        self.stage.broke.connect(self.fell)
        self.stage.timer.timeout.connect(self.scenes.update)
        self.scenes.picked.connect(self.stage.go)

        box = QVBoxLayout(self)
        box.setContentsMargins(14, 10, 14, 10)
        box.setSpacing(8)
        top = QHBoxLayout()
        top.setSpacing(4)
        self.heading = label("")
        top.addWidget(self.heading)
        top.addStretch(1)
        box.addLayout(top)
        box.addWidget(self.stage, 1)

        self.foot = QWidget()  # the film's own; the page without one has other buttons
        low = QHBoxLayout(self.foot)
        low.setContentsMargins(0, 0, 0, 0)
        low.setSpacing(6)
        self.month_button = self.button(MONTH_NOW, self.go_on, MONTH_TOO)
        self.month_button.setStyleSheet(look.button_qss("primary", accent))
        self.hint, self.note = label(""), label("")
        self.note.setMinimumWidth(1)  # never what makes the window wider
        self.names_button = self.button("Names", self.turn_names, "The names of your teams and projects: off for a picture you share (N)")
        self.save_button = self.button("Save", lambda: self.under(self.save_button, self.save_menu()), "The picture, or the film")
        self.share_button = self.button("Share", lambda: self.under(self.share_button, self.share_menu()),
                                        "Nothing is posted until you post it (P)")
        self.save_button.setStyleSheet(look.button_qss())
        self.share_button.setStyleSheet(look.button_qss("primary", accent))
        low.addWidget(self.scenes)
        low.addSpacing(8)
        low.addWidget(self.hint)
        low.addStretch(1)
        low.addWidget(self.note)
        for button in (self.month_button, self.names_button, self.save_button, self.share_button):
            low.addWidget(button)
        box.addWidget(self.foot)
        self.page = QWidget()
        two = QHBoxLayout(self.page)
        two.setContentsMargins(0, 0, 0, 0)
        two.setSpacing(8)
        self.again_button = self.button(AGAIN, self.again)
        self.month_again_button = self.button(MONTH_AGAIN, lambda: self.again(MONTH))
        self.again_button.setStyleSheet(look.button_qss("primary", accent))
        self.month_again_button.setStyleSheet(look.button_qss())
        asks = QLabel(ASKS)
        asks.setStyleSheet(f"color:{look.TEXT};")
        two.addStretch(1)
        two.addWidget(asks)
        two.addSpacing(8)
        two.addWidget(self.again_button)
        two.addWidget(self.month_again_button)
        two.addStretch(1)
        box.addWidget(self.page)
        high = max(self.foot.sizeHint().height(), self.page.sizeHint().height())  # the stage keeps its size
        self.foot.setFixedHeight(high)
        self.page.setFixedHeight(high)
        self.setStyleSheet(f"QDialog#wrapped {{ background:{look.GROUND}; }} QLabel {{ color:{look.TEXT}; }}")
        self.resize(self.fitting())
        self.finished.connect(self.closed)
        if self.fresh:
            self.take(self.fresh[0])
        else:
            self.nothing_new()

    def fitting(self) -> QSize:
        """The show at its own size, or as large as the screen it opens on has room for."""
        screen = (self.parentWidget() or self).screen()
        room = screen.availableSize() if screen is not None else QSize(1400, 900)
        wide, high = room.width() - 24, room.height() - 48  # the window's own title bar and edges
        k = min(1.0, (wide - 28) / STAGE[0], (high - 90) / STAGE[1])
        return QSize(round(STAGE[0] * k) + 28, round(STAGE[1] * k) + 90)

    def button(self, words: str, slot: Callable[[], None], tip: str = "") -> QPushButton:
        out = QPushButton(words, self)
        out.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        out.setCursor(Qt.CursorShape.PointingHandCursor)
        out.setToolTip(tip)
        out.setFont(look.ui_font(8.7))
        out.clicked.connect(lambda _=False: slot())
        return out

    # --- what is told ---------------------------------------------------------------------------------------

    def nothing_new(self) -> None:
        """All of it watched: when the next one comes, and the last one again if you like."""
        self.story = None
        self.turn_page(True)
        words, more = wrapdays.nothing_new(self.today)
        days = (wrapdays.following(self.today) - self.today).days
        self.stage.set(None, words, more, mood=waiting.WATCHED, sign=f"IN {days} DAYS" if days > 1 else "TOMORROW")
        self.month_again_button.setVisible(wrapdays.last_month(self.today) is not None)
        self.say_all()

    def turn_page(self, on: bool) -> None:
        self.page.setVisible(on)
        self.foot.setVisible(not on)

    def again(self, period: str = WEEK) -> None:
        """What was watched already, in the show it was then."""
        self.take(period, wrapdays.last_month(self.today) if period == MONTH else None)

    def go_on(self) -> None:
        """After the week's end: the month, where it is new."""
        if self.month_waits():
            self.take(MONTH)

    def month_waits(self) -> bool:
        return self.period == WEEK and MONTH in self.fresh and self.stage.ended()

    def watched(self) -> None:
        """Seen to its end, or to the end of its last scene but one: it is not new any more."""
        stage = self.stage
        if not self.keep or self.story is None or stage.play is None:
            return
        left = len(stage.play.stops) - 1 - stage.scene
        if left <= 0 or left == 1 and stage.rests():
            wrapdays.watched(self.last, self.period, self.today)

    def take(self, period: str, last: date | None = None) -> None:
        """The week or the month (that ended on last): told already, or told now, off this thread."""
        self.period, self.last = period, last or wrapdays.last(self.today)
        self.story = None
        self.failed = set()
        self.show_key = wrapdays.show_of(self.last, period)
        self.turn_page(False)
        if (known := SAID.get((self.last, period))) is not None:
            self.came(self.last, period, known)
            return
        self.stage.set(None, READING[period], FIRST_TIME if self.first_time else "")
        self.say_all()
        if (key := (self.last, period)) in self.telling:
            return
        self.telling.add(key)

        def work() -> Story | str:
            try:
                return told_once(self.tell, *key)
            except Exception as error:  # noqa: BLE001 - whatever it is, the window says it and stays
                return f"{type(error).__name__}: {error}"

        self.worker.run(work, lambda story: self.came(*key, story))

    def came(self, last: date, period: str, story: Story | str) -> None:
        self.telling.discard((last, period))
        if isinstance(story, Story):
            SAID[last, period] = story
            self.first_time = False
        if (last, period) != (self.last, self.period):
            return  # the other one was asked for meanwhile
        if isinstance(story, str):
            self.stage.set(None, FAILED, f"{story}. {TRY}", mood=waiting.FAILED)
        elif not story.sessions:
            if self.keep:
                wrapdays.watched(last, period, self.today)  # there is nothing to come back for
            self.stage.set(None, EMPTY[period], f"The next one comes {wrapdays.on(wrapdays.following(self.today), self.today)}.",
                           mood=waiting.EMPTY)
        else:
            self.story = story
            self.begin()
        self.say_all()

    def begin(self, keep: bool = False) -> None:
        if self.story is not None:
            try:
                play = self.made(self.show_key)(replace(self.story, names=self.names))
            except Exception as error:  # noqa: BLE001 - as when it could not be read: said, and the other shows still there
                errorlog.log_error("desktop.wrapped", error)
                self.fell(f"{type(error).__name__}: {error}")
                return
            if self.keep:
                wrapdays.shown(self.last, self.period, self.show_key)
            self.stage.set(play, keep=keep and self.stage.scene < len(play.stops))

    def fell(self, why: str) -> None:
        """This show cannot be shown: the next one tells it, or, where none can, that is said in its place."""
        self.failed.add(self.show_key)
        at = SHOWS.index(self.show_key)
        if (key := next((key for key in (*SHOWS[at:], *SHOWS[:at]) if key not in self.failed), None)) is not None:
            self.show_key = key
            self.begin()
        else:
            self.stage.set(None, UNSHOWN, why, mood=waiting.FAILED)
        self.told_where()

    def turn_names(self) -> None:
        self.names = not self.names
        self.begin(keep=True)
        self.say_all()

    # --- the words round it ---------------------------------------------------------------------------------

    def say_all(self) -> None:
        when = f"   {wrapstory.dates(self.story)}" if self.story else ""
        what = "Wrapped" if self.stage.mood == waiting.WATCHED and self.stage.play is None else "Your week" if self.period == WEEK else "Your month"
        self.heading.setText(look.styled(what, f"bold {look.TEXT}") + look.styled(when, look.MUTED))
        self.names_button.setStyleSheet(look.segment_qss(self.names, look.EDGE_STRONG))
        for button in (self.names_button, self.save_button, self.share_button):
            button.setEnabled(self.story is not None)
        self.told_where()

    def told_where(self) -> None:
        if self.stage.scene != self.strip.scene:
            self.strip.hide()
        self.scenes.setVisible(self.stage.play is not None)
        self.scenes.updateGeometry()
        self.scenes.update()
        if (waits := self.month_waits()) != self.month_button.isVisibleTo(self):
            self.month_button.setVisible(waits)
            self.share_button.setStyleSheet(look.button_qss() if waits else look.button_qss("primary", self.accent))  # one is filled
        words = "" if self.stage.play is None else MONTH_TOO if self.month_waits() else THE_END if self.stage.ended() else GO_ON if self.stage.rests() else ""
        self.hint.setText(look.styled(words, look.MUTED))

    def say(self, note: Note) -> None:
        """Beside the buttons where there is room for it, else over the show's foot."""
        html = look.span(note.words, NOTE_COLOURS.get(note.severity, look.TEXT))
        taken = sum(one.sizeHint().width() for one in (self.scenes, self.hint, self.names_button, self.save_button, self.share_button))
        taken += self.month_button.sizeHint().width() if self.month_waits() else 0
        fits = self.note.fontMetrics().horizontalAdvance(note.words) <= self.width() - 28 - taken - 50
        self.note.setText(html if fits else "")
        self.strip.say("" if fits else html)

    # --- the picture and the film ---------------------------------------------------------------------------

    def picture(self, shape: str = pictures.WIDE) -> QImage:
        """Drawn by a show of its own: the one on the stage is where it is."""
        assert self.story is not None
        return pictures.picture(self.made(self.show_key)(replace(self.story, names=self.names)), shape)

    def save(self, shape: str = pictures.WIDE) -> None:
        if self.story is None:
            return
        try:
            path = card.save_data(pictures.png(self.picture(shape)), pictures.filename(self.story, self.show_key, shape))
        except Exception as error:  # noqa: BLE001 - a full disk, or a picture that could not be drawn
            self.say(Note(f"The picture was not saved: {error}", "error"))
            return
        self.say(Note(f"Saved in {path.parent.name}: {path.name}"))

    def copy(self) -> None:
        if self.story is None:
            return
        try:
            QGuiApplication.clipboard().setImage(self.picture())
        except Exception as error:  # noqa: BLE001
            self.say(Note(f"The picture was not copied: {error}", "error"))
            return
        self.say(Note("Copied: paste it where you share it."))

    def film(self) -> None:
        """Made while you go on watching: a second film waits for the first."""
        if self.story is None or self.filming is not None:
            return
        if refused := share.film_refusal():
            self.say(Note(refused, seconds=8))
            return
        try:
            show = self.made(self.show_key)(replace(self.story, names=self.names))
        except Exception as error:  # noqa: BLE001
            self.say(Note(f"The film was not made: {error}", "error"))
            return
        self.filming = pictures.Filming(show, self.story, self.show_key, self)
        self.filming.went.connect(lambda much: self.say(Note(f"Making the film… {round(much * 100)}%")))
        self.filming.done.connect(self.filmed)
        self.filming.start()

    def filmed(self, path, what: str) -> None:
        if self.filming is not None:
            self.filming.deleteLater()
            self.filming = None
        if path is None:
            self.say(Note(f"The film was not made: {what}", "error"))
            return
        share.reveal(path)
        self.say(Note(f"The {what} is in {path.parent.name}: {path.name}"))

    def share_to(self, key: str) -> None:
        if self.story is None:
            return
        words = wrapstory.post(self.story)
        place = next((one for one in share.PLACES if one.key == key), None)
        if place is None:
            QGuiApplication.clipboard().setText(words)
            self.say(Note("The post's words are copied."))
            return
        shape = pictures.STORY if place.shape == "story" else pictures.WIDE
        try:
            image = self.picture(shape)
            path = card.save_data(pictures.png(image), pictures.filename(self.story, self.show_key, shape))
        except Exception as error:  # noqa: BLE001
            self.say(Note(f"The picture was not saved: {error}", "error"))
            return
        QGuiApplication.clipboard().setImage(image)
        self.say(Note(share.taken(place, path, words, copied=True)))

    # --- menus and keys -------------------------------------------------------------------------------------

    def menu(self, rows: list[tuple[str, str, Callable[[], None]]]) -> QMenu:
        out = QMenu(self)
        for key, words, slot in rows:
            out.addAction(f"{words}\t{key.upper()}").triggered.connect(lambda _=False, slot=slot: slot())
        out.aboutToHide.connect(out.deleteLater)
        return out

    def save_menu(self) -> QMenu:
        whole = pictures.shutil.which("ffmpeg")
        out = self.menu([("s", "The picture, wide", self.save), ("a", "The picture, tall for a story", lambda: self.save(pictures.STORY)),
                         ("c", "Copy the picture", self.copy),
                         ("v", "The whole film (MP4)" if whole else "How it ends, moving (GIF)", self.film)])
        if not whole:
            out.addSeparator()
            out.addAction("With ffmpeg installed: the whole film").setEnabled(False)
        return out

    def share_menu(self) -> QMenu:
        out = self.menu([(place.key, f"{place.label}: {place.how}", lambda key=place.key: self.share_to(key)) for place in share.PLACES]
                        + [("w", "Only the words, copied", lambda: self.share_to("w"))])
        return out

    def under(self, button: QPushButton, menu: QMenu) -> None:
        """Over its button: they stand at the window's foot."""
        menu.popup(button.mapToGlobal(QPoint(button.width() - menu.sizeHint().width(), -menu.sizeHint().height() - 4)))

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key, text, stage = event.key(), event.text().lower(), self.stage
        paged = stage.play is None and stage.mood == waiting.WATCHED
        if paged and (text == "r" or key in (Qt.Key.Key_Right, Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter)):
            self.again()
        elif key == Qt.Key.Key_Space and stage.play is not None and (own := getattr(stage.play, "key", None)) is not None and not stage.rests():
            own("space", stage.now)  # Bit's game: it jumps
        elif key in (Qt.Key.Key_Right, Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            stage.on()
        elif key == Qt.Key.Key_Left:
            stage.back()
        elif event.text() in ("W", "q"):
            self.reject()
        elif text == "r":
            if stage.play is None and stage.mood == waiting.FAILED:
                self.take(self.period, self.last)  # read once more
            else:
                stage.go(0)
        elif text == "n" and self.story is not None:
            self.turn_names()
        elif text == "s":
            self.save()
        elif text == "a":
            self.save(pictures.STORY)
        elif text == "c":
            self.copy()
        elif text == "v":
            self.film()
        elif text == "p" and self.story is not None:
            self.under(self.share_button, self.share_menu())
        else:
            super().keyPressEvent(event)  # Esc: closed

    def showEvent(self, event: QEvent) -> None:
        super().showEvent(event)
        self.setFocus()
        if (pet := bitpet.host_of(self)) is not None:
            pet.lend(self)  # one Bit: it is in the show

    def hideEvent(self, event: QEvent) -> None:
        super().hideEvent(event)
        if (pet := bitpet.host_of(self)) is not None:
            pet.give_back(self)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.layout().activate()  # the stage has its new size now
        self.strip.place()

    def closed(self) -> None:
        if self.filming is not None:
            self.filming.stop()
        self.deleteLater()
