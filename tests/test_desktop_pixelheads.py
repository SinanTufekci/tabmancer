"""The small scenes at the heads (pixelheads): which message goes with one, that each begins, ends and stands still in
between, and what is drawn when nothing may move."""

import importlib
import os
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication

from tabmancer import teams
from tabmancer.desktop import flowing, look
from tabmancer.desktop import graphspace as G
from tabmancer.desktop import pixelheads as PH
from tabmancer.desktop import spacemessages as SM
from tabmancer.desktop.spacemessages import Spoken, Unread
from tabmancer.desktop.spacetalk import Said, Who, pile_words, waits_words
from tabmancer.desktop.teamgraph import YOU

look.fonts_for_offscreen()
AHEAD = 1e6  # of the space's clock, the wall's


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-tests"])


class Clock:
    at = 100.0

    def __call__(self) -> float:
        return self.at


def people(**state):
    return [G.Member("shop", "lead", True, "waiting", session="s1"),
            *(G.Member("shop", name, state=state.get(name, "working"), session=name) for name in ("api", "ui", "docs")),
            G.Member("blog", "lead", True, "working", session="b1"), G.Member("blog", "post", state="working", session="b2")]


@pytest.fixture
def space(qapp):
    clock = Clock()
    space = G.GraphSpace(clock)
    space.clock = clock
    space.resize(900, 560)
    space.show()
    space.set_members(people(ui="idle", docs="stopped"), {})
    fly(space, 8)
    know(space)
    yield space
    space.close()
    space.deleteLater()


def fly(space, seconds):
    end = space.clock.at + seconds
    while space.clock.at < end:
        space.clock.at += 1 / 60
        space.on_frame()


def know(space, unread=None, lifts=None, rested=None, asked=None, fresh=()):
    """Times: of the space's clock."""
    def wall(times):
        return {key: at + AHEAD for key, at in (times or {}).items()}

    space.scenes.know(PH.Known(unread or {}, wall(lifts), wall(rested), wall(asked), frozenset(fresh)), space.clock.at + AHEAD)


def letter(space, sender="shop/lead", n=0):
    return Unread((sender, str(n), 1.0), sender, 0.4, space.clock.at + AHEAD)


def say(space, a, b, kind="plain", many=1, nth=0):
    space.send(a, b, Spoken(a, b, kind, 0.4, many, nth))
    return space.flows.going[-1].special


def squares(space, act):
    shown = act.show(space.clock.at, space.scenes.stage)
    return len(shown.under) + len(shown.over)


def quiet(space, seconds=30):
    """Till nothing of the scenes moves; False: something does all that time."""
    end = space.clock.at + seconds
    while space.clock.at < end:
        fly(space, 0.2)
        if not space.scenes.busy() and not space.flows.going:
            return True
    return False


def test_what_a_busy_one_has_not_read_stands_beside_it_till_it_reads(space):
    letters = []
    for n in range(3):
        letters.append(letter(space, n=n))
        know(space, unread={"shop/api": letters})
        assert say(space, "shop/lead", "shop/api") == "waits"
        fly(space, 6)
    stack = space.scenes.stacks["shop/api"]
    assert not space.scenes.busy() and len(stack.lying()) == 3
    whole = squares(space, stack)
    know(space)
    fly(space, 1.0)
    assert space.scenes.busy() and 0 < squares(space, stack) < whole
    assert quiet(space) and not space.scenes.stacks


def test_one_read_on_its_way_still_comes_and_is_swallowed(space):
    know(space, unread={"shop/api": [letter(space)]})
    say(space, "shop/lead", "shop/api")
    fly(space, 0.3)
    know(space)
    most = 0
    for _ in range(40):
        fly(space, 0.1)
        most = max(most, *(squares(space, stack) for stack in space.scenes.stacks.values()), 0)
    assert most and quiet(space) and not space.scenes.stacks


def test_more_than_five_are_five_and_a_sign(space):
    for many in (5, 6, 12):
        space.scenes.clear()
        space.scenes.told = False
        know(space, unread={"shop/api": [letter(space, n=n) for n in range(many)]})
        drawn = squares(space, space.scenes.stacks["shop/api"])
        assert drawn == 5 * 12 + (3 if many > 5 else 0)
    assert say(space, "blog/post", "shop/api") != "waits"


