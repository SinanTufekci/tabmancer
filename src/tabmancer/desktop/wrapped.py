"""W in the window: tabmancer Wrapped, your finished week (or the last four) as a show. There are four of them
(desktop/shows), a different one each week in turn (wrapstory.turn), and the same week can be watched in any of them.

You move it on: a scene plays to its stop and stays, alive, till a click, Space, Enter or →; ← goes a scene back, R plays
it again. 1 and 2 take the week and the month, T the next show, N puts the names of teams and projects in, S saves the
picture (A the tall one for a story), C copies it, V makes the film, P takes it where you share it. Nothing is posted
until you post it.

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
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .. import card, errorlog, share, wrapstory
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
EMPTY = {WEEK: "Nothing ran that week. It starts again on Friday.", MONTH: "Nothing ran in four weeks"}
GO_ON, THE_END = "Click to go on", "The end   ·   R plays it again"
SAID: dict[tuple[date, str], Story] = {}  # told already, by the last day and the period


TELLING = threading.Lock()


def told_once(tell: Tell, last: date, period: str) -> Story:
    """A period's story, on a thread: read once, however many ask (Friday's reading ahead, then W)."""
    with TELLING:
        if (last, period) not in SAID:
            SAID[last, period] = tell(last, period)
        return SAID[last, period]


class Stage(QWidget):
    """The show, as large as fits, on its two clocks."""

    moved = Signal()  # another scene, or this one has come to its stop
    broke = Signal(str)  # a frame could not be drawn, and why

    def __init__(self, still: bool = False, now: Callable[[], float] = time.monotonic) -> None:
        super().__init__()
        self.still, self.clock = still, now
        self.play: Show | None = None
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

    def set(self, play: Show | None, words: str = "", more: str = "", *, mood: str = waiting.READING, keep: bool = False) -> None:
        """Another show from its beginning (keep: the same one drawn anew, where it is), or words in its place."""
        self.play, self.words, self.more, self.mood = play, words, more, mood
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
        if self.play is None or self.ended():
            return
        if self.rests():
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
                waiting.paint(p, waiting.STILL if self.still else self.now, self.words, self.more, self.mood)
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
                 first_time: bool = False, worker: Worker | None = None,
                 made: Callable[[str], Callable[[Story], Show]] = shows.made) -> None:
        super().__init__(parent)
        self.tell, self.accent, self.made = tell, accent, made
        self.last = wrapstory.finished(today or date.today())
        self.period, self.names = WEEK, False
        self.story: Story | None = None
        self.show_key = wrapstory.turn(self.last)
        self.first_time = first_time
        self.telling: set[str] = set()  # the periods a thread is on: asked for again meanwhile, it is not told twice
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
        self.periods = {period: self.button(words, lambda _=False, period=period: self.take(period), tip)
                        for period, words, tip in ((WEEK, "Week", "The finished week, Friday to Thursday (1)"),
                                                   (MONTH, "Month", "The last four weeks (2)"))}
        self.ways = {key: self.button(shows.LABELS[key], lambda _=False, key=key: self.turn_to(key),
                                      "The same time, told this way (T: the next one)") for key in SHOWS}
        for button in self.periods.values():
            top.addWidget(button)
        rule = QFrame()
        rule.setFixedSize(1, 18)
        rule.setStyleSheet(f"background:{look.LINE}; border:none;")
        top.addSpacing(6)
        top.addWidget(rule)
        top.addSpacing(6)
        for button in self.ways.values():
            top.addWidget(button)
        box.addLayout(top)
        box.addWidget(self.stage, 1)

        low = QHBoxLayout()
        low.setSpacing(6)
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
        for button in (self.names_button, self.save_button, self.share_button):
            low.addWidget(button)
        box.addLayout(low)
        self.setStyleSheet(f"QDialog#wrapped {{ background:{look.GROUND}; }} QLabel {{ color:{look.TEXT}; }}")
        self.resize(self.fitting())
        self.finished.connect(self.closed)
        self.take(WEEK)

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

    def take(self, period: str) -> None:
        """The week or the month: told already, or told now, off this thread."""
        self.period = period
        self.story = None
        self.show_key = wrapstory.turn(self.last, period)
        if (known := SAID.get((self.last, period))) is not None:
            self.came(period, known)
            return
        self.stage.set(None, READING[period], FIRST_TIME if self.first_time else "")
        self.say_all()
        if period in self.telling:
            return
        self.telling.add(period)

        def work() -> Story | str:
            try:
                return told_once(self.tell, self.last, period)
            except Exception as error:  # noqa: BLE001 - whatever it is, the window says it and stays
                return f"{type(error).__name__}: {error}"

        self.worker.run(work, lambda story: self.came(period, story))

    def came(self, period: str, story: Story | str) -> None:
        self.telling.discard(period)
        if isinstance(story, Story):
            SAID[self.last, period] = story
            self.first_time = False
        if period != self.period:
            return  # the other one was asked for meanwhile
        if isinstance(story, str):
            self.stage.set(None, FAILED, story, mood=waiting.FAILED)
        elif not story.sessions:
            self.stage.set(None, EMPTY[period], mood=waiting.EMPTY)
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
            self.stage.set(play, keep=keep and self.stage.scene < len(play.stops))

    def fell(self, why: str) -> None:
        """This show cannot be shown: said in its place; T, or a name at the top, takes another."""
        self.stage.set(None, UNSHOWN, why, mood=waiting.FAILED)
        self.told_where()

    def turn_to(self, key: str) -> None:
        if key != self.show_key:
            self.show_key = key
            self.begin()
            self.say_all()

    def turn_names(self) -> None:
        self.names = not self.names
        self.begin(keep=True)
        self.say_all()

    # --- the words round it ---------------------------------------------------------------------------------

    def say_all(self) -> None:
        when = f"   {wrapstory.dates(self.story)}" if self.story else ""
        self.heading.setText(look.styled("Your week" if self.period == WEEK else "Your month", f"bold {look.TEXT}")
                             + look.styled(when, look.MUTED))
        for period, button in self.periods.items():
            button.setStyleSheet(look.segment_qss(period == self.period, look.EDGE_STRONG))
        for key, button in self.ways.items():
            button.setStyleSheet(look.segment_qss(key == self.show_key, self.accent))
            button.setEnabled(self.story is not None)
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
        words = "" if self.stage.play is None else THE_END if self.stage.ended() else GO_ON if self.stage.rests() else ""
        self.hint.setText(look.styled(words, look.MUTED))

    def say(self, note: Note) -> None:
        """Beside the buttons where there is room for it, else over the show's foot."""
        html = look.span(note.words, NOTE_COLOURS.get(note.severity, look.TEXT))
        taken = sum(one.sizeHint().width() for one in (self.scenes, self.hint, self.names_button, self.save_button, self.share_button))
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
        if key == Qt.Key.Key_Space and stage.play is not None and (own := getattr(stage.play, "key", None)) is not None and not stage.rests():
            own("space", stage.now)  # Bit's game: it jumps
        elif key in (Qt.Key.Key_Right, Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            stage.on()
        elif key == Qt.Key.Key_Left:
            stage.back()
        elif event.text() in ("W", "q"):
            self.reject()
        elif text == "r":
            stage.go(0)
        elif text in ("1", "2"):
            failed = stage.play is None and stage.mood == waiting.FAILED  # then it is read again
            if self.period != (wanted := WEEK if text == "1" else MONTH) or failed:
                self.take(wanted)
        elif text == "t" and self.story is not None:
            self.turn_to(SHOWS[(SHOWS.index(self.show_key) + 1) % len(SHOWS)])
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
