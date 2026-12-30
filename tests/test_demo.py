"""`tabmancer --demo`: the made-up sessions in the dashboard, and nothing real within reach."""

import os
import sys
import time
from datetime import datetime, timedelta
from itertools import pairwise

import pytest
from conftest import demo_as_of_now, modules_gone

from tabmancer import cli, demo, teambus

# What conftest keeps every test away from, and more: the demo must keep the user away from it too.
CORE_STAND_INS = {
    "sessions._agents_json", "focus.focus_tab", "focus.close_tab", "toast.show", "typein.write_keys",
    "rename.rename", "handover.write_itself", "summarize.ask", "usage.read_usage", "usage.read_codex", "bgjobs._run",
    "report.save", "stats.write_files", "shutdowns.recent_shutdowns", "gitstate.read", "agy.home", "share.open_page",
    "share.reveal", "browsers.places", "actions.close_tabs", "agy._captured", "updates.check_now",
    "card.downloads", "claudeupdate.installed", "teams.project_files", "teams.repository_root",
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
    assert [note.kind for note in notes if not (note.read or note.away)] == ["needs"] * 5 + ["tells"]
    assert [note.team for note in notes if note.waits] == [""] + ["shop"] * 4  # one alone, and a row of a team
    assert [note.away for note in notes].count(True) == 1 and max(len(note.words) for note in notes) > 400
    dash = store.DashboardStore()
    dash.poll()
    named = {session.session_id: session.title for session in dash.sessions.values()}
    assert inbox.notes() == notes and all(note.who == (named[note.session_id] if not note.team else note.who) for note in notes)
    assert {(note.team, note.who) for note in notes if note.team} == {("shop", who) for who in ("tests", "ui", "api", "lead")}


def test_improve_and_route_have_a_ready_answer_and_say_so(tmp_path, monkeypatch):
    from tabmancer import improve, unirouter

    told = []
    for module, name, value in demo.made_up(tmp_path, [], told.append):
        monkeypatch.setattr(module, name, value)
    monkeypatch.setattr("subprocess.Popen", lambda *args, **kwargs: pytest.fail(f"started {args}"))
    goal = improve.improve_goal("Add a dark theme\nand a switch for it", "")
    assert goal.startswith("Add a dark theme\nand a switch for it\n") and "test" in goal
    assert len(improve.improve_message("fix the login page now\nwrite the guide anew", []).splitlines()) == 2  # a session each
    shop = f"{demo.ROOT}{os.sep}shop"
    assert unirouter.suggest_plan(goal, [shop], working=[], taken=set(), refresh_agy=True).kind != "new_team"  # still one matter
    team = unirouter.suggest_plan("Add a checkout with card payment", [shop], working=[], taken=set(), refresh_agy=True)
    assert team.team_name == "checkout-flow" and told == [demo.NO_MODEL] * 4
    assert team.other.kind == unirouter.SINGLE and team.other.why
    better = improve.better("Add a dark theme", [shop])  # the New window's
    assert better.text.startswith("Add a dark theme\n") and len(better.asks) == 1
    assert improve.better(better.text, [shop], team=True) == improve.Better(better.text)  # nothing more to add
    one = unirouter.suggest_plan(better.text, [shop], working=[], taken=set(), refresh_agy=True)
    assert one.kind == unirouter.SINGLE and one.other.kind == unirouter.NEW_TEAM and one.other.count == 2 and one.other.why


def test_the_demos_projects_can_be_picked_and_none_of_yours(tmp_path, monkeypatch):
    from tabmancer import newforms, sessions

    live = demo.prepare(tmp_path / "home")
    for module, name, value in demo.made_up(tmp_path / "home", live, print):
        monkeypatch.setattr(module, name, value)
    names = {project.name for project in newforms.projects(sessions.find_sessions())}
    assert names >= {"shop", "api-server", "pcb-router", "cli-tool"}
    assert newforms.match(str(tmp_path), []) is None


def test_what_would_open_names_no_folder_of_yours(tmp_path):
    from pathlib import Path

    from tabmancer import launch

    told = []
    open_tabs = next(value for module, name, value in demo.stand_ins(tmp_path, [], told.append) if (module, name) == (launch, "open_tabs"))
    one = launch.Launch(title="shop-api", cwd=f"{demo.ROOT}{os.sep}shop", mode=launch.Mode.NEW, session_id="", options=(
        "--settings", str(tmp_path / "config" / "shop.json"), "--append-system-prompt-file", str(tmp_path / "roles" / "api.md")))
    assert open_tabs([one]) == [] and open_tabs([one], "a window") == []
    assert "claude" in told[0] and "shop" in told[0]
    assert tmp_path.name not in told[0] and str(Path.home()) not in told[0]


def test_who_works_goes_on_working_however_long_the_demo_is_open(tmp_path, monkeypatch):
    import time

    from tabmancer import sessions, store, viewmodel

    home = tmp_path / "home"
    live = demo.prepare(home)
    for module, name, value in demo.made_up(home, live, lambda words: None):
        monkeypatch.setattr(module, name, value)
    now, late = time.time(), 20 * 60
    for path in (home / "claude").glob("projects/*/*.jsonl"):  # as if it was opened twenty minutes ago
        os.utime(path, (path.stat().st_mtime - late,) * 2)
    known = {s.session_id: s for s in sessions.find_sessions()}
    sizes = []
    for full in (False, True, False):  # each kind of reading
        known |= store.fresh_sessions(known, store.live_entries(full, {})[0], full)
        sizes.append([known[sid].path.stat().st_size for sid in ("cli-tool", "shop-lead-id", "shop-api-id")])
        for sid in ("cli-tool", "shop-lead-id", "shop-api-id"):
            assert known[sid].live_state == "busy" and not viewmodel.gone_quiet(known[sid])
            assert known[sid].last_active.timestamp() >= now - 1
    assert sizes[0] == sizes[1] == sizes[2]  # not at every look
    assert now - known["api-server"].last_active.timestamp() > late  # who waits for you has waited so long


def test_a_team_started_comes_up_whatever_its_members_run_on(tmp_path, monkeypatch):
    from tabmancer import launch, sessions, teams

    home = tmp_path / "home"
    live = demo.prepare(home)
    for module, name, value in demo.made_up(home, live, lambda words: None):
        monkeypatch.setattr(module, name, value)
    team = teams.new_team("cart", f"{demo.ROOT}{os.sep}shop", "Mend the cart", [
        teams.Member("api", "the endpoints"), teams.Member("ui", "the pages", cli="agy")])
    teams.save(teams.load() | {"cart": team})
    launch.open_tabs([teams.launch(team, member) for member in team.members])
    playing = teams.member_sessions(team, sessions.find_sessions())
    assert {name: (one.cli, one.exit, one.live_state) for name, one in playing.items()} == {
        "lead": ("claude", sessions.Exit.RUNNING, "idle"), "api": ("claude", sessions.Exit.RUNNING, "idle"),
        "ui": ("agy", sessions.Exit.RUNNING, "idle")}


def test_the_tests_demo_is_as_of_now_however_long_ago_it_was_imported(tmp_path, monkeypatch):
    """Its sessions' ends are counted from its import, and a run of every test takes longer than one may be silent."""
    for name in demo.ENVIRON:
        monkeypatch.setenv(name, os.environ.get(name, ""))
    hour = 3600
    monkeypatch.setattr(demo, "NOW", demo.NOW - hour)
    monkeypatch.setattr(demo, "SHUTDOWN", demo.SHUTDOWN - timedelta(seconds=hour))
    monkeypatch.setattr(demo, "SESSIONS", [(*first, ended - hour, branch) for *first, ended, branch in demo.SESSIONS])
    demo_as_of_now(monkeypatch)
    demo.prepare(tmp_path)
    ago = {path.stem: time.time() - path.stat().st_mtime for path in tmp_path.rglob("*.jsonl")}
    assert 55 < ago["cli-tool"] < 90 and 235 < ago["api-server"] < 270
    down = demo.SHUTDOWN.timestamp()
    assert [round(down - ended) for sid, *_, ended, _ in demo.SESSIONS if sid in ("pcb-router", "web-app")] == [30, 12]


@pytest.mark.parametrize("at", ["00:00", "03:00", "07:59", "08:00", "08:30", "14:00", "14:58", "19:59", "20:00", "23:00"])
def test_the_demos_limits_were_read_a_few_minutes_ago_whatever_the_time_is(tmp_path, monkeypatch, at):
    """Opened in the morning or at night, its last reading was hours old, and the limits said that they had reset since."""
    from tabmancer import usage

    now = datetime(2026, 12, 30, *map(int, at.split(":")))
    demo.made_up_limits(now)
    own, work = demo._account(demo.ACCOUNT).key, demo._account(demo.WORK).key
    last = usage.latest(now=now, account=own)
    assert [(limit.label, limit.percent, limit.resets - now) for limit in last] == list(demo.LIMITS)  # as the top bar has it
    assert "reset since" not in usage.last_words(now - timedelta(minutes=3), last, now)
    mine = [r for r in usage.history(now=now, account=own) if r.label == "week"]
    assert [r.percent for r in mine] == sorted(r.percent for r in mine) and mine[0].percent == 18 and len(mine) > 70
    assert max(b.percent - a.percent for a, b in pairwise(mine)) <= 1  # it fills evenly
    session = [r for r in usage.history(now=now, account=own) if r.label == "session"]
    assert 85 < max(r.percent for r in session) < 100 and all(r.resets > r.at for r in session)
    assert sum(b.percent < a.percent for a, b in pairwise(session)) >= 6  # it rose and reset
    theirs = {now - r.at for r in usage.history(now=now, account=work)}
    assert theirs == {timedelta(hours=h) for h in range(5, 10)}
    assert not any(timedelta(hours=5) <= now - r.at <= timedelta(hours=9) for r in mine)