def test_what_waited_at_the_first_look_just_stands(space):
    space.scenes.told = False
    know(space, unread={"shop/api": [letter(space)]})
    assert not space.scenes.busy() and squares(space, space.scenes.stacks["shop/api"])


def test_one_long_asleep_is_woken_and_one_just_done_is_not(space):
    know(space, rested={"shop/ui": space.clock.at - 60})
    assert say(space, "shop/lead", "shop/ui") == ""
    fly(space, 8)
    know(space, rested={"shop/ui": space.clock.at - 700})
    assert say(space, "shop/lead", "shop/ui") == "wakes"
    fly(space, 1)
    wake = space.scenes.acts[0]
    n = space.space.nodes["shop/ui"]
    fly(space, wake.sneeze - 0.5 - space.clock.at)
    assert space.pose_of(n, space.clock.at, 14.0).woken < 0.1 and squares(space, wake)
    fly(space, 0.8)
    assert space.pose_of(n, space.clock.at, 14.0).startled > 0.9
    assert quiet(space) and not space.scenes.acts


def test_the_sand_runs_till_the_limit_lifts(space):
    till = space.clock.at + 600
    facts = {"unread": {"shop/docs": [letter(space)]}, "lifts": {"shop/docs": till}}
    know(space, **facts)
    assert say(space, "shop/lead", "shop/docs") == "runs down"
    fly(space, 5)
    know(space, **facts)
    glass = space.scenes.glasses["shop/docs"]
    assert not space.scenes.stacks  # they are in the glass
    down = [sum(glass.turn(k) <= at for k in range(len(PH.BULB))) for at in (till - 599, till - 300, till)]
    assert down[0] <= 1 and 8 <= down[1] <= 11 and down[2] == len(PH.BULB)
    assert quiet(space, 5) and glass.next(space.clock.at) - space.clock.at < 40  # between two grains nothing moves
    assert space.later.isActive()
    know(space, unread=facts["unread"])
    assert quiet(space, 10) and not space.scenes.glasses


def test_a_limit_that_should_have_lifted_already_has_no_glass(space):
    know(space, unread={"shop/docs": [letter(space)]}, lifts={"shop/docs": space.clock.at - 5})
    fly(space, 3)
    assert not space.scenes.glasses and space.scenes.stacks


def test_a_question_sends_a_snail_and_its_answer_takes_it_along(space):
    pair, at = ("shop/lead", "shop/api"), space.clock.at
    know(space, asked={pair: at})
    assert not space.scenes.snails  # not yet
    fly(space, 61)
    know(space, asked={pair: at})
    snail = space.scenes.snails[pair]
    fly(space, 3)
    assert not space.scenes.busy() and space.later.isActive() and squares(space, snail)
    know(space)
    assert say(space, "shop/api", "shop/lead", "answer") == "fetches"
    fly(space, 1)
    know(space)
    assert snail.answer is not None and quiet(space, 15) and not space.scenes.snails


ASKED = ("shop/lead", "shop/api")


def rest_on(space, x, y):
    """The mouse there, for as long as a note takes to come."""
    at = QPointF(x, y)
    QApplication.sendEvent(space, QMouseEvent(QEvent.Type.MouseMove, at, space.mapToGlobal(at), Qt.MouseButton.NoButton, Qt.MouseButton.NoButton,
                                              Qt.KeyboardModifier.NoModifier))
    if space.noting.isActive():
        space.noting.stop()
        space.show_note()


@pytest.fixture
def snail(space):
    """A question three minutes old, and what those two said since: where its snail is."""
    at, wall = space.clock.at - 180, datetime(2026, 3, 4, 12, 0)
    space.scenes.clear()
    space.talk_of = lambda pairs: [
        Said("shop/lead", "shop/api", teams.Message(wall + timedelta(seconds=60), "lead", "api", "And have a look at the docs.")),
        Said("shop/lead", "shop/api", teams.Message(wall, "lead", "api", "Does the webhook need a key?", delivered=False))] \
        if {frozenset(p) for p in pairs} == {frozenset(ASKED)} else []
    space.clock_was, space.clock = space.clock, type("Both", (), {"at": space.clock.at, "__call__": lambda self: wall.timestamp() + 180})()
    space.now = lambda: space.clock.at
    space.scenes.know(PH.Known(asked={ASKED: wall.timestamp()}), wall.timestamp() + 180)
    assert space.clock.at - at == 180
    fly(space, 3)
    return space.scenes.snail_box(ASKED)


