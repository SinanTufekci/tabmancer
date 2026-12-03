"""A team's messages drawn as lanes in the Preview (desktop/msglanes.py, and history.History's member card),
offscreen: who has a lane and in what order, the names on one row or two and cut beyond, each message's arrow
from the sender's lane to the receiver's, a broadcast's heads at every other lane, one on its way dashed, a day
before today with its date, what is older said, the member's own lane ringed, and the whole on hover. Skipped
without the desktop extra (pip install "tabmancer[desktop]")."""

import importlib
import os
from datetime import datetime, timedelta
from itertools import pairwise

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, QPointF
from PySide6.QtGui import QColor, QImage, QPainter, QRegion
from PySide6.QtWidgets import QApplication, QWidget

from tabmancer import teams
from tabmancer.desktop import history, look, msglanes
from tabmancer.desktop.msglanes import Lanes, lane_names
from tabmancer.desktop.teamgraph import mixed

look.fonts_for_offscreen()
NOW = datetime(2026, 12, 2, 15, 30)
LEAD, API, UI = "#d97757", "#56b6c2", "#98c379"
COLOURS = {teams.YOU: look.TEXT, teams.TABMANCER: look.MUTED, "lead": LEAD, "api": API, "ui": UI}


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-tests"])


def say(minutes_ago, sender, receiver, text="words", delivered=True, summary=""):
    return teams.Message(NOW - timedelta(minutes=minutes_ago), sender, receiver, text, summary, delivered)


def drawn(lanes: Lanes, width=400) -> QImage:
    """The lanes painted at that width, on the Preview's ground."""
    lanes.resize(width, lanes.heightForWidth(width))
    image = QImage(lanes.size(), QImage.Format.Format_RGB32)
    image.fill(QColor(look.CARD))
    painter = QPainter(image)
    lanes.render(painter, QPoint(), QRegion(), QWidget.RenderFlag.DrawChildren)  # on the Preview's ground
    painter.end()
    return image


def made(said, me=None, older=0, colours=COLOURS) -> Lanes:
    lanes = Lanes()
    lanes.set(said, colours, me, older, NOW)
    return lanes


def near(image: QImage, x: float, y: float, colour: str, reach=2, most=60) -> bool:
    """Some pixel within reach of (x, y) is that colour, give or take."""
    want = QColor(colour)
    for dx in range(-reach, reach + 1):
        for dy in range(-reach, reach + 1):
            got = image.pixelColor(round(x) + dx, round(y) + dy)
            if abs(got.red() - want.red()) + abs(got.green() - want.green()) + abs(got.blue() - want.blue()) < most:
                return True
    return False


def distance(a: QColor, b: QColor) -> int:
    return abs(a.red() - b.red()) + abs(a.green() - b.green()) + abs(a.blue() - b.blue())


def strongest(image: QImage, x: float, y: float) -> QColor:
    """Of the pixels across a line at x, the one furthest from the ground (a line may fall between two)."""
    return max((image.pixelColor(round(x) + dx, round(y)) for dx in (-1, 0, 1)),
               key=lambda c: distance(c, QColor(look.CARD)))


def arrow_y(lanes: Lanes, k: int) -> float:
    rows = [row for row in lanes.layout_for(lanes.width()).rows if row.message is not None]
    return rows[k].top + 7


# --- who has a lane ----------------------------------------------------------------------------------------


def test_the_team_has_its_lanes_lead_first_you_only_when_you_are_in_it():
    assert lane_names([say(1, "api", "lead")], COLOURS) == ["lead", "api", "ui"]  # a quiet member has its lane
    assert lane_names([say(2, teams.YOU, "lead"), say(1, "lead", "api")], COLOURS)[0] == teams.YOU
    assert lane_names([say(1, "lead", "someone-else")], COLOURS) == ["lead", "api", "ui", "someone-else"]
    assert lane_names([say(1, "lead", "*"), say(1, "api", "all")], COLOURS) == ["lead", "api", "ui"]  # no 'all' lane
    assert lane_names([say(1, teams.TABMANCER, "api")], COLOURS)[0] == teams.TABMANCER


