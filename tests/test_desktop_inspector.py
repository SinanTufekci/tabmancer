"""The right side of Space: the inspector (drawer.py, panelparts.py) in its order, Up next over it one line each
(spacecanvas.NextRows), and how the side panels glide (panelslide.py). The demo's names only."""

from __future__ import annotations

import importlib
import os
import time

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QObject, QPoint, QPointF, QRect, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from tabmancer import demo, shutdowns
from tabmancer.desktop import bitpet, bitspeech, drawer, frame, look, main, panelparts, panelslide
from tabmancer.desktop import spacecanvas as SC

look.fonts_for_offscreen()


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-inspector-tests"])


@pytest.fixture
def win(qapp, tmp_path, monkeypatch):
    for name in frame.DEMO_ENV:
        monkeypatch.setenv(name, os.environ.get(name, ""))
    live = demo.prepare(tmp_path)
    for module, name, value in demo.stand_ins(tmp_path, live, [].append):
        monkeypatch.setattr(module, name, value)
    monkeypatch.setattr(shutdowns, "open_at_shutdown", lambda listed, times: set())
    made = main.MainWindow(start=False, demo=True, workspace="canvas")
    made.canvas.set_motion("off")
    made.resize(1180, 720)
    made.show()
    made.poll()
    until(qapp, lambda: not made.waiting)
    yield made
    made.settle()
    made.close()
    made.deleteLater()
    qapp.processEvents()


def until(qapp, done, seconds: float = 20.0) -> None:
    end = time.monotonic() + seconds
    while not done() and time.monotonic() < end:
        qapp.processEvents()
        time.sleep(0.005)
    assert done()


def turns(qapp, count: int = 4) -> None:
    for _ in range(count):
        qapp.processEvents()


def titled(win, words: str) -> str:
    return next(s.session_id for s in win.snap.sessions.values() if words in (s.title or ""))


def member(win, name: str) -> str:
    return win.snap.team_states["shop"].sessions[name].session_id


def in_sight(win, part: QWidget) -> bool:
    hud = win.canvas.right_hud
    port = win.drawer.viewport()
    seen = QRect(port.mapTo(hud, QPoint(0, 0)), port.size())
    return part.isVisible() and seen.contains(QRect(part.mapTo(hud, QPoint(0, 0)), part.size()))


def test_in_a_small_window_the_head_what_it_wants_and_every_act_are_in_sight(qapp, win):
    side, hud = win.drawer, win.canvas.right_hud
    for team, key in (("", titled(win, "Summarise yesterday")), ("shop", member(win, "tests")), ("shop", member(win, "lead"))):
        win.pick_member(team, key)
        turns(qapp)
        assert win.canvas.activity_hud.rows.low and len(win.canvas.activity_hud.rows.items) == 4  # all four over it
        assert side.verticalScrollBar().value() == 0  # nothing of it has to be scrolled for
        assert [made.key for made in side.made] == [key for key, _ in side.offered] == [
            "Enter", "s", "p", "h", "f", *([] if team else ["x"])]  # an open one always shows
        for part in (side.face, side.name, side.status, side.want, *side.made):
            assert in_sight(win, part), part
        assert hud.reply_frame.isVisible() and hud.rect().contains(hud.reply_frame.geometry())
        assert not side.facts_heading.opened and not side.facts.isVisible()  # the details gave way first
        side.verticalScrollBar().setValue(60)
        win.refilter()
        turns(qapp)
        assert side.verticalScrollBar().value() == min(60, side.verticalScrollBar().maximum())  # a reading leaves it there



def test_the_messages_scroll_by_themselves_only_with_room_for_the_first_one(qapp, win):
    side = win.drawer
    alone, together = 0, 0
    for team, key in (("shop", member(win, "tests")), ("shop", member(win, "lead")), ("", titled(win, "Rate limiting"))):
        for height in range(640, 1000, 20):
            win.resize(1180, height)
            win.pick_member(team, key)
            turns(qapp)
            whole = side.talking.layout().heightForWidth(side.talk.viewport().width())
            if side.talk.height() >= whole:  # all of it is there: the panel scrolls, if anything does
                together += side.verticalScrollBar().maximum() > 0
                continue
            alone += 1
            assert side.verticalScrollBar().maximum() == 0 and side.talk.height() >= drawer.SOME_TALK
            if not side.history.isHidden():
                assert side.talk.height() >= side.history.y() + side.history.least(side.history.width())
    assert alone and together


