"""What wants something of you, told apart at a glance: a session that asks (a white bubble with its question), one
that needs your OK (red), one whose turn is over (a still green ring); in Space, the team view and the rail. Skipped
without the desktop extra."""

import importlib
import math
import os
from types import SimpleNamespace

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from tabmancer import asking
from tabmancer import viewmodel as VM
from tabmancer.desktop import graphspace as G
from tabmancer.desktop import look, rail, teamgraph
from tabmancer.desktop import main as desktop_main

look.fonts_for_offscreen()


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-tests"])


@pytest.fixture(autouse=True)
def motion(monkeypatch, qapp):
    said = SimpleNamespace(now="full")
    monkeypatch.setattr(G, "motion", lambda: said.now)
    yield said
    for left in QApplication.topLevelWidgets():
        if isinstance(left, G.GraphSpace | teamgraph.TeamGraph):
            left.close()
            left.deleteLater()
    qapp.processEvents()


class Clock:
    at = 100.0

    def __call__(self) -> float:
        return self.at


def team(name, *mates, **asks):
    return [G.Member(name, n, n == "lead", "asks" if n in asks else "idle", session=f"{name}-{n}", model="sonnet 5.6",
                     asks=asks.get(n, "")) for n in ("lead", *mates)]


def lone(name, asks=""):
    return G.Member("", name, session=name, project=name, state="asks" if asks else "idle", asks=asks)


def made(members, size=(1400, 900)):
    clock = Clock()
    space = G.GraphSpace(now=clock)
    space.set_canvas_mode(True)
    space.set_hud_margins(0.0, 0.0)
    space.resize(*size)
    space.show()
    space.set_members(members, {})
    space.fit()
    settle(space, clock)
    return space, clock


def settle(space, clock):
    space.grab()
    for _ in range(3000):
        if not space.frames.isActive():
            break
        clock.at += 0.016
        space.on_frame()
    else:
        raise AssertionError("still moving")
    clock.at += 1.0
    space.grab()


def stood(space, clock, seconds=G.STANDS + 0.1):
    """So long that a bubble that stands badly takes another place, and is there."""
    space.redraw()
    space.grab()
    clock.at += seconds
    space.redraw()
    settle(space, clock)


def pointer(space, point, kind=QEvent.Type.MouseMove, button=Qt.MouseButton.NoButton):
    event = QMouseEvent(kind, QPointF(point), space.mapToGlobal(QPointF(point)), button, button,
                        Qt.KeyboardModifier.NoModifier)
    {QEvent.Type.MouseMove: space.mouseMoveEvent, QEvent.Type.MouseButtonPress: space.mousePressEvent,
     QEvent.Type.MouseButtonRelease: space.mouseReleaseEvent}[kind](event)


def view_of(name, tone, label="", state="idle", **more):
    return VM.MemberView(name, name == "lead", "", f"id-{name}", state, label or tone, tone, model="claude-sonnet-5-6",
                         **more)


ASKING = view_of("api", "your-turn!", "needs you", "needs-you", needs_you=True, asks="Auth method")
ALLOW = view_of("tests", "your-turn!", "needs your OK", "needs-you", needs_you=True)
WAITS = view_of("ui", "your-turn", "waiting for you", "waiting", needs_you=True)
RESTS = view_of("docs", "done", "waiting for team")
WORKS = view_of("lead", "working", "working", "working")


def team_view(*members):
    return VM.TeamView("shop", "C:/work", "", len(members), 0, list(members), [], [], lead="lead")


# --- which is which ------------------------------------------------------------------------------------------


def test_a_question_a_permission_a_turn_over_and_a_rest_are_four_things():
    ways = [teamgraph.standing(m) for m in (ASKING, ALLOW, WAITS, RESTS, WORKS)]
    assert ways == ["asks", "needs", "waiting", "resting", "working"]
    at_limit = view_of("x", "to-continue", "at the limit", "limit")
    assert teamgraph.standing(at_limit) == "stopped"


def snapshot(*teams, rows=()):
    view = SimpleNamespace(teams=list(teams), sessions=[row for row, _ in rows], links=[])
    return SimpleNamespace(view=view, sessions={row.id: s for row, s in rows}, team_states={}, bus=[])


