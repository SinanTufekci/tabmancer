"""One member picked in Space: whatever is done to it, by a key, its menu or the buttons at its head, falls on it alone,
whichever way the List is shown. (With the Board on, its menu was its team's; its Close hid the ones ticked in the List.)"""

from __future__ import annotations

import pytest

pytest.importorskip("PySide6")  # without the desktop extra: skipped

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from test_desktop_main import qapp, read, window, world  # noqa: F401 (fixtures)

from tabmancer import marks
from tabmancer import viewmodel as VM
from tabmancer.sessions import Exit

K = Qt.Key


class Ways:
    """A window in Space, and what its keys came to: (what, on whom)."""

    def __init__(self, shown, monkeypatch) -> None:
        self.shown, self.space, self.did = shown, shown.teams.space, []
        heads = [n for n in self.space.space.alive() if n.team and n.session and not n.lead
                 and shown.snap.sessions[n.session].exit is Exit.RUNNING]
        self.head = heads[0]
        self.sid, self.team = self.head.session, self.head.team
        note = self.did.append
        monkeypatch.setattr(shown, "close_team", lambda state: note(("close team", state.team.name)))
        monkeypatch.setattr(shown, "_summarize_session", lambda session: note(("summary", session.session_id)))
        monkeypatch.setattr(shown.engine, "handover", lambda session, *_, **__: note(("hand over", session.session_id)))
        monkeypatch.setattr(shown.engine, "team_handover", lambda team, _members: note(("hand over team", team.name)))
        monkeypatch.setattr(shown.front, "start_team", lambda team, _members: note(("start team", team.name)))
        monkeypatch.setattr(shown.opener, "go_to", lambda session: note(("go to", session.session_id)))
        monkeypatch.setattr(marks, "change", lambda act: act())
        monkeypatch.setattr(marks, "hide", lambda chosen: note(("hide", *(s.session_id for s in chosen))))
        monkeypatch.setattr(marks, "pin", lambda chosen: note(("pin", *(s.session_id for s in chosen))))
        monkeypatch.setattr(shown, "remarked", lambda _done: None)
        keys = shown.front.team_keys()
        monkeypatch.setattr(shown.front, "team_keys", lambda: keys)
        monkeypatch.setattr(keys, "hand_over", lambda member, _session: note(("hand over member", member.name)))

    def click(self) -> None:
        spot = self.space.to_screen(self.head.x, self.head.y).toPoint()
        QTest.mouseClick(self.space, Qt.MouseButton.LeftButton, pos=spot)
        assert self.shown.picked_now() == self.sid and self.space.hasFocus()
        self.did.clear()


@pytest.fixture(params=["table", "board"])
def ways(request, qapp, window, monkeypatch):  # noqa: F811
    shown = window(workspace="canvas", view=request.param)
    read(qapp, shown)
    shown.canvas.set_mode("space")
    shown.teams.space.fit()
    closed = next(s.session_id for s in shown.snap.sessions.values() if VM.tickable(s))
    shown.selected = {closed}  # ticked in the List, which Space does not show
    yield Ways(shown, monkeypatch)
    if shown.popup is not None:
        shown.popup.close()


@pytest.mark.parametrize("key, did", [(K.Key_S, "summary"), (K.Key_H, "hand over"), (K.Key_X, "hide"), (K.Key_F, "pin"),
                                      (K.Key_P, "go to"), (K.Key_Return, "go to")])
def test_a_key_is_for_the_member_clicked(ways, key, did):
    ways.click()
    QTest.keyClick(ways.space, key)
    assert ways.did == [(did, ways.sid)]


@pytest.mark.parametrize("key, did", [("s", "summary"), ("h", "hand over"), ("f", "pin"), ("Enter", "go to")])
@pytest.mark.parametrize("clicked", [False, True])
def test_a_right_click_is_the_members_menu_and_does_it_to_the_member(ways, key, did, clicked):
    if clicked:  # its team is eased onto by now
        ways.click()
    ways.space.setFocus()
    ways.shown.member_menu(ways.team, ways.sid, QPoint(30, 30))
    keyed = {item.data(): item for item in ways.shown.popup.actions() if item.data()}
    assert ways.shown.popup.actions()[0].text() == ways.shown.pick_name() and not {"a", "g", "Del", "x"} & keyed.keys()  # open: no Hide
    keyed[key].trigger()
    assert ways.did == [(did, ways.sid)]


@pytest.mark.parametrize("act, did", [("summary", "summary"), ("close", "hide"), ("focus", "go to")])
def test_the_buttons_at_a_head_are_for_that_head(ways, act, did):
    ways.space.setFocus()
    ways.shown.canvas_node_action(act, ways.team, ways.sid)
    assert ways.did == [(did, ways.sid)]


def test_hand_over_at_a_members_head_hands_that_member_over(ways):
    ways.space.setFocus()
    ways.shown.canvas_node_action("handover", ways.team, ways.sid)
    assert ways.did == [("hand over member", ways.head.name)]


def test_a_team_picked_by_its_name_is_still_what_its_keys_are_for(ways):
    ways.click()
    ways.shown.pick_team(ways.team)
    ways.space.setFocus()
    QTest.keyClick(ways.space, K.Key_X)
    QTest.keyClick(ways.space, K.Key_H)
    assert ways.did == [("close team", ways.team), ("hand over team", ways.team)]


def test_the_board_in_sight_is_about_its_card_again(qapp, ways):  # noqa: F811
    shown = ways.shown
    ways.click()
    if shown.view != "board":
        pytest.skip("the Table has a row for the member")
    card = VM.TEAM_CARD + ways.team
    assert shown.board.pick == card and shown.drawer.key == ways.sid
    read(qapp, shown)
    assert shown.picked_now() == ways.sid  # a reading leaves it as it is
    shown.canvas.set_mode("list")
    assert shown.picked_now() == card == shown.drawer.key
