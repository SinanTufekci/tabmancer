"""Which agy conversations are open, and where they are: an agy at its prompt is open and waits for you
(not cut off); a team member's conversation is in its project, not its team's bus folder; one-shot agy
runs that Claude Code sessions make through an MCP tool are listed only with all sessions (X).

No real process is listed: conftest has agy._running_agys say nothing is known, and these tests put a
made-up list of what the running agys resume in its place."""

from __future__ import annotations

import json
import os
import sqlite3
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from tabmancer import agy, store, teambus, teams, viewmodel, winprocs
from tabmancer.sessions import Exit, Session, Status

SID = "60652c6d-0000-4000-8000-000000000001"
OTHER = "0b418506-0000-4000-8000-000000000002"
REAL_RUNNING_AGYS = agy._running_agys  # before conftest stands in for it
REAL_AGY_PROCESSES = agy._agy_processes


@pytest.fixture
def agy_home(tmp_path, monkeypatch):
    home = tmp_path / "agy"
    (home / "conversations").mkdir(parents=True)
    monkeypatch.setattr(agy, "home", lambda: home)
    monkeypatch.setenv(teambus.BUS_ENV, str(tmp_path / "bus"))
    return home


def running(monkeypatch, *resumed: str) -> None:
    """The agys running now, each by the conversation its command line resumes ("" for none)."""
    monkeypatch.setattr(agy, "_running_agys", lambda: list(resumed))


def index(home: Path, *rows: tuple[str, list[Path], int]) -> None:
    """agy's index: one row per (conversation, its workspace folders, not_fully_idle), modified now."""
    con = sqlite3.connect(home / agy.INDEX)
    con.execute("CREATE TABLE conversation_summaries (conversation_id text, title text, preview text, "
                "step_count integer, last_modified_time datetime, workspace_uris text, status text, "
                "nesting_depth integer, not_fully_idle numeric, killed numeric)")
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S.0000000+00:00")
    con.executemany("INSERT INTO conversation_summaries VALUES (?,?,?,?,?,?,?,?,?,?)",
                    [(sid, f"work {sid[:4]}", f"[tabmancer:shop-ui] work {sid[:4]}", 3, now,
                      "[" + ",".join(f'"{folder.as_uri()}"' for folder in folders) + "]",
                      "CASCADE_RUN_STATUS_IDLE", 0, loaded, 0) for sid, folders, loaded in rows])
    con.commit()
    con.close()


def steps(home: Path, sid: str, statuses: list[int]) -> None:
    con = sqlite3.connect(home / "conversations" / f"{sid}.db")
    con.execute("CREATE TABLE steps (idx integer PRIMARY KEY, step_type integer, status integer)")
    con.executemany("INSERT INTO steps VALUES (?, 132, ?)", list(enumerate(statuses)))
    con.commit()
    con.close()


def found(sid: str = SID) -> Session:
    return next(s for s in agy.find(2) if s.session_id == sid)


# --- where it is: the project, not the bus -------------------------------------------------------------

def test_a_team_members_folder_is_its_project_not_its_bus(agy_home, tmp_path):
    project = tmp_path / "shop"
    index(agy_home, (SID, [tmp_path / "bus" / "shop", project], 0))  # agy lists the --add-dir first
    assert found().cwd == str(project)


@pytest.mark.parametrize("bus", ["temp", "env"])
def test_every_bus_place_is_passed_over(agy_home, tmp_path, monkeypatch, bus):
    if bus == "temp":
        monkeypatch.delenv(teambus.BUS_ENV)
        root = Path(tempfile.gettempdir()) / teambus.BUS_FOLDER
    else:
        root = tmp_path / "bus"
    project = tmp_path / "shop"
    uris = f'["{(root / "shop").as_uri()}","{project.as_uri()}"]'
    assert agy._folder(uris) == str(project)
    assert agy._folder(f'["{project.as_uri()}","{(root / "shop").as_uri()}"]') == str(project)


def test_a_conversation_in_the_bus_alone_keeps_it(tmp_path, monkeypatch):
    monkeypatch.setenv(teambus.BUS_ENV, str(tmp_path / "bus"))
    bus = tmp_path / "bus" / "shop"
    assert agy._folder(f'["{bus.as_uri()}"]') == str(bus)
    near = tmp_path / "bus-other" / "shop"  # a folder whose name only starts the same is no bus
    assert agy._folder(f'["{near.as_uri()}","{(tmp_path / "x").as_uri()}"]') == str(near)
    assert agy._folder("") == "" and agy._folder("not json") == "" and agy._folder('["https://x"]') == ""


