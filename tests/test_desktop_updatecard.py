"""The update's card (updatecard.py): what it says at each stage, where it stands, and Bit in it or on it."""

from __future__ import annotations

import os
import time

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):
    import importlib

    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import shiboken6
from PySide6.QtCore import QPoint, QRect
from PySide6.QtWidgets import QApplication, QDialog, QLineEdit, QMainWindow, QWidget

from tabmancer import updates, updating, whatsnew
from tabmancer.desktop import bitpet, frame, house, look, main, teamgraph, updatecard

NEWS = ("Teams keep their places.", "Bit helps with the update.")
BY_HAND = 'uv tool install --force "tabmancer[desktop]"'


def now(stage: str, **more) -> updating.Progress:
    return updating.Progress(stage, "9.9.9", **more)


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-tests"])


@pytest.fixture(autouse=True)
def quiet(monkeypatch, tmp_path):
    """Nothing is upgraded, no page opened, no animation waited for."""
    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path / "cfg"))
    monkeypatch.setattr(updates, "upgrade_argv", lambda: ["uv", "tool", "upgrade", "tabmancer"])
    monkeypatch.setattr(updating.Updater, "start", lambda self: setattr(self, "progress", now("preparing", can_cancel=True)))
    monkeypatch.setattr(teamgraph, "motion", lambda: "calm")


@pytest.fixture
def window(qapp):
    made = []
    with frame.made_up_world(True):
        def make(width=1500, height=900, workspace="canvas"):
            shown = main.MainWindow(start=False, demo=True, workspace=workspace)
            made.append(shown)
            shown.resize(width, height)
            shown.show()
            shown.poll()
            deadline = time.monotonic() + 20
            while (shown.waiting or shown.loading is not None) and time.monotonic() < deadline:
                qapp.processEvents()
                time.sleep(0.01)
            assert shown.loading is None
            return shown

        yield make
        for shown in made:
            shown.settle()
            shown.close()
            shown.deleteLater()
        qapp.processEvents()


def until(qapp, so, what: str, seconds: float = 20.0) -> None:
    """The window puts the card in its place on a turn of the event loop after a panel moved (Stage.later). Which turn is
    Qt's affair: one as a rule, two now and then, more on a busy runner (seen on CI)."""
    end = time.monotonic() + seconds
    while not so():
        assert time.monotonic() < end, what
        qapp.processEvents()
        time.sleep(0.005)


def test_what_it_says_at_each_stage():
    def said(stage, **more):
        return updatecard.telling(now(stage, **more), "the command")

    offer = said("")
    assert offer.title == "tabmancer 9.9.9 is out" and offer.buttons == ("Update", "What is new", "Later")
    by_hand = updatecard.telling(now(""), "pip install -U tabmancer", can=False)
    assert by_hand.buttons[0] == "Copy" and by_hand.command == "pip install -U tabmancer"
    assert said("preparing", can_cancel=True).beside == ("Hide", "Cancel")
    ready = said("ready", can_cancel=True, news=NEWS)
    assert ready.title == "9.9.9 is ready" and ready.buttons[0] == "Restart now" and not ready.lines
    assert said("ready").title == "9.9.9 is in place"  # pip and pipx put it there first
    waiting = updatecard.telling(now("ready", can_cancel=True), "the command", waits="It waits for this.")
    assert waiting.under == "It waits for this." and waiting.buttons == ready.buttons
    assert said("swapping", asked=True).beside == () and said("swapping").beside == ("Hide",)
    early = said("failed", why="no network")
    assert early.why == "no network" and not early.command and "Nothing was changed" in early.under
    assert early.buttons == ("Try again", "Later")
    fixed = said("failed", why="installed as one version", command=BY_HAND)  # trying again would not help
    assert fixed.command == BY_HAND and fixed.buttons == ("Copy", "Later")
    late = said("failed", why="denied", command=BY_HAND, touched=True)
    assert "could not be put in place" in late.title and "Nothing was changed" not in late.under
    assert late.buttons == ("Copy", "Later")
    assert "Nothing was changed" in said("cancelled").under and said("cancelled").buttons == offer.buttons


