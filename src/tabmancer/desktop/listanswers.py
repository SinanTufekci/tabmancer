"""The answers given in the List: a question of one choice has its options as buttons in its row (listrows.options_of), and
a click on one is the answer, by the same way as Space's bubble (asking). What was seen is what is answered: the
question is the one its button was drawn for. It is given once the session has it; until then its button stays down."""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QObject, QTimer, Signal

from .. import asking
from ..asking import Asking
from .listrows import RECOMMENDED
from .spacebubble import LOOKS, OVER


@dataclass(frozen=True)
class Given:
    asked: Asking
    option: int  # which of its answers

    @property
    def words(self) -> str:
        return self.asked.questions[0].options[self.option].label.removesuffix(RECOMMENDED)


class ListAnswers(QObject):
    """What was answered in the List and is on its way to its session."""

    changed = Signal()  # a button went down, or is free again
    taken = Signal(str, str)  # a session has its answer: its id, the words
    failed = Signal(str, str)  # it has not: its id, why

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.sent: dict[str, Given] = {}  # by session
        self.looks = QTimer(self)
        self.looks.setInterval(LOOKS)
        self.looks.timeout.connect(self.look)

    def waiting(self) -> dict[str, Asking]:
        """The questions that can be answered here now, and those whose answer is on its way."""
        return {**asking.waiting(), **{session: given.asked for session, given in self.sent.items()}}

    def option(self, session: str) -> int:
        """Which answer it was given; -1 for none."""
        return self.sent[session].option if session in self.sent else -1

    def give(self, asked: Asking, option: int) -> None:
        if asked.session_id in self.sent:
            return
        given = Given(asked, option)
        question = asked.questions[0]
        why_not = asking.answer(asked, {question.text: question.options[option].label})
        if why_not:
            self.failed.emit(asked.session_id, why_not)
        else:
            self.sent[asked.session_id] = given
            self.looks.start()
        self.changed.emit()

    def look(self) -> None:
        """Whether the sessions have their answers."""
        for session, given in list(self.sent.items()):
            now = asking.state(given.asked)
            if now in ("waiting", "sent"):
                continue
            if now == "taken":
                self.taken.emit(session, given.words)  # its button still stands: the tick leaves from it
            del self.sent[session]
            if now != "taken":
                self.failed.emit(session, OVER.get(now, OVER["failed"]))
            self.changed.emit()
        if not self.sent:
            self.looks.stop()
