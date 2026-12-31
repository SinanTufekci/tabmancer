"""Find Claude Code sessions on disk and work out where each one left off.

Transcripts are JSONL files under ~/.claude/projects/<project>/<session-id>.jsonl.
Their format is internal to Claude Code, so everything here is defensive: an unknown
record shape degrades a field to empty, it never raises.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from collections import Counter
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime, timedelta
from enum import Enum
from pathlib import Path, PurePath, PureWindowsPath
from typing import BinaryIO
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from . import __version__, asks
from .config import config_dir, read_json, write_json
from .teambus import _alive, _windows_process_start  # noqa: F401  (one definition: teambus is stdlib-only)

CACHE_FILE = "index.json"
# told (read, of, the session in the file just read: None before the first, and for a file with none) as files are read
Progress = Callable[[int, int, "Session | None"], None]
CACHE_FORMAT = 22  # bump when Session or the parser changes shape (22: what you answered, for the inbox; 21: what it asks of you, for the inbox; 20: your last prompt's picture, length and time; 19: its last commit; 18: Codex's calls out of its scripts, and by when one is back; 17: since when a Codex one waits; 16: a call still running; 15: longer words for what it does; 14: a question asked; 13: words typed mid-turn; 12: multi-account profile/dir; 11: context size)
HEAD_BYTES = 512 * 1024
TAIL_BYTES = 2 * 1024 * 1024
MAX_HEAD_BYTES = 8 * 1024 * 1024
MAX_TAIL_BYTES = 32 * 1024 * 1024
EDIT_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
LOCAL_PREFIXES = ("<command-name>", "<command-message>", "<local-command", "<bash-input>",
                  "<bash-stdout>", "<bash-stderr>")
# "resets 4pm (Europe/Istanbul)", "resets 4:10pm (...)", "resets Oct 6, 6am (...)", and in the next year "resets Jan 1, 2027, 10pm (...)"
RESETS = re.compile(r"resets\s+(?:(?P<month>[A-Za-z]{3})[a-z]*\s+(?P<day>\d{1,2}),?\s+(?:(?P<year>\d{4}),?\s+)?)?(?P<hour>\d{1,2})"
                    r"(?::(?P<minute>\d{2}))?\s*(?P<half>[ap]m)(?:\s*\((?P<zone>[^)]+)\))?", re.IGNORECASE)
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
# A command a session runs in the background to keep its cache warm while it waits (teams.py's roles
# ask for `sleep 3300`): "sleep 3300", "sleep 55m", "Start-Sleep -Seconds 3300", and with an echo after
# it ("sleep 3300; echo done", 53 of them in a fortnight). Its seconds, by group.
KEEP_WARM = re.compile(r"^\s*(?:sleep\s+(?P<n>\d+(?:\.\d+)?)(?P<unit>[smh]?)"
                       r"|start-sleep\s+(?:-s(?:econds)?\s+)?(?P<ps>\d+))"
                       r"(?:\s*(?:;|&&)\s*(?:echo|write-output|write-host)\b[^;&|<>`$\r\n]*)?\s*;?\s*$", re.IGNORECASE)
BUS_LISTEN = re.compile(r"^\s*(?:\S*tabmancer(?:\.exe)?|python(?:\d+(?:\.\d+)?)?(?:\.exe)?\s+-m\s+tabmancer)\s+"
                        r"team\s+listen\b(?:.*?--timeout\s+(?P<t>\d+(?:\.\d+)?))?", re.IGNORECASE)
UNITS = {"": 1, "s": 1, "m": 60, "h": 3600}
# Claude Code tells a session a background command has ended with a <task-notification> naming the
# tool call that started it (as a user record, or a queued_command attachment when it was mid-turn).
TASK_DONE = re.compile(r"<task-notification>.*?<tool-use-id>([^<\s]+)</tool-use-id>", re.DOTALL)
# ...or only the commands' own ids: a resumed session is told those still running when the one before
# ended are stopped ("__orphan_summary__:shell" marks the notice, not a command).
TASK_NAMED = re.compile(r"<task-id>(?!__)([^<\s]+)</task-id>")
SLEEP_GRACE = 120  # seconds past its end a keep-warm sleep still counts, before it is taken for gone
# The id Claude Code gives a command it runs in the background, in the call's result, and its word when
# the session stops one itself (TaskStop; KillShell before it), which no <task-notification> follows.
TASK_ID = re.compile(r"Command running in background with ID: (\w+)")
TASK_STOPPED = re.compile(r"Successfully (?:stopped task|killed shell): (\w+)")
BACKGROUND_BACK = timedelta(hours=2)  # how far back a first read looks for what still runs in the background
# Lines worth parsing there: a call that runs in the background, its id, its end, or its refusal.
BACKGROUND_MARKS = (b'"run_in_background":true', b"Command running in background", b"<task-notification>",
                    b"Successfully stopped task", b"Successfully killed shell", b'"is_error":true')
# Claude Code's notice when another model answers in the one asked for (2.1.325, seen once in 340
# transcripts): "Opus 5.5's safeguards flagged this session. ... Opus 4.8 is answering instead, or you
# can edit and retry with Opus 5.5." Looser words for the other ways it might say so.
NAMED = r"(?:Opus|Sonnet|Haiku|Fable) \d+(?:\.\d+)?"
ANSWERS_INSTEAD = re.compile(rf"(?P<to>{NAMED}) is answering instead|(?:falling|fell|fallen) back to (?P<to2>{NAMED})"
                             rf"|switch(?:ed|ing) to (?P<to3>{NAMED})", re.IGNORECASE)
MODEL_COMMAND = "<command-name>/model</command-name>"  # you picked the model: not a fall


def keep_warm_seconds(command: str) -> float | None:
    """How long a keep-warm sleep (or team bus listener) lasts, or None for anything else."""
    found = KEEP_WARM.match(command)
    if found is not None:
        if found["ps"]:
            return float(found["ps"])
        return float(found["n"]) * UNITS[found["unit"].lower()]
    listening = BUS_LISTEN.match(command)
    if listening is not None:
        return float(listening["t"]) if listening["t"] else 3300.0
    return None


class Status(str, Enum):
    RUNNING = "running"        # open in a terminal right now
    BACKGROUND = "background"  # running as a background session (claude --bg)
    DONE = "done"              # Claude had finished its reply; the session was idle
    STOPPED = "stopped"        # you pressed Esc in the middle of a reply
    CUT_OFF = "cut-off"        # closed while Claude was still working
    UNANSWERED = "unanswered"  # your last message never got a reply
    ERROR = "error"            # the last reply was an API error
    LIMIT = "limit"            # stopped at a usage limit; Session.resets says when it lifts
    DROPPED = "dropped"        # the connection to the API dropped
    UNKNOWN = "unknown"


class Exit(str, Enum):
    RUNNING = "running"
    CLEAN = "clean"    # process shut down normally: /exit, closed window, OS shutdown
    KILLED = "killed"  # process died without cleaning up: crash, power loss, task kill
    UNKNOWN = "unknown"  # a CLI that leaves no record of how its process ended


INTERRUPTED = (Status.CUT_OFF, Status.UNANSWERED, Status.ERROR, Status.LIMIT, Status.DROPPED)  # to continue


def folder_key(path: str) -> str:
    """A folder as a key: the same folder written two ways is one project."""
    return os.path.normcase(os.path.normpath(path)) if path else ""


@dataclass
class Session:
    session_id: str
    path: Path
    cwd: str = ""
    title: str = ""
    first_prompt: str = ""
    last_prompt: str = ""
    prompt_picture: bool = False  # that prompt came with a picture: only that, not which
    prompt_letters: int = 0  # how long it was before it was cut (0: not known)
    prompt_at: datetime | None = None  # when you gave it, where its record says so
    last_reply: str = ""
    closing: str = ""  # what that reply comes to in one sentence: the question it ends with, else its first (closing_words)
    # For the inbox (asks.Row): the notes it left you in its replies, and last, once its turn is over, what that asks
    for_you: list[list] = field(default_factory=list)
    # ...and what came of them, [key, at (epoch seconds), kind, words]: "dialog" (a question of its and your answer), "typed"
    # (your words; "replied": right after a turn that ended by asking you), "heard" (a message of the inbox's buttons, by its id), "settled" (that id and its numbers). The last ones
    answers: list[list] = field(default_factory=list)
    git_branch: str = ""
    entrypoint: str = ""
    started: datetime | None = None
    last_active: datetime = field(default_factory=datetime.now)
    status: Status = Status.UNKNOWN
    exit: Exit = Exit.CLEAN
    files: list[str] = field(default_factory=list)
    lines_added: int | None = None
    lines_removed: int | None = None
    cost_usd: float | None = None
    live_state: str = ""  # busy / idle / blocked ... while a process has it open
    size: int = 0  # transcript bytes; a change means new activity
    cli: str = "claude"  # which CLI it belongs to, see clis.CLIS
    context: int = 0  # tokens the last reply was sent with: how full the context window is
    context_size: int = 0  # the window the CLI itself says it has (Codex: model_context_window); 0: worked out from the model
    model: str = ""   # the model of the last reply
    effort: str = ""  # ...and its effort, which Claude Code writes on each reply (2.1.319); empty before that
    resets: datetime | None = None  # stopped at a usage limit (open or not): when the limit lifts
    signed_in_again: bool = False  # ...and /login in it since: another account, so it can go on now
    # From the transcript, for an open session (mark_live): Claude Code says "busy" while a command
    # the session started in the background runs, though its turn is over and it waits.
    turn_over: bool = False  # its last reply ended (or you stopped it): nothing is being worked on
    warm_until: datetime | None = None  # a keep-warm sleep runs in the background until then
    aside: list[str] = field(default_factory=list)  # other background commands still running
    # Another model answering in the one it ran on, which Claude Code did by itself (its safeguards
    # stopped a reply, say): "Opus 5.5 → Opus 4.8 (safeguards)". Gone once the first one answers again.
    fell_back: str = ""
    # The organisation (its uuid) the session last ran on: where its conversation went. Claude Code
    # notes it on each request (a credential_org attachment), and the one it started on first
    # (session-owner); "" in a transcript from before either. Going on with an account in another
    # organisation sends the conversation there.
    org: str = ""
    sensitive: list[str] = field(default_factory=list)  # what its tool calls read: "mail", "browser"... (SENSITIVE)
    # Its latest tool call in words, ACTION_MOST letters at most ("Edit auth.ts", "Run pytest", a command's own
    # sentence): who draws it cuts it to its room. "" once its turn is over.
    last_action: str = ""
    calling: bool = False  # a tool call of this turn has no result yet: a command that runs, a subagent at work
    ran: list[str] = field(default_factory=list)  # the last command that had a sentence beside it: [sentence, command]
    account: str = ""  # configured Claude account profile name (e.g. "Personal", "Work"), "" for default single-dir
    account_dir: str = ""  # CLAUDE_CONFIG_DIR folder this session came from when configured in claude_accounts
    asked: str = ""  # the question with no answer yet, in short (question_words), where its words are known; see asks
    waits_for: str = ""  # what an open Claude session says it waits for: INPUT_NEEDED, PERMISSION, ... (mark_live)
    # When an open one began to stand as it does (it needs your OK, asks, its turn is over), where its CLI says so: Claude
    # Code beside its state, Codex and Antigravity by the record that began it. None: not known (viewmodel.waited).
    since: datetime | None = None
    # By when the call a Codex session runs had to be back, had it not stopped to ask for your OK, which Codex notes
    # nowhere (codex._due). None: nothing of the kind runs, or it may take any time.
    due: datetime | None = None
    committed: datetime | None = None  # when it last made a commit (a git commit that did not fail, by when its call began; local time)
    settled: datetime | None = None  # when a Codex session's turn began, or a call of it was last over: older questions are answered

    @property
    def last_command(self) -> str:
        """The command its last_action is the sentence of ("pytest e2e -k offline" for "Try the maps without a
        network"). "" where last_action is no command's, says the command itself, or is over."""
        return self.ran[1] if len(self.ran) == 2 and self.last_action and self.ran[0] == self.last_action else ""

    @property
    def asks(self) -> str:
        """The question it has on its screen for you now, in short: "Auth method +2", "plan ready", NO_WORDS when it
        is not known which; "" for none. Claude Code says itself that it asks. Another CLI's is the one with no
        answer in its files, unless it was closed since, or opened again and is at its prompt."""
        if self.exit is not Exit.RUNNING:
            return ""
        if self.cli == "claude":
            if self.waits_for == PERMISSION:  # a plan is put to you as one; any other is no question
                return self.asked if self.asked == PLAN_READY else ""
            return (self.asked or NO_WORDS) if self.waits_for == INPUT_NEEDED else ""
        done = self.live_state.lower() in ("", "idle", "done", "shell", "aside", "resting", "teamwait")
        return "" if done else self.asked

    @property
    def project(self) -> str:
        return Path(self.cwd).name or self.cwd or "?"


# Tools whose results a conversation then holds, and what they read: called (a tool_use), never
# merely offered. A claude.ai connector not named here is "connector"; Claude Docs reads nothing of yours.
SENSITIVE = {"mcp__claude_ai_Gmail__": "mail", "mcp__claude_ai_Google_Drive__": "files",
             "mcp__claude_ai_Google_Calendar__": "calendar", "mcp__claude-in-chrome__": "browser"}
NOT_SENSITIVE = ("mcp__claude_ai_Claude_Docs__",)


def _path_leaf(path: str) -> str:
    """Basename handling both POSIX and Windows separators across platforms."""
    cleaned = path.replace("\\", "/").rstrip("/")
    return cleaned.rsplit("/", 1)[-1] if cleaned else ""


ACTION_MOST = 80  # letters kept of what a session does now
# What a command line starts with that says nothing of what it does: a folder gone to, a variable set, a comment.
SETTING_UP = re.compile(r"""\s*(?:\#[^\n]*(?:\n|$)
    |(?:cd|pushd|set-location|export|source|set)\s(?:"[^"]*"|'[^']*'|[^;&|\n"'])*(?:&&|;|\n|$)
    |\$?[A-Za-z_][\w:]*\s?=\s?(?:"[^"]*"|'[^']*'|\$\([^)]*\)|[^\s;&|"']*)(?:\s*(?:&&|;|\n)|\s|$))""",
                        re.IGNORECASE | re.VERBOSE)
# A git commit in a command, at the start of one of its parts, once what is only written in it (a text in quotes, a
# here-document) is taken out: a message that tells of one is none.
WRITTEN = re.compile(r"""<<-?[ \t]*(['"]?)(\w+)\1.*?^[ \t]*\2[ \t]*$|@'\n.*?^'@|@"\n.*?^"@|'[^']*'|"(?:\\.|[^"\\])*\"""", re.DOTALL | re.MULTILINE)
COMMITS = re.compile(r"(?:^|[;&|(\n])[ \t]*(?:\w+=\S*\s+)*git(?:\.exe)?(?:\s+-[cC]\s+\S+|\s+--?(?![cC]\s)\w[\w-]*(?:=\S+)?)*\s+commit(?![\w-])"
                     r"(?![^;&|\n]*\s--dry-run)")
COMMANDS_MOST = 20_000  # letters of a command looked through for a commit
COMMAND_MOST = 2000  # letters of a command looked at for that: a script written in one can be very long


def work_of(command: str) -> str:
    """A command from where its work begins, on one line."""
    rest = command[:COMMAND_MOST]
    while rest.strip() and (found := SETTING_UP.match(rest)):
        rest = rest[found.end():]
    return " ".join(rest.split()) or " ".join(command.split())  # nothing but setting up: that is what it does


def command_words(command: str, sentence: str = "") -> str:
    """A command being run, in words: the sentence its CLI wrote beside it, else 'Run ' and the command from where
    its work begins. "" for one that only waits (a keep-warm sleep, the team bus's listen)."""
    if keep_warm_seconds(" ".join(command.split())) is not None:
        return ""
    if sentence := " ".join(sentence.split()):
        return _shorten(sentence, ACTION_MOST)
    first = work_of(command)
    return _shorten(f"Run {first}", ACTION_MOST) if first else ""


def commits(command: str) -> bool:
    """Whether a command makes a commit."""
    return "commit" in command and COMMITS.search(WRITTEN.sub("x", command[:COMMANDS_MOST])) is not None


def command_beside(command: str, sentence: str) -> list[str]:
    """Session.ran of a command: [its sentence as last_action has it, the command]; [] where it has none, or only waits."""
    said = command_words(command, sentence) if sentence.strip() else ""
    return [said, _shorten(work_of(command), ACTION_MOST)] if said else []


CLOSING_MOST = 140  # letters kept of a reply's closing sentence
NEAR_END = 4  # sentences: a question further back than this was not what the reply ends with


def closing_words(reply: str) -> str:
    """A reply in one sentence: the last question among its last few sentences ("Shall I open a pull request?"),
    else its first sentence, with the next where that says little ("Done.", "What changed:"). Code, tables,
    headings and markdown's signs are left out; a list's lines only where they ask, or where there is nothing else."""
    said = [(part.listed, sentence) for part in asks.parts(reply) for sentence in part.sentences]
    asked = next((sentence for _, sentence in reversed(said[-NEAR_END:]) if sentence.rstrip(")]").endswith("?")), "")
    if asked:  # what it asks stands at its end: that is kept
        return asked if len(asked) <= CLOSING_MOST else "…" + asked[-(CLOSING_MOST - 1):].split(" ", 1)[-1]
    if not said:
        return ""
    at = next((k for k, (listed, _) in enumerate(said) if not listed), 0)
    first, after = said[at][1], said[at + 1][1] if at + 1 < len(said) else ""
    says_little = first.endswith(":") or (len(first) < 12 and first[-1] in ".!")
    return _shorten(f"{first} {after}" if says_little else first, CLOSING_MOST)


def _tool_action(name: str, inp: dict) -> str:
    """A tool call in words (e.g. 'Edit auth.ts', 'Run pytest', 'Msg -> api')."""
    if not name:
        return ""
    if name in EDIT_TOOLS:
        path = str(inp.get("file_path") or inp.get("notebook_path") or "")
        leaf = _path_leaf(path)
        return f"Edit {leaf}" if leaf else "Editing"
    if name == "Read":
        path = str(inp.get("file_path") or "")
        leaf = _path_leaf(path)
        return f"Read {leaf}" if leaf else "Reading"
    if name in ("Bash", "PowerShell"):  # Claude Code writes a sentence of its own beside many of them
        return command_words(str(inp.get("command") or ""), str(inp.get("description") or ""))
    if name in ("Grep", "Glob"):
        pat = str(inp.get("pattern") or "")
        return _shorten(f"Search {pat}", ACTION_MOST) if pat else "Searching"
    if name in ("WebFetch", "WebSearch"):
        q = str(inp.get("query") or inp.get("url") or "")
        return _shorten(f"Web {q}", ACTION_MOST) if q else "Browsing"
    if name == "SendMessage":
        to = str(inp.get("to") or "")
        short_to = to.rsplit("-", 1)[-1] if "-" in to else to
        return f"Msg → {short_to}" if short_to else "Messaging"
    if name.startswith("mcp__"):
        parts = [p for p in name.split("__") if p]
        return _shorten(parts[-1].replace("_", " "), 22) if parts else ""
    return _shorten(name, 20)


def sensitive_kind(tool: str) -> str:
    """What a tool call reads that is worth a word before its conversation goes elsewhere: "" if nothing."""
    for prefix, kind in SENSITIVE.items():
        if tool.startswith(prefix):
            return kind
    return "connector" if tool.startswith("mcp__claude_ai_") and not tool.startswith(NOT_SENSITIVE) else ""


# A call as Claude Code writes it (compact JSON): offered tools are listed as {"name":"mcp__…"} too,
# without the tool_use before it, and are no call.
CALL = re.compile(rb'"type":"tool_use","id":"[^"]{1,80}","name":"(mcp__[A-Za-z0-9_.-]+)"')
SCAN_BLOCK = 8 * 1024 * 1024
_SCANNED: dict[tuple[str, int, int], list[str]] = {}


def sensitive_calls(path: Path | None) -> list[str]:
    """What a session's tool calls read (SENSITIVE), from its whole transcript: a session's own read
    sees its tail only, and a call further back is as much in its conversation. Bytes, no JSON, and
    only when asked (before its conversation goes to another organisation); kept while unchanged."""
    if path is None:
        return []
    try:
        stat = path.stat()
    except OSError:
        return []
    key = (str(path), stat.st_size, stat.st_mtime_ns)
    if key in _SCANNED:
        return _SCANNED[key]
    found: list[str] = []
    try:
        with path.open("rb") as f:
            carry = b""
            while block := f.read(SCAN_BLOCK):
                data = carry + block
                for match in CALL.finditer(data):
                    kind = sensitive_kind(match.group(1).decode("ascii", "replace"))
                    if kind and kind not in found:
                        found.append(kind)
                carry = data[-200:]  # a call cut at the block's edge is whole in the next one
    except OSError:
        return []
    if len(_SCANNED) > 64:  # a few at a time are asked about: no need to keep many
        _SCANNED.clear()
    _SCANNED[key] = found
    return found


def _watch_org(record: dict, session: Session) -> None:
    """The organisation a session ran on: the latest request's; the one it started on before any."""
    kind = record.get("type")
    if kind == "session-owner" and not session.org:
        session.org = str(record.get("organizationUuid") or "")
    elif kind == "attachment":
        attached = record.get("attachment") if isinstance(record.get("attachment"), dict) else {}
        if attached.get("type") == "credential_org" and attached.get("organizationUuid"):
            session.org = str(attached["organizationUuid"])


def claude_dir() -> Path:
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")


def claude_dirs() -> list[tuple[Path, str]]:
    """Every Claude Code config folder to scan: [(dir, profile_name), ...].
    the usual one first, then those config.json 'claude_accounts' names (accounts.claude_folders)."""
    from . import accounts

    return [(p.dir, p.name) for p in accounts.claude_folders()] or [(claude_dir(), "")]


def _tag_account(session: Session) -> None:
    """Attach configured Claude profile name & dir to a Claude session when claude_accounts is set. The usual folder's
    have no account_dir: Claude Code finds it by itself (accounts.is_usual)."""
    if session.cli != "claude" or not session.path:
        return
    from . import accounts

    prof = accounts.profile_for_dir(session.path)
    session.account = prof.name if prof is not None else ""
    session.account_dir = str(prof.dir) if prof is not None and not accounts.is_usual(prof.dir) else ""


MOST_DAYS = 36500  # how far back --days may look: a hundred years


def nothing_found(days: float, include_all: bool, dashboard: bool = False) -> str:
    """Why the list is empty and what to do: a first run should not just show nothing."""
    dirs = [folder / "projects" for folder, _ in claude_dirs()]
    existing = [where for where in dirs if where.is_dir()]
    if not existing:
        where = dirs[0]
        start = "press n" if dashboard else "run `tabmancer --demo` to see made-up ones"
        return (f"No Claude Code sessions yet: there is no {where}. Start one with `claude` in a project "
                f"folder, or {start}.")
    where = existing[0]
    more = [f"--days {min(MOST_DAYS, max(60, round(days * 2)))} looks further back"]
    if not include_all:
        more.append("--all adds claude -p, desktop app and IDE sessions")
    if dashboard:
        return f"No sessions in the last {days:g} days. n starts fresh ones; tabmancer " + " and ".join(more) + "."
    return f"No sessions in the last {days:g} days in {where}. " + "; ".join(more) + "."


def _glob(folder: Path, pattern: str) -> list[Path]:
    """Path.glob that tolerates a missing folder (before Python 3.13 it raises)."""
    try:
        return list(folder.glob(pattern)) if folder.is_dir() else []
    except OSError:
        return []


# The fields tabmancer reads from a record, by the type they must have. A field of another type, a
# shape some later Claude Code may write, is dropped, so the record reads as if it were not there.
TEXT_FIELDS = ("type", "cwd", "gitBranch", "timestamp", "entrypoint", "aiTitle", "customTitle", "lastPrompt",
               "sessionId", "error", "requestId", "effort")
DICT_FIELDS = ("origin", "attachment")
BLOCK_TEXT_FIELDS = ("type", "text", "name", "id")
# Transcripts that could not be read at all, by what went wrong: the list goes on without them,
# the dashboard says so, and doctor reports it.
UNREADABLE: Counter[str] = Counter()


def sanitize(record: dict) -> dict:
    """The record with every field tabmancer reads of the type it expects, or gone."""
    for key in TEXT_FIELDS:
        if key in record and not isinstance(record[key], str):
            del record[key]
    for key in DICT_FIELDS:
        if key in record and not isinstance(record[key], dict):
            del record[key]
    message = record.get("message")
    if message is None:
        return record
    if not isinstance(message, dict):
        del record["message"]
        return record
    for key in ("model", "id", "stop_reason"):
        if message.get(key) is not None and not isinstance(message[key], str):
            del message[key]
    if "usage" in message and not isinstance(message["usage"], dict):
        del message["usage"]
    content = message.get("content")
    if isinstance(content, list):
        blocks = [block for block in content if isinstance(block, dict)]
        for block in blocks:
            for key in BLOCK_TEXT_FIELDS:
                if key in block and not isinstance(block[key], str):
                    del block[key]
            if "input" in block and not isinstance(block["input"], dict):
                del block["input"]
        message["content"] = blocks
    elif content is not None and not isinstance(content, str):
        del message["content"]
    return record


def unreadable(error: Exception) -> None:
    UNREADABLE[f"{type(error).__name__}: {error}"[:160]] += 1


def unreadable_words() -> str:
    """What a dashboard says once its list is up while transcripts could not be read (UNREADABLE); "" for none."""
    count = sum(UNREADABLE.values())
    if not count:
        return ""
    if count == 1:
        return "1 transcript could not be read and is left out of the list: tabmancer doctor says more."
    return f"{count} transcripts could not be read and are left out of the list: tabmancer doctor says more."


def whole_lines(f: BinaryIO) -> Iterator[bytes]:
    """The lines from here on, each with its newline; one still being written is left for the next read. One at a
    time: a transcript can be hundreds of megabytes, and read whole it took twice that and held up the window."""
    for line in f:
        if not line.endswith(b"\n"):
            return
        yield line


def _parse_lines(chunk: bytes, drop_first: bool, drop_last: bool) -> list[dict]:
    lines = chunk.split(b"\n")
    if drop_first:
        lines = lines[1:]
    if drop_last:
        lines = lines[:-1]
    records = []
    for raw in lines:
        # Request blobs are the bulk of a transcript and never needed here.
        if not raw.strip() or raw.startswith(b'{"type":"api-request'):
            continue
        try:
            record = json.loads(raw)
        except ValueError:
            continue
        if isinstance(record, dict):
            records.append(sanitize(record))
    return records


def _rfind_record(f, size: int, needle: bytes) -> dict | None:
    """Last whole JSON line containing needle, reading the file backwards in blocks."""
    block = 4 * 1024 * 1024
    end = size
    carry = b""
    while end > 0:
        start = max(0, end - block)
        f.seek(start)
        data = f.read(end - start) + carry
        pos = data.rfind(needle)
        while pos != -1:
            line_start = data.rfind(b"\n", 0, pos) + 1
            line_end = data.find(b"\n", pos)
            if line_start == 0 and start > 0:
                break  # line begins in the previous block
            raw = data[line_start:] if line_end == -1 else data[line_start:line_end]
            try:
                record = json.loads(raw)
            except ValueError:
                pos = data.rfind(needle, 0, line_start)
                continue
            return sanitize(record) if isinstance(record, dict) else None
        first_nl = data.find(b"\n")
        carry = data[:first_nl] if first_nl != -1 and start > 0 else b""
        if start == 0:
            return None
        end = start
    return None


def _text(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(b.get("text", "") for b in content
                         if isinstance(b, dict) and b.get("type") == "text")
    return ""


# What Claude Code itself puts in a user record: <command-name>, <local-command-stdout>, <bash-input>,
# <system-reminder>, <task-notification>, <ide_opened_file>... a tag with a dash or an underscore in its
# name. A prompt of yours that begins with markup (<div class="card"> why is this not centred?) was
# taken for one, and a session with no other prompt was left out of the list.
CLAUDE_TAG = re.compile(r"<[a-z][a-z0-9]*[-_][a-z0-9_-]*[\s>/]")


def _is_real_prompt(record: dict) -> bool:
    if record.get("type") != "user" or record.get("isSidechain") or record.get("isMeta"):
        return False
    if record.get("isCompactSummary") or record.get("isVisibleInTranscriptOnly"):
        return False
    content = (record.get("message") or {}).get("content")
    if isinstance(content, list) and any(isinstance(b, dict) and b.get("type") == "tool_result"
                                         for b in content):
        return False
    text = _text(content).strip()
    return bool(text) and not CLAUDE_TAG.match(text) and not text.startswith("[Request interrupted")


def with_picture(record: dict) -> bool:
    """Whether a prompt of yours, or words typed mid-turn, came with a picture."""
    held = record.get("attachment") if record.get("type") == "attachment" else record.get("message")
    content = (held.get("content") or held.get("prompt")) if isinstance(held, dict) else None
    return isinstance(content, list) and any(isinstance(b, dict) and b.get("type") == "image" for b in content)


def typed_mid_turn(record: dict) -> str:
    """Your words typed while the session was at work: Claude Code takes them in mid-turn and writes no user
    record, only this attachment. '' for any other record."""
    attached = record.get("attachment") if isinstance(record.get("attachment"), dict) else {}
    origin = attached.get("origin") if isinstance(attached.get("origin"), dict) else {}
    if (record.get("type") != "attachment" or attached.get("type") != "queued_command"
            or origin.get("kind") != "human" or record.get("isSidechain")):
        return ""
    text = _text(attached.get("prompt")).strip()
    return "" if CLAUDE_TAG.match(text) else text


def _conversation_status(record: dict) -> Status:
    message = record.get("message") or {}
    content = message.get("content")
    blocks = [b for b in content if isinstance(b, dict)] if isinstance(content, list) else []
    if record.get("type") == "assistant":
        if record.get("isApiErrorMessage"):
            return Status.ERROR
        if any(b.get("type") == "tool_use" for b in blocks):
            return Status.CUT_OFF
        stop = message.get("stop_reason")
        if stop in ("end_turn", "stop_sequence"):
            return Status.DONE
        if stop is None and blocks and blocks[-1].get("type") == "text":
            return Status.DONE
        return Status.CUT_OFF  # thinking only, max_tokens, or tool_use stop
    text = _text(content).lstrip()
    if "[Request interrupted by user" in text:
        return Status.STOPPED
    if any(b.get("type") == "tool_result" for b in blocks):
        return Status.CUT_OFF
    if record.get("isCompactSummary") or text.startswith(LOCAL_PREFIXES):
        return Status.DONE
    if text.startswith("<task-notification>"):
        return Status.CUT_OFF  # a background task reported back; Claude never got to it
    return Status.UNANSWERED


def _limit_resets(record: dict) -> datetime:
    """When the usage limit a reply ran into lifts, in local time.

    The reply says it: "You've hit your session limit · resets 4:10pm (Europe/Istanbul)", or
    "... weekly limit · resets Oct 6, 6am (...)". The time is the first such moment after the
    reply. If it cannot be read, five hours on, the length of a session limit's window.
    """
    try:
        stamp = datetime.fromisoformat(str(record.get("timestamp")).replace("Z", "+00:00"))
    except ValueError:
        stamp = datetime.now().astimezone()
    match = RESETS.search(_text((record.get("message") or {}).get("content")))
    if match is None:
        return (stamp + timedelta(hours=5)).astimezone().replace(tzinfo=None)
    try:
        local = stamp.astimezone(ZoneInfo(match["zone"])) if match["zone"] else stamp.astimezone()
    except (ValueError, ZoneInfoNotFoundError):  # no time zone data on this machine: the clock's own
        local = stamp.astimezone()
    hour = int(match["hour"]) % 12 + (12 if match["half"].lower() == "pm" else 0)
    try:
        when = local.replace(hour=hour, minute=int(match["minute"] or 0), second=0, microsecond=0)
        if match["month"]:
            when = when.replace(year=int(match["year"] or when.year), month=MONTHS.index(match["month"][:3].title()) + 1,
                                day=int(match["day"]))
            if when < local and not match["year"]:
                when = when.replace(year=when.year + 1)
        elif when <= local:
            when += timedelta(days=1)
    except ValueError:
        return (stamp + timedelta(hours=5)).astimezone().replace(tzinfo=None)
    return when.astimezone().replace(tzinfo=None)


def _shorten(text: str, limit: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def letters(text: str) -> int:
    """How long a text is that _shorten may cut."""
    return len(" ".join(text.split()))


def read_session(path: Path, strict: bool = False, follow: bool = False) -> Session | None:
    """Summarise one transcript. None if it holds no real prompt (nothing to resume), or (unless
    strict, when the error is raised) when it cannot be read.

    With follow, a transcript read this way before and only grown since is read on from where that
    read ended: the dashboard's poll of the sessions at work, which would otherwise parse two
    megabytes of each again every two seconds and hold up the screen (typing in a dialog froze)."""
    try:
        stat = path.stat()
    except OSError:
        return None
    if stat.st_size == 0:
        return None
    key = str(path)
    followed = _FOLLOWED.get(key) if follow else None
    if followed is not None and followed.read <= stat.st_size and followed.ident == stat.st_ino:
        try:
            return _read_on(path, stat, followed)
        except OSError:
            if strict:
                raise
            return None
        except Exception as error:  # noqa: BLE001 - as below
            unreadable(error)
            return None
    session = Session(session_id=path.stem, path=path, size=stat.st_size,
                      last_active=datetime.fromtimestamp(stat.st_mtime))
    try:
        with path.open("rb") as f:
            real = _read_head(f, stat.st_size, session)
            if not session.first_prompt:
                return None
            tail, read = _read_tail(f, stat.st_size, session)
    except OSError:
        if strict:
            raise
        return None
    except Exception as error:  # noqa: BLE001 - a shape this version cannot read: this transcript goes, never the list
        unreadable(error)
        return None
    _tag_account(session)
    if follow:
        _follow(key, _Followed(read, stat.st_ino, replace(session), tail, real))
    return session


@dataclass
class _Followed:
    """A transcript as read_session(follow=True) last read it: up to which byte (the end of its last
    whole line), which file it was, the session it made, how the tail stood, and whether its first
    prompt is yours (a team member a lead started has only the lead's message until you write in it)."""

    read: int
    ident: int
    session: Session
    tail: _Tail
    real: bool = True


_FOLLOWED: dict[str, _Followed] = {}
FOLLOWED_MOST = 256  # transcripts remembered so; the open sessions are a few dozen at most


def _follow(key: str, followed: _Followed) -> None:
    _FOLLOWED.pop(key, None)
    _FOLLOWED[key] = followed  # newest last: the oldest goes first
    while len(_FOLLOWED) > FOLLOWED_MOST:
        _FOLLOWED.pop(next(iter(_FOLLOWED)), None)


def _read_on(path: Path, stat: os.stat_result, followed: _Followed) -> Session:
    """The session from what was read of it before and the lines it has gained since."""
    with path.open("rb") as f:
        f.seek(followed.read)
        data = f.read(max(0, stat.st_size - followed.read))
    whole = data.rfind(b"\n") + 1  # a line still being written waits for the next read
    tail = replace(followed.tail, files=dict(followed.tail.files), shells=dict(followed.tail.shells),
                   tasks=dict(followed.tail.tasks), asking=dict(followed.tail.asking), dialogs=dict(followed.tail.dialogs), calls=set(followed.tail.calls),
                   committing=dict(followed.tail.committing))
    session = replace(followed.session, size=stat.st_size, last_active=datetime.fromtimestamp(stat.st_mtime),
                      live_state="", resets=None, signed_in_again=False)
    records = _parse_lines(data[:whole], drop_first=False, drop_last=False)
    real = followed.real
    if not real and followed.read < MAX_HEAD_BYTES:  # your first prompt, where a first read would find it
        mine = next((r for r in records if _is_real_prompt(r)), None)
        if mine is not None:
            session.first_prompt, real = _shorten(_text(mine["message"]["content"]), 300), True
    _scan_tail(records, session, tail)
    _finish_tail(None, stat.st_size, session, tail)
    _follow(str(path), _Followed(followed.read + whole, stat.st_ino, replace(session), tail, real))
    return session


# What Claude Code (seen on 2.1.358) puts after a message whose sender had read Artifact content by others, to
# the very end of it: its own note, not the sender's words.
RELAY_NOTE = re.compile(r"\n\n<artifact-content-authored-by-others/>\nThe session that sent this message [^\n]*\Z")


def as_sent(body: str) -> str:
    """A message from another session as its sender wrote it: without the note Claude Code may end it with."""
    return RELAY_NOTE.sub("", body)


def _peer_text(record: dict) -> str:
    """What another session said, when the record is its message coming in (a team member's); ''
    otherwise, and for a subagent of the session handing its report back."""
    origin = record.get("origin") if isinstance(record.get("origin"), dict) else {}
    attached = record.get("attachment") if isinstance(record.get("attachment"), dict) else {}
    if record.get("type") == "attachment" and attached.get("type") == "queued_command":
        # The lead's message reaching a member that was busy (starting up, say): taken in mid-turn.
        origin = attached.get("origin") if isinstance(attached.get("origin"), dict) else {}
    elif record.get("type") != "user":
        return ""
    if origin.get("kind") != "peer" or origin.get("senderTaskId"):
        return ""
    return as_sent(str(origin.get("body") or _text((record.get("message") or {}).get("content"))))


def _read_head(f, size: int, session: Session) -> bool:
    """The session's start from the head of its transcript; whether your own first prompt is in it."""
    span = HEAD_BYTES
    while True:
        f.seek(0)
        chunk = f.read(min(span, size))
        peer = ""  # a team member starts with no message of its own: the lead's first one is its first prompt
        for record in _parse_lines(chunk, drop_first=False, drop_last=len(chunk) < size):
            if record.get("isSidechain"):
                continue
            _watch_org(record, session)
            if not session.started and record.get("timestamp"):
                try:
                    stamp = datetime.fromisoformat(record["timestamp"].replace("Z", "+00:00"))
                    session.started = stamp.astimezone().replace(tzinfo=None)
                except ValueError:
                    pass
            if record.get("entrypoint") and not session.entrypoint:
                session.entrypoint = record["entrypoint"]
            if record.get("cwd") and not session.cwd:
                session.cwd = record["cwd"]
            if _is_real_prompt(record):
                session.first_prompt = _shorten(_text(record["message"]["content"]), 300)
                return True
            peer = peer or _peer_text(record)
        if len(chunk) >= size or span >= MAX_HEAD_BYTES:
            # Never written to, only told by the lead: it is still a session, to see and to resume.
            # Taken for nothing to resume, such a member was missing from the list for good.
            session.first_prompt = _shorten(peer, 300) if peer else ""
            return False
        span *= 4


@dataclass
class _Tail:
    """How a transcript's tail stands after the records read so far, so that reading can go on from
    there when it grows. Places count records from the first one read."""

    seen: int = 0
    custom_title: str = ""
    ai_title: str = ""
    last_conversation: dict | None = None
    last_local: dict | None = None
    signed_in: bool = False  # a /login since the last of the conversation
    last_activity: int = -1
    last_cost: int = -1
    cost_state: dict | None = None
    last_prompt_record: dict | None = None
    said: str = ""  # the last reply as it was written, till _finish_tail made its closing words of it
    left: list[list] = field(default_factory=list)  # the notes it left you (asks.rows)
    answers: list[list] = field(default_factory=list)  # Session.answers
    dialogs: dict[str, list[str]] = field(default_factory=dict)  # question dialogs with no result yet: call id -> its questions
    ends: list[list] = field(default_factory=list)  # what its last reply with words asks of you (asks.last_row), and
    ends_in: str = ""  # which record that is
    files: dict[str, None] = field(default_factory=dict)
    # Commands started in the background and not reported done: tool call id -> (command, started at)
    shells: dict[str, tuple[str, datetime | None]] = field(default_factory=dict)
    tasks: dict[str, str] = field(default_factory=dict)  # their ids as Claude Code names them -> tool call id
    model: str = ""  # the model of the last reply, as an id
    turn_model: str = ""  # ...of the last reply in this turn ('' until the turn has one)
    before: str = ""  # the model it ran on before another took over ('' while none has)
    fell_back: str = ""
    # Questions put to you with no answer yet: tool call id -> each one's words; and the reply that asked them
    asking: dict[str, list[str]] = field(default_factory=dict)
    asked_in: str = ""
    calls: set[str] = field(default_factory=set)  # tool calls with no result yet, their ids; and the reply they are of
    called_in: str = ""
    committing: dict[str, datetime | None] = field(default_factory=dict)  # git commits whose result is still to come: call id -> begun


def _watch_model(record: dict, tail: _Tail) -> None:
    """Another model taking over from the one a session runs on, by itself: Claude Code's notice that
    one answers instead, or the replies of one turn coming from another model (you cannot change the
    model in the middle of a turn, nor resume in it). A /model of yours, or the first model answering
    again, ends it. A new turn on another model is not one: a session resumed with --model is so."""
    kind = record.get("type")
    if kind == "system":
        said = record.get("content") if isinstance(record.get("content"), str) else ""
        if record.get("subtype") == "local_command" and MODEL_COMMAND in said:  # /model, written as /login can be
            tail.before = tail.fell_back = ""
            return
        found = ANSWERS_INSTEAD.search(said) if record.get("level") in ("notice", "warning") else None
        if found and tail.model:
            why = " (safeguards)" if "safeguard" in said.lower() else " (overloaded)" if "overload" in said.lower() else ""
            to = found["to"] or found["to2"] or found["to3"]
            tail.before = tail.before or tail.model
            tail.fell_back = f"{_model_words(tail.before)} → {to}{why}"
        return
    if kind == "user" and not record.get("isSidechain"):
        said = _text((record.get("message") or {}).get("content"))
        if MODEL_COMMAND in said:
            tail.before = tail.fell_back = ""
        elif _is_real_prompt(record) or _peer_text(record):
            tail.turn_model = ""
        return
    if kind != "assistant" or record.get("isSidechain"):
        return
    model = (record.get("message") or {}).get("model")
    if not isinstance(model, str) or not model or model.startswith("<"):
        return
    if tail.before and model == tail.before:  # the first one answers again
        tail.before = tail.fell_back = ""
    elif tail.turn_model and _weaker(model, tail.turn_model) and not tail.before:
        tail.before = tail.turn_model
        tail.fell_back = f"{_model_words(tail.turn_model)} → {_model_words(model)}"
    tail.model = tail.turn_model = model


RANK = {"haiku": 0, "sonnet": 1, "opus": 2, "fable": 3}
STRENGTH = re.compile(r"(haiku|sonnet|opus|fable)-(\d{1,2})(?:-(\d{1,2}))?(?!\d)")


def _weaker(model: str, than: str) -> bool:
    """Whether a model is weaker than another: by family, then version. A rise (back to the first
    model, from a tail that began after the fall) is no fall."""
    def strength(name: str) -> tuple[int, int, int] | None:
        found = STRENGTH.search(name.lower())
        return (RANK[found[1]], int(found[2]), int(found[3] or 0)) if found else None
    a, b = strength(model), strength(than)
    return a is not None and b is not None and a < b


def _model_words(model: str) -> str:
    """claude-opus-5-5 -> Opus 5.5 (as picks.model_name, which this module cannot import)."""
    parts = model.removeprefix("claude-").split("[")[0].split("-")
    if len(parts) < 2 or not parts[0].isalpha():
        return model
    numbers = [p for p in parts[1:] if p.isdigit() and len(p) < 4]
    return f"{parts[0].capitalize()} {'.'.join(numbers)}".strip()


PLAN_READY = "plan ready"
NO_WORDS = "asks you"  # a question whose words are not known
ASK_CHARS = 60
# An open session's waitingFor, in its pid file and in `claude agents --json`: a question of its own
# (AskUserQuestion), and a tool that needs your OK, a plan (ExitPlanMode) among them. Both seen on 2.1.358.
INPUT_NEEDED = "input needed"
PERMISSION = "permission prompt"


def questions_asked(name: str, given: object) -> list[str]:
    """What a tool call asks you, a few words for each question: its header, else its text; [] for a call that asks
    nothing. Claude Code's AskUserQuestion and ExitPlanMode, agy's ask_question, Codex's request_user_input."""
    if name == "ExitPlanMode":
        return [PLAN_READY]
    if name not in ("AskUserQuestion", "ask_question", "request_user_input"):
        return []
    questions = given.get("questions") if isinstance(given, dict) else None
    out = []
    for one in questions if isinstance(questions, list) else []:
        words = [str(one.get(key) or "").strip() for key in ("header", "question")] if isinstance(one, dict) else []
        out.append(_shorten(next(filter(None, words), "question"), ASK_CHARS))
    return out or ["question"]


def question_words(asked: list[str]) -> str:
    """The questions waiting, in short: the first one, and how many more."""
    return "" if not asked else asked[0] if len(asked) == 1 else f"{asked[0]} +{len(asked) - 1}"


def _watch_questions(record: dict, tail: _Tail) -> None:
    """The questions with no answer yet, after this record. Claude Code writes one down with its answer, not before
    (seen on 2.1.358), so this knows the words of few that wait: a second one in the same reply. Answered or turned down, a call gets its result; the
    session going on without one (its next reply, a prompt of yours) asks no more. Other records do come in
    between: the rest of the same reply, other calls' results, a message put in the queue."""
    kind = record.get("type")
    if kind not in ("user", "assistant") or record.get("isSidechain"):
        return
    message = record.get("message") if isinstance(record.get("message"), dict) else {}
    content = message.get("content")
    blocks = [b for b in content if isinstance(b, dict)] if isinstance(content, list) else []
    if kind == "user":
        if tail.asking:
            for block in blocks:
                if block.get("type") == "tool_result":
                    tail.asking.pop(str(block.get("tool_use_id")), None)
            if _is_real_prompt(record):
                tail.asking.clear()
        return
    reply = str(message.get("id") or "")
    if tail.asking and reply != tail.asked_in:
        tail.asking.clear()
    for block in blocks:
        if block.get("type") == "tool_use" and (asked := questions_asked(str(block.get("name") or ""), block.get("input"))):
            tail.asking[str(block.get("id"))], tail.asked_in = asked, reply


def _watch_answers(record: dict, tail: _Tail) -> None:
    """Session.answers after this record. A dialog turned down has a result that is an error, and is no answer."""
    kind = record.get("type")
    if kind not in ("user", "assistant", "attachment") or record.get("isSidechain") or (at := _stamp(record)) is None or at.year < 1980:
        return
    message = record.get("message") if isinstance(record.get("message"), dict) else {}
    content, key, when = message.get("content"), str(record.get("uuid") or ""), at.timestamp()
    blocks = [b for b in content if isinstance(b, dict)] if isinstance(content, list) else []
    new: list[list] = []
    if kind == "assistant":
        for block in blocks:
            if block.get("type") == "tool_use" and block.get("name") == "AskUserQuestion":
                tail.dialogs[str(block.get("id"))] = dialog_questions(block.get("input"))
        if not record.get("isApiErrorMessage"):
            new = asks.settled_rows(key, when, _text(content))
    elif isinstance(origin := record.get("origin"), dict) and origin.get("kind") not in (None, "human") and asks.FROM_INBOX not in _text(content):
        pass  # another session's, or a background command's
    elif typed := _text(content) if _is_real_prompt(record) else typed_mid_turn(record):
        new = asks.said_rows(key, when, typed, tail.said or (str(tail.ends[0][3]) if tail.ends else ""))
    else:
        for block in blocks:
            if block.get("type") == "tool_result":
                said = block["content"] if isinstance(block.get("content"), str) else _text(block.get("content"))
                asked = tail.dialogs.pop(str(block.get("tool_use_id")), None)
                if asked is not None and not block.get("is_error"):
                    result = record.get("toolUseResult")
                    new += asks.answer_rows(key, when, asked, result.get("answers") if isinstance(result, dict) else None, said)
                elif asks.FROM_INBOX in said:  # it came over the team's bus
                    new += asks.said_rows(key, when, said)
        if not blocks and asks.FROM_INBOX in (said := json.dumps(record.get("attachment") or content, ensure_ascii=False)):
            new = asks.said_rows(key, when, said)
    if new:
        tail.answers = [*tail.answers, *new][-asks.ROWS:]


def dialog_questions(given: object) -> list[str]:
    """Each question of a dialog: its heading and its text."""
    questions = given.get("questions") if isinstance(given, dict) else None
    return [f"{one.get('header') or ''}\n{one.get('question') or ''}" for one in questions if isinstance(one, dict)] if isinstance(questions, list) else []


def _started_in_background(record: dict) -> list[tuple[str, str]]:
    """(tool call id, command) for each command an assistant record starts in the background."""
    content = (record.get("message") or {}).get("content")
    out = []
    for block in content if isinstance(content, list) else []:
        given = block.get("input") or {}
        if block.get("type") == "tool_use" and block.get("id") and given.get("run_in_background") is True:
            out.append((block["id"], str(given.get("command") or given.get("description") or block.get("name") or "")))
    return out


def _reported_done(record: dict, tasks: dict[str, str]) -> list[str]:
    """The tool call ids of the background commands a record says have ended, by their call's id or
    by their own (tasks maps those to the calls)."""
    kind = record.get("type")
    if kind == "user":
        text = _text((record.get("message") or {}).get("content"))
    elif kind == "attachment":
        text = str((record.get("attachment") or {}).get("prompt") or "")
    elif kind == "queue-operation":
        text = record.get("content") if isinstance(record.get("content"), str) else ""
    else:
        return []
    if "<task-notification>" not in text:
        return []
    return [*TASK_DONE.findall(text), *(tasks.pop(task) for task in TASK_NAMED.findall(text) if task in tasks)]


def _track_shells(record: dict, tail: _Tail) -> None:
    """The commands the session runs in the background, after this record: one it starts, the id it is
    given, its end reported, or its stop by the session itself."""
    kind = record.get("type")
    if kind == "assistant" and not record.get("isSidechain"):
        for call, command in _started_in_background(record):
            tail.shells[call] = (command, _stamp(record))
        return
    if not tail.shells:
        return
    if kind == "user":
        content = (record.get("message") or {}).get("content")
        for block in content if isinstance(content, list) else []:
            if block.get("type") != "tool_result":
                continue
            said = _text(block.get("content")) if not isinstance(block.get("content"), str) else block["content"]
            call = block.get("tool_use_id")
            if call in tail.shells:
                found = TASK_ID.search(said)
                if found:
                    tail.tasks[found[1]] = call
                elif block.get("is_error"):  # it never started: "Permission for this command was denied..."
                    tail.shells.pop(call)
            for task in TASK_STOPPED.findall(said):
                tail.shells.pop(tail.tasks.pop(task, ""), None)
    for call in _reported_done(record, tail.tasks):
        tail.shells.pop(call, None)


def _shells_before(f, start: int, tail: _Tail) -> None:
    """What still runs in the background, started before the tail window: a team member's keep-warm
    sleep lasts 55 minutes, and its requests (logged whole) can push its start out of the window's 2
    MB in a few. Only a transcript written to in the last BACKGROUND_BACK, and only the lines that say
    something of such a command, are read, back to where the transcript is older than that."""
    since = datetime.now() - BACKGROUND_BACK
    if start <= 0 or datetime.fromtimestamp(os.fstat(f.fileno()).st_mtime) < since:
        return
    span, records = TAIL_BYTES, []
    while True:
        begin = max(0, start - span)
        f.seek(begin)
        chunk = f.read(start - begin)
        first = chunk.find(b'"timestamp":"', chunk.find(b"\n") + 1 if begin else 0) + 13
        oldest = _stamp({"timestamp": chunk[first:chunk.find(b'"', first)].decode("ascii", "replace")}) \
            if first >= 13 else None
        if begin == 0 or span >= MAX_TAIL_BYTES or (oldest is not None and oldest < since):
            break
        span *= 4
    lines = chunk.split(b"\n")[1 if begin else 0:]
    for raw in lines:
        if raw.startswith(b'{"type":"api-request') or not any(mark in raw for mark in BACKGROUND_MARKS):
            continue
        try:
            record = json.loads(raw)
        except ValueError:
            continue
        if isinstance(record, dict):
            records.append(sanitize(record))
    for record in records:
        _track_shells(record, tail)


def _stamp(record: dict) -> datetime | None:
    try:
        return datetime.fromisoformat(str(record.get("timestamp")).replace("Z", "+00:00")).astimezone().replace(
            tzinfo=None)
    except ValueError:
        return None


def _asked(session: Session, text: str, picture: bool, at: datetime | None) -> None:
    """Your last prompt, and what is known of it."""
    session.last_prompt = _shorten(text, 300)
    session.prompt_picture, session.prompt_letters, session.prompt_at = picture, letters(text), at


def _read_tail(f, size: int, session: Session) -> tuple[_Tail, int]:
    """The session's state from the end of its transcript, and how far that read went (the end of
    its last whole line)."""
    span = TAIL_BYTES
    while True:
        # From a byte early, so a line that begins right at the window's edge is whole and kept.
        start = max(0, size - span - 1)
        f.seek(start)
        chunk = f.read()
        records = _parse_lines(chunk, drop_first=start > 0, drop_last=False)
        if start == 0 or span >= MAX_TAIL_BYTES or any(
                r.get("type") in ("user", "assistant") and not r.get("isSidechain") for r in records):
            break
        span *= 4  # a few huge trailing records pushed the conversation out of view
    tail = _Tail()
    # Up to the first line kept, so the one the window cut is read whole there.
    _shells_before(f, start + chunk.find(b"\n") + 1 if start else 0, tail)
    _scan_tail(records, session, tail)
    _finish_tail(f, size, session, tail)
    return tail, start + chunk.rfind(b"\n") + 1


def _scan_tail(records: list[dict], session: Session, tail: _Tail) -> None:
    """Records in the order written, into the tail's state and the session's fields."""
    for i, record in enumerate(records, start=tail.seen):
        kind = record.get("type")
        _track_shells(record, tail)
        _watch_model(record, tail)
        _watch_questions(record, tail)
        _watch_answers(record, tail)
        if kind in ("attachment", "session-owner"):
            _watch_org(record, session)
        if kind == "custom-title":
            tail.custom_title = record.get("customTitle") or tail.custom_title
        elif kind == "ai-title":
            tail.ai_title = record.get("aiTitle") or tail.ai_title
        elif kind == "last-prompt":
            tail.last_prompt_record = record
        elif kind == "attachment":
            if typed := typed_mid_turn(record):
                _asked(session, typed, with_picture(record), _stamp(record))
        elif kind == "cost-state":
            tail.last_cost, tail.cost_state = i, record
        elif kind in ("mode", "permission-mode"):
            tail.last_activity = i
        elif kind == "system" and record.get("subtype") == "local_command":
            # /login as Claude Code 2.1.323 writes it at times: a system record, not a user one.
            said = record.get("content") if isinstance(record.get("content"), str) else ""
            tail.signed_in = tail.signed_in or "Login successful" in said
        elif record.get("queueTranscriptOnly"):
            # Written to the transcript alone, never sent: a resumed session's word that the commands
            # still running when the one before ended are stopped. Nothing answers it, and a session
            # that had its answer stays answered, not cut off.
            continue
        elif kind in ("user", "assistant") and not record.get("isSidechain"):
            tail.last_activity = i
            session.cwd = record.get("cwd") or session.cwd
            session.git_branch = record.get("gitBranch") or session.git_branch
            if record.get("isMeta") or (record.get("isVisibleInTranscriptOnly")
                                        and not record.get("isCompactSummary")):
                continue
            said = _text((record.get("message") or {}).get("content")).lstrip() if kind == "user" else ""
            if said.startswith(LOCAL_PREFIXES):  # /login, /usage, a ! command: not how the session stands
                tail.last_local = record
                tail.signed_in = tail.signed_in or "Login successful" in said
                continue
            tail.last_conversation, tail.signed_in = record, False
            content = (record.get("message") or {}).get("content")
            if kind == "assistant":
                usage = (record.get("message") or {}).get("usage")
                if isinstance(usage, dict):
                    # What the statusline calls the context: everything sent in, output aside.
                    sent = sum(v for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
                               if isinstance(v := usage.get(k), int))
                    if sent:
                        session.context = sent
                        session.model = str(record["message"].get("model") or session.model)
                        session.effort = str(record.get("effort") or session.effort)
                if str((record.get("message") or {}).get("id") or "") != tail.called_in:
                    tail.calls.clear()  # it goes on without them
                written = _text(content).strip()
                if written:
                    tail.said, tail.ends_in = written, str(record.get("uuid") or "")
                    if tail.ends_in and (at := _stamp(record)) and not record.get("isApiErrorMessage"):
                        tail.left = [*tail.left, *asks.rows(tail.ends_in, at.timestamp(), written)][-asks.ROWS:]
                    if reply := asks.rest(written).replace("**", "").replace("`", ""):
                        session.last_reply = _shorten(reply, 500)
                for block in content if isinstance(content, list) else []:
                    if not isinstance(block, dict) or block.get("type") != "tool_use":
                        continue
                    tname = str(block.get("name") or "")
                    tinp = block.get("input") if isinstance(block.get("input"), dict) else {}
                    if (whose := str(record["message"].get("id") or "")) != tail.called_in:
                        tail.calls, tail.called_in = set(), whose  # another reply: the ones before are over
                    tail.calls.add(str(block.get("id")))
                    called = sensitive_kind(tname)
                    if called and called not in session.sensitive:
                        session.sensitive = [*session.sensitive, called]
                    act = _tool_action(tname, tinp)
                    if act:
                        session.last_action = act
                        if tname in ("Bash", "PowerShell"):
                            if commits(str(tinp.get("command") or "")):
                                tail.committing[str(block.get("id"))] = _stamp(record)
                            session.ran = command_beside(str(tinp.get("command") or ""), str(tinp.get("description") or ""))
                    if tname in EDIT_TOOLS:
                        target = tinp.get("file_path") or tinp.get("notebook_path")
                        if target:
                            tail.files.pop(target, None)
                            tail.files[target] = None
            elif _is_real_prompt(record):
                _asked(session, _text(content), with_picture(record), _stamp(record))
                session.last_action = ""
                tail.calls.clear()
            else:
                results = [b for b in content if isinstance(b, dict)] if isinstance(content, list) else []
                tail.calls -= {str(b.get("tool_use_id")) for b in results}
                for b in results if tail.committing else ():
                    begun = tail.committing.pop(str(b.get("tool_use_id")), None)
                    if begun is not None and not b.get("is_error"):
                        session.committed = begun
    tail.seen += len(records)


def _finish_tail(f, size: int, session: Session, tail: _Tail) -> None:
    """The session's title, files, status and exit from the tail's state. With the file (a first
    read), what the tail lacks is looked for further back; a read going on has done that already."""
    # Fields that may sit further back than the tail window. Custom titles are
    # re-written every turn, so a session without one in the tail has none.
    if f is not None and not tail.custom_title and not tail.ai_title:
        record = _rfind_record(f, size, b'"type":"ai-title"')
        tail.ai_title = (record or {}).get("aiTitle") or ""
    if f is not None and tail.cost_state is None:
        tail.cost_state = _rfind_record(f, size, b'"type":"cost-state"')
    if not session.last_prompt and tail.last_prompt_record:
        session.last_prompt = _shorten(tail.last_prompt_record.get("lastPrompt") or "", 300)

    session.title = _shorten(tail.custom_title or tail.ai_title or session.first_prompt, 80)
    session.calling = bool(tail.calls)
    session.asked = question_words([words for asked in tail.asking.values() for words in asked])
    if tail.said:
        at = _stamp(tail.last_conversation or {})
        tail.ends = asks.last_row(tail.ends_in, at.timestamp(), tail.said) if tail.ends_in and at else []
        session.closing, tail.said = closing_words(asks.rest(tail.said)), ""
    session.files = _relative(list(reversed(tail.files)), session.cwd)[:8]
    last_conversation = tail.last_conversation or tail.last_local  # nothing but local commands: they are all there is
    session.status = _conversation_status(last_conversation) if last_conversation else Status.UNKNOWN
    if session.status is Status.ERROR and last_conversation.get("error") == "rate_limit":
        session.status, session.resets = Status.LIMIT, _limit_resets(last_conversation)
        session.signed_in_again = tail.signed_in
    elif session.status is Status.ERROR and last_conversation.get("error") == "server_error":
        session.status = Status.DROPPED  # "Can't reach the API server", "Connection dropped" and the like
    session.exit = Exit.CLEAN if tail.last_cost > tail.last_activity else Exit.KILLED
    session.turn_over = session.status in (Status.DONE, Status.STOPPED)
    ended = session.status is Status.DONE and (tail.last_conversation or {}).get("uuid") == tail.ends_in
    session.for_you = [*tail.left, *(tail.ends if ended else ())]
    session.answers = list(tail.answers)
    if session.turn_over:  # nothing is being done: a message sent an hour ago stood there as if it were
        session.last_action = ""
    session.fell_back = tail.fell_back
    _background_now(session, tail)
    if tail.cost_state:
        session.lines_added = tail.cost_state.get("totalLinesAdded")
        session.lines_removed = tail.cost_state.get("totalLinesRemoved")
        session.cost_usd = tail.cost_state.get("totalCostUSD")


def _background_now(session: Session, tail: _Tail) -> None:
    """What the session still runs in the background: until when a keep-warm sleep keeps its cache
    warm, and the other commands. A sleep long past its end is taken for gone (its process ended
    with the session, say, and nothing reported it), and so dropped from the tail."""
    now = datetime.now()
    warm, aside = None, []
    for call, (command, started) in list(tail.shells.items()):
        seconds = keep_warm_seconds(command)
        if seconds is None:
            aside.append(command)
            continue
        end = (started or now) + timedelta(seconds=seconds)
        if end + timedelta(seconds=SLEEP_GRACE) < now:
            del tail.shells[call]
        else:
            warm = max(warm, end) if warm else end
    session.warm_until, session.aside = warm, aside


def waits_in_background(session: Session) -> str:
    """For a session Claude Code calls busy: "warm" when its turn is over and all it runs is a
    keep-warm sleep (it waits, as an idle one does), "aside" when its turn is over and another
    command it started runs in the background, else "" (it is at work)."""
    if not session.turn_over:
        return ""
    if session.aside:
        return "aside"
    if session.warm_until is not None and session.warm_until + timedelta(seconds=SLEEP_GRACE) >= datetime.now():
        return "warm"
    return ""


def path_of(text: str) -> PurePath:
    """A path a transcript names. One written on Windows is read as such on any system (a home shared with WSL)."""
    return PureWindowsPath(text) if re.match(r"[A-Za-z]:[\\/]|\\\\", text) else Path(text)


def _relative(paths: list[str], cwd: str) -> list[str]:
    """Paths inside the project folder, relative to it. Scratch files elsewhere are noise."""
    out, root = [], path_of(cwd)
    for p in paths:
        try:
            out.append(str(path_of(p).relative_to(root)))
        except ValueError:
            continue
    return out


# --- live sessions ----------------------------------------------------------------

def _agents_json(include_finished: bool = False, config_dir_override: Path | None = None) -> list[dict] | None:
    """Open sessions from `claude agents --json`, or None if that is unavailable.

    include_finished adds background sessions whose process has ended (`--all`).
    """
    claude = shutil.which("claude")
    if not claude:
        return None
    env = None
    if config_dir_override is not None:
        env = {**os.environ, "CLAUDE_CONFIG_DIR": str(config_dir_override)}
    try:
        result = subprocess.run(
            [claude, "agents", "--json", *(["--all"] if include_finished else [])],
            capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=15, check=False, env=env,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        data = json.loads(result.stdout) if result.returncode == 0 else None
    except (OSError, subprocess.SubprocessError, ValueError):
        return None
    if not isinstance(data, list):
        return None
    return [entry for entry in data if isinstance(entry, dict) and entry.get("sessionId")]


def _registry_sessions_in(folder: Path) -> list[dict]:
    found = []
    for path in _glob(folder / "sessions", "*.json"):
        try:
            info = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(info, dict) and info.get("sessionId") and _alive(info):
            found.append(info)
    return found


def _registry_sessions() -> list[dict]:
    """Fallback: Claude Code's own pid files in each configured Claude folder's sessions/."""
    found: list[dict] = []
    seen_ids: set[str] = set()
    for folder, _name in claude_dirs():
        for info in _registry_sessions_in(folder):
            sid = str(info["sessionId"])
            if sid not in seen_ids:
                seen_ids.add(sid)
                found.append(info)
    return found


def live_sessions() -> dict[str, dict]:
    """session id -> record, for every session a Claude process has open right now.

    Prefers the CLI's own `claude agents --json`, which also lists background
    sessions; falls back to the internal pid files if the CLI is missing or too old.
    """
    from . import accounts

    profiles = accounts.claude_folders()
    if not profiles:
        entries = _agents_json()
        if entries is None:
            entries = _registry_sessions()
        return _with_moments({entry["sessionId"]: entry for entry in entries})
    merged: dict[str, dict] = {}
    for prof in profiles:
        usual = accounts.is_usual(prof.dir)
        if not usual and not prof.dir.is_dir():
            continue  # added, not signed in to yet: nothing runs there
        entries = _agents_json(config_dir_override=None if usual else prof.dir)
        if entries is None:
            entries = _registry_sessions_in(prof.dir)
        for entry in entries:
            merged[entry["sessionId"]] = entry
    return _with_moments(merged)


def _with_moments(live: dict[str, dict]) -> dict[str, dict]:
    """When each began to stand as it does put on what `claude agents --json` says, which does not say it: the pid
    files do."""
    if any("statusUpdatedAt" not in entry for entry in live.values()):
        for info in _registry_sessions():
            entry = live.get(str(info.get("sessionId")))
            if entry is not None and info.get("statusUpdatedAt") is not None:
                entry.setdefault("statusUpdatedAt", info["statusUpdatedAt"])
    return live


def _moment(value: object) -> datetime | None:
    """A time as the pid files write it, in milliseconds."""
    try:
        return datetime.fromtimestamp(value / 1000) if isinstance(value, int | float) and value > 0 else None
    except (OverflowError, OSError, ValueError):
        return None


def _question_noted(session_id: str, info: dict) -> str:
    """The words of the question an open session waits on, where tabmancer opened it (askhook); "" when none are
    known. `claude agents --json` does not say since when it waits: its pid file does."""
    from . import askhook

    folder = config_dir() / askhook.FOLDER
    if not (folder / f"{session_id}.json").is_file():
        return ""
    since = info.get("statusUpdatedAt")
    if since is None:
        since = next((i.get("statusUpdatedAt") for i in _registry_sessions() if i.get("sessionId") == session_id), None)
    return askhook.noted(folder, session_id, since / 1000) if isinstance(since, int | float) else ""


def mark_live(session: Session, info: dict | None) -> None:
    """Overlay what a running process says about the session onto its transcript view."""
    session.waits_for, session.since = "", None
    if not info:
        return
    session.since = _moment(info.get("statusUpdatedAt"))
    session.status = Status.BACKGROUND if info.get("kind") == "background" else Status.RUNNING
    session.exit = Exit.RUNNING
    # A background job says two things: how the job stands (working, blocked) and how its turn does
    # (busy, idle, waiting). A working job whose turn is over is idle, not at work; one stopped at a
    # permission prompt needs your OK, which only attaching to it gives (a session in a tab asks there).
    state, turn = str(info.get("state") or ""), str(info.get("status") or "")
    if "permission" in str(info.get("waitingFor") or "").lower() and (state == "blocked" or turn == "waiting"):
        session.live_state = "permission"
    elif state in ("", "working") and turn:
        session.live_state = turn
    else:
        session.live_state = state or turn
    if state == "blocked" or turn == "waiting":
        session.waits_for = str(info.get("waitingFor") or "").strip().lower()
        if session.waits_for in (INPUT_NEEDED, PERMISSION) and not session.asked:
            words = _question_noted(session.session_id, info)
            session.asked = words if session.waits_for == INPUT_NEEDED or words == PLAN_READY else ""
    # A command left running in the background after the turn ended: `claude agents --json` calls
    # the session "busy", its pid file "shell" (2.1.325; the quick poll reads that, the full one the
    # other, and the state went back and forth). A keep-warm sleep: it waits, as an idle session
    # does. Another command: it is waiting for that, aside.
    if session.live_state in ("busy", "working", "shell"):
        how = waits_in_background(session)
        if session.live_state == "shell" and not how:  # its turn is over, says Claude Code
            how = "warm" if session.warm_until is not None and not session.aside else "aside"
        session.live_state = {"warm": "idle", "aside": "aside"}.get(how, session.live_state)


def transcript_path(session_id: str) -> Path | None:
    best: tuple[int, Path] | None = None
    fallback: Path | None = None
    for folder, _name in claude_dirs():
        for found in _glob(folder / "projects", f"*/{session_id}.jsonl"):
            if fallback is None:
                fallback = found
            try:
                mtime = found.stat().st_mtime_ns
            except OSError:
                continue
            if best is None or mtime > best[0]:
                best = (mtime, found)
    return best[1] if best is not None else fallback


# --- discovery --------------------------------------------------------------------

def _to_cache(session: Session | None) -> dict | None:
    if session is None:
        return None
    data = asdict(session)
    if session.cli != "codex":
        data.pop("live_state")
    # What runs in the background is kept too: a session open when the dashboard starts, its transcript
    # unchanged since, is not read again, and a keep-warm sleep in it would look like work for an hour.
    return dict(data, path=str(session.path), status=session.status.value, exit=session.exit.value,
                started=session.started.isoformat() if session.started else None,
                last_active=session.last_active.isoformat(),
                resets=session.resets.isoformat() if session.resets else None,
                warm_until=session.warm_until.isoformat() if session.warm_until else None,
                since=session.since.isoformat() if session.since else None,
                due=session.due.isoformat() if session.due else None,
                committed=session.committed.isoformat() if session.committed else None,
                prompt_at=session.prompt_at.isoformat() if session.prompt_at else None,
                settled=session.settled.isoformat() if session.settled else None)


def _from_cache(data: dict) -> Session:
    return Session(**dict(
        data, path=Path(data["path"]), status=Status(data["status"]), exit=Exit(data["exit"]),
        started=datetime.fromisoformat(data["started"]) if data["started"] else None,
        last_active=datetime.fromisoformat(data["last_active"]),
        resets=datetime.fromisoformat(data["resets"]) if data.get("resets") else None,
        warm_until=datetime.fromisoformat(data["warm_until"]) if data.get("warm_until") else None,
        since=datetime.fromisoformat(data["since"]) if data.get("since") else None,
        due=datetime.fromisoformat(data["due"]) if data.get("due") else None,
        committed=datetime.fromisoformat(data["committed"]) if data.get("committed") else None,
        prompt_at=datetime.fromisoformat(data["prompt_at"]) if data.get("prompt_at") else None,
        settled=datetime.fromisoformat(data["settled"]) if data.get("settled") else None))


def _read_cached(paths: list[Path], reader=None, progress: Progress | None = None) -> list[Session]:
    """reader (read_session by default) for many files, skipping those unchanged since last time.

    The cache maps path -> size, mtime and the parsed session. Entries for
    transcripts that no longer exist are dropped, so it never outgrows ~/.claude.
    progress is told how many of the files are read, of how many, and the session in the last one, before each
    and once all are.
    """
    stamp = f"{CACHE_FORMAT}:{__version__}"  # a new parser version starts afresh
    cached = read_json(CACHE_FILE)
    entries = cached.get("entries", {}) if isinstance(cached, dict) and cached.get("stamp") == stamp else {}
    fresh, sessions = {}, []
    last: Session | None = None  # in the file just read
    for done, path in enumerate(paths):
        if progress is not None:
            progress(done, len(paths), last)
        last = None
        try:
            stat = path.stat()
        except OSError:
            continue
        hit = entries.get(str(path)) or {}
        session, stored, reused = None, None, False
        if hit.get("size") == stat.st_size and hit.get("mtime") == stat.st_mtime_ns:
            stored = hit.get("session")
            try:
                session = _from_cache(stored) if stored else None
                reused = True
            except (KeyError, TypeError, ValueError):
                pass  # an entry from an older layout: parse again
        if not reused:
            try:
                session = reader(path) if reader else read_session(path, strict=True)
            except OSError:
                # Held by another program a moment (a backup, an antivirus): not cached as nothing to
                # resume, which hid a finished session until its file changed, maybe for good.
                continue
            except Exception as error:  # noqa: BLE001 - another CLI's reader, say: this file goes, never the list
                unreadable(error)
                session = None
            stored = _to_cache(session)
        fresh[str(path)] = {"size": stat.st_size, "mtime": stat.st_mtime_ns, "session": stored}
        if session is not None:
            sessions.append(session)
            last = session
    # Keep what a wider --days run parsed, as long as the transcript is still there.
    fresh.update({key: hit for key, hit in entries.items() if key not in fresh and Path(key).exists()})
    if progress is not None:
        progress(len(paths), len(paths), last)
    try:
        write_json(CACHE_FILE, {"stamp": stamp, "entries": fresh}, indent=None)
    except OSError:
        pass  # a read-only config folder only costs speed
    return sessions


def find_sessions(days: float = 14, include_all: bool = False, quick: bool = False,
                  progress: Progress | None = None) -> list[Session]:
    """Recent sessions across every project, newest first.

    include_all keeps non-terminal sessions too (claude -p, desktop app, IDE).
    quick takes open sessions from the pid files instead of waiting about a second
    for `claude agents --json`; refine with live_sessions() afterwards.
    progress: how many of Claude Code's transcripts are read, of how many, and which one (_read_cached).
    """
    from . import accounts

    cutoff = (datetime.now() - timedelta(days=days)).timestamp()
    paths: list[Path] = []
    folders = claude_dirs()
    path_account: dict[str, tuple[str, str]] = {}
    seen_real: set[str] = set()
    for folder, profile_name in folders:
        its_dir = "" if accounts.is_usual(folder) else str(folder)
        for path in _glob(folder / "projects", "*/*.jsonl"):
            try:
                if path.stat().st_mtime < cutoff:
                    continue
                real = os.path.normcase(str(path.resolve()))
            except OSError:
                continue
            if real in seen_real:
                continue  # shared across profiles (e.g. NTFS junction): list once
            seen_real.add(real)
            paths.append(path)
            path_account[str(path)] = (profile_name, its_dir)
    from . import clis, teams

    on = clis.enabled()
    sessions: list[Session] = []
    live: dict[str, dict] = {}
    if "claude" in on:
        if quick:
            sessions = _read_cached(paths, progress=progress)
            live = {entry["sessionId"]: entry for entry in _registry_sessions()}
        else:
            with ThreadPoolExecutor(max_workers=1) as pool:
                live_query = pool.submit(live_sessions)  # spawns the CLI; overlap it with parsing
                sessions = _read_cached(paths, progress=progress)
                live = live_query.result()
        if len(folders) > 1 or folders[0][1]:
            # Stamp profile metadata (even for cached sessions) and deduplicate identical session IDs
            # that were copied between two Claude accounts, keeping the newest copy.
            by_sid: dict[str, Session] = {}
            for s in sessions:
                acct = path_account.get(str(s.path))
                if acct is not None:
                    s.account, s.account_dir = acct
                prev = by_sid.get(s.session_id)
                if prev is None or s.last_active >= prev.last_active:
                    by_sid[s.session_id] = s
            sessions = list(by_sid.values())
    others = [name for name in on if name != "claude"]
    if "agy" not in others and teams.has_cli("agy"):
        others.append("agy")
    sessions += other_sessions(days, others)
    if not include_all:
        sessions = [s for s in sessions if s.entrypoint in ("", "cli")]
    for session in sessions:
        mark_live(session, live.get(session.session_id))
    # Newest first; at the same moment by id, not in the order the disk listed them (NTFS sorts names, ext4 not).
    sessions.sort(key=lambda s: s.session_id)
    sessions.sort(key=lambda s: s.last_active, reverse=True)  # stable, reversed too
    return sessions


def other_sessions(days: float, names: list[str]) -> list[Session]:
    """Sessions of the other CLIs (codex, agy), whichever of them are on."""
    found: list[Session] = []
    if "codex" in names:
        from . import codex

        found += codex.find(days)
    if "agy" in names:
        from . import agy

        found += agy.find(days)
    return found
