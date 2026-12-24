"""Teams: members, their roles and tabs, who is who, and what they said to each other."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from conftest import role_of

from tabmancer import teams
from tabmancer.launch import Launch, Mode
from tabmancer.sessions import Exit, Session


def team(tmp_path, *members):
    folder = tmp_path / "shop"
    folder.mkdir(exist_ok=True)
    return teams.new_team("Shop!", str(folder), "Add a checkout", list(members) or teams.parse_members(
        "api: endpoints; ui: screens"))


def test_members_come_from_a_line_and_the_orchestrator_comes_first(tmp_path):
    assert [(m.name, m.focus) for m in teams.parse_members("API: the endpoints; Ui Team:screens\ntests; api: dup")] == \
        [("api", "the endpoints"), ("ui-team", "screens"), ("tests", "")]
    made = team(tmp_path)
    assert made.name == "shop" and [m.name for m in made.members] == ["lead", "api", "ui"]
    assert made.lead.name == "lead" and made.session_name(made.members[1]) == "shop-api"
    assert made.member_of("shop-ui") == "ui" and made.member_of("other-session") == "other-session"
    for line in teams.TEMPLATES.values():
        assert len(teams.parse_members(line)) >= 2


def test_each_member_starts_with_its_name_role_and_the_inbound_setting(tmp_path):
    made = team(tmp_path)
    lead, api = made.members[0], made.members[1]
    argv = teams.launch(made, api).argv
    assert argv[:3] == ["claude", "--name", "shop-api"]
    settings = argv[argv.index("--settings") + 1]
    with open(settings, encoding="utf-8") as f:
        given = json.load(f)
    assert given.pop("crossSessionInbound") == "accept" and list(given) == ["hooks", "permissions"]  # test_pending_question, test_asking
    assert "--allowedTools=SendMessage,ListAgents" in argv  # one piece, or it swallows the prompt
    prompt = role_of(argv)
    assert "shop-lead" in prompt and "shop-ui" in prompt and "endpoints" in prompt and "\n" not in prompt
    assert argv[-1].endswith("shop-api.md")  # members wait for their first task: no prompt of their own
    lead_argv = teams.launch(made, lead).argv
    assert lead_argv[-1].startswith("Goal: Add a checkout") and "orchestrator" in teams.role(made, lead)


def test_start_opens_the_closed_and_the_missing_with_the_orchestrator_last(tmp_path):
    made = team(tmp_path)
    closed = Session(session_id="api-1", path=tmp_path / "api.jsonl", cwd=made.cwd, exit=Exit.CLEAN)
    running = Session(session_id="ui-1", path=None, cwd=made.cwd, exit=Exit.RUNNING)
    launches = teams.start(made, {"api": closed, "ui": running})
    assert [launch.title for launch in launches] == ["shop: api", "shop: lead"]
    assert launches[0].mode is Mode.RESUME and launches[0].argv[:4] == ["claude", "--resume", "api-1", "--name"]
    assert launches[1].mode is Mode.NEW
    assert [launch.mode for launch in teams.start(made, {"api": closed}, fresh=True)] == [Mode.NEW] * 3


def test_a_teams_tabs_carry_its_window_resumed_from_the_list_too_but_a_fork_is_its_own(tmp_path):
    """Every member's tab (new, resumed, the lead's) and a member resumed from the list as that member open in
    the team's Windows Terminal window from the desktop window; a fork of one is a session of its project."""
    made = team(tmp_path)
    closed = Session(session_id="api-1", path=tmp_path / "api.jsonl", cwd=made.cwd, exit=Exit.CLEAN)
    launches = teams.start(made, {"api": closed})
    assert [launch.window for launch in launches] == ["tabmancer-team-shop"] * 3
    assert {launch.mode for launch in launches} == {Mode.RESUME, Mode.NEW}
    listed = Session(session_id="api-1", path=None, cwd=made.cwd, title="shop-api")
    resumed = teams.as_member(listed, Launch("shop: x", made.cwd, Mode.RESUME, "api-1"), {"shop": made})
    assert resumed.window == "tabmancer-team-shop" and resumed.title == "shop: api"
    fork = teams.as_member(listed, Launch("shop: x", made.cwd, Mode.FORK, "api-1"), {"shop": made})
    assert fork.window == "" and fork.title == "shop: x"


