"""One plan limit is told once (limitsaid.py): not once per session that stops at it, per time it stops again after a
message, per plan reading, nor per dashboard opened. On a made-up clock, with made-up sessions."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from tabmancer import accounts, alerts, config, engine, limitsaid, usage
from tabmancer.sessions import Exit, Session, Status

NOON = datetime(2026, 11, 25, 12, 0)
LIFTS = NOON + timedelta(hours=3)
MINUTE = timedelta(minutes=1)


def s(sid: str, resets: datetime | None = None, **kw) -> Session:
    return Session(**{"session_id": sid, "path": Path(f"{sid}.jsonl"), "cwd": f"C:/work/{sid}", "title": f"T {sid}",
                      "exit": Exit.RUNNING, "status": Status.LIMIT if resets else Status.RUNNING,
                      "live_state": "idle" if resets else "busy", "resets": resets, "last_active": NOON, **kw})


class Front:
    default_cap = 0

    def __init__(self) -> None:
        self.words: list[str] = []
        self.toasts: list[list[str]] = []
        self.engine = None

    def who(self, session):
        return session.project

    def cap_of(self, session):
        return 0

    def monitoring(self):
        return False

    def other_accounts_note(self, opens):
        return "", ""

    def rows_changed(self, ids):
        self.engine.limits()

    def show_bit(self, bit):
        self.words.append(bit.words)

    def tell(self, event):
        if event.bit is not None:
            self.words.append(event.bit.words)

    def tell_desktop(self, turned):
        self.toasts.append([session.session_id for session in turned])

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return lambda *args: None


class Dash:
    """A dashboard over made-up sessions: each poll goes in as the window has it."""

    def __init__(self, acts: bool = True, signed_as: str | None = "me") -> None:
        self.at = NOON
        self.front = Front()
        self.engine = self.front.engine = engine.Engine(self.front, clock=lambda: self.at, state=engine.EngineState(
            acts=acts, signed_as=signed_as, full_polls=1))
        self.looked: list[str] = []

    def poll(self, *sessions: Session) -> None:
        state = self.engine.state
        news = self.engine.limit_news([x for x in sessions if x.resets and x.session_id in state.sessions
                                       and not state.sessions[x.session_id].resets])
        self.engine.live({x.session_id: x for x in sessions}, False, set())
        self.engine.limit_seen([x for x in sessions if x.session_id in news])
        self.looked += news

    def told(self) -> Counter:
        return Counter(words=len(self.front.words), toasts=len(self.front.toasts), looked=len(self.looked))


@pytest.fixture(autouse=True)
def kept(monkeypatch):
    on: dict[str, str] = {}  # as accounts.json keeps it
    monkeypatch.setattr(accounts, "limited_on", lambda: dict(on))
    monkeypatch.setattr(accounts, "keep_limited", lambda limited: (on.clear(), on.update(limited)))


def near(percent: int, resets: datetime | None = LIFTS, label: str = "session") -> usage.Limit:
    return usage.Limit(label, percent, resets, "")


def test_twenty_sessions_that_run_into_one_limit_again_and_again_are_one_word_one_note_and_one_look():
    dash = Dash()
    names = [f"s{i}" for i in range(20)]
    dash.poll(*map(s, names))
    for i, name in enumerate([*names, *names[:13]]):  # the second time after a message put it to work a moment
        dash.at += timedelta(seconds=18)
        dash.poll(s(name))
        dash.poll(s(name, LIFTS + timedelta(seconds=i * 7 - 100)))  # each reads the time from its own reply
    assert dash.told() == Counter(words=1, toasts=1, looked=1)
    assert dash.front.words == ["s0: limit until 14:58. c continues then"]
    assert dash.engine.state.told_limit == set(names)
    dash.at = LIFTS + 5 * MINUTE
    for _ in range(3):
        dash.engine.due()
    dash.engine.limits()
    assert len(dash.front.words) == 2 and dash.front.words[1].endswith("the limit has lifted. c continues now")


def test_how_many_stopped_is_said_when_the_names_do_not_tell():
    dash = Dash()
    dash.poll(*(s(f"s{i}") for i in range(5)))
    dash.poll(*(s(f"s{i}", LIFTS) for i in range(5)))
    assert dash.front.words == ["5 sessions: limit until 15:00. c continues then"]
    assert len(dash.front.toasts) == len(dash.looked) == 1


def test_a_dashboard_opened_again_does_not_begin_anew():
    first = Dash()
    first.poll(s("a"))
    first.engine.usage([near(90)], {})
    first.poll(s("a", LIFTS))
    assert len(first.front.words) == 2
    again = Dash()
    again.poll(s("a", LIFTS), s("b"))
    again.poll(s("b", LIFTS + MINUTE))
    again.engine.usage([near(91), near(97)], {})
    assert again.told() == Counter()
    again.at = LIFTS + MINUTE
    again.engine.due()
    assert len(again.front.words) == 1 and "has lifted" in again.front.words[0]
    last = Dash()
    last.at = again.at
    last.poll(s("a", LIFTS))
    assert last.told() == Counter()


def test_another_limit_and_another_account_are_told_of_their_own():
    dash = Dash()
    dash.poll(*map(s, "abcd"), s("e", account_dir="C:/second"))
    dash.poll(s("a", LIFTS))
    dash.poll(s("b", LIFTS + timedelta(days=4)))  # the week's
    dash.poll(s("e", LIFTS, account_dir="C:/second"))
    assert len(dash.front.words) == len(dash.front.toasts) == len(dash.looked) == 3
    dash.at = LIFTS + timedelta(minutes=30)
    dash.poll(s("c", LIFTS + timedelta(hours=5)))  # the next five hours'
    dash.engine.state.signed_as = "other"
    dash.poll(s("d", LIFTS + timedelta(hours=5)))
    assert [words[:14] for words in dash.front.words if "limit until" in words] == [
        "a: limit until", "b: limit until", "e: limit until", "c: limit until", "d: limit until"]


def test_two_limits_reached_in_one_reading_are_two_words():
    dash = Dash()
    dash.poll(s("a"), s("b"))
    dash.poll(s("a", LIFTS), s("b", LIFTS + timedelta(hours=9)))
    assert sorted(words[:1] for words in dash.front.words) == ["a", "b"] and sorted(dash.looked) == ["a", "b"]


def test_who_is_signed_in_read_a_moment_later_is_no_other_limit():
    dash = Dash(signed_as=None)
    dash.poll(s("a", LIFTS), s("b"))
    dash.engine.state.signed_as = "me"
    dash.poll(s("b", LIFTS))
    assert len(dash.front.words) == 1


def test_a_limit_filling_up_is_said_at_85_and_at_95_and_never_at_100():
    dash = Dash()
    for minute, percent in enumerate((80, 85, 88, 94, 95, 99, 100, 100)):
        dash.engine.usage([near(percent, LIFTS + timedelta(seconds=minute * 20))], {})
    assert dash.front.words == ["Careful: session limit at 85%", "Careful: session limit at 95%"]
    dash.engine.usage([near(90, LIFTS + timedelta(hours=5))], {})  # the next five hours'
    dash.engine.usage([near(97, NOON - MINUTE, "week")], {})  # an old reading: it lifted since
    assert len(dash.front.words) == 3
    late = Dash()
    late.engine.usage([near(96, LIFTS + timedelta(hours=9), "week")], {})  # past both at once: one word
    late.engine.usage([near(97, LIFTS + timedelta(hours=9), "week")], {})
    assert late.front.words == ["Careful: week limit at 96%"]


def test_a_limit_told_full_is_not_said_to_be_filling_up():
    dash = Dash()
    dash.poll(s("a"))
    dash.poll(s("a", LIFTS))
    dash.engine.usage([near(97, LIFTS + MINUTE)], {})
    assert dash.front.words == ["a: limit until 15:00. c continues then"]


def test_a_limit_with_no_time_is_said_again_once_it_was_low():
    dash = Dash()
    for percent in (90, 91, 10, 90):
        dash.engine.usage([near(percent, None)], {})
    assert dash.front.words == ["Careful: session limit at 90%"] * 2


def test_a_dashboard_that_watches_saves_nothing_and_a_broken_file_is_no_reason_to_fall():
    watching = Dash(acts=False)
    watching.poll(s("a"))
    watching.poll(s("a", LIFTS))
    assert len(watching.front.words) == 1 and watching.front.toasts == []
    assert not (config.config_dir() / limitsaid.FILE).exists()
    config.write_json(limitsaid.FILE, {"limits": [{"account": "me"}, 7, {"account": "me", "label": "", "lifts": "soon", "said": []}]})
    dash = Dash()
    dash.poll(s("a"))
    dash.poll(s("a", LIFTS))
    assert len(dash.front.words) == 1


def test_a_note_of_others_that_turned_leaves_out_who_stopped_at_a_limit_already_told():
    dash = Dash()
    dash.poll(s("a"), s("b"), s("c"))
    dash.poll(s("a", LIFTS))
    dash.poll(s("b", LIFTS), s("c", live_state="idle"))
    assert dash.front.toasts == [["a"], ["c"]]
    assert alerts.LIMIT in {event.kind for event in alerts.session_events(s("b"), s("b", LIFTS))}
