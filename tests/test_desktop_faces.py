"""The sessions' faces: the CLI by their shape, the state by their eyes and ring, the same in the Space, on the Teams
cards and in a team's picture; still without motion; nothing drawn round a team, no light round anyone. Skipped without
the desktop extra."""

import importlib
import itertools
import math
import os
from dataclasses import replace
from functools import partial
from types import SimpleNamespace

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from tabmancer import facemarks
from tabmancer import viewmodel as VM
from tabmancer.desktop import faces, jobgear, look, poses, spacecanvas, teamgraph
from tabmancer.desktop import graphspace as G
from tabmancer.sessions import Exit

look.fonts_for_offscreen()
STATES = ("working", "aside", "needs", "asks", "waiting", "stopped", "idle")
CLIS = ("claude", "agy", "codex")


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


def mates(*states, name="shop", **more):
    """A team: its lead at rest, then one for each state, named by it."""
    return [G.Member(name, "lead", True, session=f"{name}-lead"),
            *(G.Member(name, f"{state}{i}", state=state, session=f"{name}-{i}", **more) for i, state in enumerate(states))]


def lone(name, state="idle", **more):
    return G.Member("", name, session=name, project=name, state=state, **more)


def settle(space, clock):
    for _ in range(4000):
        clock.at += 0.016
        space.on_frame()
        if not space.frames.isActive():
            break
    clock.at += 3
    space.on_frame()
    space.grab()


def made(members, size=(1200, 800), canvas=True, mode="full", links=None):
    clock = Clock()
    space = G.GraphSpace(now=clock)
    space.set_canvas_mode(canvas)
    space.set_hud_margins(0.0, 0.0)
    space.set_motion(mode)
    space.resize(*size)
    space.show()
    space.set_members(members, links or {})
    space.fit()
    settle(space, clock)
    return space, clock


def painted(draw, side=80):
    """What draw(painter) leaves on a black square."""
    image = QImage(side, side, QImage.Format.Format_ARGB32)
    image.fill(QColor("black"))
    p = QPainter(image)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    draw(p)
    p.end()
    return image


def raw(image):
    return bytes(image.constBits())  # (the image is held by its caller while they are read)


def look_of(state, seen=99.0, now=None, key="", gaze=None, r=30.0):
    return raw(painted(lambda p: faces.eyes(p, QPointF(40, 40), r, state, key=key, now=now, seen=seen, gaze=gaze)))


# --- a face --------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("seen", [40.0, faces.PLAIN - 0.5])
def test_every_state_has_eyes_of_its_own_near_and_far(qapp, seen):
    looks = {state: look_of(state, seen) for state in STATES}
    assert len(set(looks.values())) == len(STATES)


def test_every_state_but_rest_has_a_ring_in_its_colour(qapp):
    rings = {}
    for state in STATES:
        image = painted(lambda p, state=state: faces.ring(p, QPointF(40, 40), 30.0, state, size=2.0))
        rings[state] = max((image.pixelColor(x, y) for x in range(80) for y in range(80)), key=QColor.value)
    assert rings["idle"] == QColor("black") and len({c.name() for c in rings.values()}) == len(STATES)
    for state, colour in rings.items():
        if state != "idle":
            want = QColor(faces.STATES[state])
            assert max(range(3), key=lambda i: colour.getRgb()[i]) == max(range(3), key=lambda i: want.getRgb()[i]), state


def test_only_a_lead_has_a_captains_hat_and_a_member_what_it_does(qapp):
    def over(**how):
        image = painted(lambda p: faces.head(p, QPointF(40, 50), 20.0, "claude", "#4db6a8", "working", **how))
        return sum(image.pixelColor(x, y) != QColor("black") for x in range(80) for y in range(28))

    assert over(lead=True) > 100 and not over() and over(own=facemarks.Own(top="helmet")) > 100
    assert over(lead=True, seen=6.0) > 100  # far out too: that is how it is told from the others
    assert faces.wearing("shop/lead", True) == "captain" and faces.wearing("", False) == ""


def test_far_out_the_eyes_stay_as_long_as_they_can_be_seen(qapp):
    blank = raw(painted(lambda p: None))
    assert look_of("working", faces.TINY + 0.1) != blank and look_of("working", faces.TINY - 0.1) == blank


def test_no_two_blink_or_look_about_in_step(qapp):
    keys = [f"shop/{name}" for name in ("api", "ui", "tests", "docs", "pay", "lead")]
    times = [i / 50 for i in range(int(poses.BLINK * 50))]
    shut = [frozenset(t for t in times if faces.openness(key, t) < 0.5) for key in keys]
    assert all(shut) and len(set(shut)) == len(keys)  # each blinks, each at a time of its own
    ways = {tuple(poses.looking(key, t) for t in range(0, 20, 2)) for key in keys}
    assert len(ways) == len(keys)
    assert all(abs(d) <= 1.0 for key in keys for t in range(60) for d in poses.looking(key, t / 3))


