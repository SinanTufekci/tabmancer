"""The Preview's buttons (desktop/drawer.py), look 2: raised on the card with small corners, a shade lighter
under the mouse; the one Enter does stands a shade lighter too: the accent is for what is picked.
Skipped without the desktop extra (pip install "tabmancer[desktop]")."""

import importlib
import os

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

from PySide6.QtCore import QPoint, QSize
from PySide6.QtGui import QColor, QIcon
from PySide6.QtWidgets import QApplication

from tabmancer.desktop import drawer, look

look.fonts_for_offscreen()  # before the app: the icon font is found only where the fonts are
ACCENT = "#d97757"


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-tests"])


@pytest.fixture
def side(qapp):
    made = drawer.Drawer(ACCENT)
    made.resize(420, 600)
    made.show()
    yield made
    made.close()
    made.deleteLater()
    qapp.processEvents()


def test_the_button_enter_runs_stands_out_and_is_not_orange(qapp, side):
    side.why = {"Enter": None, "s": None, "h": "not in the window yet"}  # the window does the first two
    side.offer([("Enter", "Open"), ("s", "Summary"), ("h", "Hand over")])
    assert [made.property("primary") for made in side.made] == [True, False, False]
    qapp.processEvents()

    def ground(made) -> str:
        picture = made.grab().toImage()
        return picture.pixelColor(4, picture.height() // 2).name()

    assert ground(side.made[0]) == look.LIFTED.lower() != QColor(ACCENT).name()
    assert ground(side.made[1]) == look.RAISED.lower()
    assert ground(side.made[2]) == look.HOVER.lower()  # one it cannot do: sunk back toward the card
    side.why = {"Enter": "not in the window yet"}
    side.offer(side.offered)
    qapp.processEvents()
    assert ground(side.made[0]) == look.HOVER.lower()  # an Enter it cannot do is not lit


def test_nothing_in_the_panel_is_orange_by_itself(qapp, side):
    side.why = {key: None for key in ("Enter", "s", "Del")}
    side.offer([("Enter", "Open"), ("s", "Summary"), ("Del", "Delete team…")])
    side.set_extra_actions([("key:r", "Rename  r", "")])
    qapp.processEvents()
    picture = side.grab().toImage()
    accent = QColor(ACCENT)
    assert not any(picture.pixelColor(x, y) == accent for x in range(0, picture.width(), 2) for y in range(picture.height()))


@pytest.fixture
def font(qapp):
    """The icon font, or the test skipped: it asks Qt for the installed families, so only once an app is up."""
    if not drawer.icon_family():
        pytest.skip("no Segoe icon font here (Windows has one)")


PICTURE = QSize(drawer.GLYPH + drawer.AIR, drawer.GLYPH)


def glyph_colours(button, mode) -> set[str]:
    """The colours a button's picture is drawn in (its opaque pixels), for a mode (normal, disabled)."""
    picture = button.icon().pixmap(PICTURE, mode).toImage()
    return {picture.pixelColor(x, y).name() for x in range(picture.width()) for y in range(picture.height())
            if picture.pixelColor(x, y).alpha() == 255}


def test_every_button_has_a_picture():
    keys = [key for key, _action, _words in (*drawer.BUTTONS, *drawer.TEAM_BUTTONS)]
    assert all(drawer.ICONS.get(key) for key in keys)
    assert len(set(drawer.ICONS.values()) | {drawer.UNPIN}) == len(drawer.ICONS) + 1  # none shares another's


def test_a_button_is_its_picture_then_its_words(font, side):
    side.why = {"Enter": None, "s": None, "f": None}
    side.offer([("Enter", "Open"), ("s", "Summary"), ("f", "Pin")])
    assert [made.text() for made in side.made] == ["Open  Enter", "Summary  s", "Pin  f"]  # words kept
    assert all(not made.icon().isNull() for made in side.made)
    assert all(made.iconSize() == PICTURE for made in side.made)  # with air
    assert glyph_colours(side.made[0], QIcon.Mode.Normal) == {look.TEXT}
    assert glyph_colours(side.made[1], QIcon.Mode.Normal) == {look.TEXT}
    assert glyph_colours(side.made[1], QIcon.Mode.Disabled) == {look.DIM}  # a button that cannot: dim
    assert drawer.AIR >= 3  # some air at all
    inked = side.made[1].icon().pixmap(PICTURE).toImage()
    assert not any(inked.pixelColor(x, y).alpha() for x in range(drawer.GLYPH, PICTURE.width())
                   for y in range(inked.height()))  # clear after the glyph: the words do not touch it
    sheets = [made.icon().pixmap(PICTURE).toImage() for made in side.made]
    assert sheets[0] != sheets[1] != sheets[2]  # each its own glyph


def test_pin_turns_to_unpin_with_its_own_picture(font, side):
    side.why = {"f": None}
    side.offer([("f", "Pin")])
    pin = side.made[0].icon().pixmap(PICTURE).toImage()
    side.offer([("f", "Unpin")])
    assert side.made[0].text() == "Unpin  f"
    assert side.made[0].icon().pixmap(PICTURE).toImage() != pin


def test_a_button_shows_its_picture_on_screen(font, qapp, side):
    side.why = {"s": None}
    side.offer([("s", "Summary")])
    qapp.processEvents()
    button = side.made[0]
    shown = button.grab().toImage()
    button.setIcon(QIcon())
    qapp.processEvents()
    bare = button.grab().toImage()

    def first_ink(picture) -> int:
        ground = picture.pixelColor(4, picture.height() // 2)
        return next(x for x in range(2, picture.width() - 2) for y in range(2, picture.height() - 2)
                    if picture.pixelColor(x, y) != ground)

    assert first_ink(shown) < first_ink(bare)  # the picture is painted left of where the words begin


def test_without_the_icon_font_a_button_is_its_words(side, monkeypatch):
    monkeypatch.setattr(drawer, "icon_family", lambda: "")
    side.why = {"Enter": None, "x": None}
    side.offer([("Enter", "Open"), ("x", "Hide")])
    assert [made.text() for made in side.made] == ["Open  Enter", "Hide  x"]
    assert all(made.icon().isNull() for made in side.made)


def test_a_panel_too_narrow_for_the_widest_button_shows_its_words_alone(font, qapp, side):
    side.why = {key: None for key in ("Enter", "s", "h")}
    side.offer([("Enter", "Open"), ("s", "Summary"), ("h", "Hand team over")])
    side.resize(420, 600)
    qapp.processEvents()
    assert all(not made.icon().isNull() for made in side.made) and side.pictured
    margins = side.widget().layout().contentsMargins()
    # the widest with its picture wider than the panel (it ran past the edge), its words alone not
    narrow = max(made.sizeHint().width() for made in side.made) + margins.left() + margins.right() - PICTURE.width() // 2
    side.resize(narrow, 600)
    qapp.processEvents()
    room = side.viewport().width()
    assert not side.pictured and all(made.icon().isNull() for made in side.made)
    assert all(made.text() for made in side.made)  # the words stay
    assert all(made.mapTo(side.viewport(), QPoint(made.width(), 0)).x() <= room for made in side.made)
    assert side.widget().width() <= room
    side.resize(narrow + PICTURE.width() + 12, 600)  # one a row, but the widest fits beside its picture: they stay
    qapp.processEvents()
    assert side.per_row == 1 and side.pictured and all(not made.icon().isNull() for made in side.made)
    side.resize(420, 600)  # room again: the pictures come back
    qapp.processEvents()
    assert side.pictured and all(not made.icon().isNull() for made in side.made)
    side.resize(narrow, 600)
    side.offer([("Enter", "Open"), ("h", "Hand team over")])  # new buttons while narrow: they are measured again
    qapp.processEvents()
    assert not side.pictured and all(made.icon().isNull() for made in side.made)


def test_team_in_space_promotes_start_rest_and_extra_actions(qapp, side):
    from datetime import datetime
    from pathlib import Path

    from tabmancer import teams
    from tabmancer import viewmodel as VM
    from tabmancer.sessions import Exit, Session, Status
    from tabmancer.store import DashSnapshot

    lead_s = Session(session_id="lead-s", path=Path("lead.jsonl"), cwd="C:/work/shop",
                     title="lead", exit=Exit.RUNNING, status=Status.RUNNING, live_state="busy",
                     last_active=datetime.now())
    ui_s = Session(session_id="ui-s", path=Path("ui.jsonl"), cwd="C:/work/shop",
                   title="ui", exit=Exit.CLEAN, status=Status.DONE, last_active=datetime.now())
    made_team = teams.new_team("shop", "C:/work/shop", "Checkout flow", teams.parse_members("ui: screens"))
    state = teams.TeamState(made_team, {"lead": lead_s, "ui": ui_s}, [])
    sess_map = {"lead-s": lead_s, "ui-s": ui_s}
    view = VM.build(sess_map, hidden=set(), pinned=set(), git={}, team_states={"shop": state},
                    tokens={}, limits=[], armed={}, queued={})
    snap = DashSnapshot(at=datetime.now(), view=view, sessions=sess_map, team_states={"shop": state},
                        hidden=set(), pinned=set(), report=None)
    why = {key: None for key, _, _ in (*drawer.BUTTONS, *drawer.TEAM_BUTTONS)}

    # List mode on an open team keeps "Focus in Teams" (Enter) as primary and adds Add members + Edit goal
    side.set_in_space(False)
    side.set(snap, VM.TEAM_CARD + "shop", None, why)
    lead_line = side.crew.lines[0]
    assert lead_line.face.name == "lead" and {line.ink for line in side.crew.lines} == {look.TEXT}  # the face has the colour
    assert side.offered[0] == ("Enter", drawer.TEAM_ENTER_BUTTON)
    assert {k for k, _ in side.offered} >= {"Enter", "s", "a", "g", "Del"}
    primary_list = [b.property("key") for b in side.made if b.property("primary")]
    assert primary_list == ["Enter"]

    # Space mode on a team with stopped member omits Enter and promotes "Start rest" (s) as primary
    side.set_in_space(True)
    side.set(snap, VM.TEAM_CARD + "shop", None, why)
    assert all(k != "Enter" for k, _ in side.offered)
    primary_space = [b.property("key") for b in side.made if b.property("primary")]
    assert primary_space == ["s"]

    # Closed team (even outside Space) promotes "Start team" (s) as primary
    lead_s.exit, lead_s.status = Exit.CLEAN, Status.DONE
    view_closed = VM.build(sess_map, hidden=set(), pinned=set(), git={}, team_states={"shop": state},
                           tokens={}, limits=[], armed={}, queued={})
    snap_closed = DashSnapshot(at=datetime.now(), view=view_closed, sessions=sess_map, team_states={"shop": state},
                               hidden=set(), pinned=set(), report=None)
    side.set(snap_closed, VM.TEAM_CARD + "shop", None, why, in_space=False)
    assert [b.property("key") for b in side.made if b.property("primary")] == ["s"]
    assert "Enter twice starts it" in side.enter.words  # in the List; in Space one does
    side.set(snap_closed, VM.TEAM_CARD + "shop", None, why, in_space=True)
    assert "Enter starts it" in side.enter.words

    # Extra contextual actions emit extra_action without altering offered; standalone Claude session gets Rename
    lone = Session(session_id="lone-1", path=Path("lone.jsonl"), cwd="C:/work/app", cli="claude",
                   title="Auth fix", exit=Exit.CLEAN, status=Status.DONE, last_active=datetime.now())
    sess_map["lone-1"] = lone
    view_lone = VM.build(sess_map, hidden=set(), pinned=set(), git={}, team_states={"shop": state},
                         tokens={}, limits=[], armed={}, queued={})
    snap_lone = DashSnapshot(at=datetime.now(), view=view_lone, sessions=sess_map, team_states={"shop": state},
                             hidden=set(), pinned=set(), report=None)
    side.set(snap_lone, "lone-1", None, {**why, "r": None})
    offered_before = list(side.offered)
    side.set_extra_actions([("handover:agy", "Hand over to Antigravity", "Write handover")])
    assert side.offered == offered_before
    act_keys: list[str] = []
    extras: list[str] = []
    side.act.connect(act_keys.append)
    side.extra_action.connect(extras.append)
    rename_btn = next(b for b in side.extra_made if b.property("action_id") == "key:r")
    handover_btn = next(b for b in side.extra_made if b.property("action_id") == "handover:agy")
    rename_btn.click()
    handover_btn.click()
    assert act_keys == ["r"] and extras == ["handover:agy"]


def test_long_unbroken_metadata_wraps_within_narrow_drawer(qapp, side):
    long_path = "C:/Users/verylongusername/projects/tabmancer/worktrees/feature-super-long-unbroken-branch-name/file.py"
    side.resize(220, 500)
    side.facts.set(drawer.facts_of([("dir", long_path), ("branch", "feature/" + "x" * 60)]))
    side.said.setText(drawer.rows_html([("said", "https://example.com/" + "segment/" * 8)]))
    qapp.processEvents()
    room = side.viewport().width()
    assert side.facts.minimumSizeHint().width() <= room
    assert side.said.minimumSizeHint().width() <= room
    assert side.widget().width() <= room


def test_drawer_shows_hierarchy_headings_and_reflows_extra_pills(qapp, side):
    from datetime import datetime
    from pathlib import Path

    from tabmancer.sessions import Exit, Session, Status
    from tabmancer.store import DashSnapshot

    sess = Session(session_id="s-1", path=Path("s1.jsonl"), cwd="C:/work/app", cli="claude",
                   title="Polish drawer hierarchy", exit=Exit.CLEAN, status=Status.DONE, last_active=datetime.now())
    sess_map = {"s-1": sess}
    view = drawer.VM.build(sess_map, hidden=set(), pinned=set(), git={}, team_states={},
                          tokens={}, limits=[], armed={}, queued={})
    snap = DashSnapshot(at=datetime.now(), view=view, sessions=sess_map, team_states={},
                        hidden=set(), pinned=set(), report=None)
    why = {key: None for key, _, _ in (*drawer.BUTTONS, *drawer.TEAM_BUTTONS)}
    side.set(snap, "s-1", None, {**why, "r": None})
    side.set_extra_actions([("handover:agy", "Hand over to Antigravity", "Cross-CLI")])
    qapp.processEvents()
    tops = [part.mapTo(side.widget(), QPoint(0, 0)).y()
            for part in (side.name, side.buttons, side.extra_box, side.talk, side.facts_heading)]
    assert tops == sorted(tops) and side.before_heading.text() == "BEFORE THAT" and side.before.isVisible()
    assert side.facts_heading.text() == "DETAILS" and side.facts_heading.isVisible()
    side.show_nothing()
    qapp.processEvents()
    assert side.nothing.isVisible() and not side.buttons.isVisible() and not side.facts_heading.isVisible()
