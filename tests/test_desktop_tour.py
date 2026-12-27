"""The Quick Tour: every card whole at every width, its picture drawn, moving only where motion is on, and true to the window."""

from __future__ import annotations

import os
from itertools import pairwise

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QImage, QPainter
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


def team_picture(wide: int, lively: bool) -> tour.Picture:
    picture = tour.Picture()
    picture.shown, picture.lively = "team", lively
    picture.setFixedSize(wide, tour.Picture.TALL["team"])
    return picture


@pytest.mark.parametrize("wide", [412, 300, 240])
def test_the_teams_messages_stay_in_their_picture(card, wide) -> None:
    """A whole round and a little more, with room above and below: no more than a few squares leave it."""
    picture, room = team_picture(wide, True), 20
    tall, talk = picture.height(), picture.talking(True)
    for k in range(int((talk.lasts + 1) / 0.12)):
        drawn = QImage(wide, tall + 2 * room, QImage.Format.Format_ARGB32)
        drawn.fill(0)
        p = QPainter(drawn)
        p.translate(0, room)
        picture.draw_team(p, k * 0.12)
        p.end()
        out = sum(drawn.pixelColor(x, y).alpha() > 40 for y in (*range(room), *range(room + tall, tall + 2 * room)) for x in range(0, wide, 2))
        assert out < 24, (k * 0.12, out)
        under, over = talk.squares(k * 0.12)
        assert all(-4 <= q.x <= wide + 4 for q in (*under, *over)), k * 0.12


def test_what_a_team_says_goes_from_one_head_to_the_other(card) -> None:
    talk = team_picture(412, True).talking(True)
    for flow, (one, other, *_rest) in zip(talk.flows, tour.SAID, strict=True):
        a, b = talk.heads[one], talk.heads[other]
        begins, ends = flow.nose(flow.leaves + 0.02), flow.nose(flow.lands)
        assert abs(begins[0] - a.x) < 2 * a.r and abs(ends[0] - b.x) < 2 * b.r, (one, other)
        under, over = talk.squares((flow.leaves + flow.lands) / 2)
        assert len(under) + len(over) > 30, (one, other)
    under, over = talk.squares(talk.lasts - 0.1)
    assert not under and not over


def test_who_gets_a_job_in_the_picture_works_till_it_says_it_is_done(card) -> None:
    talk = team_picture(412, True).talking(True)
    got, done = talk.heard[0].heard, talk.heard[-1].told
    at = {when: talk.works("helmet", when)[0] for when in (0.0, got - 0.1, got + 0.1, done - 0.1, done + 0.1, talk.lasts + 0.1, talk.lasts + got + 0.1)}
    assert list(at.values()) == ["waiting", "waiting", "working", "working", "waiting", "waiting", "working"]
    assert {talk.works("goggles", when)[0] for when in at} == {"working"}


@pytest.mark.parametrize("motion", ["calm", "off"])
def test_with_motion_reduced_one_message_stands_on_its_way(card, monkeypatch, motion) -> None:
    monkeypatch.setattr(teamgraph, "motion", lambda: motion)
    card.step = next(k for k, info in enumerate(tour.TOUR_STEPS) if info.picture == "team")
    card._render_step()
    assert card.picture.clock.isActive() == (motion == "calm")
    talk = card.picture.talking(card.picture.clock.isActive())
    assert len(talk.flows) == 1
    under, over = talk.squares(0.0)
    assert len(under) + len(over) > 30
    assert all(talk.squares(now) == (under, over) for now in (0.7, 3.3, 9.0))
