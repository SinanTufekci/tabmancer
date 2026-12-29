"""How the robot is made up (desktop/bitfine.py): its staff comes and goes by growing, its cape goes after it, its flame and
its ghost cost no new figure, and red reads on all of it. Skipped without the desktop extra."""

import importlib
import itertools
import os
import random
from dataclasses import replace

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QColor, QImage, QPainter
from test_desktop_bitpet import qapp, settle, stage  # noqa: F401 - fixtures too

from tabmancer import bitart
from tabmancer.bitart import Arm, Pose
from tabmancer.desktop import bitbody, bitfine, bitpet
from tabmancer.desktop.bitbody import Body
from tabmancer.desktop.bitfine import Fine

FLOOR = bitpet.Ledge("floor", 40.0, 0.0, 200.0)
ROOM = (260.0, 60.0)
EMPTY = Fine(left=Arm("hang", 9.0), right=Arm("hang", 9.0))
FULL = replace(EMPTY, prop="box", prop_at=(55.0, 64.0), left=Arm("reach", to=(43, 65), front=True), right=Arm("reach", to=(67, 65), front=True))


def standing() -> bitpet.Life:
    bit = bitpet.Life(random.Random(3))
    bit.set_ledges((FLOOR,))
    bit.put_on("floor", 0.4)
    bit.rest()
    return bit


