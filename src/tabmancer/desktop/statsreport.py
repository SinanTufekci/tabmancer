"""The stats' Report page: the report written for the period, each project under its colour (statshues), what is
open marked; or, with none yet, what it would be made of. Beside it how to have one written, and those written
before, each a click away. A report's figures are the ones in its own text, not today's."""

from __future__ import annotations

import html
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .. import report as reports
from .. import stats
from ..agy import TEAM_TAG
from ..sessions import Session, _shorten, folder_key
from ..tokens import Report, duration, human
from . import look
from .statshues import OTHERS, Colours, Stack
from .statslook import DIM, INK, LIGHT, NORMAL, QUIET, SEMI, SOFT, font

BODY = "#c9ccd3"
ABOUT = 6  # projects told of before there is a report
SESSIONS = 3  # of each
BEFORE = 12  # reports listed
UNITS = {"k": 1e3, "M": 1e6, "B": 1e9}
OPEN = re.compile(r"\**\s*(open|açık|offen|abierto|ouvert|aperto)\s*:?\s*\**\s*:?\s*(?=\S)", re.IGNORECASE)


@dataclass
class Acts:
    """What the page can ask of the window."""

    write: Callable[[], None]
    copy: Callable[[], None]
    show: Callable[[str], None]  # a report, by when it was written; "": the period's own again


def text(words: str, px: int = 13, colour: str = INK, weight=NORMAL, wrap: bool = False, rich: bool = False) -> QLabel:
    made = QLabel(words)
    made.setTextFormat(Qt.TextFormat.RichText if rich else Qt.TextFormat.PlainText)
    made.setFont(font(px, weight))
    made.setStyleSheet(f"color:{colour}; background:transparent; border:none;")
    if wrap:
        made.setWordWrap(True)
        made.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        made.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # the keys are the window's
    return made


def dot(colour: str, px: int = 9) -> QFrame:
    made = QFrame()
    made.setFixedSize(px, px)
    made.setStyleSheet(f"background:{colour}; border:none; border-radius:{px // 2}px;")
    return made


def rule() -> QFrame:
    made = QFrame()
    made.setFixedHeight(1)
    made.setStyleSheet(f"background:{look.SUBLINE}; border:none;")
    return made


def button(words: str, slot: Callable[[], None], strong: bool) -> QPushButton:
    made = QPushButton(words)
    made.setFont(font(13, SEMI))
    made.setCursor(Qt.CursorShape.PointingHandCursor)
    made.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    ground, ink, edge = (INK, look.GROUND, INK) if strong else ("transparent", INK, look.EDGE_STRONG)
    made.setStyleSheet(f"QPushButton {{ background:{ground}; color:{ink}; border:1px solid {edge};"
                       f" border-radius:{look.RADIUS_SMALL}px; padding:6px 14px; }}"
                       f"QPushButton:hover {{ border-color:{SOFT}; }}")
    made.clicked.connect(lambda _checked=False: slot())
    return made


def inline(words: str) -> str:
    """A line of the report's Markdown, its bold words brighter."""
    out = html.escape(words, quote=False)
    out = re.sub(r"\*\*(.+?)\*\*", rf'<span style="color:{INK}; font-weight:600">\1</span>', out)
    return re.sub(r"`(.+?)`", rf'<span style="color:{INK}">\1</span>', out)


def amount(words: str) -> float:
    """A figure as the table has it ("64.2M") as a number, for its bar's length."""
    found = re.fullmatch(r"([\d.,]+)\s*([kMB]?)", words.strip())
    try:
        return float(found[1].replace(",", "")) * UNITS.get(found[2], 1) if found else 0.0
    except ValueError:
        return 0.0


def figures(written: str, hues: dict[str, str]) -> QWidget | None:
    """The numbers table of a report's text: every project with its bar, all of them together last."""
    header, rows = reports.table_of(written)
    if not rows or len(header) != 5 or any(len(row) != 5 for row in rows):
        return None
    made = QWidget()
    grid = QGridLayout(made)
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setHorizontalSpacing(14)
    grid.setVerticalSpacing(5)
    right = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
    for column, head in enumerate(header):
        grid.addWidget(text(head, 12, DIM), 0, column + 1 + (column > 0), right if column else Qt.AlignmentFlag.AlignLeft)
    all_of_it = len(rows) - 1 if len(rows) > 1 else -1  # our table ends with the sum, in whatever language
    peak = max((amount(row[3]) for i, row in enumerate(rows) if i != all_of_it), default=0)
    at = 1
    for i, row in enumerate(rows):
        whole = i == all_of_it
        if whole:
            grid.addWidget(rule(), at, 0, 1, 7)
            at += 1
        else:
            hue = hues.get(row[0].casefold(), OTHERS)
            grid.addWidget(dot(hue), at, 0)
            grid.addWidget(Stack([(hue, 1.0)], amount(row[3]), peak, high=18, thick=8), at, 2)
        grid.addWidget(text(row[0], 13, INK, SEMI if whole else NORMAL), at, 1)
        for column, words in enumerate(row[1:], 3):
            grid.addWidget(text(words, 13, INK if whole or column == 5 else SOFT, SEMI if whole else NORMAL), at, column, right)
        at += 1
    grid.setColumnStretch(2, 1)
    return made


