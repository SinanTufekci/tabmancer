"""The three openings on trial (loadscenes.py): each leaves every head there and Tabmancer on its floor, in time, whatever happens on the way."""

from __future__ import annotations

import pytest

pytest.importorskip("PySide6", reason="the desktop extra is not installed")

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from test_desktop_loading import STEP, qapp, snapshot, step, window  # noqa: F401  (fixtures)

from tabmancer.desktop import loadscenes, loadspell, teamgraph
from tabmancer.desktop.stafflight import GLYPHS
from tabmancer.store import SESSIONS_STEP, TEAMS_STEP, Read

KINDS = ["typed", "landing", "door"]


@pytest.fixture
def scene(window, monkeypatch, capfd):  # noqa: F811
    """A window opening that way, its clock in hand. What a paint raises is only printed by Qt: nothing may be."""
    monkeypatch.setattr(loadspell, "LOOK", "eight")

    def make(kind, **size):
        monkeypatch.setattr(loadspell, "LOOK", kind)
        shown = window(**size)
        space, clock = shown.teams.space, [shown.teams.space.now()]
        space.now = lambda: clock[0]

        def on(seconds):
            for _ in range(round(seconds / STEP)):
                clock[0] += STEP
                step(shown, STEP)
                space.on_frame()
                shown.grab()

        return shown, space, on

    yield make
    assert "Traceback" not in capfd.readouterr().err


def read(shown, on, snap, of=40):
    for n, s in enumerate(snap.sessions.values(), 1):
        shown.reading_told(SESSIONS_STEP, n, of, Read(s.session_id, s.project, n % 2 == 0))
        on(STEP)


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("how", ["watched", "key", "resized", "quick", "at once", "failed", "key before", "resized before", "small"])
def test_every_head_is_there_and_it_on_its_floor(qapp, scene, kind, how):  # noqa: F811
    shown, space, on = scene(kind, **({"width": 860, "height": 560} if how == "small" else {}))
    flown, snap = shown.loading, snapshot(shown)
    if how == "quick":
        on(0.5)
    elif how != "at once":
        on(1.0)
        read(shown, on, snap)
        on(0.6)
        assert flown.souls or how == "small"
    if how == "failed":
        flown.failed("no")
        on(1.5)
        assert flown.down and not flown.souls
        return
    if how == "key before":
        QTest.keyClick(shown.windowHandle(), Qt.Key.Key_Shift)
        on(1.2)
        assert flown.down and not flown.souls
    if how == "resized before":
        shown.resize(1200, 800)
        qapp.processEvents()
        read(shown, on, snap)
        on(0.4)
    shown.take(shown.store, snap, False, "", more=True)
    assert shown.snap is snap
    if how in ("watched", "quick", "resized before"):
        gathering = space.gathering
        assert gathering is not None and all(space.hides(n) for n in space.space.alive() if n.key != "you")
        now = space.now()
        assert min(there for _, there in gathering.heads.values()) <= now + 0.3
        assert max(there for _, there in gathering.heads.values()) + loadspell.FORMS <= now + 1.0
    if how == "key":
        on(0.4)
        QTest.keyClick(shown.windowHandle(), Qt.Key.Key_Shift)
        assert space.gathering is None and not any(space.hides(n) for n in space.space.alive())
    elif how == "resized":
        on(0.4)
        shown.resize(1200, 800)
        qapp.processEvents()
        assert space.gathering is None
    on(1.1)
    assert space.gathering is None and not any(space.hides(n) for n in space.space.alive())
    on(1.4)
    assert shown.loading is None and not shown.pet.isHidden()


@pytest.mark.parametrize("kind", KINDS)
def test_calm_has_no_scene(qapp, scene, monkeypatch, kind):  # noqa: F811
    monkeypatch.setattr(teamgraph, "motion", lambda: "calm")
    shown, space, on = scene(kind)
    snap = snapshot(shown)
    read(shown, on, snap)
    assert shown.loading.way is None and shown.loading.down
    shown.take(shown.store, snap, False, "", more=True)
    assert space.gathering is None


@pytest.mark.parametrize("kind", KINDS)
def test_many_sessions_stay_in_the_room_and_few_pixels_are_drawn_again(qapp, scene, kind):  # noqa: F811
    shown, _, on = scene(kind)
    flown = shown.loading
    on(0.4)
    for n in range(900):
        shown.reading_told(SESSIONS_STEP, n + 1, 900, Read(f"s{n}", f"folder {n % 37}", n % 9 == 0))
        if n % 30 == 0:
            on(STEP)
    on(1.5)
    x, y = flown.way.middle
    for i, (when, *_) in enumerate(flown.souls):
        if when <= flown.t:
            at = flown.soul_at(i, flown.t) if kind != "typed" else flown.souls[i][1:3]
            assert abs(at[0] - x) < flown.way.wide + 90 and abs(at[1] - y) < flown.way.tall + 110
    assert len(flown.souls) < 420
    drawn = sum(r.width() * r.height() for r in flown.drawn)
    assert 0 < drawn < 0.2 * shown.width() * shown.height()


def test_what_is_written_can_be_written(qapp, scene):  # noqa: F811
    assert loadscenes.plain("Işık Çalışması_2") == "isik calismasi_2"
    assert loadscenes.plain("日本") == ""
    assert all(c in GLYPHS for c in loadscenes.SPELL + "reading 0123456789 of joining the teams + more")
    shown, _, on = scene("typed")
    flown = shown.loading
    for n, name in enumerate(("日本", "a folder whose name has no end to it at all", "", "shop"), 1):
        shown.reading_told(SESSIONS_STEP, n, 4, Read(f"s{n}", name, True))
    on(1.5)
    assert flown.typed[1].text == "-" and flown.more is not None and flown.more.text == "+ 1 more"
    assert all(line.wide < loadscenes.NAMES for line in flown.rows.values())
    assert flown.count.text == "reading 4 of 4"
    shown.reading_told(TEAMS_STEP, 0, 0)
    on(0.5)
    assert flown.count.text == "joining the teams"
