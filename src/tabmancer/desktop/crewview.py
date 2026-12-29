"""What the New window (unifiednew.py) holds, as it is seen: the projects, the box for what is wanted with Bit on its
two buttons, and the team's stage with its cards. They lay themselves out and say what was clicked; what it means is the
window's."""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Iterable, Mapping

from PySide6.QtCore import QModelIndex, QPoint, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QFocusEvent,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QResizeEvent,
    QSyntaxHighlighter,
    QTextCharFormat,
    QTextDocument,
)
from PySide6.QtWidgets import (
    QLineEdit,
    QListWidgetItem,
    QPlainTextEdit,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QWidget,
)

from .. import clis, newforms, picks, teamforms, teamtints
from ..newforms import Project
from . import house, look, signs
from .crewcards import HIGH, LARGE, Crew
from .crewmoves import Moves
from .crewparts import (
    CUT,
    GREY_HEAD,
    Painted,
    PickList,
    box,
    grown,
    hue,
    say,
    small_head,
    stage,
    tick,
    width,
    wrap,
)
from .crewsession import Segments
from .newsession import FilterLine, FolderList
from .paint import mixed

PAD = 12
TICK_ROOM = 30  # from a row's left edge: a click here ticks, further on it picks
TIGHT = 830  # a stage narrower than this says fewer keys
TOP, UNDER = 81, 45  # the stage over its cards (the name, the line-ups) and under them (how they run)


# --- Small things ------------------------------------------------------------------------------------------


