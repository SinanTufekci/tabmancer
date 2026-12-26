"""What a head wears by its work (jobgear): it stays where it is painted again, never jumps, and stands still where motion is off."""

import functools
import itertools

import pytest

pytest.importorskip("PySide6")
from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QTransform
from PySide6.QtWidgets import QApplication

from tabmancer import facemarks, jobs
from tabmancer.desktop import faces, jobgear, listdraw, listrows, poses

CLIS = ("claude", "codex", "agy")
GEARS = sorted(jobgear.WEAR)


@pytest.fixture(scope="module")
def qapp():
    yield QApplication.instance() or QApplication([])


@functools.cache
def shape(name, cli):
    out = QPainterPath()
    for path, _ in jobgear.parts_of(name, cli):
        out.addPath(path)
    return out


def room(puts, cli):
    """As far as these go."""
    out = QRectF()
    for put in puts:
        if put.alpha > 0.01:
            here = QTransform().translate(put.x, put.y).rotate(put.turn).scale(put.wide or 0.01, put.tall or 0.01)
            out = out.united(here.map(shape(put.name, cli)).boundingRect())
    return out


def worn(gear, cli, starts, t, now=4.0):
    return jobgear.WEAR[gear](cli, float(starts), t, starts, 0.4, 0.3, now)


def shot(gear, state, r=20.0, cli="claude", q=None, side=120, **more):
    image = QImage(side, side, QImage.Format.Format_ARGB32)
    image.fill(QColor("black"))
    p = QPainter(image)
    try:
        faces.head(p, QPointF(side / 2, side / 2), r, cli, "#4db6a8", state, seen=r, own=facemarks.Own(top=gear), q=q, **more)
    finally:
        p.end()
    return image


def raw(image):
    return bytes(image.constBits())


def test_every_kind_of_work_has_a_piece_of_its_own_and_a_lead_has_another():
    assert set(facemarks.GEAR) == set(jobs.JOBS) == set(jobs.WORDS) and len(set(facemarks.GEAR.values())) == len(jobs.JOBS)
    assert set(jobgear.WEAR) == {*facemarks.GEAR.values(), jobgear.LEAD}
    assert {*jobgear.TALL, *jobgear.ASIDE, *jobgear.SHAKES, *jobgear.LOOPS} <= set(jobgear.WEAR)


@pytest.mark.parametrize("gear", GEARS)
def test_it_stays_where_it_is_painted_again(gear, monkeypatch):
    """faces.reach, by which the Space and the List know how much to paint round a face; and in its kept picture."""
    monkeypatch.setattr(facemarks, "of", lambda _key: facemarks.Own(top=gear))
    for cli, starts in itertools.product(CLIS, (True, False)):
        still = room([put for k in range(12) for put in worn(gear, cli, starts, 99.0, k / 7)], cli)
        moving = room([put for k in range(61) for put in worn(gear, cli, starts, k / 60)], cli)
        for box, far in ((still, faces.reach("a", False)), (moving, faces.reach("a", False, True))):
            assert max(-box.left(), box.right(), -box.top(), box.bottom()) <= far, (cli, starts, box, far)
        assert max(-still.left(), still.right(), -still.top(), still.bottom()) <= faces.WIDE


@pytest.mark.parametrize("gear", GEARS)
@pytest.mark.parametrize("starts", [True, False])
def test_it_goes_from_one_way_of_wearing_it_to_the_other_without_a_jump(gear, starts):
    for cli in CLIS:
        frames = [worn(gear, cli, not starts, 99.0, 0.0), *(worn(gear, cli, starts, k / 60, 0.0) for k in range(60)), worn(gear, cli, starts, 99.0, 0.0)]
        for at, (a, b) in enumerate(itertools.pairwise(frames)):
            was, now = ({(name, n): put for name in {put.name.split()[0] for put in some}  # 'lamp on' is the lamp
                         for n, put in enumerate([put for put in some if put.name.split()[0] == name])} for some in (a, b))
            for key in was.keys() | now.keys():
                one, other = was.get(key), now.get(key)
                if one is None or other is None:  # it comes, or is gone: hardly to be seen in that frame
                    there = one or other
                    size = shape(there.name, cli).boundingRect()
                    assert there.alpha * max(abs(there.wide) * size.width(), abs(there.tall) * size.height()) < 0.5, (cli, at, key)
                    continue
                assert abs(one.x - other.x) < 0.32 and abs(one.y - other.y) < 0.32, (cli, at, key, one, other)
                turn = abs(one.turn - other.turn) % 360
                assert min(turn, 360 - turn) < 36, (cli, at, key, one, other)


