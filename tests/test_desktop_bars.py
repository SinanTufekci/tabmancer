"""The canvas's bars: three islands above, Bit's short floor below, each as wide as it has something to say."""

from dataclasses import replace
from datetime import datetime, timedelta
from itertools import pairwise

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QEvent, QPoint, Qt
from PySide6.QtGui import QHelpEvent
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
                         ("stats", canvas.stats_requested), ("accounts", canvas.accounts_requested), ("new", dock.new_session), ("team", dock.new_team), ("find", dock.search),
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
    assert told == ["clear", "accounts"]


@pytest.mark.parametrize("wide", [1920, 1280])
def test_the_four_views_stand_where_they_are_whichever_is_shown(canvas, qapp, wide):
    canvas.resize(wide, 800)
    top, spots = canvas.top_hud, {}
    for view in ("space", "table", "board", "live", "space"):
        top.pick(view)
        qapp.processEvents()
        for part in top.shown():
            if part.key in ("space", "table", "board", "live"):
                spots.setdefault(part.key, set()).add(round(top.x() + top.box(part).center().x()))
    assert len(spots) == 4 and all(len(xs) == 1 for xs in spots.values()), spots  # the one shown is bolder: each has room for that


def test_the_four_views_do_not_sway_while_the_closed_ones_switch_comes_and_goes(canvas, qapp, monkeypatch):
    canvas.resize(1920, 800)
    top, now = canvas.top_hud, [100.0]
    top.clock = lambda: now[0]
    monkeypatch.setattr(teamgraph, "motion", lambda: "full")
    spots, wide = {}, set()
    for view in ("table", "space", "board", "space"):
        top.pick(view)
        for _ in range(60):
            now[0] += 0.016
            top.step()
            wide.add(top.width())
            for part in top.shown():
                if part.key != "closed":
                    spots.setdefault(part.key, set()).add(round(top.x() + top.box(part).center().x()))
    assert len(wide) > 4 and all(len(xs) == 1 for xs in spots.values()), (wide, spots)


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
    QApplication.sendEvent(dock, QEvent(QEvent.Type.Leave))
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
    top.set_limits([replace(ROWS[0], who="you@example.com · Max 5x"), *ROWS[1:]])
    qapp.processEvents()
    slim = top.right.width()
    assert not any("resets in" in words for words in drawn(monkeypatch, top.right)[:8])
    QTest.mouseMove(top.right, top.right.rect_of("use-Claude").center())
    assert top.right.width() > slim and sum("resets in" in words for words in drawn(monkeypatch, top.right)) == 4  # three of Claude's, Codex's near its end
    assert "Signed in as you@example.com · Max 5x" in top.right.parts[0].tip and "you@" not in top.right.parts[-1].tip


@pytest.mark.parametrize("wide", [900, 2200])
def test_a_click_on_the_limits_asks_for_the_accounts_not_for_the_stats(canvas, qapp, wide):
    told = []
    canvas.accounts_requested.connect(lambda: told.append("accounts"))
    canvas.stats_requested.connect(lambda: told.append("stats"))
    canvas.resize(wide, 760)
    canvas.top_hud.set_limits([*FULL, WORK])
    qapp.processEvents()
    right = canvas.top_hud.right
    keys = [part.key for part in right.parts if part.key.startswith("use")]
    assert keys and all(right.parts[0].tip.count("your accounts (A)") == 1 for _ in keys)
    for key in keys:
        QTest.mouseClick(right, Qt.MouseButton.LeftButton, pos=right.rect_of(key).center())
    assert told == ["accounts"] * len(keys)


def test_a_second_account_is_cut_where_it_is_long_and_whole_in_its_tip():
    assert limitpart.named(ROWS[1]) == ("Codex", "") and limitpart.named(replace(WORK, name="Claude work")) == ("Claude", "work")
    cli, short = limitpart.named(WORK)
    assert cli == "Claude" and short.startswith("a-long") and short.endswith("…") and "a-long-name-for-the-work-account" in WORK.tip()


