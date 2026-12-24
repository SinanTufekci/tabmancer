"""The stats window's Timeline (desktop/statstimeline.py): the period as lanes, asked by the pointer, by clicks and by
the keys. Offscreen, over the made-up period of statsworld.py; the numbers it says are checked against the count."""

import importlib
import os
import time

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import statsworld
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from tabmancer.desktop import look, statstimeline
from tabmancer.desktop.statslook import team_tints
from tabmancer.desktop.statstimeline import StatsTimeline
from tabmancer.teamstats import period

look.fonts_for_offscreen()


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-tests"])


@pytest.fixture
def page(qapp, monkeypatch):
    """page(use, size): the page over a period, painted once; said: the tooltips it showed."""
    made = []
    said = []
    monkeypatch.setattr(statstimeline.QToolTip, "showText", lambda at, words, *rest: said.append(words))

    def show(use, size=(1160, 730), motion="off") -> StatsTimeline:
        one = StatsTimeline()
        one.said = said
        made.append(one)
        one.set_motion(motion)
        one.resize(*size)
        one.show()
        one.set_use(use, team_tints(t.name for t in use.teams))
        one.grab()
        return one

    yield show
    for one in made:
        one.close()


def spots(page, kind, what=None) -> list:
    page.grab()
    return [s for s in page.spots if s.kind == kind and (what is None or s.what == what)]


def click(page, spot) -> None:
    QTest.mouseClick(page, Qt.MouseButton.LeftButton, pos=spot.box.center().toPoint())
    page.grab()


def row(page, kind, name) -> object:
    return next(r for r in page.rows if r.kind == kind and r.name == name)


def on_a_day(page, day) -> QPointF:
    """A point on the page over that day, in no lane's block."""
    box = spots(page, "day", day)[0].box
    return QPointF(box.center().x(), box.top() + 8)


def test_it_opens_on_the_busiest_day_with_the_first_team_open(page):
    use = statsworld.period()
    shown = page(use)
    assert use.daily[shown.day] == max(use.daily) and not shown.kept and shown.share == {shown.day: 1.0}
    assert [r.name for r in shown.rows if r.kind == "team"][:2] == ["shop", "billing"]  # those at work first
    assert [r.name for r in shown.rows if r.kind == "member"] == ["lead", "api", "ui", "tests"]
    assert shown.rows[-1].kind == "own"


def test_a_click_keeps_a_day_open_and_the_pointer_opens_one_only_until_then(page):
    shown = page(statsworld.period())
    spot = on_a_day(shown, 5)
    shown.hover(spot, QPoint(0, 0))
    assert shown.day != 5  # passing over opens nothing
    shown._dwelt()
    assert shown.day == 5 and not shown.kept
    assert shown.day_at(on_a_day(shown, 5).x()) == 5  # opened under the pointer, and it stays there
    click(shown, spots(shown, "day", 9)[0])
    assert shown.day == 9 and shown.kept
    shown.hover(on_a_day(shown, 3), QPoint(0, 0))
    shown._dwelt()
    assert shown.day == 9
    click(shown, spots(shown, "day", 9)[0])
    assert not shown.kept  # the same day clicked again lets it go


def test_the_day_that_opens_is_under_the_pointer_wherever_it_is(page):
    shown = page(statsworld.period(days=30))
    for x in range(statstimeline.NAMES + 2, shown.width() - statstimeline.SIDE, 37):
        day = shown.day_at(x)
        lefts, size = shown._days({shown.day: 1.0})
        assert lefts[day] <= x < lefts[day] + size[day]
        shown.open_day(day)
    assert sum(size) == pytest.approx(shown.width() - statstimeline.SIDE - statstimeline.NAMES)


def test_the_pointer_says_the_exact_numbers(page):
    use = statsworld.period()
    shown = page(use)
    day = shown.day
    shown.hover(on_a_day(shown, day), QPoint(0, 0))
    assert f"{use.daily[day]:,} tokens" in shown.said[-1] and "at work" in shown.said[-1]
    team = next(t for t in use.teams if t.name == "shop")
    shown.hover(spots(shown, "row", row(shown, "team", "shop").id)[0].box.center(), QPoint(0, 0))
    assert f"{team.use.total:,} tokens" in shown.said[-1] and "4 members" in shown.said[-1]
    hour = next(s for s in spots(shown, "hour"))
    assert f"{team.hours[hour.what]:,} tokens" in hour.said()  # the first lane's block
    total = spots(shown, "figure", "tokens")[0].said()
    assert f"{use.total.total:,} tokens" in total and f"{use.total.cache_read:,} read again from the cache" in total
    removed = next(t for t in use.teams if not t.saved)
    assert "Removed since" in shown._row_said(row(shown, "team", removed.name))


