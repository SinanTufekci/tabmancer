"""The List's drawing: its words stay in their columns at any width, its faces and buttons in their rows, and every
state, Live, a pinned one and a closed team can be drawn."""

import importlib
import os
from dataclasses import replace
from datetime import datetime, timedelta

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QApplication
from test_desktop_listrows import TODAY, crew, listing_of, one

from tabmancer import rowwords
from tabmancer.asking import Asking, Option, Question
from tabmancer.desktop import listdraw as D
from tabmancer.desktop import listrows as L
from tabmancer.desktop import look
from tabmancer.sessions import INPUT_NEEDED, Exit, Status

look.fonts_for_offscreen()

WIDTHS = (487, 685, 880, 1130, 1376)
LONG = "Old invoices without a customer: shall I keep them apart, or drop them with everything that hangs on them?"


@pytest.fixture(scope="module", autouse=True)
def app():
    yield QApplication.instance() or QApplication([])


def everything(live=False, unfolded=()):
    """A list with each state in it, open and closed, long words everywhere, a team of three and a closed one."""
    sessions, crews = crew("permission", last_action="Publish the package to the registry",
                           ran=["Publish the package to the registry", "npm publish --access public"])
    sessions += [
        one("ask", "waiting", waits_for=INPUT_NEEDED, asked="Invoices", last_action="x"), one("ok", "permission"),
        one("turn", "idle", closing="Shall I open a pull request with everything that was changed since Monday?"),
        one("busy", "busy", last_action="Run pytest tests/test_checkout.py tests/test_refunds.py -k 'not slow'"),
        one("shell", "aside", context=170_000), one("limit", "idle", resets=datetime.now() + timedelta(days=3)),
        one("agy", "busy", cli="agy", last_action="Edit checkout.ts", context=90_000),
        *(one(f"done{n}", ago=timedelta(days=n)) for n in range(4)),
        one("cut", status=Status.CUT_OFF, exit=Exit.KILLED), one("x", ago=timedelta(days=2)), one("y", ago=timedelta(days=2))]
    sessions = [s if n % 2 else replace(s, title="Add an end-to-end test for every way a refund can go wrong in the shop",
                                        cwd=f"C:/work/a-project-with-a-long-name-{s.session_id}")
                for n, s in enumerate(sessions)]
    crews.append(("site", {"lead": "x", "pages": "y"}))
    listing = listing_of(sessions, crews, unfolded, live=live, pinned={"done1"}, selected={"done2", "x", "y"})
    question = Question(LONG, "Invoices", (Option("Keep them apart"), Option("Drop them")))
    return L.rows(listing, asked={"ask": Asking("t", "ask", 0.0, (question,))}, today=TODAY)


def seen(width, live=False, **more):
    return D.See(L.columns(width, live, D.scale()), lambda team: "#4fb8a6", lambda sid: "#e3b34c", live=live, **more)


def boxes(rows, width):
    top = 0
    for row in rows:
        yield row, QRectF(0, top, width, row.height)
        top += row.height


@pytest.mark.parametrize("width", WIDTHS)
@pytest.mark.parametrize("live", [False, True])
def test_no_word_reaches_the_next_columns_words_or_leaves_the_list(width, live, monkeypatch):
    """In one row and line; a folded team's names are under its faces, its second line has the row to itself."""
    said = []
    plain = D.say

    def noted(p, x, mid, words, colour, kind, room=9999.0, *, alpha=1.0, middle=False, name=False):
        long = plain(p, x, mid, words, colour, kind, room, alpha=alpha, middle=middle, name=name)
        if long:
            said.append((round(x - (long / 2 if middle else 0)), round(x + (long / 2 if middle else long)), mid, words))
        return long

    monkeypatch.setattr(D, "say", noted)
    image = QImage(width, 80, QImage.Format.Format_RGB32)
    for row, box in boxes(everything(live, unfolded={"site"} if width % 2 else {"shop"}), width):
        said.clear()
        p = QPainter(image)
        D.draw_row(p, row, box, seen(width, live))
        p.end()
        for left, right, _mid, words in said:
            assert left >= 0 and right <= width, (row.key, words)
        lines = sorted(said)
        for one_, other in ((a, b) for a in lines for b in lines if a < b and abs(a[2] - b[2]) < 8):
            assert one_[1] <= other[0] + 1, (row.key, one_, other)


@pytest.mark.parametrize("width", WIDTHS)
def test_faces_and_answers_are_in_their_rows_and_no_answer_is_under_the_status(width):
    see = seen(width)
    for unfolded in ((), {"shop", "site"}):
        for row, box in boxes(everything(unfolded=unfolded), width):
            for seat in D.seats(row, box, see.columns):
                around = QRectF(seat.at.x() - seat.r, seat.at.y() - seat.r, 2 * seat.r, 2 * seat.r)
                assert box.contains(around), (row.key, seat.key)
            for _option, button in D.answers(row, box, see.columns):
                assert box.contains(button) and button.right() < see.columns["status"].left
    width = round(1376 * D.scale())  # the letters of a runner may be far wider than the window's
    asked = next((row, box) for row, box in boxes(everything(), width) if row.key == "ask")
    assert [option for option, _ in D.answers(*asked, seen(width).columns)] == ["Keep them apart", "Drop them"]


