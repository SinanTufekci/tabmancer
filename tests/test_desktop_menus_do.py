"""What each right-click menu offers, whatever it looks like: on a row of the List or of Live, on a card of the Board, in
Space on a head, a team's name, the open ground, a link tied by hand and where one is dropped on another; and that each
thing in it does what it says. The order is the look's own affair, the words, keys and what is greyed are not.

Only `offers` and `run` know how a menu is made. Skipped without the desktop extra."""

import dataclasses
import importlib
import os

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMenu
from test_desktop_board_does import OnBoard, taking
from test_desktop_list_does import LEAD, SHOP, SITE, UI, now, with_site
from test_desktop_live_does import OnLive
from test_desktop_main import (
    menu_key,
    press,
    qapp,  # noqa: F401  (a fixture)
    read,
    right_click,
    window,  # noqa: F401  (a fixture)
    world,  # noqa: F401  (a fixture)
)

from tabmancer import accounts, clis, teamkeys, wake
from tabmancer import viewmodel as VM
from tabmancer.desktop import actmenu, drawer, jobmenu
from tabmancer.desktop.spacearrange import NAMES as WHOLE
from tabmancer.desktop.spaceshapes import BACK_WORDS, NAMES
from tabmancer.desktop.table import COLUMN, drawer_key
from tabmancer.sessions import Exit, Status

SHAPES = set(NAMES.values())


COLOURS = "Team's colour > "  # in each member's menu; test_desktop_team_colour has what they do


def offers(menu: QMenu, under: str = "") -> dict[str, tuple[str, bool]]:
    """What can be chosen: its words (a submenu's after 'its name > ') -> its key, whether it can be done now. Not the
    heading, which is only who it is for."""
    out = {}
    for item in menu.actions():
        words, _, key = item.text().replace("&&", "&").partition("\t")
        if item.property(actmenu.WHY):  # the reason stands where the key does
            assert item.toolTip() and not item.isEnabled(), words
            key = item.data() or ""
        if item.menu() is not None:
            out.update(offers(item.menu(), f"{under}{words} > "))
        elif not item.isSeparator() and item is not menu.actions()[0]:
            out[under + words] = (key, item.isEnabled())
        elif not item.isSeparator() and item.isEnabled():
            out[under + words] = (key, True)  # a menu without a heading
    return out


def run(menu: QMenu, words: str) -> None:
    """This one chosen, as a click or Enter on it does."""
    *under, last = words.split(" > ")
    for name in under:
        menu = next(item.menu() for item in menu.actions() if item.menu() is not None and item.text().replace("&&", "&") == name)
    item = next(item for item in menu.actions() if item.text().replace("&&", "&").partition("\t")[0] == last)
    assert item.isEnabled(), words
    item.trigger()
    QApplication.processEvents()


def whose(menu: QMenu) -> str:
    return menu.actions()[0].text().replace("&&", "&")


@pytest.fixture(autouse=True)
def one_cli_and_account(monkeypatch):
    """The machine the tests run on has whatever it has: here nothing but Claude Code, one account."""
    monkeypatch.setattr(clis, "installed", lambda name: "claude" if name == "claude" else None)
    monkeypatch.setattr(accounts, "claude_profiles", list)


# --- a row or a card: the List, Live, the Board -------------------------------------------------------


ONE = {"Open": "Enter", "Summary": "s", "Tell it…": "p", "Hand over": "h", "Pin": "f"}
AT_WORK = {**{words: key for words, key in ONE.items() if words != "Open"}, "Its tab": "Enter"}
OFFERED = {  # on whom -> the words and their keys
    "cli-tool": AT_WORK,
    "web-app": {**ONE, "Hide": "x"},
    "ml": {**ONE, "Continue": "c", "Hide": "x"},
    SHOP: {drawer.TEAM_ENTER_BUTTON: "Enter", "Start rest": "s", "Hand team over": "h", "Close team": "x",
           "Add members": "a", "Edit goal": "g", teamkeys.DELETE_BUTTON: "Del"},
    SITE: {drawer.TEAM_ENTER_BUTTON: "Enter", "Start team": "s", "Hand team over": "h", "Hide team": "x",
           "Add members": "a", "Edit goal": "g", teamkeys.DELETE_BUTTON: "Del"}}


GREY = {SHOP: {"s", "h"}, SITE: {"x"}}  # all four open, three at work; nobody open: these would do nothing


