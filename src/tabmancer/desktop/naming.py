"""r in the window: a name asked for as the terminal dashboard's NamePrompt asks it (NameDialog: a heading,
one line to type it in with the old name there and picked, so typing replaces it, and the keys at its foot),
and a closed session renamed off the window's thread (Renamer: rename.rename runs /rename in it once). What
r says is rename.py's, the terminal dashboard's words. p asks for a prompt in the small windows' frame, with the
session it is for (PromptDialog), in prompting.py's words."""

from __future__ import annotations

import threading
from collections.abc import Iterable
from dataclasses import replace

from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QKeyEvent, QPainter, QShowEvent
from PySide6.QtWidgets import QDialog, QLineEdit, QVBoxLayout, QWidget

from .. import clis, errorlog, prompting, rename
from ..sessions import Session, read_session
from ..tokens import human
from . import look
from .formparts import keys_html
from .handover import label
from .house import Card, House, face_of, head, page, say


class NameDialog(QDialog):
    """Enter with a name closes it and says the name (named, once); Esc, or Enter on nothing, closes it with
    none said. about: a muted line under the heading. Window-modal and never waited on (open(), not exec())."""

    named = Signal(str)

    def __init__(self, parent: QWidget, heading: str, value: str, placeholder: str,
                 keys: Iterable[tuple[str, str]], accent: str, about: str = "") -> None:
        super().__init__(parent)
        self.answered = False
        self.setWindowTitle(heading)
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.setMinimumWidth(560)
        box = QVBoxLayout(self)
        box.setContentsMargins(18, 14, 18, 12)
        box.setSpacing(8)
        self.heading = label(look.span(heading, f"bold {look.TEXT}"), wrap=True)
        box.addWidget(self.heading)
        self.about = label(look.span(about, look.MUTED), wrap=True)
        self.about.setVisible(bool(about))
        box.addWidget(self.about)
        self.line = QLineEdit(value)
        self.line.setPlaceholderText(placeholder)
        self.line.setFont(look.font(10))
        self.line.returnPressed.connect(self.answer)
        box.addWidget(self.line)
        self.keys = label(keys_html(keys))
        box.addWidget(self.keys)
        self.setStyleSheet(f"QDialog {{ background:{look.GROUND}; }}"
                           f"QLineEdit {{ color:{look.TEXT}; background:{look.BLACK}; border:1px solid {look.BORDER};"
                           " border-radius:4px; padding:5px 8px; }"
                           f"QLineEdit:focus {{ border-color:{accent}; }}")
        self.finished.connect(self.deleteLater)

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self.line.setFocus()
        self.line.selectAll()  # typing replaces the old name

    def answer(self) -> None:
        if self.answered:
            return
        self.answered = True
        name = self.line.text().strip()
        self.accept()
        if name:
            self.named.emit(name)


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