def test_a_members_card_has_only_those_it_talked_with():
    said = [say(3, "lead", "api"), say(2, "lead", "all")]  # its own (History picks them)
    assert lane_names(said, COLOURS, me="api") == ["lead", "api"]
    assert lane_names([], COLOURS, me="ui") == ["ui"]


def test_a_members_messages_are_to_from_it_and_others_broadcasts():
    said = [say(5, "lead", "api"), say(4, "ui", "lead"), say(3, "lead", "all"), say(2, "api", "*"), say(1, "ui", "api")]
    assert [m for m in said if history.mine(m, "api")] == [said[0], said[2], said[3], said[4]]
    assert [m for m in said if history.mine(m, "ui")] == [said[1], said[2], said[3], said[4]]


# --- the names ------------------------------------------------------------------------------------------


def test_names_that_fit_take_one_row_more_take_two_rows_and_long_ones_are_cut_whole_on_hover(qapp):
    few = made([say(1, "lead", "api")])
    laid = few.layout_for(400)
    assert len({box.top() for _, box in laid.labels.values()}) == 1
    many = {teams.YOU: look.TEXT, "lead": LEAD, **{f"member-number-{k}": API for k in range(7)}}
    crowd = made([say(1, teams.YOU, "lead")], colours=many)
    crowd.resize(400, 300)
    laid = crowd.layout_for(400)
    assert len(laid.lanes) == 9 and len({box.top() for _, box in laid.labels.values()}) == 2  # staggered
    assert laid.heads > few.layout_for(400).heads
    shown, box = laid.labels["member-number-3"]
    assert shown.endswith("…") and shown != "member-number-3"
    assert all(0 <= b.left() and b.right() <= 400.5 for _, b in laid.labels.values())  # inside the card
    neighbours = sorted((b for _, b in laid.labels.values() if b.top() == box.top()), key=lambda b: b.left())
    assert all(a.right() <= b.left() for a, b in pairwise(neighbours))  # none overlap
    assert crowd.tip_at(box.center()) == "member-number-3"
    mid = {teams.YOU: look.TEXT, "lead": LEAD, **{f"member-{k}": API for k in range(7)}}
    staggered = made([say(1, teams.YOU, "lead")], colours=mid).layout_for(400)
    assert len({b.top() for _, b in staggered.labels.values()}) == 2  # too wide side by side...
    assert all(shown == name for name, (shown, _) in staggered.labels.items())  # ...whole on two rows


# --- the arrows -----------------------------------------------------------------------------------------


def test_each_message_an_arrow_from_its_senders_lane_to_its_receivers_in_the_senders_colour(qapp):
    lanes = made([say(2, "ui", "lead"), say(1, "lead", "api")])  # newest first: as History gives them
    image = drawn(lanes)
    x = lanes.layout_for(400).lanes
    y0, y1 = arrow_y(lanes, 0), arrow_y(lanes, 1)
    assert not near(image, (x["lead"] + x["api"]) / 2, y0, LEAD)  # the first row is ui → lead
    assert near(image, (x["lead"] + x["api"]) / 2, y0, UI)
    assert near(image, x["lead"] + 4.5, y0 + 2, UI, reach=0, most=90)  # its head, wider than the line
    assert not near(image, x["lead"] + 9, y0 + 2, UI, reach=0, most=90)
    assert near(image, (x["lead"] + x["api"]) / 2, y1, LEAD)  # lead → api: in the lead's colour
    assert not near(image, (x["api"] + x["ui"]) / 2, y1, LEAD)  # and no further than api


