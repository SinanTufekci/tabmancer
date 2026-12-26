"""The canvas's bars: three islands above, Bit's short floor below, each as wide as it has something to say."""

from dataclasses import replace
from datetime import datetime, timedelta
from itertools import pairwise

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from tabmancer import agy, usage
from tabmancer.desktop import bars, bitpet, limitpart, limitrows, teamgraph
from tabmancer.desktop.limitrows import Line, Row
from tabmancer.desktop.panelparts import Face
from tabmancer.desktop.spacecanvas import SpaceCanvas

LATER = datetime.now() + timedelta(days=4)
ROWS = [Row("claude", "Claude", (Line("5-hour", 34, LATER), Line("weekly", 61, LATER), Line("weekly", 72, LATER, "Fable"))),
        Row("codex", "Codex", (Line("weekly", 88, LATER),)), Row("agy", "Antigravity", said="not read yet")]
FULL = [Row("claude", "Claude", (Line("5-hour", 100, LATER), Line("weekly", 97, LATER), Line("weekly", 91, LATER, "Fable"))),
        Row("codex", "Codex", (Line("5-hour", 86, LATER), Line("weekly", 88, LATER))), Row("agy", "Antigravity", (Line("5-hour", 99, LATER), Line("weekly", 95, LATER)))]
WORK = Row("claude", "Claude a-long-name-for-the-work-account", (Line("5-hour", 12, LATER), Line("weekly", 70, LATER)))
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


@pytest.mark.parametrize("wide", [900, 1100, 1280, 1660, 2200])
def test_the_islands_never_lie_over_each_other_nor_out_of_the_window(canvas, qapp, wide):
    canvas.resize(wide, 760)
    for rows in ([], ROWS[:1], ROWS[:2], ROWS, FULL, [*FULL, WORK]):
        canvas.top_hud.set_limits(rows)
        qapp.processEvents()
        found = islands(canvas)
        assert len(found) == 2 + bool(rows)
        for key in ("", "needs", "open"):  # with a word out too
            canvas.top_hud.left.point_at(key)
            canvas.top_hud.right.point_at(canvas.top_hud.right.parts[-1].key if key == "open" and rows else "")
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


def drawn(monkeypatch, bar) -> list[str]:
    """The words a bar draws."""
    said, say = [], limitpart.say
    monkeypatch.setattr(limitpart, "say", lambda p, words, *more: (said.append(words), say(p, words, *more))[1])
    bar.grab()
    monkeypatch.setattr(limitpart, "say", say)
    return said


@pytest.mark.parametrize("wide", [900, 1100, 1280, 1660, 2200])
def test_a_clis_name_and_a_windows_word_stand_at_every_width(canvas, qapp, monkeypatch, wide):
    canvas.resize(wide, 760)
    for rows in (ROWS, FULL, [*FULL, WORK]):
        canvas.top_hud.set_limits(rows)
        qapp.processEvents()
        said = drawn(monkeypatch, canvas.top_hud.right)
        assert {"Claude", "Codex", "Antigravity"} <= set(said)
        for row in rows:
            for line in row.lines:
                assert (line.word in said and f"{line.percent}%" in said) or (line.model and not line.near)
            assert row.lines or "not read yet" in said
        times, near = sum(words.startswith(("in 4d", "in 3d", "resets in ")) for words in said), sum(line.near for row in rows for line in row.lines)
        assert times == near or (wide == 900 and times == 0)  # the last to go; the tip has them


def test_only_the_narrowest_window_has_the_clis_under_each_other(canvas, qapp):
    top = canvas.top_hud
    top.set_limits(FULL[:2])
    canvas.resize(2200, 760)
    qapp.processEvents()
    assert top.right.height() == top.height() and [part.key for part in top.right.parts] == ["use-Claude", "bar-Codex", "use-Codex"]
    top.set_limits([*FULL, WORK])
    canvas.resize(900, 760)
    qapp.processEvents()
    assert top.right.height() == limitpart.tall(top.rows) > top.height() and "Codex\n5-hour: 86% used" in top.right.parts[0].tip