def test_what_is_downloaded_is_told_in_few_words():
    part = updating.Part
    few = updatecard.small_ones((part("tabmancer", 1.0, True), part("pyside6-essentials", 78.0), part("shiboken6", 0.5, True),
                                 part("textual", 2.0), part("rich", 0.3, True)))
    assert few == (part("tabmancer", 1.0, True), part("Qt", 78.5), part("2 small ones", 2.3))
    assert updatecard.small_ones((part("textual", 2.0),)) == (part("textual", 2.0),)


def test_what_is_here_is_ticked_off_in_the_words_shown_now(qapp):
    """Told twice in one turn of the event loop: the words before are still there, on their way out."""
    host = QWidget()
    host.resize(340, 700)
    card = updatecard.UpdateCard(host, look.ACCENT, updating.Updater("9.9.9", lambda _now: None), motion="off")
    card.place(328, 688)
    qt = updating.Part("shiboken6", 78.0)
    card.open()
    card.tell(now("preparing", can_cancel=True, parts=(qt,)))
    card.tell(now("preparing", parts=(qt,)))  # past calling off: other buttons, other words
    card.tell(now("preparing", parts=(updating.Part("shiboken6", 78.0, True),)))
    assert card.words.findChild(updatecard.Parts).parts[0].done
    host.deleteLater()


def test_its_buttons_and_how_far_up_it_grows(qapp):
    host = QWidget()
    host.resize(340, 700)
    updater = updating.Updater("9.9.9", lambda _now: None)
    asked, called, closed = [], [], []
    updater.cancel = lambda: called.append(True)
    card = updatecard.UpdateCard(host, look.ACCENT, updater, command="the command", motion="off")
    card.restart.connect(lambda: asked.append(True))
    card.closed.connect(lambda: closed.append(True))
    card.place(328, 688)
    card.open()
    host.show()
    assert card.geometry().bottom() == 687 and card.scene is None
    card.buttons["Update"].click()
    assert card.now.stage == "preparing" and card.scene is not None  # Bit is in it now
    card.buttons["Cancel"].click()
    assert called == [True]
    card.tell(now("ready", news=NEWS))
    short = card.height()
    card.buttons["What is new"].click()
    assert card.height() > short and card.geometry().bottom() == 687  # upwards
    card.buttons["Restart now"].click()
    assert asked == [True]
    card.tell(now("swapping", asked=True))
    assert not card.buttons
    card.put_away()
    assert not closed  # not in these seconds
    card.tell(now("failed", why="denied", command=BY_HAND, touched=True, asked=True))
    card.buttons["Copy"].click()
    assert QApplication.clipboard().text() == BY_HAND
    assert not card.grab().isNull()
    card.place(328, 688, 500)
    assert card.scene is None  # no room for it: the words alone
    card.buttons["Later"].click()
    assert closed == [True] and not card.isVisible()
    host.deleteLater()


def test_called_off_bit_gets_its_old_parts_back_and_is_out_of_the_card(qapp):
    parent = QWidget()
    parent.resize(900, 700)
    card = updatecard.UpdateCard(parent, "#d97757", motion="full")
    card.open()
    card.tell(now("preparing", parts=(updating.Part("tabmancer", 1.0, True),), can_cancel=True))
    scene = card.scene
    for _ in range(120):
        scene.move(1 / 30)
    assert "chest" in scene.fitted
    card.tell(now("cancelled"))
    assert card.scene is scene
    for _ in range(300):
        if card.scene is None:
            break
        scene.move(1 / 30)
    assert card.scene is None and not scene.fitted
    card.open()
    assert card.scene is None  # called off a while ago: nothing to see again
    calm = updatecard.UpdateCard(parent, "#d97757", motion="calm")
    calm.tell(now("preparing"))
    assert calm.scene is not None
    calm.tell(now("cancelled"))
    assert calm.scene is None
    parent.deleteLater()