def told(written: str, hues: dict[str, str]) -> list[QWidget]:
    """The report's Markdown as the page writes it."""
    out: list[QWidget] = []
    table = figures(written, hues)
    lines = [line.strip() for line in written.splitlines()]
    bars = [i for i, line in enumerate(lines) if line.startswith("|")]
    last = bars[-1] if bars else -1  # where our table ends: it is drawn there, once
    first = last
    while first > 0 and lines[first - 1].startswith("|"):
        first -= 1
    for i, line in enumerate(lines):
        if not line:
            continue
        if line.startswith("|"):
            if table is not None and first <= i <= last:
                if i == last:
                    out.append(table)
            elif line.strip("|-: "):  # a table of the model's own: its words, a row a line
                out.append(text(inline("   ".join(cell.strip() for cell in line.strip("|").split("|"))), 13, BODY, wrap=True, rich=True))
        elif line.startswith("# "):
            out.append(text(line[2:].replace("**", ""), 24, INK, LIGHT, wrap=True))
        elif line.startswith("#"):
            name = line.lstrip("#").strip().replace("**", "")
            row = QWidget()
            box = QHBoxLayout(row)
            box.setContentsMargins(0, 14, 0, 0)
            box.setSpacing(10)
            if name.casefold() in hues:
                box.addWidget(dot(hues[name.casefold()], 11))
            box.addWidget(text(name, 16, INK, SEMI, wrap=True), 1)
            out.append(row)
        elif line.startswith(("- ", "* ")):
            left = OPEN.match(line[2:])
            row = QWidget()
            box = QHBoxLayout(row)
            box.setContentsMargins(21, 0, 0, 0)
            box.setSpacing(8)
            top = Qt.AlignmentFlag.AlignTop
            box.addWidget(text(left[1].lower(), 12, look.AMBER, SEMI) if left else text("·", 14, DIM), 0, top)
            rest = line[2:][left.end():] if left else line[2:]
            box.addWidget(text(inline(rest), 14, INK if left else BODY, wrap=True, rich=True), 1)
            out.append(row)
        elif line.startswith("_") and line.endswith("_"):
            out.append(text(line.strip("_"), 12, DIM, wrap=True))
        else:
            out.append(text(inline(line), 14, BODY, wrap=True, rich=True))
    return out


def called(session: Session) -> str:
    """A session's title; one of Antigravity or Codex in a team has its name in its first prompt."""
    tag = TEAM_TAG.match(session.first_prompt or "")
    return session.title or (tag[1] if tag else "") or _shorten(session.first_prompt or "untitled", 60)


def about(report: Report, sessions: dict[str, Session], colours: Colours, hues: dict[str, str]) -> list[QWidget]:
    """With no report yet: the projects it would tell of, and the figures it would have."""
    out: list[QWidget] = [text(span_words(report.first, report.last), 24, INK, LIGHT),
                          text("Nothing written yet. This is what a report would be about:", 14, SOFT)]
    rows = [row for row in stats.per_project(report, sessions) if row["tokens"].total]
    for row in rows[:ABOUT]:
        key = folder_key(row["folder"])
        named = QWidget()
        box = QVBoxLayout(named)
        box.setContentsMargins(0, 6, 0, 0)
        box.setSpacing(4)
        head = QHBoxLayout()
        head.setSpacing(10)
        head.addWidget(dot(colours.hue(key), 11))
        head.addWidget(text(row["project"], 15, INK, SEMI))
        many = f"{row['sessions']} session{'s' * (row['sessions'] != 1)}"
        head.addWidget(text(f"{many}, {duration(row['seconds'])} at work, {human(row['tokens'].total)}", 13, DIM))
        head.addStretch(1)
        box.addLayout(head)
        mine = sorted(reports.in_period([s for s in sessions.values() if folder_key(s.cwd) == key], report.first),
                      key=lambda s: s.last_active, reverse=True)
        if mine:
            line = " · ".join(called(s) for s in mine[:SESSIONS]) + (f" and {len(mine) - SESSIONS} more" if len(mine) > SESSIONS else "")
            under = text(line, 13, SOFT, wrap=True)
            under.setContentsMargins(21, 0, 0, 0)
            box.addWidget(under)
        out.append(named)
    if len(rows) > ABOUT:
        out.append(text(f"and {len(rows) - ABOUT} more project{'s' * (len(rows) - ABOUT != 1)}", 13, DIM))
    written = reports.numbers(report, sessions)
    table = figures(written, hues)
    if table is not None and rows:
        head = text("The figures it adds", 13, DIM)
        head.setContentsMargins(0, 12, 0, 0)
        out += [head, table, text(written.splitlines()[-1].strip("_"), 12, DIM, wrap=True)]
    return out