def test_the_panel_settles_at_every_size(qapp, win):
    """The scroll bar that comes takes room, and its coming must not undo what brought it."""
    side = win.drawer
    alone = drawer.Drawer("#d97757")
    alone.faces = side.faces
    alone.show()
    keys = [member(win, "tests"), titled(win, "Compare three"), titled(win, "Rate limiting"), "team:shop"]
    fits: list[int] = []
    fit = alone.fit
    alone.fit = lambda: (fits.append(1), fit())[1]
    for key in keys:
        alone.resize(340, 500)
        alone.set(win.snap, key, None, dict.fromkeys(("Enter", "s", "p", "h", "f", "x", "c")), in_space=True)
        for width in (300, 311, 322, 344):
            for height in range(280, 800, 9):
                alone.resize(width, height)
                turns(qapp, 6)
                fits.clear()
                was = (alone.viewport().width(), alone.talk.height(), alone.facts_heading.opened, alone.per_row)
                turns(qapp, 4)
                assert not fits, (key, width, height)  # nothing asks for another round
                fit()
                turns(qapp, 2)
                assert was == (alone.viewport().width(), alone.talk.height(), alone.facts_heading.opened,
                               alone.per_row), (key, width, height)
    alone.close()
    alone.deleteLater()


def test_the_panel_says_what_the_ok_is_for_over_its_last_words(qapp, win):
    side, key = win.drawer, member(win, "tests")
    win.snap.sessions[key].last_action, win.snap.sessions[key].ran = "Try the payment page", ("Try the payment page", "npx playwright test")
    win.pick_member("shop", key)
    turns(qapp)
    assert side.want_head.text() == "NEEDS YOUR OK" and side.want_now.words == "Try the payment page: npx playwright test"
    assert side.want_head.y() < side.want_now.y() < side.want_to.y() < side.want_last.y()  # whom its words went to: right over them


def test_the_panel_says_whose_it_is_then_what_it_wants_then_the_acts_then_the_rest(qapp, win):
    win.resize(1660, 962)  # the inbox's line takes 42 of it
    side = win.drawer
    win.snap.sessions[member(win, "tests")].context = 900_000
    win.pick_member("shop", member(win, "tests"))
    turns(qapp)
    tops = [part.mapTo(side.widget(), QPoint(0, 0)).y() for part in
            (side.name, side.model, side.want, side.buttons, side.history, side.facts_heading, side.facts)]
    assert tops == sorted(tops) and len(set(tops)) == len(tops)
    assert side.want_head.text() == "NEEDS YOUR OK" and side.want_to.words.startswith("to lead, ")
    assert "Stripe test key" in side.want_last.words
    assert "90%" in side.context.text() and side.full.share == pytest.approx(0.90, abs=0.01)
    assert "/compact" in side.hint.words  # what a full context costs is not folded away with the details
    assert "work on tests" in side.before.text() and "On it." in side.before.text()  # nothing said is lost
    assert {fact.name for fact in side.facts.facts} >= {"Folder", "Git", "Started", "Last active", "Tokens"}
    assert not {fact.name for fact in side.facts.facts} & {"Team", "Model", "Context"}  # said once, in the head
    side.facts_heading.click()
    assert not side.facts.isVisible()
    win.refilter()  # folded by hand: so it stays over a reading
    assert not side.facts.isVisible()


def test_the_details_stay_open_wherever_there_is_room(qapp, win):
    win.resize(1660, 962)  # the inbox's line takes 42 of it
    lone = [titled(win, words) for words in ("Summarise yesterday", "Rate limiting")]
    for team, key in (("shop", member(win, "tests")), *(("", key) for key in lone), ("shop", member(win, "lead")),
                      *(("", key) for key in reversed(lone))):  # whichever was shown before it
        win.pick_member(team, key)
        turns(qapp)
        side = win.drawer
        assert side.facts_heading.opened and side.facts.isVisible() and side.verticalScrollBar().maximum() == 0


