"""What the dashboard says when sessions change, without a screen (alerts.py): two looks a poll apart
come to events, each with its note, Bit's part, the bell and the toast; and that no UI comes with
them. The dashboard's own tests (test_handover, test_toast, test_claude_update ...) show the same on
the screen."""

from __future__ import annotations

import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from tabmancer import alerts, claudeupdate, typein
from tabmancer.actions import Note, Told
from tabmancer.sessions import Exit, Session, Status

BIG = 900_000
LATER = datetime.now() + timedelta(hours=3)


def s(sid, state="busy", cwd="C:/work/shop", **kw) -> Session:
    kw.setdefault("exit", Exit.RUNNING)
    return Session(session_id=sid, path=Path(f"C:/nowhere/{sid}.jsonl"), cwd=cwd, title=f"Title {sid}",
                   live_state=state, status=kw.pop("status", Status.RUNNING), **kw)


def test_alerts_load_no_ui():
    code = ("import sys, tabmancer.alerts; "
            "print(sorted({m.split('.')[0] for m in sys.modules} & {'textual', 'rich', 'PySide6', 'shiboken6'}))")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "[]"


def test_a_working_session_that_turns():
    done, = alerts.session_events(s("a"), s("a", "idle"))
    assert (done.kind, done.session, done.bell, done.toast) == (alerts.DONE, "a", True, True)
    assert done.note == Told("shop: waiting for you", seconds=10)
    assert done.bit == alerts.Bit("celebrate", "shop")
    asks, = alerts.session_events(s("b", status=Status.BACKGROUND), s("b", "blocked", status=Status.BACKGROUND))
    assert asks.kind == alerts.NEEDS_YOU and asks.bit.how == "alert"
    assert asks.note.words.endswith("(Title b). It runs in the background: Enter on its row attaches to it.")
    # Only a turn from working says anything: idle to idle, a first look, a closed one.
    assert alerts.session_events(s("a", "idle"), s("a", "blocked")) == []
    assert alerts.session_events(None, s("a", "idle")) == []
    assert alerts.session_events(s("a"), s("a", "idle", exit=Exit.CLEAN)) == []


def test_a_limit_goes_to_the_toast_and_waits_for_bit():
    limit, = alerts.session_events(s("a"), s("a", "idle", resets=LATER))  # not "done": stopped
    assert (limit.kind, limit.toast, limit.note, limit.bit, limit.bell) == (alerts.LIMIT, True, None, None, False)


def test_a_fallback_is_said_once_with_who():
    fell = "Opus 5.5 stopped a reply; Sonnet 5.5 answered"
    event, = alerts.session_events(s("a"), s("a", fell_back=fell), who="arcade: sound")
    assert event.kind == alerts.FELL_BACK and event.bell and not event.toast
    assert event.note.title == "Model fell back" and event.note.severity == "warning" and event.note.seconds == 15
    assert event.note.words.startswith(f"arcade: sound: {fell}. It goes on with that model")
    assert event.bit == alerts.Bit("alert", "shop")
    assert alerts.session_events(s("a", fell_back=fell), s("a", fell_back=fell)) == []
    assert alerts.session_events(None, s("a", fell_back=fell))[0].note.words.startswith("shop: ")


def test_crowded_once_one_or_many():
    cap = 300_000
    one = alerts.crowded_event([s("a", context=BIG, started=datetime(2026, 1, 1, 10))], lambda _: cap, cap, set(),
                               now=datetime(2026, 1, 1, 12, 5))
    assert one.kind == alerts.CROWDED and one.once_keys == ("a",) and one.note.title == "Crowded session"
    assert one.note.words.startswith("shop has been going for 2h 05m and its context is 900k, 100% of its cap")
    assert one.bit == alerts.Bit("react", "shop: context 900k", "crowded")
    many = alerts.crowded_event([s("a", context=BIG), s("b", cwd="C:/work/two", context=BIG)], lambda _: cap, cap, set())
    assert many.once_keys == ("a", "b") and many.bit is None
    assert many.note.words.startswith("2 open sessions have crowded contexts (shop, two).")
    assert alerts.crowded_event([s("a", context=BIG)], lambda _: cap, cap, {"a"}) is None
    assert alerts.crowded_event([s("a", context=1000)], lambda _: cap, cap, set()) is None


def test_a_full_context_is_no_news_in_the_first_hour():
    """A team opened minutes ago, each with 300k of what it read to begin with: Bit holds its peace."""
    cap, ten = 300_000, datetime(2026, 1, 1, 10)

    def said(minutes, **how):
        return alerts.crowded_event([s("a", context=BIG, started=ten)], lambda _: cap, cap, set(), now=ten + timedelta(minutes=minutes), **how)

    assert said(8) is None and said(59) is None and said(60) is not None
    assert said(300, opened={"a": ten + timedelta(minutes=290)}) is None  # closed, and opened again ten minutes ago
    assert said(300, opened={"a": ten + timedelta(minutes=240)}) is not None
    assert said(300, opened={"b": ten + timedelta(minutes=290)}) is not None  # another one's


