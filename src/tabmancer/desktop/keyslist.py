"""? in the window: every key, what it does and where, in the small windows' frame (KeysDialog). What is typed finds a
key or what it does; Enter runs the one picked, as the terminal's ? menu does."""

from __future__ import annotations

from collections.abc import Callable, Container, Mapping
from functools import partial

from PySide6.QtCore import QEvent, QObject, Qt, QTimer
from PySide6.QtGui import QShowEvent
from PySide6.QtWidgets import QWidget

from . import look
from .house import Card, Cell, Col, House, Line, Rows, entry, words

RUNS = "Runs it, as if it had been pressed in the window."
ITSELF = "? opens this list."
BY_HAND = "Done in the window itself, not from this list."
NONE = "No key does that. Ctrl+K finds sessions and teams by name."
FOOT = "type to find · ↑↓ pick"
SHOWN, TALL = 11, 28


def sentence(said: str) -> str:
    return said[:1].upper() + said[1:]


class KeysDialog(House):
    """groups: (its name, [(key, the action's name, what it does)]); here: the keys this window does; elsewhere: where
    the others are done (own: a key's own words for that). ↑↓ picks a line, Enter (or a double click) runs its key as if
    pressed (run), this list gone first; a greyed one, or one done by hand (by_hand, or with no action), only says so. ? and Esc close it, and q with nothing typed."""

    def __init__(self, parent: QWidget, title: str, groups: list, here: set[str], elsewhere: str,
                 own: Mapping[str, str] | None = None, run: Callable[[str], None] | None = None,
                 by_hand: Container[str] = (), accent: str = look.ACCENT) -> None:
        super().__init__(parent, "Every key", "Enter runs the picked one" if run else "", bit="read", wide=860, accent=accent)
        self.setWindowTitle(title)
        self.run, self.by_hand = run, by_hand
        self.every = [(f"{group}:{key}", key, action, said, group) for group, keys in groups for key, action, said in keys]
        self.where = {key: (own or {}).get(key, elsewhere) for _, key, _, _, _ in self.every if key not in here}
        self.find = self.add(entry("", "Find a key, or what it does: hand over, team, limit …", accent=accent))
        self.find.setAccessibleName("Find a key, or what it does")
        self.rows = self.add(Card()).add(Rows((Col("", 104), Col(""), Col("", 150)), accent, most=SHOWN, tall=TALL))
        self.rows.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # the keys stay with what is typed, and are passed on
        self.more = self.add(Card()).add(words("", look.TEXT, 9.8))
        self.more.setContentsMargins(9, 5, 9, 5)
        self.more.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.more.setFixedHeight(3 * self.more.fontMetrics().lineSpacing() + 14)  # 10 of it its edges; a letter's rounding, on Linux
        self.act("Close", "Esc", do=self.reject)
        self.go = self.act("Run it", "Enter", "start", do=self.run_picked)
        self.find.installEventFilter(self)
        self.find.textChanged.connect(self.draw)
        self.rows.picked.connect(lambda _key: self.show_picked())
        self.rows.chosen.connect(lambda _key: self.run_picked())
        self.finished.connect(self.deleteLater)
        self.draw()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self.find.setFocus()

    # --- the list -----------------------------------------------------------------------------------

    def found(self) -> list[tuple[str, str, str, str, str]]:
        """The keys with every word typed in them, the one that is just that first (h before H)."""
        typed = self.find.text().strip()
        wanted = typed.lower().split()
        left = [one for one in self.every if all(word in f"{one[1]} {one[3]} {one[4]}".lower() for word in wanted)]
        return sorted(left, key=lambda one: 0 if one[1] == typed else 1 if one[1].lower() == typed.lower() else 2)

    def draw(self) -> None:
        lines, before = [], ""
        for at, key, _, said, group in self.found():
            lines.append(Line(at, (Cell(key, bold=True, mono=True), sentence(said),
                                   Cell(group if group != before else "", look.QUIET)), off=key in self.where))
            before = group
        self.rows.fill(lines)
        if self.find.text() and lines:
            self.rows.setCurrentIndex(self.rows.model().index(0, 0))  # Enter runs what was looked for
        self.rows.setFixedHeight(self.rows.most * TALL + 2)  # as high with one line as with all
        self.show_picked()

    def one(self) -> tuple[str, str, str, str, str] | None:
        line = self.rows.line()
        return next((one for one in self.every if line is not None and one[0] == line.key), None)

    def picked(self) -> str | None:
        one = self.one()
        return one[1] if one is not None else None

    def show_picked(self, loud: bool = False) -> None:
        """The picked key's words whole, and in the foot what Enter does, or why it is greyed (amber when Enter asked)."""
        one = self.one()
        if one is None:
            self.more.setText("")
            self.go.setEnabled(False)
            self.tell(NONE, look.QUIET, FOOT)
            return
        _, key, action, said, _ = one
        self.more.setText(sentence(said) + ("" if said.endswith((".", "?", "…")) else "."))
        may = self.run is not None and key not in self.where and bool(action) and key not in self.by_hand
        self.go.setEnabled(may and key != "?")
        told = self.where.get(key) or (ITSELF if key == "?" else RUNS if may else BY_HAND if self.run else "")
        self.tell(told, look.AMBER if loud else look.GREEN if may and key != "?" else look.QUIET, FOOT)

    # --- the keys -----------------------------------------------------------------------------------

    def run_picked(self) -> None:
        """The picked key runs once this list has gone (the event loop's next turn, so it acts on its window, not in
        here); a greyed one says why; ? is this list itself, so that one only closes it."""
        one = self.one()
        if one is None or self.run is None:
            return
        _, key, action, _, _ = one
        if key in self.where or not action or key in self.by_hand:
            self.show_picked(loud=True)
            return
        self.accept()
        if key != "?":
            QTimer.singleShot(0, partial(self.run, key))

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        """What is typed finds; the keys that move are the list's (Home and End too, with nothing typed)."""
        if watched is not self.find or event.type() != QEvent.Type.KeyPress:
            return super().eventFilter(watched, event)
        key, empty = event.key(), not self.find.text()
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if not event.isAutoRepeat():  # one held since before the list came runs nothing
                self.run_picked()
        elif event.text() == "?" or (event.text() == "q" and empty):
            if not event.isAutoRepeat():
                self.reject()
        elif key in Rows.MOVES and (empty or key not in (Qt.Key.Key_Home, Qt.Key.Key_End)):
            self.rows.keyPressEvent(event)
        else:
            return super().eventFilter(watched, event)
        return True

    def plain(self) -> str:
        """The list as plain text, a line each."""
        return "\n".join(f"{key:<6}{said}{f'   ({self.where[key]})' if key in self.where else ''}"
                         for _, key, _, said, _ in self.found())