def test_the_member_is_found_in_its_team(agy_home, tmp_path):
    """The seam: the index row, find, the team's member (by the tag of its first prompt, in its folder)."""
    project = tmp_path / "shop"
    project.mkdir()
    team = teams.new_team("shop", str(project), "Build it",
                          teams.parse_members("lead: plans @opus\nui: screens @agy", lead_ok=True))
    team.created = "2000-01-01T00:00:00+00:00"
    index(agy_home, (SID, [tmp_path / "bus" / "shop", project], 0))
    session = found()
    assert teams.member_sessions(team, [session], {})["ui"].session_id == SID
    assert teams.member_of(session, {"shop": team}) is not None  # so c resumes it as the member


# --- whether it is open ---------------------------------------------------------------------------------

@pytest.mark.parametrize("command", [
    f'"C:\\Users\\me\\AppData\\Local\\agy\\bin\\agy.exe" --conversation {SID}',
    f"agy --conversation={SID} --mode auto",
    f'agy --mode auto --conversation "{SID}" -i "go on"',
])
def test_the_id_is_all_that_is_taken_from_a_command_line(command):
    assert agy.conversation_arg(command) == SID


@pytest.mark.parametrize("command", ["agy", "agy -p hello", f"agy --conversations {SID}", f"agy -i --conversation{SID}",
                                     "agy --conversation ../../x", ""])
def test_no_id_without_one(command):
    assert agy.conversation_arg(command) == ""


def test_the_running_agys_are_read_by_pid_on_windows(monkeypatch):
    from tabmancer import actor

    monkeypatch.setattr(agy, "_agy_processes", REAL_AGY_PROCESSES)  # conftest's stand-in out
    monkeypatch.setattr(agy.sys, "platform", "win32")
    monkeypatch.setattr(agy, "_windows_pids", lambda exe: [11, 12, 13] if exe == "agy.exe" else [])
    lines = {11: ("1", f"agy --conversation {SID}"), 12: ("2", "agy -p hi")}
    monkeypatch.setattr(actor, "process", lambda pid: lines.get(pid))  # 13: gone since the snapshot
    assert REAL_RUNNING_AGYS() == [SID, "", ""]
    assert REAL_AGY_PROCESSES() == [(11, SID), (12, ""), (13, "")]  # with their pids
    monkeypatch.setattr(agy, "_windows_pids", lambda exe: None)  # the snapshot failed
    assert REAL_RUNNING_AGYS() is None
    monkeypatch.setattr(agy.sys, "platform", "linux")  # processes are listed on Windows only
    assert REAL_RUNNING_AGYS() is None


@pytest.mark.parametrize(("resumed", "opened"), [
    ((SID,), {SID}),  # resumed by id: that one; a row marked loaded is another agy's, gone
    ((SID, ""), {SID, OTHER}),  # one started fresh: the rows marked loaded too
    ((), set()),  # no agy runs: none, marked loaded or not
])
def test_the_open_conversations(agy_home, tmp_path, monkeypatch, resumed, opened):
    index(agy_home, (OTHER, [tmp_path], 1), (SID, [tmp_path], 0))
    running(monkeypatch, *resumed)
    assert agy.open_conversations() == opened


def test_nothing_known_of_processes_is_none(agy_home, tmp_path):
    index(agy_home, (SID, [tmp_path], 1))
    assert agy.open_conversations() is None  # conftest: nothing is listed


def test_an_agy_at_its_prompt_is_open_and_waits_for_you(agy_home, tmp_path, monkeypatch):
    """The case seen: resumed in a tab, its turn over (its newest step done), its row marked loaded."""
    index(agy_home, (SID, [tmp_path], 1))
    steps(agy_home, SID, [3, 2, 3])
    running(monkeypatch, SID)
    session = found()
    assert (session.exit, session.status, session.live_state) == (Exit.RUNNING, Status.RUNNING, "idle")
    assert viewmodel.label_of(session)[0] == "waiting for you"


@pytest.mark.parametrize(("newest", "state"), [(2, "busy"), (8, "busy"), (9, "permission")])
def test_an_open_agy_at_work_or_held(agy_home, tmp_path, monkeypatch, newest, state):
    index(agy_home, (SID, [tmp_path], 0))
    steps(agy_home, SID, [3, newest])
    running(monkeypatch, SID)
    assert (found().exit, found().live_state) == (Exit.RUNNING, state)