class Listed:
    """The List, Live or the Board with a pointer on it. Another widget for one of them: `ground` alone knows."""

    def __init__(self, shown) -> None:
        self.shown = shown

    def ground(self, key: str):
        if self.shown.view == "board":
            self.shown.board.reveal(key)
            return OnBoard(self.shown).spot(key)
        if self.shown.view == "live":
            return OnLive(self.shown).spot(key)
        table = self.shown.table
        assert table.show_key(key), key
        at = [drawer_key(k) for k in table.keys].index(key)
        return table.viewport(), table.visualRect(table.grid.index(at, COLUMN["title"])).center()

    def menu(self, key: str) -> QMenu:
        right_click(*self.ground(key))
        assert self.shown.popup is not None and self.shown.popup.isVisible() and self.shown.picked_now() == key
        return self.shown.popup


@pytest.fixture(params=[("canvas", "table"), ("classic", "table"), ("canvas", "board"), ("classic", "board"),
                        ("canvas", "live"), ("classic", "live")], ids="-".join)
def listed(request, qapp, window):  # noqa: F811
    workspace, view = request.param
    shown = window(width=1660, view=view, workspace=workspace)
    read(qapp, shown)
    if workspace == "canvas":
        press(shown, "v")  # Space to List
    with_site(shown)
    taking(shown)
    yield Listed(shown)
    if shown.popup is not None:
        shown.popup.close()


@pytest.mark.parametrize("key", list(OFFERED))
def test_a_right_click_offers_what_can_be_done_with_that_one_and_each_does_it(listed, monkeypatch, key):
    if listed.shown.view == "live" and key != "cli-tool":
        pytest.skip("only the open ones are in Live, each alone")
    ran = []
    monkeypatch.setattr(listed.shown, "run_key", lambda pressed: ran.append((pressed, listed.shown.picked_now())))
    menu = listed.menu(key)
    title = f"Team {key.removeprefix(VM.TEAM_CARD)}" if key.startswith(VM.TEAM_CARD) else listed.shown.snap.sessions[key].title
    assert whose(menu).rstrip("…") in title and len(whose(menu)) > 5
    said = offers(menu)
    colours = [said.pop(words) for words in list(said) if words.startswith("Colour > ")]  # test_desktop_team_colour has these
    assert len(colours) == (13 if key.startswith(VM.TEAM_CARD) else 0) and all(can for _, can in colours)
    of_its_team = [said.pop(words) for words in list(said) if words.startswith(COLOURS)]
    assert len(of_its_team) == (13 if key in drawer.member_ids(listed.shown.snap.team_states) else 0)
    assert {words: pressed for words, (pressed, _) in said.items()} == OFFERED[key]
    assert {pressed for pressed, can in said.values() if not can} == GREY.get(key, set())
    can = {words: pressed for words, (pressed, able) in said.items() if able}
    for words in can:
        run(listed.menu(key), words)
    assert ran == [(pressed, key) for pressed in can.values()] and len(ran) > 3


def test_what_cannot_be_done_now_is_greyed_and_says_why(listed):
    action = listed.shown.actions_by_key["h"]
    action.setEnabled(False)
    menu = listed.menu("cli-tool")
    assert offers(menu)["Hand over"] == ("h", False)
    [item] = [item for item in menu.actions() if item.data() == "h"]
    assert item.toolTip() == listed.shown.why_not("h") != "" and menu.toolTipsVisible()
    action.setEnabled(True)


def test_a_background_one_is_opened_and_a_pinned_one_unpinned(listed):
    said = offers(listed.menu("nightly"))
    assert said["Pin"][0] == "f" and said["Open"][0] == "Enter" and "Its tab" not in said
    run(listed.shown.popup, "Pin")
    listed.shown.popup.close()
    assert "Unpin" in offers(listed.menu("nightly"))


def test_the_menu_is_about_the_picked_one_as_it_is_now(listed):
    """Picked before, it ended (or was opened) meanwhile."""
    shown = listed.shown
    listed.menu("cli-tool").close()
    taking(shown, dataclasses.replace(shown.snap.sessions["cli-tool"], cli="codex"),
           now(shown, "api-server", "busy"))
    if shown.view != "live":
        taking(shown, dataclasses.replace(shown.snap.sessions["cli-tool"], exit=Exit.CLEAN, status=Status.DONE, live_state=""))
        assert {words: key for words, (key, _) in offers(listed.menu("cli-tool")).items()} == OFFERED["web-app"]


