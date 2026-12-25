"""The stats' Teams tab (statsspace.py) and what it plays (statsplay.py): the sums are the counter's own at the end
and only what had happened at any moment before; heads as large as what they used; nothing runs while it stands."""

from __future__ import annotations

import itertools
import math
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

import statsworld
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QKeyEvent, QMouseEvent
from PySide6.QtWidgets import QApplication

from tabmancer import teamstats
from tabmancer.desktop import look, statslook, statsplay, statsspace
from tabmancer.desktop.statsplay import DAY
from tabmancer.tokens import Event, Tokens

LEFT_BUTTON = Qt.MouseButton.LeftButton
KEYS = Qt.Key


@pytest.fixture(scope="module")
def app():
    look.fonts_for_offscreen()
    return QApplication.instance() or QApplication([])


def told(long=False, **kw):
    """(what the counter says, the story to play) of a made-up period; long: with older days, some partly kept."""
    report, sessions, saved = statsworld.world(**kw)
    if long:
        report = statsworld.older(report, sessions, saved)
    use = teamstats.period(report, sessions, saved)
    use.now = (report.days - 1) * 24 + 23
    tints = statslook.team_tints([team.name for team in use.teams])
    return use, statsplay.story_of(report, sessions, use, tints)


@pytest.fixture(scope="module")
def four():
    return told()


@pytest.fixture(scope="module")
def ten():
    return told(big=True)


class Clock:
    def __init__(self) -> None:
        self.at = 100.0

    def __call__(self) -> float:
        return self.at


@pytest.fixture
def page(app, four):
    pages = []

    def make(story=four[1], size=(1160, 720), motion="full"):
        clock = Clock()
        shown = statsspace.StatsSpace(now=clock)
        shown.clock = clock
        shown.resize(*size)
        shown.set_motion(motion)
        shown.set_story(story)
        shown.show()
        shown.grab()
        pages.append(shown)
        return shown

    yield make
    for shown in pages:
        shown.close()
        shown.deleteLater()


def key(page, code) -> bool:
    return page.take_key(QKeyEvent(QEvent.Type.KeyPress, code, Qt.KeyboardModifier.NoModifier))


def mouse(page, at: QPointF, kind=QEvent.Type.MouseButtonPress) -> None:
    held = Qt.MouseButton.NoButton if kind == QEvent.Type.MouseButtonRelease else LEFT_BUTTON
    event = QMouseEvent(kind, at, page.mapToGlobal(at), LEFT_BUTTON, held, Qt.KeyboardModifier.NoModifier)
    {QEvent.Type.MouseButtonPress: page.mousePressEvent, QEvent.Type.MouseMove: page.mouseMoveEvent,
     QEvent.Type.MouseButtonDblClick: page.mouseDoubleClickEvent,
     QEvent.Type.MouseButtonRelease: page.mouseReleaseEvent}[kind](event)


def spot(page, wanted: str) -> statsspace.Spot:
    page.grab()
    return next(s for s in reversed(page.spots) if s.key == wanted)


def group(story, name: str) -> statsplay.Group:
    return next(g for g in story.groups if g.name == name)


def frames(page, seconds: float, each: float = 0.016) -> None:
    for _ in range(round(seconds / each)):
        page.clock.at += each
        page.on_frame()


# --- the sums -------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("kw", [{}, {"big": True}, {"big": True, "kept": 6}, {"kept": 8, "nameless": 4, "days": 30},
                                {"nameless": 20}, {"days": 7}, {"long": True}, {"long": True, "big": True}])
