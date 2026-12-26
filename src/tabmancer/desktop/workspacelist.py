"""o, in the window: the workspaces saved (named sets of project folders that open together: workspaces.py), a row
each with its folders and how many tabs it opens; the foot says what opening the picked one does, in
workspacewords.py's words. Enter opens one (the window resolves it and opens its tabs on a thread:
opening.Opener.open_workspace); d twice deletes one (workspaces.drop). w, which saves one, asks for its name in
naming.NameDialog."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QWidget

from .. import workspaces, workspacewords
from ..config import UI_TRIES
from ..workspaces import Workspace
from . import look
from .house import Card, Cell, Col, House, Line, Rows, Twice

KEYS = "w in the list saves the ticked ones as one"


class WorkspacesDialog(House):
    """↑↓ pick a workspace, Enter (or a double click) opens it (chosen: its name, once), d or Delete twice deletes
    it (said: what came of it, an actions.Note; with the last one gone, it closes), Esc closes it.
    Window-modal, never waited on."""

    chosen = Signal(str)
    said = Signal(object)

    def __init__(self, parent: QWidget, saved: dict[str, Workspace], accent: str) -> None:
        super().__init__(parent, workspacewords.TITLE, "folders you open together", wide=740, accent=accent)
        self.saved = dict(saved)
        self.answered = False
        self.rows = self.add(Card()).rows(Rows((Col("name", 150), Col("folders"), Col("last opened", 90),
                                               Col("tabs", 40, True)), accent, tall=34))
        self.delete_btn = self.act("Delete", "D", "danger")
        self.close_btn = self.act("Close", "Esc", do=self.reject)
        self.open_btn = self.act("Open", "Enter", "start", self.choose)
        self.twice = Twice(self, self.delete_btn, lambda: f"Really delete {self.short()}?",
                           workspacewords.delete_again_words, self.delete, self.say_it)
        self.rows.picked.connect(lambda _name: (self.twice.back(), self.say_it()))
        self.rows.chosen.connect(lambda _name: self.choose())
        self.finished.connect(self.deleteLater)
        self.draw()
        self.rows.setFocus()

    def name(self) -> str:
        line = self.rows.line()
        return line.key if line is not None else ""

    def short(self) -> str:
        """Its name, short enough for a button."""
        name = self.name()
        return name if len(name) <= 22 else name[:21] + "…"

    def draw(self) -> None:
        self.rows.fill(Line(name, (Cell(name, bold=True), workspacewords.folders_words(one),
                                    Cell(workspacewords.opened_words(one), look.QUIET), str(len(one.entries))))
                       for name, one in self.saved.items())
        self.say_it()

    def say_it(self) -> None:
        """The foot and the buttons, for the picked one."""
        if self.twice.armed or not self.name():
            return
        self.delete_btn.kind = "danger"
        self.delete_btn.setText("Delete")
        self.open_btn.setText(f"Open {self.short()}")
        self.tell(workspacewords.opens_words(self.saved[self.name()]), keys=KEYS)

    def choose(self) -> None:
        """Enter: the picked workspace opened, once (the window resolves and opens it, on a thread)."""
        if self.answered or not self.name():
            return
        self.answered = True
        name = self.name()
        self.accept()
        self.chosen.emit(name)

    def delete(self) -> None:
        """The second d: the picked workspace deleted (workspaces.drop: the file read again, the others kept), and it is
        said; not deleted, said too, when workspaces.json could not be read or another tabmancer was changing it
        (UI_TRIES: ~75 ms at most on the window's thread)."""
        name = self.name()
        if not workspaces.drop(name, UI_TRIES):
            self.said.emit(workspacewords.not_kept_note(name, deleting=True))
            self.say_it()
            return
        self.said.emit(workspacewords.deleted_note(name))
        del self.saved[name]
        if not self.saved:
            self.reject()
            return
        self.draw()
        self.fit()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key = event.key()
        if key == Qt.Key.Key_Delete or (key == Qt.Key.Key_D and event.modifiers() == Qt.KeyboardModifier.NoModifier):
            self.twice.by_key(event)
        else:
            super().keyPressEvent(event)  # Esc: closed, nothing opened
