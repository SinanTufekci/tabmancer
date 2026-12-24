"""Enter on an open agy: its tab is found by the name tabmancer gave it (kept now that agy and Codex tabs are
opened with --suppressApplicationTitle) and, for a tab opened by hand, by its process. Nothing here touches a
real tab or process: conftest stands the finders in, and these tests put made-up ones in their place."""

from __future__ import annotations

import subprocess
import sys

import pytest

from tabmancer import actions, agy, focus, teambus, typein, winprocs
from tabmancer.launch import Launch, Mode, windows_terminal_command
from tabmancer.sessions import Exit, Session

SID = "60652c6d-0000-4000-8000-000000000001"
OTHER = "0b418506-0000-4000-8000-000000000002"
THIRD = "5c1d7e22-0000-4000-8000-000000000003"
REAL_TYPE_INTO = typein.type_into
REAL_RUNNING_AGYS = agy._running_agys  # before conftest stands in for them
REAL_FOCUS_PROCESS = focus.focus_process


def launching(cli: str, title: str = "shop (agy)") -> Launch:
    return Launch(title=title, cwd="C:/work/shop", mode=Mode.NEW, session_id="", cli=cli)


def session(cli: str = "agy", sid: str = SID) -> Session:
    return Session(session_id=sid, path=None, cwd="C:/work/shop", title="shop (agy)", exit=Exit.RUNNING,
                   live_state="idle", cli=cli)


# --- the tab keeps its name --------------------------------------------------------------------

@pytest.mark.parametrize("cli, kept", [("agy", True), ("codex", True), ("claude", False)])
def test_a_tab_of_a_cli_that_names_nothing_keeps_the_title_it_was_opened_with(cli, kept):
    args = windows_terminal_command([launching(cli)], window="0")
    assert ("--suppressApplicationTitle" in args) is kept
    if kept:  # an option of new-tab, before what it runs
        assert args.index("--title") < args.index("--suppressApplicationTitle") < args.index("-d")


def test_each_tab_of_a_batch_says_so_for_itself():
    args = windows_terminal_command([launching("agy", "a"), launching("claude", "b"), launching("codex", "c")], "0")
    tabs = " ".join(args).split(" ; ")
    assert [("--suppressApplicationTitle" in tab) for tab in tabs] == [True, False, True]


# --- which agy it is ----------------------------------------------------------------------------

def test_a_resumed_agy_is_the_one_that_names_the_conversation():
    assert agy.choose_pid([(10, SID), (11, OTHER), (12, "")], SID, {SID}) == 10
    assert agy.choose_pid([(10, SID), (11, OTHER)], OTHER, set()) == 11


def test_two_agys_naming_the_same_conversation_are_not_told_apart():
    assert agy.choose_pid([(10, SID), (11, SID)], SID, {SID}) is None


def test_a_fresh_agy_counts_only_when_it_is_the_only_one_naming_nothing_and_the_conversation_is_the_one_left():
    assert agy.choose_pid([(10, "")], SID, {SID}) == 10
    assert agy.choose_pid([(10, ""), (11, OTHER)], SID, {SID, OTHER}) == 10  # OTHER is accounted for by its agy
    assert agy.choose_pid([(10, ""), (11, "")], SID, {SID}) is None  # two fresh: never a guess
    assert agy.choose_pid([(10, "")], SID, {SID, OTHER}) is None  # two conversations the one fresh agy may hold
    assert agy.choose_pid([(10, "")], SID, set()) is None  # nothing marks it loaded
    assert agy.choose_pid([(10, "")], SID, {OTHER}) is None  # another is the loaded one
    assert agy.choose_pid([], SID, {SID}) is None
    assert agy.choose_pid([(10, "")], "", {""}) is None


def test_the_pid_is_looked_up_from_the_running_agys_and_the_index(monkeypatch):
    monkeypatch.setattr(agy, "_agy_processes", lambda: [(10, ""), (11, OTHER)])
    monkeypatch.setattr(agy, "_rows", lambda: [{"conversation_id": SID, "not_fully_idle": 1},
                                               {"conversation_id": OTHER, "not_fully_idle": 1},
                                               {"conversation_id": THIRD, "not_fully_idle": 0}])
    assert agy.pid_for(SID) == 10 and agy.pid_for(OTHER) == 11
    assert agy.pid_for(THIRD) is None  # no agy has it
    monkeypatch.setattr(agy, "_agy_processes", lambda: None)  # processes not listed here
    assert agy.pid_for(SID) is None
    monkeypatch.setattr(agy, "_agy_processes", list)
    assert agy.pid_for(SID) is None


