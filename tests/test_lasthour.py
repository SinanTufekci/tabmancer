"""The last hour of the open sessions (lasthour, hourtrace)."""

import json
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from hourworld import the_hour

from tabmancer import config, hourtrace
from tabmancer import lasthour as LH
from tabmancer.sessions import Exit, Session, Status
from tabmancer.teams import Member, Message, Team, TeamState

NOW = 1_790_000_000.0


def test_the_made_up_hour_keeps_the_rules_of_the_shape():
    for minutes in (15, 60, 600):
        hour = the_hour(1_000_000.0, minutes)
        for lane in hour.lanes.values():
            sound(lane)
            assert all(s.end is None or s.end > hour.start for s in lane.stretches)
        assert list(hour.said) == sorted(hour.said, key=lambda s: s.at)
        assert all({s.sender, s.receiver} <= set(hour.lanes) for s in hour.said)
    assert the_hour(5e5) == the_hour(5e5)


def sound(lane):
    assert all(s.state in LH.STATES and (s.end is None or s.start < s.end) for s in lane.stretches)
    assert all(a.end is not None and a.end <= b.start for a, b in zip(lane.stretches, lane.stretches[1:], strict=False))


# --- a world of files --------------------------------------------------------------------------------------

def iso(before):
    """So many minutes before NOW, as a transcript has it."""
    return datetime.fromtimestamp(NOW - before * 60, timezone.utc).isoformat().replace("+00:00", "Z")


def local(before):
    return datetime.fromtimestamp(NOW - before * 60)


def asked(before, text="Go on"):
    return {"type": "user", "timestamp": iso(before), "origin": {"kind": "human"}, "message": {"content": text}}


def reply(before, *blocks, stop="tool_use", mid="m", **more):
    return {"type": "assistant", "timestamp": iso(before), "message": {"id": f"{mid}{before}", "stop_reason": stop, "content": list(blocks)}, **more}


def ends(before, text="Done."):
    return reply(before, {"type": "text", "text": text}, stop="end_turn")


def use(key, command="", name="Bash", **given):
    return {"type": "tool_use", "id": key, "name": name, "input": ({"command": command} if command else {}) | given}


def begun(before, key):
    return {"type": "call-started", "timestamp": iso(before), "toolUseId": key}


def gave(before, key, text="", error=False, **result):
    return {"type": "user", "timestamp": iso(before), "toolUseResult": result or text,
            "message": {"content": [{"type": "tool_result", "tool_use_id": key, "content": text, "is_error": error}]}}


class World:
    def __init__(self, folder):
        self.folder, self.now, self.sessions, self.teams, self.lone = folder, NOW, {}, {}, []
        self.reader = LH.Reader(clock=lambda: self.now)

    def write(self, sid, *records, mode="w"):
        with (self.folder / f"{sid}.jsonl").open(mode, encoding="utf-8", newline="\n") as f:
            f.writelines(json.dumps(r, separators=(",", ":")) + "\n" for r in records)

    def one(self, sid, *records, live="busy", cli="claude", **more):
        self.write(sid, *records)
        self.sessions[sid] = Session(sid, self.folder / f"{sid}.jsonl", title=sid, cli=cli, status=Status.RUNNING, exit=Exit.RUNNING,
                                     live_state=live, **more)
        return self

    def snap(self):
        return SimpleNamespace(sessions=self.sessions, team_states=self.teams, lone_said=self.lone)

    def hour(self, minutes=60.0, **more):
        hour = self.reader.read(self.snap(), self.now - minutes * 60, **more)
        for lane in hour.lanes.values():
            sound(lane)
        return hour

    def told(self, sid, minutes=60.0):
        """Its stretches as (from, to, state) in minutes before NOW."""
        return [(ago(s.start), ago(s.end), s.state) for s in self.hour(minutes).lanes[sid].stretches]


def ago(at):
    return None if at is None else round((NOW - at) / 60, 1)


