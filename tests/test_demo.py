"""`tabmancer --demo`: the made-up sessions in the dashboard, and nothing real within reach."""

import os
import sys

import pytest
from conftest import modules_gone

from tabmancer import cli, demo, teambus

# What conftest keeps every test away from, and more: the demo must keep the user away from it too.
CORE_STAND_INS = {
    "sessions._agents_json", "focus.focus_tab", "focus.close_tab", "toast.show", "typein.write_keys",
    "rename.rename", "handover.write_itself", "summarize.ask", "usage.read_usage", "usage.read_codex", "bgjobs._run",
    "report.save", "stats.write_files", "shutdowns.recent_shutdowns", "gitstate.read", "agy.home", "share.open_page",
    "share.reveal", "browsers.places", "actions.close_tabs",
}


def stood_in(tmp_path) -> set[str]:
    return {f"{module.__name__.rsplit('.', 1)[-1]}.{name}" for module, name, _ in demo.stand_ins(tmp_path, [], print)}


def test_everything_that_reaches_outside_has_a_stand_in(tmp_path):
    assert stood_in(tmp_path) >= CORE_STAND_INS


def test_the_demo_stands_in_with_the_terminal_dashboard_gone(tmp_path, monkeypatch):
    """Without the terminal dashboard's modules, not only without Textual (`from . import app` then says
    so as the package's ImportError): the desktop window's demo still gets every core stand-in, and none for
    the dashboard."""
    modules_gone(monkeypatch, "tabmancer.app", "tabmancer.teamview")
    replaced = stood_in(tmp_path)
    assert replaced >= CORE_STAND_INS and not [name for name in replaced if name.startswith(("app.", "teamview."))]


def test_demo_with_a_command_says_to_leave_it_out(capsys):
    with pytest.raises(SystemExit):
        cli.main(["--demo", "list"])
    assert "leave out the command" in capsys.readouterr().err


def test_the_demo_never_reads_the_real_team_buses(tmp_path):
    """The machine's team buses (<temp>/tabmancer-bus: your teams', and a test's left behind) are never the
    demo's: a message on the real "shop" bus does not show as the demo team's. conftest's bus folder stands in
    for the real one, and is put back after (as made_up_world puts ENVIRON back)."""
    real = teambus.bus_root()
    teambus.send("shop", "lead", "dev", "from outside the demo")
    before = dict(os.environ)
    demo.prepare(tmp_path / "home")
    assert teambus.bus_root() == tmp_path / "home" / "bus" and teambus.bus_root() != real
    assert not any("outside the demo" in message["text"] for message in teambus.messages("shop"))
    changed = {name for name in {*before, *os.environ} if before.get(name) != os.environ.get(name)}
    assert changed <= set(demo.ENVIRON)  # all it points elsewhere is put back by name


def test_the_demo_reads_the_same_on_any_machine(tmp_path, monkeypatch):
    """What tells one machine from another reaches no reader: agy is there whether or not it is on the PATH
    (CI has none, so the window's agy quota came out empty), the quick polls' pid files list the open
    sessions `claude agents` lists (they found none, so a quick read and a full one disagreed on who was open,
    and the team reader said whichever it saw first), and sessions of the same moment come in one order
    whatever order the disk lists their files in (ext4's is not NTFS's)."""
    from tabmancer import agy, sessions, store, teams

    monkeypatch.setenv("CODEX_HOME", "restored after the test")  # prepare() sets it too
    live = demo.prepare(tmp_path)
    for module, name, value in demo.stand_ins(tmp_path, live, print):
        monkeypatch.setattr(module, name, value)
    monkeypatch.setattr(agy.shutil, "which", lambda name: None)  # no agy here
    assert agy.installed() and agy.quota_view()["chain"]
    pid_files = sessions._registry_sessions()
    dashboard = sys.modules.get("tabmancer.app")  # the terminal dashboard's copy, where it is loaded
    assert store._registry_sessions is teams._registry_sessions is sessions._registry_sessions
    assert dashboard is None or dashboard._registry_sessions is sessions._registry_sessions
    assert {e["sessionId"] for e in pid_files} == {e["sessionId"] for e in live if e.get("kind") != "background"}
    quick, full = sessions.find_sessions(quick=True), sessions.find_sessions()
    background = {e["sessionId"] for e in live if e.get("kind") == "background"}  # no pid file: full polls only
    assert background and [s.session_id for s in quick] == [s.session_id for s in full]
    assert [s.exit for s in quick if s.session_id not in background] == [
        s.exit for s in full if s.session_id not in background]
    assert {s.session_id for s in quick if s.title.startswith("shop-")} <= {e["sessionId"] for e in pid_files}
    read, glob = sessions._read_cached, sessions._glob
    moment = full[0].last_active

    def at_one_moment(paths, progress=None):  # as the goldens' frozen clock dates the team's four
        made = read(paths, progress=progress)
        for session in made:
            session.last_active = moment
        return made

    monkeypatch.setattr(sessions, "_read_cached", at_one_moment)
    ids = [s.session_id for s in sessions.find_sessions(quick=True) if s.cli == "claude"]
    monkeypatch.setattr(sessions, "_glob", lambda folder, pattern: list(reversed(glob(folder, pattern))))
    assert [s.session_id for s in sessions.find_sessions(quick=True) if s.cli == "claude"] == ids == sorted(ids)


def test_the_demos_sessions_left_you_notes_and_reading_them_adds_none(tmp_path, monkeypatch):
    from tabmancer import inbox, sessions, store

    monkeypatch.setattr(sessions, "_agents_json", lambda include_finished=False: live)
    live = demo.prepare(tmp_path / "home")
    notes = inbox.notes()
    assert [note.words for note in notes] == [words for _, _, _, words, _ in demo.INBOX]  # whole, the newest first
    assert [note.kind for note in notes if not (note.read or note.away)] == ["needs", "needs", "needs", "tells"]
    assert [note.away for note in notes].count(True) == 1 and max(len(note.words) for note in notes) > 400
    dash = store.DashboardStore()
    dash.poll()
    named = {session.session_id: session.title for session in dash.sessions.values()}
    assert inbox.notes() == notes and all(note.who == (named[note.session_id] if not note.team else note.who) for note in notes)
    assert {(note.team, note.who) for note in notes if note.team} == {("shop", "tests"), ("shop", "lead")}