def test_with_two_accounts_a_closed_claude_one_can_open_on_either_and_its_own_is_ticked(listed, monkeypatch, tmp_path):
    if listed.shown.view == "live":
        pytest.skip("no closed one in Live")
    both = [accounts.ClaudeProfile("Work & co", tmp_path / "work")]  # one added: the usual one is there anyway
    monkeypatch.setattr(accounts, "claude_profiles", lambda: both)
    taking(listed.shown, dataclasses.replace(listed.shown.snap.sessions["web-app"], account=""))
    asked = []
    monkeypatch.setattr(listed.shown, "resume_on_account", lambda session, prof, *_: asked.append((session.session_id, prof.name)))
    said = {words for words in offers(listed.menu("web-app")) if " > " in words}
    assert said == {"Resume on account > ✓ Your usual account", "Resume on account > Work & co"}
    for words in sorted(said):
        run(listed.menu("web-app"), words)
    assert sorted(asked) == [("web-app", ""), ("web-app", "Work & co")]
    assert not any(" > " in words for words in offers(listed.menu("cli-tool")))  # at work: it is on its own already


@pytest.mark.parametrize("cli, other", [("claude", "agy"), ("agy", "claude"), ("codex", "")])
def test_a_handover_to_the_other_cli_is_offered_where_there_is_one(listed, monkeypatch, cli, other):
    monkeypatch.setattr(clis, "enabled", lambda: ["claude", "codex", "agy"])
    monkeypatch.setattr(clis, "installed", lambda name: name)
    taking(listed.shown, dataclasses.replace(listed.shown.snap.sessions["cli-tool"], cli=cli))
    asked = []
    monkeypatch.setattr(listed.shown, "handover_to_cli", lambda session, target, *_: asked.append((session.session_id, target)))
    menu = listed.menu("cli-tool")
    said = [words for words in offers(menu) if words.startswith("Hand over to ")]
    assert said == ([f"Hand over to {clis.CLIS[other].label}"] if other else [])
    if other:
        run(menu, said[0])
    assert asked == ([("cli-tool", other)] if other else [])


@pytest.mark.parametrize("cli", ["codex", "agy"])
@pytest.mark.parametrize("key", ["cli-tool", "web-app"])
def test_another_clis_session_has_the_same_menu(listed, cli, key):
    if listed.shown.view == "live" and key != "cli-tool":
        pytest.skip("no closed one in Live")
    taking(listed.shown, dataclasses.replace(listed.shown.snap.sessions[key], cli=cli))
    said = {words: pressed for words, (pressed, _) in offers(listed.menu(key)).items()}
    assert said == OFFERED[key] | ({"Hand over to Claude Code": ""} if cli == "agy" else {})


def test_on_one_of_the_ticked_it_is_for_all_of_them_and_on_another_for_that_one(listed):
    shown = listed.shown
    if shown.view == "live":
        pytest.skip("no closed one in Live")
    shown.selected, shown.ticked_by_you = {"web-app", "pcb-router"}, True
    shown.show_ticked()
    menu = listed.menu("web-app")
    assert whose(menu) == "2 ticked sessions"
    assert offers(menu) == {"Open 2": ("Enter", True), "Pin 2": ("f", True), "Hide 2": ("x", True)}
    menu = listed.menu("data")
    assert whose(menu) == shown.pick_name() and set(offers(menu)) == {"Open", "Summary", "Tell it…", "Hand over", "Pin", "Hide"}


def test_the_menu_key_opens_it_for_the_picked_one_and_another_right_click_closes_the_first(listed):
    first = listed.menu("cli-tool")
    menu_key(listed.shown.shown_now())
    second = listed.shown.popup
    assert second is not first and whose(second) == listed.shown.pick_name() and not first.isVisible()
    QTest.keyClick(second, Qt.Key.Key_Escape)
    assert listed.shown.popup is None and listed.shown.isVisible()
    menu = listed.menu("cli-tool")
    QTest.keyClick(menu, Qt.Key.Key_Down)  # its own keys: down to the first thing to do, and Enter
    assert menu.activeAction() is not None and menu.activeAction().isEnabled()


# --- in Space -----------------------------------------------------------------------------------------


@pytest.fixture
def sky(qapp, window):  # noqa: F811
    shown = window(width=1660, view="table", workspace="canvas")
    read(qapp, shown)
    with_site(shown)
    taking(shown)
    shown.teams.space.fit()
    QApplication.processEvents()
    yield shown
    if shown.popup is not None:
        shown.popup.close()


def head_of(shown, sid: str):
    return next(n for n in shown.teams.space.space.alive() if n.session == sid)


def on_head(shown, sid: str) -> QMenu:
    space, head = shown.teams.space, head_of(shown, sid)
    right_click(space, space.to_screen(head.x, head.y).toPoint())
    assert shown.popup is not None and shown.picked_now() == sid
    return shown.popup