def test_a_message_coming_turns_every_eye_also_a_sleeping_ones(qapp):
    left, right = look_of("idle", gaze=(-1.0, 0.0, 0.0)), look_of("idle", gaze=(1.0, 0.0, 0.0))
    glad = look_of("idle", gaze=(1.0, 0.0, 1.0))
    assert len({look_of("idle"), left, right, glad}) == 4
    image = painted(lambda p: faces.eyes(p, QPointF(40, 40), 30.0, "idle", gaze=(1.0, 0.0, 1.0)))
    assert sum(image.pixelColor(x, y).lightness() > 180 for x in range(80) for y in range(80)) > 40  # two arches, not lines


# --- the same everywhere -------------------------------------------------------------------------------------


def member(name, cli="claude", lead=False, **said):
    said = {"state": "idle", "label": "idle", "tone": "open"} | said
    return VM.MemberView(name, lead, "", f"id-{name}", said.pop("state"), said.pop("label"), said.pop("tone"), cli=cli, **said)


CREW = [member("lead", lead=True, state="working", label="● working", tone="working"),
        member("api", "claude", state="question", label="asks: Auth method", tone="your-turn", needs_you=True, asks="Auth method"),
        member("tests", "codex", state="permission", label="● needs your OK", tone="your-turn-now", needs_you=True),
        member("ui", "agy", state="your-turn", label="your turn", tone="your-turn"),
        member("docs"),
        member("build", "codex", state="shell", label="bg: pytest", tone="aside"),
        member("schema", "agy", state="limit", label="◐ at its limit", tone="to-continue")]


def test_a_member_has_the_same_face_in_the_space_on_the_cards_and_in_the_teams_picture(qapp, monkeypatch):
    drawn, whose, keys = [], [], {}
    head, ring, badge = faces.head, faces.ring, faces.badge
    monkeypatch.setattr(faces, "head", lambda p, at, r, cli, tint, state, *a, lead=False, **k: (
        drawn.append((cli, tint, state, lead)), whose.append(k.get("key", "")), head(p, at, r, cli, tint, state, *a, lead=lead, **k))[2])
    signs = []
    monkeypatch.setattr(faces, "ring", lambda p, at, reach, state, *a, **k: (
        signs.append(("ring", state)), ring(p, at, reach, state, *a, **k))[1])
    monkeypatch.setattr(faces, "badge", lambda p, at, r, state, mark="", *a, **k: (
        signs.append(("badge", state, mark)), badge(p, at, r, state, mark, *a, **k))[1])
    team = VM.TeamView("shop", "shop", "", 7, 0, list(CREW), [], [], lead="lead")
    at_limit = SimpleNamespace(exit=Exit.RUNNING, aside=None, last_action="", asks="", context=None)
    snap = SimpleNamespace(view=SimpleNamespace(teams=[team], sessions=[]), sessions={"id-schema": at_limit}, teams=[])
    told, _links = G.members_of(snap)
    seen = {}
    for where, canvas in (("space", True), ("cards", False)):
        space, _clock = made(told, canvas=canvas, mode="off")
        tint = space.tint("shop")
        drawn.clear()
        whose.clear()
        signs.clear()
        space.cache = None
        space.grab()
        if not canvas:  # the key to the shapes at its foot is of faces too
            assert drawn[-3:] == [(cli, look.MUTED, "working", False) for cli in reversed(G.CLIS)]
            del drawn[-3:]
        seen[where], keys[where] = (sorted(drawn), set(signs)), set(whose) - {""}
    picture = teamgraph.TeamGraph(now=Clock(), panel=True)
    picture.set(team, [], {m.name: tint for m in CREW})
    picture.resize(600, picture.heightForWidth(600))
    picture.set_motion("off")
    picture.show()
    drawn.clear()
    whose.clear()
    signs.clear()
    picture.grab()
    seen["picture"] = sorted(drawn), set(signs)
    assert seen["space"] == seen["cards"] == seen["picture"]
    assert keys["space"] == keys["cards"] == set(whose) == {f"shop/{m.name}" for m in CREW}  # and so the same marks
    assert {(cli, state) for cli, _, state, _ in drawn} == {
        ("claude", "working"), ("claude", "asks"), ("codex", "needs"), ("agy", "waiting"), ("claude", "idle"),
        ("codex", "aside"), ("agy", "stopped")}
    assert [state for _, _, state, lead in drawn if lead] == ["working"] and ("badge", "stopped", "◐") in signs