def test_a_crowded_member_goes_by_its_name():
    who = {"a": "arcade: lead", "b": "arcade: sound"}

    def said(count):
        return alerts.crowded_event([s(sid, context=BIG) for sid in "abcdef"[:count]], lambda _: 300_000, 300_000, set(),
                                    who_of=lambda one: who.get(one.session_id, one.project)).note.words

    assert said(1).startswith("arcade: lead: its context is 900k")
    assert "(arcade: lead, arcade: sound)" in said(2)
    assert "6 open sessions" in said(6) and "(arcade: lead, arcade: sound, shop, shop and 2 more)" in said(6)


def test_events_in_the_poll_order_but_skipped():
    before = {"a": s("a"), "b": s("b")}
    updates = {"b": s("b", "idle"), "a": s("a", "permission", context=900_000)}
    said = alerts.events(before, updates, who_of=lambda x: "who")
    assert [(e.kind, e.session) for e in said] == [(alerts.DONE, "b"), (alerts.NEEDS_YOU, "a")]  # crowded: not here
    skipped = alerts.events(before, updates, skip={"b"})
    assert [(e.kind, e.session) for e in skipped] == [(alerts.NEEDS_YOU, "a")]


def test_the_toast_words():
    assert alerts.toast_words([s("a", "permission"), s("b", "blocked", cwd="C:/work/blog")], lambda _: "") == (
        "2 sessions need your input", "shop (needs your OK), blog (needs you)")
    assert alerts.toast_words([s("a", "idle"), s("b", "done", cwd="C:/work/blog")], lambda _: "") == (
        "2 sessions finished", "shop (finished), blog (finished)")
    assert alerts.toast_words([s("a", "idle"), s("b", "blocked", cwd="C:/work/blog")], lambda _: "") == (
        "2 sessions want you back", "shop (finished), blog (needs you)")
    assert alerts.toast_words([s("a", "permission")], lambda _: "") == ("shop: needs your OK", "Title a")
    asked = []
    title, body = alerts.toast_words([s("a", "idle", resets=LATER)], lambda when: asked.append(when) or "other: free")
    assert title == "shop stopped at the usage limit" and asked == [LATER]
    assert body.startswith("It lifts at ") and body.endswith("c in the dashboard continues it then.\nother: free")
    _, past = alerts.toast_words([s("a", "idle", resets=datetime.now() - timedelta(minutes=1))], lambda _: "")
    assert past == "It lifts now. c in the dashboard continues it then."


def test_stopped_and_signed_in_are_bits():
    stopped = alerts.stopped_event([s("a", "idle", resets=LATER), s("b", "idle", resets=LATER)], lambda _: "")
    assert stopped.kind == alerts.STOPPED and stopped.once_keys == ("a", "b") and stopped.note is None
    assert stopped.bit.how == "say" and stopped.bit.words.startswith("2 sessions: limit until ") and stopped.bit.seconds == 10
    again = alerts.stopped_event([s("a", "idle", signed_in_again=True)], lambda _: "")
    assert again.bit == alerts.Bit("react", "shop: signed in again. c continues now", "lifted", seconds=10)
    assert alerts.signed_in_event(0, "me").bit == alerts.Bit("say", "Signed in as me", tone="accent", seconds=6)
    assert alerts.signed_in_event(2, "me").bit == alerts.Bit(
        "react", "Signed in as me: 2 stopped at a limit can go on. c continues them", "lifted", seconds=10)


def test_not_up():
    sessions = {"x": s("x", cwd="C:/work/lost", exit=Exit.CLEAN), "y": s("y")}
    event = alerts.not_up_event({"x", "y"}, set(), sessions)
    assert event.kind == alerts.NOT_UP and event.note == Told("lost did not come up: its tab says why.", "warning", 15)
    assert alerts.not_up_event({"x"}, {"x"}, sessions) is None


class Said:
    def __init__(self, sender, receiver, text):
        self.sender, self.receiver, self.text = sender, receiver, text


class State:
    def __init__(self, *said):
        self.said = list(said)

    def between_members(self):
        return [m for m in self.said if m.sender != "you"]