def test_running_agys_are_the_conversations_of_the_processes_listed(monkeypatch):
    monkeypatch.setattr(agy, "_agy_processes", lambda: [(10, SID), (11, "")])
    assert REAL_RUNNING_AGYS() == [SID, ""]  # the real function over a made-up listing
    monkeypatch.setattr(agy, "_agy_processes", lambda: None)
    assert REAL_RUNNING_AGYS() is None


# --- the tab, by its title first, then by its process ---------------------------------------------

@pytest.fixture
def windows(monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")


def test_the_title_is_looked_for_first_and_the_process_only_when_it_finds_nothing(monkeypatch, windows):
    asked = []
    monkeypatch.setattr(focus, "focus_tab", lambda title: asked.append(("title", title)) or True)
    monkeypatch.setattr(agy, "pid_for", lambda sid: asked.append(("pid", sid)) or 7)
    monkeypatch.setattr(focus, "focus_process", lambda pid: asked.append(("process", pid)) or True)
    assert focus.focus_session(session()) is True
    assert asked == [("title", "shop (agy)")]

    asked.clear()
    monkeypatch.setattr(focus, "focus_tab", lambda title: asked.append(("title", title)) or False)
    assert focus.focus_session(session()) is True
    assert asked == [("title", "shop (agy)"), ("pid", SID), ("process", 7)]


def test_what_the_process_does_not_find_stays_not_found(monkeypatch, windows):
    monkeypatch.setattr(focus, "focus_tab", lambda title: False)
    monkeypatch.setattr(agy, "pid_for", lambda sid: 7)
    monkeypatch.setattr(focus, "focus_process", lambda pid: False)
    assert focus.focus_session(session()) is False  # no tab showed the marker
    monkeypatch.setattr(agy, "pid_for", lambda sid: None)
    monkeypatch.setattr(focus, "focus_process", lambda pid: pytest.fail("no pid is certain: nothing is attached"))
    assert focus.focus_session(session()) is False


def test_only_an_agy_is_looked_for_by_its_process(monkeypatch, windows):
    monkeypatch.setattr(focus, "focus_tab", lambda title: False)
    monkeypatch.setattr(agy, "pid_for", lambda sid: pytest.fail("not an agy"))
    monkeypatch.setattr(focus, "focus_process", lambda pid: pytest.fail("not an agy"))
    assert focus.focus_session(session("claude")) is False
    assert focus.focus_session(session("codex")) is False  # a Codex process names no session cleanly: not guessed


def test_off_windows_the_title_alone_is_looked_for(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(focus, "focus_tab", lambda title: False)
    monkeypatch.setattr(agy, "pid_for", lambda sid: pytest.fail("no processes here"))
    assert focus.focus_session(session()) is False


def test_enter_in_the_dashboard_and_in_the_window_use_it(monkeypatch, windows):
    monkeypatch.setattr(focus, "focus_tab", lambda title: False)
    monkeypatch.setattr(agy, "pid_for", lambda sid: 7)
    monkeypatch.setattr(focus, "focus_process", lambda pid: True)
    note = actions.go_to_tab(session())
    assert note.words == "Switched to shop. Type your prompt there." and note.severity == "information"


# --- the helper that finds a tab by its process ----------------------------------------------------

def test_a_process_is_looked_for_by_a_marker_no_other_tab_carries(monkeypatch, windows):
    ran = []

    def run(argv, **kwargs):
        ran.append((argv, kwargs["env"]))
        return subprocess.CompletedProcess(argv, 0, "", "")

    monkeypatch.setattr(focus.subprocess, "run", run)
    assert REAL_FOCUS_PROCESS(4321) is True
    assert REAL_FOCUS_PROCESS(4321) is True
    (argv, env), (_, env2) = ran
    assert argv[0] == "powershell.exe" and argv[-1] == focus._BY_PID
    assert env["CCR_PID"] == "4321"
    assert env["CCR_TITLE"].startswith("tabmancer-find-") and env["CCR_TITLE"] != env2["CCR_TITLE"]
    assert focus.plain(env["CCR_TITLE"]) == env["CCR_TITLE"]  # the tab's name, after the glyph is taken off, is it whole


def test_the_helper_says_what_happened_in_its_exit_code(monkeypatch, windows):
    for code, found in ((0, True), (3, False), (4, False)):
        monkeypatch.setattr(focus.subprocess, "run", lambda argv, code=code, **kw: subprocess.CompletedProcess(argv, code))
        assert REAL_FOCUS_PROCESS(99) is found
    monkeypatch.setattr(focus.subprocess, "run", lambda argv, **kw: (_ for _ in ()).throw(subprocess.TimeoutExpired(argv, 1)))
    assert REAL_FOCUS_PROCESS(99) is False


@pytest.mark.parametrize("pid", [0, -5, "12", None, 1.5])
def test_no_helper_is_started_for_what_is_not_a_pid(monkeypatch, windows, pid):
    monkeypatch.setattr(focus.subprocess, "run", lambda *a, **kw: pytest.fail("started"))
    assert REAL_FOCUS_PROCESS(pid) is False


def test_the_helper_attaches_off_the_dashboard_names_the_console_and_always_gives_its_title_back():
    script = focus._BY_PID
    detached = "[void][K.C]::FreeConsole()"  # the call, not the declaration above it
    assert script.index(detached) < script.index("[K.C]::AttachConsole(")  # a console of its own cannot attach
    assert script.index("GetConsoleTitleW($old") < script.index("SetConsoleTitleW($env:CCR_TITLE)")  # kept first
    finally_part = script[script.index("} finally {"):]
    finally_part = finally_part[:finally_part.index("\n  }")]  # only what is in the finally block
    assert "[K.C]::SetConsoleTitleW($old.ToString())" in finally_part and detached in finally_part
    assert "(Plain $t.Current.Name) -eq $want) { Bring" in script  # the tab that carries the marker, no other
    assert script.count("exit ") == 1 and script.rstrip().endswith("exit $code")  # nothing leaves before the finally
    assert "Bring $w $t $want" in script and script.index("try {") < script.index("Bring $w $t $want") < script.index("} finally {")
    assert "-lt 1500" in script  # it looks for about a second and a half, then gives up


def test_the_title_search_selects_a_tab_the_same_way_as_before():
    assert "Bring $w $t $want" in focus._FOCUS and focus._FOCUS.rstrip().endswith("exit 3")
    assert "SetForegroundWindow" in focus._SELECT and "TermControl" in focus._SELECT


@pytest.mark.skipif(sys.platform != "win32", reason="PowerShell's own parser, on Windows")
@pytest.mark.parametrize("name", ["_FOCUS", "_BY_PID", "_CLOSE_PID", "_CLOSE", "_ANY"])
def test_every_script_is_valid_powershell(name):
    script = getattr(focus, name)
    parse = ("$e = $null; [void][System.Management.Automation.Language.Parser]::ParseInput($env:CCR_SCRIPT, [ref]$null, [ref]$e); "
             "if ($e.Count) { $e | ForEach-Object { $_.Message }; exit 1 }")
    import os

    result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", parse], check=False,
                            env=dict(os.environ, CCR_SCRIPT=script), capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stdout + result.stderr


# --- closing a tab by its process ----------------------------------------------------------------------

REAL_CLOSE_PROCESS = focus.close_process


def test_the_title_is_closed_first_and_the_process_only_when_that_closes_nothing(monkeypatch, windows):
    asked = []
    monkeypatch.setattr(focus, "close_tab", lambda title: asked.append(("title", title)) or True)
    monkeypatch.setattr(agy, "pid_for", lambda sid: asked.append(("pid", sid)) or 7)
    monkeypatch.setattr(focus, "close_process", lambda pid: asked.append(("process", pid)) or True)
    assert focus.close_session(session()) is True
    assert asked == [("title", "shop (agy)")]

    asked.clear()
    monkeypatch.setattr(focus, "close_tab", lambda title: asked.append(("title", title)) or False)  # none, or two of a name
    assert focus.close_session(session()) is True
    assert asked == [("title", "shop (agy)"), ("pid", SID), ("process", 7)]


def test_a_tab_the_process_does_not_close_stays_not_closed(monkeypatch, windows):
    monkeypatch.setattr(focus, "close_tab", lambda title: False)
    monkeypatch.setattr(agy, "pid_for", lambda sid: 7)
    monkeypatch.setattr(focus, "close_process", lambda pid: False)
    assert focus.close_session(session()) is False
    monkeypatch.setattr(agy, "pid_for", lambda sid: None)
    monkeypatch.setattr(focus, "close_process", lambda pid: pytest.fail("no pid is certain: nothing is attached"))
    assert focus.close_session(session()) is False


def test_only_an_agy_is_closed_by_its_process_and_only_on_windows(monkeypatch, windows):
    monkeypatch.setattr(focus, "close_tab", lambda title: False)
    monkeypatch.setattr(agy, "pid_for", lambda sid: pytest.fail("not an agy"))
    monkeypatch.setattr(focus, "close_process", lambda pid: pytest.fail("not an agy"))
    assert focus.close_session(session("claude")) is False
    assert focus.close_session(session("codex")) is False
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(agy, "pid_for", lambda sid: pytest.fail("no processes here"))
    assert focus.close_session(session()) is False


def test_a_tab_is_closed_through_a_helper_with_the_marker_and_the_pid(monkeypatch, windows):
    ran = []

    def run(argv, **kwargs):
        ran.append((argv, kwargs["env"]))
        return subprocess.CompletedProcess(argv, 0, "", "")

    monkeypatch.setattr(focus.subprocess, "run", run)
    assert REAL_CLOSE_PROCESS(4321) is True
    assert REAL_CLOSE_PROCESS(4321) is True
    (argv, env), (_, env2) = ran
    assert argv[-1] == focus._CLOSE_PID and env["CCR_PID"] == "4321"
    assert env["CCR_TITLE"].startswith("tabmancer-find-") and env["CCR_TITLE"] != env2["CCR_TITLE"]


def test_the_close_helper_says_what_happened_in_its_exit_code(monkeypatch, windows):
    for code, closed in ((0, True), (3, False), (4, False)):
        monkeypatch.setattr(focus.subprocess, "run", lambda argv, code=code, **kw: subprocess.CompletedProcess(argv, code))
        assert REAL_CLOSE_PROCESS(99) is closed
    monkeypatch.setattr(focus.subprocess, "run", lambda argv, **kw: (_ for _ in ()).throw(subprocess.TimeoutExpired(argv, 1)))
    assert REAL_CLOSE_PROCESS(99) is False


@pytest.mark.parametrize("pid", [0, -5, "12", None, 1.5])
def test_no_close_helper_is_started_for_what_is_not_a_pid(monkeypatch, windows, pid):
    monkeypatch.setattr(focus.subprocess, "run", lambda *a, **kw: pytest.fail("started"))
    assert REAL_CLOSE_PROCESS(pid) is False


def test_off_windows_no_close_helper_is_started(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(focus.subprocess, "run", lambda *a, **kw: pytest.fail("started"))
    assert REAL_CLOSE_PROCESS(7) is False


def test_the_tab_is_closed_only_after_the_console_has_its_title_back_and_is_let_go():
    script = focus._CLOSE_PID
    finally_start = script.index("} finally {")
    finally_part = script[finally_start:]
    finally_part = finally_part[:finally_part.index("\n  }")]
    assert "[K.C]::SetConsoleTitleW($old.ToString())" in finally_part and "[void][K.C]::FreeConsole()" in finally_part
    assert finally_part.index("SetConsoleTitleW($old.ToString())") < finally_part.index("FreeConsole()")  # title first
    invoke = script.index("Invoke()")
    assert invoke > script.index("FreeConsole()", finally_start)  # the close kills the console: let go of it first
    assert script.count("Invoke()") == 1 and "Bring" not in script.split("function Bring")[1].split("\n}\n", 1)[1]  # nothing is selected
    assert "$hit = $t" in script and script.index("$hit = $t") < finally_start  # the tab is noted while attached
    assert "(Plain $t.Current.Name) -eq $want) { $hit = $t" in script  # the tab that carries the marker, no other
    assert "'CloseButton'" in script and "$hit.FindFirst(" in script  # its own button, not any tab's
    assert script.count("exit ") == 1 and script.rstrip().endswith("exit $code")


def test_a_close_that_finds_no_button_is_not_a_close():
    script = focus._CLOSE_PID
    after = script[script.index("if ($code -eq 0) {\n  $code = 3"):]
    assert "$code = 3" in after and after.index("$code = 3") < after.index("$code = 0")  # 3 until the button is pressed


def test_the_search_by_process_is_the_one_body_for_selecting_and_closing():
    assert "@@" not in focus._BY_PID and "@@" not in focus._CLOSE_PID
    assert focus._BY_PID.rstrip().endswith("exit $code") and "$hit" not in focus._BY_PID


# --- several agys open at once: the words go into the right one's tab, or into none -----------------------

@pytest.fixture
def two_agys(monkeypatch, tmp_path):
    """Two agys started fresh (10 and 11: neither names its conversation), SID and OTHER both loaded. Gives
    who has which conversation's db open, as Windows would say it (None: it does not answer)."""
    monkeypatch.setenv(teambus.BUS_ENV, str(tmp_path / "bus"))
    monkeypatch.setattr(agy, "_agy_processes", lambda: [(10, ""), (11, "")])
    monkeypatch.setattr(agy, "_rows", lambda: [{"conversation_id": sid, "not_fully_idle": 1} for sid in (SID, OTHER)])
    monkeypatch.setattr(agy, "_started", lambda pid: None)
    monkeypatch.setattr(agy, "_held", {})
    monkeypatch.setattr(winprocs, "may_wait", lambda: True)
    has: dict[str, set[int] | None] = {SID: {10}, OTHER: {11}}
    monkeypatch.setattr(winprocs, "holders", lambda path: has.get(path.stem, set()))
    return has


def test_a_prompt_is_typed_into_the_agy_that_has_the_conversation_open_never_the_other(two_agys, monkeypatch):
    typed = []
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(typein, "write_keys", lambda pid, text: typed.append((pid, text)) or True)
    assert typein.session_pid(SID, cli="agy") == 10 and typein.session_pid(OTHER, cli="agy") == 11
    assert REAL_TYPE_INTO(SID, "go on", cli="agy") is True
    assert typed == [(10, "go on")]
    two_agys[SID] = {10, 11}  # both have it open: nothing is typed anywhere
    assert REAL_TYPE_INTO(SID, "go on", cli="agy") is False
    assert len(typed) == 1


@pytest.mark.parametrize("held", [
    {SID: {10, 11}},           # two have it
    {SID: set()},              # nobody has
    {SID: None},               # Windows does not say
    {SID: {99}},               # only something that is no agy
    {OTHER: {10}},             # the one that has it has another open too: which is on its screen?
    {OTHER: None},             # or that cannot be told
])
def test_where_it_is_not_certain_no_process_is_named(two_agys, held):
    two_agys.update(held)
    assert agy.pid_for(SID) is None


def test_its_own_subagents_conversation_is_not_another(two_agys, monkeypatch):
    monkeypatch.setattr(agy, "_rows", lambda: [{"conversation_id": SID, "not_fully_idle": 1},
                                               {"conversation_id": OTHER, "not_fully_idle": 1, "nesting_depth": 1}])
    two_agys[OTHER] = {10}
    assert agy.pid_for(SID) == 10


def test_a_command_line_windows_contradicts_is_not_believed(two_agys, monkeypatch):
    monkeypatch.setattr(agy, "_agy_processes", lambda: [(10, ""), (11, SID)])
    assert agy.pid_for(SID) is None  # 11 was opened on it, 10 has it now
    two_agys.update({SID: {11}, OTHER: {10}})
    assert agy.pid_for(SID) == 11
    two_agys[SID] = None
    assert agy.pid_for(SID) == 11  # not contradicted


def bound(monkeypatch, *, updated: str, started: str, pid: int = 11, session_id: str = "", alive: bool = True) -> None:
    (teambus.bus_root() / "shop").mkdir(parents=True, exist_ok=True)
    (teambus.bus_root() / "shop" / "bindings.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(teambus, "read_bindings", lambda team: {"ui": {"session_id": SID, "updated": updated}})
    monkeypatch.setattr(teambus, "read_presence", lambda team: {"ui": {
        "cli": "agy", "pid": pid, "started": started, "session_id": session_id, "runner_alive": alive}})


@pytest.mark.parametrize(("how", "pid"), [
    ({"updated": "2026-12-24T10:00:05+03:00", "started": "2026-12-24T10:00:00+03:00"}, 11),
    ({"updated": "2026-12-24T09:00:00+03:00", "started": "2026-12-24T10:00:00+03:00"}, None),  # an earlier run's
    ({"updated": "", "started": "2026-12-24T10:00:00+03:00", "session_id": SID}, None),  # may be left by one that crashed
    ({"updated": "2026-12-24T10:00:05+03:00", "started": "2026-12-24T10:00:00+03:00", "alive": False}, None),
    ({"updated": "2026-12-24T10:00:05+03:00", "started": "2026-12-24T10:00:00+03:00", "pid": 77}, None),  # no agy
])
def test_a_team_members_agy_is_the_one_its_runner_started(two_agys, monkeypatch, how, pid):
    two_agys[SID] = None  # Windows does not say
    bound(monkeypatch, **how)
    assert agy.pid_for(SID) == pid


def test_a_member_whose_conversation_another_agy_has_open_is_not_certain(two_agys, monkeypatch):
    bound(monkeypatch, updated="2026-12-24T10:00:05+03:00", started="2026-12-24T10:00:00+03:00")
    assert agy.pid_for(SID) is None  # its runner says 11, Windows says 10


def test_conflicting_sources_or_shared_db_handle_never_picks_a_tab(two_agys, monkeypatch):
    # Two agys both naming SID on their command lines -> None.
    monkeypatch.setattr(agy, "_agy_processes", lambda: [(10, SID), (11, SID)])
    two_agys[SID] = None
    assert agy.pid_for(SID) is None

    # Command line names pid 10 while team runner says pid 11 -> conflict -> None.
    monkeypatch.setattr(agy, "_agy_processes", lambda: [(10, SID), (11, "")])
    bound(monkeypatch, updated="2026-12-24T10:00:05+03:00", started="2026-12-24T10:00:00+03:00", pid=11)
    assert agy.pid_for(SID) is None

    # Command line names pid 11, and Windows says BOTH pid 10 and pid 11 hold SID.db -> None.
    monkeypatch.setattr(agy, "_agy_processes", lambda: [(10, ""), (11, SID)])
    two_agys[SID] = {10, 11}
    assert agy.pid_for(SID) is None


def test_member_pid_ignores_non_agy_and_rejects_two_teams_with_different_pids(two_agys, monkeypatch):
    two_agys[SID] = None
    for team in ("shop", "docs"):
        (teambus.bus_root() / team).mkdir(parents=True, exist_ok=True)
        (teambus.bus_root() / team / "bindings.json").write_text("{}", encoding="utf-8")

    # A non-agy presence entry (e.g. codex) with a matching pid must not count as an agy runner.
    monkeypatch.setattr(teambus, "read_bindings", lambda team: {"ui": {"session_id": SID,
                                                                       "updated": "2026-12-24T10:00:05+03:00"}})
    monkeypatch.setattr(teambus, "read_presence", lambda team: {
        "ui": {"cli": "codex", "pid": 11, "started": "2026-12-24T10:00:00+03:00", "runner_alive": True},
    } if team == "shop" else {})
    assert agy.pid_for(SID) is None

    # Two teams binding the same conversation to two different live agy pids -> None.
    monkeypatch.setattr(teambus, "read_presence", lambda team: {
        "ui": {"cli": "agy", "pid": 10 if team == "shop" else 11,
               "started": "2026-12-24T10:00:00+03:00", "runner_alive": True},
    })
    assert agy.pid_for(SID) is None


def test_holds_another_rechecks_windows_fresh_instead_of_using_stale_cache(two_agys):
    # First lookup caches OTHER -> {11} and confirms pid 10 only holds SID.
    assert agy.pid_for(SID) == 10
    # Pid 10 now also opens OTHER (e.g. /resume OTHER): fresh check must catch it instead of reusing cache.
    two_agys[OTHER] = {10, 11}
    assert agy.pid_for(SID) is None


def test_an_agy_opened_on_it_that_went_to_another_with_resume_is_not_typed_into(two_agys, monkeypatch):
    monkeypatch.setattr(agy, "_agy_processes", lambda: [(10, ""), (11, SID)])
    two_agys.update({SID: set(), OTHER: {11}})
    assert agy.pid_for(SID) is None  # its command line still names SID, its screen shows OTHER
    two_agys[SID] = {11}
    assert agy.pid_for(SID) is None  # both open: which is on the screen is not known
    two_agys.update({SID: {11}, OTHER: {10}})
    assert agy.pid_for(SID) == 11  # it has no other


def test_an_agy_that_let_go_of_its_conversation_is_not_typed_into(two_agys, monkeypatch):
    """/clear in it: a new conversation is on its screen, with no file yet to tell of it."""
    monkeypatch.setattr(agy, "_agy_processes", lambda: [(10, ""), (11, SID)])
    two_agys.update({SID: set(), OTHER: {10}})
    assert agy.pid_for(SID) is None
    bound(monkeypatch, updated="2026-12-24T10:00:05+03:00", started="2026-12-24T10:00:00+03:00")
    assert agy.pid_for(SID) is None  # nor when its team's runner started it on SID