def test_the_space_is_told_the_question_and_what_a_permission_needs(monkeypatch):
    told, _ = G.members_of(snapshot(team_view(WORKS, ASKING, ALLOW, WAITS, RESTS)))
    by = {m.name: m for m in told}
    assert {n: m.state for n, m in by.items()} == {"lead": "working", "api": "asks", "tests": "needs", "ui": "waiting",
                                                   "docs": "idle"}
    assert {n: m.asks for n, m in by.items() if m.asks} == {"api": "Auth method"}
    assert by["tests"].activity == "needs your OK" and by["ui"].activity == by["docs"].activity == ""
    assert G.lone_state("your-turn!") == "needs" and G.lone_state("your-turn") == "waiting"


def test_a_change_of_state_keeps_every_dot_where_it_is(qapp):
    """The words of a state never take the model's place: the room a dot asks for, and so the layout, stays."""
    space, clock = made(team("shop", "api", "ui"))
    before = {n.key: (n.x, n.y, n.room) for n in space.space.alive()}
    for state, asks, said in (("asks", "Which of the two sign-ins do we keep?", ""), ("needs", "", "needs your OK"),
                              ("waiting", "", ""), ("idle", "", "")):
        now = team("shop", "api", "ui")
        now[1] = G.Member("shop", "api", False, state, session="shop-api", model="sonnet 5.6", asks=asks, activity=said)
        space.set_members(now, {})
        assert not space.space.running(), state
        settle(space, clock)
        assert {n.key: (n.x, n.y, n.room) for n in space.space.alive()} == before, state


# --- the bubble ----------------------------------------------------------------------------------------------


def crowd():
    return [*team("shop", "api", "ui", "tests", api="Auth method", tests="Which browsers do we test on, and since when?"),
            *team("docs", "writer", "examples", lead="Outline fine as it is?", examples="Python or shell first?"),
            *team("app", *(f"m{i}" for i in range(8)), m1="Ship today?", m4="Which icon set?", m7="Keep the old handler?"),
            lone("Rate limit docs", "Per key or per user?"), lone("Nightly"), lone("Refactor", "plan ready")]


@pytest.mark.parametrize(("size", "zoom"), [((1400, 900), 1.0), ((1000, 700), 1.0), ((1400, 900), 1.6), ((1400, 900), 0.6)])
def test_a_bubble_covers_no_dot_no_word_and_no_bubble(qapp, monkeypatch, size, zoom):
    words = []
    place = G.GraphSpace.place_bubbles
    monkeypatch.setattr(G.GraphSpace, "place_bubbles", lambda self, said: (words.__setitem__(slice(None), said),
                                                                           place(self, said))[1])
    space, clock = made(crowd(), size)
    if zoom != 1.0:
        space.zoom_by(zoom)
        settle(space, clock)
    stood(space, clock)  # the view came nearer or went out to fit them: what stands badly since then has moved
    asking = [n for n in space.space.alive() if n.asks]
    assert len(asking) == 9 and set(space.bubbles) == {n.key for n in asking}
    sight = QRectF(space.rect())
    for key, bubble in space.bubbles.items():
        n = space.space.nodes[key]
        if not sight.adjusted(40, 60, -40, -60).contains(space.to_screen(n.x, n.y)):
            continue  # zoomed in: its dot at the edge or out of sight
        box = bubble.box.adjusted(0.0, -G.BOB, 0.0, G.BOB)  # wherever its bob takes it
        for other in space.space.alive():
            spot = space.to_screen(other.x, other.y)
            near = QPointF(G.clamp_to(spot.x(), box.left(), box.right()), G.clamp_to(spot.y(), box.top(), box.bottom()))
            assert math.hypot(near.x() - spot.x(), near.y() - spot.y()) >= other.radius * space.cam.s, (key, other.key)
        for spot in words:
            assert not box.intersects(spot.adjusted(G.HALO, G.HALO, -G.HALO, -G.HALO)), key
        for name, spot in space.labels.items():
            assert not box.intersects(spot), (key, name)
        for other, theirs in space.bubbles.items():
            assert other == key or not box.intersects(theirs.box), (key, other)


def test_a_bubble_goes_round_a_dot_and_a_bubble_where_it_would_come(qapp):
    space, clock = made([lone("a", "Per key or per user?"), lone("b", "Keep the old handler?"), lone("quiet")])
    first = space.space.nodes["/a"]
    free = space.bubbles["/a"].way
    middle = space.to_world(space.bubbles["/a"].box.center())
    quiet, b = space.space.nodes["/quiet"], space.space.nodes["/b"]
    space.place_bubbles([])
    quiet.x, quiet.y = middle
    b.x, b.y = first.x + 6.0, first.y + 40.0
    space.place_bubbles([])
    assert space.bubbles["/a"].way == free  # not for one that only comes by
    clock.at += G.STANDS
    space.place_bubbles([])
    ours, theirs = space.bubbles["/a"], space.bubbles["/b"]
    assert ours.way != free and not ours.box.intersects(theirs.box)
    b.x, b.y = first.x, first.y + 6.0  # one over the other: their bubbles still apart
    quiet.x, quiet.y = first.x + 900.0, first.y
    space.place_bubbles([])
    clock.at += G.STANDS
    space.place_bubbles([])
    assert not space.bubbles["/a"].box.intersects(space.bubbles["/b"].box)