@pytest.mark.parametrize("wide", [900, 1100, 1280, 1660, 2200])
def test_who_claude_is_signed_in_as_stands_under_its_name_at_every_width(canvas, qapp, monkeypatch, wide):
    canvas.resize(wide, 760)
    canvas.top_hud.set_limits([replace(ROWS[0], who="you@example.com · Max 5x"), *ROWS[1:]])
    qapp.processEvents()
    assert any(words.startswith("you@exa") for words in drawn(monkeypatch, canvas.top_hud.right))


def test_a_long_narrowing_is_cut_and_whole_in_its_tip(canvas, qapp):
    top, long = canvas.top_hud, "“" + "every single login attempt that failed " * 4 + "”"
    for wide in (900, 1280, 2200):
        canvas.resize(wide, 760)
        top.set_chosen(long, 0)
        qapp.processEvents()
        places = [bar.geometry() for bar in islands(canvas)]
        part = next(one for one in top.left.parts if one.key == "narrowed")
        assert part.rest < 230 and long in part.tip and all(one.right() < other.left() for one, other in pairwise(places))
    top.set_chosen("in shop", 0)
    assert next(one for one in top.left.parts if one.key == "narrowed").tip == "Show all again (Esc)"


def test_an_empty_search_folds_by_enter_and_when_the_keys_go_elsewhere(canvas, qapp):
    top = canvas.top_hud
    for leave in (lambda: QTest.keyClick(top.search_input, Qt.Key.Key_Return), lambda: canvas.setFocus()):
        canvas.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        top.open_search()
        qapp.processEvents()
        assert top.search_input.isVisible() and top.search_input.hasFocus()
        leave()
        assert not top.search_input.isVisible() and canvas.bottom_hud.says("find") is not None
    top.open_search("login")
    canvas.setFocus()
    assert top.search_input.isVisible()  # what is typed stands


def test_the_search_keeps_the_keys_while_it_grows_in_full_motion(canvas, qapp, monkeypatch):
    monkeypatch.setattr(teamgraph, "motion", lambda: "full")
    top, dock, clock = canvas.top_hud, canvas.bottom_hud, [100.0]
    dock.clock = lambda: clock[0]
    top.open_search()
    dock.runs.stop()  # by hand
    for _ in range(40):
        clock[0] += 0.016
        dock.step()
        assert top.search_input.isVisible() and top.search_input.hasFocus() and top.searching


def test_the_one_that_came_hops_and_none_when_one_goes(canvas, monkeypatch):
    top, hops = canvas.top_hud, []
    monkeypatch.setattr(bars.B, "head", lambda p, face, at, r, hop=9.0, ringed=True: hops.append(face.key) if hop < 0.34 else None)
    clock = [100.0]
    top.left.clock = lambda: clock[0]
    canvas.resize(2200, 760)
    for crew, expected in ((CREW[:1], []), ([CREW[1], CREW[0]], [CREW[1].key]), ([CREW[1], CREW[2], CREW[0]], [CREW[2].key]), (CREW[:1], [])):
        clock[0] += 5
        top.set_counts(len(crew), 9, 2, 40, crew)
        clock[0] += 0.1
        hops.clear()
        top.left.grab()
        assert hops == expected


def test_what_is_lit_is_what_a_press_does_though_the_parts_moved_under_the_pointer(canvas, qapp):
    top, dock = canvas.top_hud, canvas.bottom_hud
    top.set_chosen("", 7)
    for x in range(4, dock.width() - 4, 3):
        QTest.mouseMove(dock, QPoint(x, 19))
        under = dock.part_at(dock.mapFromGlobal(dock.pointer).x())
        assert dock.hot == (under.key if under is not None else "")


def test_a_tip_goes_over_a_part_that_does_nothing(canvas, qapp, monkeypatch):
    hidden = []
    monkeypatch.setattr(bars.B.QToolTip, "hideText", lambda: hidden.append(True))
    top = canvas.top_hud
    top.set_reading("Reading 3 of 40…")
    at = top.left.rect_of("reading").center()
    QApplication.sendEvent(top.left, QHelpEvent(QEvent.Type.ToolTip, at, top.left.mapToGlobal(at)))
    assert hidden == [True] and top.left.toolTip() == ""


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