def test_an_hour_a_member_and_your_own_work_show_their_sessions(page):
    use = statsworld.period()
    shown = page(use)
    hour = spots(shown, "hour")[2]
    click(shown, hour)
    assert shown.hour == hour.what and shown.kept
    head, found, _ = shown._done()
    assert sum(n for _, n in found) == sum(s.hours.get(hour.what, 0) for s in use.sessions.values()) > 0
    assert f"{hour.what % 24:02d}:00" in head
    click(shown, spots(shown, "row", row(shown, "member", "api").id)[0])
    head, found, _ = shown._done()
    assert shown.member[1] == "api" and head.startswith("shop, api:") and [s.member for s, _ in found] == ["api"]
    click(shown, spots(shown, "row", row(shown, "own", "on your own").id)[0])
    head, found, _ = shown._done()
    assert head.startswith("On your own:") and {s.id for s, _ in found} == set(use.alone.ids)


def test_a_team_opens_and_closes_and_the_lanes_keep_to_the_page(page):
    shown = page(statsworld.period())
    click(shown, spots(shown, "row", row(shown, "team", "shop").id)[0])
    assert not [r for r in shown.rows if r.kind == "member"]
    click(shown, spots(shown, "row", row(shown, "team", "billing").id)[0])
    assert {r.team.name for r in shown.rows if r.kind == "member"} == {"billing"}
    for a, b in zip(shown.rows, shown.rows[1:], strict=False):
        assert a.y + a.tall <= b.y + 0.01


def test_a_session_and_a_project_are_picked_for_the_window(page):
    use = statsworld.period()
    shown = page(use)
    got = []
    shown.picked_session.connect(got.append)
    shown.picked_project.connect(got.append)
    session, project = spots(shown, "session")[0], spots(shown, "project")[0]
    click(shown, session)
    click(shown, project)
    assert got == [session.what, project.what] and project.what == use.projects[0][0]


def test_every_project_model_tool_and_record_has_its_place(page):
    use = statsworld.period()
    shown = page(use)
    assert {s.what for s in spots(shown, "project")} == {key for key, _, _ in use.projects}
    said = "\n".join(s.said() for s in spots(shown, "model") + spots(shown, "figure") + spots(shown, "work"))
    for name, count in [*use.models, *use.clis[:3], use.tools[0]]:
        assert f"{count:,}" in said, name
    for what, much, _ in use.records:
        assert much in said or what in ("Most tokens in a day", "Longest day", "Busiest day"), what


def test_the_keys_step_the_days_and_the_lanes_and_esc_goes_back_a_step(page):
    use = statsworld.period()
    shown = page(use)
    sent = []

    def key(k) -> None:
        sent.append(shown.take_key(press(k)))

    key(Qt.Key.Key_Home)
    assert shown.day == 0 and shown.kept
    key(Qt.Key.Key_Left)
    assert shown.day == 0
    key(Qt.Key.Key_End)
    assert shown.day == use.days - 1
    key(Qt.Key.Key_Left)
    assert shown.day == use.days - 2
    key(Qt.Key.Key_Down)
    key(Qt.Key.Key_Down)
    assert shown.at == ("row", shown.rows[1].id)
    key(Qt.Key.Key_Return)
    assert shown.member and shown.member[1] == shown.rows[1].name
    for _ in range(3):  # the member, the lane the keys are on, the day kept open
        key(Qt.Key.Key_Escape)
    assert all(sent) and shown.member is None and shown.at is None and not shown.kept
    assert not shown.take_key(press(Qt.Key.Key_Escape))  # nothing to go back from: the window closes
    assert not shown.take_key(press(Qt.Key.Key_P, "p"))


def press(key, text=""):
    from PySide6.QtCore import QEvent
    from PySide6.QtGui import QKeyEvent
    return QKeyEvent(QEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier, text)


def test_down_past_the_lanes_reaches_the_sessions_and_enter_shows_one(page):
    shown = page(statsworld.period())
    got = []
    shown.picked_session.connect(got.append)
    first = spots(shown, "session")[0].what
    for _ in range(len(shown.rows) + 1):
        shown.take_key(press(Qt.Key.Key_Down))
        shown.grab()
    assert shown.at == ("session", first)
    shown.take_key(press(Qt.Key.Key_Return))
    assert got == [first]
    shown.take_key(press(Qt.Key.Key_Left))
    assert shown.at is None  # it was the other day's


def test_a_new_count_leaves_nothing_of_the_old_one_to_pick(page):
    use = statsworld.period()
    shown = page(use)
    got = []
    shown.picked_session.connect(got.append)
    old = spots(shown, "session")[0].what
    shown.at = ("session", old)
    report, sessions, saved = statsworld.world()
    from tabmancer.stats import only
    folder = next(key for key, name, _ in use.projects if name == "api-server")
    shown.set_use(period(only(report, sessions, folder), sessions, saved), shown.tints)
    assert shown.at is None and not shown.spots  # before the next paint too
    shown.act("session", old)
    shown.take_key(press(Qt.Key.Key_Return))
    assert not got


