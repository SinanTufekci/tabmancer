"""Settings ▸ Allow or refuse from here: what it does and what it risks, said before it is switched on (off: at once)."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QWidget

from . import look
from .house import Card, House, words

SWITCH = "Allow or refuse from here"
TIP = ("A command or a file's change that a Claude Code session needs your OK for is allowed once or refused in the List and "
       "in Space, not only in its tab. Off unless you switch it on: it has a risk, told before it goes on")
DEMO = "Not in the demo: its sessions are made up"
DOES = ("When a Claude Code session needs your OK, its row in the List and the bubble at its head in Space let you allow that "
        "one request or refuse it. Only the mouse allows, and only once all of it was there to read; what is long opens first. "
        "In auto or plan mode Claude Code decides by itself, so nothing shows here.")
RISK = ("Your answer goes to the session as a small file on this computer. A program that runs as you could write one too, and "
        "so could a session that may already run commands: it could allow its own requests or another's.")
LEFT = ("Much of what deletes, publishes or changes settings is still answered in the tab, and so are Codex, Antigravity, the "
        "sessions you opened by hand or with an older tabmancer. If an answer was not yours, tabmancer says so in red.")


class PermitSwitch(House):
    """Leave it off (Enter, Esc, or a click) rejects; Switch it on accepts: no key does that."""

    def __init__(self, parent: QWidget, accent: str) -> None:
        super().__init__(parent, "Answer permissions from here?", "", bit="worried", wide=620, accent=accent)
        for title, text in (("What it does", DOES), ("The risk", RISK), ("What stays in the tab", LEFT)):
            card = self.add(Card(title))
            said = card.add(words(text, look.TEXT if text is RISK else look.QUIET, 9.8))
            said.setContentsMargins(8, 0, 8, 6)
        self.tell("It is off now, and can be switched off again at any time.", look.AMBER, "")
        self.turn = self.act("Switch it on", kind="danger", do=self.accept)
        self.leave = self.act("Leave it off", "Enter", "start", do=self.reject)
        self.finished.connect(self.deleteLater)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.reject()
        else:
            super().keyPressEvent(event)
