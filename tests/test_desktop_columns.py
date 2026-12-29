"""The classic window's columns over a window made narrower and wide again (desktop/columns.py). Skipped without
the desktop extra."""

import importlib
import os

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QLabel
from test_desktop_main import (
    qapp,  # noqa: F401  (a fixture)
    read,
    window,  # noqa: F401  (a fixture)
    world,  # noqa: F401  (a fixture)
)


def later(ms: int) -> None:
    """Waits ms, and as long again as a turn takes to come (0, or what tests/late_turns.py makes of it): the columns
    are kept on a turn after Qt's layout."""
    turn = QTimer()
    turn.setInterval(0)
    QTest.qWait(ms + turn.interval())


@pytest.fixture
def shown(qapp, window):  # noqa: F811
    opened = window(width=1660, view=None)
    read(qapp, opened)
    later(50)
    return opened


def widths(shown) -> dict[str, int]:
    return {name: dock.width() for name, dock in shown.docks.items() if dock.isVisible()}


def wide(shown, *ways: int) -> dict[str, int]:
    for way in ways:
        shown.resize(way, 950)
        later(20)
    assert shown.width() == ways[-1]
    return widths(shown)


def test_the_list_has_its_width_back_when_the_window_grows_again(shown):
    was = widths(shown)
    assert wide(shown, 1130)["Sessions"] < was["Sessions"]
    assert wide(shown, 1660) == was
    assert wide(shown, 1400, 1000, 1250, 1130, 1660) == was  # nor does it creep, however often
    wider = wide(shown, 1130, 1920)  # past what it was: the panels on the right have the rest, as before
    assert wider["Sessions"] == was["Sessions"] and wider["Teams"] == was["Teams"] + 260
    assert wide(shown, 1660) == was


def test_on_the_way_back_the_panels_grow_evenly_and_never_jump(shown):
    was = widths(shown)
    before = wide(shown, 1130)
    for way in range(1140, 1661, 20):
        now = wide(shown, way)
        assert 0 <= now["Sessions"] - before["Sessions"] <= 20 and now["Teams"] >= before["Teams"]
        before = now
    assert before == was or wide(shown, 1660) == was


def test_in_a_very_wide_window_the_list_grows_as_qt_lets_it_and_never_goes_back(shown, monkeypatch):
    """Held to the width it had, it went 880, 1029, 880 at each step, and had no more room in a window of 5,000."""
    was, ways, seen = widths(shown), range(1700, 3101, 100), []
    fit = type(shown.table).fit
    with monkeypatch.context() as noted:
        noted.setattr(type(shown.table), "fit", lambda table, *more: (seen.append(table.width()), fit(table, *more))[-1])
        ours = [wide(shown, way) for way in ways]
    assert seen == sorted(seen) and ours[-1]["Sessions"] > was["Sessions"] + 100
    assert wide(shown, 2600, 2100, 1660) == was
    shown.columns.resized = lambda: None  # Qt alone
    assert [wide(shown, way) for way in ways] == ours


def test_the_line_of_keys_ends_in_dots_where_it_has_no_room(shown):
    line = shown.hint
    assert not line.is_cut
    wide(shown, 1000)
    assert line.is_cut and QLabel.text(line).endswith("…")
    wide(shown, 1660)
    assert QLabel.text(line) == line.text()


def drag(shown, by: int) -> None:
    """The line between the list and the panels right of it, dragged with the pointer."""
    dock = shown.docks["Sessions"]
    at = dock.mapTo(shown, QPoint(dock.width() + 1, dock.height() // 2))
    QTest.mousePress(shown, Qt.MouseButton.LeftButton, pos=at)
    QTest.mouseMove(shown, at + QPoint(by, 0))
    later(50)
    QTest.mouseRelease(shown, Qt.MouseButton.LeftButton, pos=at + QPoint(by, 0))
    later(50)


def test_a_width_given_by_hand_is_the_one_it_goes_back_to(shown):
    was = widths(shown)
    drag(shown, -120)
    yours = widths(shown)
    # Qt takes some of it from the left column where that has room to spare, as after midnight, with no tokens yet today.
    assert yours["Teams"] == was["Teams"] + 120
    assert yours["Sessions"] + yours["Projects"] == was["Sessions"] + was["Projects"] - 120
    wide(shown, 1130)
    assert wide(shown, 1660) == yours


def test_a_panel_closed_or_shown_again_starts_from_the_widths_it_leaves(shown):
    for name in ("Teams", "Preview"):
        shown.docks[name].hide()
    later(50)
    alone = widths(shown)
    assert "Teams" not in alone
    wide(shown, 1130)
    assert wide(shown, 1660) == alone
    for name in ("Teams", "Preview"):
        shown.docks[name].show()
    later(50)
    again = widths(shown)
    assert wide(shown, 1130, 1660) == again


def test_the_canvas_window_has_no_columns_to_keep(qapp, window):  # noqa: F811
    opened = window(width=1660, view=None, workspace="canvas")
    read(qapp, opened)
    opened.resize(1130, 950)
    opened.resize(1660, 950)
    later(20)
    assert opened.columns.yours is None
