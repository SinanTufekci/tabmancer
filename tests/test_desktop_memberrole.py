"""What a member is told, in the window (desktop/memberrole.py): the whole role and its first message, any other of the
team by its face or the arrows, and the words to take."""

from __future__ import annotations

import importlib
import os

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSize, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from tabmancer import teamforms, teams
from tabmancer.desktop import house, memberrole

K = Qt.Key
LINES = "lead: plans @opus\napi: the endpoints [src/api] @sonnet @high\nreview: reads the changes"


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-tests"])


@pytest.fixture
def world(qapp, monkeypatch, tmp_path):
    """make(who, lines): the window on a made-up team."""
    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path / "config"))
    monkeypatch.setattr(house, "screen_room", lambda _w: QSize(1600, 900))
    parent = QWidget()
    parent.resize(1600, 900)
    parent.show()

    def make(who: str, lines: str = LINES, **how) -> memberrole.RoleDialog:
        team = teams.new_team("shop", str(tmp_path), "Build it", teams.parse_members(lines, lead_ok=True), **how)
        shown = memberrole.RoleDialog(parent, team, next(m for m in team.members if m.name == who))
        shown.open()
        shown.activateWindow()
        qapp.processEvents()
        return shown

    yield make
    parent.close()


def test_it_says_the_whole_role_and_the_first_message(world):
    shown = world("lead")
    said = teamforms.role_words(shown.team, shown.team.members[0])
    text = shown.role.toPlainText()
    assert shown.windowTitle() == "What shop-lead is told"
    flat = " ".join(text.split())
    for words in said.role.split(". "):
        assert words.split()[-1] in flat
    assert " ".join(said.first.split()) in flat and "its first message" in text
    assert "first message" in shown.now.text()
    shown.reject()


def test_the_arrows_and_a_click_take_another_member(world):
    shown = world("api")
    assert "comes from shop-lead" in shown.now.text()
    assert shown.one.about == "Claude Code · sonnet · high  ·  owns src/api"
    QTest.keyClick(shown.role, K.Key_Right)
    assert shown.heads.who == "review" and "What shop-review is told" == shown.windowTitle()
    assert "a reviewer" in shown.one.about
    QTest.keyClick(shown.role, K.Key_Right)
    assert shown.heads.who == "lead"
    api = next(r for m, r in shown.heads.places() if m.name == "api")
    QTest.mouseClick(shown.heads, Qt.MouseButton.LeftButton, pos=api.center().toPoint())
    assert shown.heads.who == "api" and "the endpoints" in shown.role.toPlainText()
    shown.reject()


def test_copy_takes_the_role_word_for_word(world):
    shown = world("api")
    QTest.keyClick(shown.role, K.Key_C, Qt.KeyboardModifier.ControlModifier)
    assert QApplication.clipboard().text() == teams.role(shown.team, shown.team.members[1])
    shown.role.find("the endpoints")
    QTest.keyClick(shown.role, K.Key_C, Qt.KeyboardModifier.ControlModifier)
    assert QApplication.clipboard().text() == "the endpoints" and "marked" in shown.now.text()
    shown.reject()


@pytest.mark.parametrize("how", [(K.Key_Escape,), (K.Key_Return,), (K.Key_G, Qt.KeyboardModifier.ControlModifier)])
def test_each_of_its_keys_closes_it(world, how):
    shown = world("api")
    QTest.keyClick(shown.role, *how)
    assert not shown.isVisible()


def test_a_large_team_stands_in_two_lines_and_one_alone_shows_no_team(world):
    lines = "lead: plans\n" + "\n".join(f"member-with-a-name-{i}: part {i}" for i in range(12))
    shown = world("member-with-a-name-3", lines)
    spots = [r for _, r in shown.heads.places()]
    assert len(spots) == 13 and not any(a.intersects(b) for i, a in enumerate(spots) for b in spots[i + 1:])
    assert shown.heads.height() >= spots[-1].bottom() and spots[10].right() <= shown.heads.width()
    shown.reject()
    alone = world("api", "api: all of it", peers=True)
    assert not alone.heads.isVisible() and "all of it" in alone.role.toPlainText()
    alone.reject()


@pytest.mark.parametrize("high", [900, 632, 600])
def test_on_a_low_screen_the_text_gives_way_and_nothing_is_cut(world, monkeypatch, high):
    monkeypatch.setattr(house, "screen_room", lambda _w: QSize(1264, high))
    shown = world("m3", "lead: plans\n" + "\n".join(f"m{i}: part {i}" for i in range(12)))  # its faces stand in two lines
    assert shown.height() <= high and shown.layout().totalMinimumHeightForWidth(shown.width()) <= shown.height()
    card = shown.role.parentWidget()
    assert shown.role.geometry().bottom() < card.height() and shown.role.height() >= 90
    assert shown.role.minimumHeight() == 310 if high == 900 else shown.role.minimumHeight() < 310
    shown.reject()
