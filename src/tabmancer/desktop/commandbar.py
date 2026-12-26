"""The command palette over a desktop window (Ctrl+K): type a few words, Enter runs the command.

commands.find ranks what the window offers: every key of keys.py, named as its menus name it, and jumps
to a team, a session or a team's member. Enter on a key runs the window's own menu action (the one its
menu and its shortcut hold), so the palette does what the menu does; on a jump the window goes there. A
greyed command says why under the list and does nothing. Esc, or a click elsewhere, closes it. The
window hears what was picked through the chosen signal: the bar keeps no hold on its window.

With nothing typed the sessions that want the user stand first, then what was run last, then every key. With words
typed what they find stands in groups, the group of the best one first, and the letters typed are bright. A jump
shows whom it goes to as the window tells it (Who): faces, a state.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass

from PySide6.QtCore import QPoint, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QHBoxLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QStyle,
    QStyledItemDelegate,
    QVBoxLayout,
    QWidget,
)

from .. import commands, search
from ..sessions import Session
from . import look
from .house import Face, Veil, box, head, say, scroll_qss
from .widgets import text_label

KEY = "Ctrl+K"
WIDTH = 720
ROWS = 12  # rows a page
ROW, TITLE = 34, 26  # how high a row and a group's title are
HIGH = 460  # the list at most, before it scrolls
HINT = "↑ ↓ pick · Enter · Esc closes"
NOTHING = "Nothing by that name."
COMMAND = Qt.ItemDataRole.UserRole  # where a row keeps its commands.Command
WANTS, USED, ALL = "Wants you", "Last used", "Everything"
GROUPS = {"view": "Views", "team": "Teams", "project": "Projects", "session": "Sessions", "member": "Members",
          "key": "Commands"}
MOST_WANTS, MOST_USED = 4, 3
SOFT = "#c3c4cc"  # the letters of a name that were not typed


@dataclass(frozen=True)
class Who:
    """Whom a jump goes to: its faces, what stands beside its name, its state in its colour, and what Enter does."""

    faces: tuple[Face, ...] = ()
    beside: str = ""
    state: str = ""
    ink: str = look.QUIET
    goes: str = ""


def nobody(command: commands.Command) -> Who:
    return Who(beside="" if command.kind == "key" else command.group)


def parts_typed(words: str, typed: str) -> list[tuple[str, bool]]:
    """The words in parts, whether each was typed: as one, else each word typed where a word of theirs begins with it."""
    folded, needle = search.fold(words), search.fold(typed.strip())
    if not needle or len(folded) != len(words):  # a letter folded into two: nothing to point at
        return [(words, False)]
    marked = [False] * len(words)
    at = folded.find(needle)
    if at >= 0:
        marked[at:at + len(needle)] = [True] * len(needle)
    else:
        for part in needle.split():
            starts = (i for i in range(len(folded)) if folded.startswith(part, i) and (i == 0 or folded[i - 1] == " "))
            for start in starts:
                marked[start:start + len(part)] = [True] * len(part)
                break
    out: list[tuple[str, bool]] = []
    for letter, on in zip(words, marked, strict=True):
        if out and out[-1][1] == on:
            out[-1] = (out[-1][0] + letter, on)
        else:
            out.append((letter, on))
    return out


class Line(QLineEdit):
    """The words typed. The keys that move through the list, run a command or close it are told, not typed."""

    stepped = Signal(int)
    chosen = Signal()
    closed = Signal()

    def keyPressEvent(self, event) -> None:
        steps = {Qt.Key.Key_Down: 1, Qt.Key.Key_Up: -1, Qt.Key.Key_PageDown: ROWS, Qt.Key.Key_PageUp: -ROWS}
        key = event.key()
        if key in steps:
            self.stepped.emit(steps[key])
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.chosen.emit()
        elif key == Qt.Key.Key_Escape:
            self.closed.emit()
        else:
            super().keyPressEvent(event)

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(look.QUIET), 1.6))
        middle = self.height() / 2
        p.drawEllipse(QPointF(17, middle - 1), 5, 5)  # a glass: here one looks for something
        p.drawLine(QPointF(21, middle + 3), QPointF(25, middle + 7))
        p.end()


class Row(QStyledItemDelegate):
    """A command's row: whom it goes to, its words with the typed letters bright (greyed when the window does not do it),
    and on the right its key in a key cap, or the state of the one a jump goes to. A group's title is a row too."""

    def __init__(self, bar: CommandBar) -> None:
        super().__init__(bar.rows)
        self.bar = bar

    def sizeHint(self, option, index) -> QSize:
        return QSize(option.rect.width(), ROW if index.data(COMMAND) is not None else TITLE)

    def paint(self, p: QPainter, option, index) -> None:
        at, command = QRectF(option.rect), index.data(COMMAND)
        middle = at.center().y()
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if command is None:
            say(p, at.left() + 14, middle + 2, index.data(), look.DIM, 8.8, True)
            p.restore()
            return
        if option.state & QStyle.StateFlag.State_Selected:
            box(p, at, look.RAISED, "", look.RADIUS_SMALL)
            p.fillRect(QRectF(at.left(), at.top() + 6, 2.5, at.height() - 12), QColor(self.bar.accent))
        elif option.state & QStyle.StateFlag.State_MouseOver:
            box(p, at, look.CARD, "", look.RADIUS_SMALL)
        who, x, right = self.bar.who(command), at.left() + 16, at.right() - 14
        if len(who.faces) == 1:
            head(p, QPointF(x + 10, middle), 10, who.faces[0])
            x += 32
        if command.kind == "key":
            wide = QFontMetricsF(look.font(8.6, True)).horizontalAdvance(command.key) + 14
            box(p, QRectF(right - wide, middle - 10, wide, 20), look.LIFTED, "", look.RADIUS_SMALL)
            say(p, right - wide + 7, middle, command.key, look.TEXT if command.enabled else look.DIM, 8.6, True, mono=True)
            right -= wide + 12
        elif who.state:
            right -= say(p, right, middle, who.state, who.ink, 9.4, True, right=True) + 16
        heads = 22 * len(who.faces) if len(who.faces) > 1 else 0
        x += self.words(p, x, middle, command, right - x - heads) + 14
        for face in who.faces if heads else ():
            head(p, QPointF(x + 9, middle), 9, face)
            x += 22
        if who.beside and right - x > 40:
            say(p, x + (6 if heads else 0), middle, who.beside, look.QUIET, 9.2, room=right - x - 6)
        p.restore()

    def words(self, p: QPainter, x: float, middle: float, command: commands.Command, room: float) -> float:
        typed, bold = self.bar.line.text(), command.kind != "key"
        ink = look.DIM if not command.enabled else SOFT if typed.strip() else look.TEXT
        start = x
        for part, on in parts_typed(command.words, typed):
            left = room - (x - start)
            if left < 8:
                break
            x += say(p, x, middle, part, look.TEXT if on and command.enabled else ink, 10, bold or on, room=left)
        return x - start