def test_at_its_end_every_sum_is_the_counters(kw):
    use, story = told(**kw)
    whole = story.whole.at(story.end)
    assert (whole.tokens, whole.sessions, whole.days) == (use.total.total, use.session_count, use.active_days)
    assert whole.cache == pytest.approx(use.total.cache_read, abs=1)
    assert whole.seconds == pytest.approx(use.seconds, abs=90)  # the kept days' are whole seconds
    assert whole.tools == [tuple(row) for row in use.tools]
    assert [(k, n) for k, _, n in whole.projects] == [(k, t.total) for k, _, t in use.projects if t.total]
    for team in use.teams:
        shown = next(g for g in story.groups if g.key == team.key)
        facts = shown.tally.at(story.end)
        assert (shown.total, facts.sessions) == (team.use.total, team.sessions)
        assert facts.tokens == pytest.approx(team.use.total, abs=1)
        assert facts.seconds == pytest.approx(team.seconds, abs=2)
        for member in team.members:
            head = next(h for h in shown.heads if h.name == member.name)
            facts = head.tally.at(story.end)
            assert (head.total, facts.sessions, head.lead, head.cli) == (
                member.use.total, member.sessions, member.lead, member.cli)
            assert facts.tokens == pytest.approx(member.use.total, abs=1)
            assert facts.seconds == pytest.approx(member.seconds, abs=2)
    for name, those in ((statsplay.ALONE, use.alone), (statsplay.UNKNOWN, use.unknown)):
        shown = next((g for g in story.groups if g.name == name), None)
        assert (shown.tally.used(story.end) if shown else 0) == pytest.approx(those.use.total, abs=1)
    assert [sum(n for *_, n in day) for day in story.bars] == use.daily
    assert story.nameless == sum(use.nameless.values()) and bool(story.note) == bool(use.nameless)


def test_the_records_are_the_other_pages(four, ten):
    for use, story in (four, ten):
        facts, said = story.whole.at(story.end), {what: (much, when) for what, much, when in use.records}
        day, seconds = facts.longest
        assert said["Longest day"] == (statsspace.duration(seconds), f"{story.day(day):%a %d %b}")
        assert said["Days in a row"][0] == str(facts.streak)
        assert said["Busiest hour"][0] == f"{statsplay.WEEKDAYS[facts.busiest[0]]} {facts.busiest[1]:02d}:00"


@pytest.mark.parametrize("kw", [{}, {"big": True, "days": 90}, {"kept": 8, "days": 30}])
def test_a_time_reads_as_on_the_other_pages(kw):
    """Summed in hours of the clock, 4h 06m came out a hair less and was told as 4h 05m."""
    use, story = told(**kw)
    days = story.whole.day_seconds(story.end)
    assert [statsspace.duration(n) for n in days] == [statsspace.duration(n) for n in use.day_seconds]
    for team in use.teams:
        shown = next(g for g in story.groups if g.key == team.key)
        assert statsspace.duration(shown.tally.at(story.end).seconds) == statsspace.duration(team.seconds)
        for member in team.members:
            head = next(h for h in shown.heads if h.name == member.name)
            assert statsspace.duration(head.tally.at(story.end).seconds) == statsspace.duration(member.seconds)


@pytest.mark.parametrize("kw", [{}, {"big": True, "kept": 6}])
def test_a_moment_has_what_was_done_by_then_and_no_more(kw):
    use, story = told(**kw)
    ends = [i * DAY for i in range(1, story.days + 1)]
    assert [story.whole.used(t) for t in ends] == pytest.approx(list(itertools.accumulate(use.daily)), abs=1)
    for team in use.teams:
        shown = next(g for g in story.groups if g.key == team.key)
        for t in ends:
            done = sum(n for day, n in team.days.items() if (day + 1) * DAY <= t)
            assert shown.tally.used(t) == pytest.approx(done, abs=1)
            facts = shown.tally.at(t)
            assert facts.days == sum((day + 1) * DAY <= t for day in team.days)
            assert sum(share for _, share in facts.models) == pytest.approx(1.0 if done else 0.0)
    seconds = [story.whole.at(t).seconds for t in ends]
    assert seconds == pytest.approx(list(itertools.accumulate(use.day_seconds)), abs=90)


def test_nothing_shrinks_as_it_plays(ten):
    _, story = ten
    moments = [story.end * i / 97 for i in range(98)]
    for _, head in story.heads():
        used = [head.tally.tokens.at(t) for t in moments]
        assert used == sorted(used) and used[0] == 0 and used[-1] == head.total