def test_the_key_to_the_shapes_is_of_the_same_faces(qapp, monkeypatch):
    drawn = []
    monkeypatch.setattr(faces, "head", lambda p, at, r, cli, *a, **k: drawn.append((cli, at.x(), r)))
    monkeypatch.setattr(faces, "closed", lambda p, at, r, cli, *a, **k: drawn.append(("closed", at.x(), r)))
    key = spacecanvas.CliLegend()
    key.grab()
    assert [cli for cli, _, _ in drawn] == ["claude", "closed", "claude", "agy", "codex"]
    assert all(x - r >= 0 and x + r <= key.width() for _, x, r in drawn)
    drawn.clear()
    key.set_show_clis(False)
    key.grab()
    assert [cli for cli, _, _ in drawn] == ["claude", "closed"]
    key.deleteLater()


# --- motion --------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("mode", ["calm", "off"])
def test_without_motion_the_eyes_are_still_and_still_the_states(qapp, mode):
    space, clock = made(mates(*STATES), mode=mode)
    before = space.grab().toImage()
    clock.at += 1.37
    assert space.grab().toImage() == before and not space.breathing()
    assert not space.frames.isActive() and not space.breaths.isActive()
    drawn = []
    space.cache = None
    real, faces.head = faces.head, lambda p, at, r, cli, tint, state, *a, q=None, **k: drawn.append((state, q.tall, q.tilt)) or True
    try:
        space.grab()
    finally:
        faces.head = real
    stands = {state: poses.still(state, 15.0 * space.cam.s) for state in STATES}
    assert sorted(state for state, *_ in drawn) == sorted(["idle", *STATES])
    assert all(tall == stands[state].tall for state, tall, _ in drawn)


@pytest.mark.parametrize("mode", ["calm", "off"])
def test_the_teams_picture_is_still_without_motion_too(qapp, mode):
    clock = Clock()
    picture = teamgraph.TeamGraph(now=clock, panel=True)
    picture.set(VM.TeamView("shop", "shop", "", 7, 0, list(CREW), [], [], lead="lead"), [], {m.name: "#4db6a8" for m in CREW})
    picture.resize(600, picture.heightForWidth(600))
    picture.set_motion("full")
    picture.show()
    clock.at += 5
    first = picture.grab().toImage()
    clock.at += 0.7
    assert picture.grab().toImage() != first and picture.breathing()
    picture.set_motion(mode)
    first = picture.grab().toImage()
    clock.at += 0.7
    assert picture.grab().toImage() == first and not picture.breathing()


def test_a_beat_draws_only_the_heads_and_keeps_the_still_picture(qapp, monkeypatch):
    monkeypatch.setattr(poses, "beats", lambda *_: 1)
    space, clock = made([*mates(*STATES), lone("gone", live=False)])
    space.show()
    kept, asked = space.cache, []
    space.update = lambda *rect: asked.append(rect)
    clock.at += 0.066
    space.on_breath()
    del space.update
    assert asked and all(asked)  # never the whole
    for n in space.space.alive():
        spot = space.to_screen(n.x, n.y).toPoint()
        assert any(rect[0].contains(spot) for rect in asked) == (n.live and n.key != G.YOU), n.key
    before = space.grab().toImage()
    clock.at += 0.7
    after = space.grab().toImage()
    assert space.cache is kept and before != after
    for n in space.space.alive():
        box = space.aura_rect(n)
        if n.state != "stopped":  # that one only tries now and then
            assert (before.copy(box) == after.copy(box)) == (not n.live or n.key == G.YOU), n.key


def test_what_a_beat_draws_is_the_picture_drawn_whole(qapp):
    space, clock = made(mates(*STATES))
    for full in (True, False):
        space.full = full
        clock.at = 500.0
        shot = space.grab().toImage()
        if full:
            whole = shot
    spots = [(space.to_screen(n.x, n.y), n.radius * space.cam.s) for n in space.space.alive()]
    for spot, r in spots:
        for k in range(24):
            x = round(spot.x() + math.cos(k) * r * (k % 5) / 4)
            y = round(spot.y() + math.sin(k) * r * (k % 5) / 4)
            a, b = whole.pixelColor(x, y).getRgb(), shot.pixelColor(x, y).getRgb()
            assert max(abs(i - j) for i, j in zip(a, b, strict=True)) <= 40


def test_a_resting_head_opens_its_eyes_for_a_message_in_full_motion_only(qapp, monkeypatch):
    space, _clock = made(mates("idle"))
    asleep = space.grab().toImage()
    monkeypatch.setattr(space, "gaze_of", lambda key, now: (1.0, 0.0, 0.0) if key == "shop/idle0" else None)
    assert space.grab().toImage() != asleep
    space.set_motion("calm")
    calm = space.grab().toImage()
    monkeypatch.undo()
    monkeypatch.setattr(G, "motion", lambda: "calm")
    assert space.grab().toImage() == calm


