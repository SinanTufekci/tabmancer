"""Unit tests for the animated Bit LoadingCard."""

from __future__ import annotations

import os

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):
    import importlib

    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QWidget

from tabmancer.desktop import loading, look, teamgraph
from tabmancer.store import SESSIONS_STEP, TEAMS_STEP


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-tests"])


def test_loading_card_animates_bit_across_steps_and_stops_cleanly(qapp, monkeypatch) -> None:
    """When motion is enabled and with_bit is True, LoadingCard animates Bit across sessions & teams
    steps and stops its QTimer deterministically on hide/close."""
    monkeypatch.setattr(teamgraph, "motion", lambda: "full")
    host = QWidget()
    host.resize(820, 480)
    card = loading.LoadingCard(host, look.ACCENT, with_bit=True)
    host.show()
    qapp.processEvents()

    assert card.isVisible()
    assert card._anim_timer.isActive()
    t0 = card._tick
    card._advance()
    assert card._tick == t0 + 1
    assert not card.grab().toImage().isNull()

    # Progress through sessions & celebratory teams step
    card.told(SESSIONS_STEP, 0, 0)
    assert card.share() == 0.0
    assert not card.grab().toImage().isNull()

    card.told(SESSIONS_STEP, 5, 10)
    assert pytest.approx(card.share()) == loading.SESSIONS_SHARE * 0.5
    assert card.size() == host.size()
    assert 0 < card.text_left() < card.text_right() < card.width()
    # Bit performs wide distant acrobatics across the sky with C1-continuous motion (no phase teleport)
    xs = []
    prev_pt = card.bit_center_local()
    for i in range(40):
        if i == 15:
            card.told(TEAMS_STEP, 10, 10)
        card._advance()
        cur_pt = card.bit_center_local()
        # No single-frame teleport even across step transitions
        assert (cur_pt - prev_pt).manhattanLength() < 45.0
        prev_pt = cur_pt
        xs.append(cur_pt.x())
        assert 0.55 <= card.bit_scale() <= 1.05
    assert max(xs) - min(xs) > 60.0
    assert not card.grab().toImage().isNull()

    card.told(TEAMS_STEP, 0, 0)
    assert card.step == TEAMS_STEP
    assert "now your teams" in card.sub_words()
    card._advance()
    assert not card.grab().toImage().isNull()

    # Timer stops immediately on hide and close
    card.hide()
    qapp.processEvents()
    assert not card._anim_timer.isActive()
    card.show()
    qapp.processEvents()
    assert card._anim_timer.isActive()
    card.close()
    assert not card._anim_timer.isActive()

    host.close()
    host.deleteLater()
    qapp.processEvents()


def test_loading_card_respects_motion_off_and_no_bit(qapp, monkeypatch) -> None:
    """With teamgraph.motion() == 'off' or with_bit=False, no animation timer starts and still frames paint."""
    monkeypatch.setattr(teamgraph, "motion", lambda: "off")
    host = QWidget()
    host.resize(800, 460)
    card = loading.LoadingCard(host, look.ACCENT, with_bit=True)
    host.show()
    qapp.processEvents()

    assert not card._anim_timer.isActive()
    card.told(SESSIONS_STEP, 2, 8)
    assert not card._anim_timer.isActive()
    assert not card.grab().toImage().isNull()
    card.close()

    monkeypatch.setattr(teamgraph, "motion", lambda: "full")
    quiet_card = loading.LoadingCard(host, look.ACCENT, with_bit=False)
    qapp.processEvents()
    assert not quiet_card.with_bit
    assert quiet_card.size() == host.size()
    assert not quiet_card._anim_timer.isActive()
    assert not quiet_card.grab().toImage().isNull()

    host.close()
    host.deleteLater()
    qapp.processEvents()


def test_loading_card_failure_state_narrow_resize_and_retry(qapp, monkeypatch) -> None:
    """failed() stops animation, clears Bit stage, shows Try again inside narrow parents,
    and recovers cleanly when told() is called after retry."""
    monkeypatch.setattr(teamgraph, "motion", lambda: "full")
    host = QWidget()
    host.resize(360, 400)
    card = loading.LoadingCard(host, look.ACCENT, with_bit=True)
    host.show()
    qapp.processEvents()
    assert card.size() == host.size()
    assert card.text_right() - card.text_left() <= 360 - 64

    retries: list[bool] = []
    card.retry.connect(lambda: retries.append(True))

    card.failed("Permission denied: C:\\Users\\test\\.claude")
    assert card.error.startswith("Permission denied")
    assert not card.with_bit
    assert not card._anim_timer.isActive()
    assert card.again.isVisibleTo(card)
    assert card.sub_words() == loading.FAILED_SUB
    assert not card.grab().toImage().isNull()

    card.again.click()
    assert retries == [True]

    card.told(SESSIONS_STEP, 1, 4)
    assert card.error == ""
    assert not card.again.isVisibleTo(card)

    host.close()
    host.deleteLater()
    qapp.processEvents()