def test_from_the_desktop_window_a_team_and_a_lone_session_open_in_their_own_windows(tmp_path, monkeypatch):
    """The seam: what Enter opens (actions.launch_for, teams.start) through actions.open_launches and the real
    launch.open_tabs, as the window's front calls it (window "": none named), while gui_tabs is on: one wt
    command line a window, the lone one's in its project's, the team's in its own with the lead last."""
    from tabmancer import actions
    from tabmancer import launch as L

    started: list[list[str]] = []

    class Started:
        def wait(self, timeout=None):
            return 0

    monkeypatch.setattr(L, "terminal_kind", lambda: "windows-terminal")
    monkeypatch.setattr(L.claudeupdate, "before_opening", lambda: None)
    monkeypatch.setattr(L.subprocess, "Popen", lambda command, **kwargs: started.append(command) or Started())
    monkeypatch.delenv("WT_SESSION", raising=False)
    made = team(tmp_path)
    lone = Session(session_id="z1", path=None, cwd=str(tmp_path / "blog"), title="a post", exit=Exit.CLEAN)
    launches = [actions.launch_for(lone, Mode.RESUME, saved={"shop": made}), *teams.start(made, {})]
    with L.gui_tabs("tabmancer"):
        opened = actions.open_launches(launches, lambda: set(), lambda rest: L.open_tabs(rest, ""))
    assert len(opened.opened) == 4 and not opened.leftover
    assert [command[1:3] for command in started] == [["-w", "tabmancer-project-blog"], ["-w", "tabmancer-team-shop"]]
    titles = [started[1][i + 2] for i, arg in enumerate(started[1]) if arg == "new-tab"]
    assert titles == ["shop: api", "shop: ui", "shop: lead"]


def test_a_members_tab_attached_in_the_background_opens_in_its_teams_window_too(tmp_path):
    """Enter on a member running in the background (the list's row, or the B screen's job) attaches to it in its
    team's window, as its other tabs; a background session of no team, or a member of another folder, in its
    project's (window "")."""
    from datetime import datetime

    from tabmancer import actions, backgroundwords
    from tabmancer.bgjobs import Job
    from tabmancer.sessions import Status

    made = team(tmp_path)
    saved = {"shop": made}
    member = Session(session_id="api-1", path=None, cwd=made.cwd, title="shop-api", status=Status.BACKGROUND)
    lone = Session(session_id="z-1", path=None, cwd=made.cwd, title="nightly tests", status=Status.BACKGROUND)
    attached = actions.launch_for(member, Mode.RESUME, {"id": "bg-1"}, saved)
    assert (attached.mode, attached.session_id, attached.window) == (Mode.ATTACH, "bg-1", "tabmancer-team-shop")
    assert actions.launch_for(lone, Mode.RESUME, {"id": "bg-2"}, saved).window == ""
    now = datetime.now()
    job = Job(id="bg-1", session_id="api-1", name="shop-api", cwd=made.cwd, state="working", running=True, started=now)
    assert backgroundwords.attach_launch(job, saved).window == "tabmancer-team-shop"
    other = Job(id="bg-3", session_id="x", name="shop-api", cwd=str(tmp_path), state="idle", running=True, started=now)
    assert backgroundwords.attach_launch(other, saved).window == ""
    assert backgroundwords.attach_launch(job, {}).window == ""


def test_members_are_found_by_name_open_or_closed(tmp_path):
    made = team(tmp_path)
    now = datetime.now()
    old = Session(session_id="a0", path=None, cwd=made.cwd, title="shop-api", last_active=now - timedelta(days=1))
    new = Session(session_id="a1", path=None, cwd=made.cwd, title="shop-api", last_active=now)
    elsewhere = Session(session_id="x", path=None, cwd="C:/other", title="shop-ui", last_active=now)
    open_lead = Session(session_id="l1", path=None, cwd=made.cwd, title="something else")
    found = teams.member_sessions(made, [old, new, elsewhere, open_lead], {"shop-lead": {"sessionId": "l1"}})
    assert found["api"] is new and found["lead"] is open_lead and found["ui"] is None


def stamp(minutes):
    return (datetime.now(timezone.utc) - timedelta(minutes=minutes)).isoformat().replace("+00:00", "Z")


