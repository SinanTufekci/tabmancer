"""h twice on a team in the window: the handover its lead wrote, and the line-up it suggests for the team's
next generation, asked as the terminal dashboard's team handover dialog asks it (teamview.TeamHandoverDialog),
in the same words (handoverwords: what handing a team over does, the line-up's preview and what it still
needs, the cap's words). The dialog only asks: Ctrl+S answers (the line-up, the cap) and the window's engine
starts the new generation (Engine.team_start); Esc answers None and the team stays closed (h again shows
this again)."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut, QShowEvent
from PySide6.QtWidgets import QDialog, QFrame, QHBoxLayout, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget

from .. import handoverwords, picks, teams
from ..newforms import CAP_SHORT
from . import look
from .formparts import Card, Choice, keys_html
from .handover import label, parts_html

HINT = (("Ctrl+S", "start the new team"), ("Tab", "next box"), ("←→", "the cap"),
        ("Esc", "not now: the team stays closed, h shows this again"))
CAPS = (*picks.CAPS, picks.NO_CAP)


def _divider() -> QFrame:
    line = QFrame()
    line.setFixedHeight(1)
    line.setStyleSheet(f"background:{look.LINE}; border:none;")
    return line


def _hairline_card(title: str, about: str = "") -> Card:
    card = Card(title, about)
    card.setStyleSheet(
        f"QFrame#card {{ background:{look.CARD}; border:1px solid {look.LINE};"
        f" border-radius:{look.RADIUS}px; }}"
    )
    return card


def text_box(text: str, read_only: bool, accent: str = look.ACCENT) -> QPlainTextEdit:
    """Plain text, never markup (the lead's words); Tab goes to the next box, as in the terminal."""
    box = QPlainTextEdit(text)
    box.setReadOnly(read_only)
    box.setTabChangesFocus(True)
    box.setFont(look.ui_font(9.5))
    focus_css = "" if read_only else f"QPlainTextEdit:focus {{ border-color:{accent}; }}"
    box.setStyleSheet(
        f"QPlainTextEdit {{ background:{look.GROUND}; color:{look.TEXT};"
        f" border:1px solid {look.LINE}; border-radius:{look.RADIUS_SMALL}px; padding:4px 6px; }}"
        + focus_css
    )
    return box


class TeamHandoverDialog(QDialog):
    """The handover (to read), the line-up (one member a line, as `tabmancer team new` takes them: yours
    to change) and the context cap the members start under. Ctrl+S calls then with (the line-up, the cap),
    unless the line-up still needs something (said in the dialog, which stays); Esc, or closing it, calls
    then with None. Once, however it closes. Window-modal and never waited on (open(), not exec())."""

    def __init__(self, parent: QWidget, team: teams.Team, written: str, lineup: str, suggested: bool,
                 then: Callable[[tuple[str, str] | None], None], accent: str) -> None:
        super().__init__(parent)
        self.team, self.then, self.answered = team, then, False
        self.setWindowTitle(f"Hand the team over · {team.name}")
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.setMinimumSize(980, 600)
        box = QVBoxLayout(self)
        box.setContentsMargins(18, 14, 18, 12)
        box.setSpacing(8)
        box.addWidget(label(look.span("Hand the team over  ", f"bold {look.TEXT}")
                            + look.span(team.name, f"bold {look.CYAN}") + look.span("  its new generation", look.MUTED)))
        box.addWidget(label(look.span(handoverwords.TEAM_ABOUT, look.MUTED), wrap=True))
        body = QHBoxLayout()
        body.setSpacing(10)
        box.addLayout(body, 1)
        handed = _hairline_card("Handover")
        self.text = handed.add(text_box(written, read_only=True, accent=accent), 1)
        body.addWidget(handed, 11)
        side = QVBoxLayout()
        side.setSpacing(10)
        body.addLayout(side, 9)
        lined = _hairline_card("Line-up", "the lead's suggestion" if suggested else "as it was: the lead suggested none")
        self.lineup = lined.add(text_box(lineup, read_only=False, accent=accent), 1)
        side.addWidget(lined, 1)
        capped = _hairline_card("Context")
        self.cap = capped.add(Choice(CAPS, team.cap or picks.default_cap(), accent, CAP_SHORT))
        self.cap_words = capped.add(label("", wrap=True))
        side.addWidget(capped)
        self.preview = label("")
        side.addWidget(self.preview)
        self.warning = label("", wrap=True)
        self.warning.hide()
        box.addWidget(self.warning)
        box.addWidget(_divider())
        foot = QHBoxLayout()
        foot.setContentsMargins(0, 4, 0, 0)
        foot.setSpacing(8)
        foot.addWidget(label(keys_html(HINT)))
        foot.addStretch(1)
        self.cancel_btn = self._button("Cancel", accent, primary=False)
        self.cancel_btn.clicked.connect(self.reject)
        self.start_btn = self._button("Start new team  Ctrl+S", accent, primary=True)
        self.start_btn.clicked.connect(self.start)
        foot.addWidget(self.cancel_btn)
        foot.addWidget(self.start_btn)
        box.addLayout(foot)
        self.setStyleSheet(f"QDialog {{ background:{look.GROUND}; }}")
        QWidget.setTabOrder(self.lineup, self.cap)
        QWidget.setTabOrder(self.cap, self.text)
        self.lineup.textChanged.connect(self.show_preview)
        self.cap.changed.connect(self.show_preview)
        QShortcut(QKeySequence("Ctrl+S"), self, self.start)
        self.finished.connect(self.closed)
        self.finished.connect(self.deleteLater)
        self.show_preview()

    def _button(self, text: str, accent: str, *, primary: bool) -> QPushButton:
        btn = QPushButton(text)
        btn.setFont(look.ui_font(9, bold=primary))
        btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        if primary:
            btn.setStyleSheet(
                f"QPushButton {{ color:{look.GROUND}; background:{accent}; border:1px solid {accent};"
                f" border-radius:{look.RADIUS_SMALL}px; padding:5px 14px; font-weight:600; }}"
                f"QPushButton:hover {{ background:{look.TEXT}; border-color:{look.TEXT}; }}"
            )
        else:
            btn.setStyleSheet(
                f"QPushButton {{ color:{look.TEXT}; background:{look.RAISED}; border:1px solid {look.LINE};"
                f" border-radius:{look.RADIUS_SMALL}px; padding:5px 12px; }}"
                f"QPushButton:hover {{ background:{look.LIFTED}; border-color:{look.MUTED}; }}"
            )
        return btn

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self.lineup.setFocus()  # the line-up is the part to change

    def members(self) -> list[teams.Member]:
        """The line-up's members, the lead left out (it goes on as it was)."""
        lead = self.team.lead.name if self.team.lead is not None else teams.LEAD
        return [m for m in teams.parse_members(self.lineup.toPlainText()) if m.name != lead]

    def problems(self) -> list[str]:
        return handoverwords.lineup_problems(self.team, self.members())

    def show_preview(self) -> None:
        chosen = self.cap.value
        self.cap_words.setText(look.span(handoverwords.cap_words(chosen), look.MUTED))
        parts = handoverwords.lineup_parts(self.members(), picks.cap_tokens(chosen), self.problems())
        self.preview.setText(parts_html(parts).replace("\n", "<br>"))
        if not self.problems():
            self.warning.hide()  # what a Ctrl+S said it needed, given since

    def start(self) -> None:
        """Ctrl+S: the new generation, unless its line-up still needs something (said here; it stays)."""
        problems = self.problems()
        if problems:
            self.warning.setText(look.span("The new team needs " + "; ".join(problems) + ".", look.AMBER))
            self.warning.show()
            return
        self.answer(("\n".join(m.line() for m in self.members()), self.cap.value))

    def answer(self, given: tuple[str, str] | None) -> None:
        if self.answered:
            return
        self.answered = True
        if given is not None:
            self.accept()
        self.then(given)

    def closed(self) -> None:
        """Esc, or closed by its window's button: not now (then with None), unless it was answered."""
        self.answer(None)