class Told(Painted):
    """What is said, each thing on two lines at the most: its start in colour, the rest after it. All of it is in its
    tip. Mostly one thing; more stand under each other (tell_all)."""

    LINE = 18

    def __init__(self, size: float = 9.4, most: int = 2, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.size_, self.most = size, most
        self.things: list[tuple[str, str, str, str]] = []  # head, its ink, the rest, its ink

    @staticmethod
    def words(thing: tuple[str, str, str, str]) -> str:
        return " ".join(part for part in (thing[0], thing[2]) if part)

    def text(self) -> str:
        return "\n".join(self.words(thing) for thing in self.things)

    def tell(self, head: str = "", ink: str = look.TEXT, rest: str = "", rest_ink: str = look.QUIET) -> None:
        self.tell_all([(head, ink, rest, rest_ink)])

    def tell_all(self, things: Iterable[tuple[str, str, str, str]]) -> None:
        self.things = [(head, ink, " ".join(rest.split()), rest_ink) for head, ink, rest, rest_ink in things if head or rest]
        self.setToolTip(self.text())
        self.setAccessibleName(self.text())
        self.update()

    def broken(self, thing: tuple[str, str, str, str], room: float) -> list[str]:
        """One thing's lines; the first begins with the head, which is bold, so a little wider."""
        spare = width(thing[0], self.size_, True) - width(thing[0], self.size_)
        return wrap(self.words(thing), self.size_, room - spare - 2, self.most)

    def high(self, room: float) -> int:
        return self.LINE * sum(len(self.broken(thing, room)) for thing in self.things)

    def draw(self, p: QPainter) -> None:
        y = self.LINE / 2
        for thing in self.things:
            for i, line in enumerate(self.broken(thing, self.width())):
                head = thing[0] if not i and line.startswith(thing[0]) else ""
                x = say(p, 0, y, head, thing[1], self.size_, True) if head else 0
                say(p, x, y, line[len(head):], thing[3], self.size_)
                y += self.LINE


class Check(Painted):
    """A box to tick, its words and its key. Space, or a click, says so (asked); the window ticks it (put)."""

    asked = Signal()

    def __init__(self, words: str, key: str, about: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.words_, self.key, self.on, self.brief = words, key, False, False
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setToolTip("  ".join(part for part in (about, key) if part))
        self.clicked.connect(lambda _key: self.asked.emit())
        self.put(False)

    def put(self, on: bool, enabled: bool = True) -> None:
        self.on = on
        self.setEnabled(enabled)
        self.setAccessibleName(f"{self.words_}: {'on' if on else 'off'}, {self.key}")
        self.update()

    def wide(self) -> int:
        return round(23 + width(self.words_, 9.2) + (0 if self.brief else 7 + width(self.key, 8.6)) + 4)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Space:
            self.asked.emit()
        else:
            super().keyPressEvent(event)

    def focusInEvent(self, event: QFocusEvent) -> None:
        super().focusInEvent(event)
        self.update()

    def focusOutEvent(self, event: QFocusEvent) -> None:
        super().focusOutEvent(event)
        self.update()

    def draw(self, p: QPainter) -> None:
        r = QRectF(self.rect())
        self.spots["box"] = r
        p.setOpacity(1.0 if self.isEnabled() else .45)
        y = r.center().y()
        tick(p, QPointF(9, y), self.on, "#e8e6e3")
        if self.hasFocus():
            box(p, QRectF(0, y - 9, 18, 18), "", look.accent(), 4)
        x = 23 + say(p, 23, y, self.words_, look.TEXT if self.on or self.hot else look.QUIET, 9.2)
        if not self.brief:
            say(p, x + 7, y, self.key, look.DIM, 8.6)


class Word(Painted):
    """A quiet button: a word and its key."""

    def __init__(self, words: str, key: str, about: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.key = key
        self.setToolTip(about)
        self.setText(words)

    def text(self) -> str:
        return self.words_

    def setText(self, words: str) -> None:
        self.words_ = words
        self.setAccessibleName(f"{words}, {self.key}")
        self.update()

    def wide(self) -> int:
        return round(width(self.words_, 9) + width(self.key, 8.6)) + 25

    def draw(self, p: QPainter) -> None:
        r = QRectF(self.rect())
        self.spots["do"] = r
        if self.hot:
            box(p, r, look.LIFTED, "", 3)
        x = 9 + say(p, 9, r.center().y(), self.words_, look.TEXT, 9, room=r.width() - 23 - width(self.key, 8.6))
        say(p, x + 7, r.center().y(), self.key, look.DIM, 8.6)


class Dropdown(Painted):
    """One of a few behind a field: left and right step, Enter or a click lists them with what each means."""

    changed = Signal(str)

    def __init__(self, name: str, words: Iterable[str], value: str, accent: str, labels: Mapping[str, str],
                 means: Callable[[str], str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.name, self.accent, self.labels, self.means = name, accent, dict(labels), means
        self.words_ = picks.choices(words, value)
        self.value = value if value in self.words_ else self.words_[0]
        self.listed: PickList | None = None
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.clicked.connect(lambda _key: self.open_list())
        self.tell()

    def tell(self) -> None:
        self.setAccessibleName(f"{self.name}: {self.labels.get(self.value, self.value)}")
        self.setToolTip(self.means(self.value))
        self.update()

    def pick(self, value: str) -> None:
        if value not in self.words_:
            self.words_ = picks.choices(self.words_, value)
        if value != self.value:
            self.value = value
            self.tell()
            self.changed.emit(value)

    def open_list(self) -> None:
        self.setFocus()
        over = self.window()
        self.listed = PickList(over, QRectF(self.rect()).translated(QPointF(self.mapTo(over, QPoint(0, 0)))),
                               [(word, self.labels.get(word, word), self.means(word)) for word in self.words_],
                               self.value, self.accent, back=self)
        self.listed.picked.connect(self.pick)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        by = {Qt.Key.Key_Left: -1, Qt.Key.Key_Right: 1}.get(Qt.Key(event.key()), 0)
        if by:
            self.pick(self.words_[(self.words_.index(self.value) + by) % len(self.words_)])
        elif event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space, Qt.Key.Key_Down):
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
        r = QRectF(self.rect())
        self.field(p, "open", r, self.name, self.labels.get(self.value, self.value))
        if self.hasFocus():
            box(p, r, "", self.accent, 3, 1, 1.4)


class TintPick(Painted):
    """The new team's colour, on a face of it: a click, Enter, Space or ↓ lists the others (`asked`)."""

    asked = Signal()

    def __init__(self, cli: Callable[[], str], tint: str, accent: str) -> None:
        super().__init__()
        self.cli, self.accent = cli, accent
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.clicked.connect(lambda _key: self.open_list())
        self.show_tint(tint)

    def show_tint(self, tint: str) -> None:
        self.tint = tint
        name = next((name for name, one in teamtints.COLOURS.items() if one == tint), "")
        self.setToolTip(f"The team's colour: {name}")
        self.setAccessibleName(self.toolTip())
        self.update()

    def open_list(self) -> None:
        self.setFocus()
        self.asked.emit()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space, Qt.Key.Key_Down):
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
        r = QRectF(self.rect())
        self.spots["tint"] = r
        box(p, r, look.LIFTED if self.hot else look.GROUND, self.accent if self.hasFocus() else look.LINE, 3)
        small_head(p, QPointF(17, r.center().y()), 9, self.cli(), self.tint)
        signs.draw(p, "▾", r.right() - 11, r.center().y(), 11, look.TEXT if self.hot else look.QUIET)


class ModeSwitch(Painted):
    """Session or Team, the one picked in the accent."""

    changed = Signal(str)
    WIDE, TALL = 168, 35

    def __init__(self, words: Iterable[tuple[str, str]], value: str, accent: str) -> None:
        super().__init__()
        self.words_, self.value, self.accent = list(words), value, accent
        self.slid = float([key for key, _ in self.words_].index(value))  # where the lifted part stands: 0 to 1
        self.moves: Moves | None = None
        self.setFixedSize(self.WIDE + 66, self.TALL)
        self.clicked.connect(self.pick)
        self.setAccessibleName(dict(self.words_)[value])
        self.setAccessibleDescription("Ctrl+M changes it")

    def pick(self, value: str) -> None:
        if value != self.value and value in dict(self.words_):
            self.value = value
            self.setAccessibleName(dict(self.words_)[value])
            self.slide(float([key for key, _ in self.words_].index(value)))
            self.changed.emit(value)

    def slide(self, there: float) -> None:
        here = self.slid

        def step(u: float) -> None:
            self.slid = here + (there - here) * grown(u)
            self.update()

        if self.moves is None:
            step(1.0)
        else:
            self.moves.run("mode", .16, step)

    def draw(self, p: QPainter) -> None:
        r = QRectF(0, 0, self.WIDE, self.TALL)
        box(p, r, look.CARD, look.LINE)
        half = (r.width() - 6) / 2
        box(p, QRectF(3 + half * self.slid, 3, half, r.height() - 6), look.LIFTED, self.accent, 3)
        for i, (key, words) in enumerate(self.words_):
            b = QRectF(3 + half * i, 3, half, r.height() - 6)
            self.spots[key] = b
            say(p, b.center().x(), b.center().y(), words, look.TEXT if key in (self.value, self.hot) else look.QUIET, 9.8,
                True, centre=True)
        say(p, r.right() + 12, r.center().y(), "Ctrl+M", look.DIM, 8.6)


class WideAct(house.Act):
    """The frame's button as wide as it is given, its words in the middle."""

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r, on = QRectF(self.rect()), self.isEnabled()
        box(p, r, look.CARD if not on else look.LIFTED if self.underMouse() else look.RAISED, look.LINE, 3)
        a, b = width(self.text(), 9.6, True), width(self.key, 8.6)
        x, y = r.center().x() - (a + 8 + b) / 2, r.center().y() + self.isDown()
        say(p, x, y, self.text(), look.TEXT if on else look.DIM, 9.6, True)
        say(p, x + a + 8, y, self.key, look.QUIET if on else look.DIM, 8.6)
        p.end()


# --- The projects -----------------------------------------------------------------------------------------


class Projects(FolderList):
    """The projects' rows: a click on a row's tick ticks it (tick_at), in Team one anywhere on the row does."""

    tick_at = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.one = False  # one of them only: Team's
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setMouseTracking(True)
        self.viewport().setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setAccessibleName("Projects")

    def on_tick(self, event: QMouseEvent) -> str:
        item = self.itemAt(event.position().toPoint())
        key = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
        return key if key and (self.one or event.position().x() < TICK_ROOM) else ""

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        super().mouseReleaseEvent(event)
        key = self.on_tick(event) if event.button() == Qt.MouseButton.LeftButton else ""
        if key:
            self.tick_at.emit(key)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        if not self.on_tick(event):  # there each click counts already
            super().mouseDoubleClickEvent(event)


class ProjectRow(QStyledItemDelegate):
    """A project's row: its tick, its name in its own colour once it is one that opens, the CLIs it was worked with,
    its sessions and when it was last worked in."""

    HIGH = 30

    def __init__(self, card: ProjectsCard) -> None:
        super().__init__(card)
        self.card = card

    def sizeHint(self, _option: QStyleOptionViewItem, index: QModelIndex) -> QSize:
        return QSize(100, self.HIGH if index.data(Qt.ItemDataRole.UserRole) else 60)

    def paint(self, p: QPainter, option: QStyleOptionViewItem, index: QModelIndex) -> None:
        r = QRectF(option.rect).adjusted(0, 0, 0, -1)
        key = index.data(Qt.ItemDataRole.UserRole)
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        project = self.card.rows.get(key)
        if project is None:
            for i, line in enumerate(wrap(index.data() or "", 9.2, r.width() - 16, 3)):
                say(p, r.x() + 8, r.y() + 12 + 17 * i, line, look.QUIET, 9.2)
            p.restore()
            return
        at = bool(option.state & QStyle.StateFlag.State_Selected)
        hot = bool(option.state & QStyle.StateFlag.State_MouseOver)
        ticked, on = key in self.card.ticked, key in self.card.opens
        if at or on or hot:
            box(p, r, look.RAISED if at or on else look.HOVER, "", 3)
        if at:
            p.fillRect(QRectF(r.x(), r.y() + 4, 2.5, r.height() - 8), QColor(self.card.accent))
        name, y = self.card.name_of(project), r.center().y()
        tint, ink = hue(name), look.TEXT if on else look.QUIET
        tick(p, QPointF(r.x() + 17, y), ticked, tint, one=self.card.list.one)
        used = [cli for cli in clis.CLIS if cli in project.used]
        heads = r.right() - 98 - 15 * (len(used) - 1)
        say(p, r.x() + 32, y, name, tint if on else look.TEXT, 9.8, on, room=heads - 12 - r.x() - 32, cut=CUT.ElideMiddle)
        for i, cli in enumerate(used):
            small_head(p, QPointF(heads + 15 * i, y), 6, cli, tint if on else GREY_HEAD, 1 if on else .75)
        say(p, r.right() - 48, y, str(project.sessions or "none"), ink, 9.2, right=True)
        say(p, r.right() - 6, y, self.card.when(project), ink, 9.2, right=True)
        p.restore()


class ProjectsCard(Painted):
    """The filter, the projects under their columns' names, and the folder of the one picked."""

    def __init__(self, accent: str) -> None:
        super().__init__()
        self.accent = accent
        self.title, self.count, self.many = "Projects", "", ""
        self.path = self.enter = ""
        self.rows: dict[str, Project] = {}
        self.ticked: set[str] = set()
        self.opens: set[str] = set()  # the ones that open, ticked or not
        self.filter = FilterLine()
        self.filter.setParent(self)
        self.filter.setPlaceholderText(newforms.FILTER_PLACEHOLDER)
        self.filter.setAccessibleName("Find a project")
        self.filter.setFont(look.ui_font(9.6))
        self.list = Projects()
        self.list.setParent(self)
        self.list.setItemDelegate(ProjectRow(self))
        self.list.setStyleSheet("QListWidget { background:transparent; border:none; outline:none; }" + house.scroll_qss())

    def name_of(self, project: Project) -> str:
        return project.name or project.cwd

    def when(self, project: Project) -> str:
        """When it was last worked in, under a column that says so already."""
        return newforms.ago(project.last).removesuffix(" ago").removeprefix("just ") if project.last else ""

    def fill(self, rows: dict[str, Project], none: str) -> None:
        self.rows = rows
        self.list.clear()
        for key, project in rows.items():
            item = QListWidgetItem(self.words_of(project))
            item.setData(Qt.ItemDataRole.UserRole, key)
            item.setToolTip(newforms.home_as_tilde(project.cwd))
            self.list.addItem(item)
        if not rows:
            item = QListWidgetItem(none)
            item.setFlags(Qt.ItemFlag.NoItemFlags)
            self.list.addItem(item)

    def words_of(self, project: Project) -> str:
        """A row for a screen reader."""
        used = " and ".join(clis.label(cli) for cli in clis.CLIS if cli in project.used)
        count = f"{project.sessions} session{'s' * (project.sessions != 1)}" if project.sessions else "no sessions"
        last = f"last {newforms.ago(project.last)}" if project.last else ""
        return ", ".join(part for part in (self.name_of(project), count, last, used) if part)

    def mark(self, ticked: set[str], opens: set[str]) -> None:
        self.ticked, self.opens = set(ticked), set(opens)
        self.many = f"{len(ticked)} ticked" if ticked and not self.list.one else ""
        self.list.viewport().update()
        self.update()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self.filter.setGeometry(PAD, 36, self.width() - 2 * PAD, 30)
        self.list.setGeometry(5, 92, self.width() - 10, max(60, self.height() - 92 - 48))

    def draw(self, p: QPainter) -> None:
        r = QRectF(self.rect())
        box(p, r, look.CARD, look.LINE)
        x = PAD + say(p, PAD, 19, self.title, look.TEXT, 10, True)
        say(p, x + 8, 19.5, self.count, look.QUIET, 9)
        say(p, r.right() - PAD, 19.5, self.many, look.QUIET, 9, right=True)
        side = 6 if self.list.verticalScrollBar().isVisible() else 0
        say(p, r.right() - 11 - side, 80, "last", look.DIM, 8.4, right=True)
        say(p, r.right() - 53 - side, 80, "sessions", look.DIM, 8.4, right=True)
        p.fillRect(QRectF(PAD, r.bottom() - 44, r.width() - 2 * PAD, 1), QColor(look.LINE))
        say(p, PAD, r.bottom() - 31, self.path, look.QUIET, 8.6, mono=True, room=r.width() - 2 * PAD, cut=CUT.ElideMiddle)
        say(p, PAD, r.bottom() - 14, self.enter, look.DIM, 8.6, room=r.width() - 2 * PAD)


# --- What is wanted ---------------------------------------------------------------------------------------


class GoalCard(Painted):
    """The box for the prompt or the goal; at its right Bit, on the two buttons that read it; under it, what they
    found (told), and under a plan the two ways on from it: the other one it could be, and back."""

    WAYS = 24
    SIDE = 168  # Bit's and the buttons' room
    TWO = 2 * Told.LINE + 9  # the strip with two lines told

    def __init__(self, prompt: QPlainTextEdit, improve: house.Act, route: house.Act) -> None:
        super().__init__()
        self.title = "Prompt"
        self.aside: tuple[str, str] = ("", look.QUIET)
        self.prompt, self.improve, self.route = prompt, improve, route
        self.told = Told(parent=self)
        self.other = Word("", "Ctrl+J", "The other way it could be done; the first one stays a click away")
        self.undo = Word("Undo Route", "Ctrl+Shift+R", "Session or Team, the CLI, the model and the members as they were before "
                                                       "the plan; what you wrote in the box stays")
        self.bit = house.Bit("idle")
        for part in (self.other, self.undo):
            part.setParent(self)
            part.hide()
        for part in (prompt, improve, route, self.bit):
            part.setParent(self)

    def strip(self, wide: int) -> int:
        """How high what is told under the box stands, at this width."""
        high = self.told.high(wide - 2 * PAD - 2)
        return high + 9 + (self.WAYS if self.on_from() else 0) if high else 0

    def on_from(self) -> list[Word]:
        """What stands under the plan."""
        return [part for part in (self.other, self.undo) if not part.isHidden()]

    def offer(self, other: str, undo: bool) -> None:
        """other: the other way, '' for none."""
        if other != self.other.text():
            self.other.setText(other)
        self.other.setVisible(bool(other))
        self.undo.setVisible(undo)

    def asks(self, wide: int) -> tuple[int, int]:
        """The least it needs, and what it takes where there is room."""
        strip = self.strip(wide)
        return 114 + strip, 190 + strip

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self.arrange()

    def arrange(self) -> None:
        w, h, strip = self.width(), self.height(), self.strip(self.width())
        foot = h - PAD - strip
        self.prompt.setGeometry(PAD, 36, w - 2 * PAD - self.SIDE, foot - 36)
        x, wide = w - PAD - self.SIDE + 12, self.SIDE - 12
        self.route.setGeometry(x, foot - 28, wide, 28)
        self.improve.setGeometry(x, foot - 61, wide, 28)
        above = foot - 61
        size = 1.35 if above > 90 else 1.0 if above > 62 else .8
        if self.bit.SIZE != size:
            self.bit.SIZE = size
            self.bit.setFixedSize(round(74 * size), round(56 * size))
        self.bit.move(x + (wide - self.bit.width()) // 2, above - self.bit.height() + 2)
        ways = self.on_from() if strip else []
        self.told.setGeometry(PAD + 1, foot + 9, w - 2 * PAD - 2, max(0, strip - 9 - (self.WAYS if ways else 0)))
        x, room = PAD - 8, w - 2 * PAD + 16
        for part in reversed(ways):  # the last one whole, the other way cut where there is no room
            room -= (wide := min(part.wide(), room))
            part.resize(wide, self.WAYS - 2)
        for part in ways:
            part.move(x, h - PAD - self.WAYS + 4)
            x += part.width()
        self.told.setVisible(bool(strip))
        self.update()

    def draw(self, p: QPainter) -> None:
        box(p, QRectF(self.rect()), look.CARD, look.LINE)
        x = PAD + say(p, PAD, 19, self.title, look.TEXT, 10, True) + 10
        words, ink = self.aside
        say(p, x, 19.5, words, ink, 9, room=self.width() - PAD - self.SIDE - x)


# --- The team ---------------------------------------------------------------------------------------------


class LineupInk(QSyntaxHighlighter):
    """A line-up as text: the names in the team's colour, the tags quiet."""

    NAME, TAGS = re.compile(r"^\s*[^:@\[]+:"), re.compile(r"\[[^\]]*\]|(?<!\S)@\S+")

    def __init__(self, document: QTextDocument, tint: str) -> None:
        super().__init__(document)
        self.on = True
        self.name, self.tag = QTextCharFormat(), QTextCharFormat()
        self.name.setForeground(QColor(tint))
        self.name.setFontWeight(look.font(9, True).weight())
        self.tag.setForeground(QColor(look.QUIET))

    def highlightBlock(self, text: str) -> None:
        if not self.on:  # a message to a team at work
            return
        found = self.NAME.match(text)
        if found:
            self.setFormat(0, found.end(), self.name)
        for tag in self.TAGS.finditer(text):
            self.setFormat(tag.start(), tag.end() - tag.start(), self.tag)


class TeamStage(Painted):
    """The team: its name, the line-ups to pick from, its cards or their text, and how they run. toward: what stands
    in the name's and the line-ups' place while a team at work is added to, or told."""

    def __init__(self, name: QLineEdit, members: QPlainTextEdit, crew: Crew, accent: str, tint: str) -> None:
        super().__init__()
        self.tint, self.accent = tint, accent
        self.about: tuple[str, str] = ("", look.QUIET)  # beside the name
        self.toward = ""  # the name's place, while it is no new team
        self.as_text = False
        self.name, self.members, self.crew = name, members, crew
        self.colour = TintPick(lambda: crew.cards[0].member.cli if crew.cards else "claude", tint, accent)
        self.presets = Segments([""], "", accent, name="Line-up", size=9, high=24)
        self.presets.means = {}
        self.keep = Word("Keep it", "Ctrl+L", "Keeps these members as a line-up of your own; on a kept one, twice "
                                              "forgets it")
        self.text_btn = Word("As text", "Ctrl+P", "The line-up as text, a member a line, and back to cards")
        self.instead = Word("A new team instead", "Ctrl+N")
        self.how = Told()
        self.runs = Segments(["tabs", "background"], "tabs", accent,
                             {"tabs": "Each in a tab", "background": "In the background"}, name="How they run", size=9)
        self.runs.setToolTip("In the background: the members run without a tab, the lead has one. Ctrl+B")
        self.worktrees = Check("Own worktrees", "Ctrl+O", "Each member works in a git worktree of its own, on a branch "
                                                          "of its own: half-done changes never mix")
        self.quiet = Check("Quiet workers", "Ctrl+K", "The workers report to the lead and keep their own chat to one "
                                                      "short line, unless you write to them")
        self.cap = Dropdown("Context", teamforms.CAPS, picks.default_cap(), accent, newforms.CAP_SHORT, picks.cap_words)
        for part in (name, self.colour, members, crew, self.presets, self.keep, self.text_btn, self.instead, self.how, self.runs,
                     self.worktrees, self.quiet, self.cap):
            part.setParent(self)
        self.ink = LineupInk(members.document(), tint)
        self.dye(tint)
        name.setFont(look.ui_font(12, bold=True))

    def dye(self, tint: str) -> None:
        """The team's colour, all through."""
        if tint != self.tint:
            self.tint = self.crew.tint = tint
            self.colour.show_tint(tint)
            self.ink.name.setForeground(QColor(tint))
            self.ink.rehighlight()
        name, accent = self.name, self.accent
        name.setStyleSheet(f"QLineEdit {{ color:{tint}; background:{look.GROUND}; border:1px solid {look.LINE};"
                           f" border-radius:{look.RADIUS_SMALL}px; padding:0 9px;"
                           f" placeholder-text-color:{look.DIM}; }}"
                           f"QLineEdit:focus {{ border-color:{accent}; }}")
        for part in (self, *self.crew.findChildren(QWidget)):
            part.update()

    def asks(self) -> int:
        """How high it would stand with its cards at their best."""
        n = len(self.crew.cards)
        cards = HIGH if n <= LARGE or self.as_text else math.ceil((n + (n % 4 != 0)) / 4) * 104 - 8
        return TOP + self.under() + cards

    def under(self) -> int:
        return PAD if self.toward else UNDER  # a team at work runs as it does

    def show_as(self, text: bool) -> None:
        """The cards, or their text."""
        self.as_text = text
        self.crew.setVisible(not text)
        self.members.setVisible(text)
        self.text_btn.setText("As cards" if text else "As text")

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self.arrange()

    def arrange(self) -> None:
        w, h = self.width(), self.height()
        right, new = w - PAD, not self.toward
        self.name.setGeometry(PAD, 9, 268, 32)
        self.colour.setGeometry(PAD + 274, 9, 48, 32)
        for part in (self.name, self.colour):
            part.setVisible(new)
        for part in (self.presets, self.keep, self.text_btn):
            part.setVisible(new)
        for part in (self.how, self.instead):
            part.setVisible(not new)
        if new:
            x = right + 9
            for part in (self.text_btn, self.keep):
                x -= part.wide() + 2
                part.setGeometry(x, 49, part.wide(), 24)
            room = x - 10 - PAD
            self.presets.setGeometry(PAD, 49, min(room, round(self.presets.wide())), 24)
        else:
            self.instead.setGeometry(right + 9 - self.instead.wide(), 11, self.instead.wide(), 24)
            self.how.setGeometry(PAD, 41, w - 2 * PAD, 38)
        foot = h - self.under()
        for part in (self.crew, self.members):
            part.setGeometry(PAD, TOP, w - 2 * PAD, max(40, foot - TOP - 2))
        y, x, tight = foot + 23, PAD, w < TIGHT
        for part in (self.runs, self.worktrees, self.quiet, self.cap):
            part.setVisible(new)
        self.runs.setGeometry(x, y - 13, round(self.runs.wide()), 26)
        x += round(self.runs.wide()) + 16 + (0 if tight else 46)
        for part in (self.worktrees, self.quiet):
            part.brief = tight
            part.setGeometry(x, y - 12, part.wide(), 24)
            x += part.wide() + (10 if tight else 14)
        self.cap.setGeometry(right - 132, y - 13, 132, 26)
        self.update()

    def draw(self, p: QPainter) -> None:
        r = QRectF(self.rect())
        stage(p, r, self.tint)
        x = float(self.colour.geometry().right() + 13)
        if self.toward:
            x = PAD + say(p, PAD, 23, self.toward, self.tint, 12, True) + 14
        words, ink = self.about
        room = (self.instead.x() if self.toward else r.right() - PAD) - x
        lines = wrap(words, 9.2, room, 2)
        for i, line in enumerate(lines):
            say(p, x, 25 + (i - (len(lines) - 1) / 2) * 16, line, ink, 9.2)
        if not self.toward:
            x = self.presets.geometry().right() + 10
            if x + width("Ctrl+T", 8.6) < self.keep.x():
                say(p, x, 61, "Ctrl+T", look.DIM, 8.6)
            foot = r.bottom() - UNDER
            p.fillRect(QRectF(PAD, foot, r.width() - 2 * PAD, 1), QColor(mixed(look.LINE, self.tint, .15)))
            if r.width() >= TIGHT:
                say(p, self.runs.geometry().right() + 9, foot + 23, "Ctrl+B", look.DIM, 8.6)
