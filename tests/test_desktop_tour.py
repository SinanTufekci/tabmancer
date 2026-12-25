"""The Quick Tour: every card whole at every width, its picture drawn, moving only where motion is on, and true to the window."""

from __future__ import annotations

import os
from itertools import pairwise

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QRect, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from tabmancer.desktop import look, teamgraph, tour


@pytest.fixture
def card(tmp_path, monkeypatch):
    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path / "cfg"))
    app = QApplication.instance() or QApplication([])
    host = QWidget()
    host.resize(1130, 680)
    host.show()
    overlay = tour.TourOverlay(host, look.ACCENT)
    overlay.show()
    app.processEvents()
    yield overlay
    host.close()
    host.deleteLater()
    app.processEvents()


def parts(overlay: tour.TourOverlay) -> list[QWidget]:
    return [overlay.badge_lbl, overlay.title_lbl, overlay.picture, overlay.body_lbl, overlay.dots_lbl, overlay.next_btn]


@pytest.mark.parametrize("wide", [1130, 420, 330])
def test_no_card_cuts_its_words_at_any_width(card, wide) -> None:
    card.parentWidget().resize(wide, 680)
    for step in range(len(tour.TOUR_STEPS)):
        card.step = step
        card._render_step()
        QApplication.processEvents()
        for label in (card.title_lbl, card.body_lbl):
            assert label.height() >= label.heightForWidth(label.width()), (step, label.text()[:30])
        shown = parts(card)
        for above, below in pairwise(shown):
            assert above.geometry().bottom() < below.geometry().top(), (step, above, below)
        assert card.rect().contains(QRect(card.next_btn.geometry()))
        assert card.parentWidget().rect().contains(card.geometry())


def test_each_card_has_a_picture_that_is_drawn(card) -> None:
    for step, info in enumerate(tour.TOUR_STEPS):
        card.step = step
        card._render_step()
        QApplication.processEvents()
        assert card.picture.height() == tour.Picture.TALL[info.picture]
        drawn = card.picture.grab().toImage()
        ground = drawn.pixelColor(0, drawn.height() - 1)
        inked = sum(drawn.pixelColor(x, y) != ground for x in range(0, drawn.width(), 6) for y in range(0, drawn.height(), 6))
        assert inked > 30, info.picture


def test_the_pictures_stand_with_motion_off_and_go_on_with_it(card, monkeypatch) -> None:
    card._render_step()
    assert card.picture.clock.isActive()
    monkeypatch.setattr(teamgraph, "motion", lambda: "off")
    for step in range(len(tour.TOUR_STEPS)):
        card.step = step
        card._render_step()
        assert not card.picture.clock.isActive()
        assert not card.picture.grab().isNull()


def test_the_pictures_rest_while_the_card_is_out_of_sight(card) -> None:
    card._render_step()
    assert card.picture.clock.isActive()
    card.hide()
    assert not card.picture.clock.isActive()
    card.show()
    assert card.picture.clock.isActive()


def test_the_keys_it_teaches_are_the_windows_own() -> None:
    from tabmancer.desktop import commandbar, main

    own = {key for _group, keys in main.WINDOW_KEYS for key, _action, _words in keys} | {commandbar.KEY}
    assert {key for key, _words in tour.KEYS} <= own


def test_the_arrows_turn_the_cards_and_esc_ends_it(card) -> None:
    done = []
    card.finished.connect(lambda: done.append(True))
    QTest.keyClick(card, Qt.Key.Key_Right)
    assert card.step == 1
    QTest.keyClick(card, Qt.Key.Key_Left)
    assert card.step == 0
    QTest.keyClick(card, Qt.Key.Key_Escape)
    assert done == [True]
