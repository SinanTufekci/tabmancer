"""The window as the engine's front (desktop/front.py): each reading goes to the window's own Engine, which
says what changed, lights its row and unticks one open after all, from the terminal dashboard's one copy;
and a window, never acting, does nothing by itself. Offscreen over the made-up sessions of `tabmancer
--demo`. Skipped without the desktop extra (pip install "tabmancer[desktop]")."""

import importlib
import inspect
import os
import sys
import threading
import time
from dataclasses import replace
from datetime import datetime, timedelta

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

from PySide6.QtCore import QPoint
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from tabmancer import (
    accountwords,
    actions,
    actor,
    alerts,
    bgjobs,
    claudeupdate,
    demo,
    engine,
    handover,
    launch,
    sessions,
    shutdowns,
    store,
    summarize,
    teamkeys,
    teams,
    toast,
    typein,
)
from tabmancer import viewmodel as VM
from tabmancer.desktop import bitpet, frame, front, look, main
from tabmancer.desktop.paint import ASK
from tabmancer.sessions import Exit

look.fonts_for_offscreen()  # before the app: without fonts the board's cards stand elsewhere

# What a window that does not act may have its front do for a reading: say, light, untick, name.
ALLOWED = {"who", "cap_of", "monitoring", "tell", "say_note", "show_bit", "flash_changed", "untick_open",
           "rows_changed", "limits_at", "other_accounts_note"}  # Engine.limits at each change, as the terminal's
NEVER = [(toast, "show"), (typein, "write_keys"), (launch, "open_tabs"), (launch, "run_in_background"),
         (actions, "save_queued"), (actions, "write_handover"), (actor, "first_to"), (actor, "first"), (handover, "write_itself"),
         (summarize, "ask"), (claudeupdate, "run"), (claudeupdate, "before_opening"), (bgjobs, "_run")]


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-tests"])


@pytest.fixture
def world(tmp_path, monkeypatch):
    """The demo's made-up world, put back after the test; none ticked at the start."""
    for name in frame.DEMO_ENV:  # demo.prepare points these at its own home
        monkeypatch.setenv(name, os.environ.get(name, ""))
    live = demo.prepare(tmp_path)
    for module, name, value in demo.stand_ins(tmp_path, live, print):
        monkeypatch.setattr(module, name, value)
    monkeypatch.setattr(shutdowns, "open_at_shutdown", lambda listed, times: set())
    return tmp_path


@pytest.fixture
def window(qapp, world):
    made = []

    def make():
        shown = main.MainWindow(start=False, view="board", workspace="classic")  # on the board (the window's own view is the Table)
        shown.resize(1500, 950)
        shown.show()
        QTest.qWaitForWindowActive(shown, 3000)
        made.append(shown)
        return shown

    yield make
    for shown in made:
        shown.settle()
        shown.close()
        shown.deleteLater()
    qapp.processEvents()


def read(qapp, shown):
    shown.poll()
    deadline = time.monotonic() + 30
    while shown.waiting:
        assert time.monotonic() < deadline, "waited too long"
        qapp.processEvents()
        time.sleep(0.02)
    if shown.loading is not None and shown.snap is not None:  # Bit still on its way down: on its floor now
        shown.loading.skip()
    qapp.processEvents()


def taking(shown, *changed):
    """A reading like the last one with these sessions as they are now. One closed here took its pid file with it
    (as /exit does), so the demo's stand-in for them, where it stands, no longer lists it: the quick polls and
    the team reader see it closed too, as they would."""
    gone = {s.session_id for s in changed if s.exit is not Exit.RUNNING}
    listed = sessions._registry_sessions
    if gone and listed.__qualname__.startswith(("stand_ins.", "taking.")):  # the world's monkeypatch puts it back

        def pid_files() -> list[dict]:
            return [entry for entry in listed() if entry.get("sessionId") not in gone]

        for module in (sessions, store, teams, sys.modules.get("tabmancer.app")):  # app: where the TUI is loaded
            if module is not None:
                module._registry_sessions = pid_files
    snap = shown.snap
    shown.take(shown.store, replace(snap, sessions={**snap.sessions, **{s.session_id: s for s in changed}}), False, "")


def spying(called: list[str], name: str, real):
    def spy(*args, **kwargs):
        called.append(name)
        return real(*args, **kwargs)

    return spy


def busy_one(shown):
    """An open session at work, not a team's member (cli-tool, in the demo)."""
    return next(s for s in shown.snap.sessions.values() if s.exit is Exit.RUNNING and VM.state_of(s)[2] == 2
                and s.session_id not in shown.front.members)


