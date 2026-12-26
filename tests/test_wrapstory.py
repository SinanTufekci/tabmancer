"""What tabmancer Wrapped tells (wraptell), from made-up counts and transcripts: every fact true, None where nobody
knows, and never a word of what was said."""

from __future__ import annotations

import json
from collections import Counter
from datetime import date, datetime, timedelta, timezone

import pytest

from tabmancer import history, talk, teams, tokens, wrapped, wrapstory, wraptell
from tabmancer.config import config_dir, read_json, write_json
from tabmancer.sessions import Session
from tabmancer.talk import Talk
from tabmancer.tokens import Day, Event, Report, Tokens
from tabmancer.wrapstory import MONTH, WEEK, Past

LAST = date(2026, 12, 24)  # a Thursday
FIRST = LAST - timedelta(days=6)
TEAM = teams.Team("shop", "C:/work/shop", "sell things", [teams.Member("lead", lead=True), teams.Member("ui")],
                  created="2026-12-01T09:00:00")


def moment(day: date, hour: float) -> int:
    return int(datetime.combine(day, datetime.min.time()).timestamp() + hour * 3600)


def made(work: dict[str, list[tuple[date, float, float, int]]], first: date = FIRST - timedelta(days=7), last: date = LAST,
         folders: dict[str, str] | None = None) -> Report:
    """A count: session -> its stretches of work (day, hour it began, hours, tokens), a reply every four minutes."""
    out = Report(first, (last - first).days + 1)
    for sid, stretches in work.items():
        out.clis[sid], out.folders[sid] = "claude", (folders or {}).get(sid, "C:/work/shop")
        for day, begin, long, much in stretches:
            count = int(long * 15) + 1
            for k in range(count):
                use = Tokens(output=much // count)
                out.events.append(Event(sid, moment(day, begin) + 240 * k, "claude-opus-5-5", use, ["Edit"], [f"{sid}/{k % 3}.py"]))
                out.cells.setdefault((sid, day.toordinal()), Tokens()).add(use)
    out.events.sort(key=lambda event: event.at)
    return out


def session(sid: str, title: str = "", cwd: str = "C:/work/shop", tmp=None) -> Session:
    return Session(sid, tmp, cwd=cwd, title=title or sid, started=datetime(2026, 12, 2, 9))


def tell(report, sessions=None, **given):
    given = {"saved": {"shop": TEAM}, "said": {}, "opened": [], "shut": []} | given
    return wraptell.tell(report, sessions or {}, given.pop("last", LAST), given.pop("period", WEEK), **given)


@pytest.fixture
def week():
    wednesday = LAST - timedelta(days=1)
    report = made({"a": [(wednesday, 9, 3, 6000), (FIRST - timedelta(days=2), 9, 1, 900)], "b": [(wednesday, 10, 1, 3000)],
                   "c": [(FIRST, 14, 1, 1000)]}, folders={"c": "C:/work/api"})
    return report, {"a": session("a", "shop-lead"), "b": session("b", "shop-ui"), "c": session("c", "tidy up", "C:/work/api")}


def test_a_week_is_told_by_its_days_its_faces_and_its_teams(week):
    story = tell(*week)
    assert (story.first, story.last, len(story.steps)) == (FIRST, LAST, 7)
    assert story.sessions == 3 and story.tokens == sum(step.tokens for step in story.steps) == sum(f.tokens for f in story.cast)
    assert story.best == 5 and story.steps[5].sessions == 2 and story.steps[1].sessions == 0
    assert story.before == 896  # the week before, not a part of this one
    assert [(f.name, f.lead, f.crew) for f in story.cast] == [("lead", True, 0), ("ui", False, 0), ("api", False, None)]
    assert story.crews[0].faces == (0, 1) and story.crews[0].tint == story.cast[0].tint
    assert story.calls == sum(step.calls for step in story.steps) == sum(sum(f.calls) for f in story.cast) == 78
    assert all(abs(sum(share for _, share in step.parts) - 1) < 1e-9 for step in story.steps if step.tokens)


def test_the_most_at_once_and_the_longest_say_when_and_who(week):
    story = tell(*week)
    assert story.at_once == 2 and story.at_once_at.date() == LAST - timedelta(days=1)
    assert 9.9 < story.at_once_at.hour + story.at_once_at.minute / 60 < 10.1
    assert story.longest_by == 0 and wrapstory.clock(story.longest) == "3h 01m"


def test_what_was_said_is_counted_and_who_said_it_to_whom(week):
    day = (LAST - timedelta(days=1)).toordinal()
    said = {"a": {day: Talk(2, 30, 400, 1, Counter({"shop-ui": 5, "nobody-known": 9})), FIRST.toordinal() - 1: Talk(50, 1, 1, 1)},
            "b": {day: Talk(0, 0, 100, 0, Counter({"shop-lead": 3}))}, "not in the count": {day: Talk(7, 7, 7, 7)}}
    story = tell(*week, said=said)
    assert (story.yours, story.your_words, story.their_words, story.questions) == (2, 30, 500, 1)
    assert story.between == 17 and story.pair == (0, 1, 8)


def test_a_day_nobody_kept_the_talk_of_is_not_made_up(week):
    report, sessions = week
    report.archive[(LAST - timedelta(days=2)).toordinal()] = Day(use=Tokens(output=50_000), sessions=4, seconds=600)
    story = tell(report, sessions)
    assert story.between is None and story.yours is None and story.pair is None
    assert story.at_once == 0 and story.longest == 0  # most of the week is not in the files any more
    assert story.tokens > 50_000 and story.title in wraptell.TITLES and "file" not in story.why


def test_a_day_that_was_kept_with_its_talk_is_told_from_it(week):
    report, sessions = week
    kept = {"yours": 4, "your_words": 40, "their_words": 900, "questions": 2, "between": 11, "at_once": 6,
            "at": moment(LAST - timedelta(days=2), 18), "longest": 14400, "files": 3}
    report.archive[(LAST - timedelta(days=2)).toordinal()] = Day(use=Tokens(output=50_000), sessions=4, seconds=600, said=kept)
    story = tell(report, sessions)
    assert (story.yours, story.between, story.questions) == (4, 11, 2)
    assert story.at_once == 6 and story.at_once_at == datetime(2026, 12, 22, 18) and story.longest == 14400
    assert story.longest_by is None  # it is known how long, not who


def test_back_after_a_restart_only_when_the_computer_went_down_in_between(week):
    report, sessions = week
    at = moment(LAST - timedelta(days=1), 15)
    opened = [{"at": at + k, "session": sid, "how": "resume"} for k, sid in enumerate("ab")] + [{"at": at, "session": "c", "how": "limit"}]
    down = datetime.fromtimestamp(moment(LAST - timedelta(days=1), 13))
    story = tell(report, sessions, opened=opened, shut=[down])
    assert story.back == 2 and story.restart and story.back_at == datetime.fromtimestamp(at)
    assert [face.back for face in story.cast] == [True, True, False]
    early = datetime.fromtimestamp(moment(LAST - timedelta(days=1), 8))  # they worked after it: not why they came back
    assert not tell(report, sessions, opened=opened, shut=[early]).restart


def test_a_title_has_a_true_fact_and_a_quiet_week_has_one_too(week):
    report, sessions = week
    assert tell(report, sessions).title == "The Marathoner" and "3h 01m" in tell(report, sessions).why
    quiet = tell(made({"a": [(LAST, 10, 0.2, 100)]}), {"a": session("a")})
    assert (quiet.title, quiet.why) == ("The Quiet One", "1 session, and room for more")
    nothing = tell(made({}))
    assert (nothing.title, nothing.why) == ("The Quiet One", "No session at all, and that is fine") and nothing.tokens == 0 and nothing.cast == () and nothing.at_once_at is None


def test_the_same_title_is_not_given_week_after_week(week):
    report, sessions = week
    had = tuple(Past(LAST - timedelta(days=7 * k), 4 - k, "The Marathoner", tokens=8000) for k in (2, 1))
    assert tell(report, sessions, album=had).title != "The Marathoner"


def test_a_month_is_four_weeks_and_a_member_is_in_its_crew_once():
    first = LAST - timedelta(days=27)
    work = {f"a{k}": [(first + timedelta(days=7 * k), 9, 1, 1000 + k)] for k in range(4)}
    story = tell(made(work, first), {sid: session(sid, "shop-lead") for sid in work} | {}, period=MONTH)
    assert [step.last - step.first for step in story.steps] == [timedelta(days=6)] * 4 and story.steps[-1].last == LAST
    assert len(story.cast) == 4 and all(face.lead for face in story.cast)
    assert story.crews == () or len(story.crews[0].faces) == 1
    assert story.before is None  # the count does not reach the four weeks before


def test_a_huge_week_keeps_forty_faces_and_whoever_a_fact_is_told_of():
    work = {f"s{k}": [(FIRST, 9 + k % 8, 0.3, 50_000 - k * 100)] for k in range(60)}
    work["last"] = [(LAST, 9, 5, 300)]
    story = tell(made(work), {sid: session(sid) for sid in work})
    assert len(story.cast) == wrapstory.MOST and story.sessions == 61
    assert story.cast[story.longest_by].key == "last"


# --- what is read of the transcripts ------------------------------------------------------------------------

def record(kind: str, day: date, **more) -> dict:
    at = datetime.combine(day, datetime.min.time()).replace(hour=12).astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    return {"type": kind, "timestamp": at, "cwd": "C:/work/demo"} | more


def typed(day: date, text: str, **more) -> dict:
    return record("user", day, message={"role": "user", "content": text}, **more)


def peer(day: date, name: str, mid: str, **more) -> dict:
    origin = {"kind": "peer", "name": name, "msg_id": mid, "body": "SECRET"} | more
    return typed(day, "SECRET", isMeta=True, origin=origin)


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))
    folder = tmp_path / "projects" / "C--work-demo"
    folder.mkdir(parents=True)
    return folder


