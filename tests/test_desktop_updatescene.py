"""Bit's workshop in the update's card (updatescene.py): the arm changes its parts as the packages come."""

from __future__ import annotations

import os

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):
    import importlib

    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint
from PySide6.QtGui import QColor, QImage, QRegion
from PySide6.QtWidgets import QApplication, QWidget

from tabmancer import updating
from tabmancer.desktop import updatescene
from tabmancer.desktop.bitfine import PIECES
from tabmancer.desktop.updatescene import IDLE, LONG, STAGES, Scene

ENDS = {"antenna", "left ear", "right ear"}
NAMES = ("tabmancer", "pyside6-essentials", "shiboken6", "rich", "psutil")
GROUND = QColor("#0e0e11")


def parts(*done: str) -> tuple[updating.Part, ...]:
    return tuple(updating.Part(name, 1.0, name in done) for name in NAMES)


def now(stage: str, *done: str, **more) -> updating.Progress:
    return updating.Progress(stage, "9.9.9", parts(*done), **more)


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-tests"])


@pytest.fixture
def scene(qapp):
    made = []

    def make(motion="full", wide=294):
        shown = Scene("#d97757", "9.9.8", motion)
        shown.resize(wide, 183)
        made.append(shown)
        return shown

    yield make
    for shown in made:
        shown.let_go()
        shown.deleteLater()


def on(scene: Scene, seconds: float) -> None:
    for _ in range(round(seconds * 30)):
        scene.move(1 / 30)


def picture(scene: Scene) -> QImage:
    image = QImage(scene.width(), scene.height(), QImage.Format.Format_RGB32)
    image.fill(GROUND)
    scene.render(image, QPoint(), QRegion(), QWidget.RenderFlag.DrawChildren)
    return image


def test_which_part_of_bit_a_package_is():
    assert updatescene.here(()) == set()
    assert updatescene.here(parts("tabmancer")) == {"chest"}
    assert updatescene.here(parts("pyside6-essentials")) == set()  # Qt comes in more than one
    assert updatescene.here(parts("pyside6-essentials", "shiboken6")) == {"screen"}
    assert updatescene.here(parts("rich", "psutil")) == ENDS
    assert updatescene.here(parts(*NAMES)) == set(PIECES)


def test_a_part_is_put_in_once_its_package_is_here_and_the_old_one_is_in_the_box(scene):
    shop = scene()
    shop.tell(now("preparing"))
    on(shop, 20)
    assert not shop.fitted and not shop.crated
    shop.tell(now("preparing", "tabmancer"))
    on(shop, 5)
    assert shop.fitted == {"chest"} and shop.crated == ["chest"] and not shop.off
    shop.tell(now("preparing", *NAMES))
    on(shop, 9)
    assert shop.fitted == set(PIECES) and sorted(shop.crated) == sorted(PIECES) and not shop.off


def test_with_nothing_told_the_arm_has_something_to_do_for_as_long_as_it_takes(scene):
    shop, done = scene(), []
    shop.tell(updating.Progress("preparing", "9.9.9"))
    for _ in range(60 * 30):
        shop.move(1 / 30)
        if shop.job is not None and (not done or done[-1] != shop.job.what):
            done.append(shop.job.what)
    assert done[0] == "enter" and set(IDLE) <= set(done) and not shop.fitted
    assert all(a != b for a, b in zip([w for w in done if w in IDLE], [w for w in done if w in IDLE][1:], strict=False))


def test_ready_before_the_arm_is_all_the_rest_goes_in_at_once(scene):
    shop = scene()
    shop.tell(now("preparing"))
    on(shop, 1.5)
    shop.tell(now("trying", *NAMES))
    on(shop, 4.5)
    assert shop.fitted == set(PIECES) and shop.clean == 1 and shop.job is None and shop.arm == 0
    assert shop.flip == 0  # not in its place yet: the stand has the old number
    shop.tell(now("swapping", *NAMES, asked=True))
    on(shop, 2)
    assert shop.flip == 1 and shop.bench == 0