@pytest.fixture
def world(tmp_path):
    return World(tmp_path)


# --- Claude Code ------------------------------------------------------------------------------------------

def test_what_a_session_did_from_when_to_when_and_when_you_wrote(world):
    world.one("api", asked(50), reply(49, use("a", "npm test", description="Run the tests")), begun(49, "a"), gave(45, "a", "ok"), ends(44),
              asked(20), reply(19, use("b", name="Edit", file_path="C:/shop/src/hook.ts")), gave(18.9, "b"), live="busy")
    lane = world.hour().lanes["api"]
    assert world.told("api") == [(50, 44, LH.WORKING), (44, 20, LH.WAITING), (20, None, LH.WORKING)]
    assert [ago(at) for at in lane.you] == [50, 20]
    assert [(a.words, a.ran, a.ended, ago(a.at), ago(a.end)) for a in lane.acts] == [
        ("Run the tests", "npm test", LH.OK, 49, 45), ("Edit hook.ts", "C:/shop/src/hook.ts", LH.OK, 19, 18.9)]
    assert [s.words for s in lane.stretches] == ["Run the tests", "", "Edit hook.ts"]
    assert all(s.known for s in lane.stretches)


def test_a_reading_goes_on_from_where_the_last_one_stopped_and_an_unchanged_lane_is_equal(world, monkeypatch):
    world.one("api", asked(50), reply(49, use("a", "npm test")), gave(48, "a"))
    first = world.hour()
    taken = []
    monkeypatch.setitem(hourtrace.TAKERS, "claude", lambda trace, line, take=hourtrace._claude: (taken.append(line), take(trace, line)))
    world.now += 30
    second = world.hour()
    assert not taken and first.lanes["api"] == second.lanes["api"] and first.at != second.at
    world.write("api", reply(-0.4, use("b", "npm run lint")), mode="a")
    assert [a.words for a in world.hour().lanes["api"].acts] == ["Run npm test", "Run npm run lint"] and len(taken) == 1


def test_a_long_transcript_is_read_from_just_before_the_time_asked_for(world, monkeypatch):
    fill = "x" * 2000
    world.one("api", *(gave(3000 - n, f"old{n}", fill) for n in range(2900)), reply(95, use("long", "python import.py")), begun(95, "long"))
    took = []
    monkeypatch.setitem(hourtrace.TAKERS, "claude", lambda trace, line, take=hourtrace._claude: (took.append(1), take(trace, line)))
    lane = world.hour().lanes["api"]
    assert len(took) < 400
    assert [(ago(a.at), a.end, a.ended) for a in lane.acts if a.words] == [(95, None, "")]  # begun before the hour, still running
    assert lane.stretches[-1].end is None and ago(lane.stretches[-1].start) >= 95


def test_an_earlier_start_reads_further_back_and_a_later_one_leaves_out(world):
    world.one("api", asked(300), ends(290), asked(30), ends(25), live="idle")
    assert world.told("api")[0] == (290, 30, LH.WAITING)  # it began before the hour
    assert world.told("api", 600)[0] == (300, 290, LH.WORKING)
    assert [s[2] for s in world.told("api", 15)] == [LH.WAITING]


def test_how_a_call_ended(world):
    world.one("api", asked(50), reply(49, use("a", "npm test")), gave(48, "a", "Exit code 1", True),
              reply(47, use("b", "rm -r build")), gave(46, "b", "The user doesn't want to proceed with this tool use.", True),
              reply(45, use("c", "npm run dev")), gave(45, "c", "", backgroundTaskId="t1"), reply(44, use("d", "ls")))
    acts = {a.words: a for a in world.hour().lanes["api"].acts}
    assert [acts[f"Run {w}"].ended for w in ("npm test", "rm -r build", "npm run dev", "ls")] == [LH.FAILED, LH.TURNED_DOWN, "", ""]
    assert acts["Run npm run dev"].end is None
    world.write("api", {"type": "queue-operation", "timestamp": iso(10), "content":
                        "<task-notification><task-id>t1</task-id><status>failed</status></task-notification>"}, mode="a")
    act = next(a for a in world.hour().lanes["api"].acts if "dev" in a.words)
    assert (ago(act.end), act.ended) == (10, LH.FAILED)