def test_the_mouse_on_a_snail_is_told_who_waits_for_whom_and_since_when(space, snail):
    rest_on(space, snail.center().x(), snail.center().y())
    assert space.note.isVisible() and " ".join(space.note.waits) == "lead asked api 3m ago, no answer yet"  # two lines where the letters are wider
    assert space.note.lines == ["Does the webhook need a key?"]  # the question, not what was said after it
    assert space.note.foot == "6 words · not read yet" and not space.toolTip()  # one thing at a time
    assert not snail.adjusted(2, 2, -2, -2).intersects(space.note.geometry().toRectF()) and not space.note.grab().isNull()
    asked = []
    space.talk_picked.connect(asked.append)
    at = snail.center()
    for kind in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease):
        QApplication.sendEvent(space, QMouseEvent(kind, at, space.mapToGlobal(at), Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton,
                                                  Qt.KeyboardModifier.NoModifier))
    assert [set(pairs[0]) for pairs in asked] == [set(ASKED)]  # a click opens their talk, as on a link


def test_the_words_go_when_the_snail_goes_on_or_its_answer_is_there(space, snail):
    rest_on(space, snail.right() - 3, snail.center().y())  # at its tail: it goes to the left
    assert space.note.isVisible()
    fly(space, PH.STEP + 2)  # the mouse stands still
    assert space.scenes.snail_box(ASKED) != snail and space.note.isHidden() and space.on_snail is None
    now = space.scenes.snail_box(ASKED)
    rest_on(space, now.center().x(), now.center().y())
    assert space.note.isVisible()
    space.scenes.know(PH.Known(), space.clock.at + space.scenes.ahead)
    assert space.note.isHidden() and space.scenes.snail_at(now.center().x(), now.center().y()) is None


def test_a_head_the_snail_is_at_keeps_the_mouse(space, snail):
    n = space.space.nodes["shop/api"]
    at = space.to_screen(n.x, n.y)
    space.scenes.snail_at = lambda x, y: ASKED
    rest_on(space, at.x(), at.y())
    assert space.hovered == "shop/api" and space.on_snail is None


def test_where_nothing_moves_there_is_no_snail_to_ask(space, snail):
    space.set_motion("calm")
    space.scenes.know(PH.Known(asked={ASKED: 1.0}), 200.0)
    rest_on(space, snail.center().x(), snail.center().y())
    assert not space.scenes.snails and space.on_snail is None


@pytest.fixture
def pile(space, snail):
    """What docs has not read, in the snail's world: told(how many, limit in seconds) is where it lies."""
    def told(many, limit=None, sender="shop/lead", seconds=8):
        wall = space.clock()
        unread = [Unread(("lead", f"Message number {n} is this one.", wall - 240 + n), sender, 0.4, wall - 240 + n) for n in range(many)]
        space.scenes.know(PH.Known(unread={"shop/docs": unread} if many else {}, lifts={"shop/docs": wall + limit} if limit else {}), wall)
        if seconds:
            fly(space, seconds)
        return space.scenes.pile_box("shop/docs")
    return told