def test_a_reading_goes_to_the_windows_engine_which_says_and_lights_what_changed(qapp, window):
    shown = window()
    read(qapp, shown)
    assert isinstance(shown.front, front.WindowFront) and shown.front.parent() is shown
    assert shown.engine.front is shown.front and not shown.engine.state.acts
    assert shown.engine.state.sessions == shown.snap.sessions and not shown.table.flash  # the first look lights none
    busy = busy_one(shown)
    waiting = replace(busy, live_state="idle")
    taking(shown, waiting)
    assert shown.bit_line.text() == f"{busy.project}: {VM.state_of(waiting)[0]}"  # alerts' words, as the terminal's
    assert set(shown.table.flash) == {busy.session_id}
    assert shown.engine.state.sessions[busy.session_id] is waiting


def test_a_member_is_named_by_its_team_and_the_engine_unticks_one_open_after_all(qapp, window):
    shown = window()
    read(qapp, shown)
    member_id, (team, name) = next(iter(shown.front.members.items()))
    member = shown.snap.sessions[member_id]
    assert shown.front.who(member) == VM.who(member, shown.front.members) == f"{team}: {name}"
    fell = replace(member, exit=Exit.RUNNING, fell_back="Opus 5.5 took over from Fable 5.2")
    taking(shown, fell)
    assert shown.bit_line.text().startswith(f"{team}: {name}: Opus 5.5 took over")  # loud: amber
    assert look.AMBER in shown.bit_line.styleSheet()
    closed = next(s for s in shown.snap.sessions.values() if s.exit is not Exit.RUNNING
                  and s.session_id not in shown.snap.hidden and VM.tickable(s))
    shown.selected, shown.preselected = {closed.session_id}, {closed.session_id}
    taking(shown, replace(closed, exit=Exit.RUNNING, live_state="idle"))
    assert shown.selected == shown.preselected == set()  # open after all: unticked (Engine.live → untick_open)


def test_a_window_that_does_not_act_only_says_lights_and_unticks(qapp, window, world, monkeypatch):
    """Readings that would have the acting dashboard send a desktop note (one turned to need you, one
    stopped at a limit), and Bit speak (a model fell back, a crowded context): the window's engine only
    says and lights them. Nothing is written, opened, typed, asked of a model or queued."""
    shown = window()
    read(qapp, shown)
    called: list[str] = []
    for name in dir(engine.Front):
        if name.startswith("_") or not callable(getattr(front.WindowFront, name, None)):
            continue
        monkeypatch.setattr(shown.front, name, spying(called, name, getattr(shown.front, name)))

    def never(*args, **kwargs):
        raise AssertionError("a window that does not act did this by itself")

    for module, name in NEVER:
        monkeypatch.setattr(module, name, never)
    files = {path: (path.stat().st_mtime_ns, path.stat().st_size) for path in world.rglob("*") if path.is_file()}
    threads = set(threading.enumerate())
    busy = busy_one(shown)
    now = datetime.now()
    readings = [replace(busy, live_state="blocked"),  # needs you: the acting one's desktop note
                replace(busy, live_state="busy"),
                replace(busy, live_state="idle", resets=now + timedelta(hours=2)),  # stopped at a limit
                replace(busy, live_state="busy", resets=None, fell_back="Opus 5.5 took over from Fable 5.2"),
                replace(busy, live_state="busy", context=10**8)]  # crowded
    for fresh in readings:
        taking(shown, fresh)
        qapp.processEvents()
    assert {"tell", "flash_changed", "untick_open"} <= set(called) <= ALLOWED, called
    assert not shown.engine.state.acts and not shown.engine.state.queued and not shown.engine.state.notes
    assert files == {path: (path.stat().st_mtime_ns, path.stat().st_size) for path in world.rglob("*") if path.is_file()}
    assert set(threading.enumerate()) <= threads  # nothing started on a thread of its own
    assert shown.engine.state.told_crowded >= {busy.session_id}  # said once, as in the terminal