@pytest.mark.parametrize("gear", GEARS)
def test_at_work_it_is_worn_another_way_than_at_rest_and_its_kept_picture_has_all_of_it(qapp, gear):
    for cli in CLIS:
        assert room(worn(gear, cli, True, 99.0, 0.0), cli) != room(worn(gear, cli, False, 99.0, 0.0), cli)
    for state in ("working", "idle", "closed", "needs", "waiting"):
        box = faces.stamp("agy", "#4db6a8", state, 96, (0.0, 0.0), facemarks.Own(top=gear)).toImage()
        w, h = box.width(), box.height()
        edge = [(x, y) for x in range(w) for y in (0, h - 1)] + [(x, y) for y in range(h) for x in (0, w - 1)]
        assert all(box.pixelColor(*spot).alpha() == 0 for spot in edge), state


@pytest.mark.parametrize("gear", GEARS)
def test_where_nothing_moves_it_is_the_same_picture_at_any_time(qapp, gear):
    """Motion off or calm: poses.still, and never a pencil that has gone on writing between two paints."""
    for state in ("working", "idle"):
        assert raw(shot(gear, state, q=poses.still(state))) == raw(shot(gear, state, q=poses.still(state)))
        assert poses.still(state).now == 0.0 and poses.still(state).since > jobgear.LONG


def test_it_moves_only_in_the_second_after_its_work_began_or_ended(qapp, monkeypatch):
    drawn = []
    draw = jobgear.draw
    monkeypatch.setattr(jobgear, "draw", lambda p, puts, *more, moving=False: (drawn.append(moving), draw(p, puts, *more, moving=moving)))

    def moves(gear, before, state, since):
        drawn.clear()
        shot(gear, state, q=poses.pose(state, "a", 3.0, since=since), before=before, part=min(1.0, since / 0.4))
        return any(drawn)

    assert moves("helmet", "idle", "working", 0.5) and moves("helmet", "working", "waiting", 0.5)
    assert not moves("helmet", "idle", "working", 1.2) and not moves("helmet", "idle", "waiting", 0.5)
    assert not moves("helmet", "working", "needs", 0.5)  # still in the middle of its work
    assert moves("pencil", "", "working", 99.0) and not moves("pencil", "", "idle", 99.0)  # it writes as long as it works


def test_a_message_makes_a_hat_hop_and_it_comes_to_rest(qapp):
    def hop(came):
        q = poses.pose("working", "a", 3.0, came=came, way=(1.0, 0.0))
        return abs(q.shaken)

    assert max(hop(k / 60) for k in range(30)) > 0.15 and hop(1.3) < 0.015 and hop(99.0) == 0
    [put] = jobgear.shake([jobgear.Put("hat", 0, -0.6, 5)], 0.2)
    assert put.y < -0.6 and put.turn > 5


def test_a_moving_piece_kept_as_a_picture_looks_as_the_one_drawn(qapp, monkeypatch):
    for gear in GEARS:
        shots = []
        for large in (90.0, 0.0):  # under it: a kept picture; else drawn as it is
            monkeypatch.setattr(jobgear, "LARGE", large)
            shots.append(shot(gear, "working", 22.0, q=poses.pose("working", "a", 3.0, since=0.6), before="idle", part=1.0))
        far = [max(abs(a - b) for a, b in zip(shots[0].pixelColor(x, y).getRgb(), shots[1].pixelColor(x, y).getRgb(), strict=True))
               for x in range(0, 120, 2) for y in range(0, 120, 2)]
        assert sum(far) / len(far) < 2.5 and sum(one > 90 for one in far) < len(far) * 0.01, gear


def test_a_cli_it_does_not_know_wears_it_too(qapp):
    for gear in GEARS:
        assert raw(shot(gear, "working", cli="later")) == raw(shot(gear, "working", cli="claude"))


@pytest.mark.parametrize("cli", ["claude", "agy", "codex"])
@pytest.mark.parametrize("gear", GEARS)
def test_nothing_worn_lies_over_the_sign_of_one_that_needs_you(qapp, monkeypatch, gear, cli):
    """A lead that needs you had half of its '!' under its cap in the List and on the Board."""
    def shown(top):
        monkeypatch.setattr(facemarks, "of", lambda _key: facemarks.Own(top=top))
        seat = listdraw.Seat("a", listrows.Head("a", "needs", cli, "a", False, True), QPointF(30, 30), 11.0)
        image = QImage(60, 60, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(QColor("#09090b"))
        p = QPainter(image)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        listdraw.draw_round(p, seat)
        listdraw.draw_face(p, seat, "#4db6a8")
        p.end()
        reach, size = listdraw.reach_of(seat)
        side = reach * faces.outline(cli)[45] * 0.7071
        far = faces.sign_size("needs") * size - 1.0  # its edge is mixed with what is behind
        return [image.pixel(x, y) for x in range(60) for y in range(60)
                if (x + 0.5 - 30 - side) ** 2 + (y + 0.5 - 30 + side) ** 2 < far ** 2]

    bare = shown("")
    assert len(bare) > 8 and shown(gear) == bare