def test_team_messages_fly_after_the_first_look():
    go, built = Said("lead", "api", "build it"), Said("api", "lead", "done")
    first, seen = alerts.team_events({"shop": State(go)}, {})
    assert first == [] and seen == {"shop": {("lead", "api", "build it"): 1}}
    later, seen = alerts.team_events({"shop": State(go, built, Said("you", "lead", "x"))}, seen)
    assert [(e.kind, e.team, e.message) for e in later] == [(alerts.TEAM_MESSAGE, "shop", built)]
    assert ("you", "lead", "x") in seen["shop"]
    again = Said("api", "lead", "done")
    more, seen = alerts.team_events({"shop": State(go, built, Said("you", "lead", "x"), again)}, seen)
    assert [(e.kind, e.team, e.message) for e in more] == [(alerts.TEAM_MESSAGE, "shop", again)]
    assert seen["shop"][("api", "lead", "done")] == 2


def test_deliveries_and_typing_a_note_in(monkeypatch):
    notes = {"gone": ("ui", "first"), "ready": ("api", "second"), "busy": ("x", "later"),
             "limited": ("lim", "wait")}
    sessions = {"ready": s("ready", "idle"), "busy": s("busy"), "limited": s("limited", "idle", resets=LATER)}
    closed, ready = alerts.deliveries(notes, sessions)
    assert closed.sid == "gone" and closed.closed == Told(
        "ui closed before its message went in: the message is on the clipboard.", "warning", 12, clipboard="first")
    assert ready.sid == "ready" and ready.closed is None and ready.session is sessions["ready"]
    typed = []
    monkeypatch.setattr(typein, "type_into", lambda sid, text, **_: typed.append((sid, text)) or True)
    assert alerts.type_note(sessions["ready"], "api", "second") == Told("Sent to api.", seconds=5)
    monkeypatch.setattr(typein, "type_into", lambda sid, text, **_: False)
    failed = alerts.type_note(sessions["ready"], "api", "second")
    assert failed.clipboard == "second" and failed.go_to is sessions["ready"] and failed.severity == "warning"
    assert typed == [("ready", "second")]


def test_claude_update(monkeypatch):
    monkeypatch.setattr(claudeupdate, "due", lambda *a, **k: True)
    assert alerts.update_due(False, ["agy", "claude"])
    assert not alerts.update_due(True, ["claude"]) and not alerts.update_due(False, ["agy", "codex"])
    changed = claudeupdate.Outcome(True, "2.1.1", "2.1.2")
    assert alerts.update_notes(changed, ["--advisor"], False) == [
        Note("Claude Code updated: 2.1.1 → 2.1.2.", "information", 10),
        Note("Claude Code 2.1.2 no longer lists what tabmancer runs it with: --advisor. tabmancer doctor says more.",
             "error", 30)]
    same = claudeupdate.Outcome(True, "2.1.2", "2.1.2")
    assert alerts.update_notes(same, None, False) == []
    assert alerts.update_notes(same, None, True)[0].words == "Claude Code is up to date (2.1.2)."
    failed, = alerts.update_notes(claudeupdate.Outcome(False, "2.1.1", "", "network"), None, False)
    assert (failed.severity, failed.seconds) == ("warning", 20)
    assert alerts.updating_note("the session opens") == Note(
        "Claude Code is updating: the session opens once it is done.", seconds=8)


def test_run_claude_update_checks_the_flags_only_when_it_changed(monkeypatch):
    import tabmancer.doctor

    monkeypatch.setattr(alerts.shutil, "which", lambda name: "C:/bin/claude.exe")
    monkeypatch.setattr(tabmancer.doctor, "missing_from_cli", lambda path: ["--advisor"])
    monkeypatch.setattr(claudeupdate, "run", lambda: claudeupdate.Outcome(True, "1", "2"))
    assert alerts.run_claude_update()[1] == ["--advisor"]
    monkeypatch.setattr(claudeupdate, "run", lambda: claudeupdate.Outcome(True, "2", "2"))
    assert alerts.run_claude_update()[1] is None


def test_idle_background_sessions():
    assert alerts.idle_event(0) is None
    assert alerts.idle_event(1).bit == alerts.Bit("react", "1 background session sits idle. B tidies up.", "idle",
                                                  tone="plain", seconds=6)
    assert alerts.idle_event(3).bit.words == "3 background sessions sit idle. B tidies up."


def test_the_week_wrapped_on_friday(monkeypatch):
    from tabmancer import wrapped

    monkeypatch.setattr(wrapped, "due", lambda now=None: False)
    assert alerts.wrapped_event() is None
    monkeypatch.setattr(wrapped, "due", lambda now=None: True)
    event = alerts.wrapped_event()
    assert event.kind == alerts.WRAPPED and event.note.title == "Your week" and event.note.seconds == 15
    assert event.bit == alerts.Bit("react", "Your week, wrapped! W shows it.", "lifted", tone="accent", seconds=10)
    assert event.desktop == ("Your week, wrapped", "tabmancer Wrapped is ready: W in the dashboard shows it.")


