"""The right-click menus (actmenu): what stands where, the head, what is drawn."""

from __future__ import annotations

import importlib
import os
from pathlib import Path

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

from PySide6.QtCore import QPoint
from PySide6.QtGui import QAction, QColor, QImage
from test_desktop_board import made, running
from test_desktop_main import qapp, read, window, world  # noqa: F401 (fixtures)

from tabmancer import teams
from tabmancer.desktop import actmenu, listdraw, listrows, look, spaceacts
from tabmancer.desktop.actmenu import DANGER, KIND, MAIN, SAID, Menu

OFFERED = [("Enter", "Focus in Teams"), ("s", "Start rest"), ("h", "Hand team over"), ("x", "Close team"),
           ("a", "Add members"), ("g", "Edit goal"), ("Del", "Delete team…")]


def words(menu) -> list[str]:
    return ["-" if item.isSeparator() else item.text().replace("\t", " ") for item in menu.actions()]


def heading(name: str = "atlas") -> actmenu.Heading:
    head = listrows.Head("lead", "needs", "claude", "one", True, True)
    return actmenu.Heading(name, "1 needs you · 3 members", listdraw.HUE["needs"], actmenu._seat("one", head), "#46c2a5")


@pytest.fixture
def menu(qapp):  # noqa: F811
    made = Menu()
    yield made
    made.close()
    made.deleteLater()


def test_what_closes_or_deletes_is_last_and_what_is_added_later_stands_over_it(menu):
    menu.head(heading(), "Team atlas")
    actmenu.keyed(menu, OFFERED, lambda key: ("all open", "Every member is open already.") if key == "s" else None, team=True)
    menu.line()
    menu.act("Introduce team atlas", lines="introduce")
    menu.sub("Arrange team atlas", "arrange").act("Ring")
    assert words(menu) == ["Team atlas", "Focus in Teams Enter", "Start rest all open", "Hand team over h", "Add members a",
                           "Edit goal g", "-", "Introduce team atlas", "Arrange team atlas", "-", "Close team x", "Delete team… Del"]
    by_key = {item.data(): item for item in menu.actions() if item.data()}
    assert [by_key[key].property(KIND) for key in ("Enter", "s", "x", "Del")] == [MAIN, "", DANGER, DANGER]
    assert not by_key["s"].isEnabled() and by_key["s"].toolTip() == "Every member is open already."
    assert all(item.property(SAID) in spaceacts.LINES for item in by_key.values())


def test_every_key_the_drawer_offers_has_its_picture():
    from tabmancer.desktop.drawer import BUTTONS, TEAM_BUTTONS

    for pictures, buttons in ((actmenu.KEYED, BUTTONS), (actmenu.TEAM_KEYED, TEAM_BUTTONS)):
        assert all(pictures[key] in spaceacts.LINES for key, *_ in buttons)


def test_an_ampersand_is_one_on_the_screen_and_no_shortcut(menu):
    item = menu.act("Join team R&D & introduce live", key="j")
    assert item.text() == "Join team R&&D && introduce live\tj"
    seen = []
    menu.resize(menu.sizeHint())
    real, listdraw.say = listdraw.say, lambda p, x, mid, said, *rest, **more: seen.append(said) or real(p, x, mid, said, *rest, **more)
    try:
        menu.grab()
    finally:
        listdraw.say = real
    assert seen == ["Join team R&D & introduce live", "j"]


def test_one_that_cannot_be_done_says_why_where_its_key_stands_and_the_menu_has_room_for_it(menu):
    item = menu.act("Wake: read its unread messages", key="k", why="its tab is not certain", full="All of the reason.", tip="What it does")
    menu.resize(menu.sizeHint())
    seen = []
    real, listdraw.say = listdraw.say, lambda p, x, mid, said, *rest, **more: seen.append((x, said)) or real(p, x, mid, said, *rest, **more)
    try:
        menu.grab()
    finally:
        listdraw.say = real
    (at, words), (right, why) = seen
    assert (words, why, item.toolTip()) == ("Wake: read its unread messages", "its tab is not certain", "All of the reason.")
    assert at + listdraw.wide(words, actmenu.PLAIN) + 8 <= right and right + listdraw.wide(why, actmenu.SMALL) <= menu.width()


