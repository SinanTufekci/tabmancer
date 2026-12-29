"""The colours you gave your teams (tints.json): by a team's name and when it was made, so that another team of that name
starts without one. A team you gave none has the one Space hands it (desktop/graphspace.py)."""

from __future__ import annotations

from .config import Busy, kept_json, locked, tries_here, write_json

FILE = "tints.json"
# What there is to choose from. None reads as a state's or as what is chosen, and a team's name in any of them is
# readable on the window's ground. A team you give none gets the first one that is free.
COLOURS = {"Teal": "#4db6a8", "Violet": "#a08ce0", "Olive": "#9cc05a", "Pink": "#d48fc0", "Sand": "#c9b38a", "Steel": "#8fa8c8",
           "Lemon": "#e9dc5c", "Mint": "#86ecc6", "Lilac": "#d9cdf7", "Orchid": "#cb6fcd", "Moss": "#869c6a", "Blush": "#f3bfc6"}
_known = frozenset(COLOURS.values())


class Tints:
    """The chosen ones, as they are in the file. Each change is made in the file as it is then: another window's, or a
    team deleted elsewhere meanwhile, is not written over."""

    def __init__(self) -> None:
        self.kept: dict[str, tuple[str, str]] = {}  # a team's name: its colour, when it was made
        self.asked: set[tuple[str, str]] = set()  # the teams of another date the file was read again for

    def load(self) -> None:
        saved = kept_json(FILE, aside=True)
        if saved is not None:
            self.kept = _read(saved)

    def of(self, team: str, made: str) -> str:
        """The colour you gave it; "" for none."""
        tint, when = self.kept.get(team, ("", ""))
        if tint and when != made and (team, made) not in self.asked:  # its next generation, made elsewhere (follow), or another
            self.asked.add((team, made))
            self.load()
            tint, when = self.kept.get(team, ("", ""))
        return tint if when == made else ""

    def choose(self, team: str, made: str, tint: str, keep: bool = True) -> bool:
        """tint: "" lets tabmancer choose again. keep: and that is written down (not in the demo). False: it was not."""
        if tint in _known:
            self.kept[team] = tint, made
        else:
            self.kept.pop(team, None)
        return not keep or _change(team, {"tint": tint, "made": made} if tint in _known else None)


def _read(saved: dict) -> dict[str, tuple[str, str]]:
    rows = saved.get("teams")
    return {str(name): (row["tint"], str(row.get("made") or "")) for name, row in (rows.items() if isinstance(rows, dict) else ())
            if isinstance(row, dict) and isinstance(row.get("tint"), str) and row["tint"] in _known}


def _change(team: str, row: dict | None) -> bool:
    try:
        with locked(FILE, tries_here()):  # another tabmancer may be giving another team its colour
            return _changed(team, row)
    except Busy:
        return False


def _changed(team: str, row: dict | None) -> bool:
    saved = kept_json(FILE, aside=True)
    if saved is None:
        return False
    rows = saved.get("teams")
    rows = rows if isinstance(rows, dict) else {}
    if row is None and team not in rows:
        return True
    if row is None:
        del rows[team]
    else:
        rows[team] = row
    try:
        write_json(FILE, {**saved, "teams": rows}, indent=2)
    except OSError:
        return False
    return True


def forget(team: str) -> None:
    """The team was deleted."""
    CHOSEN.kept.pop(team, None)
    _change(team, None)


def follow(team: str, before: str, made: str) -> None:
    """The team was handed over to its next generation, made now: the same team to you, in the same colour."""
    tint, when = _read(kept_json(FILE, aside=True) or {}).get(team, ("", ""))
    if tint and when == before:
        CHOSEN.kept[team] = tint, made
        _change(team, {"tint": tint, "made": made})


CHOSEN = Tints()  # this process's
