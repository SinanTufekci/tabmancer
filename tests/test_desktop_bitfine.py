"""Bit as the window draws it (desktop/bitfine.py): every pose there is, at every sharpness of a screen; its hands off the
floor and its shoes on it; its eyes; which pixels are its own; flames and light round it. How it lives with it:
test_desktop_bitpet.py. Skipped without the desktop extra (pip install "tabmancer[desktop]")."""

import importlib
import os

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

from PySide6.QtCore import QPoint, QRect
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QApplication

from tabmancer import bitart, bitmoves
from tabmancer.desktop import bitfine
from tabmancer.desktop.bitfine import BOX, EYES, OVER, Eye, Fine, Sprite

FLOOR = OVER[1] + BOX[1] - 1  # the row of a picture its feet stand on
MIDDLE = OVER[0] + BOX[0] // 2


@pytest.fixture(scope="module", autouse=True)
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-tests"])


def poses():
    """Every move at five of its frames, every eye, all round a turn, everything it can hold."""
    for name in bitmoves.TRAITS:
        for beat in (0, 6, 14, 27, 61):
            yield f"{name} {beat}", bitmoves.frame(name, bitmoves.Context(beat=beat, frame=beat, gait=beat / 7,
                                                                         distance=beat * 1.2)).pose
    for eyes in bitart.EYES:
        yield f"eyes {eyes}", bitart.Pose(eyes=eyes)
    for turn in range(0, 360, 20):
        yield f"turned {turn}", bitart.Pose(turn=float(turn))
        yield f"sitting, turned {turn}", bitart.Pose(turn=float(turn), sitting=True)
    for prop in bitart.PROPS:
        yield f"with {prop}", bitart.Pose(prop=prop, prop_at=(55.0, 66.0), prop_turn=30.0)


def test_every_pose_there_is_is_drawn_whole_inside_its_picture():
    edge = QRect(0, 0, OVER[0] + BOX[0] + OVER[2], OVER[1] + BOX[1] + OVER[3])
    for name, pose in poses():
        own = Sprite(pose, 1.0).own
        box = own.boundingRect()
        assert edge.adjusted(1, 1, -1, -1).contains(box), (name, box)
        assert sum(r.width() * r.height() for r in own) > 700, name  # all of Bit, not a part
        assert box.bottom() <= FLOOR + 1, (name, box)  # nothing of it in the floor


@pytest.mark.parametrize("ratio", (1.0, 1.25, 1.5, 2.0))
def test_a_picture_is_as_sharp_as_the_screen_and_its_own_pixels_are_the_windows(ratio):
    sprite = Sprite(bitart.Pose(), ratio)
    picture = sprite.picture()
    size = picture.deviceIndependentSize()
    assert picture.devicePixelRatio() == ratio and picture.width() >= round(98 * ratio)
    assert abs(size.width() - 98) < 1 and abs(size.height() - 88) < 1
    plain = Sprite(bitart.Pose(), 1.0).own.boundingRect()
    own = sprite.own.boundingRect()
    assert abs(own.left() - plain.left()) <= 1 and abs(own.bottom() - plain.bottom()) <= 1
    assert sprite.own.contains(QPoint(MIDDLE, OVER[1] + 20)) and not sprite.own.contains(QPoint(2, 2))


def test_it_stands_on_its_shoes_its_hands_off_the_floor():
    own = Sprite(bitart.Pose(), 1.0).own
    lowest = [x for x in range(98) if own.contains(QPoint(x, FLOOR - 1))]
    assert lowest and min(lowest) >= MIDDLE - 11 and max(lowest) <= MIDDLE + 11  # its shoes, under its body
    hands = [y for y in range(98) for x in (*range(MIDDLE - 18, MIDDLE - 13), *range(MIDDLE + 14, MIDDLE + 19))
             if own.contains(QPoint(x, y))]
    assert max(hands) <= FLOOR - 2


def test_a_hop_lifts_its_shoes_and_a_step_moves_one_of_them():
    assert Sprite(bitart.Pose(lift=10.0), 1.0).own.boundingRect().bottom() < FLOOR - 3
    still, step = Sprite(Fine(), 1.0), Sprite(Fine(steps=(0.0, 9.0)), 1.0)
    assert still.own.boundingRect().left() == step.own.boundingRect().left()
    row = FLOOR - 1
    assert max(x for x in range(98) if step.own.contains(QPoint(x, row))) >= 3 + max(
        x for x in range(98) if still.own.contains(QPoint(x, row)))


