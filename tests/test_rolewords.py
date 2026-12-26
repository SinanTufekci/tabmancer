"""A member's role in parts (rolewords.py): word for word the role, whatever the team, and each matter found."""

from __future__ import annotations

import pytest

from tabmancer import rolewords, teams

TEAMS = {
    "led": ("lead: plans\napi: the endpoints @opus @high\nreview-api: reads the changes [src/api]", {}),
    "mixed": ("lead: plans\nscreens: the pages @agy\ntests: checks it @codex\napi: x", {"worktrees": True}),
    "peers": ("api: the endpoints\nscreens: the pages", {"peers": True}),
    "decides": ("lead: plans", {"decide": 4}),
}


@pytest.mark.parametrize("kind", TEAMS)
def test_the_parts_are_the_role_word_for_word(kind):
    lines, how = TEAMS[kind]
    team = teams.new_team("shop", "C:/dev/shop", "Build the checkout:\n- cards\n- mail", teams.parse_members(lines, lead_ok=True), **how)
    for member in team.members:
        role = teams.role(team, member)
        parts = rolewords.in_parts(role)
        assert " ".join(words for _, words in parts).split() == role.split()
        names = [name for name, _ in parts]
        assert names[:3] == ["who it is", "the team", "the goal"] and "" not in names
        assert "how it writes" in names and "messages" in names
        # what a wording of teams.role that changed would lose: the start of each kind's own matter
        assert ("who leads" in names) == (team.lead is not None and not member.lead)
        assert ("its work" in names) == (team.lead is None or member.lead)
        assert ("where it works" in names or "where they work" in names) == team.worktrees


def test_who_leads_is_named_whole():
    team = teams.new_team("shop", "C:/dev/shop", "Build it", teams.parse_members(TEAMS["mixed"][0], lead_ok=True))
    leads = dict(rolewords.in_parts(teams.role(team, team.members[1])))["who leads"]
    assert leads.startswith("shop-lead (lead) is the orchestrator")


def test_words_that_are_no_role_stay_whole():
    assert rolewords.in_parts("Do as you like.") == [("", "Do as you like.")]
    assert rolewords.in_parts("") == [("", "")]


def test_what_a_member_runs_on(monkeypatch):
    from tabmancer import agy

    monkeypatch.setattr(agy, "resolve", lambda model="", usage=None, now=None: ("gemini-4-neon-high", ""))
    found = teams.parse_members("a: x @opus @high\nb: y @agy\nc: z @codex\nd: w", lead_ok=True)
    assert [rolewords.runs_on(m) for m in found] == [
        "Claude Code · opus · high", "Antigravity · Neon (High)", "Codex", "Claude Code"]