def popped(monkeypatch) -> list[QMenu]:
    """The menus that open, in order (the ground's and a link's are kept nowhere)."""
    opened = []
    monkeypatch.setattr(QMenu, "popup", lambda menu, *_: opened.append(menu))
    return opened


def arranged(team: str) -> set[str]:
    return {f"Arrange team {team} > {shape}" for shape in SHAPES} | {f"Arrange team {team} > {BACK_WORDS}"}


def test_a_members_menu_in_space(sky, monkeypatch):
    menu = on_head(sky, UI)
    said = offers(menu)
    assert len([said.pop(words) for words in list(said) if words.startswith(COLOURS)]) == 13
    assert {words: key for words, (key, _) in said.items() if key} == AT_WORK
    assert {words for words, (key, _) in said.items() if not key} == {
        "Pin position", "Introduce team shop (connect live)", "Unlink from team shop", *arranged("shop"),
        *(f"Its work > {words}" for words in (jobmenu.BY_NAME, *jobmenu.WORDS.values(), jobmenu.NONE))}
    asked = []
    monkeypatch.setattr(sky, "introduce_team", lambda team, *_: asked.append(("introduce", team)))
    monkeypatch.setattr(sky, "canvas_unlink_node", lambda team, sid, *_: asked.append(("unlink", team, sid)))
    for words in ("Introduce team shop (connect live)", "Unlink from team shop", "Pin position"):
        run(on_head(sky, UI), words)
    assert asked == [("introduce", "shop"), ("unlink", "shop", UI)] and sky.teams.space.is_pinned(UI)
    assert "Unpin position" in offers(on_head(sky, UI))
    run(sky.popup, "Arrange team shop > Grid")
    assert sky.teams.space.can_unshape("shop")
    assert offers(on_head(sky, UI))[f"Arrange team shop > {BACK_WORDS}"][1]


def test_a_lone_ones_menu_in_space_and_its_links(sky, monkeypatch):
    said = offers(on_head(sky, "cli-tool"))
    assert {words: key for words, (key, _) in said.items()} == {**AT_WORK, "Pin position": ""}
    sky.link_related_sessions("cli-tool", "api-server")
    menu = on_head(sky, "cli-tool")
    assert "Remove visual link" in offers(menu)
    run(menu, "Remove visual link")
    assert not sky.canvas_links


def test_a_closed_team_is_started_from_its_members_menu(sky, monkeypatch):
    started = []
    monkeypatch.setattr(sky.front, "start_team", lambda team, _members: started.append(team.name))
    sky.member_menu("site", "docs", QPoint(40, 40))
    assert offers(sky.popup)["Start team site"] == ("s", True)
    run(sky.popup, "Start team site")
    assert started == ["site"]


def test_a_member_with_mail_can_be_woken_from_its_menu(sky, monkeypatch):
    asked, offer = [], [wake.Offer()]
    monkeypatch.setattr(sky, "wake_offer", lambda sid: offer[0] if sid == UI else None)
    monkeypatch.setattr(sky, "wake_member", asked.append)
    run(on_head(sky, UI), "Wake: read its unread messages")
    assert asked == [UI]
    offer[0] = wake.Offer(wake.NOT_SURE)
    said = offers(on_head(sky, UI))
    assert said["Wake: read its unread messages"] == ("", False)
    [item] = [item for item in sky.popup.actions() if item.text().startswith("Wake")]
    assert item.toolTip() == wake.NOT_SURE


