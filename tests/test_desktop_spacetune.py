"""The Teams space's settings (desktop/spacetune.py and the space's side of them in graphspace.py), offscreen: the
values kept in config.json and read back inside their ranges, each force and size acting on the space, a slider
moving the space live and the space still again after, calm motion settling once the slider pauses, Reset, and
the gear in the panel's head. Skipped without the desktop extra (pip install "tabmancer[desktop]")."""

import importlib
import json
import math
import os
from dataclasses import asdict, replace

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QToolButton, QWidget

from tabmancer.config import config_dir, merge_json, read_json
from tabmancer.desktop import graphspace as G
from tabmancer.desktop import look, spacetune
from tabmancer.desktop.spacetune import DEFAULT, Tuning

look.fonts_for_offscreen()


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-tests"])


@pytest.fixture(autouse=True)
def full_motion(monkeypatch):
    monkeypatch.setattr(G, "motion", lambda: "full")


@pytest.fixture(autouse=True)
def closed(qapp):
    yield
    for left in QApplication.topLevelWidgets():
        if isinstance(left, (G.GraphSpace, G.TeamsSpace, spacetune.TunePopover)):
            left.close()
            left.deleteLater()
    qapp.processEvents()


class Clock:
    def __init__(self) -> None:
        self.at = 100.0

    def __call__(self) -> float:
        return self.at


def members(team="shop", names=("lead", "api", "ui", "tests")) -> list[G.Member]:
    return [G.Member(team, name, name == "lead", "idle", "claude", f"{name} model", session=f"{team}-{name}")
            for name in names]


def made(qapp, shown=None, tuning=None):
    clock = Clock()
    space = G.GraphSpace(now=clock)
    if tuning is not None:
        space.space.tuning = tuning
    space.resize(640, 420)
    space.show()
    qapp.processEvents()
    space.set_members(shown or members() + members("docs", ("lead", "guides")))
    run(space, clock)
    return space, clock


def run(space, clock, most=2000) -> int:
    """Frames at 60 a second until nothing moves; how many it took."""
    for k in range(most):
        if not space.frames.isActive():
            return k
        clock.at += 0.016
        space.on_frame()
    raise AssertionError("still moving")


def spread(space, team="shop") -> float:
    """How far a team's members sit from their lead, on the mean."""
    nodes = space.space.nodes
    lead = nodes[f"{team}/lead"]
    others = [n for n in space.space.alive() if n.team == team and not n.lead]
    return sum(math.hypot(n.x - lead.x, n.y - lead.y) for n in others) / len(others)


# --- kept ---------------------------------------------------------------------------------------------------


def test_the_links_pull_softer_than_the_space_was_built_with():
    assert DEFAULT.link < 0.6 and DEFAULT.fade == G.NAMES_FROM
    assert all(getattr(DEFAULT, s.name) == 1.0 for s in spacetune.SLIDERS if s.name not in ("link", "fade"))
    for s in spacetune.SLIDERS:  # each default inside its slider
        assert s.low <= getattr(DEFAULT, s.name) <= s.high, s.name
    assert {s.name for s in spacetune.SLIDERS} == set(asdict(DEFAULT))


def test_nothing_saved_is_the_defaults_and_a_save_comes_back(qapp):
    assert spacetune.load() == DEFAULT
    merge_json("config.json", motion="calm")
    tuned = replace(DEFAULT, link=0.3, size=1.4, fade=0.6)
    assert spacetune.save(tuned)
    assert spacetune.load() == tuned
    saved = read_json("config.json")
    assert saved["motion"] == "calm" and saved[spacetune.KEY]["size"] == 1.4  # the rest of the file kept


def test_what_was_saved_is_read_inside_each_sliders_range_and_junk_is_the_default():
    merge_json("config.json", **{spacetune.KEY: {"link": True, "distance": 99, "repel": -4, "centre": "strong",
                                                  "thickness": float("nan"), "size": None, "fade": 0.7}})
    tuned = spacetune.load()
    assert tuned.distance == 2.5 and tuned.repel == 0.2  # held at the slider's ends
    assert tuned.link == DEFAULT.link  # true is no number here
    assert (tuned.centre, tuned.thickness, tuned.size) == (1.0, 1.0, 1.0)
    assert tuned.fade == 0.7
    merge_json("config.json", **{spacetune.KEY: "loud"})
    assert spacetune.load() == DEFAULT
    (config_dir() / "config.json").write_text("not json", encoding="utf-8")
    assert spacetune.load() == DEFAULT