@pytest.mark.parametrize("resumed", [(), (OTHER,), None])
def test_marked_loaded_with_no_agy_on_it_is_cut_off(agy_home, tmp_path, monkeypatch, resumed):
    """No agy has it (none runs, or each runs another): it stopped while loaded. With nothing known of
    processes (None), as before."""
    index(agy_home, (SID, [tmp_path], 1))
    if resumed is not None:
        running(monkeypatch, *resumed)
    session = found()
    assert (session.exit, session.status) == (Exit.UNKNOWN, Status.CUT_OFF)


def open_session(state: str = "idle", sid: str = SID) -> Session:
    return Session(session_id=sid, path=None, cwd="", cli="agy", exit=Exit.RUNNING, status=Status.RUNNING,
                   live_state=state)


def test_a_poll_closes_one_no_agy_has_any_more(agy_home, monkeypatch):
    running(monkeypatch)
    for state in ("idle", "resting", "busy", "aside"):
        fresh = agy.live_updates({SID: open_session(state)})[SID]
        assert (fresh.exit, fresh.status, fresh.live_state, fresh.aside) == (Exit.UNKNOWN, Status.DONE, "", [])


def test_a_fresh_idle_agy_with_active_wal_stays_open_until_process_exits(agy_home, tmp_path, monkeypatch):
    """A freshly started agy (no --conversation arg) flips not_fully_idle=0 once its turn ends and it waits
    at the prompt, while keeping a non-empty .db-wal open until exit; checkpointed 0-byte WALs are closed."""
    from tabmancer import context

    index(agy_home, (SID, [tmp_path], 0), (OTHER, [tmp_path], 0))
    steps(agy_home, SID, [3, 2, 3])
    (agy_home / "conversations" / f"{SID}.db-wal").write_bytes(b"active wal bytes")
    (agy_home / "conversations" / f"{OTHER}.db-wal").write_bytes(b"")  # checkpointed on clean exit

    running(monkeypatch, "")  # one fresh unnamed agy.exe running
    assert agy.open_conversations() == {SID}
    session = found(SID)
    assert (session.exit, session.status, session.live_state) == (Exit.RUNNING, Status.RUNNING, "idle")
    assert viewmodel.label_of(session)[0] == "waiting for you"
    assert found(OTHER).exit is Exit.UNKNOWN  # 0-byte WAL is not open

    running(monkeypatch)  # agy.exe closed: SID drops cleanly to done
    assert agy.open_conversations() == set()
    assert context.window("gemini-4-neon-high") == context.LARGE
    assert context.window("gemini-4-hydrogen-high") == context.LARGE


def test_a_poll_keeps_one_still_open_as_it_is(agy_home, monkeypatch):
    running(monkeypatch, SID)
    assert agy.live_updates({SID: open_session("idle")}) == {}
    assert agy.live_updates({SID: open_session("resting")}) == {}  # store.rest's word for a member's idle
    steps(agy_home, SID, [3, 2])
    busy = agy.live_updates({SID: open_session("idle")})[SID]
    assert busy.live_state == "busy" and busy.calling  # a step that runs: a tool, a command


@pytest.mark.parametrize("opened", [{SID}, set()])
@pytest.mark.parametrize(("newest", "calling"), [(2, True), (8, False)])  # a tool runs; the model writes
def test_a_step_that_writes_is_no_call_running(agy_home, opened, newest, calling):
    steps(agy_home, SID, [3, newest])
    told = agy.with_live_state(open_session("idle"), opened=opened)
    assert told.live_state == "busy" and told.calling is calling
    assert agy.with_live_state(told, opened=opened) is told  # nothing new


def test_with_nothing_known_a_poll_leaves_an_idle_one(agy_home):
    """Not Windows: no process list; an open one at its prompt (a team member's, by its runner) stays."""
    assert agy.live_updates({SID: open_session("idle"), "agy:ui": open_session("idle", "agy:ui")}) == {}


def test_a_poll_lists_the_processes_once_and_only_for_agy(agy_home, monkeypatch):
    asked = []
    monkeypatch.setattr(agy, "_running_agys", lambda: asked.append(1) or [SID])
    claude = Session(session_id="c1", path=None, cwd="", cli="claude")
    assert agy.live_updates({"c1": claude}) == {} and asked == []
    agy.live_updates({SID: open_session(), OTHER: open_session(sid=OTHER), "c1": claude})
    assert asked == [1]


# --- one-shot runs from Claude Code sessions ------------------------------------------------------------