def test_a_teams_key_that_would_do_nothing_says_why():
    team = teams.new_team("shop", "C:/work/shop", "Pay", teams.parse_members("api: endpoints; ui: screens"))
    crew = {"lead": running("lead-1", "idle"), "api": running("api-1", "busy"), "ui": running("ui-1", "idle")}
    for one in crew.values():
        one.path = Path("C:/work/shop/one.jsonl")

    def why(key, among=crew, of=team, coming=None):
        return (actmenu.team_why(key, of, among, coming) or ("",))[0]

    assert [why(key) for key in ("s", "h", "x", "a", "g", "Del", "Enter")] == ["all open", "1 still busy", "", "", "", "", ""]
    assert actmenu.team_why("h", team, crew)[1].startswith("api is working")
    crew["api"].live_state = "idle"
    assert why("h") == ""
    closed = {name: made(f"{name}-1", minutes=5) for name in crew}
    assert [why(key, closed) for key in ("s", "h", "x")] == ["", "its lead has not begun", "nobody is open"]
    assert why("s", closed, coming={"lead-1", "api-1", "ui-1"}) == "opening already"
    peers = teams.new_team("two", "C:/work/two", "Pay", teams.parse_members("a: one; b: two"), peers=True)
    assert why("h", {"a": crew["api"], "b": None}, peers) == "it has no lead" and why("s", {"a": crew["api"], "b": None}, peers) == ""


def test_a_click_runs_it_with_nothing_said_of_a_tick(menu):
    ran = []
    menu.act("Tidy up", lambda *got, **named: ran.append((got, named))).trigger()
    assert ran == [((), {})]


def colours(menu, item: QAction) -> set[str]:
    image: QImage = menu.grab().toImage()
    box, scale = menu.actionGeometry(item), image.devicePixelRatio()
    return {image.pixelColor(round(x * scale), round(y * scale)).name()
            for x in range(box.left(), box.right()) for y in range(box.top(), box.bottom())}


def is_red(found: set[str]) -> bool:
    """Whether any of it is look.RED, or that mixed with the ground: thin letters have not one pixel of it whole."""
    return any(c.red() > 120 and c.red() > 2 * max(c.green(), c.blue()) for c in map(QColor, found))


def test_the_one_pointed_at_is_lifted_and_red_only_where_it_closes_something(menu):
    plain, close = menu.act("Edit goal", key="g", lines="edit"), menu.act("Close team", key="x", lines="close", kind=DANGER, last=True)
    never = menu.act("Start rest", key="s", lines="team", why="all 3 are open")
    menu.popup(QPoint(20, 20))
    assert look.LIFTED not in colours(menu, close) and not is_red(colours(menu, close))
    menu.setActiveAction(close)
    assert look.LIFTED in colours(menu, close) and is_red(colours(menu, close))
    menu.setActiveAction(plain)
    assert look.LIFTED in colours(menu, plain) and not is_red(colours(menu, plain) | colours(menu, close))
    menu.setActiveAction(never)
    assert look.LIFTED not in colours(menu, never)


def test_its_rows_are_one_height_and_its_words_never_run_into_the_keys(menu):
    items = [menu.act(said, key=key) for said, key in (("Open", "Enter"), ("Tidy up: place everyone again", ""),
                                                      ("Undo the new shape of a team with a long name", "Ctrl+Z"))]
    menu.resize(menu.sizeHint())
    assert {menu.actionGeometry(item).height() for item in items} == {actmenu.HIGH} and menu.width() >= actmenu.LEAST
    room = menu.actionGeometry(items[2]).width() - actmenu.WORDS - actmenu.END
    assert listdraw.wide("Undo the new shape of a team with a long name", actmenu.PLAIN) + 8 + listdraw.wide("Ctrl+Z", actmenu.KEY) <= room


def test_the_head_moves_only_while_it_is_seen_and_motion_is_on(menu, monkeypatch):
    top = actmenu.Top(heading())
    top.show()
    assert top.clock.isActive()
    top.hide()
    assert not top.clock.isActive()
    monkeypatch.setattr(actmenu.teamgraph, "motion", lambda: "off")
    top.show()
    assert not top.clock.isActive() and not top.grab().isNull()
    top.hide()


def test_a_teams_head_says_what_its_most_urgent_member_does(qapp, window):  # noqa: F811
    shown = window()
    read(qapp, shown)
    for name, state in shown.snap.team_states.items():
        says = actmenu.team_heading(name, state.team.ordered, shown.members_now(state), "#46c2a5")
        crew = listrows.crew_of(shown.table.listing, name) if shown.table.listing is not None else []
        size = len(state.team.members)
        assert says.words == name and f"{size} member" in says.says
        opened = [head.state for head, _ in crew if head.opened]
        if opened:
            first = min(opened, key=lambda one: listrows.RANK[one])
            assert says.says.startswith(listrows.count_words(first, opened.count(first)))
