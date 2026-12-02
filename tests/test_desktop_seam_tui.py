"""The terminal dashboard's part of test_desktop_seam.py: it needs the terminal extra (skipped without it)."""

from __future__ import annotations

import importlib
import os
import re
import time

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

import test_desktop_seam
from conftest import wait_until
from test_desktop_seam import WAIT_SECONDS, press, read

from tabmancer import actor, demo, marks
from tabmancer import viewmodel as VM
from tabmancer.app import SessionPicker
from tabmancer.desktop import main
from tabmancer.desktop.table import PARTS
from tabmancer.rowwords import COLUMNS, HEADING, STAR, title_room

qapp = test_desktop_seam.qapp  # test_desktop_seam.py's fixture
side_by_side = test_desktop_seam.side_by_side  # test_desktop_seam.py's fixture


TIMES = re.compile(r"\b\d+h\d{2}m\b|\b\d+[dhms]\b")  # "3m" then "4m": the two read a moment apart


TURNING = re.compile(f"[{re.escape(STAR)}]")  # a member at work's star, in the frame of the moment it was drawn


# soon as its condition holds, however late the terminal's poll threads land with other suites running beside
WIDENINGS = 20  # the window resized toward the terminal's cells at most this often (the panels beside take a share)


def as_wide_as(qapp, shown, table, cells: int) -> None:
    """The window's table as many of the terminal's cells wide as its list (the same rowwords.title_room):
    a runner's monospace font measures its own, so the window is sized by cells, not pixels (a team's
    members are cut to the room there is: '! tes…  +2' where the terminal names all four)."""
    want = title_room(cells, False)
    for _ in range(WIDENINGS):
        qapp.processEvents()
        if (table.width_now, table.model_shown) == want:
            return
        space = table.cells.cell()  # one of the terminal's cells, as the window's title font has them
        have = int((table.viewport().width() - spare(table, space)) // space)
        shown.resize(shown.width() + (cells - have) * space, shown.height())
    raise AssertionError(f"the window's table never had the terminal's room {want}: "
                         f"{(table.width_now, table.model_shown)}")


def spare(table, cell: float) -> float:
    """The room the window's columns take beyond the terminal's one cell either side (Table.fit)."""
    from tabmancer.desktop import table as drawn

    return len(COLUMNS) * 2 * (drawn.PAD - cell) + 2 * drawn.PILL_PAD + drawn.FIRST + 2 * drawn.BAND_IN


def tui_keys(app) -> list[str]:
    return [row.key.value for row in app.table.ordered_rows]


async def cursor_on(pilot, app, key: str) -> None:
    deadline = time.monotonic() + WAIT_SECONDS
    while True:
        app.table.move_cursor(row=tui_keys(app).index(key))
        await pilot.pause(0.05)
        if app.cursor_key() == key:
            return
        assert time.monotonic() < deadline, f"the cursor never stayed on {key!r}"


def tui_words(app, key: str) -> list[str]:
    return [getattr(cell, "plain", str(cell)) for cell in app.table.get_row(key)]


def window_words(table, key: str) -> list[str]:
    row = table.keys.index(key)
    return ["".join(words for words, _style in table.grid.item(row, column).data(PARTS) or [])
            for column in range(len(COLUMNS))]


def same_words(theirs: list[str], ours: list[str]) -> bool:
    """A row's words, the title as far as both have room for it, the times as read a moment apart."""

    def plain(words: str) -> str:
        return TURNING.sub("*", TIMES.sub("·", " ".join(words.split())))

    for column, (one, other) in enumerate(zip(theirs, ours, strict=True)):
        one, other = plain(one), plain(other)
        if COLUMNS[column] == "title":
            one, other = one.rstrip("…"), other.rstrip("…")
            if not (one.startswith(other) or other.startswith(one)):
                return False
        elif one != other:
            return False
    return True


def rows_differ(app, table) -> str:
    """Where the two lists differ, or "" where they agree, row for row."""
    if tui_keys(app) != table.keys:
        return f"the rows differ: the terminal's {tui_keys(app)!r}, the window's {table.keys!r}"
    for key in table.keys:
        if not same_words(tui_words(app, key), window_words(table, key)):
            return (f"row {key!r} differs: the terminal's {tui_words(app, key)!r}, "
                    f"the window's {window_words(table, key)!r}")
    return ""


async def rows_agree(pilot, qapp, app, table) -> None:
    """The two lists, row for row, in the same words, once both have read what the other has (a team's
    members resting, say: the terminal's own poll of its teams lands a moment after its first rows). Each
    side goes on meanwhile: the terminal's loop, and the window's events."""
    deadline = time.monotonic() + WAIT_SECONDS
    while differs := rows_differ(app, table):
        assert time.monotonic() < deadline, differs
        qapp.processEvents()
        await pilot.pause(0.05)


async def test_pins_and_hides_cross_within_a_poll_and_the_lock_stays_with_the_terminal(qapp, side_by_side):
    window, claims = side_by_side
    app = SessionPicker(days=14)
    async with app.run_test(size=(200, 50)) as pilot:
        await wait_until(pilot, lambda: len(app.sessions) >= len(demo.SESSIONS), "the terminal's first rows",
                         WAIT_SECONDS)
        assert app.engine.state.acts and actor.holds() and claims == [False]  # the terminal's, at its start
        shown = window()
        read(qapp, shown)
        assert shown.selected == shown.preselected == app.selected == app.preselected != set()  # the same ticks
        assert shown.bit_line.text() == f"Hi! {len(app.preselected)} were open when you shut down."
        shown.show_bit()  # after its hello
        assert shown.bit_line.text() == main.ACTS_THERE
        app.selected = set()  # f and x take the ticked ones: unticked in both, they take the one picked
        shown.selected = set()
        shown.show_ticked()
        login = next(s.session_id for s in shown.snap.sessions.values() if s.title == "Fix the login redirect loop")
        docs = next(s.session_id for s in shown.snap.sessions.values() if s.title == "Rewrite the getting-started guide")

        assert shown.board.reveal(login)
        press(shown, "f")  # pinned in the window...
        assert login in shown.snap.pinned and login not in app.marks.pinned
        app.apply_live_updates({})  # ...shows in the terminal at its next poll
        assert login in app.marks.pinned and tui_keys(app).index(login) < tui_keys(app).index(f"{HEADING}rest")

        await cursor_on(pilot, app, docs)
        await pilot.press("x")  # hidden in the terminal...
        assert docs not in tui_keys(app) and docs not in shown.snap.hidden
        read(qapp, shown)  # ...gone from the window at its next poll
        assert docs in shown.snap.hidden and docs not in shown.board.cards

        await cursor_on(pilot, app, login)
        await pilot.press("f")  # unpinned in the terminal: the window follows
        read(qapp, shown)
        assert login not in shown.snap.pinned and not shown.board.cards[login].pinned
        assert shown.board.reveal(login)
        press(shown, "x")  # hidden in the window: the terminal follows
        app.apply_live_updates({})
        assert login not in tui_keys(app)
        assert marks.Marks.load() == marks.Marks(hidden={docs, login}) == app.marks

        for key in ("Enter", "M", "x", "X", "f", "m", "j"):  # whatever the window does, the lock stays put
            press(shown, key)
        shown.settle()
        assert claims == [False] and actor.holds() and app.engine.state.acts


async def test_the_windows_table_lists_the_terminals_rows_row_for_row(qapp, side_by_side, monkeypatch):
    monkeypatch.setattr(VM, "team_rested", lambda *_: {})  # the terminal is frozen: it never says "waiting for team"
    window, _claims = side_by_side
    app = SessionPicker(days=14)
    async with app.run_test(size=(280, 50)) as pilot:  # room for the Model column beside the sidebar and preview
        await wait_until(pilot, lambda: len(app.sessions) >= len(demo.SESSIONS), "the terminal's first rows",
                         WAIT_SECONDS)
        shown = window(1700)
        shown.table.by_state = False  # the terminal's order and team rows (the window sorts OPEN NOW by state)
        read(qapp, shown)
        assert shown.selected == app.selected == app.preselected != set()  # open at the made-up shutdown: ticked
        shown.set_view("table")
        table = shown.table
        as_wide_as(qapp, shown, table, app.table.size.width)  # its Model column too, whatever the font measures
        await rows_agree(pilot, qapp, app, table)
        assert any(key.startswith(HEADING) for key in table.keys) and app.model_shown and table.model_shown
        team = next(iter(shown.snap.team_states))
        await cursor_on(pilot, app, f"\x01{team}")
        folded = list(table.keys)
        await pilot.press("e")  # its members unfolded in the terminal, and in the window
        assert table.show_key(VM.TEAM_CARD + team)
        press(shown, "e")
        await rows_agree(pilot, qapp, app, table)
        assert len(table.keys) > len(folded)
