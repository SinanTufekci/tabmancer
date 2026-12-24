"""What is new in a version, in a few plain lines, kept in the package (whatsnew.md): shown before an update from the
new version's own files, and once after it, both without asking anyone on the network.

The file: "## 0.3.6", then one to five lines that start with "- ", newest version first. Plain words, no markup."""

from __future__ import annotations

import re
from pathlib import Path

from . import __version__
from .config import merge_json, read_json

FILE = "whatsnew.md"
MOST = 5
SEEN = "seen_version"  # in config.json: the version whose window was open last
HEAD = re.compile(r"##\s+v?(\d+(?:\.\d+)+)\s*")


def lines(version: str = __version__, package: Path | None = None) -> tuple[str, ...]:
    """That version's lines, from this package or another copy of it (package: its folder); () for none."""
    try:
        text = ((package or Path(__file__).parent) / FILE).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ()
    out: list[str] = []
    here = False
    for line in text.splitlines():
        if line.startswith("#"):
            found = HEAD.fullmatch(line)
            here = bool(found) and found.group(1) == version
        elif here and line.startswith("- "):
            out.append(line[2:].strip())
        elif here and out and line.startswith("  ") and line.strip():  # a line that goes on
            out[-1] += " " + line.strip()
    return tuple(out[:MOST])


def first_start() -> tuple[str, tuple[str, ...]] | None:
    """(this version, its lines) the first time its window opens after another version's; None at every later start,
    and for someone new to tabmancer. Ask it once, as the window opens, before the daily look at PyPI."""
    from . import updates

    saved = read_json("config.json")
    seen = saved.get(SEEN) if isinstance(saved, dict) else None
    if seen == __version__:
        return None
    if not merge_json("config.json", **{SEEN: __version__}):
        return None  # not kept: it would be told at every start
    # Versions up to 0.3.5 did not keep theirs, but an earlier window had asked PyPI by then.
    before = bool(seen) or bool(read_json(updates.STATE))
    told = lines()
    return (__version__, told) if before and told else None