def write(folder, name: str, records: list[dict], mode: str = "w") -> None:
    with (folder / f"{name}.jsonl").open(mode, encoding="utf-8") as f:
        f.writelines(json.dumps(r, separators=(",", ":")) + "\n" for r in records)


def test_the_talk_is_counted_by_day_and_no_word_of_it_kept(home):
    today = date.today()
    answered = {"questions": [{}, {}], "answers": {"SECRET one": "SECRET", "SECRET two": "SECRET"}}
    write(home, "s1", [
        typed(today, "SECRET words of mine", origin={"kind": "human"}), typed(today, "You just joined the team shop. SECRET"),
        typed(today, "<task-notification>SECRET</task-notification>", origin={"kind": "task-notification"}),
        record("assistant", today, message={"content": [{"type": "text", "text": "SECRET and three more"}]}),
        peer(today, "shop-ui", "m1"), peer(today, "shop-ui", "m1"), peer(today, "shop-ui", "m2", senderTaskId="t"),
        record("user", today, toolUseResult=answered, message={"content": [{"type": "tool_result", "tool_use_id": "x", "content": "SECRET"}]}),
    ])
    one = talk.read(today)["s1"][today.toordinal()]
    assert (one.yours, one.your_words, one.their_words, one.questions, one.heard) == (1, 4, 4, 2, Counter({"shop-ui": 1}))
    assert "SECRET" not in (config_dir() / talk.FILE).read_text(encoding="utf-8")


