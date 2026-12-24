"""The words of a question a session tabmancer opened puts to you, noted as it asks.

Claude Code's pid file says at once that a session waits for your answer, but not what it asks: the question
reaches its transcript only together with the answer (seen on 2.1.358). So the settings tabmancer hands a team's
members (teams.settings_file, given with --settings: your own settings are not touched) carry a PreToolUse hook on
AskUserQuestion and ExitPlanMode alone. It runs this file, which keeps each question's few words (its header, else
its text cut short) in <tabmancer's folder>/asked/<session>.json. The hook is async and prints nothing: it neither
holds up the question nor has a say in it, and whatever goes wrong here goes unsaid.

Run as `python -I askhook.py <folder>`: isolated, as it starts in the session's project folder, whose files must
not be imported in the place of Python's own. Isolated, Python leaves out your own site folder too, where `pip
install --user` puts tabmancer: the folder this file's package is in is added, last.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import sys
import time
from pathlib import Path

FOLDER = "asked"
TOOLS = "AskUserQuestion|ExitPlanMode"
KEEP = 2 * 86400.0  # seconds: older notes go as a new one is written
SLACK = 10.0  # seconds a note may be older than its session's wait: the hook runs just before the question shows
SESSION_ID = re.compile(r"[0-9A-Za-z][0-9A-Za-z-]{7,63}")


def hooks(folder: Path) -> dict:
    """The "hooks" of a settings file whose sessions note their questions under this folder."""
    from tabmancer.teambus import console_python

    return {"PreToolUse": [{"matcher": TOOLS, "hooks": [{
        "type": "command", "command": console_python(), "args": ["-I", str(Path(__file__).resolve()), str(folder)],
        "async": True}]}]}


def note(folder: Path, event: dict) -> None:
    """Keep what this tool call asks."""
    from tabmancer.sessions import question_words, questions_asked

    session_id = str(event.get("session_id") or "")
    words = question_words(questions_asked(str(event.get("tool_name") or ""), event.get("tool_input")))
    if not words or not SESSION_ID.fullmatch(session_id):
        return
    folder.mkdir(parents=True, exist_ok=True)
    now = time.time()
    for old in folder.iterdir():
        with contextlib.suppress(OSError):
            if now - old.stat().st_mtime > KEEP:
                old.unlink()
    path = folder / f"{session_id}.json"
    written = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    written.write_text(json.dumps({"at": now, "asked": words}, ensure_ascii=False), encoding="utf-8")
    os.replace(written, path)


def noted(folder: Path, session_id: str, since: float) -> str:
    """The words noted for the question this session has waited on since then (epoch seconds); "" for none, or
    only an earlier one's."""
    if not SESSION_ID.fullmatch(session_id):
        return ""
    try:
        said = json.loads((folder / f"{session_id}.json").read_text(encoding="utf-8"))
        return str(said["asked"]) if float(said["at"]) >= since - SLACK else ""
    except (OSError, ValueError, KeyError, TypeError):
        return ""


if __name__ == "__main__":
    with contextlib.suppress(Exception):
        sys.path.append(str(Path(__file__).resolve().parents[1]))
        note(Path(sys.argv[1]), json.loads(sys.stdin.buffer.read().decode("utf-8")))