def test_what_a_permission_needs_is_under_its_name(qapp):
    space, _clock = made([G.Member("shop", "tests", False, "needs", session="t", model="sonnet 5.6",
                                   activity="needs your OK"), lone("Nightly")])
    spots = space.word_spots(space.now(), space.space.alive(), set())
    said = {run[0] for _, runs, _, _ in spots for run in runs}
    assert "needs your OK" in said


def test_a_bubble_says_the_question_and_far_out_only_that_there_is_one(qapp):
    space, clock = made([*team("shop", "api", api="Auth method"),
                         lone("Long", "Which of the two sign-in ways do we keep for the older apps?")])
    said = {space.space.nodes[k].name: b.words for k, b in space.bubbles.items()}
    assert said["api"] == "Auth method" and len(said["Long"]) <= G.BUBBLE_MOST and said["Long"].endswith("…")
    space.zoom_by(0.3)
    settle(space, clock)
    assert space.cam.s < G.LABEL_FROM and {b.words for b in space.bubbles.values()} == {""}


def test_a_question_without_its_words_is_a_small_round_sign(qapp):
    """Claude Code writes a question down only with its answer: asks is then the plain 'asks you'."""
    plain = view_of("api", "your-turn!", "needs you", "needs-you", needs_you=True, asks=teamgraph.NO_WORDS)
    told, _ = G.members_of(snapshot(team_view(WORKS, plain, ASKING)))
    first = next(m for m in told if m.asks == teamgraph.NO_WORDS)
    assert first.state == "asks" and first.activity == "asks you"  # said under its name instead
    assert teamgraph.state_line(plain) == ("asks you", teamgraph.ASK)
    space, _clock = made([first, G.Member("", "b", state="asks", asks="Auth method", session="b", model="sonnet 5.6")])
    bubble = space.bubbles[first.key]
    assert bubble.words == "" and bubble.box.width() == bubble.box.height() and space.bubbles["/b"].words == "Auth method"
    pointer(space, bubble.box.center())
    assert "asks you something" in space.toolTip()


def test_a_tail_crosses_no_teams_name(qapp):
    space, _clock = made(team("docs", "writer", "examples", lead="Outline fine as it is?"), (700, 480))
    n = space.space.nodes["docs/lead"]
    spot = space.to_screen(n.x, n.y)
    space.labels = {"docs": QRectF(spot.x() - 90, spot.y() - 75, 180, 16)}  # a name right over the dot
    space.place_bubbles([])
    bubble, name = space.bubbles["docs/lead"], space.labels["docs"]
    end = bubble.box.center()
    for i in range(21):
        x, y = (bubble.tip.x() + (end.x() - bubble.tip.x()) * i / 20, bubble.tip.y() + (end.y() - bubble.tip.y()) * i / 20)
        assert not name.contains(x, y)


@pytest.mark.parametrize("canvas", [True, False])
def test_no_light_lies_behind_a_team(qapp, canvas):
    """The ground between a team's dots is the bare ground: no glow, no tint."""
    space, _clock = made(team("shop", "api", "ui", "tests"))
    space.set_canvas_mode(canvas)
    settle(space, _clock)
    image = space.grab().toImage()
    ground = image.pixelColor(3, 3).name()
    spots = [space.to_screen(n.x, n.y) for n in space.space.alive() if n.team]
    middle = QPointF(sum(s.x() for s in spots) / len(spots), sum(s.y() for s in spots) / len(spots))
    seen = [image.pixelColor(round(middle.x()) + dx, round(middle.y()) + dy).name() for dx in range(-90, 91, 7)
            for dy in range(-90, 91, 7)]
    assert seen.count(ground) > len(seen) * 0.5, (ground, max(set(seen), key=seen.count))


def test_a_question_answered_takes_its_bubble_along(qapp):
    space, clock = made(team("shop", "api", api="Auth method"))
    assert set(space.bubbles) == {"shop/api"}
    space.set_members(team("shop", "api"), {})
    settle(space, clock)
    assert space.bubbles == {}


