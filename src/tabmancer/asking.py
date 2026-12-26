"""A session's question, answered from tabmancer: AskUserQuestion's options and a plan's OK, without going to its tab.

As Claude Code puts such a question on the screen it runs the PermissionRequest hooks, and it goes on showing the
question while they run: whichever answers first counts, the tab or a hook (seen on 2.1.358; a PreToolUse hook would
hold the question back). So the settings tabmancer hands the sessions it opens (settings_file; your own are not
touched) run this file as such a hook, for these two tools alone: never for a permission.

The hook keeps the whole question in <tabmancer's folder>/asking/<token>.json and waits for <token>.answer beside it.
The token is that one question's: an answer cannot reach another. Nothing is typed anywhere. It ends, saying nothing,
once the session no longer waits on that question (answered or turned down in its tab, or closed), which leaves the
question to the tab as if no hook had been. The pid file alone does not always say so: with a second prompt behind the
one answered it stays as it was (seen on 2.1.358), so the hook reads the session's transcript too (_Calls). It offers the question only once the session's own pid file says that it
waits for you, which is what tells that the question is on the screen: should a later Claude Code hold the question
back while a hook runs, the hook lets go after SHOWN_WITHIN.

An answer is your word, and only the window writes one. The same settings keep Edit and Write out of the folder
(denied), so that no teammate answers for you by the way. That is no wall: whatever can run a shell command as you can
still write there. So the window remembers what it sent, and an answer it did not send reads "elsewhere" in state().

For the window: waiting(), answer(), approve(), send_back(), state(), why_not().

Run as `python -I asking.py <folder>`, from a copy in tabmancer's folder: a hook whose file is away for a moment (an
upgrade) would end with 2, which turns the question down. So nothing of tabmancer is imported at the top."""

from __future__ import annotations

import contextlib
import json
import os
import re
import sys
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .sessions import Session

FOLDER = "asking"
SETTINGS = "ask-settings.json"
TOOLS = "AskUserQuestion|ExitPlanMode"
SHOWN_WITHIN = 5.0  # seconds from the hook's start to the session saying that it waits
SLACK = 2.0  # seconds its pid file may have said so before the hook ran
LOOK = 0.25  # seconds between two looks for an answer
BEAT = 2.0  # the question's file is touched this often while its hook waits
ALIVE = 10.0  # untouched for longer than this, there is no hook any more
LONGEST = 86_400  # seconds a hook may wait: the question stays in the tab after that
TAKEN_WITHIN = 5.0  # an answer the session has not taken by then did not work
KEEP = 86_400.0  # what a hook that was killed left goes after this
MOST = 20_000  # characters of one answer
TAIL = 2_000_000  # bytes of a transcript's end looked at first: a call is written close to its prompt
TOKEN = re.compile(r"[0-9a-f]{32}")


# --- what is asked ---------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Option:
    label: str
    description: str = ""
    preview: str = ""  # a picture in text of what it would look like, where Claude gave one


@dataclass(frozen=True)
class Question:
    text: str
    header: str = ""  # a word or two
    options: tuple[Option, ...] = ()
    multi: bool = False  # several may be picked


@dataclass(frozen=True)
class Asking:
    """One question on a session's screen that can be answered here: `questions`, or else a `plan` to OK."""

    token: str
    session_id: str
    at: float  # epoch seconds
    questions: tuple[Question, ...] = ()
    plan: str = ""  # the whole of it (Markdown)
    plan_file: str = ""
    stamp: float = field(default=0, compare=False)  # since when its session waits, as its pid file says it
    transcript: str = field(default="", compare=False)  # its session's

    @property
    def tool(self) -> str:
        return "ExitPlanMode" if self.plan else "AskUserQuestion"


def _questions(given: object) -> tuple[Question, ...]:
    """AskUserQuestion's; () where one does not read, or two have the same words (an answer goes by them)."""
    out = []
    asked = given.get("questions") if isinstance(given, dict) else None
    for one in asked if isinstance(asked, list) else []:
        if not isinstance(one, dict) or not str(one.get("question") or "").strip():
            return ()
        options = one.get("options")
        out.append(Question(str(one["question"]), str(one.get("header") or ""), tuple(
            Option(str(o["label"]), str(o.get("description") or ""), str(o.get("preview") or ""))
            for o in (options if isinstance(options, list) else []) if isinstance(o, dict) and o.get("label")),
            one.get("multiSelect") is True))
    return tuple(out) if len({q.text for q in out}) == len(out) else ()