def span_words(first: date, last: date) -> str:
    return f"{first:%d %b} to {last:%d %b %Y}" if first.year == last.year else f"{first:%d %b %Y} to {last:%d %b %Y}"


def when(stamp: str, shape: str) -> str:
    try:
        return datetime.fromisoformat(stamp).strftime(shape)
    except ValueError:
        return stamp


class Written(QWidget):
    """A report written before, in the list: its days, of what, when it was written. A click opens it."""

    asked = Signal(str)

    def __init__(self, entry: dict, shown: bool, colours: Colours) -> None:
        super().__init__()
        self.entry = entry
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        days, _, folder = entry["period"].partition(":")
        box = QHBoxLayout(self)
        box.setContentsMargins(0, 4, 0, 4)
        box.setSpacing(9)
        if folder:
            box.addWidget(dot(colours.hue(folder_key(folder))))
        names = QVBoxLayout()
        names.setSpacing(1)
        try:
            span = span_words(date.fromisoformat(entry["first"]), date.fromisoformat(entry["last"]))
        except ValueError:
            span = f"{entry['first']} to {entry['last']}"
        names.addWidget(text(span, 13, INK if shown else SOFT, SEMI if shown else NORMAL))
        what = "all time" if days == "all" else f"{days} day{'s' * (days != '1')}"
        names.addWidget(text(f"{what}, {(colours.name(folder_key(folder)) or stats.project_name(folder)) if folder else 'all projects'}", 12, DIM))
        box.addLayout(names, 1)
        box.addWidget(text(when(entry["at"], "%d %b, %H:%M"), 12, DIM))
        self.setToolTip("Shown now" if shown else "Click: read it here")

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.asked.emit(self.entry["at"])
        else:
            event.ignore()


def report_page(entry: dict | None, current: bool, opened: bool, report: Report, sessions: dict[str, Session],
                colours: Colours, writing: bool, acts: Acts) -> QWidget:
    """entry: the one shown, the period's own or (opened) one picked from the list; current: nothing has been
    done since it was written."""
    page = QWidget()
    columns = QHBoxLayout(page)
    columns.setContentsMargins(0, 6, 0, 0)
    columns.setSpacing(56)
    left, right = QVBoxLayout(), QVBoxLayout()
    left.setSpacing(8)
    right.setSpacing(8)
    columns.addLayout(left, 7)
    columns.addLayout(right, 3)
    hues = {lane.name.casefold(): colours.hue(lane.key) for lane in reversed(colours.use.project_lanes) if lane.key}
    for widget in told(entry["text"], hues) if entry is not None else about(report, sessions, colours, hues):
        left.addWidget(widget)
    left.addStretch(1)

    period = "all time" if report.whole else f"these {report.days} days" if report.days != 1 else "today"
    buttons: list[QPushButton] = []
    if writing:
        right.addWidget(text(f"Claude ({reports.MODEL}) is writing it…", 16, INK, SEMI))
        right.addWidget(text("This takes about a minute. The other pages can be looked at meanwhile.", 13, SOFT, wrap=True))
    elif entry is not None:
        right.addWidget(text(f"Written {when(entry['at'], '%a %d %b, %H:%M')}", 16, INK, SEMI))
        if opened:
            right.addWidget(text("One of those written before.", 13, SOFT, wrap=True))
            buttons = [button("Copy it   c", acts.copy, True), button(f"Back to {period}", lambda: acts.show(""), False)]
        else:
            right.addWidget(text("Nothing has changed since." if current else "Sessions have changed since it was written.",
                                 13, SOFT if current else look.AMBER, wrap=True))
            buttons = [button("Copy it   c", acts.copy, current)]
            if not current:
                buttons.append(button("Write it again   r", acts.write, True))
    else:
        right.addWidget(text(f"A report on {period}", 16, INK, SEMI))
        right.addWidget(text("A few sentences on the period, then for each project what got done and what is still open. "
                             f"Claude ({reports.MODEL}) writes it in about a minute.", 13, SOFT, wrap=True))
        buttons = [button("Write it   r", acts.write, True)]
    if buttons:
        row = QHBoxLayout()
        row.setContentsMargins(0, 4, 0, 0)
        row.setSpacing(8)
        for one in buttons:
            row.addWidget(one)
        row.addStretch(1)
        right.addLayout(row)
    right.addSpacing(6)
    right.addWidget(text("It is one claude -p call on your plan, like an AI summary. Only what the session list shows is "
                         "sent: titles, prompts, last replies, summaries, file names. The report is saved as Markdown "
                         "in your Downloads folder.", 12, DIM, wrap=True))
    every = reports.every()
    if every:
        right.addSpacing(18)
        right.addWidget(text("Reports written", 13, DIM))
        for one in every[:BEFORE]:
            right.addWidget(rule())
            row = Written(one, entry is not None and one["at"] == entry["at"], colours)
            row.asked.connect(acts.show)
            right.addWidget(row)
        if len(every) > BEFORE:
            right.addWidget(text(f"and {len(every) - BEFORE} older", 12, QUIET))
    right.addStretch(1)
    return page
