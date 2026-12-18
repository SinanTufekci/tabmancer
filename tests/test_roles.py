"""Help with the roles: the files a member owns, the rules of the usual kinds of member, a line-up
suggested for the goal (Ctrl+R) and what a member is told, word for word (Ctrl+G)."""

from __future__ import annotations

import subprocess

from tabmancer import summarize, teams

REAL_ASK = summarize.ask  # conftest stubs it for every test; one test drives it through a fake subprocess


def test_a_line_can_say_which_files_are_the_members_own():
    api, review = teams.parse_members("- api: the endpoints [src/api, docs/api.md] @sonnet @high\n2. review: checks")
    assert (api.name, api.focus, api.owns, api.model, api.effort) == (
        "api", "the endpoints", "src/api, docs/api.md", "sonnet", "high")
    assert api.line() == "api: the endpoints [src/api, docs/api.md] @sonnet @high" and review.line() == "review: checks"
    team = teams.new_team("shop", "C:/shop", "Ship it", [api, review])
    role = teams.role(team, api)
    assert "Yours to edit: src/api, docs/api.md. The others' files are theirs" in role
    assert "shop-api (the endpoints; owns src/api, docs/api.md)" in teams.role(team, review)  # the others know
    teams.save({"shop": team})
    assert teams.load()["shop"].members[1].owns == "src/api, docs/api.md"


def test_the_usual_kinds_of_member_get_their_rules():
    team = teams.new_team("shop", "C:/shop", "Ship it",
                          teams.parse_members("reviewer: checks\ntests: e2e\ndocs: guide\nresearch: options\napi: x"))
    rules = {m.name: teams.role(team, m) for m in team.members if not m.lead}
    assert "you do not change the code yourself" in rules["reviewer"]
    assert "rather than fixing their code yourself" in rules["tests"]
    assert "You write the documentation" in rules["docs"] and "change no files" in rules["research"]
    assert teams.kind_of(team.members[-1]) is None and teams.duties(team.members[-1]) == ""


def test_the_suggestion_is_asked_with_the_goal_and_the_projects_top_level(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "README.md").write_text("# Shop\nA small web shop.", encoding="utf-8")
    (tmp_path / ".git").mkdir()
    prompt = teams.suggestion_prompt("Add a checkout", str(tmp_path), 4)
    assert "Goal: Add a checkout" in prompt and "At its top level: src/, README.md" in prompt
    assert "A small web shop." in prompt and ".git" not in prompt and "besides a lead: 2 to 4," in prompt
    assert "Team size: N, because" in prompt  # the size and why, asked for first
    answer = ("Here you go:\n```\nTeam size: 1, because one part.\nlead: plans @opus @xhigh\n"
              "- api: endpoints [src/api] @sonnet\n```")
    lines = teams.suggested_lines(answer)
    assert lines == "lead: plans @opus @xhigh\napi: endpoints [src/api] @sonnet"  # the size line is no member
    assert teams.suggested_size(answer, lines) == (1, True, "because one part.")


def test_the_size_is_what_the_lines_name_and_the_why_is_claudes():
    for said, why in [("**Team size:** 3, because the parts are separate", "because the parts are separate"),
                      ("**Team size**: 3, because the parts are separate", "because the parts are separate"),
                      ("Team size: 3 — three separate parts.", "three separate parts."),
                      ("- team size: 3", ""), ("Nothing about the size.", "")]:
        lines = "web: pages\napi: endpoints\ntests: e2e"
        assert teams.suggested_size(f"{said}\n{lines}", lines) == (3, False, why), said
    lines = "web: pages\napi: endpoints"  # it said 5 and named 2: what is written counts
    assert teams.suggested_size(f"Team size: 5, because\n{lines}", lines)[0] == 2
    assert teams.SUGGEST_MOST == 8 and "2 to 8," in teams.suggestion_prompt("g", ".")


def test_in_a_git_repository_the_suggestion_sees_its_files_folder_by_folder(tmp_path):
    for name in ("src/api/routes.py", "src/api/models.py", "README.md"):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text("x", encoding="utf-8")
    for argv in (["init", "-q"], ["add", "."]):
        subprocess.run(["git", "-C", str(tmp_path), *argv], check=True, capture_output=True)
    assert teams.project_files(tmp_path) == "./: README.md\nsrc/api/: models.py, routes.py"
    assert "Its files, by folder: \n./: README.md\nsrc/api/: models.py, routes.py" in teams.suggestion_prompt(
        "goal", str(tmp_path))