def test_a_transcript_is_read_on_from_where_it_was_and_back_when_asked(home):
    today, before = date.today(), date.today() - timedelta(days=3)
    write(home, "s1", [typed(before, "one two"), typed(today, "three")])
    assert set(talk.read(today)["s1"]) == {today.toordinal()}
    write(home, "s1", [typed(today, "four")], "a")
    assert talk.read(today)["s1"][today.toordinal()].yours == 2
    both = talk.read(before)["s1"]
    assert both[before.toordinal()].your_words == 2 and both[today.toordinal()].yours == 2  # nothing twice


def test_a_long_transcript_is_begun_where_the_days_begin(home):
    today = date.today()
    old = [typed(today - timedelta(days=20 - k // 200), "x" * 1500) for k in range(3000)]
    write(home, "s1", [*old, typed(today, "here")])
    path = home / "s1.jsonl"
    with path.open("rb") as f:
        at = talk._where(f, datetime.combine(today, datetime.min.time()).timestamp())
        assert path.stat().st_size - at < (2 << 20) and at > 0
    assert talk.read(today)["s1"][today.toordinal()].yours == 1


# --- what is kept ---------------------------------------------------------------------------------------------

def test_a_finished_day_is_kept_with_a_few_numbers(home):
    day = date.today() - timedelta(days=2)
    use = {"input_tokens": 2, "output_tokens": 10}
    write(home, "s1", [typed(day, "do it please"), record("assistant", day, message={
        "id": "m", "model": "claude-opus-5-5", "role": "assistant", "usage": use, "content": [{"type": "text", "text": "done"}]})])
    report = tokens.collect(7)
    assert history.load()[day.toordinal()].said is None  # a count does not wait for it
    assert wraptell.keep(report) and not wraptell.keep(report)
    said = history.load()[day.toordinal()].said
    assert said["yours"] == 1 and said["your_words"] == 3 and said["their_words"] == 1 and said["at_once"] == 1
    assert all(isinstance(number, int) for number in said.values())


def test_the_album_keeps_no_names_and_numbers_its_weeks(home, monkeypatch):
    today = date.today()
    last = wrapstory.finished(today)
    use = {"input_tokens": 2, "output_tokens": 1000}

    def reply(day, n):
        return record("assistant", day, message={"id": f"m{n}", "model": "claude-opus-5-5", "role": "assistant", "usage": use,
                                                  "content": [{"type": "text", "text": "ok"}]}, cwd="C:/work/secret-project")

    write(home, "s1", [typed(last - timedelta(days=15), "go on"), *(reply(last - timedelta(days=d), d) for d in (15, 1))])
    monkeypatch.setattr(wraptell.shutdowns, "recent_shutdowns", list)
    story = wraptell.told(last, today=today, names=True)
    assert story.number == 2 and [past.number for past in story.album] == [1]  # the empty week between has no card
    assert story.names and "secret-project" not in (config_dir() / wraptell.ALBUM).read_text(encoding="utf-8")
    again = wraptell.told(last, today=today)
    assert (again.number, again.title, again.why, again.tokens) == (2, story.title, story.why, story.tokens)
    assert [past.last for past in wraptell.album()] == [last - timedelta(days=14), last]
    month = wraptell.told(last, MONTH, today=today)
    assert [past.last for past in month.album] == [last - timedelta(days=14), last] and month.tokens == 2 * story.tokens


def test_an_album_that_cannot_be_read_is_begun_again(home):
    (config_dir()).mkdir(parents=True, exist_ok=True)
    (config_dir() / wraptell.ALBUM).write_text('{"format": 1, "weeks": [{"last": "x"}, 3, null]}', encoding="utf-8")
    assert wraptell.album() == ()


def replied(home, name: str, days: list[date], cwd: str = "C:/work/demo") -> None:
    write(home, name, [record("assistant", day, cwd=cwd, message={
        "id": f"{name}{n}", "model": "claude-opus-5-5", "role": "assistant", "usage": {"input_tokens": 2, "output_tokens": 1000},
        "content": [{"type": "text", "text": "ok"}]}) for n, day in enumerate(days)])


@pytest.mark.parametrize("wrong", [{"tokens": float("inf")}, {"seconds": float("nan")}, {"number": "x"}, {"faces": {"a": 1}}])
def test_a_week_the_album_has_wrong_is_told_anew(home, monkeypatch, wrong):
    monkeypatch.setattr(wraptell.shutdowns, "recent_shutdowns", list)
    last = wrapstory.finished(date.today())
    replied(home, "s1", [last])
    wraptell.told(last)
    row = read_json(wraptell.ALBUM)["weeks"][0]
    write_json(wraptell.ALBUM, {"format": 1, "weeks": [row | wrong]})
    assert wraptell.told(last).tokens == 1002
    assert [one.last for one in wraptell.album()] == [last]


def test_a_week_told_while_the_clock_was_ahead_does_not_stop_the_album(home, monkeypatch):
    monkeypatch.setattr(wraptell.shutdowns, "recent_shutdowns", list)
    last = wrapstory.finished(date.today())
    replied(home, "s1", [last - timedelta(days=7), last])
    wraptell.told(last)
    before, row = read_json(wraptell.ALBUM)["weeks"]
    ahead = row | {"last": (last + timedelta(days=35)).isoformat(), "number": 9}
    for kept, number in (([before, ahead], 2), ([ahead], 2)):
        write_json(wraptell.ALBUM, {"format": 1, "weeks": kept})
        assert wraptell.told(last).number == number
        assert [one.last for one in wraptell.album()] == [last - timedelta(days=7), last, last + timedelta(days=35)]


def test_a_clock_that_stood_at_1980_is_no_reason_to_tell_two_thousand_weeks(home, monkeypatch):
    monkeypatch.setattr(wraptell.shutdowns, "recent_shutdowns", list)
    monkeypatch.setattr(history, "first_day", lambda: date(1980, 1, 3))
    told, tell_ = [], wraptell.tell
    monkeypatch.setattr(wraptell, "tell", lambda *a, **k: told.append(a[2]) or tell_(*a, **k))
    last = wrapstory.finished(date.today())
    replied(home, "s1", [last])
    assert wraptell.told(last).tokens == 1002 and len(told) == wraptell.OLDEST


def test_a_folder_whose_name_is_not_utf8_is_counted_like_any(home, monkeypatch):
    """Linux: a lone surrogate in the path. It has no UTF-8, and the whole count failed on it."""
    monkeypatch.setattr(wraptell.shutdowns, "recent_shutdowns", list)
    last = wrapstory.finished(date.today())
    replied(home, "s1", [last], cwd="/home/demo/caf\udce9")
    assert wraptell.told(last).tokens == 1002
    assert "caf\\udce9" in (config_dir() / tokens.CACHE_FILE).read_text(encoding="utf-8")


def test_a_week_over_new_year():
    first = date(2027, 12, 31)
    steps = tuple(wrapstory.Step(day := first + timedelta(days=k), day) for k in range(7))
    assert wrapstory.finished(date(2028, 1, 7)) == date(2028, 1, 6) == wrapstory.finished(date(2028, 1, 13))
    assert wrapstory.dates(wrapstory.Story(WEEK, steps)) == "31 Dec 2027 – 6 Jan 2028"


@pytest.mark.parametrize(("name", "shown"), [
    ("api", "api"), ("two\nlines\t here", "two lines here"), ("rocket \U0001f680", "rocket \U0001f680"), ("caf\udce9", "caf"),
    ("the-quick-brown-fox-jumps-over-the-lazy-dog-and-goes-home-again", "the-quick-brown-fox-jumps-o…")])
def test_a_name_is_one_line_and_not_a_long_one(name, shown):
    story = wrapstory.Story(WEEK, (), names=True)
    assert story.called(wrapstory.Face("a", name=name)) == shown and len(shown) <= wrapstory.NAME


def test_wrapped_itself_is_as_it_was():
    assert wrapped.TOKENS_A_NOVEL and wrapped.week  # the terminal's card counts for itself


def test_a_packed_codex_rollout_is_read_once_until_it_changes(tmp_path, monkeypatch):
    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path / "config"))
    path, reads = tmp_path / "rollout-1.jsonl.zst", []
    path.write_bytes(b"packed")
    line = json.dumps({"timestamp": "2026-03-02T12:00:00Z", "type": "event_msg",
                       "payload": {"type": "user_message", "message": "Bill the shop"}}).encode() + b"\n"
    monkeypatch.setattr("tabmancer.codex._unzstd", lambda raw: reads.append(raw) or line * (len(reads) // 2 + 1))
    monkeypatch.setattr(talk.tokens, "_files", lambda begin: [(path, "one", "codex")])

    def yours():
        return sum(day.yours for day in talk.read(date(2026, 3, 1))["one"].values())

    assert (yours(), yours(), len(reads)) == (1, 1, 1)
    path.write_bytes(b"packed, and more")
    assert (yours(), yours(), len(reads)) == (2, 2, 2)