def test_a_clis_part_says_under_the_pointer_when_its_windows_start_anew(canvas, qapp, monkeypatch):
    canvas.resize(3000, 760)
    top = canvas.top_hud
    top.set_limits(ROWS, "you@example.com")
    qapp.processEvents()
    slim = top.right.width()
    assert not any("resets in" in words for words in drawn(monkeypatch, top.right)[:8])
    QTest.mouseMove(top.right, top.right.rect_of("use-Claude").center())
    assert top.right.width() > slim and sum("resets in" in words for words in drawn(monkeypatch, top.right)) == 4  # three of Claude's, Codex's near its end
    assert top.right.parts[0].tip.endswith("you@example.com") and "you@" not in top.right.parts[-1].tip


def test_a_second_account_is_cut_where_it_is_long_and_whole_in_its_tip():
    assert limitpart.named(ROWS[1]) == "Codex" and limitpart.named(replace(WORK, name="Claude work")) == "Claude work"
    short = limitpart.named(WORK)
    assert short.startswith("Claude a-long") and short.endswith("…") and "a-long-name-for-the-work-account" in WORK.tip()


def test_what_codex_and_antigravity_write_themselves_stands_in_the_island(canvas, qapp, monkeypatch):
    """From Codex's own token count and Antigravity's own /usage to the bar, with nothing by hand between."""
    now, soon = datetime.now(), datetime.now() + timedelta(hours=3, minutes=1)
    codex = usage.codex_limits({"primary": {"used_percent": 12.4, "window_minutes": 300, "resets_at": soon.timestamp()},
                                "secondary": {"used_percent": 88.0, "window_minutes": 10080, "resets_at": LATER.timestamp()}}, now)
    monkeypatch.setattr(agy, "installed", lambda: "/bin/agy")
    monkeypatch.setattr(agy, "_run_usage", lambda timeout: "Gemini Models\tWeekly Limit Remaining\t78%\t2099-11-25T08:53:36Z\n"
                                                           "Gemini Models\tFive Hour Limit Remaining\t53%\t2099-11-25T06:53:36Z\n")
    monkeypatch.setattr(agy, "_last_read", None)
    assert agy.refresh_quota()
    rows = limitrows.rows(codex, agy.bar_view(), on=["claude", "codex"])
    canvas.resize(3000, 760)
    canvas.top_hud.set_limits(rows)
    qapp.processEvents()
    said = drawn(monkeypatch, canvas.top_hud.right)
    assert said == ["Claude", "not read yet", "Codex", "5-hour", "12%", "weekly", "88%", "resets in 3d", "Antigravity", "5-hour", "47%", "weekly", "22%"]


def test_bits_floor_is_the_lower_bar_and_no_roof_under_an_island(canvas, qapp):
    canvas.top_hud.set_limits(ROWS)
    qapp.processEvents()
    assert canvas.bottom_hud.property(bitpet.FLOOR_PROPERTY) == 0 == canvas.zoom_hud.property(bitpet.FLOOR_PROPERTY)
    for panel in (canvas.left_hud, canvas.activity_hud):
        left, right = panel.property(bitpet.ROOM_LEFT), panel.property(bitpet.ROOM_RIGHT)
        roof = range(panel.x() + left, panel.x() + right)
        assert all(not (bar.x() <= x <= bar.geometry().right()) for x in roof for bar in islands(canvas))
    tall = SpaceCanvas("#d97757")
    tall.resize(900, 760)
    tall.top_hud.set_limits([*FULL, WORK])
    tall.layout_huds()
    assert tall.top_hud.right.height() > 100 and tall.activity_hud.y() > tall.top_hud.right.geometry().bottom()  # what is under it begins lower
    tall.deleteLater()
    canvas.top_hud.set_limits([])
    qapp.processEvents()
    assert canvas.activity_hud.property(bitpet.ROOM_RIGHT) == canvas.activity_hud.width()  # nothing stands over it: his again


def test_the_menu_and_physics_open_at_their_pictures(canvas):
    top, zoom = canvas.top_hud, canvas.zoom_hud
    assert top.menu_btn.geometry().contains(top.left.rect_of("menu").center())
    assert zoom.physics_btn.geometry() == zoom.rect_of("physics") and zoom.childAt(QPoint(3, 3)) is None