def test_a_space_where_nobody_does_anything_is_still_again_soon_after_the_last_one_stops(qapp):
    space, clock = made(mates("idle", "waiting", "stopped"))
    assert not space.awake and not space.breaths.isActive() and not space.frames.isActive()
    space.set_state("shop/idle0", "working")
    clock.at += 0.1
    space.on_breath()
    assert space.awake and space.breaths.isActive()
    space.set_state("shop/idle0", "waiting")
    for _ in range(60):
        clock.at += 0.05
        space.on_frame() if space.frames.isActive() else space.on_breath()
    assert not space.awake and not space.breaths.isActive() and not space.frames.isActive()
    first = space.grab().toImage()
    clock.at += 0.7
    assert space.grab().toImage() == first


def test_a_change_of_state_goes_over_from_the_old_face_and_a_closing_session_shuts_its_eyes(qapp):
    told = mates("working", "idle")
    space, clock = made(told)
    n = space.space.nodes["shop/working0"]
    assert n.turned == -math.inf  # nothing changed yet: nobody jumps as the window opens
    told[1] = G.Member("shop", "working0", state="waiting", session="shop-0")
    space.set_members(told, {})
    assert (n.before, n.turned) == ("working", clock.at) and space.frames.isActive()
    clock.at += 5
    told[1] = G.Member("shop", "working0", state="idle", session="shop-0", live=False)
    space.set_members(told, {})
    space.on_breath()
    assert (n.before, n.face) == ("waiting", "closed") and space.shutting == {n.key}
    clock.at += poses.TURN + 0.1
    space.on_breath()
    assert not space.shutting


def test_the_sender_leans_out_and_the_receiver_is_glad_of_a_message(qapp):
    space, clock = made(mates("idle", "idle"))
    a, b = space.space.nodes["shop/lead"], space.space.nodes["shop/idle0"]
    asleep = space.pose_of(b, clock.at, 20.0)
    space.send(a.key, b.key)
    space.on_frame()  # its path is made
    flight = space.flows.going[0].flow
    clock.at = flight.leaves + 0.1
    space.on_frame()
    side = math.copysign(1, b.x - a.x)
    assert space.awake and space.pose_of(a, clock.at, 20.0).look_x * side > 0
    clock.at = flight.lands
    space.on_frame()
    assert space.pose_of(b, clock.at, 20.0).look_x * side < 0
    clock.at = space.talk.all[0].heard + 0.4  # it has swallowed all of it
    space.on_frame()
    glad = space.pose_of(b, clock.at, 20.0)
    assert glad.glad > 0.85 and glad.woken > 0.9 and asleep.woken == 0


@pytest.mark.parametrize("state", [*STATES, "closed"])
def test_no_pose_jumps(state):
    """From one frame to the next (60 a second) nothing goes further than the eye takes for a movement."""
    most = {"x": 0.09, "y": 0.09, "tilt": 3.0, "tall": 0.08, "look_x": 0.6, "look_y": 0.5, "lid": 0.25, "shaken": 0.12, "glad": 0.25,
            "woken": 0.35}
    ways = ({}, {"since": 0.0}, {"came": -1.0, "way": (-1.0, 0.0)}, {"went": -0.5, "out": (1.0, 0.0)})
    for own in ways:
        clocks = [name for name in ("since", "came", "went") if name in own]
        poses_ = [poses.pose(state, "shop/api", 40 + i / 60, **own | {name: own[name] + i / 60 for name in clocks}) for i in range(600)]
        for name, far in most.items():
            steps = [abs(getattr(a, name) - getattr(b, name)) for a, b in itertools.pairwise(poses_)]
            assert max(steps) <= far, (own, name, max(steps), steps.index(max(steps)) / 60)


def test_a_moving_heads_kept_picture_is_the_head_it_would_draw(qapp, monkeypatch):
    for ratio in (1.0, 1.5, 2.0):
        shots = []
        for kept in (99.0, 0.0):  # under it: a kept picture; else drawn as it is
            monkeypatch.setattr(faces, "KEPT", kept)
            image = QImage(round(60 * ratio), round(60 * ratio), QImage.Format.Format_ARGB32)
            image.setDevicePixelRatio(ratio)
            image.fill(QColor("black"))
            p = QPainter(image)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            q = poses.pose("idle", "a", 3.0)
            if not faces.head(p, QPointF(30, 30), 15.0, "agy", "#a08ce0", "idle", q=q, seen=15.0 * ratio,
                              key="a"):
                faces.eyes(p, QPointF(30, 30), 15.0, "idle", q=q, seen=15.0 * ratio, key="a")
            p.end()
            shots.append(image)
        far = [max(abs(a - b) for a, b in zip(shots[0].pixelColor(x, y).getRgb(), shots[1].pixelColor(x, y).getRgb(), strict=True))
               for x in range(shots[0].width()) for y in range(shots[0].height())]
        assert sum(far) / len(far) < 2.5 and sum(one > 90 for one in far) < len(far) * 0.01, ratio