def test_put_in_place_by_pip_there_is_nothing_to_wait_for_but_the_end(scene):
    shop = scene()
    shop.tell(updating.Progress("swapping", "9.9.9", touched=True))
    on(shop, 8)
    assert not shop.fitted and shop.flip == 0 and shop.arm == 1
    shop.tell(updating.Progress("ready", "9.9.9", touched=True))
    on(shop, 6)
    assert shop.fitted == set(PIECES) and shop.flip == 1  # it is in its place already


@pytest.mark.parametrize(("stage", "touched", "kept"), [("cancelled", False, False), ("failed", False, False), ("failed", True, True)])
def test_its_old_parts_come_back_unless_something_was_changed(scene, stage, touched, kept):
    shop, over = scene(), []
    shop.over.connect(lambda: over.append(shop.t))
    shop.tell(now("preparing", "tabmancer", "pyside6-essentials", "shiboken6"))
    on(shop, 9)
    assert shop.fitted == {"chest", "screen"}
    shop.tell(now(stage, "tabmancer", touched=touched))
    on(shop, 8)
    assert shop.fitted == ({"chest", "screen"} if kept else set()) and bool(shop.crated) == kept
    assert len(over) == (1 if stage == "cancelled" else 0)


@pytest.mark.parametrize("at", [0.3, 0.8, 1.1, 1.4, 1.9])
def test_called_off_in_the_middle_of_a_part_nothing_is_missing_from_it(scene, at):
    shop = scene()
    shop.tell(now("preparing", *NAMES))
    on(shop, LONG["enter"] + at)
    shop.tell(now("cancelled", *NAMES))
    on(shop, 7)
    assert not shop.fitted and not shop.off and not shop.crated and shop.done_with


@pytest.mark.parametrize("motion", ["calm", "off"])
@pytest.mark.parametrize("stage", STAGES)
def test_calm_or_with_motion_off_a_stage_is_a_still_picture(scene, stage, motion):
    shop = scene(motion)
    shop.show()
    shop.tell(now(stage, "tabmancer"))
    assert not shop.ticker.isActive() and shop.job is None and not shop.off
    first = picture(shop)
    assert first == picture(shop)


def test_its_clock_stands_while_it_is_out_of_sight_and_is_slow_while_it_waits(scene):
    shop = scene()
    shop.tell(now("preparing"))
    assert not shop.ticker.isActive()
    shop.show()
    assert shop.ticker.isActive()
    shop.hide()
    assert not shop.ticker.isActive()
    shop.show()
    shop.tell(now("ready", *NAMES))
    slow = 0
    for _ in range(400):
        shop.step()
        slow += shop.ticker.interval() == updatescene.NAP
    assert slow > 20
    shop.let_go()
    assert not shop.ticker.isActive()


@pytest.mark.parametrize("wide", [294, 238])
def test_every_stage_can_be_drawn_and_bit_is_in_it(scene, wide):
    for stage in STAGES:
        shop = scene(wide=wide)
        shop.tell(now(stage, "tabmancer", asked=stage == "swapping"))
        for _ in range(8):
            on(shop, 0.45)
            image = picture(shop)
            middle = round(wide * updatescene.BIT / updatescene.WIDE)
            seen = sum(image.pixelColor(x, y) != GROUND for x in range(middle - 30, middle + 30, 5) for y in range(70, 150, 5))
            assert seen > 80, stage


def test_an_arm_reaches_its_hand_wherever_that_is(scene):
    shop = scene()
    for what in (*IDLE, "rest", "chest", "screen", "ends", "all", "back"):
        shop.begin(what)
        assert shop.job.path[-1][0] == pytest.approx(LONG[what])
        assert all(a[0] < b[0] for a, b in zip(shop.job.path, shop.job.path[1:], strict=False))
        for _, (x, y) in shop.job.path:
            assert 0 <= x <= updatescene.WIDE and updatescene.RAIL < y < updatescene.FLOOR
