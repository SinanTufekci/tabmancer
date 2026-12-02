"""A team's messages in the Preview (desktop/history.py): newest first, a page at a time, more as the Preview is
scrolled to its end; and the drawer showing them under a team's members only. Skipped without the desktop extra
(pip install "tabmancer[desktop]")."""

import importlib
import os
from datetime import datetime, timedelta

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

from PySide6.QtWidgets import QApplication, QLabel, QScrollArea, QVBoxLayout, QWidget

from tabmancer import teams
from tabmancer.desktop import history, look

look.fonts_for_offscreen()
NOW = datetime(2026, 12, 2, 15, 30)


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-tests"])


def said(count: int, start: datetime = NOW - timedelta(hours=2)) -> list[teams.Message]:
    """count made-up messages a minute apart, oldest first (as a team keeps them)."""
    return [teams.Message(start + timedelta(minutes=n), "lead" if n % 2 else "api", "api" if n % 2 else "lead",
                          f"made-up message {n}") for n in range(count)]


def test_when_says_the_time_today_and_the_day_before():
    assert history.when(NOW.replace(hour=9, minute=5), NOW) == "09:05"
    assert history.when(datetime(2026, 12, 1, 14, 2), NOW) == "1 Dec 14:02"


def test_a_line_says_when_who_to_whom_and_the_summary_else_the_words_cut(qapp):
    colours = {"lead": "#ff0000", "api": "#00ff00"}
    long = teams.Message(NOW, "lead", "api", "word " * 60)
    line = history.line(long, colours, NOW)
    assert "15:30" in line and "#ff0000" in line and "#00ff00" in line and " → " in line
    plain = QLabel(line).text()
    assert "word word" in plain and "…" in line and history.ON_ITS_WAY.strip() not in line
    assert len(" ".join(long.text.split())) > history.MOST
    summed = teams.Message(NOW, "api", "lead", "the long words", summary="the summary", delivered=False)
    line = history.line(summed, {}, NOW)
    assert "the summary" in line and "the long words" not in line
    assert history.ON_ITS_WAY.strip() in line and look.MUTED in line  # not read yet: quieter, and says so
    assert history.line(teams.Message(NOW, "x", "y", "a\n  b\tc"), {}, NOW).count("a b c") == 1  # one line


def test_newest_first_a_page_and_more_until_none_are_left(qapp):
    shown = history.History()
    shown.set("shop", said(45), {}, NOW)
    text = shown.plain()
    assert text.startswith(f"{history.HEADING}  ·  {history.PAGE} of 45\n")
    lines = text.splitlines()[1:]
    assert len(lines) == history.PAGE and "made-up message 44" in lines[0] and "made-up message 25" in lines[-1]
    assert shown.more(NOW) and len(shown.plain().splitlines()) == 1 + 2 * history.PAGE
    assert shown.more(NOW) and shown.plain().startswith(f"{history.HEADING}  ·  45\n")  # all shown: the count
    assert len(shown.plain().splitlines()) == 1 + 45 and "made-up message 0" in shown.plain().splitlines()[-1]
    assert not shown.more(NOW)  # none left


def test_the_same_team_keeps_its_pages_another_starts_again_and_none_says_so(qapp):
    shown = history.History()
    shown.set("shop", said(45), {}, NOW)
    shown.more(NOW)
    shown.set("shop", said(46), {}, NOW)  # a reading later: one more message, the pages kept
    assert shown.plain().startswith(f"{history.HEADING}  ·  {2 * history.PAGE} of 46\n")
    shown.set("docs", said(3), {}, NOW)
    assert shown.shown == history.PAGE and shown.plain().startswith(f"{history.HEADING}  ·  3\n")
    shown.set("empty", [], {}, NOW)
    assert shown.plain() == f"{history.HEADING}\n{history.NONE_YET}"


def test_scrolled_to_its_end_more_come(qapp):
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    inside = QWidget()
    column = QVBoxLayout(inside)
    shown = history.History()
    column.addWidget(shown)
    scroll.setWidget(inside)
    scroll.resize(400, 200)
    shown.follow(scroll)
    shown.set("shop", said(45), {}, NOW)
    scroll.show()
    bar = scroll.verticalScrollBar()
    for _ in range(20):  # the layout settles over a few rounds
        qapp.processEvents()
    assert bar.maximum() > 0 and shown.shown == history.PAGE
    bar.setValue(bar.maximum() // 2)  # half way: nothing yet
    assert shown.shown == history.PAGE
    bar.setValue(bar.maximum())
    assert shown.shown == 2 * history.PAGE
    shown.hide()  # hidden (a session's card): scrolling there loads nothing
    qapp.processEvents()
    shown.set("shop", said(45), {}, NOW)
    before = shown.shown
    bar.setValue(0)
    bar.setValue(bar.maximum())
    assert shown.shown == before
    scroll.close()