def test_a_folded_team_with_little_room_counts_its_quietest_and_keeps_its_lead_and_who_needs_you():
    names = ["lead", *(f"member{n}" for n in range(12))]
    sessions = [one(name, "permission" if name == "member11" else "teamwait") for name in names]
    row = next(row for row in L.rows(listing_of(sessions, [("shop", {name: name for name in names})]), today=TODAY)
               if row.kind == "team")
    shown, more = D.strip(row, QRectF(0, 0, 487, row.height), seen(487).columns)
    kept = [seat.head.name for seat in shown]
    assert more == 13 - len(kept) > 0 and kept[0] == "lead" and kept[-1] == "member11"
    assert [seat.head.name for seat in shown if seat.name] == ["member11"]
    shown, more = D.strip(row, QRectF(0, 0, 1376, row.height), seen(1376).columns)
    assert len(shown) == 13 and more == 0


def test_only_a_row_that_can_be_ticked_has_a_box():
    rows = {row.key: (row, box) for row, box in boxes(everything(), 1376)}
    assert D.box_of(*rows["done0"]) is not None and D.box_of(*rows[rowwords.TEAM_ROW + "site"]) is not None
    assert D.box_of(*rows["busy"]) is None and D.box_of(*rows[rowwords.TEAM_ROW + "shop"]) is None


@pytest.mark.parametrize("now", [None, 3.0])
@pytest.mark.parametrize("live", [False, True])
def test_every_row_is_drawn_picked_and_pointed_at_too(live, now):
    for row, box in boxes(everything(live, unfolded={"site"}), 1130):
        pictures = []
        for see in (seen(1130, live), seen(1130, live, picked=row.key), seen(1130, live, hovered=row.key)):
            image = QImage(1130, row.height, QImage.Format.Format_RGB32)
            image.fill(0)
            p = QPainter(image)
            p.translate(0, -box.top())
            D.draw_row(p, row, box, see)
            D.draw_faces(p, row, box, see, now)
            p.end()
            pictures.append(bytes(image.constBits()))
        assert any(pictures[0])
        if row.kind != "group":
            assert pictures[0] != pictures[1]
    image = QImage(1130, 34, QImage.Format.Format_RGB32)
    p = QPainter(image)
    D.draw_names(p, QRectF(0, 0, 1130, 34), seen(1130, live))
    p.end()
    assert image.pixelColor(1, 1).name() == look.GROUND.lower()


def test_the_words_on_a_plate_stand_in_its_middle():
    """They stood a pixel low."""
    image = QImage(200, 60, QImage.Format.Format_RGB32)
    for mid in (30.0, 30.5):
        image.fill(QColor(look.GROUND))
        p = QPainter(image)
        D._loud(p, 20, mid, "NEEDS OK", "needs", 200)
        p.end()
        plate = [y for y in range(60) if image.pixelColor(14, y).name() == D.ALARM.lower()]
        words = [y for y in range(plate[0], plate[-1] + 1)
                 if any(image.pixelColor(x, y).green() > 150 for x in range(20, 90))]
        over, below = words[0] - plate[0], plate[-1] - words[-1]
        assert len(plate) == 22 and abs(over - below) <= 1


@pytest.mark.parametrize("room", [60, 90, 150, 220, 320, 480, 900])
def test_a_question_is_said_itself_beside_its_answers_cut_at_its_end_its_name_only_in_very_little_room(room):
    """However wide, never over its buttons; a cut one is told in full to the pointer."""
    line = L.Second("asks", LONG, who="import", short="Invoices", options=("Keep them apart", "Drop them"), session="ask")
    places = L.columns(1130, False, D.scale())
    buttons = sum(D.wide(option, D.SECOND_BOLD) + 24 for option in line.options) + 6
    start = places["title"].left + D.wide(line.who, D.SECOND_BOLD) + 9
    left, words, given = D.asked(line, places, start + buttons + room)
    assert left == start and given == room and D.wide(words, D.SECOND) <= room
    if room >= D.QUESTION_LEAST:
        assert words == LONG or (words.endswith("…") and LONG.startswith(words[:-1].rstrip()))
    else:
        assert words == "Invoices"


def test_the_pointer_is_told_a_question_that_is_cut_beside_its_answers():
    for width in WIDTHS:
        row, box = next((row, box) for row, box in boxes(everything(), width) if row.key == "ask")
        places = seen(width).columns
        _, words, room = D.asked(row.second, places, D.end_of(row, places))
        under = D.lines(row, box)[1]
        told, _ = D.hint(row, box, seen(width), QRectF(places["title"].left + 4, under, 1, 1).center())
        assert told == (LONG if words != LONG or D.wide(LONG, D.SECOND) > room else ""), width
