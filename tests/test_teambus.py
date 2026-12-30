"""The team bus for mixed-CLI teams: a message is marked read only once it is out, one listener per
member, a listener follows its agent (not the shell between them), the log stays bounded, and a
message from an agent always names who sent it."""

from __future__ import annotations

import builtins
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from tabmancer import cli, teambus, teams


def _team(tmp_path: Path) -> teams.Team:
    folder = tmp_path / "shop"
    folder.mkdir(exist_ok=True)
    lineup = "lead: orchestrate @opus\napi: endpoints [src/api] @sonnet\nui: screens [src/ui] @agy @high"
    team = teams.new_team("shop", str(folder), "Build checkout", teams.parse_members(lineup, lead_ok=True))
    teams.save({"shop": team})
    return team


def _in_thread(fn):
    """fn run in a thread; the box holds what it returned, or what it raised."""
    box: dict = {}

    def run():
        try:
            box["value"] = fn()
        except BaseException as problem:  # noqa: BLE001 - the test looks at what came out
            box["error"] = problem

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    return thread, box


def _until(check, seconds: float = 10.0) -> None:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if check():
            return
        time.sleep(0.02)
    raise AssertionError("condition never became true")


def _until_value(check, seconds: float = 10.0):
    """Wait until check() returns a truthy value and return it (avoids a second racy read)."""
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        value = check()
        if value:
            return value
        time.sleep(0.02)
    raise AssertionError("condition never became true")


# --- (1) read only once it is out ------------------------------------------------------------

def test_listen_without_ack_leaves_the_message_unread_until_acked():
    sent = teambus.send("shop", "lead", "ui", "build the form")
    got = teambus.listen("shop", "ui", timeout=0.5, poll=0.02, ack=False)
    assert [m["id"] for m in got] == [sent["id"]]
    assert [m["id"] for m in teambus.unread("shop", "ui")] == [sent["id"]]  # not yet out: still unread
    teambus.ack("shop", "ui", [m["id"] for m in got])
    assert teambus.unread("shop", "ui") == []


def test_a_listen_that_dies_before_printing_loses_nothing(tmp_path, monkeypatch, capsys):
    _team(tmp_path)
    teambus.send("shop", "lead", "ui", "build the form")

    def broken_print(*args, **kwargs):
        raise OSError("the pipe closed")  # the agent stopped reading before the message was out

    with monkeypatch.context() as patched, pytest.raises(OSError):  # only print: the bus stays the test's own
        patched.setattr(builtins, "print", broken_print)
        cli.team_listen("shop", ["ui", "--timeout", "0.3"])
    assert [m["text"] for m in teambus.unread("shop", "ui")] == ["build the form"]
    # The next listen delivers it, and then it is read.
    assert cli.team_listen("shop", ["ui", "--timeout", "0.3"]) == 0
    assert "build the form" in capsys.readouterr().out
    assert teambus.unread("shop", "ui") == []