def test_a_title_with_a_tag_and_more_lines_is_told_as_words(page):
    use = statsworld.period()
    for session in use.sessions.values():
        session.title = "<b>Fix</b> the tag\nand more"
    shown = page(use)
    spot = next(s for s in spots(shown, "session") if "Fix" in s.said())
    shown.hover(spot.box.center(), QPoint(0, 0))
    assert "&lt;b&gt;Fix&lt;/b&gt; the tag and more<br>" in shown.said[-1]


def test_with_motion_a_day_takes_a_moment_to_open_and_without_it_jumps(page, qapp):
    use = statsworld.period()
    moving = page(use, motion="full")
    moving.open_day(2, kept=True)
    assert moving._timer.isActive() and moving.share.get(2, 0) < 1
    for _ in range(60):
        moving._step()
    assert moving.share == {2: 1.0} and not moving._timer.isActive()  # still: no timer left running
    for mode in ("calm", "off"):
        still = page(use, motion=mode)
        still.open_day(2, kept=True)
        assert still.share == {2: 1.0} and not still._timer.isActive()


def test_many_teams_scroll_and_none_is_drawn_half(page):
    use = statsworld.period(big=True)
    shown = page(use, (1160, 640))
    assert len(use.teams) == 10 and not shown.opened  # its members would push the others off
    for team in use.teams[:3]:
        shown.act("row", ("team", team.key, ""))
    assert shown._most() > 0
    seen = {s.what for s in spots(shown, "row")}
    shown.scroll_by(10_000)
    assert shown.scrolled == shown._most() and shown.rows[-1].id in {s.what for s in spots(shown, "row")} - seen
    shown.at = ("row", shown.rows[-1].id)
    for _ in shown.rows:
        shown.take_key(press(Qt.Key.Key_Up))
    assert shown.scrolled == 0 and shown.at == ("row", shown.rows[0].id)


def test_ninety_days_say_since_when_the_names_are_known(page):
    use = statsworld.period(days=90, kept=6, nameless=3)
    shown = page(use)
    assert shown.rows[-1].kind == "nameless" and "names not kept" in shown.rows[-1].name
    assert use.named_from is not None
    day = next(iter(use.nameless))
    shown.open_day(day, kept=True)
    head, found, none = shown._done()
    assert head and not found and not none
    known = {s.what for s in spots(shown, "project") if s.box.top() < shown._foot() - 20}
    assert known and known <= set(use.by_day[day].projects)  # what is known of it instead
    assert not [s for s in spots(shown, "hour") if s.what // 24 == day]  # no hour is made up for it


def test_sessions_are_only_counted_where_their_names_are_known(page):
    use = statsworld.period(kept=8)
    shown = page(use)
    counted = [m for t in use.teams for m in t.members if m.sessions > len(m.ids)]
    assert counted
    for team in use.teams:
        for member in team.members:
            words = shown._row_said(statstimeline.Row("member", member.name, "", member.use.total, member.days,
                                                      member.hours, team, member))
            assert ("session" in words.replace("Click: its sessions", "")) == (member.sessions == len(member.ids) > 0)


def test_a_project_alone_opens_a_day_it_was_worked_on(page):
    use = statsworld.period()
    shown = page(use)
    shown.open_day(use.days - 1)
    report, sessions, saved = statsworld.world()
    from tabmancer.stats import only
    folder = next(key for key, name, _ in use.projects if name == "docs-site")
    narrow = period(only(report, sessions, folder), sessions, saved)
    shown.set_use(narrow, shown.tints)
    assert narrow.daily[shown.day] == max(narrow.daily) > 0


@pytest.mark.parametrize("size", [(1040, 660), (1160, 730), (1900, 1000)])
@pytest.mark.parametrize("days", [1, 7, 90])
def test_it_is_drawn_at_any_size_and_length(page, size, days):
    shown = page(statsworld.period(days=days), size)
    assert not shown.grab().isNull() and shown.spots
    assert all(s.box.left() >= 0 and s.box.right() <= size[0] + 1 for s in shown.spots)


def test_nothing_counted_says_so_and_takes_no_harm(page):
    from datetime import date

    from tabmancer.tokens import Report
    shown = page(period(Report(date(2026, 12, 1), 14), {}, {}))
    assert not shown.spots and shown.day == -1
    for key in (Qt.Key.Key_Down, Qt.Key.Key_Return, Qt.Key.Key_Left, Qt.Key.Key_PageDown):
        shown.take_key(press(key))
    shown.grab()


def test_a_frame_is_quick(page):
    shown = page(statsworld.period(big=True, days=30))
    spent = []
    for _ in range(5):
        start = time.perf_counter()
        shown.grab()
        spent.append(time.perf_counter() - start)
    assert min(spent) < 0.1