def drawn(pose: Pose) -> QImage:
    image = QImage(400, 320, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(0)
    p = QPainter(image)
    p.translate(200, 280)
    bitfine.paint(p, bitart.Frame(pose), 3.0)
    p.end()
    return image


def red(image: QImage) -> int:
    found = 0
    for x in range(0, image.width(), 2):
        for y in range(0, image.height(), 2):
            c = image.pixelColor(x, y)
            found += c.alpha() > 200 and c.red() > 200 and c.red() > 2 * c.green()
    return found


def test_its_staff_goes_as_its_hands_fill_and_comes_back_a_little_each_frame():
    body = Body()
    body.snap(EMPTY)
    for wanted, end in ((FULL, 0.0), (EMPTY, 1.0)):
        shares = []
        for _ in range(40):
            body.step(wanted)
            shares.append(bitfine.staff_of(body.show(wanted)))
        steps = [abs(a - b) for a, b in itertools.pairwise(shares)]
        assert shares[-1] == end and max(steps) < 0.25, shares
        assert sum(0.02 < share < 0.98 for share in shares) >= 5
        assert body.settled


def test_its_cape_flies_behind_it_and_hangs_still_again():
    body = Body()
    body.snap(EMPTY)
    for _ in range(20):
        body.step(EMPTY, wind=(-0.8, 0.1))
    assert body.show(EMPTY).blown[0] < -0.5 and not body.settled
    for _ in range(120):
        body.step(EMPTY)
    assert body.settled and body.show(EMPTY).blown == (0.0, 0.0)


def test_going_right_through_the_air_the_cape_is_blown_left_and_calm_not_at_all():
    bit = standing()
    bit.action, bit.vel_x, bit.vel_y = "hop", 2.0, 0.0
    assert bit.wind()[0] < -0.4 and abs(bit.wind()[1]) < 0.3
    bit.calm = True
    assert bit.wind() == (0.0, 0.0)


def test_a_flicker_draws_the_figure_no_second_time_and_calm_has_none():
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    bit, sprites = standing(), bitpet.Sprites()
    keys = set()
    for _ in range(len(bitfine.FLICKER)):
        bit.flame += 1
        keys.add(sprites.get(bit.picture(bitart.ACCENT))[0])
    assert len(sprites.bases) == 1 and len(keys) == 4  # and those four are kept
    bit.calm = True
    assert len({bit.picture(bitart.ACCENT).pose for bit.flame in range(5)}) == 1
    assert app is not None


def test_now_and_then_its_eyes_go_off_and_on_as_a_cursor_and_calm_never():
    for calm in (False, True):
        bit = standing()
        bit.calm = calm
        seen = []
        for _ in range(3):
            bit.blink()
            for _ in range(20):
                bit.advance(*ROOM)
                seen.append(bit.picture(bitart.ACCENT).pose.off)
        assert any(seen) != calm and not seen[-1]


def test_the_line_behind_a_throw_is_in_its_spirits_light_not_the_accent():
    from PySide6.QtWidgets import QApplication, QWidget
    app = QApplication.instance() or QApplication([])
    window = QWidget()
    window.resize(200, 100)
    glow = bitpet.Glow(window)
    glow.colour = QColor("#d97757")
    glow.trail(20, 50, 180, 50)
    image = QImage(200, 100, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(QColor("#0b0b0d"))
    glow.render(image)
    c = image.pixelColor(100, 50)
    assert c.green() > c.blue() > c.red() + 20, c.getRgb()
    glow.clear_puffs()
    assert app is not None


@pytest.mark.parametrize("turn", (-30.0, -8.0, 0.0, 8.0, 30.0, 180.0))
def test_its_ghost_is_on_the_other_side_than_its_staffs_flame(turn, monkeypatch):
    seen = []
    monkeypatch.setattr(bitfine, "ghost", lambda p, x, *rest: seen.append(x))
    pose = Fine(turn=turn, body=turn, ghost=1.0, right=bitart.Arm("raise", 10.0))
    image = QImage(200, 200, QImage.Format.Format_ARGB32_Premultiplied)
    painter = QPainter(image)
    bitfine.Drawing(pose).under(painter)
    painter.end()
    flame = bitfine.staff_ends(pose)[0].x() - bitfine.BOX[0] / 2
    assert len(seen) == 1 and (seen[0] - 55) * flame < 0


def test_a_call_is_red_on_its_star_its_flame_and_its_hem():
    calm, called = replace(EMPTY, beacon=1.0), replace(EMPTY, beacon=1.0, beacon_colour=bitart.RED)
    assert red(drawn(calm)) == 0 and red(drawn(called)) > 40
    other = replace(EMPTY, beacon=1.0, beacon_colour=(90, 120, 250))  # a theme's accent: its own light all the same
    assert drawn(other) == drawn(calm)


@pytest.mark.parametrize("how", ("never", "sometimes", "always"))
def test_the_ghost_is_there_when_it_is_said_to_be(monkeypatch, how):
    monkeypatch.setattr(bitfine, "GHOST", how)
    bit = standing()
    awake = bitfine.Drawing(bit.picture(bitart.ACCENT).pose).f.ghost
    bit.start("sleep", 10 ** 4)
    first = None
    for _ in range(60):
        bit.advance(*ROOM)
        first = first if first is not None else bitfine.Drawing(bit.picture(bitart.ACCENT).pose).f.ghost
    asleep = bitfine.Drawing(bit.picture(bitart.ACCENT).pose).f.ghost
    assert (awake, asleep) == {"never": (0, 0), "sometimes": (0, 1), "always": (1, 1)}[how]
    assert how != "sometimes" or first < 0.2  # it comes slowly


def test_on_a_slim_floor_its_staff_is_put_away_and_its_cape_close():
    bit = standing()
    bit.set_ledges((replace(FLOOR, slim=True),))
    pose = bitfine.fine(bit.wanted().pose)
    assert bitfine.staff_of(pose) == 0 and pose.snug
    assert bitbody.STAFF > 0


def test_the_flame_flares_as_it_is_said_at_once_and_draws_no_new_figure():
    body, big = Body(), replace(EMPTY, flare=1.8)
    body.snap(EMPTY)
    body.step(replace(big, tilt=6.0))
    assert body.show(replace(big, tilt=6.0)).flare == 1.8 and big.core() == EMPTY.core()
    assert drawn(big) != drawn(EMPTY)


def test_where_its_staffs_flame_and_foot_are_is_where_they_are_drawn():
    for pose in (EMPTY, replace(EMPTY, right=Arm("raise", 10.0)), replace(EMPTY, lean=8.0, lift=6.0)):
        flame, foot = bitfine.staff_ends(pose)
        image, k = drawn(pose), 3.0
        x, y = 200 + (flame.x() - bitfine.BOX[0] / 2) * k, 280 + (flame.y() - bitfine.BOX[1] + 1) * k
        c = image.pixelColor(round(x), round(y))
        assert c.green() > 200 and c.alpha() == 255, (pose, c.getRgb())
        assert foot.y() > flame.y() + 20 and foot.y() <= bitfine.BOX[1]


def test_at_the_windows_sides_all_of_it_is_in_sight(qapp, stage):  # noqa: F811
    host, pet, _ = stage()
    settle(qapp, pet)
    for along in (0.0, 1.0):
        assert pet.life.put_on(bitpet.WINDOW_FLOOR, along)
        pet.life.rest()
        pet.draw()
        assert pet.at.left() >= bitpet.EDGE - 1 and pet.at.right() <= host.width() - bitpet.EDGE + 1


def test_what_it_pushes_off_with_is_squares_on_the_floor_and_in_the_air(qapp, stage):  # noqa: F811
    _host, pet, _ = stage()
    settle(qapp, pet)
    glow, life = pet.stage.glow, pet.life
    life.put_on(bitpet.WINDOW_FLOOR, 0.5)
    life.rest()
    life.fx_events.append(("ring", life.x, life.y, 0.0, 0.0))
    pet.step()
    assert glow.blows and not glow.puffs
    glow.clear_puffs()
    life.fx_events.append(("ring", life.x, life.y - 40.0, 0.0, 0.0))
    pet.step()
    assert len(glow.puffs) == 6 and not glow.blows and all(puff[6] == 4.0 for puff in glow.puffs)