def test_a_zoom_makes_few_pictures_a_frame_and_a_head_that_stands_has_its_own_size(qapp, monkeypatch):
    clock = SimpleNamespace(at=0.0)
    monkeypatch.setattr(faces, "time", SimpleNamespace(perf_counter=lambda: clock.at))
    store, made, stamp = faces.Stamps(), [], faces.stamp

    def slow(cli, tint, state, size, *more):
        made.append(size)
        clock.at += faces.NEW / 2.5  # so three in a frame
        return stamp(cli, tint, state, size, *more)

    monkeypatch.setattr(faces, "stamp", slow)
    monkeypatch.setattr(faces, "STAMPS", store)
    crowd = [("claude", tint, "working", (0.0, 0.0), facemarks.PLAIN) for tint in ("#4db6a8", "#a08ce0", "#d977a5", "#9ac24d", "#6ab4e8")]
    updates = []
    widget = SimpleNamespace(update=lambda: updates.append(True))

    def frame(size):
        got, was = [], len(made)
        faces.framed(lambda _widget, _event: got.extend(store.take(what, size)[0] for what in crowd))(
            widget, None)
        assert store.left is None and store.asked is None
        return got, len(made) - was

    assert frame(60) == ([60] * 5, 5) and not updates  # nothing to show in their place: all at once
    assert frame(60) == ([60] * 5, 0)
    for size in range(62, 160, 3):
        updates.clear()
        assert frame(size)[1] <= 3, size
    assert len(made) < 40 and updates  # the zoom stops, and another frame is asked for
    for _ in range(3):  # it stands: more frames till each has its own
        got, _ = frame(size)
    assert got == [size] * 5
    updates.clear()
    assert frame(size) == ([size] * 5, 0) and not updates  # and then no more
    both = [store.take(crowd[0], 80)[0], store.take(crowd[0], 91)[0]]
    assert both == [80, 91]  # a picture drawn once (to save, to share): each in its own size


@pytest.mark.parametrize("there", [80, 40, 200])
def test_two_windows_drawn_by_turns_each_come_to_their_own_size_and_then_ask_for_no_more_frames(qapp, monkeypatch, there):
    """Wrapped playing over Space, or Stats beside it: what the other asks for meanwhile does not count for this one."""
    store = faces.Stamps()
    monkeypatch.setattr(faces, "STAMPS", store)
    monkeypatch.setattr(faces, "NEW", 1.0)
    head = ("claude", "#4db6a8", "working", (0.0, 0.0), facemarks.PLAIN)
    store.take(head, there)
    wants, got = {"space": 60, "wrapped": 72}, {}
    asked_again = set()
    widgets = {name: SimpleNamespace(update=partial(asked_again.add, name)) for name in wants}

    def turn(name):
        asked_again.discard(name)
        faces.framed(lambda _widget, _event: got.update({name: store.take(head, wants[name])[0]}))(widgets[name], None)

    for _ in range(3):
        for name in wants:
            turn(name)
    assert got == wants and not asked_again


def test_the_oldest_kept_pictures_go_when_they_weigh_too_much(qapp, monkeypatch):
    store = faces.Stamps()
    monkeypatch.setattr(faces, "MOST_KEPT", 2.5 * (4 * 84 * 84))
    for tint in ("#4db6a8", "#a08ce0", "#d977a5"):
        store.take(("claude", tint, "working", (0.0, 0.0), facemarks.PLAIN), 120)
    assert [what[1] for what in store.kept] == ["#a08ce0", "#d977a5"]
    assert store.weight == sum(4 * one.width() * one.height() for sizes in store.kept.values() for one in sizes.values())