def test_the_mouse_on_blocks_not_read_is_told_how_many_and_since_when(space, pile):
    at = pile(3).center()
    rest_on(space, at.x(), at.y())
    assert space.note.isVisible() and " ".join(space.note.waits) == "docs has not read 3 messages, the first 4m ago"
    assert space.note.lines == ["Message number 0 is this one."] and space.note.foot == "6 words · the first of 3"
    assert not space.scenes.pile_box("shop/docs").adjusted(2, 2, -2, -2).intersects(space.note.geometry().toRectF())
    pile(4, seconds=0)  # one more, the mouse stands still
    assert space.note.isVisible() and "4 messages" in " ".join(space.note.waits)
    asked = []
    space.talk_picked.connect(asked.append)
    for kind in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease):
        QApplication.sendEvent(space, QMouseEvent(kind, at, space.mapToGlobal(at), Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton,
                                                  Qt.KeyboardModifier.NoModifier))
    assert [set(pairs[0]) for pairs in asked] == [{"shop/lead", "shop/docs"}]
    rest_on(space, 3, 3)
    rest_on(space, at.x(), at.y())
    assert space.note.isVisible()
    pile(0, seconds=1)
    assert space.note.isHidden() and space.on_pile is None


def test_the_mouse_on_an_hourglass_is_told_when_the_limit_lifts(space, pile):
    at = pile(2, limit=3600).center()
    assert space.scenes.glasses and not space.scenes.stacks
    rest_on(space, at.x(), at.y())
    till = datetime.fromtimestamp(space.scenes.known.lifts["shop/docs"])
    assert " ".join(space.note.waits) == f"docs is at its limit till {till:%H:%M}, 2 messages wait"
    fly(space, 1)
    assert space.note.isVisible()  # its sand runs on under it
    pile(2, seconds=0)  # it lifted
    assert space.note.isHidden() or "limit" not in " ".join(space.note.waits)


def test_blocks_of_one_who_has_no_head_here_have_their_line_too(space, pile):
    at = pile(1, sender="").center()
    rest_on(space, at.x(), at.y())
    assert " ".join(space.note.waits) == "docs has not read a message sent 4m ago" and space.note.foot == "6 words · not read yet"
    assert not space.on_link  # there is no talk to open
    rest_on(space, 3, 3)
    assert space.note.isHidden() and space.on_pile is None


def test_the_notes_for_you_keep_their_own_words(space):
    know(space, unread={YOU: [letter(space)]})
    fly(space, 8)
    box = space.scenes.yours()
    assert box is not None and space.scenes.pile_box(YOU) is None
    assert space.scenes.pile_at(box.center().x(), box.center().y()) is None


def test_the_words_of_blocks_and_glass():
    now = datetime(2026, 3, 4, 12, 0)
    ends, at = (Who("lead", "#fff"), Who("api", "#fff")), now - timedelta(hours=2)
    assert pile_words(ends, at, now, 1) == "api has not read what lead wrote 2h ago"
    assert pile_words(ends, at, now, 1, now + timedelta(hours=4)) == "api is at its limit till 16:00, 1 message waits"
    assert pile_words(ends, at, now, 2, now + timedelta(days=2)) == "api is at its limit till Fri 12:00, 2 messages wait"


@pytest.mark.parametrize(("seconds", "said"), [(5, "1m"), (200, "3m"), (7300, "2h")])
def test_the_words_of_a_snail(seconds, said):
    now = datetime(2026, 3, 4, 12, 0)
    ends = Who("tests", "#fff"), Who("lead", "#fff", "docs")
    assert waits_words(ends, now - timedelta(seconds=seconds), now) == f"tests asked lead (docs) {said} ago, no answer yet"


def test_a_snail_never_rests_on_the_words_under_a_head(space):
    assert PH.NAMED == G.NO_NAMES
    keys = [n.key for n in space.space.nodes.values() if n.key != YOU]
    seen = 0
    for zoom in (0.5, 1.0, 1.6):
        space.cam.s = zoom
        for a in keys:
            for b in keys:
                crawl = PH.Crawl(a, b, space.clock.at)
                if a == b or (snail := crawl.at(space.scenes.stage)) is None:
                    continue
                seen += 1
                words = [space.scenes.stage.words(key) for key in (a, b)]
                for at in (0.6, 1e5):  # where it sets out, and where it waits
                    body = [q for q in snail.squares(space.clock.at + at) if q.ink != snail.dots]
                    assert body and not [q for q in body for l, t, r, low in words if l < q.x < r and t < q.y < low]
    assert seen > 20


