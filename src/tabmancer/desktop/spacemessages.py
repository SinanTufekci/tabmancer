"""What the teams and the lone sessions said, for the space (graphspace) to fly: names as the space's keys, and
the messages new since the last look."""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..store import DashSnapshot
from .teamgraph import YOU, node_of

if TYPE_CHECKING:
    from .graphspace import Member


def pair(a: str, b: str) -> tuple[str, str]:
    return (a, b) if a <= b else (b, a)


def key_of(team: str, name: str, opened: set[str]) -> str | None:
    """A name in a team's messages as the space's key: its open member's, or you."""
    node = node_of(name, opened)
    return None if node is None else node if node == YOU else f"{team}/{node}"


class Messages:
    """What each team said, seen once: the messages new since the last look fly (the first look only
    takes note), between two open members or a member and you; plus lone sessions receiving a new prompt."""

    def __init__(self) -> None:
        self.seen: dict[str, set] = {}
        self.seen_lone: dict[str, str] = {}

    def new(self, snap: DashSnapshot, members: list[Member]) -> list[tuple[str, str]]:
        opened: dict[str, set[str]] = {}
        for m in members:
            opened.setdefault(m.team, set()).add(m.name)
        out = []
        for name, state in snap.team_states.items():
            said = list(getattr(state, "said", None) or [])
            keys = {(m.sender, m.receiver, m.text) for m in said}
            if name not in self.seen:
                self.seen[name] = keys
                continue
            seen = self.seen[name]
            for message in said:
                key = (message.sender, message.receiver, message.text)
                if key in seen:
                    continue
                a = key_of(name, message.sender, opened.get(name, set()))
                if a is None:
                    continue
                if message.receiver == "all":
                    for target in sorted(opened.get(name, set())):
                        b = key_of(name, target, opened.get(name, set()))
                        if b is not None and a != b:
                            out.append((a, b))
                    continue
                b = key_of(name, message.receiver, opened.get(name, set()))
                if b is not None and a != b:
                    out.append((a, b))
            self.seen[name] = keys
        for gone in set(self.seen) - set(snap.team_states):
            del self.seen[gone]
        active_lone: set[str] = set()
        sessions = getattr(snap, "sessions", None) or {}
        for m in members:
            if not (m.key.startswith("/") and m.live and m.session):
                continue
            active_lone.add(m.session)
            sess = sessions.get(m.session)
            prompt = str(getattr(sess, "last_prompt", "") or "").strip() if sess is not None else ""
            if m.session not in self.seen_lone:
                self.seen_lone[m.session] = prompt
                continue
            prev = self.seen_lone[m.session]
            self.seen_lone[m.session] = prompt
            if prompt and prompt != prev:
                out.append((YOU, m.key))
        for gone in set(self.seen_lone) - active_lone:
            del self.seen_lone[gone]
        return out
