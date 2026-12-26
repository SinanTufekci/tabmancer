""", in the window: which CLIs' sessions the window lists, and which of them is the main one, as the terminal
dashboard's , dialog picks them. What its keys do and most of what it says are clis.py's (Picked, Saved and the
dialog's words): one copy with the terminal's. Nothing is saved till Enter.
"""

from __future__ import annotations

from PySide6.QtCore import QEvent, QMargins, QModelIndex, QObject, Qt, Signal
from PySide6.QtGui import QKeySequence, QMouseEvent, QShortcut
from PySide6.QtWidgets import QLabel, QWidget

from .. import clis
from . import look
from .house import Card, Cell, Col, Face, Field, House, Line, Pick, Rows

TITLE = "CLI settings"  # the dialog's window title
TINTS = {"claude": "#59b6d9", "codex": "#a98be8", "agy": "#9cc05a"}
DEEPER = "agy-deeper"  # the last row's key
ABOUT_DEEPER = "when each model's quota comes back, and which sessions are open; may break when Antigravity changes"
TIP_DEEPER = ("Reads Antigravity's undocumented internal SQLite WAL/SHM and protobuf step metadata "
              "for individual model quota resets and open-session detection. May break across agy updates.")
KEYS = "↑↓ pick · Space on or off · M the main one"


def parts_html(parts: list[clis.Part]) -> str:
    """clis' (words, style) parts as HTML for a QLabel, a line break kept; an email in mono (an id)."""
    return "".join(look.styled(words, style, mono=look.an_email(words)) for words, style in parts)


ROOM = QMargins(10, 5, 10, 5)  # round a row's words: its own margins, counted in its size (a style
# sheet's padding is not, at 200% it cut a row's foot)


class Row(QLabel):
    """A CLI's row: a click turns it on or off (clicked: its place in the list)."""

    clicked = Signal(int)

    def __init__(self, at: int) -> None:
        super().__init__()
        self.at = at
        self.setTextFormat(Qt.TextFormat.RichText)
        self.setFont(look.ui_font(9.5))
        self.setContentsMargins(ROOM)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.at)
            event.accept()
        else:
            super().mousePressEvent(event)


class PickRow(Row):
    """A row in a list to pick from: a click picks it, a double click chooses it (chosen: its place in the list)."""

    chosen = Signal(int)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.chosen.emit(self.at)
            event.accept()
        else:
            super().mouseDoubleClickEvent(event)


class CliSettingsDialog(House):
    """↑↓ pick a CLI, Space (or a click on its tick) turns it on or off, m picks the main CLI, Enter saves (saved, and
    it closes), Esc leaves things as they were. Window-modal, never waited on."""

    saved = Signal(object)  # what Enter came to (clis.Saved)

    def __init__(self, parent: QWidget, accent: str) -> None:
        super().__init__(parent, clis.SETTINGS_TITLE, clis.SETTINGS_ABOUT, bit="wrench", wide=760, accent=accent)
        self.setWindowTitle(TITLE)
        self.picked = clis.Picked.saved()
        self.deeper = self.was_deeper = clis.agy_experimental()
        self.found = {name: clis.installed(name) for name in clis.CLIS}
        self.answered = False
        listed = self.add(Card())
        self.rows = listed.add(Rows((Col(wide=190), Col(), Col(wide=90, right=True)), accent))
        one = self.add(Card("The main one", "starts by default, and runs tabmancer's own calls"))
        self.main = Pick([(name, clis.label(name)) for name in clis.MAINS], self.picked.main, accent)
        self.cost = one.add(Field("Main CLI", self.main, wide=92))
        self.for_agy = self.add(Card("Only for Antigravity"))
        self.more = self.for_agy.add(Rows((Col(),), accent))
        self.more.setToolTip(TIP_DEEPER)
        self.cancel_btn = self.act("Cancel", "Esc", do=self.reject)
        self.save_btn = self.act("Save", "Enter", "start", do=self.save)
        for rows in (self.rows, self.more):
            rows.ticked.connect(self.toggle)
            rows.chosen.connect(self.save)
            rows.installEventFilter(self)
        self.main.changed.connect(self.take_main)
        QShortcut(QKeySequence("M"), self, self.turn_main)
        for key in ("Return", "Enter"):
            QShortcut(QKeySequence(key), self, self.save)
        self.finished.connect(self.deleteLater)
        self.draw()
        self.more.setCurrentIndex(QModelIndex())
        self.rows.setFocus()

    def draw(self) -> None:
        on = self.picked.on
        self.rows.fill([Line(name, (Cell(cli.label, bold=True), "",
                                    Cell("installed", look.GREEN) if self.found[name] else Cell("not found", look.QUIET)),
                             sub=cli.reads, on=name in on,
                             face=Face(name, TINTS[name], "working" if name in on else "idle", key=name))
                        for name, cli in clis.CLIS.items()])
        at = self.more.currentIndex().isValid()
        self.more.fill([Line(DEEPER, (Cell("Look deeper into its sessions (experimental)", bold=True),),
                             sub=ABOUT_DEEPER, on=self.deeper)])
        if not at:
            self.more.setCurrentIndex(QModelIndex())
        self.for_agy.setVisible("agy" in on)
        self.main.pick(self.picked.main)
        self.cost.say(f"{clis.MAIN_COST[self.picked.main]}\n{clis.ONLY_MAINS}")
        names = [clis.label(name) for name in clis.CLIS if name in on]
        if names:
            self.tell("Lists sessions from " + " and ".join(part for part in (", ".join(names[:-1]), names[-1]) if part)
                      + ".", look.GREEN, KEYS)
        else:
            self.tell(f"One has to stay: with none ticked, {clis.label(clis.DEFAULT[0])} stays on.", look.AMBER, KEYS)
        if self.isVisible():
            self.fit()

    def toggle(self, name: str) -> None:
        if name == DEEPER:
            self.deeper = not self.deeper
        else:
            self.picked.toggle(name)
        self.draw()

    def take_main(self, name: str) -> None:
        self.picked.take_main(name)
        self.draw()

    def turn_main(self) -> None:
        self.picked.turn_main()
        self.draw()

    def save(self, _key: str = "") -> None:
        if self.answered:
            return
        self.answered = True
        saved = self.picked.save()
        if self.deeper != self.was_deeper:
            clis.set_agy_experimental(self.deeper)
        self.accept()
        self.saved.emit(saved)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        """Up and down go through both lists, and round."""
        if event.type() == QEvent.Type.KeyPress and event.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down):
            by = 1 if event.key() == Qt.Key.Key_Down else -1
            places = [(self.rows, i) for i in range(self.rows.model().rowCount())]
            if self.for_agy.isVisible():
                places.append((self.more, 0))
            now = (watched, max(0, watched.currentIndex().row()))
            rows, at = places[(places.index(now) + by) % len(places)]
            rows.setCurrentIndex(rows.model().index(at, 0))
            rows.setFocus()
            return True
        if event.type() == QEvent.Type.FocusIn and watched is self.more and not self.more.currentIndex().isValid():
            self.more.setCurrentIndex(self.more.model().index(0, 0))
        if event.type() == QEvent.Type.FocusOut and watched is self.more:
            self.more.setCurrentIndex(QModelIndex())
        return super().eventFilter(watched, event)