def test_a_snail_keeps_off_the_heads_it_passes(space):
    """It stood half behind one that had nothing to do with its question."""
    lead, api, ui = (space.space.nodes[f"shop/{name}"] for name in ("lead", "api", "ui"))
    space.cam.s = 1.0
    lead.x, lead.y, api.x, api.y, ui.x, ui.y = -220.0, 0.0, 220.0, 0.0, 10.0, -14.0
    space.clear_ways()
    space.way_of = lambda a, b: [(space.space.nodes[key].x, space.space.nodes[key].y) for key in (a, b)]  # straight, right by it
    crawl = PH.Crawl("shop/lead", "shop/api", space.clock.at)
    snail, spot = crawl.at(space.scenes.stage), space.scenes.stage.spot("shop/ui")
    for step in range(snail.STEPS + 1):
        left, top, right, bottom = snail.box(space.clock.at + snail.WAKES + (step + 0.9) * PH.STEP)
        assert not (left < spot.x + spot.r and spot.x - spot.r < right and top < spot.y + spot.r and spot.y - spot.r < bottom), step
    assert snail.stops == sorted(snail.stops) and snail.stops[-1] > snail.stops[0] + 100  # it goes on all the same
    was = snail.stops
    ui.y = -200.0  # out of its way: it needs no room any more
    assert crawl.at(space.scenes.stage).stops != was


def test_a_snail_is_as_small_as_the_rest_on_a_small_map(space):
    """It alone kept its size there, and covered whole teams in a small panel."""
    tall = {}
    for zoom in (1.0, 0.5):
        space.cam.s = zoom
        snail = PH.Crawl("shop/lead", "blog/lead", space.clock.at).at(space.scenes.stage)
        ys = [q.y for q in snail.squares(space.clock.at + 5) if q.ink != snail.dots]
        tall[zoom] = max(ys) - min(ys)
        _left, top, _right, bottom = snail.box(space.clock.at + 5)
        assert bottom - top == pytest.approx(27.0 * space.flows.size())  # where the mouse finds it
    assert tall[0.5] < 0.75 * tall[1.0]


@pytest.mark.parametrize("kind", ["done", "report", "trouble", "handover"])
def test_what_has_a_way_of_its_own_keeps_it_to_one_at_rest(space, kind):
    know(space, rested={"shop/ui": space.clock.at - 700})
    now = space.clock.at
    assert space.scenes.pick("shop/lead", "shop/ui", Spoken("shop/lead", "shop/ui", kind), now) is None
    for other in ("plain", "question", "answer"):
        assert space.scenes.pick("shop/lead", "shop/ui", Spoken("shop/lead", "shop/ui", other), now)[0] == "wakes"


def test_a_forgotten_question_has_none_and_five_are_the_most(space):
    keys = [n.key for n in space.space.nodes.values() if n.key != YOU]
    know(space, asked={(keys[0], keys[1]): space.clock.at - 4000})
    assert not space.scenes.snails
    know(space, asked={(a, b): space.clock.at - 100 for a in keys for b in keys if a != b})
    assert len(space.scenes.snails) == PH.SNAILS


def test_newer_questions_take_the_place_of_the_oldest_snail(space):
    keys, at = [n.key for n in space.space.nodes.values() if n.key != YOU], space.clock.at
    pairs = [(a, b) for a in keys for b in keys if a != b][:PH.SNAILS + 1]
    know(space, asked={pair: at - 200 + k for k, pair in enumerate(pairs[:-1])})
    assert set(space.scenes.snails) == set(pairs[:-1])
    know(space, asked={pair: at - 200 + k for k, pair in enumerate(pairs)})
    assert set(space.scenes.snails) == set(pairs[1:])


def test_between_teams_a_bridge_and_to_all_cells_or_flowers(space):
    assert say(space, "shop/lead", "blog/lead") == "bridge"
    fly(space, 1)
    assert [type(act) for act in space.scenes.acts] == [PH.Bridge]
    assert quiet(space)
    everyone = ["shop/api", "shop/ui", "shop/docs"]
    assert [say(space, "shop/lead", b, "all", 3, i) for i, b in enumerate(everyone)] == ["cells"] * 3
    fly(space, 1)
    cells, = space.scenes.acts
    assert len(cells.ways) == 3 and squares(space, cells)
    assert quiet(space)
    know(space, fresh=["shop"])
    assert [say(space, "shop/lead", b, "all", 3, i) for i, b in enumerate(everyone)] == ["seeds"] * 3
    fly(space, 1)
    assert [type(act) for act in space.scenes.acts] == [PH.Flower] * 3
    assert quiet(space) and not space.scenes.acts


