"""A version's notes from CHANGELOG.md, for its release page on GitHub.

There a line's end is a break, unlike in a file, so a paragraph or a point wrapped at 100 columns came out ragged:
each is made one line. usage: python scripts/release_notes.py 0.4.0 > notes.md"""

from __future__ import annotations

import re
import sys
from pathlib import Path

NEW = re.compile(r"\s*(?:[-*] |\d+\. |#|\||>|```)")  # a line that begins something of its own


def notes(changelog: str, version: str) -> str:
    """What stands under '## version', unwrapped; "" when it is not there."""
    out: list[str] = []
    on = code = False
    for line in changelog.splitlines():
        if line.startswith("## "):
            on = line == f"## {version}"
            continue
        if not on:
            continue
        fence = line.lstrip().startswith("```")
        if code or fence or not line.strip() or NEW.match(line) or not out or not out[-1].strip() or out[-1].lstrip().startswith(("#", "```")):
            out.append(line)
        else:
            out[-1] += " " + line.strip()
        code ^= fence
    return "\n".join(out).strip()


if __name__ == "__main__":
    text = notes((Path(__file__).parents[1] / "CHANGELOG.md").read_text(encoding="utf-8"), sys.argv[1])
    if not text:
        sys.exit(f"CHANGELOG.md has nothing under '## {sys.argv[1]}'")
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    print(text)