def test_it_stands_on_the_bar_under_the_right_column_and_beside_the_preview(qapp, window):
    shown = window()
    shown.show_update("9.9.9", "the command")
    shown.update_held = True  # it waits for 'Restart now'
    card, canvas = shown._update_card, shown.canvas
    column = canvas.activity_hud.geometry()
    assert (card.geometry().left(), card.geometry().right()) == (column.left(), column.right())
    assert card.geometry().bottom() < canvas.zoom_hud.y() and card.y() > column.bottom()
    canvas.open_preview()
    until(qapp, lambda: card.geometry().right() < canvas.right_hud.x(), "the card stands over the preview")
    canvas.close_preview()
    canvas.set_mode("list")
    until(qapp, lambda: card.geometry().right() > canvas.right_hud.x() and card.top == card.floor, "the card has not gone to the list's corner")
    shown.update_told(now("ready"))
    assert card.scene is None  # over the table's rows: the words alone


def test_the_windows_bit_is_out_of_sight_while_it_is_in_the_card(qapp, window):
    shown = window()
    shown.show_update("9.9.9", "the command")
    shown.update_held = True  # it waits for 'Restart now'
    card, pet = shown._update_card, shown.pet
    assert [floor[0] for floor in shown.canvas_extra_floors()] == [card.objectName()]
    shown.update_told(now("ready"))
    assert card.scene is not None and not pet.isVisible() and shown.canvas_extra_floors() == []
    shown.say("Something to say.", 5)
    speech = pet.stage.speech
    assert speech.isVisible() and speech.stands.bottom() <= card.y() + 1  # over the card
    shown.bit_reacts("alert", next(iter(shown.snap.sessions)))
    assert card.scene is None and pet.isVisible() and pet.seat is None  # it goes there
    shown.update_told(now("restart_waits"))
    assert card.scene is not None and not pet.isVisible()
    shown.back()  # Esc
    assert shown._update_card is None and pet.isVisible() and pet.seat is None and not shown.closed


def test_the_inbox_leaves_it_the_room_for_its_scene_and_has_it_back(qapp, window):
    from tabmancer import inbox

    shown = window()
    canvas, hud = shown.canvas, shown.canvas.inbox_hud
    for k in range(14):
        inbox.leave(f"Which of the two shall it be, number {k}?", session_id=f"alone-{k:02}", who="lead")  # one by one: a team's are one row
    shown.inbox.refresh(shown.snap)
    was = hud.geometry()
    shown.show_update("9.9.9", "the command")
    shown.update_held = True  # it waits for 'Restart now'
    card = shown._update_card
    offered = hud.height()
    assert card.scene is None and offered < was.height() and hud.geometry().bottom() < card.y()
    shown.update_told(now("ready"))
    assert card.scene is not None and hud.isVisible() and hud.height() < offered and hud.geometry().bottom() < card.y()
    canvas.open_preview()  # the card goes beside it: nothing to leave
    until(qapp, lambda: card.geometry().right() < canvas.right_hud.x(), "the card stands over the preview")
    canvas.close_preview()
    until(qapp, lambda: card.geometry().right() > canvas.right_hud.x(), "the card has not come back")
    until(qapp, lambda: hud.geometry().bottom() < card.y(), "the inbox lies over the card")
    card.put_away()
    assert hud.geometry() == was


def test_put_away_it_comes_back_when_it_is_ready_and_when_asked(qapp, window, monkeypatch):
    shown = window()
    with monkeypatch.context() as patched:  # undone while the demo's world is up, or its stand-in outlives it (conftest)
        patched.setattr(updates, "check_now", lambda: pytest.fail("PyPI asked, with an update under way"))
        shown.show_update("9.9.9", "the command")
        shown.update_held = True  # it waits for 'Restart now'
        shown._update_card.buttons["Update"].click()
        shown._update_card.buttons["Hide"].click()
        assert shown._update_card is None
        shown.update_told(now("trying"))
        assert shown._update_card is None
        shown.updater.progress = now("ready", news=NEWS)
        shown.update_told(shown.updater.progress)
        assert shown._update_card.telling().title == "9.9.9 is in place"
        shown._update_card.buttons["Later"].click()
        assert "9.9.9" in shown.update_action.text()
        shown.check_updates_now()
        assert shown._update_card.now.stage == "ready"