def test_yours_goes_with_none(space):
    know(space, rested={"shop/ui": space.clock.at - 7000})
    assert space.scenes.pick(YOU, "shop/ui", Spoken(YOU, "shop/ui", "own", 0.4), space.clock.at) is None


def test_with_motion_reduced_only_the_stack_and_it_stands(space):
    space.set_motion("calm")
    facts = {"lifts": {"shop/docs": space.clock.at + 600}, "asked": {("shop/lead", "shop/api"): space.clock.at - 100},
             "rested": {"shop/ui": space.clock.at - 7000}}
    know(space, unread={"shop/api": [letter(space)], "shop/docs": [letter(space)]}, **facts)
    assert set(space.scenes.stacks) == {"shop/api", "shop/docs"} and [*space.scenes.every()] == [*space.scenes.stacks.values()]
    assert say(space, "shop/lead", "shop/ui") == "" and not space.scenes.busy()
    one = space.scenes.kept[space.scenes.stacks["shop/api"]][1]
    assert one.under
    know(space, unread={"shop/api": [letter(space), letter(space, n=1)]}, **facts)
    assert len(space.scenes.kept[space.scenes.stacks["shop/api"]][1].under) == 2 * len(one.under)
    know(space)
    assert not space.scenes.stacks and not space.scenes.busy()


def test_turned_off_the_letters_are_back(space, monkeypatch):
    drawn = []
    monkeypatch.setattr("tabmancer.desktop.spaceflights._draw_letter", lambda *a, **k: drawn.append(1))
    space.set_mail({"shop/api": 1})
    know(space, unread={"shop/api": [letter(space)]})
    space.grab()
    assert not drawn and space.scenes.stacks
    monkeypatch.setattr(PH, "specials_on", lambda: False)
    monkeypatch.setattr(flowing, "specials_on", lambda: False)
    know(space, unread={"shop/api": [letter(space)]})
    space.grab()
    assert drawn and not space.scenes.stacks and say(space, "shop/lead", "blog/lead") == ""


def test_what_stands_is_inside_what_is_drawn_anew(space):
    know(space, unread={"shop/api": [letter(space)]}, rested={"shop/ui": space.clock.at - 7000})
    say(space, "shop/lead", "shop/api")
    say(space, "shop/lead", "shop/ui")
    for _ in range(80):
        fly(space, 0.1)
        rects = space.scenes.rects()
        for act in space.scenes.every():
            if act.moves(space.clock.at):
                shown = space.scenes.shown(act, space.clock.at)
                for q in (*shown.under, *shown.over):
                    assert any(r.left() <= q.x - q.side / 2 and q.x + q.side / 2 <= r.right() + 1 and r.top() <= q.y - q.side / 2
                               and q.y + q.side / 2 <= r.bottom() + 1 for r in rects)


def test_what_a_reading_tells_of_questions_and_new_teams():
    now = datetime(2026, 1, 5, 10, 0)
    seen = SM.Messages()
    seen.talks.last = {("a/x", "a/y"): (5.0, "question"), ("a/y", "a/x"): (6.0, "plain"), (YOU, "a/x"): (7.0, "question")}
    assert SM.open_questions(seen) == {("a/x", "a/y"): 5.0}

    def team(age, *said):
        return SimpleNamespace(team=SimpleNamespace(created=(now - timedelta(seconds=age)).isoformat()), said=list(said))

    word = teams.Message(now, "lead", "*", "hi all")
    snap = SimpleNamespace(team_states={"new": team(60, word), "said": team(60, word, word), "old": team(5000), "bad": SimpleNamespace(team=None)})
    assert SM.fresh_teams(snap, now.timestamp()) == {"new"}


def in_the_way(space, monkeypatch, boxes):
    """Team names there, on the screen."""
    monkeypatch.setattr(space, "labels", {("t", str(k)): box for k, box in enumerate(boxes)})
    space.scenes.sides(space.clock.at)