def test_a_reply_cut_over_the_acts_is_whole_among_what_was_said(qapp, win):
    side = win.drawer
    sid = titled(win, "Rate limiting")
    win.snap.sessions[sid].last_reply = " ".join(f"word{n}" for n in range(90))
    win.pick_member("", sid)
    turns(qapp)
    assert side.want_head.text() == "IT SAID, AND WAITS" and side.want_last.is_cut
    assert "word89" in side.want_last.toolTip() and "word89" in side.before.text()
    win.snap.sessions[sid].last_reply = "Done."
    win.show_pick(sid)
    assert "Done." not in side.before.text() and side.want_last.words == "Done."


def test_the_question_a_long_reply_ends_with_is_over_its_first_lines(qapp, win):
    side, sid = win.drawer, titled(win, "Rate limiting")
    session = win.snap.sessions[sid]
    asks = "Shall I open a pull request?"

    def shown(reply, closing):
        session.last_reply, session.closing = reply, closing
        win.show_pick(sid)
        turns(qapp)
        return side.want_now.words, side.want_last.words.startswith("word0")

    win.pick_member("", sid)
    long = " ".join(f"word{n}" for n in range(90))
    assert shown(f"{long} {asks}", asks) == (asks, True)
    assert not side.want_now.isHidden() and side.want_now.y() < side.want_last.y()
    assert "word89" in side.before.text()  # the whole of it is still among what was said
    assert shown(f"word0. {asks}", asks) == ("", True) and asks in side.want_last.text()  # it is among the lines: said once
    assert shown(long, "word0 word1.") == ("", True)  # it ends with no question
    session.live_state = "busy"  # it went on: that question is over
    next(view for view in win.snap.view.sessions if view.id == sid).tone = "working"
    assert shown(f"{long} {asks}", asks)[0] != asks


def test_a_teams_panel_keeps_delete_apart_and_quiet(qapp, win):
    side = win.drawer
    win.pick_team("shop")
    turns(qapp)
    assert [line.face.name for line in side.crew.lines] == [m.name for m in win.snap.view.teams[0].members]
    assert [line.face.name for line in side.askers.lines] == ["tests"] and "Stripe" in side.askers.lines[0].wants
    last = side.made[-1]
    assert last.key == "Del" and last.quiet and all(not made.quiet for made in side.made[:-1])
    assert last.y() >= max(made.geometry().bottom() for made in side.made[:-1])
    assert last.isEnabled() and last.font().pointSizeF() < side.made[0].font().pointSizeF()
    assert "opus 5.6" in side.crew.lines[0].facts
    assert "context " in side.crew.lines[0].whole  # the whole of it on hover
    pressed: list[str] = []
    side.act.disconnect(win.run_key)
    side.act.connect(pressed.append)
    for made in side.made:
        QTest.mouseClick(made, Qt.MouseButton.LeftButton)
    assert pressed == [key for key, _ in side.offered]


def test_a_state_has_one_colour_over_space_and_beside_the_list(qapp, win):
    side = win.drawer
    win.pick_member("", titled(win, "Rate limiting"))
    turns(qapp)
    assert side.status.parts[0] == ("waiting for you", look.GREEN) and side.face.rings
    win.canvas.set_mode("list")
    assert side.status.parts[0] == ("waiting for you", look.GREEN) and not side.face.rings
    win.canvas.set_mode("space")
    win.pick_member("shop", member(win, "tests"))
    assert set(side.history.lanes.faces) >= {"lead", "tests"}  # over Space: its members' faces
    tint = side.history.lanes.faces["lead"].tint
    assert side.history.lanes.colours["lead"] == tint == side.history.lanes.colours["tests"]
    win.canvas.set_mode("list")
    assert not side.history.lanes.faces