def test_a_slider_step_and_its_value_go_both_ways():
    for s in spacetune.SLIDERS:
        assert spacetune.from_step(s, 0) == s.low and spacetune.from_step(s, spacetune.STEPS) == s.high
        for value in (s.low, getattr(DEFAULT, s.name), s.high):
            assert abs(spacetune.from_step(s, spacetune.to_step(s, value)) - value) <= (s.high - s.low) / 200


# --- the space --------------------------------------------------------------------------------------------


def test_the_space_starts_with_the_saved_settings(qapp):
    spacetune.save(replace(DEFAULT, size=1.5))
    space, _ = made(qapp)
    assert space.space.tuning.size == 1.5
    lead = space.space.nodes["shop/lead"]
    assert lead.radius == G.RADIUS["lead"] * 1.5 and space.space.nodes[G.YOU].scale == 1.5


def test_each_force_lays_the_space_out_its_way(qapp, monkeypatch):
    measured = G.Node.measure

    def same_boxes(node):  # the names' boxes as wide whatever the font: the forces alone tell the layouts apart
        measured(node)
        if node.key != G.YOU:
            node.half = max(node.radius + 2, 26.0)

    monkeypatch.setattr(G.Node, "measure", same_boxes)
    base, _ = made(qapp, tuning=replace(DEFAULT, link=1.0))
    loose, _ = made(qapp, tuning=replace(DEFAULT, link=0.05))
    longer, _ = made(qapp, tuning=replace(DEFAULT, link=1.0, distance=2.0))
    pushed, _ = made(qapp, tuning=replace(DEFAULT, link=1.0, repel=3.0))
    assert spread(longer) > spread(base) * 1.3
    assert spread(pushed) > spread(base) * 1.15
    assert spread(loose) > spread(base)  # the links hold less: the push wins more

    def reach(space):
        return max(math.hypot(n.x, n.y) for n in space.space.alive())

    held, _ = made(qapp, tuning=replace(DEFAULT, centre=3.0))
    free, _ = made(qapp, tuning=replace(DEFAULT, centre=0.0))
    assert reach(held) < reach(free)


def test_size_thickness_and_fade_show_their_way(qapp):
    space, _ = made(qapp)
    link = next(link for link in space.space.links.values() if link.kind == "lead")
    built = space.width_of(link)
    space.tune(replace(space.space.tuning, thickness=2.0))
    assert space.width_of(link) == pytest.approx(built * 2)
    lead = space.space.nodes["shop/lead"]
    small = (lead.radius, lead.below)
    space.tune(replace(space.space.tuning, size=1.6))
    assert lead.radius == pytest.approx(small[0] * 1.6) and lead.below > small[1]  # its box measured again
    assert G.words_fade(0.5) == 1.0 and G.words_fade(0.5, 0.8) == 0.0  # fading sooner
    assert G.words_fade(0.8, 0.8) == 1.0
    space.cam.s = space.aim.s = 0.6
    space.fitting = False
    assert space.word_spots(space.now(), list(space.space.nodes.values()), set())  # words at 0.6
    space.tune(replace(space.space.tuning, fade=0.9))
    assert not space.word_spots(space.now(), list(space.space.nodes.values()), set())  # gone under 0.9


def test_a_slider_moves_the_space_live_then_it_is_still_again(qapp):
    space, clock = made(qapp)
    assert not space.space.running() and not space.frames.isActive()
    before = spread(space)
    space.tune(replace(space.space.tuning, distance=2.2))
    assert space.space.running() and space.frames.isActive()  # moving toward its new rest, in frames
    frames = run(space, clock)
    assert 0 < frames < 1000 and not space.space.running()  # then still: nothing runs after
    assert not space.breaths.isActive()
    assert spread(space) > before * 1.3


def test_a_display_setting_draws_again_and_moves_nothing(qapp):
    space, _ = made(qapp)
    where = {k: (n.x, n.y) for k, n in space.space.nodes.items()}
    space.grab()
    space.tune(replace(space.space.tuning, thickness=0.4, fade=0.8))
    assert space.cache is None and not space.space.running()  # the picture again, the layout as it was
    assert {k: (n.x, n.y) for k, n in space.space.nodes.items()} == where


def test_calm_settles_once_when_the_slider_pauses(qapp):
    space, _ = made(qapp)
    space.set_motion("calm")
    before = spread(space)
    for distance in (1.4, 1.8, 2.2):  # dragged: nothing settles yet
        space.tune(replace(space.space.tuning, distance=distance))
        assert space.resettle.isActive() and spread(space) == pytest.approx(before)
    space.resettle.stop()
    space.resettle.timeout.emit()  # the slider paused: at its new rest at once, no frames
    assert spread(space) > before * 1.3 and not space.space.running() and not space.frames.isActive()


# --- the popover and the gear -------------------------------------------------------------------------------