def _read(data: object) -> Asking | None:
    if not isinstance(data, dict) or not TOKEN.fullmatch(str(data.get("token") or "")):
        return None
    given = data.get("input") if isinstance(data.get("input"), dict) else {}
    plan = str(given.get("plan") or "") if data.get("tool") == "ExitPlanMode" else ""
    questions = _questions(given) if data.get("tool") == "AskUserQuestion" else ()
    if not plan and not questions:
        return None
    try:
        return Asking(data["token"], str(data["session"]), float(data["at"]), questions, plan,
                      str(given.get("planFilePath") or ""), float(data["stamp"]), str(data.get("transcript") or ""))
    except (KeyError, TypeError, ValueError):
        return None


def wrong(asking: Asking, answers: dict[str, str | list[str]]) -> str:
    """Why these answers do not do, in plain words; "" when every question has its one. By the question's text: one
    option's label or your own words, and for a `multi` question a list of them."""
    for q in asking.questions:
        said = answers.get(q.text)
        parts = said if isinstance(said, list) else [said]
        if not parts or not all(isinstance(p, str) and p.strip() for p in parts):
            return f"Not answered yet: {q.header or q.text}"
        if len(parts) > 1 and not q.multi:
            return f"One answer only: {q.header or q.text}"
        if sum(map(len, parts)) > MOST:
            return f"Too long: {q.header or q.text}"
    return "" if set(answers) == {q.text for q in asking.questions} else "These answers are for another question."


# --- for the window ----------------------------------------------------------------------------------------

_sent: set[str] = set()  # the tokens answered by this process


def _folder() -> Path:
    from tabmancer.config import config_dir

    return config_dir() / FOLDER