def test_up_next_stands_over_the_inspector_with_the_picked_one_marked(qapp, win):
    up, right = win.canvas.activity_hud, win.canvas.right_hud
    tall = up.height()
    assert not up.rows.low and all(item.face is not None for item in up.rows.items)
    win.pick_member("shop", member(win, "api"))
    turns(qapp)
    assert up.isVisible() and up.height() < tall and up.rows.at == "shop"  # its team's row
    assert up.geometry().bottom() < right.y() and up.width() == right.width()
    row = next(k for k, item in enumerate(up.rows.items) if item.key == titled(win, "Rate limiting"))
    QTest.mouseClick(up.rows, Qt.MouseButton.LeftButton, pos=QPoint(60, row * up.rows.row + 8))
    turns(qapp)
    assert win.drawer.key == up.rows.at == up.rows.items[row].key  # a step from one to the next
    up.fold_btn.click()
    turns(qapp)
    assert up.pill.isVisible() and not up.expanded.isVisible() and right.y() == up.geometry().bottom() + 9
    up.pill.click()
    win.canvas.close_preview()
    turns(qapp)
    assert not up.rows.low and up.height() == tall


def test_up_next_says_how_many_more_want_something(qapp):
    hud = SC.ActivityHud("#d97757")
    items = [SC.ActivityItem(f"s{n}", f"name{n}", "limit · a title", look.AMBER, "2h") for n in range(4)]
    hud.set_items(items, ["docs-site", "web-app"])
    assert hud.badge.text() == "6" and hud.more_btn.text() == "+2 more" and "docs-site, web-app" in hud.more_btn.toolTip()
    asked: list[bool] = []
    hud.more_requested.connect(lambda: asked.append(True))
    hud.more_btn.click()
    assert asked == [True]
    hud.set_items(items)
    assert hud.more_btn.isHidden() and hud.badge.text() == "4"
    hud.deleteLater()


def test_too_low_for_both_up_next_folds_to_its_button_until_it_is_clicked(qapp, win):
    up, canvas = win.canvas.activity_hud, win.canvas
    win.pick_member("", titled(win, "Rate limiting"))
    canvas.resize(1180, 600)
    canvas.layout_huds()
    assert up.folded and not up.collapsed and up.pill.isVisibleTo(canvas)
    up.pill.click()
    assert not up.folded and up.expanded.isVisibleTo(canvas)
    canvas.close_preview()
    assert not up.folded and not up.insists and not up.collapsed  # nothing of that is kept


def test_send_lights_up_when_there_are_words_and_they_stay(qapp, win):
    hud, key = win.canvas.right_hud, titled(win, "Rate limiting")
    win.pick_member("", key)
    accent = win.accent
    assert accent not in hud.send_btn.styleSheet()
    hud.reply_input.setText("half a thought")
    assert accent in hud.send_btn.styleSheet()
    win.refilter()
    win.pick_member("", key)
    win.canvas.close_preview()
    win.pick_member("", key)
    assert hud.reply_input.text() == "half a thought"
    hud.reply_input.clear()
    assert accent not in hud.send_btn.styleSheet()


def test_words_written_to_one_session_are_never_sent_to_another(qapp, win, monkeypatch):
    hud, box = win.canvas.right_hud, win.canvas.right_hud.reply_input
    tests, api, lone = member(win, "tests"), member(win, "api"), titled(win, "Rate limiting")
    monkeypatch.setattr(win, "demo", False)
    monkeypatch.setattr(win, "_bus_member", lambda sid: ("shop", {tests: "tests", api: "api"}.get(sid, "lead")))
    sent: list[tuple[str, str]] = []
    monkeypatch.setattr(main.teambus, "send", lambda team, who, to, words, **more: sent.append((to, words)))
    win.pick_member("shop", tests)
    box.setText("use the test key")
    for team, key in (("shop", api), ("", lone)):
        win.pick_member(team, key)
        assert box.text() == ""
        QTest.keyClick(box, Qt.Key.Key_Return)
    win.pick_team("shop")
    assert box.text() == "" and sent == []  # a team's card is one of its own, though its lead reads it
    box.setText("to the lead")
    win.canvas.close_preview()
    win.pick_member("shop", tests)
    assert box.text() == "use the test key"  # with its own session again
    QTest.keyClick(box, Qt.Key.Key_Return)
    assert sent == [("tests", "use the test key")] and box.text() == ""
    win.pick_team("shop")
    assert box.text() == "to the lead"
    QTest.keyClick(box, Qt.Key.Key_Return)
    assert sent[1:] == [("lead", "to the lead")]
    win.pick_member("shop", tests)
    win.pick_team("shop")
    assert box.text() == "" and hud.drafts == {}  # sent: nothing of it is kept