class CommandBar(QFrame):
    """The palette: a line to type in over the commands it finds, and what the picked one does (or why
    it is greyed) under them."""

    chosen = Signal(object)  # the commands.Command run: an enabled one

    def __init__(self, owner: QWidget, accent: str, placeholder: str = "a command, a session or a team…") -> None:
        super().__init__(owner, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint)
        self.setObjectName("commandbar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.accent, self.veil = accent, None
        self.entries: list[commands.Command] = []
        self.sessions: dict[str, Session] = {}
        self.wants: list[commands.Command] = []
        self.used: list[tuple[str, str, str]] = []  # what was run, the last one first: kind, key, target
        self.shown: list[commands.Command] = []  # the rows, without the groups' titles
        self.who: Callable[[commands.Command], Who] = nobody
        inside = QVBoxLayout(self)
        inside.setContentsMargins(14, 14, 14, 10)
        inside.setSpacing(8)
        self.line = Line()
        self.line.setObjectName("commandline")
        self.line.setFont(look.ui_font(11))
        self.line.setFixedHeight(38)
        self.line.setTextMargins(24, 0, 0, 0)
        self.line.setPlaceholderText(placeholder)
        self.rows = QListWidget()
        self.rows.setObjectName("commands")
        self.rows.setStyleSheet(scroll_qss())
        self.rows.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.rows.setMouseTracking(True)
        self.rows.setItemDelegate(Row(self))
        self.rows.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.rows.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.rows.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        rule = QFrame()
        rule.setFixedHeight(1)
        rule.setStyleSheet(f"background:{look.LINE};")
        self.note = text_label("", look.GREEN, 9.6, wrap=True)
        self.note.setMinimumHeight(int(QFontMetricsF(look.ui_font(9.6)).lineSpacing() * 2) + 2)
        self.note.setAlignment(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)
        foot = QHBoxLayout()
        foot.setSpacing(16)
        foot.addWidget(self.note, 1)
        foot.addWidget(text_label(HINT, look.DIM, 9))
        for part in (self.line, self.rows, rule):
            inside.addWidget(part)
        inside.addLayout(foot)
        self.line.textChanged.connect(self.refind)
        self.line.stepped.connect(self.step)
        self.line.chosen.connect(self.run_picked)
        self.line.closed.connect(self.close)
        self.rows.itemClicked.connect(self.click)
        self.rows.currentRowChanged.connect(self.show_note)

    def offer(self, entries: list[commands.Command], sessions: dict[str, Session] | None = None,
              wants: Iterable[commands.Command] = (), who: Callable[[commands.Command], Who] = nobody) -> None:
        """Open over its window with these commands (the window's keys and jumps as they are now), nothing
        typed yet. wants: the jumps to those that want the user, the first first; who: whom a jump goes to."""
        self.entries, self.sessions = list(entries), dict(sessions or {})
        self.wants, self.who = list(wants)[:MOST_WANTS], who
        self.line.blockSignals(True)
        self.line.clear()
        self.line.blockSignals(False)
        owner = self.parentWidget()
        width = max(360, min(WIDTH, owner.width() - 60))
        self.setFixedWidth(width)
        self.refind()
        self.move(owner.mapToGlobal(QPoint((owner.width() - width) // 2, max(40, owner.height() // 9))))
        if self.veil is None:
            self.veil = Veil(owner)
            self.veil.show()
            self.veil.raise_()
        self.show()
        self.raise_()
        self.activateWindow()
        self.line.setFocus()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        if self.veil is not None:
            self.veil.hide()
            self.veil.deleteLater()
            self.veil = None

    def groups(self) -> list[tuple[str, list[commands.Command]]]:
        """What the list shows, in its groups."""
        found = commands.find(self.entries, self.line.text(), self.sessions)
        if self.line.text().strip():
            kinds = dict.fromkeys(command.kind for command in found)  # the best one's first
            return [(GROUPS[kind], [command for command in found if command.kind == kind]) for kind in kinds]
        by_key = {(command.kind, command.key, command.target): command for command in self.entries}
        used = [by_key[one] for one in self.used if one in by_key][:MOST_USED]
        return [(title, group) for title, group in ((WANTS, self.wants), (USED, used), (ALL, found)) if group]

    def refind(self) -> None:
        self.rows.blockSignals(True)
        self.rows.clear()
        self.shown, high = [], 0
        for title, group in self.groups():
            over = QListWidgetItem(title)
            over.setFlags(Qt.ItemFlag.NoItemFlags)  # said, not picked
            self.rows.addItem(over)
            for command in group:
                item = QListWidgetItem(command.words)
                item.setData(COMMAND, command)
                item.setToolTip(look.tip(command.why or command.said))
                self.rows.addItem(item)
            self.shown += group
            high += TITLE + ROW * len(group)
        self.rows.setFixedHeight(min(HIGH, max(ROW, high)))
        self.rows.blockSignals(False)
        if self.shown:
            self.rows.setCurrentRow(1)  # under the first title
        self.show_note()
        self.setFixedHeight(self.sizeHint().height())

    def picked(self) -> commands.Command | None:
        item = self.rows.currentItem()
        return item.data(COMMAND) if item is not None else None

    def show_note(self) -> None:
        """Under the list: what the picked command does, or why it is greyed."""
        command = self.picked()
        if command is None:
            words, colour = (NOTHING if self.line.text().strip() else ""), look.MUTED
        elif not command.enabled:
            words, colour = command.why, look.AMBER
        else:
            words, colour = self.who(command).goes or command.said, look.GREEN
        self.note.setText(words)
        self.note.setStyleSheet(f"color:{colour}; background:transparent;")

    def step(self, by: int) -> None:
        """So many rows on, the titles passed over; the first one's title comes into sight with it."""
        places = [at for at in range(self.rows.count()) if self.rows.item(at).data(COMMAND) is not None]
        if not places:
            return
        now = places.index(self.rows.currentRow()) if self.rows.currentRow() in places else 0
        self.rows.setCurrentRow(places[max(0, min(len(places) - 1, now + by))])
        if self.rows.currentRow() == places[0]:
            self.rows.scrollToTop()

    def click(self, item: QListWidgetItem) -> None:
        if item.data(COMMAND) is not None:
            self.rows.setCurrentItem(item)
            self.run_picked()

    def run_picked(self) -> None:
        """Enter: the picked command runs and the bar closes; a greyed one only says why."""
        command = self.picked()
        if command is None:
            return
        if not command.enabled:
            self.show_note()
            return
        one = (command.kind, command.key, command.target)
        self.used = [one, *(other for other in self.used if other != one)][:2 * MOST_USED]
        self.close()
        self.chosen.emit(command)