def test_a_newer_tabmancer_told_once_a_version(monkeypatch):
    from tabmancer import __version__, updates

    monkeypatch.setattr(updates, "news", lambda *a, **k: ("9.0.0", "uv tool upgrade tabmancer"))
    assert alerts.newer_tabmancer(None) == ("9.0.0", "uv tool upgrade tabmancer")
    assert alerts.newer_tabmancer("9.0.0") is None
    monkeypatch.setattr(updates, "news", lambda *a, **k: None)
    assert alerts.newer_tabmancer(None) is None
    event = alerts.newer_event("9.0.0", "uv tool upgrade tabmancer")
    assert event.note == Told(f"tabmancer 9.0.0 is out (you have {__version__}). To upgrade: uv tool upgrade tabmancer",
                              seconds=30, title="A newer tabmancer")
    assert event.bit == alerts.Bit("say", "tabmancer 9.0.0 is out!", tone="green", seconds=8)


def test_a_limit_nearly_full_and_agy_out():
    from tabmancer.usage import Limit

    back = datetime(2026, 11, 26, 9, 30)
    bar = {"all_out": back, "said": "Every agy model is out until 09:30"}
    said, told = alerts.usage_events([Limit("session", 70, None, ""), Limit("week", 91, None, ""),
                                      Limit("week Fable", 88, None, "")], bar, None)
    assert told == back and [e.kind for e in said] == [alerts.LIMIT_NEAR, alerts.AGY_OUT]
    assert said[0].bit == alerts.Bit("worry", "Careful: week limit at 91%", tone="red")
    assert said[1].bit == alerts.Bit("say", "Every agy model is out until 09:30", seconds=12)
    assert alerts.usage_events([Limit("session", 85, None, "")], bar, back)[0][0].kind == alerts.LIMIT_NEAR
    assert alerts.usage_events([Limit("session", 84, None, "")], bar, back) == ([], back)
    assert alerts.usage_events([], {}, back) == ([], None)  # back: said again when out again


def test_a_note_to_an_antigravity_member_goes_to_its_own_tab(monkeypatch):
    typed = []
    monkeypatch.setattr(typein, "type_into", lambda sid, text, *, cli="claude": typed.append((sid, cli)) or True)
    session = s("ready", "idle")
    session.cli = "agy"
    assert alerts.type_note(session, "ui", "second") == Told("Sent to ui.", seconds=5)
    assert typed == [("ready", "agy")]


@pytest.mark.parametrize("cli", ["codex", "agy"])
def test_another_clis_question_is_told_once_in_its_words(cli):
    works, asks = s("a", cli=cli), s("a", cli=cli, asked="Auth method +2")  # 'busy', both
    event, = alerts.session_events(works, asks)
    assert (event.kind, event.bell, event.toast, event.bit.how) == (alerts.NEEDS_YOU, True, True, "alert")
    assert event.note == Told("shop asks: Auth method? (+2)", seconds=10)
    assert alerts.session_events(asks, asks) == []  # it stands: said already
    assert alerts.session_events(asks, s("a", cli=cli, asked="Which database")) == []
    assert alerts.session_events(asks, works) == []  # answered: at work again
    done, = alerts.session_events(works, s("a", "idle", cli=cli))
    assert done.kind == alerts.DONE


def test_the_toast_has_a_question_in_its_words():
    asks = s("a", cli="codex", asked="Auth method")
    other = s("b", cli="agy", cwd="C:/work/blog", asked="Which one?")
    assert alerts.toast_words([asks], lambda _: "") == ("shop asks: Auth method?", "Title a")
    assert alerts.toast_words([asks, other], lambda _: "") == (
        "2 sessions need your input", "shop asks: Auth method?, blog asks: Which one?")
    assert alerts.toast_words([asks, s("c", "idle", cwd="C:/work/api")], lambda _: "") == (
        "2 sessions want you back", "shop asks: Auth method?, api (finished)")


@pytest.mark.parametrize(("state", "waits", "asked", "said"), [
    ("waiting", "input needed", "Auth method", "shop asks: Auth method?"),
    ("waiting", "input needed", "", "shop asks you something"),
    ("permission", "permission prompt", "plan ready", "shop: plan ready, your OK?"),
    ("permission", "permission prompt", "", "shop: needs your OK"),
    ("blocked", "", "", "shop: needs you")])
def test_a_claude_session_says_what_it_asks_in_its_note_and_its_toast(state, waits, asked, said):
    turned = s("a", state, waits_for=waits, asked=asked)
    event, = alerts.session_events(s("a"), turned)
    assert event.note.words == said and alerts.toast_words([turned], lambda _: "") == (said, "Title a")