def test_the_reply_goes_to_the_card_the_box_names_even_when_the_pick_has_moved(qapp, win, monkeypatch):
    tests, sent = member(win, "tests"), []
    monkeypatch.setattr(win, "demo", False)
    monkeypatch.setattr(win, "_bus_member", lambda sid: ("shop", "tests") if sid == tests else ("shop", "another"))
    monkeypatch.setattr(main.teambus, "send", lambda team, who, to, words, **more: sent.append(to))
    win.pick_member("shop", tests)
    monkeypatch.setattr(win, "picked_now", lambda: member(win, "api"))
    win.canvas.right_hud.reply_input.setText("go on")
    QTest.keyClick(win.canvas.right_hud.reply_input, Qt.Key.Key_Return)
    assert sent == ["tests"]


def test_opened_by_its_key_the_box_is_the_picked_ones(qapp, win):
    win.canvas.set_mode("list")
    win.pick_member("shop", member(win, "tests"))
    win.canvas.right_hud.reply_input.setText("for tests")
    win.canvas.close_preview()
    lone = titled(win, "Compare three")
    win.table.show_key(lone)
    turns(qapp)
    win.expand()
    hud = win.canvas.right_hud
    assert win.canvas.preview_open and win.drawer.key == hud.key == lone
    assert hud.reply_input.text() == "" and "ml-experiments" in hud.reply_input.placeholderText()


def test_refused_words_stay_in_the_box(qapp, win, monkeypatch):
    key = titled(win, "Compare three")
    win.pick_member("", key)
    monkeypatch.setattr(main.prompting, "refusal", lambda session: "not now")
    win.canvas.right_hud.reply_input.setText("try again")
    QTest.keyClick(win.canvas.right_hud.reply_input, Qt.Key.Key_Return)
    assert win.canvas.right_hud.reply_input.text() == "try again"


class Heard(QObject):
    """The resizes a widget gets."""

    def __init__(self) -> None:
        super().__init__()
        self.sizes = 0

    def eventFilter(self, watched, event) -> bool:
        self.sizes += event.type() == QEvent.Type.Resize
        return False


def test_the_panels_glide_in_and_out_and_only_move(qapp, win):
    canvas, key = win.canvas, titled(win, "Rate limiting")
    canvas.set_motion("full")
    slide, up = canvas.slides[canvas.right_hud], canvas.slides[canvas.activity_hud]
    was = canvas.activity_hud.x()
    win.pick_member("", key)
    assert canvas.right_hud.isVisible() and canvas.right_hud.x() >= canvas.width() - 1  # from the edge
    assert abs(canvas.activity_hud.x() - was) <= 1  # Up next from where its left edge was
    turns(qapp, 1)
    heard = Heard()
    for part in (canvas.right_hud, win.drawer, win.drawer.widget()):
        part.installEventFilter(heard)
    canvas.right_hud.reply_input.setText("on its way")
    until(qapp, lambda: slide.off < 120)
    if slide.moving:  # a click on the way hits what is seen there
        button = win.drawer.made[0]
        assert canvas.childAt(button.mapTo(canvas, QPoint(20, 10))) is button
    until(qapp, lambda: not slide.moving and not up.moving)
    assert canvas.right_hud.geometry() == slide.at and slide.at.right() == canvas.width() - SC.MARGIN - 1
    assert heard.sizes == 0  # nothing laid out again on the way
    canvas.close_preview()
    assert not canvas.preview_open and canvas.right_hud.isVisible() and slide.leaving
    win.pick_member("", key)  # picked again on its way out: back in, from where it was
    assert not slide.leaving
    until(qapp, lambda: not slide.moving)
    assert canvas.right_hud.isVisible() and canvas.right_hud.reply_input.text() == "on its way"
    canvas.close_preview()
    until(qapp, lambda: canvas.right_hud.isHidden())
    assert not slide.moving and slide.off == 0.0