def test_every_mark_is_seen_from_a_list_rows_size_on_and_nothing_reaches_out_of_the_kept_picture(qapp):
    def shot(own, cli, r, **more):
        def draw(p):
            faces.head(p, QPointF(40, 40), r, cli, "#4db6a8", "working", seen=r, own=own, **more)
            faces.eyes(p, QPointF(40, 40), r, "working", seen=r, own=own)
        return painted(draw)

    for cli, r in itertools.product(G.CLIS, (11.0, 24.0)):
        marks = [mark for mark in facemarks.MARKS if mark != "cheeks" or r > faces.FINE]  # those only near
        tops = [top for top in facemarks.TOPS if top != "band" or r > faces.EDGED]
        owns = [facemarks.Own("oval", mark) for mark in ["", *marks]] + [facemarks.Own("oval", "", top) for top in tops[1:]]
        assert len({raw(shot(own, cli, r)) for own in owns}) == len(owns), (cli, r)
        for top in facemarks.TOPS:
            box = faces.stamp(cli, "#4db6a8", "working", round(4 * r), (0.0, 0.0), facemarks.Own("oval", "two", top)).toImage()
            w, h = box.width(), box.height()
            edge = [(x, y) for x in range(w) for y in (0, h - 1)] + [(x, y) for y in range(h) for x in (0, w - 1)]
            assert all(box.pixelColor(*spot).alpha() == 0 for spot in edge), (cli, r, top)
    assert raw(shot(facemarks.Own("oval", "", "fin"), "claude", 24.0, lead=True)) == raw(  # a lead has its hat there
        shot(facemarks.Own("oval", "", ""), "claude", 24.0, lead=True))


@pytest.mark.parametrize("tint", ["#e9c46a", "#ffd54f", "#4db6a8", "#a08ce0", "#e58fa8"])
def test_a_resting_head_is_darker_and_keeps_its_hue(tint):
    own = QColor(tint)
    for state in ("idle", "closed"):
        rests = QColor(faces.head_colour(tint, state))
        assert abs(rests.hsvHue() - own.hsvHue()) <= 2 and rests.value() < own.value() and rests.saturation() >= own.saturation() - 2
    assert QColor(faces.head_colour(tint, "working")) == own


# --- nothing round anyone ------------------------------------------------------------------------------------


@pytest.mark.parametrize("canvas", [True, False])
def test_nothing_is_drawn_round_a_team_and_no_light_round_anyone(qapp, canvas):
    """With its links left out, the ground beside its heads and words is bare, right up to each ring, in every state."""
    space, _clock = made([*mates(*STATES), *(lone(f"solo-{state}", state) for state in STATES)], canvas=canvas, mode="off")
    space._draw_canvas_grid = lambda p: p.fillRect(space.rect(), QColor(look.GROUND))
    space.space.links.clear()
    space.cache = None
    image = space.grab().toImage()
    bare, s = QColor(look.GROUND), space.cam.s
    heads = [(space.to_screen(n.x, n.y), (n.radius + 8.2) * s + 1.5) for n in space.space.alive()]
    words = [box.adjusted(-2, -2, 2, 2) for box in space.labels.values()]
    words += [spot for _, _, spot, _ in space.word_spots(space.now(), list(space.space.nodes.values()), set())]
    words += [bubble.reach() for bubble in space.bubbles.values()]
    for n in space.space.alive():  # what stands on a head
        if faces.wearing(n.key, n.lead):
            at, r = space.to_screen(n.x, n.y), n.radius * s
            words.append(QRectF(at.x() - 1.5 * r, at.y() - 1.7 * r, 3 * r, 1.7 * r))
    here = [n for n in space.space.alive() if n.team == "shop"]
    x, y = (sum(getattr(n, axis) for n in here) / len(here) for axis in "xy")
    reach = max(math.hypot(n.x - x, n.y - y) for n in here) + 30.0
    middle, checked = space.to_screen(x, y), 0
    spots = [(middle.x() + math.cos(a / 50) * reach * s * share, middle.y() + math.sin(a / 50) * reach * s * share)
             for a in range(314) for share in (0.35, 0.6, 0.8, 0.95, 1.0, 1.05)]
    for at, reach in heads:  # close round every head: a light would show here
        spots += [(at.x() + math.cos(a / 4) * reach, at.y() + math.sin(a / 4) * reach) for a in range(25)]
    for x, y in spots:
        q = QPointF(x, y)
        if (not space.rect().adjusted(2, 2, -2, -24).contains(q.toPoint()) or any(box.contains(q) for box in words)
                or any(math.hypot(x - at.x(), y - at.y()) < reach - 1.0 for at, reach in heads)):
            continue
        checked += 1
        assert image.pixelColor(int(x), int(y)) == bare, (x, y)
    assert checked > 600