def scratchpad(*inside: str) -> Path:
    return Path(tempfile.gettempdir(), "claude", "C--work-shop", "3f277554-0000-4000-8000-000000000003",
                "scratchpad", *inside)


@pytest.mark.parametrize(("folder", "tool"), [
    (scratchpad(), True), (scratchpad("ws", "agy"), True),
    (Path(tempfile.gettempdir(), "claude", "x", "scratchpad"), False),  # not the shape
    (Path(tempfile.gettempdir(), "elsewhere", "a", "b", "scratchpad"), False),
    (Path("C:/work/claude/a/b/scratchpad"), False),  # not in the temp folder
])
def test_a_claude_scratchpad_is_a_tool_call(folder, tool):
    assert agy._is_tool_call(str(folder)) is tool


def test_tool_calls_are_listed_only_with_all_sessions(agy_home, tmp_path, monkeypatch):
    index(agy_home, (SID, [tmp_path / "shop"], 0), (OTHER, [scratchpad("ws")], 0))
    monkeypatch.setattr(store, "other_clis", lambda: ["agy"])
    assert [s.session_id for s in store.listed_others(2, include_all=False)] == [SID]
    assert {s.session_id for s in store.listed_others(2, include_all=True)} == {SID, OTHER}


def test_checkpointed_wal_with_active_shm_stays_open_and_closes_when_shm_removed(agy_home, tmp_path, monkeypatch):
    """In SQLite WAL mode a mid-session checkpoint truncates .db-wal to 0 bytes while .db-shm stays open;
    with experimental telemetry enabled, the session stays online until .db-shm is removed; in default
    safe mode, .db-shm sidecar scanning is disabled."""
    index(agy_home, (SID, [tmp_path], 0), (OTHER, [tmp_path], 0))
    steps(agy_home, SID, [3, 2, 3])
    conv = agy_home / "conversations"
    wal = conv / f"{SID}.db-wal"
    shm = conv / f"{SID}.db-shm"
    wal.write_bytes(b"")  # checkpointed 0-byte WAL
    shm.write_bytes(b"\x00" * 32768)  # live SQLite WAL shared-memory index

    # Default safe mode: .db-shm sidecar scanning is off -> only explicitly named OTHER is open
    running(monkeypatch, OTHER)
    assert agy.open_conversations() == {OTHER}

    # Opt-in experimental telemetry: SID stays online via its live .db-shm
    monkeypatch.setattr(agy, "_experimental_telemetry", lambda: True)
    assert agy.open_conversations() == {OTHER, SID}
    session = found(SID)
    assert (session.exit, session.status, session.live_state) == (Exit.RUNNING, Status.RUNNING, "idle")

    # On clean exit SQLite deletes .db-shm -> SID drops cleanly offline
    shm.unlink()
    assert agy.open_conversations() == {OTHER}
    assert found(SID).exit is Exit.UNKNOWN


def test_transient_sqlite_lock_preserves_live_state_without_flickering(agy_home, monkeypatch):
    """When SQLite hits brief checkpoint contention (_DB_LOCKED), an open session keeps its current live_state."""
    steps(agy_home, SID, [3, 2])
    monkeypatch.setattr(agy, "_newest_step", lambda _sid: agy._DB_LOCKED)
    busy = open_session("busy")
    assert agy.with_live_state(busy, opened={SID}) is busy
    assert agy.with_live_state(busy, opened=set()) is busy


def test_stale_closed_db_with_fresh_shm_and_empty_wal_is_not_open(agy_home, tmp_path, monkeypatch):
    """A read-only SQLite open on an old WAL-mode db can leave a fresh .db-shm and 0-byte .db-wal
    behind; neither _active_shm nor _db_touched may treat that old conversation as open."""
    index(agy_home, (SID, [tmp_path], 0), (OTHER, [tmp_path], 0))
    steps(agy_home, SID, [3])
    conv = agy_home / "conversations"
    db = conv / f"{SID}.db"
    old_ts = (datetime.now() - timedelta(days=2)).timestamp()
    os.utime(db, (old_ts, old_ts))
    (conv / f"{SID}.db-wal").write_bytes(b"")  # empty 0-byte WAL touched NOW
    (conv / f"{SID}.db-shm").write_bytes(b"\x00" * 32768)  # SHM touched NOW

    running(monkeypatch, OTHER)
    assert agy._active_shm(SID) is False
    assert agy.open_conversations() == {OTHER}
    touched = agy._db_touched(SID)
    assert touched is not None and datetime.now() - touched > timedelta(days=1)
    assert found(SID).exit is Exit.UNKNOWN