def test_events_say_their_note_else_bits_words_in_bits_tone(qapp, window):
    shown = window()
    note = actions.Told("cli-tool: waiting for you", seconds=10)
    shown.front.tell(alerts.Event(alerts.DONE, "x", note, alerts.Bit("celebrate", "cli-tool")))
    assert shown.bit_line.text() == "cli-tool: waiting for you"  # one line: the note says more
    shown.front.tell(alerts.Event("idle", "", None, alerts.Bit("say", "3 background sessions are idle", tone="green")))
    assert shown.bit_line.text() == "cli-tool: waiting for you"  # Bit's words wait their turn: the note stays
    for words in ("a", "b", "c"):
        shown.front.show_bit(alerts.Bit("say", words))
    assert [said[0] for said in shown.front.waiting] == ["a", "b", "c"]  # the newest few wait
    shown.front.waiting[0] = ("3 background sessions are idle", 4.0, look.GREEN)
    shown.said_timer.start(1)  # the note had its time
    QTest.qWait(50)
    assert shown.bit_line.text() == "3 background sessions are idle" and look.GREEN in shown.bit_line.styleSheet()
    assert [said[0] for said in shown.front.waiting] == ["b", "c"]
    shown.said_timer.stop()
    shown.front.waiting.clear()
    shown.front.show_bit(alerts.Bit("say", "plain words", tone="plain"))  # nothing said: at once
    assert look.TEXT in shown.bit_line.styleSheet()
    read(qapp, shown)  # a window that watches: no desktop note goes from it
    assert shown.front.monitoring() is False and shown.front.tell_desktop([busy_one(shown)]) is None


def aim_now(shown) -> None:
    """The run Bit planned for this reading's news aimed by hand (as the event loop's next turn would), and its
    frame timer stopped: steps are driven here, never by the clock, so no frame slips in before a check."""
    pet = shown.pet
    if pet.aimer.isActive():
        pet.aimer.stop()
        pet.aim()
    pet.ticker.stop()
    assert pet.planned is None


def still(shown) -> None:
    """Bit standing, nothing timed: no stroll or frame between the news and the checks."""
    pet = shown.pet
    pet.life.rest()
    pet.pause()


def stands_for(pet, place) -> tuple[float, float]:
    return pet.spot(place)


def heading(life) -> tuple[float, float] | None:
    """Where a run ends: past the hop when the place is on another floor than Bit's (its first leg is the goal)."""
    return life.ahead if life.ahead is not None else life.goal


def sessions_floor(shown) -> int:
    """The Sessions panel's floor in the window: the top of its content (under its title strip)."""
    return shown.docks["Sessions"].widget().mapTo(shown, QPoint(0, 0)).y()


def test_a_session_done_on_the_board_sends_bit_to_its_card_and_carries_its_picture_to_where_it_went(qapp, window):
    """front.tell hands a celebrate to Bit: to the card where it was (OPEN NOW, read before the board moves it),
    a picture of it caught and carried to where the card went (NEED YOU: done is "waiting for you", never the DONE
    lane), read after this reading's refilter. Bit stands over the card, at its right end, on the Sessions panel's floor."""
    shown = window()
    read(qapp, shown)
    pet = shown.pet
    assert shown.view == "board" and pet.lively() and pet.stage.bit.isVisible()
    busy = busy_one(shown)
    card = shown.board.card_of(busy.session_id)
    was = shown.spot_of(busy.session_id)
    assert was is not None and was.left() == shown.board.place_of(card).left()
    assert was.top() == shown.board.edge_of(card)  # its top edge
    still(shown)
    taking(shown, replace(busy, live_state="idle"))
    now = shown.spot_of(busy.session_id)
    assert now is not None and now.left() != was.left()
    across = shown.board.across
    assert across.mapToGlobal(QPoint(round(across.at.waiting[0]), 0)).x() == now.x()  # under Waiting for you
    aim_now(shown)
    life = pet.life
    assert pet.carried is not None and life.then == "catch"
    assert heading(life) == pytest.approx(stands_for(pet, was)) and life.to == pytest.approx(stands_for(pet, now))
    assert stands_for(pet, was)[1] == stands_for(pet, now)[1]  # both on the Sessions panel's floor