def test_a_very_long_record_ends_its_call_without_being_parsed(world, monkeypatch):
    world.one("api", asked(50), reply(49, use("a", name="Read", file_path="C:/shop/plan.png")), gave(48, "a", "y" * (hourtrace.HUGE + 10)),
              reply(47, use("b", "npm test")), gave(46, "b", "n" * (hourtrace.HUGE + 10), True))
    monkeypatch.setattr(hourtrace, "_claude_user", lambda trace, record, at, take=hourtrace._claude_user: (
        pytest.fail("parsed") if len(str(record)) > hourtrace.HUGE else take(trace, record, at)))
    ended = [(a.ended, ago(a.end)) for a in world.hour().lanes["api"].acts]
    assert ended == [(LH.OK, 48), (LH.FAILED, 46)]


def test_the_day_is_kept_and_what_is_older_let_go(world, monkeypatch):
    world.one("api", asked(50), reply(49, use("a", "npm test")), gave(48, "a"), ends(47), live="idle", since=local(47))
    world.hour(600)
    trace = world.reader._traces["api"]
    world.hour()
    assert world.reader._traces["api"] is trace and trace.calls  # Today again reads nothing anew
    world.now += 2 * 86400
    world.hour()
    assert not trace.calls and not trace.you


def test_a_question_stands_from_when_it_was_asked_till_you_answered(world):
    world.one("api", asked(50), reply(40, use("q", name="AskUserQuestion", questions=[{"header": "Auth"}])),
              gave(12, "q", "", answers={"Auth": "JWT"}, questions=[{}]), reply(11, use("a", "ls")))
    assert world.told("api") == [(50, 40, LH.WORKING), (40, 12, LH.ASKS), (12, None, LH.WORKING)]
    assert [ago(at) for at in world.hour().lanes["api"].you] == [50, 12]


def test_a_long_call_nobody_saw_is_not_sure_unless_the_transcript_says_when_it_began(world):
    world.one("old", asked(50), reply(49, use("a", "npm test")), gave(40, "a"), reply(39, use("b", "ls")))
    world.one("new", asked(50), reply(49, use("a", "npm test")), begun(49, "a"), gave(40, "a"), reply(39, use("b", "ls")))
    world.one("held", asked(50), reply(49, use("a", "npm test")), begun(42, "a"), gave(40, "a"), reply(39, use("b", "ls")))
    first, second = reply(49, use("a", "npm test")), reply(48.9, use("b", "npm run lint"))
    second["message"]["id"] = first["message"]["id"]
    world.one("behind", asked(50), first, second, begun(49, "a"), begun(42, "b"), gave(42, "a"), gave(40, "b"))
    lanes = world.hour().lanes
    assert {sid: lane.stretches[0].known for sid, lane in lanes.items()} == {"old": False, "new": True, "held": False, "behind": True}


def test_a_session_whose_process_went_was_not_at_work_all_the_time_since(world):
    world.one("api", asked(50), reply(49, {"type": "thinking", "thinking": ""}), asked(5), reply(4, use("a", "ls")))
    assert world.told("api") == [(50, 49, LH.WORKING), (5, None, LH.WORKING)]


def test_words_tabmancer_gave_it_are_not_yours(world):
    world.one("api", asked(50, "Goal: a shop. You are api."), ends(49), asked(20, "Messages from your team (tabmancer team bus): hi"), ends(19),
              {"type": "user", "timestamp": iso(10), "origin": {"kind": "peer", "name": "lead"}, "isMeta": True, "message": {"content": "hi"}}, ends(9),
              live="idle", since=local(9))
    assert world.hour().lanes["api"].you == ()
    assert [s[2] for s in world.told("api")] == [LH.WORKING] * 3 + [LH.WAITING]


