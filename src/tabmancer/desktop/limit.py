"""c in the window: the sessions stopped at a usage limit, and what becomes of the ticked ones, as the terminal
dashboard's c dialog asks it (LimitDialog: a heading, the plan and the other accounts, a row for each stopped
session biggest context first, what going on costs on another account, where it sends a conversation that ran
on another organisation, the ways on, and the keys). Its words and rules are limitwords.py's, one copy with
the terminal's (limitwords.ask, ways, first_way, pick_refusal).

acts: whether this window holds the actor lock. The one that acts offers every way, as the terminal's does; a
window that only watches (another dashboard acts) offers no "when the limit lifts" and no "do not continue
them by themselves": only the dashboard that acts carries those out, and the dialog says where
(limitwords.NOT_HERE). What the answer does is the engine's (Engine.choose), as in the terminal."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QDialog, QFrame, QHBoxLayout, QPushButton, QVBoxLayout, QWidget

from .. import limitwords
from . import look
from .clisettings import PickRow, Row, parts_html
from .formparts import Listed, fit_height, keys_html
from .handover import label

TICKED, UNTICKED = "[x] ", "[ ] "
LIST_BOX = f"background:{look.CARD}; border:1px solid {look.LINE}; border-radius:{look.RADIUS}px;"
DOES = {"lift": "Continue {}when it lifts", "now": "Continue {}now", "handover": "Hand {}over", "off": "Leave {}waiting"}
SESSIONS, WAYS = "sessions", "ways"  # where ↑↓ and Space go: Tab moves between them


def _divider() -> QFrame:
    line = QFrame()
    line.setFixedHeight(1)
    line.setStyleSheet(f"background:{look.LINE}; border:none;")
    return line


def _plan_html(plan: str) -> str:
    """Render limitwords.plan_parts as crisp RichText HTML preserving exact text & line breaks."""
    return "<br>".join(
        "".join(look.span(words, style, mono=(look.an_email(words) or words.endswith("%")))
                for words, style in line)
        for line in limitwords.plan_parts(plan)
    )


def title_html(count: int, when: str) -> str:
    """'Stopped at a usage limit  2 sessions · it lifts at 16:00', as the terminal's title() sets it."""
    words, *about = limitwords.title_words(count, when)
    return look.span(words, f"bold {look.TEXT}") + "".join(
        look.span("  " if at == 0 else " · ", look.MUTED) + look.span(piece, look.MUTED) for at, piece in enumerate(about))