def test_restart_now_goes_through_the_window(qapp, window, monkeypatch):
    placed = []
    shown = window()
    monkeypatch.setattr(shown, "quit_key", lambda: placed.append(shown.reopening))

    def restart(close):
        shown.updater.progress = now("swapping", asked=True)
        close()

    shown.show_update("9.9.9", "the command")
    shown.update_held = True  # it waits for 'Restart now'
    shown.updater.restart = restart
    shown.update_told(now("ready"))
    shown._update_card.buttons["Restart now"].click()
    assert placed == [True] and shown._update_card.now.stage == "swapping"
    shown.reopening = False


def test_a_versions_first_start_tells_what_is_new_before_what_is_newer(qapp, window, monkeypatch):
    asked = []
    monkeypatch.setattr(whatsnew, "first_start", lambda: asked.append("first") or ("9.9.8", NEWS))
    shown = window()
    monkeypatch.setattr(shown.front, "check_updates", lambda: asked.append("PyPI"))
    monkeypatch.setattr(shown.engine, "started", lambda: None)
    monkeypatch.setattr(shown.engine, "update_due", lambda: None)
    monkeypatch.setattr(shown, "every", lambda *_: None)
    monkeypatch.setattr(shown, "demo", False)
    shown.front.start_acting()
    monkeypatch.setattr(shown, "demo", True)
    assert asked == ["first", "PyPI"] and shown.new_here == ("9.9.8", NEWS)
    shown._pending_update = ("9.9.9", "the command")
    shown.bit_landed()
    card = shown._update_card
    assert card.telling().title == "New in 9.9.8" and card.telling().lines == NEWS and card.scene is None
    card.buttons["Got it"].click()
    assert shown._update_card.telling().title == "tabmancer 9.9.9 is out"


def test_let_out_of_the_card_bit_stands_on_its_edge_wherever_it_was(qapp, window):
    shown = window()
    shown.show_update("9.9.9", "the command")
    shown.update_held = True  # it waits for 'Restart now'
    card, life = shown._update_card, shown.pet.life
    life.set_ledges(shown.pet.ledges())
    life.put_on("window", 0.1)
    life.hop_to((200.0, 100.0), "canvas-activity-hud")  # Update is pressed while it is in the air
    shown.update_told(now("ready", news=NEWS))
    card.buttons["What is new"].click()  # taller than it was
    card.fold()
    assert life.on == card.objectName() and life.resting()
    shown.pet.refloor()
    assert abs(shown.pet.at.bottom() + 1 - card.y()) <= 3


def test_let_go_behind_the_card_bit_comes_up_onto_it(qapp, window):
    shown = window()
    shown.show_update("9.9.9", "the command")
    card, pet = shown._update_card, shown.pet
    floors = {ledge.name: ledge for ledge in pet.ledges()}
    edge = floors[card.objectName()]
    under = floors.get("canvas-zoom-hud")  # the bar under it: only as far as Bit is not behind the card there
    assert under is None or under.right + bitpet.SPRITE_W / bitpet.OCTANT <= edge.left + 1e-6
    assert floors.keys() & {"canvas-activity-hud", "canvas-bottom-hud"}  # wide letters: the card may cover one
    pet.life.set_ledges(floors.values())
    middle = (edge.left + edge.right) / 2
    assert pet.life.under(middle, edge.y + edge.deep - 1) is edge
    assert pet.life.under(middle, edge.y - 40) is edge
    assert pet.life.under(edge.left - 60, edge.y + 5) is not edge
    pet.life.x, pet.life.y, pet.life.on = middle, edge.y + 10, None
    pet.life.drop_down()
    for _ in range(400):
        if pet.life.on:
            break
        pet.life.advance(*pet.room())
    assert pet.life.on == card.objectName()
    card.put_away()
    whole = next(ledge for ledge in pet.ledges() if ledge.name == "canvas-zoom-hud")
    assert whole.right > edge.left  # all of it again