def test_stopped_at_the_limit(world):
    world.one("api", asked(35), reply(30, {"type": "text", "text": "limit"}, isApiErrorMessage=True, error="rate_limit"), asked(10), ends(9), live="idle")
    assert world.told("api")[:2] == [(35, 30, LH.WORKING), (30, 10, LH.LIMIT)]


def test_a_record_of_a_shape_not_known_and_a_file_that_is_gone_tell_nothing(world):
    world.one("api", asked(50), {"type": "assistant", "timestamp": iso(40), "message": "?"}, {"type": "user", "timestamp": "?"}, ends(39), live="idle")
    assert world.told("api")[0] == (50, 39, LH.WORKING)
    (world.folder / "api.jsonl").write_text("", encoding="utf-8")
    assert world.told("api")[-1][1:] == (None, LH.WAITING)  # written anew: read again
    (world.folder / "api.jsonl").unlink()
    world.hour()


# --- the others -------------------------------------------------------------------------------------------

def event(before, kind, **payload):
    return {"type": "event_msg", "timestamp": iso(before), "payload": {"type": kind} | payload}


def test_codex(world):
    call = {"type": "response_item", "timestamp": iso(46), "payload": {
        "type": "custom_tool_call", "name": "exec", "call_id": "c", "input": 'await tools.exec_command({"cmd":"npm test"})'}}
    world.one("cli-tool", event(50, "user_message", message="Add --json"), event(50, "task_started"), call, cli="codex")
    assert [(a.words, a.end) for a in world.hour().lanes["cli-tool"].acts] == [("Run npm test", None)]
    world.write("cli-tool", event(40, "item_completed", item={"type": "CommandExecution", "id": "x", "command": ["bash", "-lc", "npm test"], "exit_code": 1,
                                                              "duration": {"secs": 300, "nanos": 0}}),
                event(30, "exec_approval_request", command=["git", "push"], call_id="p"), event(12, "exec_command_begin", command=["git", "push"], call_id="p"),
                event(11, "exec_command_end", call_id="p", exit_code=0), event(10, "task_complete"), mode="a")
    world.sessions["cli-tool"].live_state, world.sessions["cli-tool"].since = "idle", local(10)
    assert world.told("cli-tool") == [(50, 30, LH.WORKING), (30, 12, LH.NEEDS), (12, 10, LH.WORKING), (10, None, LH.WAITING)]
    lane = world.hour().lanes["cli-tool"]
    assert [(a.words, a.ended, ago(a.at)) for a in lane.acts] == [("Run npm test", LH.FAILED, 45), ("Run git push", LH.OK, 12)]
    assert len(lane.you) == 1


def test_antigravity(world):
    def step(before, kind, content="", **more):
        return {"type": kind, "status": "DONE", "source": "MODEL", "created_at": iso(before), "content": content} | more

    def runs(before, command):
        return step(before, "PLANNER_RESPONSE", tool_calls=[{"name": "run_command", "args": {"CommandLine": json.dumps(command)}}])

    world.one("copy", step(50, "USER_INPUT", "<USER_REQUEST>Write it</USER_REQUEST>", source="USER_EXPLICIT"), runs(49, "npm test"),
              step(48, "GENERIC", "Created At: x\nCompleted At: x\nCommand exited with code 1."), runs(47, "npm run dev"),
              step(47, "GENERIC", "Tool is running as a background task with task id: c/task-1\nTask Description: npm run dev"),
              step(46, "PLANNER_RESPONSE", "All written."), step(20, "SYSTEM_MESSAGE", 'Task id "c/task-1" finished with result:\nCommand exited with code 0.'),
              live="idle", cli="agy", since=local(46))
    assert world.told("copy") == [(50, 46, LH.WORKING), (46, None, LH.WAITING)]
    lane = world.hour().lanes["copy"]
    assert [(a.words, a.ended, ago(a.end)) for a in lane.acts] == [("Run npm test", LH.FAILED, 48), ("Run npm run dev", LH.OK, 20)]
    assert len(lane.you) == 1