def test_a_teams_menu_in_space(sky):
    space, spots = sky.teams.space, []
    lead = head_of(sky, LEAD)
    middle = space.to_screen(lead.x, lead.y).toPoint()
    for y in range(-260, 261, 4):  # its name, wherever it is written round its lead
        for x in range(-260, 261, 12):
            spot = middle + QPoint(x, y)
            if space.rect().contains(spot) and space.node_at(spot.toPointF()) is None and space.team_at(spot.toPointF()) == "shop":
                spots.append(spot)
    assert spots
    right_click(space, spots[len(spots) // 2])
    assert sky.popup is not None and whose(sky.popup) == "Team shop" and sky.picked_now() == SHOP
    said = {words: one for words, one in offers(sky.popup).items() if not words.startswith("Colour > ")}
    keyed = {words: key for words, (key, _) in said.items() if key}
    wanted = {words: key for words, key in OFFERED[SHOP].items() if key != "Enter"}  # it is among the teams already
    assert keyed == wanted and said.keys() - keyed.keys() == arranged("shop")


def test_the_grounds_menu_in_space(sky, monkeypatch):
    opened, space = popped(monkeypatch), sky.teams.space
    asked = []
    for name in ("new_sessions_key", "new_team", "canvas_unpin_all", "open_canvas_physics", "toggle_canvas_mode", "canvas_undo"):
        monkeypatch.setattr(sky, name, lambda *_, name=name: asked.append(name))
    corner = next(QPoint(x, y) for y in range(space.height() // 2, space.height(), 16) for x in range(space.width() // 3, space.width(), 16)
                  if space.node_at(QPoint(x, y).toPointF()) is None and space.team_at(QPoint(x, y).toPointF()) is None
                  and space.link_at(QPoint(x, y).toPointF()) is None and space.bubble_at(QPoint(x, y).toPointF()) is None)
    right_click(space, corner)
    everyone = {f"Arrange all teams > {shape}" for shape in (*SHAPES, BACK_WORDS)}
    everyone |= {f"Arrange the space > {kind}" for kind in (*WHOLE.values(), BACK_WORDS, "Each team, the pinned…")}
    always = {"New Session": "n", "New Team": "T", "Fit space": "Home", "Tidy up: place everyone again": "",
              "Cluster by project": "", "Physics settings": "", "Switch to the Table": "v"}
    assert {words: key for words, (key, _) in offers(opened[-1]).items()} == {**always, **dict.fromkeys(everyone, "")}
    sky.canvas_toggle_pin("cli-tool")
    right_click(space, corner)
    said = offers(opened[-1])
    assert "Unpin all nodes (1)" in said and any(words.startswith("Undo ") and key == "Ctrl+Z" for words, (key, _) in said.items())
    undo = next(words for words in said if words.startswith("Undo "))
    for words in ("New Session", "New Team", undo, "Unpin all nodes (1)", "Physics settings", "Switch to the Table"):
        run(opened[-1], words)
    assert asked == ["new_sessions_key", "new_team", "canvas_undo", "canvas_unpin_all", "open_canvas_physics", "toggle_canvas_mode"]
    was = space.space.cluster_projects
    [cluster] = [item for item in opened[-1].actions() if item.text() == "Cluster by project"]
    assert cluster.isCheckable() and cluster.isChecked() == was
    run(opened[-1], "Cluster by project")
    assert space.space.cluster_projects != was
    space.set_cluster_projects(was)


def test_a_links_menu_and_the_one_where_it_must_be_said_which(sky, monkeypatch):
    opened = popped(monkeypatch)
    sky.link_related_sessions("cli-tool", "api-server")
    sky.link_related_sessions("cli-tool", UI)
    sky.canvas_link_menu("api-server", "cli-tool", QPoint(5, 5))
    [only] = offers(opened[-1])
    assert only.startswith("Remove the link between ") and " and " in only
    sky.canvas_unlink_asked("", "cli-tool")
    said = list(offers(opened[-1]))
    assert len(said) == 3 and said[-1] == "Remove all 2 links"
    sky.canvas_unlink_asked("shop", UI)
    assert len(offers(opened[-1])) == 2 and "Take it off team shop" in offers(opened[-1])
    sky.canvas_unlink_asked("", "cli-tool")
    run(opened[-1], "Remove all 2 links")
    assert not sky.canvas_links


def test_the_menu_where_one_is_dropped_on_another(sky, monkeypatch):
    asked = []
    monkeypatch.setattr(sky, "link_related_sessions", lambda a, b, *_: asked.append(("link", a, b)))
    monkeypatch.setattr(sky, "merge_into_team", lambda a, team, b, *_, introduce: asked.append((team, a, b, introduce)))
    link = "Link as related  (visual dashed line)"
    for team, target, words in (("", "api-server", "Make real team"), ("shop", UI, "Join team shop")):
        sky.canvas_drop_merge("cli-tool", team, target, QPoint(30, 30))
        assert set(offers(sky.popup)) == {link, words, f"{words} & introduce live"}
        for one in (link, words, f"{words} & introduce live"):
            sky.canvas_drop_merge("cli-tool", team, target, QPoint(30, 30))
            run(sky.popup, one)
        assert asked == [("link", "cli-tool", target), (team, "cli-tool", target, False), (team, "cli-tool", target, True)]
        asked.clear()
    sky.canvas_drop_merge("web-app", "", "api-server", QPoint(30, 30))  # one of them closed: nobody to introduce
    assert set(offers(sky.popup)) == {link, "Make real team"}