def test_a_broadcast_has_a_head_at_every_other_lane_and_none_at_yours(qapp):
    lanes = made([say(1, "api", "all"), say(2, teams.YOU, "lead")])
    image = drawn(lanes)
    x, y = lanes.layout_for(400).lanes, arrow_y(lanes, 0)
    assert near(image, x["lead"] + 3, y, API) and near(image, x["ui"] - 3, y, API)  # both ways out of api
    assert not near(image, x[teams.YOU] + 3, y, API, most=40)


def test_one_on_its_way_is_dashed_and_says_so(qapp):
    lanes = made([say(1, "lead", "ui", delivered=False), say(2, "lead", "ui")])
    image = drawn(lanes)
    x = lanes.layout_for(400).lanes

    def gaps(y):
        return sum(not near(image, at, y, LEAD, reach=0, most=90) for at in range(int(x["lead"]) + 8,
                                                                                  int(x["ui"]) - 10))

    assert gaps(arrow_y(lanes, 0)) > 5 and gaps(arrow_y(lanes, 1)) == 0
    rows = [row for row in lanes.layout_for(400).rows if row.message is not None]
    assert rows[0].words.endswith(msglanes.ON_ITS_WAY) and not rows[1].words.endswith(msglanes.ON_ITS_WAY)


def test_a_message_to_itself_is_a_small_loop_and_a_stranger_gets_a_lane(qapp):
    lanes = made([say(1, "api", "api"), say(2, "lead", "a-session")])
    image = drawn(lanes)
    x = lanes.layout_for(400).lanes
    assert "a-session" in x and near(image, x["api"] + 12, arrow_y(lanes, 0), API)


# --- the rows -------------------------------------------------------------------------------------------


def test_the_summary_is_said_else_the_words_cut_whole_on_hover(qapp):
    long = "word " * 60
    lanes = made([say(1, "lead", "api", long), say(2, "api", "lead", "the long words", summary="the summary")])
    lanes.resize(400, 400)
    rows = [row for row in lanes.layout_for(400).rows if row.message is not None]
    assert rows[0].words.endswith("…") and len(rows[0].words) == msglanes.MOST
    assert rows[1].words == "the summary"
    assert lanes.tip_at(QPointF(200, rows[0].top + 20)).endswith(" ".join(long.split()))
    assert lanes.tip_at(QPointF(200, rows[1].top + 4)).startswith(f"{NOW - timedelta(minutes=2):%H:%M}  api → lead")


def test_a_day_before_today_starts_with_its_date(qapp):
    lanes = made([say(5, "lead", "api"), say(60 * 24, "api", "lead"), say(60 * 25, "api", "lead")])
    rows = lanes.layout_for(400).rows
    assert [row.day for row in rows if row.message is None] == ["1 Dec"]  # once, before the first of that day
    assert rows[0].message is not None and rows[1].message is None


def test_what_is_older_is_said_under_the_last_and_more_rows_are_taller(qapp):
    one = made([say(1, "lead", "api")])
    more = made([say(1, "lead", "api"), say(2, "api", "lead")], older=5)
    assert one.layout_for(400).older is None and more.layout_for(400).older is not None
    assert more.heightForWidth(400) > one.heightForWidth(400)
    long = made([say(1, "lead", "api", "words that wrap " * 6)])
    assert long.heightForWidth(220) > long.heightForWidth(400)  # narrower: its words wrap more


def test_the_members_own_lane_is_ringed_and_brighter(qapp):
    lanes = made([say(1, "lead", "api")], me="api")
    image = drawn(lanes)
    x = lanes.layout_for(400).lanes
    assert near(image, x["api"] + msglanes.DOT, msglanes.DOT + 1, look.TEXT, reach=1, most=90)  # the ring
    assert not near(image, x["lead"] + msglanes.DOT, msglanes.DOT + 1, look.TEXT, reach=1, most=90)
    low = lanes.layout_for(400).heads + 4
    assert distance(strongest(image, x["api"], low), mixed(API, look.CARD, 0.55)) < 40  # in its own colour
    assert distance(strongest(image, x["lead"], low), QColor(look.LIFTED)) < 25  # the others faint
    assert lanes.bold("api") and not lanes.bold("lead")
    assert made([say(1, "lead", "api")]).bold("lead")  # the team's card: its lead's name


