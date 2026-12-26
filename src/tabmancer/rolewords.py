"""How a member is shown before it starts: what it runs on, and its role parted where a new matter begins, so that it
can be read. Nothing of the role is changed: the parts put together are the role, word for word."""

from __future__ import annotations

import re

from . import agy, clis, teams

# How each matter of a role begins (teams.role), in the order they come, and what it is about.
STARTS = (
    (r"You are ", "who it is"),
    (r"Team: ", "the team"),
    (r"Team goal:", "the goal"),
    (r"The other members", "the others"),
    (r"There are no other members", "the others"),
    (r"This team communicates", "messages"),
    (r"Messages from them", "messages"),
    (r"Keep messages short", "how it writes"),
    (r"First read the goal", "its work"),
    (r"Split the goal", "its work"),
    (r"Nobody leads this team", "its work"),
    (r"\S+ (?:\(\S+\) )?is the orchestrator: it", "who leads"),
    (r"Each member works in a git worktree", "where they work"),
    (r"You work in a git worktree", "where it works"),
    (r"The user watches", "what it tells you"),
)


def in_parts(role: str) -> list[tuple[str, str]]:
    """(what it is about, the words) one after the other; words no start tells apart stay with those before them."""
    cuts, at = [], 0
    for start, name in STARTS:
        found = re.compile(rf"(?:(?<=\s)|^){start}").search(role, at)
        if found:
            cuts.append((found.start(), name))
            at = found.start() + 1
    if not cuts or cuts[0][0]:
        cuts.insert(0, (0, ""))
    ends = [start for start, _ in cuts[1:]] + [len(role)]
    return [(name, role[start:end].strip()) for (start, name), end in zip(cuts, ends, strict=True)]


def runs_on(member: teams.Member) -> str:
    """'Claude Code · opus · high', 'Antigravity · Neon (High)', 'Codex'."""
    if member.cli == "agy":
        return f"{agy.NAME} · {agy.label(agy.resolve(member.model)[0]) or 'no model now'}"
    return " · ".join(part for part in (clis.label(member.cli), member.pick.words()) if part)