def test_with_bit_away_the_card_is_words_only(qapp, window):
    bitpet.save_way("pixels")
    shown = window()
    shown.show_update("9.9.9", "the command")
    shown.update_held = True  # it waits for 'Restart now'
    shown.update_told(now("ready"))
    assert shown._update_card.scene is not None
    shown.pet.way = "away"
    shown.motion_changed()
    assert shown._update_card.scene is None
    shown.pet.refloor()
    assert shown.pet.at.isNull()  # no Bit anywhere, not falling behind it either
    shown.update_told(now("failed", why="denied"))
    assert shown._update_card.scene is None and shown.pet.at.isNull()


def test_bits_words_are_over_its_seat_only_while_it_has_one(qapp, window):
    shown = window()
    pet, speech = shown.pet, shown.pet.stage.speech
    pet.say("Hello.")
    assert speech.isVisible()
    pet.hide()
    assert not speech.isVisible()  # hidden, with no seat: as ever
    pet.seat = shown.canvas.bottom_hud.geometry()
    pet.speak()
    assert speech.isVisible() and abs(speech.geometry().center().x() - pet.seat.center().x()) < 6
    pet.seat = None
    pet.show()


def test_bits_words_are_not_under_the_card(qapp, window):
    shown = window(1200, 800)
    shown.open_update_card(("9.9.9", NEWS))
    pet, card = shown.pet, shown._update_card
    qapp.processEvents()
    for beside in (70, 50, 30):  # Bit so far left of the card
        spot = card.geometry().bottomLeft()
        at = QRect(spot.x() - beside, spot.y() - 40, bitpet.SPRITE_W, bitpet.SPRITE_H)
        pet.stage.speak("Nothing here yet. Start one and it shows up here.", look.TEXT, at)
        said = pet.stage.speech.stands
        assert not said.intersects(card.geometry())
        if at.center().x() < card.x():  # still over Bit; with half of it behind the card: beside it
            assert said.left() <= at.center().x() <= said.right() and said.bottom() < at.top()
    pet.stage.speak("Hello", look.TEXT, at.translated(-300, 0))
    assert abs(pet.stage.speech.geometry().center().x() - at.center().x() + 300) <= 2  # clear of it: over Bit as ever


def test_with_several_needing_you_in_space_bit_goes_up_to_one_and_says_how_many(qapp, window):
    shown = window()
    heads = [n.session for n in shown.teams.space.space.alive() if n.session and shown.canvas_spot_beside(n.session, bitpet.GUEST)]
    assert shown.in_canvas_space() and len(heads) > 1
    pet = shown.pet
    pet.set_motion("full")
    pet.wanting = heads[:2]
    shown.bit_reacts("alert", heads[1])
    assert pet.speech[0] == f"2 need you, {shown.teams.space.name_of(heads[0])} the longest"
    pet.aim()
    assert (pet.visited, pet.life.visiting) == (heads[0], "call")
    shown.pet.pause()


def test_one_bit_at_a_time_a_small_window_has_it_and_gives_it_back(qapp, window):
    shown = window()
    pet, small = shown.pet, house.House(shown, "Something small", bit="idle")
    assert pet.isVisible()
    small.show()
    assert not pet.isVisible() and pet.at.isNull()
    shown.pet.lend("update")
    small.hide()
    assert not pet.isVisible()  # the update's card has it still
    pet.give_back("update")
    assert pet.isVisible() and not pet.lent
    small.show()
    shown.update_told(now("ready"))
    small.hide()
    assert (shown._update_card.scene is not None) != pet.isVisible()  # here, or in the card
    small.deleteLater()


