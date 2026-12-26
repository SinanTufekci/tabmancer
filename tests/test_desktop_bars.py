"""The canvas's bars: three islands above, Bit's short floor below, each as wide as it has something to say."""

from datetime import datetime, timedelta
from itertools import pairwise

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from tabmancer.desktop import bars, bitpet, teamgraph
from tabmancer.desktop.limitrows import Line, Row
from tabmancer.desktop.panelparts import Face
from tabmancer.desktop.spacecanvas import SpaceCanvas

LATER = datetime.now() + timedelta(days=4)
ROWS = [Row("claude", "Claude", (Line("5-hour", 34, LATER), Line("weekly", 61, LATER), Line("weekly", 72, LATER, "Fable"))),
        Row("codex", "Codex", (Line("weekly", 88, LATER),)), Row("agy", "Antigravity", said="not read yet")]
CREW = [Face(name, "claude", "needs", True, False, "#4db6a8", key=f"shop/{name}") for name in ("api", "ui", "docs")]


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def canvas(qapp, monkeypatch):
    monkeypatch.setattr(teamgraph, "motion", lambda: "off")
    made = SpaceCanvas("#d97757")
    made.resize(1280, 760)
    made.show()
    made.top_hud.set_counts(3, 9, 2, 40, CREW)
    qapp.processEvents()
    yield made
    made.close()
    made.deleteLater()
    qapp.processEvents()


def islands(canvas) -> list:
    return [bar for bar in (canvas.top_hud.left, canvas.top_hud, canvas.top_hud.right) if bar.isVisible()]


def press(bar, key: str) -> None:
    QTest.mouseClick(bar, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, bar.rect_of(key).center())


@pytest.mark.parametrize("form", ["table", "lines", "columns"])
@pytest.mark.parametrize("wide", [900, 1100, 1280, 1660, 2200])
def test_the_islands_never_lie_over_each_other_nor_out_of_the_window(canvas, qapp, monkeypatch, form, wide):
    monkeypatch.setattr(bars, "FORM", form)
    canvas.resize(wide, 760)
    for rows in ([], ROWS[:1], ROWS[:2], ROWS):
        canvas.top_hud.set_limits(rows)
        qapp.processEvents()
        found = islands(canvas)
        assert len(found) == 2 + bool(rows)
        for key in ("", "needs", "open"):  # with a word out too
            canvas.top_hud.left.point_at(key)
            places = [bar.geometry() for bar in found]
            assert places[0].left() >= 0 and places[-1].right() < wide
            assert all(one.right() < other.left() for one, other in pairwise(places)), (rows, key, places)


def test_every_picture_does_what_it_says(canvas, qapp):
    told = []
    top, dock, zoom = canvas.top_hud, canvas.bottom_hud, canvas.zoom_hud
    for name, signal in (("menu", canvas.menu_requested), ("needs", top.needs_you_clicked), ("open", canvas.open_clicked), ("limit", top.limit_clicked),
                         ("clear", canvas.clear_filters_requested), ("untick", canvas.untick_requested), ("ticked", canvas.open_ticked_requested),
                         ("stats", canvas.stats_requested), ("new", dock.new_session), ("team", dock.new_team), ("find", dock.search),
                         ("wrapped", dock.wrapped), ("more", zoom.zoom_in), ("less", zoom.zoom_out), ("fit", zoom.fit_view), ("physics", zoom.physics)):
        signal.connect(lambda name=name: told.append(name))
    top.set_limits(ROWS[:1])
    top.set_chosen("in shop", 7)
    qapp.processEvents()
    for bar, keys in ((top.left, ("menu", "needs", "open", "limit")), (dock, ("untick", "ticked", "new", "team", "find", "stats", "wrapped")),
                      (zoom, ("more", "less", "fit", "physics"))):
        for key in keys:
            press(bar, key)
            assert told.pop() == key and not told
    press(top.left, "narrowed")
    press(top.right, top.right.parts[0].key)
    assert told == ["clear", "stats"]


def test_one_needs_you_and_several_need_you(canvas):
    canvas.resize(2200, 760)
    for many, words in ((1, "needs you"), (4, "need you")):
        canvas.top_hud.set_counts(many, 9, 0, 20, CREW[:many])
        part = next(one for one in canvas.top_hud.left.parts if one.key == "needs")
        alone = bars.B.count("needs", CREW[:many], many, many, words, part.act, words="always")
        assert part.says == many and part.rest == alone.rest and canvas.top_hud.left.says("limit") is None