def write(path, records):
    path.write_text("".join(json.dumps(r, separators=(",", ":")) + "\n" for r in records), encoding="utf-8")


def send(to, text, minutes):
    return {"type": "assistant", "timestamp": stamp(minutes), "message": {"content": [
        {"type": "tool_use", "id": "t", "name": "SendMessage", "input": {"to": to, "message": text,
                                                                           "summary": f"about {text}"}}]}}


def peer(sender, text, minutes):
    return {"type": "user", "isMeta": True, "timestamp": stamp(minutes),
            "origin": {"kind": "peer", "from": "uds:x", "name": sender, "body": text},
            "message": {"content": f"Another Claude session sent a message: {text}"}}


def test_the_conversation_is_read_back_from_the_transcripts(tmp_path):
    made = team(tmp_path)
    lead_log, api_log = tmp_path / "lead.jsonl", tmp_path / "api.jsonl"
    write(lead_log, [
        {"type": "user", "timestamp": stamp(10), "message": {"content": "build the checkout"}},
        send("shop-api", "make the endpoint", 9),
        send("uds:\\\\.\\pipe\\LOCAL\\cc-msg-ui", "draw the form", 8),  # addressed by pipe
        peer("shop-api", "endpoint done", 2)])
    write(api_log, [peer("shop-lead", "make the endpoint", 8), send("shop-lead", "endpoint done", 3)])
    sessions = {"lead": Session(session_id="l", path=lead_log, cwd=made.cwd),
                "api": Session(session_id="a", path=api_log, cwd=made.cwd), "ui": None}
    live = {"shop-ui": {"sessionId": "u", "messagingSocketPath": "\\\\.\\pipe\\LOCAL\\cc-msg-ui"}}
    said = teams.conversation(made, sessions, live)
    shown = [(m.sender, m.receiver, m.text, m.delivered) for m in said]
    assert shown == [("you", "lead", "build the checkout", True),
                     ("lead", "api", "make the endpoint", True),       # read by api: once, as read
                     ("lead", "ui", "draw the form", False),           # ui has not read it yet
                     ("api", "lead", "endpoint done", True)]
    assert said[1].summary == "about make the endpoint"
    with lead_log.open("a", encoding="utf-8") as f:  # more is read incrementally
        f.write(json.dumps(send("shop-api", "now add tests", 1), separators=(",", ":")) + "\n")
    assert teams.conversation(made, sessions, live)[-1].text == "now add tests"


def mid_turn(sender, text, minutes, msg_id):
    """A message that came while the session was busy: taken in mid-turn as an attachment."""
    return {"type": "attachment", "timestamp": stamp(minutes), "attachment": {
        "type": "queued_command", "prompt": f"<cross-session-message>{text}</cross-session-message>",
        "origin": {"kind": "peer", "from": "uds:x", "msg_id": msg_id, "name": sender, "body": text}}}


def test_a_message_taken_in_mid_turn_counts_as_read(tmp_path):
    made = team(tmp_path)
    lead_log, api_log = tmp_path / "lead.jsonl", tmp_path / "api.jsonl"
    write(lead_log, [send("shop-api", "make the endpoint", 9), send("shop-api", "and its tests", 5)])
    received = peer("shop-lead", "and its tests", 4)
    received["origin"]["msg_id"] = "m2"
    write(api_log, [mid_turn("shop-lead", "make the endpoint", 8, "m1"),
                    mid_turn("shop-lead", "and its tests", 4, "m2"), received])  # the same one twice
    sessions = {"lead": Session(session_id="l", path=lead_log, cwd=made.cwd),
                "api": Session(session_id="a", path=api_log, cwd=made.cwd), "ui": None}
    said = teams.conversation(made, sessions, {})
    assert [(m.sender, m.receiver, m.text, m.delivered) for m in said] == [
        ("lead", "api", "make the endpoint", True), ("lead", "api", "and its tests", True)]