@pytest.mark.parametrize("motion", ["calm", "off"])
def test_with_less_motion_a_panel_is_there_or_gone_at_once(qapp, win, motion):
    canvas = win.canvas
    canvas.set_motion(motion)
    win.pick_member("", titled(win, "Rate limiting"))
    slide = canvas.slides[canvas.right_hud]
    assert not slide.moving and canvas.right_hud.geometry() == slide.at and canvas.right_hud.isVisible()
    canvas.close_preview()
    assert canvas.right_hud.isHidden() and not slide.moving


def test_a_resize_on_the_way_moves_where_a_panel_ends(qapp):
    host = QWidget()
    host.resize(600, 400)
    panel = QWidget(host)
    panel.hide()
    slide = panelslide.Slide(panel, 1)
    slide.motion = "full"
    host.show()
    slide.put(QRect(400, 20, 180, 300))
    slide.come()
    assert panel.x() == 400 + 180 + panelslide.AIR
    slide.put(QRect(300, 20, 180, 340))
    until(qapp, lambda: not slide.moving)
    assert panel.geometry() == QRect(300, 20, 180, 340)
    host.close()
    host.deleteLater()


def test_facts_stand_two_beside_each_other_and_are_copied_whole(qapp):
    facts = panelparts.Facts()
    long = "C:/dev/" + "a-folder-with-a-long-name/" * 6
    facts.set(drawer.facts_of([("Folder", long), ("Team", "shop"), ("Git", "clean"), ("Started", "24 Dec 22:55"),
                               ("Opens as", "resume"), ("", "claude --resume abc")]))
    facts.resize(340, facts.heightForWidth(340))
    boxes = {fact.name: box for fact, box in facts.boxes(340)}
    assert boxes["Folder"].width() == 340 and "Team" not in boxes
    assert boxes["Git"].top() == boxes["Started"].top() and boxes["Git"].right() < boxes["Started"].left()
    assert boxes[""].top() >= boxes["Opens as"].bottom()
    assert facts.tip_at(boxes["Folder"].center()) == long and facts.tip_at(boxes["Git"].center()) == ""
    facts.menu_at(QPointF(boxes["Folder"].center())).actions()[0].trigger()
    assert QApplication.clipboard().text() == long
    facts.deleteLater()


def test_words_are_cut_to_their_lines_and_say_themselves_whole():
    font = look.ui_font(9)
    whole, cut = panelparts.lines_of("three short words", font, 400, 2)
    assert whole == ["three short words"] and not cut
    lines, cut = panelparts.lines_of("word " * 80, font, 200, 2)
    assert len(lines) == 2 and cut and lines[-1].endswith("…")
    assert panelparts.lines_of("", font, 200, 2) == ([], False)


def test_bits_words_do_not_cover_the_bar_they_are_about(qapp, win):
    pet = win.pet
    bars = [win.findChild(QWidget, name) for name in bitspeech.TOP_BARS]
    assert all(bar is not None and bar.isVisible() for bar in bars)
    bars = [QRect(bar.mapTo(win, QPoint(0, 0)), bar.size()) for bar in bars]
    edge = max(bar.bottom() for bar in bars) + 1
    for x in (4, *range(50, win.width() - bitpet.SPRITE_W, 50)):  # Bit up close under them, all across the window
        for y in (edge + 4, edge + 20):
            at = QRect(x, y, bitpet.SPRITE_W, bitpet.SPRITE_H)
            pet.stage.speech.hush()
            pet.stage.speech.gone = float("-inf")  # words of their own at each: it stays at its side as long as they are there
            pet.stage.speak("Hi! 2 were open when you shut down.", look.TEXT, at)
            said = pet.stage.speech.stands
            assert win.rect().contains(said) and not said.intersects(at)
            assert not any(said.intersects(bar) for bar in bars), (x, y)
    pet.stage.speech.hush()
    pet.stage.speech.gone = float("-inf")
    pet.stage.speak("Hello", look.TEXT, at.translated(0, 300))
    assert pet.stage.speech.stands.bottom() < at.top() + 300  # elsewhere: over Bit as ever