def test_told_the_same_again_it_draws_nothing_again(qapp):
    said = [say(2, "lead", "api"), say(1, "api", "lead")]
    lanes = made(said)
    laid = lanes.layout_for(400)
    lanes.set(list(said), dict(COLOURS), None, 0, NOW + timedelta(minutes=1))  # the next reading: as it was
    assert lanes.laid is laid
    lanes.set([*said, say(0, "lead", "ui")], COLOURS, None, 0, NOW)
    assert lanes.laid is None
    laid = lanes.layout_for(400)
    lanes.set(lanes.said, COLOURS, None, 0, NOW + timedelta(days=1))  # past midnight: the dates are said again
    assert lanes.laid is None


def test_a_right_click_copies_the_message_there_or_all_shown(qapp):
    said = [say(1, "lead", "api", "first line\n  of the words", summary="short"), say(3, "ui", "lead", "not read", delivered=False),
            say(60 * 24, "api", "all", "to all")]  # newest first, as History gives them
    lanes = made(said)
    lanes.resize(400, lanes.heightForWidth(400))
    rows = [row for row in lanes.layout_for(400).rows if row.message is not None]
    menu = lanes.menu_at(QPointF(200, rows[0].top + 20))
    assert [a.text() for a in menu.actions()] == [msglanes.COPY, msglanes.COPY_ALL]
    menu.actions()[0].trigger()
    assert QApplication.clipboard().text() == "first line\n  of the words"  # its own words, not the summary
    menu.actions()[1].trigger()
    assert QApplication.clipboard().text().splitlines() == [
        f"{NOW - timedelta(minutes=1):%H:%M}  lead → api  first line of the words",
        f"{NOW - timedelta(minutes=3):%H:%M}  ui → lead  not read{msglanes.ON_ITS_WAY}",
        f"1 Dec {NOW - timedelta(days=1):%H:%M}  api → all  to all"]
    over_heads = lanes.menu_at(QPointF(200, 2))  # on no message: all of them only
    assert [a.text() for a in over_heads.actions()] == [msglanes.COPY_ALL]
    assert lanes.message_at(QPointF(10, rows[2].top + 3)) is said[2]


# --- History: the member's card -------------------------------------------------------------------------


def test_history_on_a_members_card_shows_its_messages_and_starts_its_pages_again(qapp):
    said = [say(5, "lead", "api"), say(4, "ui", "lead"), say(3, "lead", "all"), say(1, "ui", "api")]
    shown = history.History()
    shown.set("shop", said, COLOURS, NOW)
    shown.shown = 2 * history.PAGE
    shown.set("shop", said, COLOURS, NOW, me="api")
    assert shown.shown == history.PAGE and shown.me == "api" and shown.team == "shop"
    assert shown.lanes.said == [said[3], said[2], said[0]]  # newest first, only its own
    assert shown.plain().startswith(f"{history.HEADING}  ·  3\n") and "ui → lead" not in shown.plain()
    shown.set("shop", said[:2], COLOURS, NOW, me="tests")
    assert shown.plain() == f"{history.HEADING}\n{history.NONE_WITH.format('tests')}"
    assert shown.lanes.isHidden() and not shown.nothing.isHidden()
    shown.set("shop", said, COLOURS, NOW)
    assert shown.me is None and len(shown.lanes.said) == 4 and shown.nothing.isHidden()


def test_history_tells_the_lanes_how_many_are_older(qapp):
    said = [say(100 - n, "lead", "api") for n in range(history.PAGE + 3)]
    shown = history.History()
    shown.set("shop", said, COLOURS, NOW)
    assert shown.lanes.older == 3 and len(shown.lanes.said) == history.PAGE
    shown.more(NOW)
    assert shown.lanes.older == 0