def test_loading_to_update_seamless_handoff_and_clean_bubble_anchor(qapp, tmp_path, monkeypatch) -> None:
    """An update discovered during startup loading queues cleanly, then launches Bit right out of
    LoadingCard on loaded() with UpdateSpotlight and a bottom-anchored UpdateBubble."""
    from tabmancer.desktop import frame, tour
    from tabmancer.desktop import main as desktop_main

    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path / "cfg"))
    with frame.made_up_world(True):
        win = desktop_main.MainWindow(start=False, demo=True, workspace="canvas")
        try:
            win.resize(1320, 820)
            win.show()
            qapp.processEvents()
            assert win.loading is not None and win.loading.isVisible()

            # Deferred update during loading waits until loaded() instead of interrupting loading
            win.show_update_bubble("0.9.0", "uv tool upgrade tabmancer", defer_while_loading=True)
            assert win._pending_update == ("0.9.0", "uv tool upgrade tabmancer")
            assert win._update_bubble is None

            # Once loading finishes, Bit seamlessly takes over and opens spotlight + UpdateBubble
            win.loaded()
            qapp.processEvents()
            assert win.loading is None
            assert win._pending_update is None
            assert win._update_bubble is not None
            assert win._update_spotlight is not None
            assert isinstance(win._update_bubble, tour.UpdateBubble)

            # UpdateBubble keeps its steady height and never drops onto Bit during pop_in()
            win._update_bubble.pop_in(steps=4)
            pop_y = win._update_bubble.y()
            win._update_bubble.anchor_over()
            assert abs(win._update_bubble.y() - pop_y) <= 2
            for _ in range(5):
                win._update_bubble.step_pop()
            assert win._update_bubble._pop == 1.0
            assert not win._update_bubble.grab().toImage().isNull()

            win._update_bubble.dismiss()
            qapp.processEvents()
            assert win._update_bubble is None
            assert win._update_spotlight is None
            assert win.pet.life.hover_spin > 0  # cheerful goodbye twirl on descend
        finally:
            win.settle()
            win.close()
            win.deleteLater()
            qapp.processEvents()


def test_loading_hud_dissolve_and_closeup_celebration(qapp, tmp_path, monkeypatch) -> None:
    """LoadingCard.spawn_hud_fade() creates a short click-through HUD dissolve while LoadingCard
    deletes immediately, and UpdateBubble's celebrated signal triggers Bit's spotlight twirl."""
    from tabmancer.desktop import frame
    from tabmancer.desktop import main as desktop_main

    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(teamgraph, "motion", lambda: "full")
    with frame.made_up_world(True):
        win = desktop_main.MainWindow(start=False, demo=True, workspace="canvas")
        try:
            win.resize(1320, 820)
            win.show()
            qapp.processEvents()
            assert win.loading is not None
            for _ in range(6):
                win.loading._advance()
            fade = win.loading.spawn_hud_fade()
            assert fade is not None and fade.isVisible()
            for _ in range(10):
                fade._step()
            assert not fade.isVisible()

            win.show_update_bubble("0.9.0", "uv tool upgrade tabmancer", defer_while_loading=True)
            win.loaded()
            qapp.processEvents()
            assert win._update_bubble is not None
            win._update_bubble.celebrated.emit()
            assert win.pet.life.hover_spin == 18
            win._update_bubble.dismiss()
            qapp.processEvents()
        finally:
            win.settle()
            win.close()
            win.deleteLater()
            qapp.processEvents()


def test_loading_without_update_glides_bit_smoothly_to_ledge(qapp, tmp_path, monkeypatch) -> None:
    """When initial loading finishes with NO update waiting, Bit breaks out of its distant acrobatic
    loading spot and glides smoothly down onto a home ledge instead of teleporting to the floor."""
    from tabmancer.desktop import frame
    from tabmancer.desktop import main as desktop_main

    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path / "cfg"))
    with frame.made_up_world(True):
        win = desktop_main.MainWindow(start=False, demo=True, workspace="canvas")
        try:
            win.resize(1320, 820)
            win.show()
            qapp.processEvents()
            assert win.loading is not None and win.loading.isVisible()
            for _ in range(12):
                win.loading._advance()
            start_pt = win.loading.bit_center_global()
            start_scale = win.loading.bit_scale()

            win.loaded()
            qapp.processEvents()
            assert win.loading is None
            assert win._update_bubble is None
            assert win.pet.life.action == "hover"
            assert win.pet.life.hover_sky_landing
            # Starts at exact handoff scale & center without teleporting
            assert pytest.approx(win.pet.life.scale(), abs=0.05) == start_scale
            assert not win.pet.at.isNull()
            win_start = win.mapFromGlobal(start_pt)
            assert abs(win.pet.at.center().x() - win_start.x()) <= 18
            assert abs(win.pet.at.center().y() - win_start.y()) <= 18

            # Step through smooth sky landing until Bit touches down cleanly at scale 1.0
            for _ in range(45):
                win.pet.step()
            assert not win.pet.life.hover_sky_landing
            assert win.pet.life.on is not None
            assert pytest.approx(win.pet.life.scale(), abs=0.01) == 1.0
        finally:
            win.settle()
            win.close()
            win.deleteLater()
            qapp.processEvents()