def test_a_click_on_the_bubble_goes_to_its_session_and_moves_nothing(qapp):
    space, _clock = made([*team("shop", "api", api="Auth method"), lone("Nightly")])
    told, picked = [], []
    space.answer_asked.connect(lambda team, session: told.append((team, session)))
    space.picked.connect(lambda team, session: picked.append(session))
    middle = space.bubbles["shop/api"].box.center()
    pointer(space, middle)
    assert space.cursor().shape() == Qt.CursorShape.PointingHandCursor and "Auth method" in space.toolTip()
    assert space.hovered == "shop/api"
    QTest.mouseClick(space, Qt.MouseButton.LeftButton, pos=middle.toPoint())
    assert told == [("shop", "shop-api")] and picked == [] and space.chosen == "shop/api"
    # Let go elsewhere: no click; and the next press is a plain one again.
    pointer(space, middle, QEvent.Type.MouseButtonPress, Qt.MouseButton.LeftButton)
    pointer(space, QPointF(5, 200), QEvent.Type.MouseButtonRelease, Qt.MouseButton.LeftButton)
    assert len(told) == 1 and space.answering is None


def test_the_actions_of_one_that_asks_come_over_its_bubble(qapp):
    space, _clock = made(team("shop", "api", "ui", api="Auth method"))
    at = {}
    space.node_hovered.connect(lambda team, session, spot, *rest: at.__setitem__(session, spot))
    for key in ("shop/api", "shop/ui"):
        n = space.space.nodes[key]
        space._emit_hover(key)
        spot = space.to_screen(n.x, n.y)
        if key == "shop/api":  # the pill's foot is 12 over the point it is given
            assert at["shop-api"].y() - 12 < space.bubbles[key].box.top() < spot.y()
        else:
            assert at["shop-ui"] == spot


def test_a_bubble_bobs_at_the_slow_beat_and_not_at_all_in_calm_or_without_motion(qapp, motion):
    space, clock = made(team("shop", "api", api="Auth method"))
    area = space.bubbles["shop/api"].reach().toAlignedRect()

    def seen():
        looks = set()
        for _ in range(6):
            clock.at += 0.45
            image = space.grab(area).toImage()  # kept while its bytes are read
            looks.add(bytes(image.constBits()))
        return len(looks)

    assert not space.frames.isActive() and space.breathing() and seen() > 1
    for calm in ("calm", "off"):
        space.set_motion(calm)
        settle(space, clock)
        assert not space.breathing() and not space.frames.isActive() and seen() == 1, calm


def test_a_new_question_pops_up_and_then_everything_rests(qapp):
    space, clock = made(team("shop", "api"))
    space.set_members(team("shop", "api", api="Auth method"), {})
    assert space.popping(clock.at) and space.frames.isActive() and not space.space.running()
    settle(space, clock)
    assert not space.popping(clock.at) and not space.full
    space.set_members(team("shop", "api", api="Token life"), {})  # the next one: its words, no layout
    clock.at += 0.1
    space.on_frame()
    assert space.popping(clock.at) and space.frames.isActive() and not space.space.running()
    settle(space, clock)
    assert space.bubbles["shop/api"].words == "Token life"


# --- what a team's name says ---------------------------------------------------------------------------------


def words_over(space, name):
    return "".join(run[0] for run in space.team_runs(name, [n for n in space.space.alive() if n.team == name]))


def mates(*states):
    return [G.Member("shop", f"m{i}", i == 0, state, session=f"m{i}", asks="Which?" if state == "asks" else "",
                     activity="needs your OK" if state == "needs" else "") for i, state in enumerate(states)]


@pytest.mark.parametrize(("states", "said"), [
    (("working", "asks", "idle"), "1 asks you · 1 working"),
    (("asks", "asks", "needs", "waiting"), "2 ask you · 1 needs your OK"),
    (("needs", "needs", "waiting"), "2 need your OK · 1 waits for you"),
    (("waiting", "waiting", "idle"), "2 wait for you")])
def test_a_teams_name_counts_them_apart(qapp, states, said):
    space, _clock = made(mates(*states))
    assert words_over(space, "shop").endswith(said)


# --- the team view, the rail, the window ---------------------------------------------------------------------


