"""The New window's card for a session: whom it makes (a head for each project it opens in, in that project's own
colour) and what it runs on, a row a thing: the CLI, the model, the effort, the context, the advisor.

Segments is a row's choice, with what formparts.Choice has (words, labels, value, pick, step, set_options, changed),
painted: one of a few in words, a head on each (the CLIs), or steps to click up (the effort). What does not fit in the
row is behind 'more', in a list.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from itertools import pairwise

from PySide6.QtCore import QPoint, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFocusEvent, QKeyEvent, QPainter, QResizeEvent
from PySide6.QtWidgets import QSizePolicy, QWidget

from .. import facemarks, picks
from . import look
from .crewmoves import TURNED, Moves, turned
from .crewparts import (
    GREY_HEAD,
    Painted,
    PickList,
    box,
    chevron,
    face,
    hue,
    say,
    small_head,
    stage,
    width,
    wrap,
)
from .paint import mixed

MORE = "more\n"  # the place that opens the list of all of them
DOOR = "door\n"
WORDS, HEADS, STEPS = "words", "heads", "steps"
LEFT = 216  # the part of the card with the faces
STEP, STEP_LEAST = 66, 52  # from row to row


class Segments(Painted):
    """One of a few, side by side: a click or left and right pick. about: a word under it on the one picked."""

    changed = Signal(str)
    door_opened = Signal()

    def __init__(self, words: Iterable[str], value: str, accent: str, labels: Mapping[str, str] | None = None, *,
                 kind: str = WORDS, name: str = "", size: float = 9.6, high: int = 26,
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.words_ = picks.choices(words, value)
        self.value = value if value in self.words_ else self.words_[0]
        self.labels = dict(labels or {})
        self.accent, self.kind, self.name, self.size_, self.high = accent, kind, name, size, high
        self.tint = look.TEXT
        self.off: set[str] = set()  # shown, not to be picked
        self.listed: PickList | None = None
        self.means: Mapping[str, str] = {}  # what each is, for the list
        self.about: tuple[str, str, str] = ("", "", look.QUIET)  # the one picked, what it means, in which colour
        self.door = ""  # behind the words, one that picks nothing: a click or Space opens what it says
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.clicked.connect(self.pressed)
        self.tell()

    # --- what a Choice has ----------------------------------------------------------------------------------

    @property
    def words(self) -> list[str]:  # type: ignore[override]
        return self.words_

    def set_options(self, words: Iterable[str], value: str, labels: Mapping[str, str] | None = None) -> None:
        """Other words, their labels and the one picked, without a word of it (changed)."""
        self.words_ = picks.choices(words, value)
        self.labels = dict(labels or {})
        self.value = value if value in self.words_ else self.words_[0]
        self.tell()

    def pick(self, value: str) -> None:
        if value in self.words_ and value != self.value and value not in self.off:
            self.value = value
            self.tell()
            self.changed.emit(value)

    def step(self, by: int) -> None:
        there = [word for word in self.words_ if word not in self.off or word == self.value]
        self.pick(there[(there.index(self.value) + by) % len(there)])

    def shown(self, word: str) -> str:
        return self.labels.get(word, word)

    # --- the rest -------------------------------------------------------------------------------------------

    def say_about(self, word: str, means: str = "", ink: str = look.QUIET) -> None:
        if (word, means, ink) != self.about:
            self.about = word, means, ink
            self.tell()

    def tell(self) -> None:
        self.setAccessibleName(f"{self.name}: {self.shown(self.value)}" if self.name else self.shown(self.value))
        self.setAccessibleDescription(" ".join(part for part in self.about[:2] if part))
        self.updateGeometry()
        self.update()

    def sizeHint(self) -> QSize:
        return QSize(round(self.wide()), self.high + (20 if any(self.about[:2]) else 0))

    def minimumSizeHint(self) -> QSize:
        return QSize(60, self.sizeHint().height())

    def one_wide(self, word: str) -> float:
        return round(width(self.shown(word), self.size_, True)) + (18 if self.size_ < 9.5 else 24)

    def gap(self) -> int:
        return 5 if self.size_ < 9.5 else 6

    def wide(self) -> float:
        if self.kind == HEADS:
            return len(self.words_) * 148 - 6
        if self.kind == STEPS:
            return self.one_wide(self.words_[0]) + 14 + 22 * (len(self.words_) - 1) + 70
        there = [*self.words_, *([self.door] if self.door else [])]
        return sum(self.one_wide(word) for word in there) + self.gap() * (len(there) - 1)

    def in_row(self) -> list[str]:
        """The words with room in the row: all of them, or the first ones, the one picked among them, and 'more'."""
        if self.kind != WORDS or self.wide() <= self.width():
            return list(self.words_)
        room = self.width() - self.one_wide(self.value) - self.gap() - width("more", self.size_, True) - 34
        out: list[str] = []
        for word in self.words_:
            if word == self.value:
                out.append(word)
                continue
            room -= self.one_wide(word) + self.gap()
            if room < 0:
                break
            out.append(word)
        return out if self.value in out else [*out, self.value]

    def pressed(self, key: str) -> None:
        self.setFocus()
        what, _, value = key.partition("=")
        if key == MORE:
            self.open_list()
        elif key == DOOR:
            self.door_opened.emit()
        elif what == "step":
            self.pick(self.words_[0] if value == self.value else value)
        else:
            self.pick(value)

    def open_list(self) -> None:
        over = self.window()
        at = QRectF(self.spots.get(MORE) or QRectF(self.rect())).translated(QPointF(self.mapTo(over, QPoint(0, 0))))
        self.listed = PickList(over, at, [(w, self.shown(w), self.means.get(w, "")) for w in self.words_
                                          if w not in self.off], self.value, self.accent, back=self)
        self.listed.picked.connect(self.pick)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key = event.key()
        if self.door and key == Qt.Key.Key_Space:
            self.door_opened.emit()
        elif key == Qt.Key.Key_Left:
            self.step(-1)
        elif key in (Qt.Key.Key_Right, Qt.Key.Key_Space):
            self.step(1)
        elif key == Qt.Key.Key_Down and MORE in self.spots:
            self.open_list()
        else:
            super().keyPressEvent(event)

    def focusInEvent(self, event: QFocusEvent) -> None:
        super().focusInEvent(event)
        self.update()

    def focusOutEvent(self, event: QFocusEvent) -> None:
        super().focusOutEvent(event)
        self.update()

    def draw(self, p: QPainter) -> None:
        p.setOpacity(1.0 if self.isEnabled() else .45)
        y = self.high / 2
        if self.kind == HEADS:
            self.draw_heads(p, y)
        elif self.kind == STEPS:
            self.draw_steps(p, y)
        else:
            self.draw_words(p, y)
        word, means, ink = self.about
        x = 1.0
        if word:
            x += say(p, x, self.high + 11, word, look.TEXT, 8.8) + 7
        if means:
            say(p, x, self.high + 11, means, ink, 8.8, room=self.width() - x)

    def edge(self, p: QPainter, r: QRectF) -> None:
        """The one picked, edged in the accent while the keys are here."""
        if self.hasFocus():
            box(p, r, "", self.accent, 3, 1.0, 1.4)

    def draw_words(self, p: QPainter, y: float) -> None:
        x, there = 0.0, self.in_row()
        for word in there:
            r = QRectF(x, 0, self.one_wide(word), self.high)
            on = word == self.value
            ink = self.segment(p, f"at={word}", r, on)
            say(p, r.center().x(), y, self.shown(word), look.DIM if word in self.off and not on else ink, self.size_, on,
                centre=True, room=r.width() - 8)
            if on:
                self.edge(p, r)
            x = r.right() + self.gap()
        if len(there) < len(self.words_):
            r = QRectF(x, 0, width("more", self.size_, True) + 34, self.high)
            say(p, r.x() + 10, y, "more", self.segment(p, MORE, r, False), self.size_)
            chevron(p, r.right() - 12, y)
            x = r.right() + self.gap()
        if self.door:
            r = QRectF(x, 0, self.one_wide(self.door), self.high)
            say(p, r.center().x(), y, self.door, self.segment(p, DOOR, r, False), self.size_, centre=True)

    def draw_heads(self, p: QPainter, y: float) -> None:
        n = len(self.words_)
        wide = min(142.0, (self.width() - 6 * (n - 1)) / n)
        for i, cli in enumerate(self.words_):
            r, on = QRectF(i * (wide + 6), 0, wide, self.high), cli == self.value
            ink = self.segment(p, f"at={cli}", r, on)
            small_head(p, QPointF(r.x() + 17, y), 8, cli, self.tint if on else GREY_HEAD)
            say(p, r.x() + 32, y, self.shown(cli), ink, self.size_, on, room=r.width() - 38)
            if on:
                self.edge(p, r)

    def draw_steps(self, p: QPainter, y: float) -> None:
        first, steps = self.words_[0], self.words_[1:]
        r, on = QRectF(0, 0, self.one_wide(first), self.high), self.value == first
        say(p, r.center().x(), y, self.shown(first), self.segment(p, f"at={first}", r, on), self.size_, on, centre=True)
        if on:
            self.edge(p, r)
        if not steps:
            return
        x = r.right() + 14
        long = 22 * len(steps) - 3
        if len(steps) > 1:
            self.bars(p, "step", x, y, self.value, self.tint, values=steps, step=22, tall=20)
        else:
            self.spots[f"step={steps[0]}"] = QRectF(x, 0, 19, self.high)
            box(p, QRectF(x, y - 10, 19, 20), look.TRACK if on else self.tint, "", 1.5)
        if not on:
            self.edge(p, QRectF(x - 5, 0, long + 10, self.high))
            say(p, x + long + 14, y, self.shown(self.value), look.TEXT, self.size_, True)


class SessionCard(Painted):
    """The card: the faces on the left, the rows on the right. The rows are the window's own Segments, put here by name
    (put); those hidden take no room."""

    def __init__(self, accent: str) -> None:
        super().__init__()
        self.accent = accent
        self.cli = "claude"
        self.projects: list[str] = []
        self.first = ""  # the prompt's first line
        self.aside = ""  # said under the rows
        self.names: dict[str, str] = {}
        self.keys: dict[str, str] = {}  # a row's key, under its name
        self.rows: dict[str, Segments] = {}
        self.now: float | None = None
        self.turn, self.before, self.glad = 1.0, "", 0.0
        self.away = False
        self.moves: Moves | None = None  # the window's
        self.gaze: tuple[float, float] | None = None
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def put(self, name: str, called: str, row: Segments) -> None:
        self.names[name], self.rows[name] = called, row
        row.name = called
        row.setParent(self)
        row.tell()

    def show_rows(self, names: Iterable[str]) -> None:
        there = set(names)
        for name, row in self.rows.items():
            row.setVisible(name in there)
        self.arrange()

    def shown_rows(self) -> list[str]:
        return [name for name, row in self.rows.items() if not row.isHidden()]

    def show_what(self, cli: str, projects: list[str], first: str, aside: str = "") -> None:
        """Whom it makes: the CLI, the projects by name, the prompt's first line. aside: a word under the rows."""
        before = self.cli
        self.cli, self.projects, self.first, self.aside = cli, projects, first, aside
        if cli != before and self.moves is not None and self.isVisible():
            self.moves.run(self, TURNED, lambda u: turned(self, before, u))
        for row in self.rows.values():
            row.tint = self.tint()
            row.update()
        where = ", ".join(projects) or "no project yet"
        self.setAccessibleName(f"{where}: {first or 'a clean session'}")
        self.update()

    def tint(self) -> str:
        return hue(self.projects[0]) if self.projects else "#8d8d98"

    def tick(self, now: float) -> None:
        self.now = now
        self.update(0, 0, LEFT, self.height())

    def minimumSizeHint(self) -> QSize:
        return QSize(LEFT + 380, 20 + STEP_LEAST * 5)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self.arrange()

    def step_and_top(self) -> tuple[float, float]:
        """From row to row, and the first one's middle: where the five of Claude Code (six, with accounts to pick from)
        stand in the middle of it."""
        most = max(5, len(self.shown_rows()))
        step = min(float(STEP), (self.height() - 20) / most)
        return step, (self.height() - (step * (most - 1) + 52)) / 2 + 14

    def arrange(self) -> None:
        step, y = self.step_and_top()
        x = LEFT + 28 + 74
        for name in self.shown_rows():
            row = self.rows[name]
            row.setGeometry(x, round(y - row.high / 2), max(60, self.width() - 16 - x), row.high + 22)
            y += step
        there = [self.rows[name] for name in self.shown_rows()]
        for one, two in pairwise(there):
            QWidget.setTabOrder(one, two)
        self.update()

    def draw(self, p: QPainter) -> None:
        r, tint = QRectF(self.rect()), self.tint()
        stage(p, r, tint)
        self.draw_faces(p, r, tint)
        p.fillRect(QRectF(LEFT + 8, 16, 1, r.height() - 32), QColor(mixed(look.LINE, tint, .15)))
        step, y = self.step_and_top()
        for name in self.shown_rows():
            say(p, LEFT + 28, y, self.names[name], look.QUIET, 9.6)
            say(p, LEFT + 28, y + 25, self.keys.get(name, ""), look.DIM, 8.6)
            y += step
        if self.aside:
            for line in wrap(self.aside, 9.2, r.width() - 16 - LEFT - 28, 2):
                say(p, LEFT + 28, y - 4, line, look.QUIET, 9.2)
                y += 17

    def draw_faces(self, p: QPainter, r: QRectF, tint: str) -> None:
        names = self.projects
        shown = names[:3]
        middle, y = LEFT / 2 + 4, r.height() * .36
        big = 44.0 if len(names) <= 1 else 27.0
        for i, name in enumerate(shown or [""]):
            at = QPointF(middle + (i - (max(1, len(shown)) - 1) / 2) * 62, y)
            self.spots[f"face={name}"] = QRectF(at.x() - big, at.y() - big, 2 * big, 2 * big)
            if not self.away:
                face(p, at, big, self.before or self.cli, hue(name) if name else tint, name, self.now, wide=self.turn,
                     glad=self.glad, gaze=self.gaze, alpha=1.0 if name else .45,
                     own=facemarks.PLAIN)  # its own marks come with its id, once it runs
        y += big + 26
        if len(names) <= 1:
            say(p, middle, y, names[0] if names else "pick a project", tint if names else look.QUIET, 13, True,
                room=LEFT - 16, centre=True, cut=Qt.TextElideMode.ElideMiddle)
            y += 22
        else:
            for name in shown:
                say(p, middle, y, name, hue(name), 10.4, True, room=LEFT - 16, centre=True,
                    cut=Qt.TextElideMode.ElideMiddle)
                y += 18
            if len(names) > 3:
                say(p, middle, y, f"and {len(names) - 3} more", look.QUIET, 9.2, centre=True)
                y += 18
        for line in wrap(self.first or "a clean session", 9.4, LEFT - 30, 3):
            say(p, middle, y, line, look.TEXT if self.first else look.QUIET, 9.4, centre=True)
            y += 17