def test_ask_leaves_the_model_to_your_settings_and_passes_the_effort(monkeypatch):
    ran = []
    monkeypatch.setattr(summarize.shutil, "which", lambda name: "claude" if name == "claude" else None)  # no agy
    monkeypatch.setattr(summarize.subprocess, "run",
                        lambda argv, **kw: ran.append(argv) or subprocess.CompletedProcess(argv, 0, "ok", ""))
    assert REAL_ASK("hello", "", effort="medium") == "ok"
    assert "--model" not in ran[0] and ran[0][ran[0].index("--effort") + 1] == "medium"
    REAL_ASK("hello", "haiku")
    assert ran[1][ran[1].index("--model") + 1] == "haiku" and "--effort" not in ran[1]


def test_quiet_workers_applies_to_workers_only_and_keeps_direct_user_replies():
    # Default on for teams with a lead: workers get the short-chat rule + direct-user exception; lead does not.
    team = teams.new_team("shop", "C:/shop", "Ship it", teams.parse_members("api: endpoints\nui: screens"))
    assert team.quiet_workers is True
    lead, api = team.members[0], team.members[1]
    assert "not your tab" not in teams.role(team, lead)
    worker_role = teams.role(team, api)
    assert "The user watches shop-lead, not your tab." in worker_role
    assert "SendMessage" in worker_role and "one short status line" in worker_role
    assert "if the user messages you directly in this chat, answer them normally and in full" in worker_role

    # Off: neither lead nor workers get the quiet-workers rule.
    chatty = teams.new_team("shop", "C:/shop", "Ship it", teams.parse_members("api: endpoints"), quiet_workers=False)
    assert chatty.quiet_workers is False
    assert "not your tab" not in teams.role(chatty, chatty.members[1])

    # Peers: always off, even if quiet_workers=True was requested.
    peers = teams.new_team("pair", "C:/shop", "Ship it", teams.parse_members("api: a\nui: b"),
                           peers=True, quiet_workers=True)
    assert peers.quiet_workers is False
    assert all("not your tab" not in teams.role(peers, m) for m in peers.members)

    # Cross-CLI bus team: mentions the member's bus send mechanism and direct user exception on tab or bus.
    mixed = teams.new_team("mix", "C:/shop", "Ship it",
                           teams.parse_members("api: endpoints\nui: screens @agy\nqa: tests @codex"))
    by_name = {m.name: teams.role(mixed, m) for m in mixed.members}
    assert "not your tab" not in by_name["lead"]
    assert "tabmancer team send" in by_name["api"] and "from user on the team bus" in by_name["api"]
    assert ("the team_send tool" in by_name["ui"] or "send`" in by_name["ui"]) and "from user on the team bus" in by_name["ui"]
    assert "the team_send tool" in by_name["qa"] and "from user on the team bus" in by_name["qa"]


def test_quiet_workers_saves_loads_and_defaults_on_for_legacy_lead_teams():
    from tabmancer.config import write_json

    on_team = teams.new_team("shop", "C:/shop", "Goal", teams.parse_members("api: endpoints"), quiet_workers=True)
    off_team = teams.new_team("chatty", "C:/shop", "Goal", teams.parse_members("api: endpoints"), quiet_workers=False)
    teams.save({"shop": on_team, "chatty": off_team})
    loaded = teams.load()
    assert loaded["shop"].quiet_workers is True and loaded["chatty"].quiet_workers is False

    # Legacy teams.json without quiet_workers defaults True for lead teams and False for peer teams.
    write_json(teams.FILE, {"teams": [
        {"name": "oldlead", "cwd": "C:/shop", "goal": "g",
         "members": [{"name": "lead", "lead": True}, {"name": "api", "lead": False}]},
        {"name": "oldpeers", "cwd": "C:/shop", "goal": "g",
         "members": [{"name": "a", "lead": False}, {"name": "b", "lead": False}]},
    ]})
    legacy = teams.load()
    assert legacy["oldlead"].quiet_workers is True and legacy["oldpeers"].quiet_workers is False
