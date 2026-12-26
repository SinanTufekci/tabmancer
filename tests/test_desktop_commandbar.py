"""Ctrl+K drawn anew (desktop/commandbar.py, desktop/commandwho.py): with nothing typed those that want the user stand first,
then what was run last, then every key; with words typed what they find stands in groups, the best one's group first;
a jump shows whom it goes to. What it runs is test_desktop_main.py's. Offscreen. Skipped without the desktop extra
(pip install "tabmancer[desktop]")."""

import importlib
import os

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

from datetime import datetime
from types import SimpleNamespace

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from tabmancer.commands import Command
from tabmancer.desktop import commandbar, look
from tabmancer.desktop.commandbar import COMMAND, CommandBar, Who, parts_typed
from tabmancer.desktop.commandwho import Told
from tabmancer.desktop.house import Veil
from tabmancer.sessions import INPUT_NEEDED, Exit, Session, Status

KEYS = [Command("key", words, f"{words} said", key, "Group") for key, words in
        (("u", "Show the stats"), ("n", "New session"), ("h", "Hand over"), ("X", "Show the hidden ones"))]
SHOP, SHOTS = Command("team", "shop", target="shop"), Command("session", "shots", target="s1", group="launch")
REFUNDS = Command("session", "Why do some refunds arrive twice?", target="s2", group="web-shop")


@pytest.fixture(scope="module")
def qapp():
    look.fonts_for_offscreen()
    return QApplication.instance() or QApplication(["tabmancer-tests"])


@pytest.fixture
def bar(qapp):
    window = QWidget()
    window.resize(1200, 800)
    window.show()
    made = CommandBar(window, look.ACCENT)
    made.window_under = window
    yield made
    made.close()
    window.close()
    window.deleteLater()


def groups(bar) -> dict[str, list[str]]:
    """The list as it is read: each title with the words of its rows."""
    out: dict[str, list[str]] = {}
    for at in range(bar.rows.count()):
        item = bar.rows.item(at)
        if item.data(COMMAND) is None:
            out[item.text()] = []
        else:
            out[list(out)[-1]].append(item.text())
    return out


def press(bar, *keys: Qt.Key) -> None:
    for key in keys:
        QTest.keyClick(bar.line, key)


def test_nothing_typed_those_that_want_you_come_first_then_the_last_used_then_every_key(bar):
    bar.offer([*KEYS, SHOP, SHOTS, REFUNDS], wants=[REFUNDS, SHOTS])
    every = [command.words for command in KEYS]
    assert groups(bar) == {"Wants you": [REFUNDS.words, "shots"], "Everything": every}
    assert bar.picked() == REFUNDS  # Enter goes to the first of them
    QTest.keyClicks(bar.line, "stats")
    press(bar, Qt.Key.Key_Return)
    bar.offer([*KEYS, SHOP, SHOTS, REFUNDS])  # nobody wants him now
    assert groups(bar) == {"Last used": ["Show the stats"], "Everything": every}
    QTest.keyClicks(bar.line, "shots")
    press(bar, Qt.Key.Key_Return)
    bar.offer([*KEYS, SHOP, SHOTS])
    assert groups(bar)["Last used"] == ["shots", "Show the stats"]
    bar.close()
    bar.offer([*KEYS, SHOP])  # that session is gone: not offered any more
    assert groups(bar)["Last used"] == ["Show the stats"]


def test_only_a_few_of_those_that_want_you_and_of_the_last_used(bar):
    many = [Command("session", f"one {at}", target=f"t{at}") for at in range(9)]
    bar.used = [("session", "", f"t{at}") for at in range(9)]
    bar.offer([*KEYS, *many], wants=many)
    assert [len(rows) for rows in groups(bar).values()] == [commandbar.MOST_WANTS, commandbar.MOST_USED, len(KEYS)]


def test_what_is_typed_stands_in_groups_the_best_ones_first(bar):
    bar.offer([*KEYS, SHOTS, SHOP, REFUNDS])
    QTest.keyClicks(bar.line, "sho")
    assert list(groups(bar)) == ["Teams", "Sessions", "Commands"] and bar.picked() == SHOP
    assert groups(bar)["Commands"] == ["Show the stats", "Show the hidden ones"]
    bar.line.setText("X")  # the key itself, typed as it is, is the best of all
    assert next(iter(groups(bar))) == "Commands" and bar.picked().key == "X"
    bar.line.setText("zzqqx")
    assert groups(bar) == {} and bar.picked() is None and bar.note.text() == commandbar.NOTHING


def test_the_arrows_pass_over_the_titles_and_a_click_on_one_does_nothing(bar):
    ran = []
    bar.chosen.connect(ran.append)
    bar.offer([*KEYS, SHOTS], wants=[SHOTS])
    press(bar, Qt.Key.Key_Up)
    assert bar.picked() == SHOTS
    press(bar, Qt.Key.Key_Down)
    assert bar.picked() == KEYS[0]
    press(bar, Qt.Key.Key_PageDown)
    assert bar.picked() == KEYS[-1]
    press(bar, Qt.Key.Key_PageUp)
    assert bar.picked() == SHOTS and bar.rows.verticalScrollBar().value() == 0
    title = bar.rows.visualItemRect(bar.rows.item(2)).center()
    QTest.mouseClick(bar.rows.viewport(), Qt.MouseButton.LeftButton, pos=title)
    assert ran == [] and bar.isVisible() and bar.picked() == SHOTS
    row = bar.rows.visualItemRect(bar.rows.item(3)).center()
    QTest.mouseClick(bar.rows.viewport(), Qt.MouseButton.LeftButton, pos=row)
    assert ran == [KEYS[0]] and not bar.isVisible()


