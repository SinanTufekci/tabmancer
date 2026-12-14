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
    assert card.text_left() == loading.GAP * 2 + card.bit.width() * loading.BIT_SCALE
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
    assert quiet_card.text_left() == loading.GAP
    assert not quiet_card._anim_timer.isActive()
    assert not quiet_card.grab().toImage().isNull()

    host.close()
    host.deleteLater()
    qapp.processEvents()


def test_loading_card_failure_state_narrow_resize_and_retry(qapp, monkeypatch) -> None:
    """failed() stops animation, clears Bit stage so text_left() == GAP, shows Try again inside narrow parents,
    and recovers cleanly when told() is called after retry."""
    monkeypatch.setattr(teamgraph, "motion", lambda: "full")
    host = QWidget()
    host.resize(360, 400)
    card = loading.LoadingCard(host, look.ACCENT, with_bit=True)
    host.show()
    qapp.processEvents()
    assert card.width() == 328  # 360 - 32

    retries: list[bool] = []
    card.retry.connect(lambda: retries.append(True))

    card.failed("Permission denied: C:\\Users\\test\\.claude")
    assert card.error.startswith("Permission denied")
    assert not card.with_bit
    assert card.text_left() == loading.GAP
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