def test_the_listen_output_is_what_the_prompts_expect(tmp_path, capsys):
    _team(tmp_path)
    teambus.send("shop", "lead", "ui", "build the form")
    assert cli.team_listen("shop", ["ui", "--timeout", "0.3"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("[") and "from lead]: build the form" in out
    assert cli.team_listen("shop", ["ui", "--timeout", "0.1"]) == 0
    assert "[timeout] No messages for ui" in capsys.readouterr().out


# --- (2) one listener per member ---------------------------------------------------------------

def test_a_second_listener_takes_over_and_the_first_leaves_without_marking():
    stop = threading.Event()
    second_report: dict = {}
    first, first_box = _in_thread(lambda: teambus.listen("shop", "ui", timeout=30, poll=0.02, stop=stop.is_set))
    second = None
    try:
        owner = _until_value(lambda: teambus.listener("shop", "ui"))
        owner_token = owner["token"]
        second, second_box = _in_thread(lambda: teambus.listen(
            "shop", "ui", timeout=30, poll=0.02, stop=stop.is_set, report=second_report))
        taken = _until_value(lambda: (c := teambus.listener("shop", "ui")) and c.get("token") != owner_token and c)
        _until_value(lambda: "claimed" in second_report)  # said just after the claim's file is there
        assert taken["token"] != owner_token and second_report.get("claimed") is True
        first.join(10)
        assert not first.is_alive() and isinstance(first_box.get("error"), teambus.Superseded)
        # The first one left the second's claim and presence alone.
        current = teambus.listener("shop", "ui")
        assert current is not None and current["token"] == taken["token"]
        assert teambus.read_presence("shop")["ui"]["listening"]
        sent = teambus.send("shop", "lead", "ui", "build the form")
        second.join(10)
        assert not second.is_alive() and "error" not in second_box
        assert [m["id"] for m in second_box["value"]] == [sent["id"]]
        assert teambus.listener("shop", "ui") is None  # gone with the listener
        assert teambus.unread("shop", "ui") == []
    finally:
        stop.set()
        first.join(5)
        if second is not None:
            second.join(5)


def test_a_claim_written_while_another_listener_reads_it_goes_in_a_moment_later(monkeypatch):
    """Windows refuses to replace a file another handle has open: a listener reading its claim each poll
    made a second listener's claim fail now and then (CI run 46442161082), so it listened unclaimed and
    never took over, and both delivered the message. A refused replace is tried again a moment later."""
    real = os.replace
    refused = []

    def busy(src, dst):
        if len(refused) < 3:
            refused.append(dst)
            raise PermissionError(13, "The process cannot access the file")
        return real(src, dst)

    monkeypatch.setattr(os, "replace", busy)
    teambus._write_claim("shop", "ui", {"pid": os.getpid(), "token": "new"})
    assert len(refused) == 3 and teambus._claim_now("shop", "ui")["token"] == "new"
    refused.clear()
    monkeypatch.setattr(os, "replace", lambda src, dst: (_ for _ in ()).throw(PermissionError(13, "refused")))
    with pytest.raises(PermissionError):  # refused for good: said, and its temporary file not left behind
        teambus._write_claim("shop", "ui", {"pid": os.getpid(), "token": "newer"})
    folder = teambus._claim_path("shop", "ui").parent
    assert not list(folder.glob("*.tmp")) and teambus._claim_now("shop", "ui")["token"] == "new"


def test_a_claim_that_could_not_be_read_is_neither_taken_back_nor_delivered_on(monkeypatch):
    """A claim being replaced can fail to read for a moment: that is not a claim removed. The listener
    neither writes its own back over the newer one's nor hands out a message while it cannot tell."""
    path = teambus._claim_path("shop", "ui")
    assert teambus._claim_now("shop", "ui") == {}  # none
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("not json", encoding="utf-8")
    assert teambus._claim_now("shop", "ui") == {}  # not a claim
    real = teambus._claim_now
    blind = {"on": True, "reads": 0}

    def maybe_blind(team, member):
        if blind["on"]:
            blind["reads"] += 1
            return None
        return real(team, member)

    monkeypatch.setattr(teambus, "_claim_now", maybe_blind)
    sent = teambus.send("shop", "lead", "ui", "build the form")
    assert teambus.listen("shop", "ui", timeout=0.3, poll=0.02) == []  # not sure it is its own: kept
    assert [m["id"] for m in teambus.unread("shop", "ui")] == [sent["id"]]
    left = teambus._read_claim("shop", "ui")
    assert left.get("pid") == os.getpid()  # it could not tell the claim was its own: left, not removed blind
    path.unlink()
    teambus.ack("shop", "ui", [sent["id"]])
    stop = threading.Event()
    first, box = _in_thread(lambda: teambus.listen("shop", "ui", timeout=30, poll=0.02, stop=stop.is_set))
    try:
        _until(lambda: teambus._read_claim("shop", "ui").get("token") not in (None, "newer"))
        teambus._write_claim("shop", "ui", {**teambus._pid_info(os.getpid()), "token": "newer"})  # another takes over
        before = blind["reads"]
        _until(lambda: blind["reads"] >= before + 3)  # polled several times while blind
        assert teambus._read_claim("shop", "ui")["token"] == "newer"  # not taken back while unreadable
        blind["on"] = False
        first.join(10)
        assert not first.is_alive()
        assert isinstance(box.get("error"), teambus.Superseded) and teambus._read_claim("shop", "ui")["token"] == "newer"
    finally:
        blind["on"] = False
        stop.set()
        first.join(5)
    read = Path.read_text
    failed = []

    def busy(self, *args, **kwargs):
        if len(failed) < 2:
            failed.append(self)
            raise PermissionError(13, "busy")
        return read(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", busy)
    assert real("shop", "ui")["token"] == "newer" and len(failed) == 2  # a moment later it reads
    monkeypatch.setattr(Path, "read_text", lambda self, **kw: (_ for _ in ()).throw(PermissionError(13, "busy")))
    assert real("shop", "ui") is None  # still unreadable after its tries: unknown, not none


def test_a_superseded_listen_says_not_to_start_another(tmp_path, monkeypatch, capsys):
    _team(tmp_path)

    def superseded(*args, **kwargs):
        raise teambus.Superseded("ui")

    monkeypatch.setattr(teambus, "listen", superseded)
    assert cli.team_listen("shop", ["ui", "--timeout", "0.1"]) == 0
    out = capsys.readouterr().out
    assert "[superseded]" in out and "do not start another" in out


def test_a_dead_listeners_claim_is_no_listener():
    teambus._write_claim("shop", "ui", {"pid": 999_999_999, "procStart": "1", "token": "old"})
    assert teambus.listener("shop", "ui") is None
    assert "ui" not in teambus.read_presence("shop")


def test_the_listener_claim_is_its_own_file_beside_the_runners_presence():
    teambus.write_presence("shop", "ui", cli="agy", session_id="conv-1")
    stop = threading.Event()
    thread, box = _in_thread(lambda: teambus.listen("shop", "ui", timeout=30, poll=0.02, stop=stop.is_set))
    try:
        _until(lambda: teambus.listener("shop", "ui") is not None)
        teambus.write_presence("shop", "ui", cli="agy", session_id="conv-1", state="working")  # the runner writes on
        assert teambus.read_presence("shop")["ui"]["listening"]  # the runner's write did not drop the listener
    finally:
        stop.set()
        thread.join(10)
    assert not thread.is_alive() and box.get("value") == []
    assert not teambus.read_presence("shop")["ui"]["listening"]


def test_listener_and_presence_retry_transient_read_permission_error(monkeypatch):
    """On Windows, reading a claim or presence file while another listener replaces it raises a
    transient PermissionError; listener() and read_presence() retry instead of falsely dropping it."""
    teambus.write_presence("shop", "ui", cli="agy", session_id="conv-1")
    teambus._write_claim("shop", "ui", {**teambus._pid_info(os.getpid()), "token": "live"})
    real_read = Path.read_text
    attempts = {"count": 0}

    def flaky_read(self, *args, **kwargs):
        if self.name == "ui.listen" and attempts["count"] < 2:
            attempts["count"] += 1
            raise PermissionError(13, "The process cannot access the file")
        return real_read(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", flaky_read)
    found = teambus.listener("shop", "ui")
    assert found is not None and found["token"] == "live" and attempts["count"] == 2
    attempts["count"] = 0
    assert teambus.read_presence("shop")["ui"]["listening"] and attempts["count"] == 2


# --- (3) the agent, not the shell --------------------------------------------------------------

def test_the_agent_pid_is_found_up_the_parent_chain(monkeypatch):
    monkeypatch.delenv(teambus.AGENT_PID_ENV, raising=False)
    chain = {100: (90, "bash.exe"), 90: (80, "cmd.exe"), 80: (70, "claude.exe"), 70: (1, "explorer.exe")}
    monkeypatch.setattr(teambus, "_parent", lambda pid: chain.get(pid))
    assert teambus.agent_pid(100) == 80
    chain[80] = (70, "node.exe")  # Claude Code from npm
    assert teambus.agent_pid(100) == 80
    chain[80] = (70, "agy")
    assert teambus.agent_pid(100) == 80


def test_no_agent_up_the_chain_means_the_parent(monkeypatch):
    monkeypatch.delenv(teambus.AGENT_PID_ENV, raising=False)
    chain = {100: (90, "bash"), 90: (1, "sshd")}
    monkeypatch.setattr(teambus, "_parent", lambda pid: chain.get(pid))
    assert teambus.agent_pid(100) == 90
    monkeypatch.setattr(teambus, "_parent", lambda pid: None)  # nothing readable: as before
    assert teambus.agent_pid(100) is None


def test_the_runner_names_the_agent_pid(monkeypatch):
    monkeypatch.setenv(teambus.AGENT_PID_ENV, "4242")
    monkeypatch.setattr(teambus, "_parent", lambda pid: pytest.fail("no walk when the runner said"))
    assert teambus.agent_pid(100) == 4242


def test_team_run_gives_its_member_the_agent_pid_and_name(monkeypatch):
    seen = {}

    class Proc:
        pid = 31337

        def wait(self):
            return 0

    def popen(argv, env=None):
        seen.update(env or {})
        return Proc()

    monkeypatch.setattr(teambus.subprocess, "Popen", popen)
    assert teambus.run_member("shop", "ui", ["agy", "-i", "hi"]) == 0
    assert seen["TABMANCER_MEMBER"] == "ui" and seen[teambus.AGENT_PID_ENV] == str(os.getpid())


def test_listen_follows_the_agent_pid(tmp_path, monkeypatch):
    _team(tmp_path)
    watched = []
    monkeypatch.setattr(teambus, "agent_pid", lambda pid=None: 4242)
    monkeypatch.setattr(teambus, "listen", lambda *a, **k: watched.append(k.get("watch_pid")) or [])
    cli.team_listen("shop", ["ui", "--timeout", "0.1"])
    assert watched == [4242]


# --- (4) a bounded log ------------------------------------------------------------------------

def test_the_log_rotates_by_size_and_keeps_a_few(monkeypatch):
    monkeypatch.setattr(teambus, "ROTATE_BYTES", 2_000)
    for i in range(120):
        teambus.send("shop", "lead", "api", f"message {i:03d} " + "x" * 40)
    folder = teambus.team_dir("shop")
    logs = sorted(p.name for p in folder.glob("messages*.jsonl"))
    assert len(logs) <= teambus.KEEP_ROTATED + 1
    assert all(p.stat().st_size <= 2_000 + 200 for p in folder.glob("messages*.jsonl"))
    said = [m["text"] for m in teambus.messages("shop")]
    assert said[-1].startswith("message 119") and said == sorted(said)  # oldest first, across the files


def test_rotation_neither_drops_an_unread_message_nor_brings_back_a_read_one(monkeypatch):
    monkeypatch.setattr(teambus, "ROTATE_BYTES", 1_000)
    read = teambus.send("shop", "lead", "api", "read before the rotation")
    teambus.ack("shop", "api", [read["id"]])
    waiting = teambus.send("shop", "lead", "ui", "still waiting")
    for i in range(12):  # two rotations: the first two messages are in a rotated file, still kept
        teambus.send("shop", "lead", "lead", f"filler {i} " + "x" * 60)
    assert (teambus.team_dir("shop") / "messages.1.jsonl").is_file()  # it did rotate
    assert [m["id"] for m in teambus.unread("shop", "ui")] == [waiting["id"]]
    assert teambus.unread("shop", "api") == []


def test_a_rotation_another_process_holds_waits_its_turn(monkeypatch):
    monkeypatch.setattr(teambus, "ROTATE_BYTES", 500)
    lock = teambus.team_dir("shop") / teambus.ROTATE_LOCK
    lock.parent.mkdir(parents=True, exist_ok=True)
    lock.write_text("someone", encoding="utf-8")  # held, and fresh
    for i in range(20):
        teambus.send("shop", "lead", "api", f"m{i} " + "x" * 60)
    assert not (teambus.team_dir("shop") / "messages.1.jsonl").exists()  # not rotated under another's lock
    assert len(teambus.messages("shop")) == 20  # and nothing lost
    old = time.time() - teambus.STALE_LOCK_SECONDS - 5
    os.utime(lock, (old, old))  # a lock left by a process that died
    teambus.send("shop", "lead", "api", "one more")
    assert (teambus.team_dir("shop") / "messages.1.jsonl").is_file() and not lock.exists()


# --- (5) who sent it ----------------------------------------------------------------------------

def test_an_agent_sending_without_a_name_is_told_to_give_one(tmp_path, monkeypatch, capsys):
    _team(tmp_path)
    monkeypatch.delenv("TABMANCER_MEMBER", raising=False)
    monkeypatch.setattr(teambus, "agent_caller", lambda: True)
    assert cli.team_send("shop", ["ui", "hello"]) == 1
    assert "--from" in capsys.readouterr().err
    assert teambus.messages("shop") == []


def test_you_from_a_terminal_and_a_member_by_its_environment(tmp_path, monkeypatch):
    _team(tmp_path)
    monkeypatch.delenv("TABMANCER_MEMBER", raising=False)
    monkeypatch.setattr(teambus, "agent_caller", lambda: False)
    assert cli.team_send("shop", ["ui", "from", "the", "terminal"]) == 0
    monkeypatch.setenv("TABMANCER_MEMBER", "api")
    monkeypatch.setattr(teambus, "agent_caller", lambda: pytest.fail("the name is known"))
    assert cli.team_send("shop", ["ui", "from", "api"]) == 0
    assert [m["from"] for m in teambus.messages("shop")] == [teams.YOU, "api"]


def test_every_bus_member_is_given_its_name_claude_ones_too(tmp_path):
    team = _team(tmp_path)
    for member in team.members:
        env = dict(teams.bus_env(team, member))
        assert env["TABMANCER_MEMBER"] == member.name and env["TABMANCER_TEAM"] == "shop"
    for member in team.members:
        launch = teams.launch(team, member)
        assert dict(launch.env).get("TABMANCER_MEMBER") == member.name, launch.title
        assert dict(teams.background_start(team, launch).env).get("TABMANCER_MEMBER") == member.name


# --- (6) a copy agy's sandbox can run ----------------------------------------------------------

def test_the_bus_needs_nothing_but_the_standard_library():
    import ast

    tree = ast.parse(Path(teambus.__file__).read_text(encoding="utf-8"))
    top = [node for node in tree.body if isinstance(node, (ast.Import, ast.ImportFrom))]
    assert all(not (isinstance(node, ast.ImportFrom) and node.level) for node in top)  # no `from .x import`
    assert all(not (isinstance(node, ast.ImportFrom) and (node.module or "").startswith("tabmancer")) for node in top)
    assert teambus.YOU == teams.YOU


def _run_copy(command: str, args: str, cwd: Path, env: dict) -> subprocess.CompletedProcess:
    """The installed command as a shell runs it, from a folder with nothing in it."""
    return subprocess.run(f"{command} {args}", shell=True, cwd=cwd, env=env, capture_output=True, text=True,
                          encoding="utf-8", timeout=60, check=False)


def test_the_copy_in_the_bus_folder_sends_listens_and_acks_on_its_own(tmp_path):
    command = teambus.install("shop", created="2026-11-20T10:00:00+03:00", members=["lead", "ui"])
    copy = teambus.team_dir("shop") / teambus.CLI_FILE
    assert copy.is_file() and " -I " in command and command.endswith(teambus.CLI_FILE)
    empty = tmp_path / "sandbox-cwd"
    empty.mkdir()
    # Nothing of tabmancer on the path, and the bus folder found from where the copy lies.
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", teambus.BUS_ENV, "TABMANCER_MEMBER")}
    sent = _run_copy(command, 'send shop ui "build the form" --from lead', empty, env)
    assert sent.returncode == 0, sent.stderr
    assert "Sent to ui" in sent.stdout
    assert [m["text"] for m in teambus.unread("shop", "ui")] == ["build the form"]  # the same bus
    heard = _run_copy(command, "listen shop ui --timeout 5", empty, env)
    assert heard.returncode == 0, heard.stderr
    assert "from lead]: build the form" in heard.stdout
    assert teambus.unread("shop", "ui") == []  # acked once printed
    wrong = _run_copy(command, 'send shop nobody "hi" --from lead', empty, env)
    assert wrong.returncode == 1 and "No member nobody" in wrong.stderr  # the members it was told


def test_the_copy_keeps_to_its_teams_generation():
    teambus.send("shop", "lead", "ui", "from the team before")  # the same name, an older team
    teambus.install("shop", created="2999-01-01T00:00:00+00:00", members=["lead", "ui"])
    assert teambus.main(["listen", "shop", "ui", "--timeout", "0.2"]) == 0  # nothing of the old team


def test_install_rewrites_only_what_changed():
    teambus.install("shop", created="2026-11-20T10:00:00+03:00", members=["lead", "ui"])
    copy, info = teambus.team_dir("shop") / teambus.CLI_FILE, teambus.team_dir("shop") / teambus.TEAM_FILE
    before = (copy.stat().st_mtime_ns, info.stat().st_mtime_ns)
    time.sleep(0.02)
    teambus.install("shop", created="2026-11-20T10:00:00+03:00", members=["lead", "ui"])
    assert (copy.stat().st_mtime_ns, info.stat().st_mtime_ns) == before
    copy.write_text("tampered", encoding="utf-8")  # a member edited it: put back on the next start
    teambus.install("shop", created="2026-11-20T10:00:00+03:00", members=["lead", "ui", "api"])
    assert copy.read_text(encoding="utf-8").startswith("# Generated by tabmancer")
    assert teambus._read_team_file("shop")[1] == ["lead", "ui", "api"]


def test_a_member_started_in_the_background_gets_its_name_too(tmp_path, monkeypatch, real_launch):
    """claude --bg ran with tabmancer's own environment only, so a background Claude member sent as 'you'."""
    from tabmancer import launch as launch_module

    team = _team(tmp_path)
    member = next(m for m in team.members if m.name == "api")
    seen = {}

    class Done:
        returncode, stdout, stderr = 0, "started api (bg 1a2b)\n", ""

    def run(command, env=None, **kwargs):
        seen.update(env or {})
        return Done()

    monkeypatch.setattr(launch_module.shutil, "which", lambda name: "C:/bin/claude.exe")
    monkeypatch.setattr(launch_module.claudeupdate, "before_opening", lambda: None)
    monkeypatch.setattr(launch_module.subprocess, "run", run)
    launch_module.run_in_background(teams.background_start(team, teams.launch(team, member)))
    assert seen.get("TABMANCER_MEMBER") == "api" and seen.get("TABMANCER_TEAM") == "shop"


# --- the bus folder on a shared /tmp ----------------------------------------------------------------

def _as_posix(monkeypatch, tmp_path, uid: int) -> list:
    monkeypatch.delenv(teambus.BUS_ENV, raising=False)
    monkeypatch.setattr(teambus.sys, "platform", "linux")
    monkeypatch.setattr(teambus.os, "getuid", lambda: uid, raising=False)
    monkeypatch.setattr(teambus.tempfile, "gettempdir", lambda: str(tmp_path / "tmp"))
    monkeypatch.setattr(teambus.Path, "home", classmethod(lambda cls: tmp_path / "home"))
    monkeypatch.setattr(teambus, "_PRIVATE", set())
    chmods: list = []
    monkeypatch.setattr(teambus.os, "chmod", lambda path, mode: chmods.append((str(path), mode)))
    return chmods


def test_on_linux_and_macos_the_bus_is_the_users_own_folder(monkeypatch, tmp_path):
    (tmp_path / "tmp").mkdir()
    owner = teambus.os.lstat(tmp_path / "tmp").st_uid  # what a folder made here is owned by
    _as_posix(monkeypatch, tmp_path, owner)
    root = teambus.bus_root()
    assert root == tmp_path / "tmp" / f"tabmancer-bus-{owner}" and root.is_dir()
    assert teambus.team_dir("shop").parent == root


def test_a_bus_folder_someone_else_made_is_not_used(monkeypatch, tmp_path):
    (tmp_path / "tmp").mkdir()
    owner = teambus.os.lstat(tmp_path / "tmp").st_uid
    _as_posix(monkeypatch, tmp_path, owner + 1000)  # the folder's owner is not this user
    assert teambus.bus_root() == tmp_path / "home" / ".cache" / "tabmancer-bus"


def test_a_bus_folder_others_can_read_is_closed_to_them(monkeypatch, tmp_path):
    (tmp_path / "tmp").mkdir()
    owner = teambus.os.lstat(tmp_path / "tmp").st_uid
    chmods = _as_posix(monkeypatch, tmp_path, owner)
    real = teambus.os.lstat
    monkeypatch.setattr(teambus.os, "lstat", lambda path: os.stat_result(
        (teambus.stat.S_IFDIR | 0o755, *real(path)[1:])))
    root = teambus.bus_root()
    assert chmods == [(str(root), 0o700)]


def test_windows_keeps_its_temp_folder(monkeypatch, tmp_path):
    monkeypatch.delenv(teambus.BUS_ENV, raising=False)
    monkeypatch.setattr(teambus.sys, "platform", "win32")
    monkeypatch.setattr(teambus.tempfile, "gettempdir", lambda: str(tmp_path))
    assert teambus.bus_root() == tmp_path / "tabmancer-bus"


def test_windows_keeps_the_bus_in_temp():
    """Pinned: agy's sandbox refuses --add-dir writes outside %TEMP% too (2026-11-23 retest), and a flip
    moves every new team's bus, so it is a decision, not an edit."""
    assert teambus.WINDOWS_BUS_IN_TEMP is True


def test_windows_can_keep_the_bus_out_of_its_temp_folder(monkeypatch, tmp_path):
    """Ready for the retest's outcome: a sandbox that refuses writes under %TEMP% only."""
    monkeypatch.delenv(teambus.BUS_ENV, raising=False)
    monkeypatch.setattr(teambus.sys, "platform", "win32")
    monkeypatch.setattr(teambus, "WINDOWS_BUS_IN_TEMP", False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    assert teambus.bus_root() == tmp_path / "Local" / "tabmancer" / "bus"
    monkeypatch.setenv(teambus.BUS_ENV, str(tmp_path / "own"))  # a member started with its folder keeps it
    assert teambus.bus_root() == tmp_path / "own"


def test_a_session_name_loses_the_team_only_when_that_leaves_a_member():
    assert teambus.normalize_member("shop", "shop-api") == "api"  # no member list yet: as before
    teambus.install("shop", "", ["lead", "api", "shop-ui"])
    assert teambus.normalize_member("shop", "shop-api") == "api"
    assert teambus.normalize_member("shop", "Shop-API") == "API"
    assert teambus.normalize_member("shop", "shop-ui") == "shop-ui"  # a member of that very name
    assert teambus.normalize_member("shop", "shop-qa") == "shop-qa"  # no member qa: left whole
    assert teambus.normalize_member("shop", " lead ") == "lead"


# --- a bus folder it may read but not write (agy's terminal sandbox) ----------------------------

@pytest.fixture
def read_only_bus(monkeypatch):
    """Every write into the bus folder refused, as agy's sandbox refused the 2026-11-20 seam test's."""
    monkeypatch.setattr(teambus, "_atomic_write_json", _refused)
    monkeypatch.setattr(teambus, "_append_jsonl", _refused)
    monkeypatch.setattr(teambus, "agent_pid", lambda *a: None)


def _refused(*args, **kwargs):
    raise PermissionError(13, "Permission denied")


def test_a_listen_that_cannot_write_still_hands_the_message_over_once_and_says_acks_are_off(
        monkeypatch, capsys):
    sent = teambus.send("shop", "lead", "ui", "TASK-1: probe the bus")
    monkeypatch.setattr(teambus, "agent_pid", lambda *a: None)
    with monkeypatch.context() as m:  # the message is in; then the folder turns read-only
        m.setattr(teambus, "_atomic_write_json", _refused)
        m.setattr(teambus, "_append_jsonl", _refused)
        assert teambus.listen_command("shop", "ui", timeout=0.5) == 0
        out = capsys.readouterr().out
    assert out.count("TASK-1: probe the bus") == 1  # printed once in this run, no traceback
    assert teambus.ACKS_OFF in out and "team_inbox" in out and "BypassSandbox" in out
    # Still unread, so a member acks it with team_inbox (outside the sandbox) and it never comes again.
    assert [m["id"] for m in teambus.unread("shop", "ui")] == [sent["id"]]
    teambus.unread("shop", "ui", mark_read=True)
    assert teambus.listen_command("shop", "ui", timeout=0.2) == 0
    assert "TASK-1" not in capsys.readouterr().out


def test_a_listen_without_a_claim_waits_and_is_never_superseded(read_only_bus):
    report: dict = {}
    assert teambus.listen("shop", "ui", timeout=0.2, poll=0.02, ack=False, report=report) == []
    assert report == {"claimed": False}
    assert teambus.listener("shop", "ui") is None  # nobody sees it listening


def test_a_listen_that_could_ack_but_not_claim_says_presence_is_off(monkeypatch, capsys):
    teambus.send("shop", "lead", "ui", "hello")
    monkeypatch.setattr(teambus, "_write_claim", _refused)
    monkeypatch.setattr(teambus, "agent_pid", lambda *a: None)
    assert teambus.listen_command("shop", "ui", timeout=0.5) == 0
    out = capsys.readouterr().out
    assert "hello" in out and teambus.PRESENCE_OFF in out and teambus.ACKS_OFF not in out
    assert teambus.unread("shop", "ui") == []


# --- a process it may not ask about is not a dead one (agy's sandbox denies OpenProcess) ----------

def test_alive_means_running_as_the_same_process_and_a_refused_question_is_no_death(monkeypatch):
    def state(answer):
        monkeypatch.setattr(teambus, "_process_state", lambda pid: answer)

    state((teambus.GONE, None))
    assert not teambus._alive({"pid": 4242, "procStart": "7"})
    state((teambus.UNKNOWN, None))
    assert teambus._alive({"pid": 4242, "procStart": "7"})  # agy's sandbox: no answer, not dead
    state((teambus.RUNNING, 7))
    assert teambus._alive({"pid": 4242, "procStart": "7"}) and teambus._alive({"pid": 4242})
    state((teambus.RUNNING, 8))
    assert not teambus._alive({"pid": 4242, "procStart": "7"})  # the pid went to another process
    assert not teambus._alive({})


def _agent(monkeypatch, answers: list) -> list:
    """The watched agent (pid 4242) answers each question with the next of `answers` (the last one
    from then on); returns the list of questions asked about it. Other pids (the listen's own, for
    its claim) are running."""
    asked: list = []

    def state(pid):
        if pid != 4242:
            return teambus.RUNNING, 1
        asked.append(pid)
        return answers[min(len(asked), len(answers)) - 1]

    monkeypatch.setattr(teambus, "_process_state", state)
    return asked


def test_a_listen_whose_agent_it_may_not_ask_about_keeps_waiting(monkeypatch):
    # The 2026-11-23 Stop-hook run: in agy's sandbox every listen said [timeout] within seconds.
    asked = _agent(monkeypatch, [(teambus.UNKNOWN, None)])
    stop = threading.Event()
    thread, box = _in_thread(lambda: teambus.listen("shop", "ui", timeout=30, poll=0.01,
                                                    watch_pid=4242, stop=stop.is_set))
    try:
        _until(lambda: len(asked) >= 4)  # the agent asked about several times over
        assert "value" not in box
        teambus.send("shop", "lead", "ui", "TASK-2")
        thread.join(10)
        assert not thread.is_alive() and [m["text"] for m in box["value"]] == ["TASK-2"]
    finally:
        stop.set()
        thread.join(5)


@pytest.mark.parametrize("later", [(teambus.GONE, None), (teambus.RUNNING, 8)], ids=["gone", "pid reused"])
def test_a_listen_ends_with_its_agent(monkeypatch, later):
    _agent(monkeypatch, [(teambus.RUNNING, 7), later])  # the start time is taken first, then asked
    started = time.monotonic()
    assert teambus.listen("shop", "ui", timeout=30, poll=0.01, watch_pid=4242) == []
    assert time.monotonic() - started < 5


@pytest.mark.skipif(os.name != "nt", reason="Windows' own answers")
def test_windows_says_gone_for_an_ended_process_and_running_for_a_live_one():
    child = subprocess.Popen(["cmd", "/c", "exit 0"], creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    child.wait()
    assert teambus._windows_query(child.pid)[0] == teambus.GONE
    assert teambus._windows_query(999_999_999) == (teambus.GONE, None)
    state, started = teambus._windows_query(os.getpid())
    assert state == teambus.RUNNING and started == teambus._windows_process_start(os.getpid())


# --- two at the same moment --------------------------------------------------------------------

WRITER = """
import sys, time
from tabmancer import teambus
what, who, start = sys.argv[1], sys.argv[2], float(sys.argv[3])
while time.time() < start:
    pass
for n in range(60):
    if what == "send":
        teambus.send("shop", who, "lead", f"{who}{n} " + "x" * (900 if who == "api" else 200))
    elif what == "read":
        teambus.mark_delivered("shop", who, [f"{who}{n}", f"{who}{n}-too"])
    else:
        teambus.save_binding("shop", f"{who}{n}", f"id-{who}{n}")
"""


def _two_write(what: str) -> None:
    env = os.environ | {"PYTHONPATH": os.pathsep.join([str(Path(teambus.__file__).parent.parent), os.environ.get("PYTHONPATH", "")])}
    start = str(time.time() + 1.5)  # both are there by then, and begin at once
    both = [subprocess.Popen([sys.executable, "-c", WRITER, what, who, start], env=env) for who in ("api", "ui")]
    assert [one.wait(timeout=60) for one in both] == [0, 0]


def test_two_that_send_at_the_same_moment_are_both_heard():
    """On Windows an append went to the end and then wrote: the second one wrote over the first, and both were told 'Sent'."""
    _two_write("send")
    heard = [m["text"].split()[0] for m in teambus.messages("shop")]
    assert sorted(heard) == sorted(f"{who}{n}" for who in ("api", "ui") for n in range(60))  # each once
    assert [n for n in heard if n.startswith("api")] == [f"api{n}" for n in range(60)]  # and in the order it was sent


def test_two_that_read_or_are_bound_at_the_same_moment_are_both_noted():
    _two_write("read")
    assert {who: len(ids) for who, ids in teambus._read_receipts("shop").items()} == {"api": 120, "ui": 120}
    _two_write("bind")
    assert len(teambus.read_bindings("shop")) == 120


def test_who_waits_for_one_that_stands_still_in_its_write_is_noted_after_it():
    """CI 2026-12-30: 119 of 120. A second was waited for the other, whose disk took longer, and then nothing was written or said."""
    path, inside, still = teambus._bindings_path("shop"), threading.Event(), threading.Event()

    def stands_still():
        with teambus._alone(path, 5) as ours:
            assert ours
            inside.set()
            still.wait(30)

    other = threading.Thread(target=stands_still)
    other.start()
    assert inside.wait(10)
    try:
        assert teambus.save_binding("shop", "ui", "id-ui", seconds=0.02) is False  # and one that does not wait is told
        assert teambus.read_bindings("shop") == {}
        threading.Timer(1.5, still.set).start()
        assert teambus.save_binding("shop", "api", "id-api") is True
    finally:
        still.set()
        other.join()
    assert set(teambus.read_bindings("shop")) == {"api"}


@pytest.mark.parametrize("answers", [[False, True], [False, False]], ids=["later", "never"])
def test_a_member_whose_conversation_could_not_be_noted_is_noted_at_its_end_or_it_says_so(monkeypatch, capsys, answers):
    asked, said = [], iter(answers)
    monkeypatch.setattr(teambus, "save_binding", lambda team, who, sid, **_k: asked.append((who, sid)) or next(said))
    assert teambus.run_member("shop", "api", [sys.executable, "-c", "pass", "--conversation", "c-1"], cli="other") == 0
    assert asked == [("api", "c-1")] * 2
    assert ("could not be noted" in capsys.readouterr().err) is (not answers[-1])


def test_a_log_keeps_the_form_it_had():
    teambus.send("shop", "api", "lead", "çay ☕")
    raw = teambus._messages_path("shop").read_bytes()
    assert raw.endswith(b"}" + os.linesep.encode()) and "çay ☕".encode() in raw and raw.count(b"\n") == 1


def test_writing_goes_by_the_real_system_whatever_a_test_makes_of_it(monkeypatch):
    """Linux has neither kernel32 nor msvcrt, Windows no fcntl: another system's name in sys.platform must not lead there."""
    monkeypatch.setattr(teambus.sys, "platform", "linux" if os.name == "nt" else "win32")
    path = teambus._messages_path("shop")
    teambus._append_jsonl(path, {"id": "1"})
    teambus._append_jsonl(path, {"id": "2"})
    assert [row["id"] for row in teambus._read_jsonl(path)] == ["1", "2"]
    with teambus._alone(path, 1) as ours, teambus._alone(path, 0.02) as other:
        assert ours and not other


@pytest.mark.skipif(sys.platform != "win32", reason="elsewhere the system appends in one step, older tabmancers too")
def test_a_message_an_older_tabmancer_wrote_over_is_written_anew(monkeypatch):
    real, times = teambus._append_jsonl, []

    def written_over(path, *records):
        before = path.stat().st_size if path.exists() else 0
        real(path, *records)
        times.append(1)
        if len(times) == 1:
            with path.open("r+b") as f:  # it had found the end before ours came
                f.seek(before)
                f.write(b'{"id":"old","at":"2026-12-29T12:00:00+03:00","from":"ui","to":"lead","text":"x"}\r\n')

    monkeypatch.setattr(teambus, "_append_jsonl", written_over)
    record = teambus.send("shop", "api", "lead", "a long one " * 20)
    assert len(times) == 2 and [m["id"] for m in teambus.messages("shop")] == ["old", record["id"]]


def test_a_message_the_log_does_not_take_is_never_said_to_be_sent(monkeypatch, capsys):
    monkeypatch.setattr(teambus, "SEND_SECONDS", 0.1)
    tries = []
    monkeypatch.setattr(teambus, "_append", lambda path, data: tries.append(data) or _refused())
    with pytest.raises(teambus.NotSent, match="Permission denied"):
        teambus.send("shop", "api", "lead", "hello")
    assert len(tries) > 1  # tried again by itself
    assert teambus.send_command("shop", "lead", "hello", sender="api") == 1
    said = capsys.readouterr()
    assert not said.out and said.err.startswith("NOT sent to lead: ")


def test_a_message_the_log_takes_a_moment_later_is_sent_once(monkeypatch):
    real, tries = teambus._append, []
    monkeypatch.setattr(teambus, "_append", lambda path, data: tries.append(1) or (_refused() if len(tries) < 3 else real(path, data)))
    teambus.send("shop", "api", "lead", "hello")
    assert [m["text"] for m in teambus.messages("shop")] == ["hello"]


def test_a_binding_waits_for_who_writes_and_takes_over_from_who_died(monkeypatch):
    path = teambus._bindings_path("shop")
    holder = ("import os, sys, time\nfrom pathlib import Path\nfrom tabmancer import teambus\n"
              "with teambus._alone(Path(sys.argv[1]), 5) as ours:\n    print(ours, flush=True)\n    sys.stdin.readline()\n    os._exit(1)\n")
    env = os.environ | {"PYTHONPATH": os.pathsep.join([str(Path(teambus.__file__).parent.parent), os.environ.get("PYTHONPATH", "")])}
    other = subprocess.Popen([sys.executable, "-c", holder, str(path)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, env=env)
    assert other.stdout.readline().strip() == "True"
    with teambus._alone(path, 0.05) as ours:
        assert not ours
    other.communicate("die\n", timeout=30)  # in the middle of it, the lock never given back
    teambus.save_binding("shop", "api", "id-api")
    assert set(teambus.read_bindings("shop")) == {"api"}