def test_told_while_bit_is_elsewhere_it_goes_there_after_if_it_is_still_so(qapp, window, monkeypatch):
    shown = window()
    pet, sid = shown.pet, next(iter(shown.snap.sessions))
    planned = []
    monkeypatch.setattr(pet, "aim", lambda: None)
    real = pet.plan
    monkeypatch.setattr(pet, "plan", lambda then, *a: (planned.append(then) if not pet.lent else None, real(then, *a)))
    pet.set_wanting([sid])
    for still, last in (([sid], ["call"]), ([], [])):
        planned.clear()
        pet.lend("a")
        pet.needs_you(lambda: None, sid)
        pet.done(None, None, lambda: None, sid)  # never over one that needs you
        pet.set_wanting(still)
        pet.give_back("a")
        assert planned == last
    planned.clear()
    pet.lend("taskbar")  # told there already
    pet.done(None, None, lambda: None, sid)
    pet.give_back("taskbar")
    assert planned == []


def test_bit_comes_home_from_beyond_the_windows_edge(qapp, window):
    shown = window()
    pet = shown.pet
    pet.set_motion("full")
    pet.life.fall_now()
    stood = pet.last_at
    pet.lend("taskbar")
    pet.give_back("taskbar", QPoint(shown.width() // 2, shown.height() + 60))
    assert pet.life.action == "hop" and pet.life.jetpack and pet.at.top() > shown.height() - 60
    tops = []
    for _ in range(bitpet.HOME_FRAMES + 2):
        pet.life.advance(*pet.room())
        tops.append(pet.life.y)
    assert pet.life.action != "hop" and pet.life.on is not None and min(tops) >= -bitpet.SPRITE_H / bitpet.OCTANT
    pet.draw()
    assert abs(pet.last_at.x() - stood.x()) < 12


def test_a_borrower_destroyed_without_being_hidden_gives_bit_back(qapp, window):
    """Its window deleted, or an error in between: the window's Bit is back, and a new object of the same id is no old one."""
    shown = window()
    pet = shown.pet
    for _ in range(2):  # and a second one after it
        small = house.House(shown, "Something small", bit="idle")
        small.show()
        assert not pet.isVisible() and len(pet.lent) == len(pet.borrowers) == 1
        shiboken6.delete(small)
        assert not pet.lent and not pet.borrowers
        qapp.processEvents()
        assert pet.isVisible()
    gone = QWidget()
    pet.lend(gone)
    pet.lend("update")
    shiboken6.delete(gone)
    qapp.processEvents()
    assert not pet.isVisible()  # the update's card has it still
    pet.give_back("update")
    assert pet.isVisible()


def test_a_window_deleted_with_a_borrower_open_takes_bit_with_it(qapp):
    """The borrower's end comes while the window itself goes: nothing is shown on it any more."""
    for first in (True, False):  # the borrower a child from before Bit, and from after it
        host = QMainWindow()
        before = QWidget(host) if first else None
        pet = bitpet.Pet(look.ACCENT, seed=1, parent=host)
        host.pet = pet
        borrower = before or QWidget(host)
        host.show()
        pet.lend(borrower)
        shiboken6.delete(host)
        qapp.processEvents()
        assert not shiboken6.isValid(pet) and not pet.lent


@pytest.fixture
def placed(monkeypatch):
    """The versions put in place, instead of uv doing it."""
    kept = []
    monkeypatch.setattr(updating.Updater, "restart", lambda self, close: kept.append(self.progress.version))
    return kept


def ready_in(shown) -> None:
    """The new version is got ready, as the updater's thread tells it."""
    shown.updater.progress = now("ready", can_cancel=True, news=NEWS)
    shown.update_told(shown.updater.progress)


def test_one_press_and_the_rest_goes_by_itself(qapp, window, placed):
    shown = window()
    shown.show_update("9.9.9", "the command")
    shown._update_card.buttons["Update"].click()
    assert "restarts by itself" in shown._update_card.telling().under
    ready_in(shown)
    assert placed == ["9.9.9"]  # no 'Restart now' in between


def test_what_is_unfinished_here_is_waited_for(qapp, window, placed):
    shown = window()
    shown.show_update("9.9.9", "the command")
    form = QDialog(shown)
    form.show()
    ready_in(shown)
    card = shown._update_card
    assert placed == [] and "window you have open" in card.telling().under and "Restart now" in card.buttons
    shown.engine.state.queued["a session"] = "self"
    form.close()
    shown.update_goes_on()
    assert placed == [] and "handover" in card.telling().under  # the next thing, in its words
    shown.engine.state.queued.clear()
    shown.update_goes_on()
    assert placed == ["9.9.9"] and not shown.update_timer.isActive()


@pytest.mark.parametrize("in_front", [True, False])
def test_words_being_typed_are_waited_for_but_not_a_filter(qapp, window, placed, monkeypatch, in_front):
    """Also while you are in another program: half an answer stands here all the same, and a restart would lose it."""
    shown = window()
    monkeypatch.setattr(shown, "isActiveWindow", lambda: in_front)
    typed = QLineEdit("half a sent", shown)
    typed.show()
    typed.setFocus()
    if not in_front:
        monkeypatch.setattr(main.QApplication, "focusWidget", lambda: None)  # as Qt says it then
    assert "typing" in shown.update_waits_for()
    typed.hide()  # what was closed is not being typed
    assert shown.update_waits_for() == ""
    typed.show()
    typed.setFocus()
    typed.clear()
    assert shown.update_waits_for() == ""
    box = main.FilterBox(shown)
    box.setText("api")
    box.show()
    box.setFocus()
    assert shown.focusWidget() is box and shown.update_waits_for() == ""


def test_half_an_answer_in_space_is_waited_for_and_its_search_is_not(qapp, window, placed):
    shown = window()
    canvas = shown.canvas
    for box in (canvas.right_hud.reply_input, canvas.many_hud.box):
        apart = QWidget(shown)  # each where it is to be seen, whatever the space holds just now
        apart.show()
        box.setParent(apart)
        box.show()
        box.setText("half a sent")
        shown.setFocus()  # a click on the map took the keys
        assert shown.focusWidget() is not box and "typing" in shown.update_waits_for()
        box.clear()
        assert shown.update_waits_for() == ""
    search = canvas.top_hud.search_input
    apart = QWidget(shown)
    apart.show()
    search.setParent(apart)
    search.setText("api")
    search.show()
    search.setFocus()
    assert shown.focusWidget() is search and shown.update_waits_for() == ""


def test_words_in_a_small_window_of_its_own_are_waited_for_too(qapp, window, placed):
    shown = window()
    apart = QWidget()
    try:
        typed = QLineEdit("half a sent", apart)
        apart.show()
        typed.setFocus()
        assert "typing" in shown.update_waits_for()
        apart.hide()
        assert shown.update_waits_for() == ""
    finally:
        apart.deleteLater()


def test_later_holds_it_till_you_say_so(qapp, window, placed):
    shown = window()
    shown.show_update("9.9.9", "the command")
    form = QDialog(shown)
    form.show()
    ready_in(shown)
    shown._update_card.buttons["Later"].click()
    form.close()
    shown.update_goes_on()
    assert placed == [] and not shown.update_timer.isActive()
    shown.check_updates_now()  # Help: tabmancer 9.9.9 is ready…
    shown._update_card.buttons["Restart now"].click()
    assert placed == ["9.9.9"]


def test_the_desktops_note_begins_it(qapp, window):
    shown = window()
    shown.show_update("9.9.9", "the command")
    shown._update_card.buttons["Later"].click()
    assert shown._update_card is None
    shown.update_now()
    assert shown.updater.progress.stage == "preparing" and shown._update_card.now.stage == "preparing"
    shown.update_now()  # clicked again: the same one
    assert shown.updater.progress.stage == "preparing"


def test_the_desktops_note_clicked_while_it_loads_begins_it_later(qapp, window):
    shown = window()
    shown._pending_update = ("9.9.9", "the command")
    shown.update_now()
    assert shown._update_card is None and shown.update_wanted
    shown.show_update("9.9.9", "the command")
    assert shown.updater.progress.stage == "preparing" and not shown.update_wanted
