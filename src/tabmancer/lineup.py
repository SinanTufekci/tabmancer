"""A line-up's text, read and changed a member at a time: what the New team window's cards stand on.

The text stays the one truth (teams.parse_members reads it): a card is a piece of it, and a change on a card
rewrites that piece alone. The rest of the text, a line that names nobody or a word no card can show among it,
is left as it was written, and is said (Piece.note).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from . import clis, picks, teams
from .teams import Member

BULLET = re.compile(r"^\s*(?:(?:[-*•]|\d+[.)])\s+)?")  # what may stand before a name (teams.parse_members)
NEW = "member"  # a new card's name till it has one


@dataclass(frozen=True)
class Piece:
    """A member's own part of the text (start to end), or a part that has no card (member None). note: what is
    written there that does not count, in a few words."""

    start: int
    end: int
    member: Member | None = None
    note: str = ""


@dataclass(frozen=True)
class Edit:
    """Put new in place of the text from start to end."""

    start: int
    end: int
    new: str

    def apply(self, text: str) -> str:
        return text[:self.start] + self.new + text[self.end:]


def spans(text: str) -> list[tuple[int, int]]:
    """Where the parts stand that may each be a member: the lines, and what a ';' parts in one."""
    out, at = [], 0
    for line in text.split("\n"):
        begin = 0
        for cut in teams.NEXT_MEMBER.finditer(line):
            out.append((at + begin, at + cut.start()))
            begin = cut.end()
        out.append((at + begin, at + len(line)))
        at += len(line) + 1
    return out


def pieces(text: str, lead_ok: bool = True) -> list[Piece]:
    """The text's parts in their order, the empty ones left out: the members are teams.parse_members's."""
    out: list[Piece] = []
    seen: set[str] = set()
    for start, end in spans(text):
        raw = text[start:end]
        if not raw.strip():
            continue
        found = teams.parse_members(raw, lead_ok=True)
        if not found:
            out.append(Piece(start, end, note="names nobody"))
        elif found[0].name in seen:
            out.append(Piece(start, end, note=f"{found[0].name} is there already"))
        elif found[0].lead and not lead_ok:
            out.append(Piece(start, end, note="the team has its lead"))
        else:
            seen.add(found[0].name)
            out.append(Piece(start, end, found[0], unused(raw, found[0])))
    return out


def tagged(raw: str) -> tuple[str, list[str]]:
    """A part without the @words at its end, and those, in their order."""
    words: list[str] = []
    while found := picks.TAG.search(raw):
        words.insert(0, found[1])
        raw = raw[:found.start()]
    return raw, words


def kind_of(word: str) -> str:
    """What an @word picks: 'cli', 'effort' or 'model'."""
    low = word.lower()
    return "cli" if low in teams.TEAM_CLIS else "effort" if low in picks.EFFORTS else "model"


def unused(raw: str, member: Member) -> str:
    """The @words of a part that change nothing: one written over by a later one, and an effort where the CLI
    takes none of ours."""
    _, words = tagged(raw)
    last = {kind_of(word): at for at, word in enumerate(words)}
    lost = [word for at, word in enumerate(words) if last[kind_of(word)] != at
            or (kind_of(word) == "effort" and member.cli != "claude")]
    return f"{' '.join('@' + word for word in lost)} {'does' if len(lost) == 1 else 'do'} not count" if lost else ""


def _one(text: str) -> str:
    return " ".join(text.split())


def _said(area: str) -> str:
    """What a member does, as typed on its card: words, also where they end as a model or a folder does ("asks
    @admin", "tidies [old]"): a full stop after them, and the text reads them back as words."""
    area = _one(area)
    return f"{area}." if picks.TAG.search(area) or teams.OWNS.search(area) else area


def written(raw: str, *, name: str | None = None, area: str | None = None, owns: str | None = None,
            cli: str | None = None, model: str | None = None, effort: str | None = None) -> str:
    """The part with what is given changed, and all else as it was written ('' takes a thing out)."""
    body, words = tagged(raw)
    tags = raw[len(body):]
    if (cli, model, effort) != (None, None, None):
        for kind, value in (("cli", cli), ("model", model), ("effort", effort)):
            if value is None:
                continue
            at = max((i for i, word in enumerate(words) if kind_of(word) == kind), default=None)
            if value and at is not None:
                words[at] = value
            elif value:  # as Member.line writes them: the CLI, the model, the effort
                before = {"cli": (), "model": ("cli",), "effort": ("cli", "model")}[kind]
                words.insert(max((i + 1 for i, word in enumerate(words) if kind_of(word) in before), default=0), value)
            else:
                words = [word for word in words if kind_of(word) != kind]
        tags = "".join(f" @{word}" for word in words) + (tags[len(tags.rstrip()):] if tags else "")
    owned = teams.OWNS.search(body)
    front, bracket = (body[:owned.start()], body[owned.start():]) if owned else (body, "")
    if owns is not None:
        clean = _one(owns).replace("[", "").replace("]", "")
        bracket = f" [{clean}]" if clean else ""
    if name is not None or area is not None:
        lead_in = BULLET.match(front)
        begin = lead_in.end() if lead_in else 0
        was, colon, focus = front[begin:].partition(":")
        if name is not None:
            was = teams.clean(name) + ("" if colon else was[len(was.rstrip()):])
        if area is not None:
            colon, focus = (":", f" {_said(area)}") if _one(area) else ("", "")
            was = was.rstrip()
        front = front[:begin] + was + colon + focus
    return front + bracket + tags


def changed(text: str, piece: Piece, **what: str) -> Edit:
    """The edit that makes these changes to a member (written's names). A ';' typed into an area may not start
    another member there, nor one in a folder: it becomes a comma."""
    raw = text[piece.start:piece.end]
    new = written(raw, **what)
    if len([s for s in spans(new) if new[s[0]:s[1]].strip()]) > 1:
        new = written(raw, **{key: words.replace(";", ",") if key in ("area", "owns") else words for key, words in what.items()})
    return Edit(piece.start, piece.end, new)


def on_cli(member: Member, cli: str) -> dict[str, str]:
    """The words for a member moved to a CLI: named where Claude Code would not be meant without it."""
    said = "" if cli == "claude" and clis.main_cli() == "claude" else cli
    return {"cli": said} if cli != member.cli else {}


def problem(text: str, piece: Piece, name: str, lead_ok: bool = True) -> str:
    """Why a member cannot have this name, '' when it can."""
    new = teams.clean(name)
    if not new:
        return "a name needs a letter or a digit"
    if new == teams.LEAD and not (piece.member and piece.member.lead):
        return "lead is the one who leads"
    if any(p.member and p.start != piece.start and p.member.name == new for p in pieces(text, lead_ok)):
        return f"{new} is there already"
    return ""


def added(text: str, lead_ok: bool = True) -> tuple[Edit, str]:
    """A new member on a line of its own at the end, and its name (free, to be written over)."""
    taken = {p.member.name for p in pieces(text, lead_ok) if p.member}
    name = next(n for n in (NEW, *(f"{NEW}-{i}" for i in range(2, len(taken) + 3))) if n not in taken)
    end = len(text.rstrip())
    return Edit(end, len(text), f"\n{name}" if end else name), name


def without(text: str, piece: Piece) -> Edit:
    """A member out of the text, with its line when it stood alone on it, else with one ';'."""
    start, end = piece.start, piece.end
    if text[end:end + 1] == ";":
        end += 1
    elif text[start - 1:start] == ";":
        start -= 1
    elif text[end:end + 1] == "\n":
        end += 1
    elif text[start - 1:start] == "\n":
        start -= 1
    return Edit(start, end, "")