def test_a_session_needing_you_sends_bit_to_its_card_on_the_board_and_to_its_row_in_the_table(qapp, window):
    """A session needing you: Bit to its card on the board, its feet on the Sessions panel's floor and its right
    side EDGE in from the lane's right end, calling. In the Table, to its row (no card to carry for one done: a cheer there).
    The Sessions panel behind a tab: Bit calls where it stands."""
    shown = window()
    read(qapp, shown)
    pet = shown.pet
    busy = busy_one(shown)
    card = shown.board.card_of(busy.session_id)
    still(shown)
    taking(shown, replace(busy, live_state="waiting"))
    aim_now(shown)
    life, bit = pet.life, pet.stage.bit
    edge = shown.board.edge_of(card)
    assert edge is not None and life.then == "call"
    assert heading(life) == pytest.approx(stands_for(pet, shown.spot_of(busy.session_id)))
    for _ in range(2000):
        if life.action == "call":
            break
        pet.step()
        pet.ticker.stop()
    lane = shown.board.place_of(card)
    assert life.action == "call" and bit.geometry().bottom() + 1 == sessions_floor(shown)
    assert bit.geometry().right() + 1 == shown.mapFromGlobal(QPoint(lane.right() + 1, 0)).x() - bitpet.EDGE
    shown.set_view("table")
    read(qapp, shown)
    other = busy_one(shown)
    row = shown.spot_of(other.session_id)
    index = shown.table.grid.index(shown.table.keys.index(other.session_id), 0)
    drawn = shown.table.visualRect(index)
    assert row is not None and row.top() == shown.table.viewport().mapToGlobal(QPoint(0, drawn.top())).y()
    assert shown.board.isVisible() is False
    face = shown.table.spots[other.session_id][0].at  # Bit stands under its face
    assert abs(row.center().x() - shown.table.viewport().mapToGlobal(face.toPoint()).x()) <= 1
    still(shown)
    taking(shown, replace(other, live_state="idle"))
    aim_now(shown)
    assert pet.carried is None and life.then == "cheer" and heading(life) == pytest.approx(stands_for(pet, row))
    shown.tabifyDockWidget(shown.docks["Sessions"], shown.docks["Preview"])
    shown.docks["Preview"].raise_()  # the Sessions panel behind a tab
    qapp.processEvents()
    # On platforms where tabifying hides Bit's previous floor immediately, settle onto a visible floor first
    for _ in range(120):
        if life.on is not None and not life.slim():
            break
        pet.step()
        pet.ticker.stop()
    assert shown.spot_of(other.session_id) is None
    taking(shown, other)  # at work again...
    aim_now(shown)
    still(shown)
    x, y = life.x, life.y
    taking(shown, replace(other, live_state="waiting"))  # ...and needing you
    aim_now(shown)
    assert life.goal is None and life.action == "call" and (life.x, life.y) == (x, y)  # in place


def test_a_model_fallback_or_a_hidden_sessions_news_sends_bit_nowhere(qapp, window):
    """Only a session in sight needing you or done sends Bit across the board: a model fallback's alert says its
    note and Bit stays where it is; a hidden session (out of Bit's count, as the terminal's Bit) neither."""
    shown = window()
    read(qapp, shown)
    pet = shown.pet
    assert pet.lively()
    busy = busy_one(shown)
    pet.life.rest()  # done with the call the first reading may have made: only one this news makes counts
    taking(shown, replace(busy, fell_back="claude-sonnet-5-5"))
    QTest.qWait(5)
    qapp.processEvents()
    assert "It goes on with that model" in shown.bit_line.text()  # told: its note said
    assert pet.planned is None and pet.life.goal is None and pet.life.action != "call"
    snap = shown.snap
    shown.take(shown.store, replace(snap, hidden={*snap.hidden, busy.session_id}), False, "")
    waiting = pet.life.waiting
    pet.life.rest()
    taking(shown, replace(busy, live_state="waiting"))
    assert busy.session_id in shown.snap.hidden and pet.life.waiting == waiting  # not counted
    QTest.qWait(5)
    qapp.processEvents()
    assert pet.planned is None and pet.life.goal is None and pet.life.action != "call"


def test_the_window_answers_all_the_engine_may_ask_of_its_front_in_its_words():
    """Every engine.Front method, with its parameters' names, and every one the team keys ask of a dashboard
    (teamkeys.Surface, Dashboard), taking what they pass (more only with a default): one reached that the window
    lacked would fail only then (c's now reaches launch_for and continue_open, a sign-in other_accounts_note,
    Join show_team)."""
    for protocol in (engine.Front, teamkeys.Surface, teamkeys.Dashboard):
        for name, asked in vars(protocol).items():
            if name.startswith("_") or not callable(asked):
                continue
            mine = getattr(front.WindowFront, name, None)
            assert callable(mine), name
            names = list(inspect.signature(asked).parameters)
            params = list(inspect.signature(mine).parameters.values())
            if protocol is engine.Front:
                assert [p.name for p in params] == names, name
            assert [p.name for p in params[:len(names)]] == names, name
            assert all(p.default is not p.empty for p in params[len(names):]), name
    assert isinstance(front.WindowFront.default_cap, property)