def test_a_press_let_go_elsewhere_does_nothing(canvas):
    told, dock = [], canvas.bottom_hud
    dock.new_team.connect(lambda: told.append("team"))
    QTest.mousePress(dock, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, dock.rect_of("team").center())
    QTest.mouseRelease(dock, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, dock.rect_of("wrapped").center())
    assert told == []


def test_a_word_comes_out_under_the_pointer_and_goes_again(canvas):
    dock = canvas.bottom_hud
    slim, middle = dock.width(), dock.geometry().center().x()
    QTest.mouseMove(dock, dock.rect_of("team").center())
    assert dock.hot == "team" and dock.width() > slim + 30 and abs(dock.geometry().center().x() - middle) <= 1
    dock.point_at("")
    assert dock.width() == slim


def test_the_bars_grow_step_by_step_in_full_motion(canvas, monkeypatch):
    dock, clock = canvas.bottom_hud, [100.0]
    monkeypatch.setattr(teamgraph, "motion", lambda: "full")
    dock.clock = lambda: clock[0]
    slim, seen = dock.width(), []
    dock.point_at("team")
    dock.runs.stop()  # by hand
    for _ in range(60):
        clock[0] += 0.016
        dock.step()
        seen.append(dock.width())
    whole = seen[-1]
    assert seen == sorted(seen) and slim < seen[0] < whole - 20 and len(set(seen)) > 8


def test_the_search_stands_in_the_lower_bar(canvas, qapp):
    top, words, closed = canvas.top_hud, [], []
    top.search_changed.connect(words.append)
    top.search_closed.connect(lambda: closed.append(True))
    top.open_search()
    qapp.processEvents()
    field = top.search_input
    assert field.isVisible() and field.parentWidget() is canvas.bottom_hud and field.geometry().adjusted(-1, 0, 1, 0).contains(canvas.bottom_hud.rect_of("search").center())
    QTest.keyClicks(field, "login")
    QTest.keyClick(field, Qt.Key.Key_Return)
    assert words[-1] == "login" and closed == [True]
    top.close_search(clear=True)
    assert not field.isVisible() and field.text() == "" and canvas.bottom_hud.says("find") is not None


def test_what_gives_way_in_a_narrow_window_is_never_a_name_or_a_windows_word(canvas, qapp):
    top = canvas.top_hud
    top.set_limits(ROWS)
    for wide in (2200, 1280, 900):
        canvas.resize(wide, 760)
        qapp.processEvents()
        tip = "\n".join(part.tip for part in top.right.parts)
        assert all(words in tip for words in ("Claude", "Codex", "Antigravity", "5-hour: 34% used", "weekly: 88% used", "not read yet"))
        assert top.left.says("needs") == 3 and top.says("space") is not None


def test_bits_floor_is_the_lower_bar_and_no_roof_under_an_island(canvas, qapp):
    canvas.top_hud.set_limits(ROWS)
    qapp.processEvents()
    assert canvas.bottom_hud.property(bitpet.FLOOR_PROPERTY) == 0 == canvas.zoom_hud.property(bitpet.FLOOR_PROPERTY)
    for panel in (canvas.left_hud, canvas.activity_hud):
        left, right = panel.property(bitpet.ROOM_LEFT), panel.property(bitpet.ROOM_RIGHT)
        roof = range(panel.x() + left, panel.x() + right)
        assert all(not (bar.x() <= x <= bar.geometry().right()) for x in roof for bar in islands(canvas))
    assert canvas.activity_hud.y() > canvas.top_hud.right.geometry().bottom()  # a taller island: the column under it begins lower
    canvas.top_hud.set_limits([])
    qapp.processEvents()
    assert canvas.activity_hud.property(bitpet.ROOM_RIGHT) == canvas.activity_hud.width()  # nothing stands over it: his again


def test_the_menu_and_physics_open_at_their_pictures(canvas):
    top, zoom = canvas.top_hud, canvas.zoom_hud
    assert top.menu_btn.geometry().contains(top.left.rect_of("menu").center())
    assert zoom.physics_btn.geometry() == zoom.rect_of("physics") and zoom.childAt(QPoint(3, 3)) is None