def test_a_lit_link_is_a_line_and_has_no_soft_band(qapp):
    space, clock = made(mates("idle"), links={G.pair("shop/lead", "shop/idle0"): ("lead", 3)})
    link = next(iter(space.space.links.values()))
    link.lit_at, link.lit = clock.at, "#ffffff"
    image = space.grab().toImage()
    a, b = (space.to_screen(space.space.nodes[k].x, space.space.nodes[k].y) for k in (link.a, link.b))
    far = math.hypot(b.x() - a.x(), b.y() - a.y())
    mx, my, ux, uy = (a.x() + b.x()) / 2, (a.y() + b.y()) / 2, -(b.y() - a.y()) / far, (b.x() - a.x()) / far
    wide = sum(1 for k in range(-40, 41) if image.pixelColor(round(mx + ux * k / 4), round(my + uy * k / 4)).lightness() > 25)
    assert 4 <= wide <= 4 * ((space.width_of(link) + 1.8) * space.cam.s + 2.5)


# --- a team held, its name -----------------------------------------------------------------------------------


def test_a_teams_name_stands_close_over_its_heads_with_room_for_a_bubble(qapp):
    space, _clock = made([*mates("idle", "asks", "needs", "working", "idle"), *mates("asks", name="docs")])
    for team, box in space.labels.items():
        alive = [n for n in space.space.alive() if n.team == team]
        under = [(space.to_screen(n.x, n.y - n.radius), n.room) for n in alive]  # those it stands over
        top = min(at.y() for at, room in under if abs(at.x() - box.center().x()) < box.width() / 2 + room * space.cam.s + 1 or len(alive) == 2)
        assert 14 < top - box.bottom() < 60, team
        assert not any(box.intersects(bubble.box) for bubble in space.bubbles.values()), team
        for n in alive:
            spot = space.to_screen(n.x, n.y)
            assert not box.contains(spot), n.key


def test_a_team_is_marked_only_while_a_session_is_held_over_it_or_it_is_dragged(qapp):
    links = {G.pair("shop/lead", f"shop/idle{i}"): ("lead", 2) for i in range(2)}
    space, _clock = made([*mates("idle", "idle"), lone("solo")], links=links)

    def spoke():
        a, b = space.space.nodes["shop/lead"], space.space.nodes["shop/idle0"]
        at = space.to_screen((a.x + b.x) / 2, (a.y + b.y) / 2)
        space.cache = None
        image = space.grab().toImage()
        return max(image.pixelColor(round(at.x()) + dx, round(at.y()) + dy).lightness() for dx in (-1, 0, 1) for dy in (-1, 0, 1))

    assert space.held_team() == ""
    rest = spoke()
    n, mate = space.space.nodes["/solo"], space.space.nodes["shop/idle1"]
    QTest.mousePress(space, Qt.MouseButton.LeftButton, pos=space.to_screen(n.x, n.y).toPoint())
    assert space.held_team() == ""  # taken up, not over it yet
    QTest.mouseMove(space, space.to_screen(mate.x + 20, mate.y + 10).toPoint())
    assert space.held_team() == "shop" and spoke() > rest + 15
    space.drop_target = None
    space.dragging = None
    QTest.mouseRelease(space, Qt.MouseButton.LeftButton, pos=space.to_screen(n.x, n.y).toPoint())
    space.carrying = "shop"
    assert space.held_team() == "shop"
    space.carrying = None
    assert space.held_team() == ""


# --- its context ---------------------------------------------------------------------------------------------


def test_the_context_shows_from_half_and_its_colour_says_how_near_full_it_is(qapp, monkeypatch):
    drawn, real = [], faces.bar
    monkeypatch.setattr(faces, "bar", lambda p, box, share, *a: (drawn.append(share), real(p, box, share, *a)))
    made([lone(f"at-{share}", context=share / 100) for share in (20, 49, 50, 80, 90)], mode="off")
    assert set(drawn) == {0.5, 0.8, 0.9}

    def colour(share):
        image = painted(lambda p: real(p, faces.bar_box(QPointF(40, 60), 20.0, False), share, "#4db6a8", 255.0))
        return image.pixelColor(24, 31).name()

    assert colour(0.9) == faces.HOT and colour(0.8) == look.AMBER.lower() and colour(0.6) not in (faces.HOT, look.RED)
    assert faces.bar_box(QPointF(0, 0), 21.0, True).bottom() < -1.5 * 21.0  # over a lead's hat
    assert faces.bar_box(QPointF(0, 0), 15.0, False, True).bottom() < -1.5 * 15.0  # over a member's


# --- the words beside the heads ------------------------------------------------------------------------------