def test_with_live_state_on_closed_wal_db_never_creates_shm_sidecar(agy_home, tmp_path, monkeypatch):
    """Inspecting closed WAL-mode conversations (both >5h old and within the 5h quota window)
    must not create .db-shm or .db-wal sidecar files on disk."""
    conv = agy_home / "conversations"
    for sid, age in ((SID, timedelta(days=3)), (OTHER, timedelta(hours=1))):
        db = conv / f"{sid}.db"
        con = sqlite3.connect(db)
        con.execute("PRAGMA journal_mode=WAL")
        con.execute("CREATE TABLE steps (idx INTEGER, step_type INTEGER, status INTEGER, metadata BLOB, step_payload BLOB)")
        con.execute("INSERT INTO steps VALUES (1, 132, 3, NULL, NULL)")
        con.commit()
        con.close()
        # Clean close deletes -wal/-shm; ensure they are absent and age the db
        for suffix in ("-wal", "-shm"):
            side = conv / f"{sid}.db{suffix}"
            if side.exists():
                side.unlink()
        ts = (datetime.now() - age).timestamp()
        os.utime(db, (ts, ts))

    index(agy_home, (SID, [tmp_path], 0), (OTHER, [tmp_path], 0))
    running(monkeypatch)
    agy.find(14)
    for sid in (SID, OTHER):
        assert not (conv / f"{sid}.db-shm").exists()
        assert not (conv / f"{sid}.db-wal").exists()




def test_the_setting_is_read_once_for_many_conversations_and_only_those_with_a_log_are_looked_at(
        agy_home, tmp_path, monkeypatch):
    conversations = tmp_path / "home" / "conversations"
    conversations.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(agy, "home", lambda: tmp_path / "home")
    (conversations / f"{SID}.db").write_bytes(b"db")
    (conversations / f"{SID}.db-wal").write_bytes(b"written")
    read, looked = [], []
    real = agy._active_wal
    monkeypatch.setattr(agy, "_experimental_telemetry", lambda: read.append(1) or False)
    monkeypatch.setattr(agy, "_active_wal", lambda sid, **how: looked.append(sid) or real(sid, **how))
    rows = [{"conversation_id": f"aaaaaaaa-{n:04d}"} for n in range(200)] + [{"conversation_id": SID}]
    assert agy._loaded_live(rows) == {SID}
    assert (len(read), looked) == (1, [SID])


# --- marked loaded by an agy that is gone ----------------------------------------------------------------

FRESH_AGYS = [(41, ""), (42, "")]  # two agys started fresh: neither names its conversation


@pytest.fixture
def marked(agy_home, tmp_path, monkeypatch):
    """SID marked loaded and last written ten days ago; the agys running began an hour ago. Gives the
    pids Windows says have its db open (to change), and every time it was asked."""
    index(agy_home, (SID, [tmp_path], 1))
    steps(agy_home, SID, [3])
    old = (datetime.now() - timedelta(days=10)).timestamp()
    os.utime(agy_home / "conversations" / f"{SID}.db", (old, old))
    monkeypatch.setattr(agy, "_started", lambda pid: datetime.now() - timedelta(hours=1))
    monkeypatch.setattr(agy, "_held", {})
    running(monkeypatch, "", "")
    holding: set[int] | None = set()
    asked: list[Path] = []

    class Windows:
        by = holding
        times = asked

    monkeypatch.setattr(winprocs, "holders", lambda path: asked.append(path) or Windows.by)
    monkeypatch.setattr(winprocs, "may_wait", lambda: True)
    return Windows


def opened() -> set[str] | None:
    return agy.open_conversations(processes=FRESH_AGYS)


def test_one_left_marked_by_an_agy_that_is_gone_is_not_open_and_windows_is_asked_once(marked, monkeypatch):
    assert [opened() for _ in range(5)] == [set()] * 5
    assert len(marked.times) == 1
    now = agy.time.monotonic()
    monkeypatch.setattr(agy.time, "monotonic", lambda: now + agy.HELD_FOR + 1)
    marked.by = {42}  # gone back to with /resume since
    assert opened() == {SID}


@pytest.mark.parametrize("by", [{42}, None])
def test_an_old_one_an_agy_has_open_stays_open_and_so_does_one_nobody_can_tell_of(marked, by):
    marked.by = by
    assert opened() == {SID}


def test_only_an_agy_counts_as_having_it_open(marked):
    marked.by = {99}  # a backup, an antivirus, tabmancer itself
    assert opened() == set()