def test_the_team_view_and_the_rail_say_the_same(qapp):
    view = team_view(WORKS, ASKING, ALLOW, WAITS, RESTS)
    assert [(way, names) for way, _, _, names in teamgraph.calls(view)] == [
        ("asks", ["api"]), ("needs", ["tests"]), ("waiting", ["ui"])]
    assert [teamgraph.counted(["a"] * n, w) for _, w, _ in teamgraph.CALLS for n in (1, 2)] == [
        "1 asks you", "2 ask you", "1 needs you", "2 need you", "1 waits for you", "2 wait for you"]
    assert teamgraph.state_line(ASKING) == ("asks: Auth method", teamgraph.ASK)
    assert teamgraph.state_line(ALLOW) == ("needs your OK", look.RED)
    assert teamgraph.state_line(WAITS)[1] == look.GREEN and teamgraph.state_line(WAITS)[0].startswith("waiting for you")
    assert rail.team_counts(view) == ("5 open · 1 ? · 1 ! · 1 waiting", look.RED)
    assert rail.team_counts(team_view(WORKS, WAITS)) == ("2 open · 1 waiting", look.GREEN)  # counted still, not red
    assert rail.team_counts(team_view(WORKS, RESTS)) == ("2 open", look.MUTED)
    tip = rail.tab_tip(view)
    assert "asks you: api" in tip and "needs you: tests" in tip and "waits for you: ui" in tip


def reds(image, box):
    """Red pixels in a part of a picture."""
    found = 0
    for x in range(box.left(), box.right()):
        for y in range(box.top(), box.bottom()):
            c = image.pixelColor(x, y)
            found += c.red() > 150 and c.green() < 110 and c.blue() < 110
    return found


def test_only_a_permission_is_drawn_red_in_the_team_view(qapp):
    graph = teamgraph.TeamGraph(panel=False)
    graph.set_motion("off")
    graph.resize(900, 600)
    graph.show()
    graph.set(team_view(WORKS, ALLOW, WAITS, RESTS), [], dict.fromkeys(("lead", "tests", "ui", "docs"), "#98c379"))
    image = graph.grab().toImage()
    spots = {name: graph.drawn[name] for name in ("tests", "ui", "docs")}
    seen = {name: reds(image, QRectF(p.x() - 45, p.y() - 45, 90, 135).toRect()) for name, p in spots.items()}
    assert seen["tests"] > 20 and seen["ui"] == seen["docs"] == 0


def test_a_click_on_the_bubble_of_one_not_answered_from_here_opens_the_tab_as_enter_does(monkeypatch):
    done = []
    monkeypatch.setattr(asking, "waiting", dict)
    window = SimpleNamespace(canvas_node_action=lambda *what: done.append(what), snap=None,
                             teams=SimpleNamespace(space=SimpleNamespace(space=SimpleNamespace(alive=list))))
    desktop_main.MainWindow.canvas_answer(window, "shop", "shop-api")
    assert done == [("focus", "shop", "shop-api")]


def test_a_guest_has_a_free_place_by_a_head_and_keeps_it(qapp):
    """Bit's place beside a session (spot_beside): on nobody, on no word, no question, no panel."""
    space, _ = made([*team("shop", "api", "ui", "docs", api="Which colour?"), *team("blog", "text"), lone("login")])
    size = QSize(52, 52)
    for n in [n for n in space.space.alive() if n.key != G.YOU]:
        spot = space.spot_beside(n.session, size)
        assert spot is not None and spot.size() == size
        box = QRectF(space.mapFromGlobal(spot.topLeft()), size)
        assert space.open_sky().contains(box)
        assert not any(box.intersects(b.box) for b in space.bubbles.values())
        assert not any(box.intersects(word) for word in (*space.labels.values(), *space.said_at))
        for o in space.space.alive():
            at = space.to_screen(o.x, o.y)
            x, y = min(max(at.x(), box.left()), box.right()), min(max(at.y(), box.top()), box.bottom())
            assert math.hypot(x - at.x(), y - at.y()) > o.radius * space.cam.s
        other = space.spot_beside(n.session, size, [spot])  # a panel comes there: another place, and that one kept
        assert other is not None and not other.intersects(spot) and space.spot_beside(n.session, size) == other
    n = space.space.nodes["shop/ui"]
    was, head = space.spot_beside("shop-ui", size), space.to_screen(n.x, n.y)
    space.cam.x += 30.0 / space.cam.s  # the view moves on: it goes along on its side, drawn anew or not
    now = space.spot_beside("shop-ui", size)
    assert abs((now.x() - was.x()) - (space.to_screen(n.x, n.y).x() - head.x())) <= 1.0
    assert space.spot_beside("nobody", size) is None
    space.cam.x += 9000.0
    assert space.spot_beside("shop-ui", size) is None  # out of sight