def test_a_period_with_nothing_in_it_says_so(app, page):
    report, sessions, saved = statsworld.world()
    report.cells, report.events, report.models = {}, [], {}
    report.__dict__.pop("activity", None)
    use = teamstats.period(report, sessions, saved)
    story = statsplay.story_of(report, sessions, use, {})
    shown = page(story)
    assert key(shown, KEYS.Key_Space) and not shown.playing and not shown.frame.isActive()
    assert key(shown, KEYS.Key_Left) and not key(shown, KEYS.Key_Escape)
    shown.grab()


# --- where they are -------------------------------------------------------------------------------------------

@pytest.mark.parametrize("size", [(690, 470), (820, 530), (1500, 850)])
def test_no_head_lies_on_another_and_all_of_it_fits(ten, size):
    _, story = ten
    x0, y0, x1, y1 = statsplay.lay(story, *size)
    assert x1 - x0 <= size[0] and y1 - y0 <= size[1]
    heads = [(g.x + h.x, g.y + h.y, h.r) for g, h in story.heads()]
    for (ax, ay, ar), (bx, by, br) in itertools.combinations(heads, 2):
        assert math.hypot(ax - bx, ay - by) >= ar + br
    assert all(x0 <= x - r and x + r <= x1 and y0 <= y - r and y + r <= y1 for x, y, r in heads)


@pytest.mark.parametrize("size", [(690, 470), (756, 530), (1500, 850)])
def test_two_teams_of_one_colour_are_not_side_by_side(ten, size):
    _, story = ten
    statsplay.lay(story, *size)
    teams = [(g, g.x + g.box[0], g.y + g.box[1], g.x + g.box[2], g.y + g.box[3] + statsplay.TITLE)
             for g in story.groups if g.team]
    alike = [(a, b) for a, b in itertools.combinations(teams, 2) if a[0].tint == b[0].tint]
    assert len(alike) >= 4  # ten teams, six colours
    for (_, ax0, ay0, ax1, ay1), (_, bx0, by0, bx1, by1) in alike:
        assert max(bx0 - ax1, ax0 - bx1, by0 - ay1, ay0 - by1) >= statsplay.BESIDE


def test_with_too_many_of_one_colour_they_still_all_find_a_place():
    places = statsplay.pack([(100.0, 80.0)] * 9, 1.4, ["#4db6a8"] * 9)
    assert len(set(places)) == 9


@pytest.mark.parametrize("size", [(1040, 660), (1160, 720), (1600, 1000)])
def test_a_name_stands_on_no_head_no_line_and_no_other_name(page, ten, monkeypatch, size):
    drawn = []
    real = statsspace.say
    monkeypatch.setattr(statsspace, "say", lambda p, x, y, text, px=13, *a, **kw: (
        drawn.append((text, x, y, px)), real(p, x, y, text, px, *a, **kw))[1])
    shown = page(ten[1], size)
    seen = 0
    for near in ["", *(g.key for g in ten[1].groups if g.team)]:
        shown.pick(near)
        frames(shown, 1.0)
        for group_ in (g for g in ten[1].groups if g.team and near in ("", g.key)):
            heads = [(h, shown.spot(group_.x + h.x, group_.y + h.y), h.r * shown.cam[2]) for h in group_.heads]
            lead = next(at for h, at, _ in heads if h.lead)
            names = {h.name for h in group_.heads}
            drawn.clear()
            image = statsspace.QPixmap(10, 10)
            p = statsspace.QPainter(image)
            shown.draw_names(p, group_, [(h, at, r) for h, at, r in heads], 1.0)
            p.end()
            boxes = [statsspace.QRectF(x, y - 11, statslook.wide(text, 12), 14) for text, x, y, px in drawn if text in names]
            seen += len(boxes)
            for box in boxes:
                middle = box.center()
                for _, at, r in heads:
                    away = math.hypot(max(0, abs(at.x() - middle.x()) - box.width() / 2), max(0, abs(at.y() - middle.y()) - 7))
                    assert away >= r - 0.01
                    for i in range(200):  # its line to the lead
                        spot_ = lead + (at - lead) * (i / 199)
                        assert not box.contains(spot_)
            assert not any(a.intersects(b) for a, b in itertools.combinations(boxes, 2))
    assert seen > 40