def beside(space, act, *where):
    left, top, right, bottom = act.covers(space.scenes.stage.spot(act.key), PH.Place(*where), space.scenes.stage)
    return QRectF(left, top, right - left, bottom - top)


def test_blocks_go_where_no_name_is_and_come_back(space, monkeypatch):
    know(space, unread={"shop/api": [letter(space, n=n) for n in range(3)]})
    fly(space, 20)
    stack = space.scenes.stacks["shop/api"]
    in_the_way(space, monkeypatch, [])
    assert stack.where == PH.BESIDE
    size = beside(space, stack).size()
    left, right = beside(space, stack), beside(space, stack, PH.RIGHT)
    in_the_way(space, monkeypatch, [left])
    assert stack.where == (PH.RIGHT, 0, 0) and beside(space, stack, *stack.where).size() == size
    shown = stack.show(space.clock.at, space.scenes.stage)
    assert min(q.x for q in shown.under) > space.scenes.stage.spot("shop/api").x  # drawn there, and it looks there
    box = space.scenes.shown(stack, space.clock.at).box()
    assert QRectF(box).intersects(right) and not QRectF(box).intersects(left)
    in_the_way(space, monkeypatch, [left, right])
    there = beside(space, stack, *stack.where)
    assert stack.where not in (PH.BESIDE, (PH.RIGHT, 0, 0)) and there.size() == size
    hidden = [there.intersected(name) for name in (left, right)]
    assert sum(h.width() * h.height() for h in hidden) < 0.5 * size.width() * size.height()
    in_the_way(space, monkeypatch, [])
    assert stack.where == PH.BESIDE


def test_blocks_that_moved_over_are_heard_and_joined_there(space, monkeypatch):
    know(space, unread={"shop/api": [letter(space)]})
    fly(space, 20)
    stack = space.scenes.stacks["shop/api"]
    in_the_way(space, monkeypatch, [beside(space, stack)])
    box = space.scenes.pile_box("shop/api")
    assert space.scenes.pile_at(box.center().x(), box.center().y()) == "shop/api" and box.left() > space.scenes.stage.spot("shop/api").x
    know(space, unread={"shop/api": [letter(space), letter(space, n=1)]})
    assert say(space, "shop/lead", "shop/api") == "waits"
    assert PH._door(1, stack.where) in PH.ARRIVALS and stack.where.side == PH.RIGHT
    fly(space, 20)
    assert len(stack.lying()) == 2 and squares(space, stack) == 2 * len(PH._block(0.4)) * len(PH._block(0.4)[0])


def test_an_hourglass_goes_to_the_other_side(space, monkeypatch):
    know(space, unread={"shop/docs": [letter(space)]}, lifts={"shop/docs": space.clock.at + 4000})
    fly(space, 8)
    glass = space.scenes.glasses["shop/docs"]
    in_the_way(space, monkeypatch, [beside(space, glass)])
    assert glass.where == (PH.RIGHT, 0, 0)
    assert min(q.x for q in glass.show(space.clock.at, space.scenes.stage).under) > space.scenes.stage.spot("shop/docs").x


def test_blocks_over_a_head_take_a_place_of_the_new_zoom(space, monkeypatch):
    know(space, unread={"shop/api": [letter(space, n=n) for n in range(2)]})
    fly(space, 20)
    stack = space.scenes.stacks["shop/api"]
    stack.where = PH.Place(PH.LEFT, -9, -200)
    in_the_way(space, monkeypatch, [])
    assert stack.where == PH.BESIDE


def test_moving_the_map_moves_no_blocks_over(space, monkeypatch):
    know(space, unread={key: [letter(space, n=n) for n in range(4)] for key in ("shop/api", "shop/lead", "blog/post")})
    fly(space, 20)
    space.scenes.sides(space.clock.at)
    was = {key: stack.where for key, stack in space.scenes.stacks.items()}
    for _ in range(20):
        space.cam.x += 0.7
        space.scenes.sides(space.clock.at)
        assert {key: stack.where for key, stack in space.scenes.stacks.items()} == was