def test_a_window_that_watches_sends_no_desktop_note_and_bit_says_who_acts(qapp, window, monkeypatch):
    """What acting runs is test_desktop_acting's; here the rest of the Front a watching window answers."""
    shown = window()
    read(qapp, shown)
    sent, drawn, opened, claimed = [], [], [], []
    monkeypatch.setattr(toast, "show", lambda *args, **kwargs: sent.append(args))
    monkeypatch.setattr(actor, "claim", lambda *args, **kwargs: claimed.append(args) or True)
    monkeypatch.setattr(shown.front, "update_row", drawn.append)
    monkeypatch.setattr(shown.engine, "open", lambda launches, *rest: opened.append((launches, rest)))
    shown.front.send_toast("made-up", "words")  # only the window that acts sends one
    shown.front.limits_at({"made-up"})  # nothing to draw: the cards say it
    shown.front.armed_changed()  # nor here: each reading brings them
    assert not shown.engine.state.acts and sent == [] and claimed == [] and drawn == []
    shown.front.say_who_acts({"pid": 1})
    assert shown.bit_line.text() == front.who_acts({"pid": 1})
    account = next(a for a in shown.snap.accounts if a.cli == "claude")  # the top bar's
    assert shown.front.other_accounts_note(None) == accountwords.other_accounts_note(account, account.key, None)
    busy = busy_one(shown)
    shown.front.show_rows([busy])
    assert drawn == [busy]
    shown.front.open_in_dashboard_window([])
    assert opened == [([], (None, True))]


def test_a_sessions_question_is_said_in_its_own_words_and_bit_does_not_call(qapp, window):
    """A session that turned from work to a question: its note says the question; Bit goes there curious. A
    permission calls as before; several questions at once are one line."""
    shown = window()
    read(qapp, shown)
    life, busy = shown.pet.life, busy_one(shown)
    taking(shown, *[replace(s, live_state="idle") for s in shown.snap.sessions.values() if VM.needs_attention(s)])
    others = life.waiting  # none left: a permission comes before a question
    assert others == 0
    still(shown)
    taking(shown, replace(busy, live_state="waiting", waits_for="input needed", asked="Auth method +2"))
    assert shown.bit_line.text() == f"{busy.project} asks: Auth method? (+2)"
    assert life.waiting == others and shown.pet.questions == {busy.session_id: "Auth method +2"}
    assert shown.pet.planned is not None and shown.pet.planned[0] == "ask"
    still(shown)
    taking(shown, replace(busy, live_state="permission", waits_for="permission prompt", asked=""))
    assert life.waiting == others + 1 and not shown.pet.questions
    hidden = replace(busy, live_state="waiting", waits_for="input needed", asked="Auth method")
    assert bitpet.questions([hidden], {busy.session_id}) == {}


def test_several_sessions_that_start_to_ask_in_one_reading_are_one_line(qapp, window):
    shown = window()
    read(qapp, shown)
    asked = [replace(s, live_state="waiting", waits_for="input needed", asked=f"Question {n}")
             for n, s in enumerate(s for s in shown.snap.sessions.values() if s.exit is Exit.RUNNING)][:3]
    still(shown)
    taking(shown, *asked)
    assert shown.bit_line.text() == f"{len(shown.pet.questions)} are asking you" and len(shown.pet.questions) >= 2


@pytest.mark.parametrize("cli", ["codex", "agy"])
def test_another_clis_question_is_said_once_without_a_call_and_counted_everywhere(qapp, window, cli):
    """Its live state stays 'busy' while it asks."""
    shown = window()
    read(qapp, shown)
    shown.inbox.box.put_away(*[note.id for note in shown.inbox.box.notes])  # the demo's: they count too
    life = shown.pet.life
    taking(shown, *[replace(s, live_state="idle") for s in shown.snap.sessions.values() if VM.needs_attention(s)])
    busy = replace(busy_one(shown), cli=cli, live_state="busy", asked="")
    taking(shown, busy)
    still(shown)
    reacted, said = [], []
    shown.bit_reacts = lambda how, sid: reacted.append((how, sid))
    say = shown.say
    shown.say = lambda words, *more: (said.append(words), say(words, *more))
    asks = replace(busy, asked="Auth method")
    taking(shown, asks)
    words = f"{asks.project} asks: Auth method?"
    assert said.count(words) == 1 and shown.bit_line.text() == words
    assert reacted == [] and (life.waiting, life.asking) == (0, 1) and shown.pet.planned[0] == "ask"
    assert shown.canvas.top_hud.left.says("needs") == 1
    row = next(item for item in shown.canvas.activity_hud._items if item.key == asks.session_id)
    assert row.subtitle.startswith("asks: Auth method") and row.colour == ASK  # white as its ring, not the red of an OK
    assert shown.opener.next_waiting(shown.snap.sessions.values()).session_id == asks.session_id
    taking(shown, asks)
    assert said.count(words) == 1  # it stands: not again