def test_it_is_as_high_as_what_it_found_and_stands_still_at_its_top(bar):
    many = [Command("key", f"Do the thing {at}", "said", f"F{at}") for at in range(40)]
    bar.offer([*many, SHOP])
    top, high = bar.pos(), bar.height()
    assert bar.rows.height() == commandbar.HIGH and bar.width() == commandbar.WIDTH
    bar.line.setText("shop")
    assert bar.height() < high and bar.pos() == top
    bar.line.clear()
    assert bar.height() == high and bar.pos() == top


def test_the_window_is_darkened_while_it_is_open(bar):
    window = bar.window_under
    bar.offer(KEYS)
    (veil,) = window.findChildren(Veil)
    assert veil.isVisible() and veil.size() == window.size()
    press(bar, Qt.Key.Key_Escape)
    QApplication.sendPostedEvents(None, 52)  # QEvent.DeferredDelete
    assert not bar.isVisible() and window.findChildren(Veil) == []


def test_the_typed_letters_are_told_from_the_rest():
    assert parts_typed("Show the stats", "") == [("Show the stats", False)]
    assert parts_typed("Show the stats", "STAT") == [("Show the ", False), ("stat", True), ("s", False)]
    assert parts_typed("Hand over", "ov ha") == [("Ha", True), ("nd ", False), ("ov", True), ("er", False)]
    assert parts_typed("Hand over", "hdr") == [("Hand over", False)]  # its letters in order only: nothing to point at


def session(sid: str, **about) -> Session:
    return Session(session_id=sid, path=None, cwd="C:/work/web-shop", exit=Exit.RUNNING, status=Status.RUNNING,
                   title=sid, started=datetime.now(), last_active=datetime.now(), **about)


def told(sessions: list[Session], *members: SimpleNamespace) -> Told:
    team = SimpleNamespace(name="shop", goal="The new basket", project="web-shop", members=list(members))
    snap = SimpleNamespace(sessions={s.session_id: s for s in sessions}, view=SimpleNamespace(teams=[team] if members else []))
    return Told(snap, lambda name: "#9ccc65", "Space")


def test_a_jump_to_a_session_shows_its_face_its_state_and_what_it_wants():
    asks = session("s1", live_state="busy", waits_for=INPUT_NEEDED, asked="What about the old invoices?")
    works = session("s2", live_state="busy")
    lead = SimpleNamespace(name="lead", lead=True, session="s2", cli="claude")
    about = told([asks, works], lead)
    who = about.who(Command("session", "import", target="s1"))
    assert [face.state for face in who.faces] == ["asks"] and who.faces[0].key == "s1"
    assert who.beside == "web-shop · What about the old invoices?" and who.state == "asks you"
    assert who.goes == "Shows it in Space."
    who = about.who(Command("session", "lead", target="s2"))  # one of a team: in its colour, and named by it
    assert who.faces[0].tint == "#9ccc65" and who.faces[0].lead and who.beside == "shop" and who.state == "at work"
    jumps = [Command("session", sid, target=sid) for sid in ("s2", "s1", "gone")]
    assert about.wants(jumps) == [jumps[1]]


def test_a_jump_to_a_team_shows_its_members_and_what_it_wants_most():
    crew = [SimpleNamespace(name=f"m{at}", lead=at == 0, session=f"s{at}" if at < 2 else None, cli="agy") for at in range(3)]
    about = told([session("s0", live_state="busy"), session("s1", live_state="busy", waits_for=INPUT_NEEDED, asked="Which one?")], *crew)
    who = about.who(Command("team", "shop", target="shop"))
    assert [face.state for face in who.faces] == ["working", "asks", "closed"] and who.faces[0].lead
    assert who.state == "1 asks you" and who.beside == "The new basket" and who.goes == "Shows the team in Space."
    who = about.who(Command("project", "web-shop", "8 sessions in sight", target="c:/work/web-shop"))
    assert who == Who((), "project", "8 sessions", goes="Shows only web-shop.")
    assert about.who(KEYS[0]) == Who() and Told(None, str, "Space").wants([SHOTS]) == []


def test_it_is_drawn_with_every_kind_of_row(bar):
    about = told([session("s1", live_state="busy", waits_for=INPUT_NEEDED, asked="Which one?")],
                 SimpleNamespace(name="lead", lead=True, session="s1", cli="codex"))
    greyed = Command("key", "Lay it out", "said", "V", enabled=False, why="Not here.")
    bar.offer([*KEYS, greyed, SHOP, SHOTS], wants=[SHOTS], who=about.who)
    assert not bar.grab().isNull() and bar.note.text() == "Shows it in Space."
    bar.line.setText("lay")
    assert bar.note.text() == "Not here." and look.AMBER in bar.note.styleSheet() and not bar.grab().isNull()
    bar.line.setText("shop")
    QTest.mouseMove(bar.rows.viewport(), QPoint(60, 40))
    assert not bar.grab().isNull() and bar.note.text() == "Shows the team in Space."