# --- the waits as seen, kept -------------------------------------------------------------------------------

def test_an_ok_waited_for_is_noted_and_kept(world):
    world.one("api", asked(50), reply(49, use("a", "npm publish")), live="permission", since=local(49), last_action="Run npm publish")
    world.now = NOW - 30 * 60
    stretch = world.hour().lanes["api"].stretches[-1]
    assert (stretch.state, stretch.end, stretch.words, stretch.known) == (LH.NEEDS, None, "Run npm publish", True)
    world.sessions["api"].live_state, world.sessions["api"].since = "busy", None
    world.write("api", gave(29.9, "a"), mode="a")
    world.now = NOW - 29.9 * 60
    world.reader.look(world.snap())
    world.reader.close()
    world.now, world.reader = NOW, LH.Reader(clock=lambda: world.now)  # tabmancer is started anew
    assert world.told("api") == [(50, 49, LH.WORKING), (49, 29.9, LH.NEEDS), (29.9, None, LH.WORKING)]
    kept = json.loads((config.config_dir() / LH.FILE).read_text(encoding="utf-8"))
    assert "publish" not in json.dumps(kept)  # times and states alone


def test_a_wait_whose_beginning_no_one_tells_is_not_sure(world):
    world.one("api", asked(50), live="permission")
    assert [(s.state, s.known) for s in world.hour().lanes["api"].stretches] == [(LH.WORKING, True), (LH.NEEDS, False)]


def test_old_notes_are_dropped_a_broken_file_is_put_aside_and_a_watching_window_writes_none(world):
    folder = config.config_dir()
    folder.mkdir(parents=True, exist_ok=True)
    (folder / LH.FILE).write_text("{cut", encoding="utf-8")
    world.one("api", asked(5), live="permission", since=local(1))
    world.hour()
    assert (folder / "hours-broken.json").exists() and "api" in json.loads((folder / LH.FILE).read_text(encoding="utf-8"))["waits"]
    world.now += 3 * 86400
    world.sessions = {}
    world.hour()
    assert json.loads((folder / LH.FILE).read_text(encoding="utf-8"))["waits"] == {}
    (folder / LH.FILE).unlink()
    watching = LH.Reader(clock=lambda: world.now, acts=False)
    watching.read(world.snap())
    watching.close()
    assert not (folder / LH.FILE).exists()


def test_a_file_of_another_shape_is_no_error(world):
    folder = config.config_dir()
    folder.mkdir(parents=True, exist_ok=True)
    for text in ("[]", "null", '{"format": 1}', '{"format": 1, "waits": {"a": [[1]]}, "looked": [], "front": []}', '{"format": 9}'):
        (folder / LH.FILE).write_text(text, encoding="utf-8")
        world.reader = LH.Reader(clock=lambda: world.now)
        world.one("api", asked(5))
        world.hour()


# --- messages, and away -----------------------------------------------------------------------------------

def team(name, *members):
    return Team(name, "a goal", "C:/shop", [Member(m, "", lead=n == 0) for n, m in enumerate(members)])


def test_messages_of_a_team_between_teams_and_of_lone_ones_once_each(world):
    for sid in ("s-lead", "s-api", "b-api", "notes"):
        world.one(sid, live="resting")
    s = world.sessions
    shop, bill = team("shop", "lead", "api", "ui"), team("billing", "api")
    across = Message(local(20), "api", "billing-api", "VAT?")
    world.teams = {"shop": TeamState(shop, {"lead": s["s-lead"], "api": s["s-api"], "ui": None},
                                     [Message(local(90), "lead", "api", "old"), Message(local(40), "you", "lead", "hi"), Message(local(30), "lead", "api", "Refunds", "Refunds next"),
                                      Message(local(25), "lead", "ui", "closed"), across]),
                   "billing": TeamState(bill, {"api": s["b-api"]}, [Message(local(20), "shop-api", "api", "VAT?")])}
    world.lone = [Message(local(10), "notes", "shop-lead", "done")]
    assert [(ago(m.at), m.sender, m.receiver, m.gist) for m in world.hour().said] == [
        (30, "s-lead", "s-api", "Refunds next"), (20, "s-api", "b-api", "VAT?"), (10, "notes", "s-lead", "done")]