def test_one_written_since_an_agy_began_is_open_and_windows_is_not_asked(marked, agy_home):
    os.utime(agy_home / "conversations" / f"{SID}.db")
    assert opened() == {SID}
    assert marked.times == []


def test_a_windows_own_thread_never_waits_for_the_answer(marked, monkeypatch):
    monkeypatch.setattr(winprocs, "may_wait", lambda: False)
    assert opened() == {SID}  # as it was before: nothing is known
    assert marked.times == []


@pytest.mark.parametrize(("last", "status"), [
    ({"type": "PLANNER_RESPONSE", "status": "DONE", "content": "Waiting for the team."}, Status.DONE),
    ({"type": "PLANNER_RESPONSE", "status": "DONE", "tool_calls": [{"name": "run_command"}]}, Status.CUT_OFF),
])
def test_one_left_marked_whose_turn_was_over_is_done_not_cut_off(marked, last, status):
    """What kept it 'not fully idle' was a command in the background (its listen), gone with its agy."""
    path = agy.transcript_path(SID)
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(last) + "\n", encoding="utf-8")
    session = agy._session_from_row(agy._rows()[0], opened=opened(), processes=FRESH_AGYS)
    assert (session.exit, session.status) == (Exit.UNKNOWN, status)


def test_holding_cache_invalidates_on_pid_change_caches_none_and_serves_main_thread(marked, monkeypatch):
    # Cold cache with holders() returning None caches None and only asks Windows once.
    marked.by = None
    assert [opened() for _ in range(3)] == [{SID}] * 3
    assert len(marked.times) == 1

    # Opening/closing an agy changes the running pid set and immediately re-asks before HELD_FOR.
    marked.by = set()
    other_agys = [(41, ""), (43, "")]
    assert agy.open_conversations(processes=other_agys) == set()
    assert len(marked.times) == 2

    # Warm cache serves the drawing main thread (may_wait() == False) without calling holders().
    monkeypatch.setattr(winprocs, "may_wait", lambda: False)
    assert agy.open_conversations(processes=other_agys) == set()
    assert len(marked.times) == 2

    # fresh=True bypasses the cache; invalid/non-UUID conversation ids never ask Windows.
    monkeypatch.setattr(winprocs, "may_wait", lambda: True)
    marked.by = {43}
    assert agy._agys_holding(SID, [41, 43], fresh=True) == {43}
    assert len(marked.times) == 3
    assert agy._agys_holding("agy:ui", [41, 43]) is None
    assert len(marked.times) == 3


def test_left_marked_uses_oldest_agy_start_wal_slack_and_handles_missing_db_or_start(marked, agy_home, monkeypatch):
    # Two unnamed agys with different start times: oldest (3h ago) sets `since`, so a db written 2h ago
    # is still considered written since an agy began (would fail if max() were used instead of min()).
    starts = {41: datetime.now() - timedelta(hours=3), 42: datetime.now() - timedelta(minutes=10)}
    monkeypatch.setattr(agy, "_started", lambda pid: starts.get(pid))
    two_hours_ago = (datetime.now() - timedelta(hours=2)).timestamp()
    os.utime(agy_home / "conversations" / f"{SID}.db", (two_hours_ago, two_hours_ago))
    assert opened() == {SID}
    assert marked.times == []

    # Within WAL_SLACK before the oldest agy started: still treated as open without asking Windows.
    just_before = (starts[41] - agy.WAL_SLACK / 2).timestamp()
    os.utime(agy_home / "conversations" / f"{SID}.db", (just_before, just_before))
    assert opened() == {SID}
    assert marked.times == []

    # Older than since - WAL_SLACK: checked with holders() and found stale.
    long_before = (starts[41] - agy.WAL_SLACK - timedelta(minutes=5)).timestamp()
    os.utime(agy_home / "conversations" / f"{SID}.db", (long_before, long_before))
    assert opened() == set()
    assert len(marked.times) == 1

    # When _started returns None for all unnamed agys, _left_marked is skipped and SID stays open.
    monkeypatch.setattr(agy, "_started", lambda _pid: None)
    assert opened() == {SID}
    assert len(marked.times) == 1

    # Missing .db file (touched is None): _left_marked returns False without calling holders().
    monkeypatch.setattr(agy, "_started", lambda pid: starts.get(pid))
    (agy_home / "conversations" / f"{SID}.db").unlink()
    assert opened() == {SID}
    assert len(marked.times) == 1
