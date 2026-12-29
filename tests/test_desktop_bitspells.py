"""Tabmancer's small spells (bitspells): each drawable all through and over by itself, its line on nothing you may read, none
while somebody waits or it speaks, and only a few an hour. Skipped without the desktop extra."""

import importlib
import itertools
import os
import random

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

from PySide6.QtCore import QPointF, QRect, QRectF
from PySide6.QtGui import QImage, QPainter
from test_desktop_bitpet import qapp, settle, stage  # noqa: F401 - fixtures too

from tabmancer.desktop import bitoften, bitpet, bitspells

HARM = ("rm", "reset", "kill", "del", "drop", "format", "sudo", "force", "clean")


@pytest.fixture
def ready(qapp, stage, monkeypatch):  # noqa: F811
    _host, pet, _ = stage()
    settle(qapp, pet)
    monkeypatch.setattr(pet.stage, "floors", list)  # no panels: open space over the window's bottom, as in Space
    pet.life.set_ledges(pet.ledges())
    pet.life.put_on(bitpet.WINDOW_FLOOR, 0.6)
    pet.life.rest()
    pet.draw()
    return pet


@pytest.mark.parametrize("kind", sorted(bitspells.SPELLS))
def test_each_is_whole_all_through_and_ends_with_nothing_left(ready, kind):
    code = bitspells.SPELLS[kind].code
    assert not set(code.replace("(", " ").split()) & set(HARM)
    assert ready.cast(kind) and ready.life.action == f"spell {kind}"
    show, seen = ready.stage.glow.spell, 0
    while ready.life.action == f"spell {kind}":
        ready.step()
        pose = ready.life.posed
        assert 0.7 < pose.squash < 1.3 and pose.lift < 30
        image = QImage(ready.stage.window().size(), QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(0)
        painter = QPainter(image)
        show.draw(painter)
        painter.end()
        spot = image.copy(QRect(show.at.toPoint(), show.area().size()).intersected(image.rect()))
        seen += any(spot.pixelColor(x, y).alpha() for x in range(0, spot.width(), 2) for y in range(0, 14, 2))
        assert seen < 200
    assert seen > 25  # long enough to read
    settle(ready, ready)
    assert ready.stage.glow.spell is None


def test_its_line_is_on_no_face_no_panel_and_not_on_itself(ready, monkeypatch):
    size = bitspells.size("boo")
    free = ready.room_for(*size)
    assert free is not None
    area = ready.stage.area()
    box = QRectF(free, QPointF(free.x() + size[0], free.y() + size[1]))
    assert QRectF(area).contains(box) and not box.intersects(QRectF(ready.at))
    corner = area.topLeft()
    head = (free.x() - corner.x(), free.y() - corner.y(), free.x() - corner.x() + 40, free.y() - corner.y() + 40)
    monkeypatch.setattr(ready, "not_over", lambda: [head])
    other = ready.room_for(*size)
    assert other is None or other != free
    monkeypatch.setattr(ready, "not_over", list)
    words = QRect(free.toPoint(), QRect(0, 0, *size).size()).translated(size[0] + 6, 0)  # a name right beside it
    monkeypatch.setattr(ready, "written", lambda: lambda: [words])
    other = ready.room_for(*size)
    assert other is None or not QRectF(other.x() - 12, other.y() - 8, size[0] + 24, size[1] + 16).intersects(QRectF(words))
    monkeypatch.setattr(ready, "not_over", lambda: [(0, 0, 4000, 4000)])
    assert ready.room_for(*size) is None and not ready.command("spell") and ready.life.resting()


def test_none_while_somebody_waits_or_there_is_something_to_read_or_it_is_calm(ready, monkeypatch):
    assert ready.may_cast()
    for name in ("waiting", "asking"):
        setattr(ready.life, name, 1)
        assert not ready.command("spell")
        setattr(ready.life, name, 0)
    ready.life.calm = True
    assert not ready.command("spell")
    ready.life.calm = False
    monkeypatch.setattr(ready, "nothing_over", lambda: False)
    assert not ready.command("spell")
    monkeypatch.setattr(ready, "nothing_over", lambda: True)
    assert ready.command("spell")


def test_what_it_says_or_somebody_waiting_ends_it_at_once(ready):
    for how in (lambda: ready.say("hello"), lambda: ready.set_mood(0, 1), lambda: ready.life.lift()):
        ready.hush()
        ready.set_mood(0, 0)
        ready.life.put_on(bitpet.WINDOW_FLOOR, 0.6)
        ready.life.rest()
        ready.draw()
        assert ready.cast("sleep")
        for _ in range(12):
            ready.step()
        how()
        ready.step()
        assert ready.stage.glow.spell is None and not ready.life.action.startswith("spell")


def test_the_menu_casts_one_and_not_the_same_one_twice_on_end(ready):
    menu = ready.build_menu()
    one = next(action for action in menu.actions() if action.text() == "Cast a spell")
    assert one.isEnabled()
    seen = []
    for _ in range(12):
        ready.life.rest()
        assert ready.command("spell")
        seen.append(ready.last_spell)
    assert all(a != b for a, b in itertools.pairwise(seen)) and len(set(seen)) > 3
    menu.deleteLater()


@pytest.mark.parametrize("working", (False, True))
def test_a_few_an_hour_and_never_one_soon_after_another(working):
    rng, since, times = random.Random(4), 0.0, 0
    moves = sum(bitoften.FLIGHTS.values()) + sum((bitoften.AT_WORK if working else bitoften.ABOUT).values())
    for _ in range(200 * moves):  # so many hours
        since += 3600 / moves
        if bitoften.spell(rng, since, working):
            assert since >= bitoften.SPELLS_APART_S
            since, times = 0.0, times + 1
    assert abs(times / 200 - bitoften.SPELLS) < 0.4


def test_asked_for_where_there_is_no_room_it_says_so(ready, monkeypatch):
    monkeypatch.setattr(ready, "room_for", lambda *size: None)
    menu = ready.build_menu()
    next(action for action in menu.actions() if action.text() == "Cast a spell").trigger()
    assert ready.speech is not None and ready.speech[0] == "No room for a spell here." and ready.life.resting()
    ready.hush()
    ready.set_mood(0, 1)
    ready.asked_spell()  # somebody waits: not a word about spells
    assert ready.speech is None or "spell" not in ready.speech[0]
    menu.deleteLater()
