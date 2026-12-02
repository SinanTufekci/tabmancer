"""The conversation lanes' fonts: words in the UI family (Segoe UI Variable), times in the monospace."""

import os
from datetime import timedelta

import pytest

pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QPainter
from test_desktop_conversation import COLOURS, TEAM, TODAY, lanes, msg, qapp, today  # noqa: F401  (fixtures and helpers)

from tabmancer.desktop import conversation, look


@pytest.fixture
def drawn(monkeypatch):
    """What the lanes draw as text: (the text, the family it is in), for each paint."""
    seen: list[tuple[str, str]] = []

    class Spy(QPainter):
        def drawText(self, *args):
            seen.append((str(args[-1]), self.font().family()))
            return super().drawText(*args)

    monkeypatch.setattr(conversation, "QPainter", Spy)
    return seen


def family_of(seen, text):
    return next(family for words, family in seen if text in words)


def test_the_lanes_words_are_in_the_ui_family_and_their_times_in_mono(lanes, drawn):  # noqa: F811
    shown = lanes()
    before = TODAY - timedelta(days=1)
    shown.set(TEAM, [msg(0, "lead", "api", "check the build", at=before), msg(1, "api", "lead", "built it")],
              None, COLOURS)
    shown.grab()
    ui, mono = look.ui_family(), look.mono_family()
    assert family_of(drawn, "check the build") == ui and family_of(drawn, "built it") == ui
    assert family_of(drawn, "lead") == ui and family_of(drawn, "api") == ui  # a lane's name, over its lane
    assert family_of(drawn, "10:00") == mono
    day = next(words for words, _ in drawn if "──" in words)
    assert family_of(drawn, day) == ui  # a day's line


def test_an_empty_lane_says_so_in_the_ui_family_and_a_row_tip_has_its_time_in_mono(lanes, drawn):  # noqa: F811
    shown = lanes()
    shown.grab()
    assert family_of(drawn, "Reading the team") == look.ui_family()
    shown.set(TEAM, [msg(0, "lead", "api", "hello")], None, COLOURS)
    tip = shown.words_at(shown.rows[0].top - shown.verticalScrollBar().value() + 10)
    assert f"font-family:'{look.mono_family()}'" in tip and "10:00" in tip and "hello" in tip