@pytest.mark.parametrize(("aside", "said"), [(400.0, "needs your OK"), (72.0, "needs your OK"), (44.0, "needs…"), (12.0, "")])
def test_the_line_under_a_name_stops_before_a_neighbours_head(qapp, aside, said):
    """Its words are cut; the hovered one's line is whole, with its context's percent."""
    told = [lone("api", "needs", context=0.79, activity="needs your OK"), lone("ui")]
    space, _clock = made(told, size=(1000, 700))
    space.cam.s = 1.0
    api, ui = space.space.nodes["/api"], space.space.nodes["/ui"]

    def line(lit=frozenset()):
        spots = space.word_spots(space.now(), list(space.space.nodes.values()), set(lit))
        return next((("".join(run[0] for run in runs), spot) for n, runs, spot, _ in spots if n is api and runs[0][3]), ("", None))

    api.x, api.y = space.cam.x, space.cam.y
    ui.x, ui.y = api.x + 5000.0, api.y
    whole, spot = line()
    assert whole == "needs your OK"
    ui.x, ui.y = api.x + aside, api.y + spot.center().y() - space.to_screen(api.x, api.y).y()  # beside that line
    cut, spot = line()
    assert cut == said or (said == "needs…" and cut.startswith("need") and cut.endswith("…"))
    if spot is not None:
        assert spot.right() - G.HALO <= space.to_screen(ui.x, ui.y).x() - ui.radius
    space.hovered = "/api"
    assert line({"/api"})[0] == "needs your OK · 79%"


def test_of_many_asleep_a_few_breathe_at_a_time_and_each_gets_its_turn_softly():
    keys = [f"team/{i}" for i in range(40)]
    share = {k: [poses.in_turn(k, 50 + i / 15, len(keys)) for i in range(15 * 21)] for k in keys}
    at_once = [sum(share[k][i] > 0 for k in keys) for i in range(15 * 21)]
    assert max(at_once) <= 2 * poses.TOGETHER and all(max(of) == 1.0 and min(of) == 0.0 for of in share.values())
    assert max(abs(a - b) for of in share.values() for a, b in itertools.pairwise(of)) < 0.12
    assert poses.in_turn("team/1", 50.0, poses.TOGETHER) == 1.0


def test_one_of_a_cli_it_does_not_know_has_a_round_head(qapp):
    """A week's album from a later version may name one: its face is drawn, a disc as Claude Code's, whatever it wears."""
    def drawn(cli: str, state: str, lead: bool, top: str, r: float) -> QImage:
        image = QImage(160, 160, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(Qt.GlobalColor.transparent)
        p, at, own = QPainter(image), QPointF(80, 84), facemarks.Own(mark="two", top=top)
        try:
            if state == "closed":
                faces.closed(p, at, r, cli, "#4db6ac", 255.0, seen=r, lead=lead, own=own)
            else:
                faces.head(p, at, r, cli, "#4db6ac", state, lead=lead, seen=r, own=own)
                faces.eyes(p, at, r, state, seen=r, own=own)
            made = image.copy()
            for part in (faces.ring, faces.track):  # drawn too, a circle of short lines
                part(p, at, faces.ring_at(r, cli), state, cli=cli)
            faces.badge(p, at, r, state, cli=cli)
            faces.edge(p, at, r, cli, "#ffffff", 200, 1.5)
        finally:
            p.end()
        return made

    for state, lead, top, r in itertools.product((*STATES, "closed"), (False, True), facemarks.TOPS, (8.0, 45.0)):
        assert drawn("later", state, lead, top, r) == drawn("claude", state, lead, top, r)


@pytest.mark.parametrize("ratio", [1.0, 1.25])
def test_a_head_that_neither_starts_nor_wonders_nor_turns_is_the_kept_picture(qapp, monkeypatch, ratio):
    """What only a message does to a head (startled, wonder, spin, hat, hat_turn) costs nothing while it does not."""
    apart = []
    whole = jobgear.tossed
    monkeypatch.setattr(jobgear, "tossed", lambda *a: apart.append(a) or whole(*a))
    picture = QImage(140, 140, QImage.Format.Format_ARGB32_Premultiplied)
    picture.setDevicePixelRatio(ratio)
    for state in poses.STILL:
        q = poses.pose(state, "shop/api", 12.34, seen=17)
        assert (q.startled, q.wonder, q.spin, q.hat, q.hat_turn) == (0, 0, 0, 0, 0)
        for gear in ("", *jobgear.LOOSE):
            p = QPainter(picture)
            faces.STAMPS.clear()
            faces.head(p, QPointF(40, 40), 17, "claude", "#7aa2f7", state, seen=17, q=q, key="shop/api", own=facemarks.Own("oval", "", gear))
            assert faces.STAMPS.kept and not apart
            p.end()
    p = QPainter(picture)
    faces.head(p, QPointF(40, 40), 17, "claude", "#7aa2f7", "working", seen=17, q=replace(q, hat=-0.3), key="shop/api",
               own=facemarks.Own("oval", "", jobgear.LOOSE[0]))
    p.end()
    assert apart
