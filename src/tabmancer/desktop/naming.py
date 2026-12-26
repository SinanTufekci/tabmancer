"""r in the window: a name asked for in the small windows' frame (NameDialog; RenameDialog for a session's, and
WorkspaceDialog for w's), and a closed session renamed off the window's thread (Renamer: rename.rename runs /rename in it once). What
r says is rename.py's, the terminal dashboard's words. p asks for a prompt in the small windows' frame, with the
session it is for (PromptDialog), in prompting.py's words."""

from __future__ import annotations

import threading
from collections.abc import Iterable, Mapping
from dataclasses import replace

from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QKeyEvent, QPainter, QShowEvent
from PySide6.QtWidgets import QAbstractItemView, QWidget

from .. import clis, errorlog, prompting, rename, workspaces, workspacewords
from ..sessions import Exit, Session, read_session
from ..tokens import human
from ..workspaces import Workspace
from . import look
from .house import Card, Cell, Col, Field, House, Line, Rows, entry, face_of, head, page, say


class NameDialog(House):
    """A name asked for in one line, the old one there and picked, so typing replaces it. Enter with a name closes it and
    says the name (named, once); on nothing it stays, saying what is needed; Esc closes it with none said. keys: Enter's
    word first (its button's). Window-modal and never waited on (open(), not exec())."""

    named = Signal(str)

    def __init__(self, parent: QWidget, heading: str, value: str, placeholder: str,
                 keys: Iterable[tuple[str, str]], accent: str, about: str = "", *, bit: str = "yes",
                 wide: int = 560) -> None:
        super().__init__(parent, heading, about, bit=bit, wide=wide, accent=accent)
        self.answered = False
        self.does = next(iter(keys))[1]
        self.top = self.add(Card())
        self.line = entry(value, placeholder, accent=accent)
        self.field = self.top.add(Field("Name", self.line, wide=60))
        self.act("Cancel", "Esc", do=self.reject)
        self.go = self.act(self.does[:1].upper() + self.does[1:], "Enter", "start", do=self.answer)
        self.line.textChanged.connect(self.typed)
        self.line.installEventFilter(self)
        self.finished.connect(self.deleteLater)
        self.typed()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self.line.setFocus()
        self.line.selectAll()  # typing replaces the old name

    def name(self) -> str:
        """The name as it will be."""
        return self.line.text().strip()

    def typed(self) -> None:
        """What Enter does with what is typed now."""
        name = self.name()
        self.go.setEnabled(bool(name))
        words, ink = self.will(name) if name else ("Still needed: a name.", look.QUIET)
        self.tell(words, ink, "")

    def will(self, name: str) -> tuple[str, str]:
        """What Enter does with this name, and its ink: here a line-up kept (New team's Ctrl+L)."""
        return f"Kept as {name}: Ctrl+T comes to it from now on.", look.GREEN

    def answer(self) -> None:
        name = self.name()
        if self.answered or not name:
            return
        self.answered = True
        self.accept()
        self.named.emit(name)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        """Enter in the line answers, once a press (one held since before the window came is none)."""
        if (watched is self.line and event.type() == QEvent.Type.KeyPress
                and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)):
            if not event.isAutoRepeat():
                self.answer()
            return True
        return super().eventFilter(watched, event)


class RenameDialog(NameDialog):
    """r: a session's name, the session it is for over it; an open one renames itself (rename.OPEN_WORDS)."""

    def __init__(self, parent: QWidget, session: Session, accent: str) -> None:
        self.session = session
        super().__init__(parent, "Rename", session.title, rename.PLACEHOLDER, (("Enter", "rename"),), accent,
                         "in Claude Code's own list too")
        self.setWindowTitle(rename.heading(session))
        self.top.layout().insertWidget(0, Whose(session))

    def will(self, name: str) -> tuple[str, str]:
        if name == self.session.title:
            return "That is its name now.", look.QUIET
        if self.session.exit is Exit.RUNNING:
            return f"{rename.OPEN_WORDS} Enter copies /rename and goes to its tab, to paste.", look.AMBER
        return f"It is called {name} from now on.", look.GREEN


class WorkspaceDialog(NameDialog):
    """w: the name of a workspace, and what it will open: a tab in each ticked session's folder, new (fresh: their ids)
    or going on. A name one of yours has takes its place, said before it does (saved: yours, by name)."""

    def __init__(self, parent: QWidget, sessions: list[Session], fresh: set[str], saved: Mapping[str, Workspace],
                 accent: str) -> None:
        self.sessions, self.saved = sessions, saved
        super().__init__(parent, "Save as a workspace", "", workspacewords.PLACEHOLDER, workspacewords.NAME_KEYS, accent,
                         "folders you open together", wide=600)
        self.setWindowTitle(workspacewords.name_heading(len(sessions)))
        held = self.add(Card("It opens", "the folders of the ticked sessions"))
        self.rows = held.add(Rows((Col("", 150), Col("")), accent, most=6))
        self.rows.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.rows.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.rows.fill([Line(str(i), (Cell(s.project, bold=True),
                                      Cell("a new session" if s.session_id in fresh else "goes on where it was", look.QUIET)),
                             face=face_of(s)) for i, s in enumerate(sessions)])

    def name(self) -> str:
        return workspaces.clean_name(self.line.text())

    def typed(self) -> None:
        super().typed()
        name = self.name()
        self.go.setText("Replace" if name in self.saved else "Save")
        self.field.say(f"Saved as {name}: a few signs cannot be in a name."
                       if name and name != self.line.text().strip() else "")
        if self.isVisible():
            self.fit()

    def will(self, name: str) -> tuple[str, str]:
        if name in self.saved:
            return (f"Takes the place of the {name} you have, which opens {tabs(len(self.saved[name].entries))}.",
                    look.AMBER)
        return f"o opens {name} from now on: {tabs(len(self.sessions))}.", look.GREEN