class LimitDialog(QDialog):
    """↑↓ pick a session or a way, Space (or a click on a session) ticks it, Tab moves between the sessions and
    the ways, Enter (or a double click on a way) chooses the picked way for the ticked ones (chosen: the way's
    id and the ticked ids, once), Esc chooses nothing. Every session starts ticked; the picked way starts as
    limitwords.first_way has it. Window-modal and never waited on (open(), not exec())."""

    chosen = Signal(str, list)

    def __init__(self, parent: QWidget, asked: limitwords.Ask, accent: str, acts: bool = False,
                 types: bool = False) -> None:
        super().__init__(parent)
        self.asked, self.accent, self.acts = asked, accent, acts
        self.answered = False
        self.sessions = limitwords.biggest(asked.stopped)
        self.ticked = [s.session_id for s in self.sessions]
        self.ways = limitwords.ways(asked.when, asked.room, asked.armed, bool(asked.away), acts, types)
        self.way = limitwords.first_way([way for way, _ in self.ways], bool(asked.away))
        self.at, self.place = 0, WAYS
        self.setWindowTitle(limitwords.title_words(len(asked.stopped), asked.when)[0])
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.setMinimumWidth(760)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)  # the keys are the dialog's: nothing in it takes the focus
        box = QVBoxLayout(self)
        box.setContentsMargins(18, 14, 18, 12)
        box.setSpacing(8)
        box.addWidget(label(title_html(len(asked.stopped), asked.when), wrap=True))
        self.plan_card = QFrame()
        self.plan_card.setObjectName("planCard")
        plan_accent = look.GREEN if asked.room else look.AMBER
        self.plan_card.setStyleSheet(
            f"QFrame#planCard {{ background:{look.CARD}; border:1px solid {look.LINE};"
            f" border-left:3px solid {plan_accent}; border-radius:{look.RADIUS}px; }}"
        )
        plan_box = QVBoxLayout(self.plan_card)
        plan_box.setContentsMargins(10, 6, 10, 6)
        plan_box.setSpacing(0)
        self.plan = label(_plan_html(asked.plan), wrap=True)
        plan_box.addWidget(self.plan)
        self.plan_card.setVisible(bool(asked.plan))
        box.addWidget(self.plan_card)
        self.session_rows = self.rows(box, len(self.sessions), self.click_session, scrolls=True)
        self.cost = label("", wrap=True)
        box.addWidget(self.cost)
        self.away = label("", wrap=True)
        box.addWidget(self.away)
        self.way_rows = self.rows(box, len(self.ways), self.click_way, pick=True)
        self.not_here = label(look.span(limitwords.NOT_HERE, look.MUTED), wrap=True)
        self.not_here.setVisible(not acts)
        box.addWidget(self.not_here)
        self.note = label("", wrap=True)
        box.addWidget(self.note)
        box.addWidget(_divider())
        foot = QHBoxLayout()
        foot.setContentsMargins(0, 4, 0, 0)
        foot.setSpacing(8)
        foot.addWidget(label(keys_html(limitwords.KEY_PAIRS)))
        foot.addStretch(1)
        self.cancel_btn = self._button("Cancel", primary=False)
        self.cancel_btn.clicked.connect(self.reject)
        self.confirm_btn = self._button("", primary=True)  # what it says: draw
        self.confirm_btn.clicked.connect(lambda: self.choose_way())
        foot.addWidget(self.cancel_btn)
        foot.addWidget(self.confirm_btn)
        box.addLayout(foot)
        self.setStyleSheet(
            f"QDialog {{ background:{look.GROUND}; }}"
            f"QFrame#listed {{ {LIST_BOX} }}"
        )
        self.finished.connect(self.deleteLater)
        fit_height(self, self.listed)  # its picked row's lines whole at its smallest, and never off its screen
        self.draw()

    def _button(self, text: str, *, primary: bool) -> QPushButton:
        btn = QPushButton(text)
        btn.setFont(look.ui_font(9, bold=primary))
        btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setStyleSheet(look.button_qss("primary" if primary else "secondary", self.accent,
                                          pad="5px 14px" if primary else "5px 12px"))
        return btn

    def rows(self, box: QVBoxLayout, count: int, click, pick: bool = False, scrolls: bool = False) -> list[Row]:
        listed = QFrame()
        if not scrolls:
            listed.setObjectName("listed")
        lines = QVBoxLayout(listed)
        lines.setContentsMargins(0, 4, 0, 4)
        lines.setSpacing(2)
        made: list[Row] = []
        for at in range(count):
            if pick:
                picked = PickRow(at)
                picked.chosen.connect(self.choose_way)
                row: Row = picked
            else:
                row = Row(at)
            row.clicked.connect(click)
            lines.addWidget(row)
            made.append(row)
        if scrolls:
            self.listed = Listed(listed, LIST_BOX)
            box.addWidget(self.listed)
        else:
            box.addWidget(listed)
        return made

    def draw(self) -> None:
        """Each row as the terminal's dialog words it, the picked one lit; the cost and the other organisation
        for the ticked ones."""
        for at, (session, row) in enumerate(zip(self.sessions, self.session_rows, strict=True)):
            mark = TICKED if session.session_id in self.ticked else UNTICKED
            row.setText(look.span(mark, look.TEXT) + parts_html(limitwords.line_parts(session)))
            here = self.place == SESSIONS and at == self.at
            self.light(row, here)
            if here:
                self.listed.ensureWidgetVisible(row, 0, 0)
        for at, ((_, parts), row) in enumerate(zip(self.ways, self.way_rows, strict=True)):
            row.setText(parts_html(parts))
            self.light(row, at == self.way, self.place == WAYS)
        does = DOES[self.ways[self.way][0]].format(f"{len(self.ticked)} " if self.ticked else "")
        self.confirm_btn.setText(f"{does}  Enter")
        cost = limitwords.cost_parts(limitwords.ticked_total(self.asked.stopped, self.ticked))
        self.cost.setText(parts_html([(words, style or look.MUTED) for words, style in cost]))
        self.cost.setVisible(bool(cost))
        away = limitwords.away_parts(self.ticked, self.asked.away, self.asked.where)
        self.away.setText(parts_html(away))
        self.away.setVisible(bool(away))

    def light(self, row: Row, picked: bool, here: bool = True) -> None:
        edge = (self.accent if here else look.EDGE_STRONG) if picked else "transparent"
        ground = look.RAISED if picked else "transparent"
        row.setStyleSheet(f"background:{ground}; border-left:2px solid {edge};")

    def click_session(self, at: int) -> None:
        self.place, self.at = SESSIONS, at
        self.tick()

    def click_way(self, at: int) -> None:
        self.place, self.way = WAYS, at
        self.draw()

    def tick(self) -> None:
        sid = self.sessions[self.at].session_id
        self.ticked = [s for s in self.ticked if s != sid] if sid in self.ticked else \
            [s.session_id for s in self.sessions if s.session_id in {*self.ticked, sid}]
        self.note.setText("")
        self.draw()

    def step(self, by: int) -> None:
        if self.place == SESSIONS and self.sessions:
            self.at = (self.at + by) % len(self.sessions)
        else:
            self.way = (self.way + by) % len(self.ways)
        self.draw()

    def switch(self) -> None:
        self.place = WAYS if self.place == SESSIONS or not self.sessions else SESSIONS
        self.draw()

    def choose_way(self, at: int | None = None) -> None:
        """The picked way (or the one double-clicked) for the ticked ones; with none ticked, it says to tick one
        first and stays open (limitwords.pick_refusal)."""
        if self.answered:
            return
        if at is not None:
            self.way = at
        way = self.ways[self.way][0]
        refused = limitwords.pick_refusal(self.ticked, way)
        if refused is not None:
            self.note.setText(look.span(refused.words, look.AMBER))
            self.draw()
            return
        self.answered = True
        self.accept()
        self.chosen.emit(way, list(self.ticked))

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key = event.key()
        if key == Qt.Key.Key_Up:
            self.step(-1)
        elif key == Qt.Key.Key_Down:
            self.step(1)
        elif key == Qt.Key.Key_Space and self.place == SESSIONS:
            self.tick()
        elif key in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab):
            self.switch()
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.choose_way()
        else:
            super().keyPressEvent(event)  # Esc: rejected, nothing chosen

    def focusNextPrevChild(self, forward: bool) -> bool:
        return False  # Tab is the dialog's own key: between the sessions and the ways