def test_a_head_is_as_large_as_what_it_used(four):
    _, story = four
    statsplay.lay(story, 820, 530)
    most = max((h for _, h in story.heads()), key=lambda h: h.total)
    for _, head in story.heads():
        if head.r > statsplay.LEAST:
            assert (head.r / most.r) ** 2 == pytest.approx(head.total / most.total)
        assert head.r >= statsplay.LEAST


def test_many_teams_are_laid_fast_enough(app):
    """Forty teams and three hundred sessions of your own: far under the tenth of a second the window may stand."""
    import time

    _, story = told(big=True)
    teams = [g for g in story.groups if g.team]
    lone = group(story, statsplay.ALONE)
    from dataclasses import replace
    story.groups = [replace(g, key=f"{g.key}{n}", heads=[replace(h, key=f"{n}{h.key}") for h in g.heads])
                    for n in range(4) for g in teams]
    story.groups.append(replace(lone, heads=[replace(lone.heads[0], key=str(n), total=9_000_000 // (n + 1)) for n in range(300)]))
    spent = []
    for _ in range(3):
        begin = time.perf_counter()
        statsplay.lay(story, 820, 530)
        spent.append(time.perf_counter() - begin)
    assert min(spent) < 0.5, spent  # 0.03 s here; a busy CI machine is given room
    heads = [(g.x + h.x, g.y + h.y, h.r) for g, h in story.heads()]
    assert all(math.hypot(a[0] - b[0], a[1] - b[1]) >= a[2] + b[2] - 1e-6 for a, b in itertools.combinations(heads, 2))


# --- playing --------------------------------------------------------------------------------------------------

def test_space_plays_the_period_to_its_end_and_then_nothing_runs(page):
    shown = page()
    assert shown.at_end() and not shown.frame.isActive()
    assert key(shown, KEYS.Key_Space) and shown.playing and shown.frame.isActive()
    first = next(i for i, day in enumerate(shown.story.bars) if day)
    assert shown.t == first * DAY  # no waiting through days without anything
    frames(shown, 1.0)
    assert first * DAY < shown.t < shown.story.end
    assert key(shown, KEYS.Key_Space) and not shown.playing and not shown.frame.isActive()
    stood = shown.t
    key(shown, KEYS.Key_Space)
    assert shown.t == stood  # on from there
    frames(shown, statsspace.LONGEST + 1)
    assert shown.at_end() and not shown.playing and not shown.frame.isActive()


@pytest.mark.parametrize("motion", ["calm", "off"])
def test_without_motion_it_plays_day_by_day_and_goes_to_a_team_at_once(page, motion):
    shown = page(motion=motion)
    key(shown, KEYS.Key_Space)
    assert shown.frame.interval() == statsspace.STEP
    seen = []
    while shown.playing:
        shown.clock.at += statsspace.STEP / 1000
        shown.on_frame()
        seen.append(shown.t)
    assert all(t % DAY == 0 for t in seen[:-1]) and seen[-1] == shown.story.end
    shown.pick(group(shown.story, "shop").key)
    assert shown.way is None and shown.cam == shown.aim() and not shown.frame.isActive()


def test_the_arrows_step_a_day(page):
    shown = page()
    key(shown, KEYS.Key_Left)
    assert shown.t == (shown.story.days - 1) * DAY
    key(shown, KEYS.Key_Left)
    assert shown.t == (shown.story.days - 2) * DAY
    shown.go(50.0)
    key(shown, KEYS.Key_Right)
    assert shown.t == 4 * DAY
    shown.go(50.0)
    key(shown, KEYS.Key_Left)
    assert shown.t == 2 * DAY
    key(shown, KEYS.Key_Home)
    assert shown.t == 0
    key(shown, KEYS.Key_Left)
    assert shown.t == 0
    key(shown, KEYS.Key_End)
    assert shown.at_end()
    key(shown, KEYS.Key_Space)
    key(shown, KEYS.Key_Right)
    assert not shown.playing  # a step by hand stops it


def test_the_slider_is_dragged(page):
    shown = page()
    box = shown.track()
    mouse(shown, QPointF(box.left() + box.width() * 0.25, box.center().y()))
    assert shown.t == pytest.approx(shown.story.days * DAY * 0.25)
    mouse(shown, QPointF(box.left() + box.width() * 0.5, box.top() - 200), QEvent.Type.MouseMove)
    assert shown.t == pytest.approx(shown.story.days * DAY * 0.5)
    mouse(shown, QPointF(box.right() + 90, 0), QEvent.Type.MouseMove)
    assert shown.at_end()
    mouse(shown, QPointF(box.right(), 0), QEvent.Type.MouseButtonRelease)
    mouse(shown, QPointF(box.left(), box.center().y()), QEvent.Type.MouseMove)
    assert shown.at_end()


def test_out_of_sight_nothing_runs(page):
    shown = page()
    shown.play()
    shown.hide()
    assert not shown.frame.isActive() and not shown.playing


def test_the_right_side_follows_the_slider(page, monkeypatch):
    shown = page()
    said = []
    real = statsspace.say
    monkeypatch.setattr(statsspace, "say", lambda p, x, y, text, *a, **kw: (said.append(text), real(p, x, y, text, *a, **kw))[1])
    shop = group(shown.story, "shop")
    api = next(h for h in shop.heads if h.name == "api")
    shown.pick(api.key)
    texts = []
    for t in (9 * DAY, 12 * DAY, shown.story.end):
        shown.go(t)
        said.clear()
        shown.grab()
        facts = api.tally.at(t)
        for wanted in (statsspace.human(facts.tokens), statsspace.duration(facts.seconds), f"{facts.tools[0][1]:,}",
                       f"{shown.story.day(facts.longest[0]):%a %d %b}, {statsspace.duration(facts.longest[1])}"):
            assert wanted in said
        texts.append((facts.tokens, facts.seconds, facts.days, facts.tools))
    assert all(a != b for a, b in itertools.pairwise(texts))


# --- picking --------------------------------------------------------------------------------------------------

def test_a_click_on_a_team_eases_onto_it_and_esc_goes_back(page, ten):
    shown = page(ten[1])
    team = group(shown.story, "launch-page")
    small = max(h.r for h in team.heads) * shown.cam[2]
    mouse(shown, spot(shown, team.key).box.bottomLeft() + QPointF(4, -4))
    assert shown.picked == shown.near == team.key and shown.way is not None and shown.frame.isActive()
    before = shown.cam
    frames(shown, 0.1)
    assert before != shown.cam != shown.aim()
    frames(shown, statsspace.EASE)
    assert shown.cam == shown.aim() and not shown.frame.isActive()
    assert max(h.r for h in team.heads) * shown.cam[2] > 2 * small
    stage = shown.stage()
    for head in team.heads:
        assert stage.contains(shown.spot(team.x + head.x, team.y + head.y))
    assert key(shown, KEYS.Key_Escape) and not shown.picked and not shown.near
    frames(shown, statsspace.EASE + 0.1)
    assert shown.cam == before and shown.shade == 0.0
    assert not key(shown, KEYS.Key_Escape)  # now the window may close


def test_a_click_on_a_head_picks_it_and_esc_steps_out_one_at_a_time(page):
    shown = page()
    shop = group(shown.story, "shop")
    ui = next(h for h in shop.heads if h.name == "ui")
    mouse(shown, spot(shown, ui.key).box.center())
    assert (shown.picked, shown.near) == (ui.key, "")
    mouse(shown, spot(shown, ui.key).box.center())
    assert shown.picked == ""  # the same again lets go
    shown.pick(shop.key)
    shown.pick(ui.key)
    assert (shown.picked, shown.near) == (ui.key, shop.key)
    key(shown, KEYS.Key_Escape)
    assert shown.picked == shop.key
    key(shown, KEYS.Key_Escape)
    assert shown.picked == shown.near == ""


def test_the_lists_on_the_right_pick_too(page):
    shown = page()
    shop = group(shown.story, "shop")
    side = shown.width() - statsspace.EDGE - statsspace.SIDE
    mouse(shown, spot(shown, shop.key).box.center())
    assert spot(shown, shop.key) and shown.near == shop.key
    row = next(s for s in reversed(shown.spots) if s.key == shop.heads[1].key and s.box.left() > side - 10)
    mouse(shown, row.box.center())
    assert shown.picked == shop.heads[1].key


def test_a_session_is_shown_in_the_list_and_a_project_picked(page):
    shown = page()
    sessions, projects = [], []
    shown.picked_session.connect(sessions.append)
    shown.picked_project.connect(projects.append)
    assert not key(shown, KEYS.Key_Return)  # nobody picked: the window's own
    shop = group(shown.story, "shop")
    shown.pick(shop.key)
    assert not key(shown, KEYS.Key_Return)
    shown.pick(shop.heads[0].key)
    assert key(shown, KEYS.Key_Return) and sessions == ["shop-lead-id"]
    mouse(shown, spot(shown, "list").box.center())
    assert sessions == ["shop-lead-id"] * 2
    shown.pick("")
    frames(shown, 1.0)
    at = spot(shown, shop.heads[1].key).box.center()
    mouse(shown, at)
    mouse(shown, at, QEvent.Type.MouseButtonDblClick)
    assert sessions[2:] == [f"shop-{shop.heads[1].name}-id"]
    shown.pick("")
    most = shown.story.whole.at(shown.story.end).projects[0]
    mouse(shown, spot(shown, f"project/{most[0]}").box.center())
    assert projects == [most[0]]


def test_no_list_is_only_a_title_and_how_many_more(page, ten, monkeypatch):
    said = []
    real = statsspace.say
    monkeypatch.setattr(statsspace, "say", lambda p, x, y, text, *a, **kw: (said.append(text), real(p, x, y, text, *a, **kw))[1])
    titles = {"Teams", "Members", "Sessions", "Projects", "Models and tools", "Worth remembering"}
    for size in ((1040, 660), (1160, 720), (900, 540)):
        shown = page(ten[1], size)
        for wanted in ["", *(g.key for g in ten[1].groups), ten[1].groups[0].heads[1].key]:
            shown.pick(wanted)
            said.clear()
            shown.grab()
            assert not any(a in titles and b.startswith("and ") for a, b in itertools.pairwise(said))
            assert "Models and tools" in said


def test_what_was_picked_stays_when_it_is_counted_again(page):
    shown = page()
    shop = group(shown.story, "shop")
    shown.pick(shop.heads[1].key)
    name = shop.heads[1].name
    _, week = told(days=7)
    shown.set_story(week)
    assert shown.story.find(shown.picked)[1].name == name and shown.at_end()
    assert not shown.frame.isActive()
    _, none = told(nameless=20)
    shown.set_story(none)
    assert shown.picked == shown.near == ""
    shown.grab()


def test_the_pointer_says_exact_numbers(page, four):
    use, _ = four
    shown = page()
    shop = next(t for t in use.teams if t.name == "shop")
    lead = shop.members[0]
    words = spot(shown, f"{shop.key}/{lead.name}").tip()
    assert "lead · shop" in words and f"{lead.use.total:,} tokens" in words
    assert f"{shop.use.total:,} tokens" in spot(shown, shop.key).tip()
    top = max(range(use.days), key=use.daily.__getitem__)
    words = shown.tip_day(top)
    assert f"{use.daily[top]:,} tokens" in words and statsspace.duration(use.day_seconds[top]) in words
    shown.go(0.0)
    assert "0 tokens" in shown.tip_group(group(shown.story, "shop"))


def test_a_name_from_outside_is_told_as_words(page, monkeypatch):
    shown = page()
    said = []
    monkeypatch.setattr(statsspace.QToolTip, "showText", lambda at, text, *_: said.append(text))
    shown.tell(shown.pos(), "<img src=x> & co\n5 tokens")
    assert said == ["<b>&lt;img src=x&gt; &amp; co</b><br>5 tokens"]


def test_the_days_told_by_a_sum_alone_are_named(page, monkeypatch):
    use, story = told(kept=8, nameless=4, days=30)
    said = []
    real = statsspace.say
    monkeypatch.setattr(statsspace, "say", lambda p, x, y, text, *a, **kw: (said.append(text), real(p, x, y, text, *a, **kw))[1])
    page(story)
    assert statsplay.NAMELESS in said and teamstats.since_words(use) in said
    assert statsspace.human(sum(use.nameless.values())) in said


def made(change=None, forget=(), **kw):
    """As told(), of a report changed first; `forget`: sessions no list has any more."""
    report, sessions, saved = statsworld.world(**kw)
    if change:
        change(report)
    sessions = {sid: one for sid, one in sessions.items() if sid not in forget}
    use = teamstats.period(report, sessions, saved)
    use.now = (report.days - 1) * 24 + 23
    return use, statsplay.story_of(report, sessions, use, {})


def test_a_session_with_replies_but_no_tokens_is_no_trouble():
    def call(report):
        report.events.append(Event("quiet-id", report.events[-1].at, "gemini-4-neon-high", Tokens(), ["run_command"], []))
        report.__dict__.pop("activity", None)

    use, story = made(call)
    assert story.whole.used(story.end) == use.total.total


@pytest.mark.parametrize("kw", [{"kept": 6}, {"kept": 6, "nameless": 1}, {"kept": 6, "nameless": 3}, {"big": True, "kept": 6}])
def test_at_no_moment_have_the_teams_more_than_everyone(kw):
    use, story = made(**kw)
    seen = 0
    for quarter in range(int(story.end * 4) + 1):
        t = quarter / 4
        rest = story.whole.used(t) - sum(group.tally.used(t) for group in story.groups)
        assert -len(story.groups) <= rest <= story.nameless + len(story.groups)
        assert rest >= seen - 2 * len(story.groups)  # what has no name only grows
        seen = rest
        facts = story.whole.at(t)
        assert sum(n for *_, n in facts.projects) == pytest.approx(facts.tokens, abs=len(facts.projects) + 1)
    assert seen == pytest.approx(sum(use.nameless.values()), abs=len(story.groups))


def test_a_kept_days_rest_is_with_what_has_no_name(page, monkeypatch):
    def more(report):
        report.archive[sorted(report.archive)[1]].use.unsplit += 5_000_000

    use, story = made(more, forget=("alone-5-id",), kept=4)
    unlisted = group(story, statsplay.UNKNOWN)
    assert unlisted.total == sum(unlisted.days.values()) == use.sessions["alone-5-id"].use.total
    assert story.nameless == 5_000_000 and not story.note
    assert story.whole.used(story.end) == use.total.total
    assert sum(g.total for g in story.groups) + story.nameless == use.total.total
    assert [sum(n for *_, n in day) for day in story.bars] == use.daily
    said = []
    real = statsspace.say
    monkeypatch.setattr(statsspace, "say", lambda p, x, y, text, *a, **kw: (said.append(text), real(p, x, y, text, *a, **kw))[1])
    page(story)
    assert statsplay.NAMELESS in said and statsspace.human(5_000_000) in said


def test_what_rounding_leaves_is_not_called_nameless(page, monkeypatch):
    _, story = made(kept=6, nameless=1)
    shown = page(story)
    said = []
    real = statsspace.say
    monkeypatch.setattr(statsspace, "say", lambda p, x, y, text, *a, **kw: (said.append(text), real(p, x, y, text, *a, **kw))[1])
    monkeypatch.setattr(story.whole, "used", lambda t: sum(g.tally.used(t) for g in story.groups) + 2)
    shown.update()
    shown.grab()
    assert statsplay.NAMELESS not in said