def tabs(count: int) -> str:
    return f"{count} tab{'s' * (count != 1)}"


class Whose(QWidget):
    """The session a window is for: its face, its project and what it is about, and how full it is (share: 0 to 1, None
    where nobody can say; crowded: a handover is worth it)."""

    BAR, FIGURES = 60, 122

    def __init__(self, session: Session, share: float | None = None, crowded: bool = False) -> None:
        super().__init__()
        self.session, self.share, self.crowded = session, share, crowded
        self.setFixedHeight(52)
        self.setAccessibleName(f"{session.project}, {session.title}")

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        session, full = self.session, self.share is not None
        head(p, QPointF(32, 26), 17, face_of(session))
        room = self.width() - 74 - (self.FIGURES if full else 0)
        say(p, 62, 17, session.project, look.TEXT, 10.4, True, room=room)
        say(p, 62, 36, session.title, look.QUIET, 9.6, room=room)
        if full:
            x = self.width() - self.FIGURES
            p.fillRect(QRectF(x, 24, self.BAR, 4), QColor(look.TRACK))
            p.fillRect(QRectF(x, 24, self.BAR * min(1.0, self.share), 4),
                       QColor(look.AMBER if self.crowded else look.GREEN))
            say(p, x + self.BAR + 8, 26, human(session.context or 0), look.QUIET, 9.2, mono=True)
        p.end()


class PromptDialog(House):
    """p: what the session should do next, on as many lines as it takes. Enter sends it to a new tab, Ctrl+B to the
    background (sent, once, with where: prompting.TAB or BACKGROUND), Shift+Enter is a new line; Enter on nothing
    stays, Esc sends nothing."""

    sent = Signal(str, str)

    def __init__(self, parent: QWidget, session: Session, accent: str, share: float | None = None,
                 crowded: bool = False) -> None:
        super().__init__(parent, "Write to it", "it opens and starts on this", bit="think", wide=660, accent=accent)
        self.setWindowTitle(prompting.heading(session))
        self.answered = False
        self.session = session
        held = self.add(Card())
        held.add(Whose(session, share, crowded))
        self.text = held.add(page(edit=True, high=108, accent=accent))
        self.text.setPlaceholderText(prompting.placeholder(session))
        self.text.setAccessibleName(prompting.placeholder(session))
        self.act("Cancel", "Esc", do=self.reject)
        self.behind = (self.act("In the background", "Ctrl+B", do=self.to_background)
                       if clis.CLIS[session.cli].can_background else None)
        self.go = self.act("Open with it", "Enter", "start", do=self.answer)
        self.text.textChanged.connect(self.typed)
        self.text.installEventFilter(self)
        self.finished.connect(self.deleteLater)
        self.typed()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self.text.setFocus()

    def prompt(self) -> str:
        return self.text.toPlainText().strip()

    def typed(self) -> None:
        some = bool(self.prompt())
        for made in (self.go, self.behind):
            if made is not None:
                made.setEnabled(some)
        self.tell(f"Opens a tab in {self.session.project} and sends this first." if some else
                  "Still needed: what it should do.", look.GREEN if some else look.QUIET, "Shift+Enter a new line")

    def answer(self, how: str = prompting.TAB) -> None:
        prompt = self.prompt()
        if self.answered or not prompt:
            return
        self.answered = True
        self.accept()
        self.sent.emit(how, prompt)

    def to_background(self) -> None:
        self.answer(prompting.BACKGROUND)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        """Enter in the box sends; with Shift it is the box's own, a new line."""
        if (watched is self.text and event.type() == QEvent.Type.KeyPress
                and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
                and not event.modifiers() & Qt.KeyboardModifier.ShiftModifier):
            if not event.isAutoRepeat():
                self.answer()
            return True
        return super().eventFilter(watched, event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_B and event.modifiers() == Qt.KeyboardModifier.ControlModifier:
            self.to_background()
        else:
            super().keyPressEvent(event)


class Renamer(QObject):
    """A closed session renamed on a thread of its own (rename.rename: claude -p once, seconds); back on the
    window's thread by a Signal: done with the session read again (its new title), or failed with the note."""

    done = Signal(object)  # the session renamed (sessions.Session)
    failed = Signal(object)  # why not (actions.Note)

    def __init__(self, parent: QObject) -> None:
        super().__init__(parent)
        self.workers: list[threading.Thread] = []

    def rename(self, session: Session, name: str) -> None:
        self.workers = [thread for thread in self.workers if thread.is_alive()]
        thread = threading.Thread(target=errorlog.guarded, args=("desktop.naming.rename", self.run, session, name),
                                  kwargs={"failed": lambda error, path: self.send("failed", rename.failed_note(
                                      session, errorlog.failed_words("rename", error, path)))},
                                  daemon=True, name="tabmancer-rename")
        self.workers.append(thread)
        thread.start()

    def run(self, session: Session, name: str) -> None:
        try:
            rename.rename(session, name)
        except OSError as error:
            self.send("failed", rename.failed_note(session, error))
            return
        fresh = read_session(session.path) if session.path else None
        self.send("done", fresh or replace(session, title=name))

    def send(self, signal: str, *args: object) -> None:
        try:
            getattr(self, signal).emit(*args)
        except RuntimeError:
            pass  # the window has gone meanwhile

    def settle(self, seconds: float = 10) -> None:
        for thread in list(self.workers):
            thread.join(seconds)