def test_a_long_goal_of_several_lines_goes_in_the_role_file_and_the_tabs_still_open(tmp_path):
    import subprocess

    from tabmancer import launch as L

    plan = "## Status\n- master pushed\n\n\n\n## Build\n```\ngit checkout -- i18n/ ; gradlew --stop\n```\n" + (
        "A line of the plan, long enough to count. " * 90)
    lineup = "lead @opus @xhigh\n" + "\n".join(f"m{i}: part {i}; and more of it [src/m{i}] @sonnet" for i in range(5))
    team = teams.new_team("big", str(tmp_path), plan, teams.parse_members(lineup, lead_ok=True))
    assert [m.name for m in team.members] == ["lead", "m0", "m1", "m2", "m3", "m4"]
    assert team.members[1].focus == "part 0; and more of it" and team.members[1].owns == "src/m0"
    assert "\n\n\n" not in team.goal and "```\ngit checkout" in team.goal  # its lines kept
    launches = teams.start(team, {})
    role = role_of(launches[0].argv)
    assert "Team goal:\n\n## Status" in role and team.goal in role  # the whole goal, as written
    first = launches[-1].argv[-1]  # the lead's first message names the goal on one line, cut short
    assert first.startswith("Goal: ## Status - master pushed") and "the whole goal is in your role" in first
    assert len(first) < 500 and teams.from_tabmancer(team, first)
    for command in L.windows_terminal_commands(launches, "0"):
        assert len(subprocess.list2cmdline(command)) <= L.WT_MOST


def test_a_semicolon_inside_a_members_part_stays_in_it():
    members = teams.parse_members("art: drafts first; icons, splash and the store pictures [assets/] @sonnet @high\n"
                                  "ui: the screens; worktree _wt/ui; docs: the guide; tests @haiku; review")
    assert [(m.name, m.focus, m.owns, m.model) for m in members] == [
        ("art", "drafts first; icons, splash and the store pictures", "assets/", "sonnet"),
        ("ui", "the screens; worktree _wt/ui", "", ""), ("docs", "the guide", "", ""), ("tests", "", "", "haiku"),
        ("review", "", "", "")]
    assert teams.suggested_lines("- örnek: bir iş\nHere you go:") == "ornek: bir iş"  # a name in any letters


def test_opening_members_are_claimed_once_and_given_back():
    """claim_opening: the check and the note in one step under opening.json's lock; forget_opening gives
    back the ones that did not start, so s may start them again at once."""
    assert teams.claim_opening(["shop-api", "shop-ui"], now=1000.0) == set()
    assert teams.claim_opening(["shop-ui", "shop-lead"], now=1010.0) == {"shop-ui"}  # the second start
    assert teams.opening(now=1020.0) == {"shop-api", "shop-ui", "shop-lead"}
    assert teams.opening(now=1000.0 + teams.OPENING_SECONDS) == {"shop-lead"}  # the first two have come up
    teams.forget_opening(["shop-lead", "nobody"], now=1020.0)
    assert teams.opening(now=1020.0) == {"shop-api", "shop-ui"}
    teams.forget_opening([])
    assert not (teams.config_dir() / f"{teams.OPENING_FILE}.lock").exists()


def test_a_busy_opening_file_claims_nothing(monkeypatch):
    from tabmancer import config

    monkeypatch.setattr(config.time, "sleep", lambda seconds: None)
    with config.locked(teams.OPENING_FILE):
        try:
            teams.claim_opening(["shop-api"])
            raise AssertionError("claimed under another's lock")
        except config.Busy:
            pass
        teams.forget_opening(["shop-api"])  # best effort: no error
    assert teams.opening() == set()


def test_a_member_made_from_a_session_takes_its_models_alias_not_the_version_it_ran_on(tmp_path):
    """A full id kept every fresh session of the member (a handover's) on the old version."""
    def session(sid: str, model: str, cli: str = "claude") -> Session:
        return Session(session_id=sid, path=tmp_path / f"{sid}.jsonl", cwd=str(tmp_path), title=sid, model=model, cli=cli)

    team = teams.form_from_sessions([session("one", "claude-opus-5-5"), session("two", "claude-sonnet-5-5"),
                                     session("three", "<synthetic>"), session("four", "gemini-4-neon-high", "agy")])
    assert [m.model for m in team.members] == ["opus", "sonnet", "", "gemini-4-neon-high"]
    joined = teams.join_session(team.name, session("five", "claude-opus-5-5"))
    assert joined is not None and joined[1].model == "opus"
    opened = teams.launch(joined[0], joined[1], prompt="notes").argv  # a fresh session, as a handover opens it
    assert opened[opened.index("--model") + 1] == "opus"