def test_while_you_were_away(world):
    world.one("old", asked(55), ends(54), live="idle", since=local(54), closing="Long done.")
    world.one("bug", asked(50), ends(20), live="idle", since=local(20), closing="The queue sends it twice.")
    world.one("ship", asked(50), live="permission", since=local(30), last_action="Run npm publish")
    world.one("busy", asked(50), reply(2, use("a", "ls")))
    assert world.hour().away is None  # when you were there is not known
    world.now = NOW - 45 * 60
    world.reader.front(True)
    world.reader.look(world.snap())
    world.now = NOW - 40 * 60
    world.reader.front(False)
    for minutes in range(40, 1, -1):
        world.now = NOW - minutes * 60
        world.reader.look(world.snap())
    assert world.hour().away.end is None
    world.now = NOW - 60
    world.reader.front(True)
    away = world.hour().away
    assert (ago(away.start), ago(away.end)) == (40, 1)
    assert [(m.session, m.what, ago(m.at), m.words) for m in away.missed] == [
        ("ship", LH.NEEDS, 30, "Run npm publish"), ("bug", LH.WAITING, 20, "The queue sends it twice.")]


def test_the_time_before_the_first_window_is_not_called_away(world):
    world.one("api", asked(50), ends(49), live="idle", since=local(49))  # you wrote; then tabmancer was opened for the first time
    world.now = NOW - 60
    world.reader.front(True)
    assert world.hour().away is None


def test_you_were_not_away_where_you_wrote_to_a_session(world):
    world.now = NOW - 40 * 60
    world.reader.front(True)
    world.hour()
    world.reader.front(False)
    world.one("api", *(asked(m) for m in (38, 34, 30, 26, 22, 18.5)), ends(18), live="idle", since=local(18))
    world.now = NOW - 17 * 60
    world.reader.front(True)
    assert world.hour().away is None


def test_the_first_reading_may_stop_in_between(world):
    for n in range(4):
        world.one(f"s{n}", asked(5), ends(4), live="idle")
    hour = world.hour(budget=1e-9)
    assert not hour.whole and len(hour.lanes) == 4
    while not (hour := world.hour(budget=1e-9)).whole:
        pass
    assert all(lane.you for lane in hour.lanes.values())


def test_a_call_the_session_went_on_without_runs_no_more(world):
    world.one("api", asked(50), reply(49, use("a", "npm run dev")), begun(49, "a"), reply(20, use("b", "ls")), gave(19, "b"), live="busy")
    assert world.told("api") == [(50, 49, LH.WORKING), (20, None, LH.WORKING)]  # nothing for half an hour, and no result ever
    assert [a.ended for a in world.hour().lanes["api"].acts] == ["", LH.OK]


def test_the_demo_has_an_hour_to_show(tmp_path, monkeypatch):
    from tabmancer import demo, sessions
    from tabmancer.store import DashboardStore

    for name in demo.ENVIRON:
        monkeypatch.setenv(name, "")  # prepare sets them: put back after the test
    live = demo.prepare(tmp_path / "demo")
    monkeypatch.setattr(sessions, "_agents_json", lambda *a, **k: live)
    snap = DashboardStore(ask_limits=False).poll()
    hour = LH.Reader(acts=False).read(snap)
    assert len(hour.lanes) == len(live) and len(hour.said) == len(demo.TALK)
    for lane in hour.lanes.values():
        sound(lane)
        assert lane.acts and lane.you and all(s.known for s in lane.stretches[:-1])