def test_each_slider_says_its_value_as_it_moves_reset_puts_the_defaults_back(qapp):
    owner = QWidget()
    pop = spacetune.TunePopover(owner, replace(DEFAULT, repel=2.0))
    told: list[Tuning] = []
    pop.changed.connect(told.append)
    assert pop.sliders["repel"].value() == spacetune.to_step(spacetune.FORCES[2], 2.0)
    pop.sliders["link"].setValue(0)
    assert told[-1].link == spacetune.FORCES[0].low and told[-1].repel == 2.0
    pop.sliders["link"].setValue(0)  # no move: nothing said
    assert len(told) == 1
    pop.reset.click()
    assert told[-1] == DEFAULT and len(told) == 2  # one change for all of them
    assert all(pop.sliders[s.name].value() == spacetune.to_step(s, getattr(DEFAULT, s.name))
               for s in spacetune.SLIDERS)
    pop.reset.click()
    assert len(told) == 2  # already the defaults: nothing said


def test_the_settings_are_saved_when_the_popover_closes_and_only_if_they_changed(qapp):
    owner = QWidget()
    owner.show()
    button = QToolButton(owner)
    pop = spacetune.TunePopover(owner, DEFAULT)
    pop.open_under(button)
    assert pop.isVisible()
    pop.hide()
    assert read_json("config.json") is None  # nothing changed: nothing written
    pop.open_under(button)
    pop.sliders["size"].setValue(spacetune.STEPS)
    pop.hide()
    assert json.loads((config_dir() / "config.json").read_text())[spacetune.KEY]["size"] == 1.8
    assert spacetune.load().size == 1.8
    owner.close()


def test_the_settings_are_kept_while_the_popover_is_still_open(qapp):
    """Closing the window with the popover open loses nothing: kept a moment after a slider stops, and when one
    is let go."""
    owner = QWidget()
    owner.show()
    pop = spacetune.TunePopover(owner, DEFAULT)
    pop.open_under(QToolButton(owner))
    pop.sliders["repel"].setValue(spacetune.STEPS)
    assert pop.saving.isActive() and pop.saving.interval() == spacetune.SAVE_MS
    assert read_json("config.json") is None  # not on every step
    pop.saving.timeout.emit()  # the slider stopped
    assert pop.isVisible() and spacetune.load().repel == 3.0 and not pop.saving.isActive()
    pop.sliders["size"].setValue(0)
    pop.sliders["size"].sliderReleased.emit()  # let go: at once
    assert spacetune.load().size == 0.6 and not pop.saving.isActive()
    pop.reset.click()
    assert pop.saving.isActive()
    pop.saving.timeout.emit()
    assert spacetune.load() == DEFAULT
    owner.close()


def test_the_gear_in_the_teams_head_opens_the_sliders_and_the_space_follows_them(qapp):
    class Head:
        def __init__(self) -> None:
            self.buttons = []

        def add_button(self, words, tip, slot):
            made = QToolButton()
            made.setText(words)
            made.clicked.connect(slot)
            self.buttons.append((words, tip, made))
            return made

    panel = G.TeamsSpace(look.ORANGE)
    panel.resize(640, 420)
    panel.show()
    head = Head()
    panel.add_tuning(head)
    (words, tip, button), = head.buttons
    assert words == spacetune.BUTTON_WORDS and tip == spacetune.BUTTON_TIP
    assert button.text() == "" if spacetune.icon_family() else button.text() == words  # a gear, else its words
    button.click()
    pop = panel.tuner
    assert pop is not None and pop.isVisible()
    pop.sliders["thickness"].setValue(spacetune.STEPS)
    assert panel.space.space.tuning.thickness == 2.5
    pop.hide()
    button.click()
    assert panel.tuner is pop and pop.isVisible()  # the same popover, as it was left
    pop.hide()


def test_popover_opens_above_button_when_at_bottom_or_prefer_above(qapp):
    owner = QWidget()
    owner.resize(640, 480)
    owner.move(40, 40)
    button = QToolButton(owner)
    button.setGeometry(260, 430, 80, 28)
    owner.show()
    qapp.processEvents()
    pop = spacetune.TunePopover(owner, DEFAULT)

    btn_top = button.mapToGlobal(button.rect().topLeft()).y()
    # Explicit prefer_above (used by Canvas BottomHud Physics button)
    pop.open_under(button, prefer_above=True)
    assert pop.isVisible() and pop.geometry().bottom() < btn_top
    pop.hide()

    # Automatic flip above when button sits near the bottom of its window
    pop.open_under(button)
    assert pop.isVisible() and pop.geometry().bottom() < btn_top
    pop.hide()
    owner.close()

