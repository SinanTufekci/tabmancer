"""What the bar says of each CLI's plan limits: which CLI, which window, how much of it is used, and when it starts anew.
Only what was read: a CLI with one window has one line, one without a reading says so. No Qt in here."""

from __future__ import annotations

import re
from collections.abc import Collection, Iterable
from dataclasses import dataclass
from datetime import datetime

from .. import agy, usage
from .. import viewmodel as VM

NAMES = {"claude": "Claude", "codex": "Codex", "agy": agy.NAME}
UNREAD = "not read yet"
NEAR = 85  # percent used from which a window says when it starts anew
SHOWN_FROM = 50  # a model's own limit, or another account's, says something from here on
WORDS = {"session": "5-hour", "5h": "5-hour", "day": "daily", "week": "weekly", "month": "monthly"}
ORDER = tuple(dict.fromkeys(WORDS.values()))
_LABEL = re.compile(r"^(?:(?P<before>.+) )?(?P<window>session|5h|day|week|month|limit|\d+[dhm])(?: (?P<after>.+))?$")


@dataclass(frozen=True)
class Line:
    window: str  # '5-hour', 'weekly', ...: said beside it, always
    percent: int  # used
    resets: datetime | None = None
    model: str = ""  # the model it is for alone, when it is

    @property
    def word(self) -> str:
        return f"{self.model} {self.window}".strip()

    @property
    def near(self) -> bool:
        return self.percent >= NEAR

    def left(self, now: datetime | None = None) -> str:
        return usage.until(self.resets, now)


@dataclass(frozen=True)
class Row:
    cli: str
    name: str
    lines: tuple[Line, ...] = ()
    said: str = ""  # instead of lines
    who: str = ""  # the account signed in, where the name has none

    def tip(self, now: datetime | None = None) -> str:
        told = [f"{line.word}: {line.percent}% used" + (f", starts anew in {left}" if (left := line.left(now)) else "") for line in self.lines]
        return "\n".join((self.name, *(told or [self.said])))


def window(word: str) -> str:
    """'session' and '5h' -> '5-hour', '3d' -> '3-day'. Claude Code's session is a window of five hours."""
    if word in WORDS or not (found := re.fullmatch(r"(\d+)([dhm])", word)):
        return WORDS.get(word, word)
    return f"{found[1]}-{ {'d': 'day', 'h': 'hour', 'm': 'minute'}[found[2]]}"


def rank(line: Line) -> tuple[bool, int, str]:
    return bool(line.model), ORDER.index(line.window) if line.window in ORDER else len(ORDER), line.word


def _split(label: str) -> tuple[str, str, str]:
    """A label without its CLI: what stands before its window (an account, or a model), the window, what stands after."""
    found = _LABEL.match(label)
    return (found["before"] or "", window(found["window"]), found["after"] or "") if found else ("", label, "")


def rows(limits: Iterable[usage.Limit], agy_bar: dict | None = None, agy_first: bool = False, on: Collection[str] = ()) -> list[Row]:
    """The CLIs in the bar's order. on: those turned on, which stand there without a reading too."""
    claude: dict[str, list[Line]] = {}
    codex: list[Line] = []
    for limit in limits:
        cli, label = usage.split_label(limit.label)
        before, words, after = _split(label)
        if cli == "codex":
            codex.append(Line(words, limit.percent, limit.resets, before))
        elif after == "" or limit.percent >= SHOWN_FROM:  # Claude's: a word before it is the account
            claude.setdefault(before, []).append(Line(words, limit.percent, limit.resets, after))
    out = [Row("claude", f"{NAMES['claude']} {who}".strip(), tuple(sorted(lines, key=rank))) for who, lines in claude.items()
           if not who or max(line.percent for line in lines) >= SHOWN_FROM]
    if "claude" in on and "" not in claude:
        out.insert(0, Row("claude", NAMES["claude"], said=UNREAD))
    if codex or "codex" in on:
        out.append(Row("codex", NAMES["codex"], tuple(sorted(codex, key=rank)), "" if codex else UNREAD))
    if agy_bar:
        lines, said = [], ""
        for item in VM.agy_bar_items(agy_bar):
            if isinstance(item, usage.Limit):
                before, words, _ = _split(item.label.removeprefix(agy.NAME).strip())
                lines.append(Line(words, item.percent, item.resets, before))
            else:  # 'Antigravity quota read 14:59': too old to say anything of now
                said = str(item[0]).removeprefix(f"{agy.NAME} ").removeprefix("quota ").replace("not read", UNREAD)
        out.insert(0 if agy_first else len(out), Row("agy", NAMES["agy"], tuple(sorted(lines, key=rank)), "" if lines else said or UNREAD))
    return out