def test_an_eye_goes_from_one_look_to_another_and_a_shut_one_is_still_a_line():
    a, b = EYES["open"], EYES["happy"]
    assert a.to(b, 0.0) == a and a.to(b, 1.0).numbers() == pytest.approx(b.numbers())
    half = a.to(b, 0.5)
    assert a.w < half.w < b.w and isinstance(half, Eye)
    for name, eye in EYES.items():
        for side in (-1, 1):
            box = bitfine._lidded(eye, side).boundingRect()
            assert 1.5 <= box.height() <= 13 and 6 <= box.width() <= 11, (name, box)
    lids = Sprite(Fine(lids=(EYES["closed"], EYES["open"])), 2.0).image
    left, right = (sum(lids.pixelColor(x, y).lightness() > 200 for y in range(62, 92) for x in span)
                   for span in (range(74, 94), range(98, 120)))
    assert 0 < left < right * 0.75  # one of them shut


def test_with_its_jetpack_the_flames_come_out_under_it_and_bit_itself_stays_the_same():
    pose = bitart.Pose(lift=3.0, tucked=True)
    sprite = Sprite(pose, 1.0)
    plain, burning = sprite.picture(shadow=False).toImage(), sprite.picture(jet=(1.1, 3, 1), shadow=False).toImage()
    under = range(FLOOR + 1, burning.height())
    assert not any(plain.pixelColor(x, y).alpha() for y in under for x in range(98))
    hot = [(x, y) for y in under for x in range(98) if burning.pixelColor(x, y).alpha() > 60]
    fire = burning.pixelColor(*hot[0])
    assert len(hot) > 20 and fire.green() > fire.red() and fire.green() > fire.blue()  # the spirit's green
    assert not any(burning.pixelColor(x, burning.height() - 1).alpha() > 40 for x in range(98))  # none cut off
    out = bitfine.nozzles(pose)
    assert abs((out[0].x() + out[1].x()) / 2 - BOX[0] / 2) < 0.01 and out[0].y() == out[1].y()  # one on each side
    blue = sprite.picture(jet=(0.65, 3, 1), shadow=False).toImage()  # floating: short and blue
    seen = [blue.pixelColor(x, y) for y in range(FLOOR - 6, FLOOR + 4) for x in range(98)]
    assert sum(c.blue() > 200 and c.blue() - c.red() > 60 for c in seen) > 5


def test_its_lamp_lights_the_air_round_it_brighter_the_brighter_it_is():
    def round_it(beacon: float) -> int:
        image = Sprite(bitart.Pose(beacon=beacon), 1.0).picture().toImage()
        own = Sprite(bitart.Pose(beacon=beacon), 1.0).own
        return sum(image.pixelColor(x, y).alpha() for y in range(4, 30) for x in range(MIDDLE - 14, MIDDLE + 14)
                   if not own.contains(QPoint(x, y)))

    assert round_it(0.1) == 0 < round_it(0.6) < round_it(1.0)


def test_painted_straight_onto_a_window_it_keeps_to_what_the_painter_shows():
    """In the loading, Wrapped and the update's card it is painted at its size there: a clip set before holds."""
    image = QImage(200, 160, QImage.Format.Format_RGB32)
    image.fill(QColor("#0e0e11"))
    p = QPainter(image)
    p.setClipRect(QRect(0, 0, 100, 160))
    p.translate(100, 150)
    bitfine.paint(p, bitart.Frame(bitart.Pose(prop="laptop", blush=True)), 2.4)
    p.end()
    ground = QColor("#0e0e11")
    assert any(image.pixelColor(x, 80) != ground for x in range(100))
    assert all(image.pixelColor(x, y) == ground for x in range(100, 200) for y in range(0, 160, 3))


def test_what_it_carries_is_between_its_hands():
    """A card's picture goes where bitmoves holds a box, on a body that stands a little higher here."""
    at = bitfine.within(55.0, 66.0)
    assert at.x() == BOX[0] / 2 and BOX[1] - 14 < at.y() < BOX[1] - 7
    assert bitfine.around(QRect(100, 50, *BOX)) == QRect(100 - OVER[0], 50 - OVER[1], 98, 88)