def waiting() -> dict[str, Asking]:
    """session id -> the question it waits on that can be answered here now: its hook is there and unanswered. Cheap
    enough for each reading of the sessions."""
    out: dict[str, Asking] = {}
    now = time.time()
    try:
        files = list(_folder().glob("*.json"))
    except OSError:
        return out
    for path in files:
        try:
            if abs(now - path.stat().st_mtime) > ALIVE or path.with_suffix(".answer").exists():
                continue
            asking = _read(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            continue
        if asking is not None and (asking.session_id not in out or asking.at > out[asking.session_id].at):
            out[asking.session_id] = asking
    return out


def answer(asking: Asking, answers: dict[str, str | list[str]]) -> str:
    """Answer its questions, all of them or none. "" when it is on its way, else why not."""
    if not asking.questions:
        return "This is a plan: approve it or send it back."
    return wrong(asking, answers) or _send(asking, {"answers": answers})


def approve(asking: Asking) -> str:
    """OK a plan: the session goes on in the mode it had before planning."""
    return _send(asking, {"plan": "ok"}) if asking.plan else "This is a question, not a plan."


def send_back(asking: Asking, words: str) -> str:
    """Turn a plan down, with what to change."""
    if not asking.plan:
        return "This is a question, not a plan."
    return _send(asking, {"plan": "back", "words": words.strip()[:MOST]}) if words.strip() else "Say what to change."


def _send(asking: Asking, data: dict) -> str:
    here = _folder() / f"{asking.token}.json"
    written = here.with_name(f"{asking.token}.{os.getpid()}.tmp")
    if state(asking) != "waiting":
        return GONE
    try:
        written.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        os.rename(written, here.with_suffix(".answer"))  # on Windows it fails where one is there: the first counts
        _sent.add(asking.token)
    except OSError:
        with contextlib.suppress(OSError):
            written.unlink()
        return "The answer could not be written. Please answer in its tab."
    return ""


GONE = "This question is not waiting any more."


def state(asking: Asking) -> str:
    """"waiting": can be answered here. "sent": answered here, on its way. "taken": the session has the answer.
    "failed": it was sent and the session still waits; answer in its tab. "gone": answered or turned down in the
    tab, or the session has closed. "elsewhere": it was answered through here, but not by this window."""
    here = _folder() / f"{asking.token}.json"
    now = time.time()
    try:
        sent = here.with_suffix(".sent").stat().st_mtime
    except OSError:
        sent = None
    if sent is not None:
        if asking.token not in _sent:
            return "elsewhere"
        if _still_waits(asking):
            return "failed" if now - sent > TAKEN_WITHIN else "sent"
        return "taken"
    try:
        fresh = abs(now - here.stat().st_mtime) <= ALIVE
    except OSError:
        return "gone"
    if not fresh or not here.with_suffix(".answer").exists():
        return "waiting" if fresh else "gone"
    return "sent" if asking.token in _sent else "elsewhere"


def _still_waits(asking: Asking) -> bool:
    from tabmancer.sessions import _registry_sessions

    return any(i.get("sessionId") == asking.session_id and i.get("status") == "waiting"
               and i.get("statusUpdatedAt") == asking.stamp for i in _registry_sessions()) \
        and not _Calls(asking.transcript, asking.tool, asking.stamp / 1000).settled()  # it may wait on the next one


def why_not(session: Session) -> str:
    """One short line for a session that asks and is not in waiting(): why it is answered in its tab."""
    if session.cli != "claude":
        return "Answer in its tab: only Claude Code takes an answer from here."
    from tabmancer import askhook
    from tabmancer.config import config_dir
    from tabmancer.sessions import _registry_sessions

    since = next((i.get("statusUpdatedAt") for i in _registry_sessions() if i.get("sessionId") == session.session_id), None)
    if isinstance(since, int | float) and askhook.noted(config_dir() / askhook.FOLDER, session.session_id, since / 1000):
        return "Answer in its tab: this one cannot be answered from here."
    return "Answer in its tab: tabmancer can answer only in sessions it opened itself."


# --- the settings of the sessions tabmancer opens -------------------------------------------------------------

def hooks(folder: Path) -> dict:
    """The "hooks" of a settings file whose sessions can be answered from tabmancer. folder: tabmancer's own."""
    from tabmancer.teambus import console_python

    script = folder / "hooks" / "asking.py"
    own = Path(__file__).read_bytes()
    try:
        there = script.read_bytes()
    except OSError:
        there = b""
    if there != own:
        script.parent.mkdir(parents=True, exist_ok=True)
        written = script.with_name(f"{script.name}.{os.getpid()}.tmp")
        written.write_bytes(own)
        os.replace(written, script)
    return {"PermissionRequest": [{"matcher": TOOLS, "hooks": [{
        "type": "command", "command": console_python(), "args": ["-I", str(script), str(folder / FOLDER)],
        "timeout": LONGEST + 60}]}]}


def permissions(folder: Path) -> dict:
    """The "permissions" beside those hooks: added to your own rules, none of which it changes (seen on 2.1.358)."""
    there = folder.as_posix()
    there = f"/{there[0].lower()}{there[2:]}" if there[1:2] == ":" else there  # C:/x as Claude Code writes it: /c/x
    return {"deny": [f"Edit(/{there}/{name}/**)" for name in (FOLDER, "hooks")]}  # Edit: Write too


def settings_file() -> Path:
    """For a session of your own that tabmancer opens (a team's member has teams.settings_file)."""
    from tabmancer import askhook
    from tabmancer.config import config_dir, read_json, write_json

    settings = {"hooks": {**askhook.hooks(config_dir() / askhook.FOLDER), **hooks(config_dir())},
                "permissions": permissions(config_dir())}
    if read_json(SETTINGS) != settings:
        write_json(SETTINGS, settings)
    return config_dir() / SETTINGS


# --- the hook ---------------------------------------------------------------------------------------------------

class _PidFile:
    """What Claude Code's own pid file says of a session."""

    def __init__(self, session_id: str) -> None:
        self.session_id = session_id
        self.path: Path | None = None  # once found: a question may wait for hours

    def read(self) -> dict | None:
        """Now; None where there is none, or it is being written."""
        home = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
        for path in filter(None, (self.path, *(() if self.path else (home / "sessions").glob("*.json")))):
            try:
                info = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if isinstance(info, dict) and info.get("sessionId") == self.session_id:
                self.path = path
                return info
        self.path = None  # looked for anew
        return None


class _Calls:
    """Whether the tool call a prompt stands for has been answered, as its session's transcript says it.

    Three records tell (seen on 2.1.358): the call ("tool_use"), "call-started" as an allowed one begins, and its
    result, which a refused one has too. The call itself may be written only after the answer, so not finding it says
    nothing; a "call-started" names the call's input itself. Two calls alike come one after the other, each with its own
    prompt: the one that is answered after `since`, when this prompt came up, is this one's."""

    def __init__(self, path: str, tool: str, since: float, given: dict | None = None) -> None:
        """given: the call's input; None for a tool that has one prompt at a time, whatever it asks."""
        self.path, self.tool, self.since, self.given = path, tool, since, given
        self.read_to: int | None = None
        self.rest = b""  # a line not written to its end yet
        self.calls: set[str] = set()  # those like it
        self.earlier: set[str] = set()  # answered before this prompt came up
        self.answered = False

    def settled(self) -> bool:
        if self.answered or not self.path:
            return self.answered
        with contextlib.suppress(OSError):
            size = os.stat(self.path).st_size
            if size == self.read_to:
                return False
            with open(self.path, "rb") as file:
                first = self.read_to is None
                file.seek(max(0, size - TAIL) if first else self.read_to)
                if first and file.tell():
                    file.readline()  # the rest of a line
                found = file.read()
                self.read_to = file.tell()
            *lines, self.rest = (self.rest + found).split(b"\n")
            for line in lines:
                if b'"tool_' in line or b'"call-started"' in line:
                    with contextlib.suppress(ValueError, KeyError, TypeError, AttributeError):
                        self._take(json.loads(line))
        return self.answered

    def _take(self, record: dict) -> None:
        kind = record.get("type")
        if kind == "call-started":
            if self._alike(record["name"], record["input"]):
                self._answered(record["toolUseId"], record["timestamp"])
        elif kind in ("assistant", "user") and not record.get("isSidechain"):
            for block in record["message"]["content"]:
                if block.get("type") == "tool_use" and self._alike(block["name"], block["input"]):
                    self.calls.add(block["id"])
                elif block.get("type") == "tool_result" and block["tool_use_id"] in self.calls:
                    self._answered(block["tool_use_id"], record["timestamp"])

    def _alike(self, tool: str, given: object) -> bool:
        return tool == self.tool and (self.given is None or given == self.given)

    def _answered(self, call: str, at: str) -> None:
        if call in self.earlier:
            return
        if datetime.fromisoformat(at.replace("Z", "+00:00")).timestamp() >= self.since:
            self.answered = True
        else:
            self.earlier.add(call)


def _decision(asking: Asking, said: object, given: dict) -> dict | None:
    """What Claude Code is told, for an answer file; None where it does not fit this question."""
    if not isinstance(said, dict):
        return None
    if asking.questions:
        answers = said.get("answers")
        if not isinstance(answers, dict) or wrong(asking, answers):
            return None
        return {"behavior": "allow", "updatedInput": {**given, "answers": answers}}
    if said.get("plan") == "ok":
        return {"behavior": "allow", "updatedInput": given}
    words = str(said.get("words") or "")
    return {"behavior": "deny", "message": words} if said.get("plan") == "back" and words else None


def hold(folder: Path, event: dict) -> dict | None:
    """Offer this question and wait. What to tell Claude Code; None: nothing, the tab has it."""
    given = event.get("tool_input") if isinstance(event.get("tool_input"), dict) else {}
    session_id, began = str(event.get("session_id") or ""), time.time()
    kept = {"token": uuid.uuid4().hex, "session": session_id, "at": began, "tool": event.get("tool_name"), "input": given,
            "stamp": 0, "transcript": str(event.get("transcript_path") or "")}
    asking = _read(kept)
    if asking is None:
        return None
    pid_file = _PidFile(session_id)
    while True:  # until the session says that the question is on its screen
        info = pid_file.read() or {}
        stamp = info.get("statusUpdatedAt")
        if info.get("status") == "waiting" and isinstance(stamp, int | float) and stamp / 1000 >= began - SLACK:
            break
        if time.time() - began > SHOWN_WITHIN:
            return None
        time.sleep(0.1)
    calls = _Calls(asking.transcript, asking.tool, stamp / 1000)

    def over(info: dict | None) -> bool:
        """The tab has its answer."""
        return bool(info) and (info.get("status"), info.get("statusUpdatedAt")) != ("waiting", stamp) or calls.settled()

    folder.mkdir(parents=True, exist_ok=True)
    _tidy(folder)
    here = folder / f"{asking.token}.json"
    try:
        written = here.with_suffix(".tmp")
        written.write_text(json.dumps(kept | {"stamp": stamp}, ensure_ascii=False), encoding="utf-8")
        os.replace(written, here)
        beat = looked = time.time()
        missed = 0
        while time.time() - began < LONGEST:
            said = None
            with contextlib.suppress(OSError, ValueError):
                said = json.loads(here.with_suffix(".answer").read_text(encoding="utf-8"))
            if said is not None:
                decision = _decision(asking, said, given)
                if decision is not None:
                    if over(pid_file.read()):
                        return None  # the tab was first: this one is not to read as taken
                    here.with_suffix(".sent").touch()
                    return decision
                here.with_suffix(".answer").unlink()
            now = time.time()
            if now - looked >= 2 * LOOK:
                looked = now
                info = pid_file.read()
                missed = missed + 1 if info is None else 0  # once: it may be written over just now
                if missed > 1 or over(info):
                    return None
            if now - beat >= BEAT:
                beat = now
                os.utime(here)
            time.sleep(LOOK)
        return None
    finally:
        for suffix in (".json", ".answer", ".tmp"):
            with contextlib.suppress(OSError):
                here.with_suffix(suffix).unlink()


def _tidy(folder: Path) -> None:
    for old in folder.iterdir():
        with contextlib.suppress(OSError):
            if TOKEN.match(old.name) and time.time() - old.stat().st_mtime > KEEP:
                old.unlink()


if __name__ == "__main__":
    with contextlib.suppress(Exception):
        decided = hold(Path(sys.argv[1]), json.loads(sys.stdin.buffer.read().decode("utf-8")))
        if decided is not None:
            sys.stdout.buffer.write(json.dumps({"hookSpecificOutput": {
                "hookEventName": "PermissionRequest", "decision": decided}}).encode("ascii"))
