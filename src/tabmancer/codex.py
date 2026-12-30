"""Codex sessions, read from its rollout files.

Codex writes each session to ~/.codex/sessions/YYYY/MM/DD/rollout-<time>-<id>.jsonl
(or under CODEX_HOME): a session_meta record first, then the conversation as
event_msg records (user_message, agent_message, task_started, task_complete ...).
Like Claude Code's transcripts the format is internal, so reading is defensive.
"""

from __future__ import annotations

import io
import json
import os
import re
import subprocess
import sys
import time
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path

from . import asks
from .sessions import (
    ACTION_MOST,
    Exit,
    Session,
    Status,
    _asked,
    _glob,
    _parse_lines,
    _path_leaf,
    _read_cached,
    _relative,
    _shorten,
    closing_words,
    command_words,
    commits,
    dialog_questions,
    path_of,
    question_words,
    questions_asked,
)

HEAD_BYTES = 256 * 1024
MAX_HEAD_BYTES = 8 * 1024 * 1024
TAIL_BYTES = 2 * 1024 * 1024
LIVE_ACTIVE_SECONDS = 90.0  # a rollout written within this window while codex runs is live
_PROC_CACHE_TTL = 3.0  # seconds to cache live codex process probe across rapid dashboard polls
_proc_cache: tuple[float, tuple[bool, frozenset[str]]] = (0.0, (False, frozenset()))
CODEX_EXE = "codex"  # as winprocs reads a name: codex.exe too, and one that updated itself while it ran
PATCHED = re.compile(r"^\*\*\* (?:Add|Update|Delete) File: (.+?)\s*$", re.MULTILINE)
LIMIT_WORDS = re.compile(r"\b(?:rate[- ]?limit|usage[- ]?limit|quota|too many requests|429|limit reached)\b", re.IGNORECASE)
WORK = {"agent_message", "agent_reasoning", "exec_command_begin", "exec_command_end", "patch_apply_begin",
        "patch_apply_end", "mcp_tool_call_begin", "mcp_tool_call_end", "web_search_begin",
        "web_search_end", "item_completed"}
BUSY_EVENTS = {"task_started", "agent_reasoning", "exec_command_begin", "patch_apply_begin",
               "mcp_tool_call_begin", "web_search_begin"}
CALL_EVENTS = {f"{what}_{when}" for what in ("exec_command", "patch_apply", "mcp_tool_call", "web_search")
               for when in ("begin", "end")}
APPROVAL_EVENTS = {"exec_approval_request", "apply_patch_approval_request"}
# Codex 0.166 calls its tools from a script: one custom_tool_call named "exec", with JavaScript as its input
# (`await tools.exec_command({cmd:"pytest"})`), and "wait" for a script that still runs.
SCRIPT, SCRIPT_WAIT = "exec", "wait"
SCRIPT_CALL = re.compile(r"\btools\s*\.\s*(\w+)\s*\(")
SCRIPT_TEXT = re.compile(r'''"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'|`(?:[^`\\]|\\.)*`''', re.DOTALL)
SCRIPT_REMARK = re.compile(SCRIPT_TEXT.pattern + r"|//[^\n]*|/\*.*?(?:\*/|\Z)", re.DOTALL)  # or a text, which stays
SCRIPT_ESCAPE = re.compile(r"\\(u[0-9a-fA-F]{4}|x[0-9a-fA-F]{2}|.)", re.DOTALL)
SCRIPT_YIELD = re.compile(r"\byield_time_ms[\"']?\s*:\s*(\d+)?")
SCRIPT_REPEATS = re.compile(r"\b(?:for|while|setTimeout)\s*\(|\.(?:map|forEach|reduce)\s*\(")
STILL_RUNS = re.compile(r"\s*Script running with cell ID (\S+)")
YIELDS = 10.0  # seconds a command runs before its call is back, done or not, where the call does not say
AT_ONCE = {"apply_patch", *(f"mcp__tabmancer__team_{what}" for what in ("send", "inbox", "status", "who"))}
SHELLS = ("shell", "shell_command", "exec_command", "local_shell", "container.exec")
EXITED = re.compile(r"^(?:Exit code:|Process exited with code) (-?\d+)\s*$", re.MULTILINE)  # above a command's output
SLOW = 5.0  # seconds more a call is given before it counts as stopped to ask you


def home() -> Path:
    return Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")


ZST = ".zst"  # Codex compresses a rollout once it is a week old: rollout-....jsonl.zst


def _unzstd(raw: bytes) -> bytes | None:
    """A zstd file's bytes, unpacked: with Python's own module (3.14 on) or the zstandard package where one
    has it; None where neither is there (such a rollout is then not listed) or the file is damaged."""
    try:
        from compression import zstd

        return zstd.decompress(raw)
    except ImportError:
        pass
    except Exception:  # noqa: BLE001 - a damaged file: not a session
        return None
    try:
        import zstandard

        return zstandard.ZstdDecompressor().stream_reader(io.BytesIO(raw)).read()
    except Exception:  # noqa: BLE001 - no package, or a damaged file
        return None


def _opened(path: Path) -> tuple[io.BufferedIOBase, int]:
    """A rollout to read from, and its size as read: the file itself, or a compressed one unpacked (OSError
    when it cannot be)."""
    if path.name.endswith(ZST):
        data = _unzstd(path.read_bytes())
        if data is None:
            raise OSError(f"cannot unpack {path.name}")
        return io.BytesIO(data), len(data)
    f = path.open("rb")
    return f, path.stat().st_size


def _clean_path(path: str) -> str:
    return path.removeprefix("\\\\?\\")  # Windows long-path prefix


def _stamp(value) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone().replace(tzinfo=None)
    except ValueError:
        return None


def read(path: Path) -> Session | None:
    """One rollout, or None if it holds no prompt of yours."""
    try:
        stat = path.stat()
        f, size = _opened(path)
        with f:
            span = HEAD_BYTES
            while True:  # read further while the first prompt is not in view yet
                f.seek(0)
                head = _parse_lines(f.read(span), drop_first=False, drop_last=size > span)
                if span >= min(size, MAX_HEAD_BYTES) or any(_said(r, "user") for r in head):
                    break
                span *= 4
            if size <= span:
                tail = head  # the head was the whole file
            else:
                start = max(0, size - TAIL_BYTES)
                f.seek(start)
                tail = _parse_lines(f.read(), drop_first=start > 0, drop_last=False)
    except OSError:
        return None
    meta = next((r.get("payload") for r in head if r.get("type") == "session_meta"), None)
    if not isinstance(meta, dict) or not meta.get("id"):
        return None
    session = Session(session_id=str(meta["id"]), path=path, cli="codex", size=stat.st_size,
                      cwd=_clean_path(str(meta.get("cwd") or "")), exit=Exit.UNKNOWN,
                      started=_stamp(meta.get("timestamp")),
                      last_active=datetime.fromtimestamp(stat.st_mtime))
    # "cli" for the interactive TUI; "exec" for `codex exec`, which is what claude -p is to Claude.
    source = str(meta.get("source") or "")
    session.entrypoint = source or ("cli" if meta.get("originator") == "codex-tui" else "?")
    git = meta.get("git")
    session.git_branch = str(git.get("branch") or "") if isinstance(git, dict) else ""
    first = next((text for text in (_said(r, "user") for r in head) if text), None)
    if not first:
        return None
    session.first_prompt = _shorten(first, 300)
    session.title = _shorten(first, 80)
    _read_tail(tail, session)
    if path.name.endswith(ZST):  # the file's time is when it was packed, not when Codex last wrote to it
        wrote = next((when for r in reversed(tail) if (when := _stamp(r.get("timestamp")))), None)
        session.last_active = wrote or session.last_active
    return session


def _message(record: dict) -> tuple[str, str] | None:
    """("user" or "assistant", text) for a message event, else None.

    Older Codex writes user_message and agent_message events; newer Codex writes
    item_completed events holding a UserMessage or AgentMessage item. Both come
    alongside response_item copies, which also carry injected context, so only the
    events are read.
    """
    payload = record.get("payload")
    if record.get("type") != "event_msg" or not isinstance(payload, dict):
        return None
    kind = payload.get("type")
    if kind in ("user_message", "agent_message"):
        message = payload.get("message")
        return ("user" if kind == "user_message" else "assistant", message if isinstance(message, str) else "")
    item = payload.get("item")
    if kind == "item_completed" and isinstance(item, dict) and item.get("type") in ("UserMessage", "AgentMessage"):
        parts = item.get("content") if isinstance(item.get("content"), list) else []
        text = "\n".join(str(p.get("text") or "") for p in parts if isinstance(p, dict))
        return ("user" if item["type"] == "UserMessage" else "assistant", text)
    return None


def _with_picture(record: dict) -> bool:
    """Whether a message event of yours came with a picture: a user_message lists them (images by address,
    local_images by path), a UserMessage item holds them among its parts."""
    payload = record["payload"]
    item = payload.get("item") if isinstance(payload.get("item"), dict) else {}
    parts = item.get("content") if isinstance(item.get("content"), list) else []
    return bool(payload.get("images") or payload.get("local_images")) or any(
        isinstance(p, dict) and p.get("type") in ("image", "local_image") for p in parts)


def _said(record: dict, role: str) -> str | None:
    """The text of a message event from that role, else None."""
    message = _message(record)
    return message[1] if message and message[0] == role else None


def _settings(payload: dict, session: Session) -> None:
    """The model and reasoning effort a turn runs on (turn_context: model, effort; thread_settings_applied:
    model, reasoning_effort). One that is not text, or empty, leaves what was read before."""
    model = payload.get("model")
    effort = payload.get("effort") or payload.get("reasoning_effort")
    if isinstance(model, str) and model:
        session.model = model
    if isinstance(effort, str) and effort:
        session.effort = effort


def _count(value) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else 0


def _tokens(payload: dict, session: Session) -> None:
    """A token_count event: the tokens the last request used (last_token_usage.total_tokens, which Codex's own
    "% left" counts) and the window of the model (model_context_window). An event with no info (the limits
    alone) changes nothing."""
    info = payload.get("info")
    if not isinstance(info, dict):
        return
    last = info.get("last_token_usage")
    used = _count(last.get("total_tokens")) if isinstance(last, dict) else 0
    if used:
        session.context = used
    size = _count(info.get("model_context_window"))
    if size:
        session.context_size = size


def rollout_id(path: Path) -> str:
    """Extract the rollout session id from either rollout-<ts>-<id>.jsonl or .jsonl.zst."""
    name = path.name.removesuffix(ZST).removesuffix(".jsonl")
    return name[-36:] if len(name) >= 36 else name


def _resets_from_rate_limits(rate_limits: object, now: datetime | None = None) -> datetime | None:
    """Return the reset time of any Codex rate-limit window currently at >=100% (or soonest future reset)."""
    if not isinstance(rate_limits, dict):
        return None
    ref = now or datetime.now()
    full: list[datetime] = []
    upcoming: list[datetime] = []
    for key in ("primary", "secondary"):
        win = rate_limits.get(key)
        if not isinstance(win, dict):
            continue
        raw_reset = win.get("resets_at")
        if not isinstance(raw_reset, (int, float)) or isinstance(raw_reset, bool) or raw_reset <= 0:
            continue
        try:
            at = datetime.fromtimestamp(float(raw_reset))
        except (OSError, OverflowError, ValueError):
            continue
        if at <= ref:
            continue
        upcoming.append(at)
        used = win.get("used_percent")
        if isinstance(used, (int, float)) and not isinstance(used, bool) and float(used) >= 100.0:
            full.append(at)
    if full:
        return min(full)
    return min(upcoming) if upcoming else None


def _cmd_text(raw: object) -> str:
    if isinstance(raw, list):
        parts = [str(part) for part in raw if part is not None]
        if len(parts) == 3 and parts[1].lower() in ("-lc", "-c", "-command", "/c"):  # run in a shell: what it runs
            return parts[2].strip()
        return " ".join(parts).strip()
    if isinstance(raw, str):
        return raw.strip()
    return ""


def _tool_action(name: str, args: object) -> str:
    """Compact human label for a Codex tool/function/MCP call (mirrors sessions._tool_action)."""
    if not name:
        return ""
    parsed: dict = {}
    if isinstance(args, dict):
        parsed = args
    elif isinstance(args, str) and args.strip().startswith("{"):
        try:
            loaded = json.loads(args)
            if isinstance(loaded, dict):
                parsed = loaded
        except ValueError:
            pass
    low = name.lower()
    if low == "apply_patch":
        text = args if isinstance(args, str) else str(parsed.get("patch") or parsed.get("input") or "")
        match = PATCHED.search(text)
        leaf = _path_leaf(match.group(1)) if match else ""
        return f"Edit {leaf}" if leaf else "Editing"
    if low in SHELLS:
        cmd = _cmd_text(parsed.get("command") or parsed.get("cmd") or (args if isinstance(args, str) and not parsed else ""))
        return command_words(cmd)
    if low in ("read_file", "view_file", "cat"):
        leaf = _path_leaf(str(parsed.get("path") or parsed.get("file_path") or ""))
        return f"Read {leaf}" if leaf else "Reading"
    if low in ("write_file", "edit_file", "replace_file_content", "write_to_file"):
        leaf = _path_leaf(str(parsed.get("path") or parsed.get("file_path") or ""))
        return f"Edit {leaf}" if leaf else "Editing"
    if low in ("grep", "glob", "grep_search", "find_by_name", "rg"):
        pat = str(parsed.get("pattern") or parsed.get("query") or "")
        return _shorten(f"Search {pat}", ACTION_MOST) if pat else "Searching"
    if low in ("web_search", "search_web", "web_fetch"):
        q = str(parsed.get("query") or parsed.get("q") or parsed.get("url") or "")
        return _shorten(f"Web {q}", ACTION_MOST) if q else "Browsing"
    if low == "team_send" or low.endswith("__team_send"):
        to = str(parsed.get("to") or "")
        short_to = to.rsplit("-", 1)[-1] if "-" in to else to
        return f"Msg → {short_to}" if short_to else "Messaging"
    if "__" in name:
        parts = [p for p in name.split("__") if p]
        return _shorten(parts[-1].replace("_", " "), 22) if parts else ""
    return _shorten(name.replace("_", " "), 20)


def _without_remarks(script: str) -> str:
    """The script without its // and /* */: an apostrophe in one is no text's beginning."""
    return SCRIPT_REMARK.sub(lambda part: " " if part[0][0] == "/" else part[0], script)


def _script_calls(script: str) -> list[tuple[str, str]]:
    """The tools a script calls, in its order: each one's name, and the script from there to the next call."""
    bare = SCRIPT_TEXT.sub(lambda text: "\"" + " " * (len(text[0]) - 2) + "\"", script)  # a call named in a text is none
    found = list(SCRIPT_CALL.finditer(bare))
    ends = [*(one.start() for one in found), len(script)][1:]
    return [(one[1], script[one.end():end]) for one, end in zip(found, ends, strict=True)]


def _script_text(literal: str) -> str:
    """What a JavaScript text says, without its quotes."""
    def plain(escape: re.Match) -> str:
        what = escape[1]
        if len(what) > 1:
            return chr(int(what[1:], 16))
        return {"n": "\n", "t": "\t", "r": "\r", "\n": ""}.get(what, what)

    said = SCRIPT_ESCAPE.sub(plain, literal[1:-1])
    return said.encode("utf-16", "surrogatepass").decode("utf-16", "replace")  # one sign in two halves


def _script_value(given: str, key: str) -> str:
    """The text a call is given under this key ("cmd"), or a name like it holds; "" where it is no plain text."""
    found = re.search(rf"(?:^|[{{,\s])[\"']?{key}[\"']?\s*[:=]\s*(String\.raw)?(?=[\"'`])", given)
    text = SCRIPT_TEXT.match(given, found.end()) if found else None
    return "" if text is None else text[0][1:-1] if found[1] else _script_text(text[0])


def _script_action(script: str) -> str:
    """What a script does, in words: its last call that says something. "" for one that calls no tool, or waits."""
    script = _without_remarks(script)
    for name, given in reversed(_script_calls(script)):
        if name == "write_stdin":  # waits for a command begun before
            continue
        if name == "exec_command":
            act = command_words(_script_value(given, "cmd") or _script_value(script, "cmd"))
        elif name == "apply_patch":
            texts = [_script_text(text) for text in SCRIPT_TEXT.findall(script)]
            act = _tool_action(name, next((text for text in texts if PATCHED.search(text)), ""))
        else:
            act = _tool_action(name, {"to": _script_value(given, "to")})
        if act:
            return act
    return ""


def _script_seconds(script: str) -> tuple[float, int] | None:
    """The longest a script's calls run before all are back, by themselves, and how many they are: a command is back
    by its yield_time_ms even while it still runs, a patch and the bus's tools at once. None where that is not known
    (another tool, a loop) or it asks for nothing."""
    script = _without_remarks(script)
    calls = _script_calls(script)
    if SCRIPT_REPEATS.search(SCRIPT_TEXT.sub("", script)) or all(name == "write_stdin" for name, _ in calls):
        return None
    most = 0.0
    for name, given in calls:
        if name in ("exec_command", "write_stdin"):
            said = SCRIPT_YIELD.search(SCRIPT_TEXT.sub(lambda text: text[0] if text[0][1:-1] == "yield_time_ms" else "''", given))
            if said and not said[1]:
                return None
            most += int(said[1]) / 1000 if said else YIELDS
        elif name not in AT_ONCE:
            return None
    return most, len(calls)


def _output_text(payload: dict) -> str:
    """The beginning of a call's result: a text, or parts with one each."""
    output = payload.get("output")
    if isinstance(output, list):
        output = next((part.get("text") for part in output if isinstance(part, dict)), "")
    return output if isinstance(output, str) else ""


class _Scripts:
    """The scripts of this turn that still run, and by when each had to be over (Session.due). Codex writes nothing
    when it stops to ask for your OK: a call not back long after it had to be is the only sign its file holds."""

    def __init__(self) -> None:
        self.policy: object = ""  # approval_policy: "never" asks nothing
        self.reviewer: object = ""  # approvals_reviewer: a model may answer in your place
        self.running: dict[str, tuple[datetime, float, int]] = {}  # call id, then its cell -> since when, how long, calls
        self.waits: dict[str, str] = {}  # a wait's call id -> the cell it waits for

    def settings(self, payload: dict) -> None:
        self.policy = payload.get("approval_policy", self.policy)
        self.reviewer = payload.get("approvals_reviewer", self.reviewer)

    def called(self, payload: dict, at: datetime | None) -> None:
        name, call = payload.get("name"), str(payload.get("call_id"))
        if name == SCRIPT and at is not None and isinstance(payload.get("input"), str):
            if known := _script_seconds(payload["input"]):
                self.running[call] = (at, *known)
        elif name == SCRIPT_WAIT and isinstance(given := _arguments(payload), dict):
            self.waits[call] = str(given.get("cell_id"))

    def back(self, payload: dict) -> bool:
        """A result came: whether what it is of is over (a script may go on after it)."""
        call = str(payload.get("call_id"))
        began = self.running.pop(self.waits.pop(call, call), None)
        cell = STILL_RUNS.match(_output_text(payload))
        if began and cell:
            self.running[cell[1]] = began
        return cell is None

    def done(self, at: datetime | None) -> None:
        """One of a script's calls is over, and its next one begins now. After its last one, or where several scripts
        run and nothing says whose it was, there is nothing left to go by."""
        if len(self.running) == 1 and at is not None:
            [(call, (_, seconds, calls))] = self.running.items()
            self.running = {call: (at, seconds, calls - 1)} if calls > 1 else {}
        else:
            self.running = {}

    def clear(self) -> None:
        self.running.clear()
        self.waits.clear()

    def due(self) -> datetime | None:
        if self.policy == "never" or self.reviewer not in (None, "", "user"):
            return None
        return min((at + timedelta(seconds=seconds + SLOW) for at, seconds, _ in self.running.values()), default=None)


def _went_well(payload: dict) -> bool:
    """Whether a command's result says that it ended, and with no error."""
    code = EXITED.search(_output_text(payload).partition("Output:")[0])
    return code is not None and code[1] == "0"


def _commit_ended(done: dict, at: datetime | None) -> datetime | None:
    """When a command that is over began, if it made a commit and says that nothing went wrong."""
    if at is None or done.get("exit_code") != 0 or not commits(_cmd_text(done.get("command"))):
        return None
    long = done.get("duration") if isinstance(done.get("duration"), dict) else {}
    return at - timedelta(seconds=_count(long.get("secs")) + _count(long.get("nanos")) / 1e9)


ITEMS = ("CommandExecution", "McpToolCall", "FileChange")  # the items of calls that are over


def _item_done(item: dict) -> tuple[str, list[str]]:
    """A call that is over, as newer Codex writes it (item_completed): what it did in words, and the files it changed."""
    kind = item.get("type")
    if kind == "CommandExecution":
        return _event_action("exec_command_begin", item), []
    if kind == "McpToolCall":
        return _tool_action(str(item.get("tool") or ""), item.get("arguments")), []
    if kind == "FileChange":
        changes = item.get("changes") if isinstance(item.get("changes"), dict) else {}
        made = [path for path in changes if path] if item.get("status") in (None, "completed") else []
        return _event_action("patch_apply_begin", item), made
    return "", []


def _event_action(kind: str, payload: dict) -> str:
    """Compact live action label from a Codex event_msg begin/approval event."""
    if kind in ("exec_command_begin", "exec_approval_request"):
        cmd = _cmd_text(payload.get("command") or payload.get("parsed_cmd") or payload.get("cmd"))
        return command_words(cmd)
    if kind in ("patch_apply_begin", "apply_patch_approval_request"):
        changes = payload.get("changes")
        if isinstance(changes, dict) and changes:
            first_path = next(iter(changes.keys()), "")
            leaf = _path_leaf(str(first_path))
            return f"Edit {leaf}" if leaf else "Editing"
        text = str(payload.get("patch") or payload.get("input") or "")
        match = PATCHED.search(text)
        leaf = _path_leaf(match.group(1)) if match else ""
        return f"Edit {leaf}" if leaf else "Editing"
    if kind == "mcp_tool_call_begin":
        inv = payload.get("invocation") if isinstance(payload.get("invocation"), dict) else {}
        tool = str(inv.get("tool") or payload.get("tool") or payload.get("name") or "")
        args = inv.get("arguments") if inv else payload.get("arguments")
        return _tool_action(tool, args)
    if kind == "web_search_begin":
        q = str(payload.get("query") or "")
        return _shorten(f"Web {q}", ACTION_MOST) if q else "Browsing"
    return ""


def _arguments(payload: dict) -> object:
    """A function call's arguments: Codex writes them as JSON in a string."""
    try:
        return json.loads(payload.get("arguments") or "")
    except (TypeError, ValueError):
        return None


def _read_tail(records: list[dict], session: Session) -> None:
    status = Status.UNKNOWN
    worked = False  # anything happened since the last prompt
    files: dict[str, None] = {}
    live_state = ""
    last_action = ""
    turn_over = False
    latest_rate_limits: dict | None = None
    said = ""  # its last reply, as written
    answers: list[list] = []  # Session.answers
    dialogs: dict[str, list[str]] = {}  # the questions of a dialog with no answer yet, by its call's id
    left, ends = [], None  # the notes it left you (asks.rows); its last reply's own key, time and words
    calls: set[str] = set()  # tool calls that still run: their ids
    asking: dict[str, list[str]] = {}  # questions put to you with no answer yet: call id -> each one's words
    stood, since = ("", False), None  # how it stood after the record before (its state, whether it asks), and when that began
    before: dict = {}
    scripts = _Scripts()
    settled: datetime | None = None
    committing: dict[str, datetime | None] = {}  # git commits with no result yet: call id -> begun
    for record in [*records, {}]:  # one more, for how it stands after the last
        if (live_state, bool(asking)) != stood:
            stood, since = (live_state, bool(asking)), _stamp(before.get("timestamp"))
        before = record
        payload = record.get("payload")
        if not isinstance(payload, dict):
            continue
        rtype = record.get("type")
        if rtype == "response_item":
            pkind = payload.get("type")
            pname = str(payload.get("name") or "")
            if pkind in ("function_call", "custom_tool_call"):
                calls.add(str(payload.get("call_id")))
                scripts.called(payload, _stamp(record.get("timestamp")))
            elif pkind in ("function_call_output", "custom_tool_call_output"):
                calls.discard(str(payload.get("call_id")))
                if scripts.back(payload):
                    settled = _stamp(record.get("timestamp")) or settled
                begun = committing.pop(str(payload.get("call_id")), None)
                if begun is not None and _went_well(payload):
                    session.committed = begun
            if pkind == "function_call_output":
                asking.pop(str(payload.get("call_id")), None)
                back = payload.get("output") if isinstance(payload.get("output"), str) else json.dumps(payload.get("output"), ensure_ascii=False)
                put = dialogs.pop(str(payload.get("call_id")), None)
                if at := _stamp(record.get("timestamp")):
                    key = f"{session.session_id}:{record['timestamp']}"
                    if put is not None:
                        answers += asks.result_rows(key, at.timestamp(), put, back)
                    elif asks.FROM_INBOX in back:
                        answers += asks.said_rows(key, at.timestamp(), back)
            elif pkind == "function_call" and (asked := questions_asked(pname, _arguments(payload))):
                asking[str(payload.get("call_id"))] = asked
                dialogs[str(payload.get("call_id"))] = dialog_questions(_arguments(payload))
            elif (pkind == "function_call" and pname in SHELLS and isinstance(given := _arguments(payload), dict)
                    and commits(_cmd_text(given.get("command") or given.get("cmd")))):
                committing[str(payload.get("call_id"))] = _stamp(record.get("timestamp"))
            if pname == "apply_patch":
                text = payload.get("input") or payload.get("arguments") or ""
                for target in PATCHED.findall(text if isinstance(text, str) else ""):
                    files.pop(target, None)
                    files[target] = None
            if pkind in ("function_call", "custom_tool_call") and pname:
                given = payload.get("input") or payload.get("arguments")
                if pkind == "custom_tool_call" and pname == SCRIPT:
                    act = _script_action(str(given or ""))
                elif pname == SCRIPT_WAIT and str(payload.get("call_id")) in scripts.waits:
                    act = ""  # still at what the script does
                else:
                    act = _tool_action(pname, given)
                if act:
                    last_action = act
                live_state = "busy"
                turn_over = False
                worked = True
                if status is Status.UNANSWERED:
                    status = Status.CUT_OFF
            continue
        if rtype == "turn_context":  # each turn says its model and effort
            _settings(payload, session)
            scripts.settings(payload)
            continue
        if rtype != "event_msg":
            continue
        kind = str(payload.get("type") or "")
        if kind == "thread_settings_applied":  # ...and so does a change made in the middle of one
            changed_to = payload.get("thread_settings")
            for settings in (payload, changed_to if isinstance(changed_to, dict) else {}):
                _settings(settings, session)
                scripts.settings(settings)
            continue
        if kind == "token_count":  # after each reply: how much it was sent with, in how big a window
            _tokens(payload, session)
            rl = payload.get("rate_limits")
            if isinstance(rl, dict):
                latest_rate_limits = rl
            continue
        message = _message(record)
        if (message and message[0] == "user") or kind in ("task_started", "task_complete", "turn_aborted",
                                                              "error", "stream_error"):
            calls.clear()
            scripts.clear()
            settled = _stamp(record.get("timestamp")) or settled
        if (message and message[0] == "user") or kind in ("task_complete", "turn_aborted"):
            asking.clear()
        if kind in CALL_EVENTS:
            (calls.add if kind.endswith("_begin") else calls.discard)(str(payload.get("call_id")))
        if message and message[0] == "user":
            _asked(session, message[1], _with_picture(record), at := _stamp(record.get("timestamp")))
            if at:
                answers += asks.said_rows(f"{session.session_id}:{record['timestamp']}", at.timestamp(), message[1], ends[2] if ends else "")
            status, worked = Status.UNANSWERED, False
            live_state, turn_over, last_action = "busy", False, ""
        elif kind == "task_started":
            status = Status.UNANSWERED if not worked else Status.CUT_OFF
            live_state, turn_over = "busy", False
        elif kind in APPROVAL_EVENTS:
            worked = True
            live_state, turn_over = "permission", False
            act = _event_action(kind, payload)
            if act:
                last_action = act
            if status is Status.UNANSWERED:
                status = Status.CUT_OFF
        elif kind == "request_user_input":
            worked = True
            live_state, turn_over = "waiting", False
            if status is Status.UNANSWERED:
                status = Status.CUT_OFF
        elif message or kind in WORK:
            worked = True
            if kind in BUSY_EVENTS:
                live_state, turn_over = "busy", False
                act = _event_action(kind, payload)
                if act:
                    last_action = act
            elif isinstance(item := payload.get("item"), dict) and item.get("type") in ITEMS:
                act, changed = _item_done(item)
                last_action = act or last_action
                settled = _stamp(record.get("timestamp")) or settled
                scripts.done(_stamp(record.get("timestamp")))
                if item.get("type") == "CommandExecution":
                    session.committed = _commit_ended(item, _stamp(record.get("timestamp"))) or session.committed
                for target in changed:
                    files.pop(target, None)
                    files[target] = None
            elif kind in ("exec_command_end", "patch_apply_end", "mcp_tool_call_end", "web_search_end"):
                live_state, turn_over = "busy", False
                if kind == "exec_command_end":
                    session.committed = _commit_ended(payload, _stamp(record.get("timestamp"))) or session.committed
            if kind == "patch_apply_begin" and isinstance(payload.get("changes"), dict):
                for target in payload["changes"]:
                    if isinstance(target, str) and target:
                        files.pop(target, None)
                        files[target] = None
            if message and message[1]:
                said = message[1]
                session.last_reply = _shorten(asks.rest(said), 500) or session.last_reply
                if message[0] == "assistant" and (at := _stamp(record.get("timestamp"))):
                    ends = (f"{session.session_id}:{record['timestamp']}", at.timestamp(), said)
                    left += asks.rows(*ends)
                    answers += asks.settled_rows(*ends)
            if status is Status.UNANSWERED:
                status = Status.CUT_OFF  # working on it, and nothing says it finished
        elif kind == "task_complete":
            status = Status.DONE
            live_state, turn_over, last_action = "idle", True, ""
            if payload.get("last_agent_message"):
                said = str(payload["last_agent_message"])
                session.last_reply = _shorten(asks.rest(said), 500) or session.last_reply
        elif kind == "turn_aborted":
            status = Status.STOPPED
            live_state, turn_over, last_action = "idle", True, ""
        elif kind in ("error", "stream_error"):
            err_msg = str(payload.get("message") or payload.get("error") or "")
            if LIMIT_WORDS.search(err_msg):
                status = Status.LIMIT
                session.resets = _resets_from_rate_limits(latest_rate_limits)
            else:
                status = Status.ERROR
            live_state, turn_over, last_action = "idle", True, ""
    session.status = status
    session.live_state = live_state
    session.since = since if live_state != "busy" or asking else None  # at work: the record that began it may be further up
    session.last_action = last_action
    session.closing = closing_words(asks.rest(said))
    session.turn_over = turn_over
    session.for_you = [*left[-asks.ROWS:], *(asks.last_row(*ends) if ends and status is Status.DONE else ())]
    session.answers = answers[-asks.ROWS:]
    session.calling = bool(calls)
    session.due = scripts.due() if live_state == "busy" and not asking else None
    session.settled = settled
    session.asked = question_words([words for asked in asking.values() for words in asked])
    if status is Status.LIMIT and session.resets is None and latest_rate_limits is not None:
        session.resets = _resets_from_rate_limits(latest_rate_limits)
    root = path_of(session.cwd)
    session.files = _relative([str(root / f) for f in reversed(files)], session.cwd)[:8]  # an absolute one stays as it is


def _windows_codexes() -> frozenset[int]:
    """The pids of the codex.exe processes running (winprocs); empty where they cannot be listed."""
    from . import winprocs

    try:
        return frozenset(winprocs.pids(CODEX_EXE) or ())
    except (OSError, ValueError, AttributeError):
        return frozenset()


def _live_codex_processes() -> tuple[bool, frozenset[str]]:
    """Return (any_codex_running, explicit_resumed_session_ids) using standard OS process inspection.
    Cached briefly so 2-second dashboard polls add near-zero overhead."""
    global _proc_cache
    now = time.monotonic()
    if now - _proc_cache[0] < _PROC_CACHE_TTL:
        return _proc_cache[1]
    has_proc = False
    ids: set[str] = set()
    uuid_pat = re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.IGNORECASE)
    try:
        if sys.platform == "win32":
            has_proc = bool(_windows_codexes())
        elif sys.platform.startswith("linux") and Path("/proc").is_dir():
            for pdir in Path("/proc").iterdir():
                if not pdir.name.isdigit():
                    continue
                try:
                    raw = (pdir / "cmdline").read_bytes()
                except OSError:
                    continue
                if b"codex" not in raw.lower():
                    continue
                parts = [p.decode("utf-8", "ignore") for p in raw.split(b"\x00") if p]
                if not parts:
                    continue
                exe_name = _path_leaf(parts[0]).lower()
                second = _path_leaf(parts[1]).lower() if len(parts) > 1 else ""
                if exe_name in ("codex", "codex-cli") or (exe_name in ("node", "nodejs") and "codex" in second):
                    has_proc = True
                    for m in uuid_pat.findall(" ".join(parts)):
                        ids.add(m.lower())
        else:
            res = subprocess.run(["ps", "-axo", "args="], capture_output=True, text=True, timeout=2, check=False)
            for row in (res.stdout or "").splitlines():
                low = row.lower()
                if "codex" not in low:
                    continue
                tokens = row.split()
                if not tokens:
                    continue
                exe_name = _path_leaf(tokens[0]).lower()
                second = _path_leaf(tokens[1]).lower() if len(tokens) > 1 else ""
                if exe_name in ("codex", "codex-cli") or (exe_name in ("node", "nodejs") and "codex" in second):
                    has_proc = True
                    for m in uuid_pat.findall(row):
                        ids.add(m.lower())
    except (OSError, subprocess.SubprocessError):
        pass
    result = (has_proc, frozenset(ids))
    _proc_cache = (now, result)
    return result


def rollouts(days: float) -> list[Path]:
    cutoff = (datetime.now() - timedelta(days=days)).timestamp()
    found = []
    for path in _glob(home() / "sessions", "*/*/*/rollout-*.jsonl") + _glob(home() / "sessions", f"*/*/*/rollout-*.jsonl{ZST}"):
        try:
            if path.stat().st_mtime >= cutoff:
                found.append(path)
        except OSError:
            continue
    return found


HELD_FOR = 30.0  # seconds an answer on who has a rollout open is kept: asking takes some 30 ms
_held: dict[str, tuple[float, frozenset[int], bool | None]] = {}  # rollout -> (asked at, the codexes then, held)


def _held_open(path: Path, codexes: frozenset[int]) -> bool | None:
    """Whether a Codex running now has this rollout open: Codex keeps the one it writes open for as long
    as its session. None where that cannot be told (not Windows, or a window's own thread)."""
    from . import winprocs

    if not codexes:
        return None
    kept = _held.get(str(path))
    if kept is not None and kept[1] == codexes and time.monotonic() - kept[0] < HELD_FOR:
        return kept[2]
    if not winprocs.may_wait():
        return None
    found = winprocs.holders(path)
    held = None if found is None else bool(found & codexes)
    if len(_held) >= 256:
        _held.clear()
    _held[str(path)] = (time.monotonic(), codexes, held)
    return held


def _mark_open(session: Session, resumed: frozenset[str], codexes: frozenset[int], now: datetime) -> None:
    """While a Codex runs, whether this is one it has open, put on the session: named on a command line, its
    rollout held open, or at work and written to a moment ago."""
    if session.exit is Exit.RUNNING:
        return
    age = (now - session.last_active).total_seconds() if session.last_active else 9999.0
    if (session.session_id.lower() in resumed
            or (-5.0 <= age <= LIVE_ACTIVE_SECONDS and session.live_state in ("busy", "permission", "waiting"))
            or (session.path is not None and _held_open(session.path, codexes))):
        session.exit = Exit.RUNNING
        session.live_state = session.live_state or "idle"
        if session.live_state == "busy" and not session.asked:
            _mark_asking(session, now)


def _mark_asking(session: Session, now: datetime) -> None:
    """One that asks for your OK, marked so: its hook said it, where you have that (codexhooks), else its call is not
    back in time."""
    from . import codexhooks

    noted = codexhooks.asked(session.session_id)
    if noted is not None and (session.settled is None or noted.at >= session.settled):
        session.live_state, session.since = "permission", noted.at
        session.last_action = noted.what or session.last_action
    elif session.due is not None and now >= session.due:
        session.live_state, session.since = "permission", session.due


def at_work(session_id: str) -> bool:
    """Whether a turn of this session runs, by its rollout. False where there is none to read."""
    found = _glob(home() / "sessions", f"*/*/*/rollout-*{session_id}.jsonl") if session_id else []
    session = read(max(found)) if found else None
    return session is not None and session.live_state in ("busy", "permission", "waiting")


def find(days: float = 14) -> list[Session]:
    sessions = _read_cached(rollouts(days), read)
    if not sessions:
        return sessions
    has_proc, resumed_ids = _live_codex_processes()
    if not has_proc:
        return sessions
    now, codexes = datetime.now(), _windows_codexes()
    since = _oldest_start(codexes)
    for session in sessions:
        written = session.last_active is None or since is None or session.last_active >= since
        _mark_open(session, resumed_ids, codexes if written else frozenset(), now)
    return sessions


def _oldest_start(codexes: frozenset[int]) -> datetime | None:
    """When the first of these processes began (a little before, for the clocks), None where that is not
    known: a rollout none of them wrote to since is not asked about."""
    from . import actor

    starts = []
    for pid in codexes:
        found = actor.process(pid)
        try:
            starts.append(datetime.fromtimestamp(int(found[0]) / 10_000_000 - 11_644_473_600))
        except (TypeError, ValueError, OverflowError, OSError):
            return None
    return min(starts) - timedelta(seconds=5) if starts else None


def _today() -> list[Path]:
    """The rollouts begun today or yesterday: a new session's is one of them."""
    found: list[Path] = []
    for day in (datetime.now(), datetime.now() - timedelta(days=1)):
        found += _glob(home() / "sessions" / f"{day:%Y}" / f"{day:%m}" / f"{day:%d}", "rollout-*.jsonl")
    return found


def live_updates(known: dict[str, Session]) -> dict[str, Session]:
    """For a live poll: session id -> the Codex sessions among `known` that changed (written to, opened,
    closed), plus new ones. With no Codex running and none shown open, nothing is read."""
    mine = {sid: s for sid, s in known.items() if s.cli == "codex"}
    if not mine:
        from . import clis

        if "codex" not in clis.enabled():
            return {}
    has_proc, resumed = _live_codex_processes()
    if not has_proc and not any(s.exit is Exit.RUNNING for s in mine.values()):
        return {}
    codexes = _windows_codexes() if has_proc else frozenset()
    now = datetime.now()
    since = _oldest_start(codexes) or now - timedelta(seconds=LIVE_ACTIVE_SECONDS)
    paths = {s.path: s for s in mine.values() if s.path is not None}
    if has_proc:
        paths |= {path: None for path in _today() if path not in paths}
    changed: dict[str, Session] = {}
    for path, old in paths.items():
        try:
            stat = path.stat()
        except OSError:
            continue
        written = datetime.fromtimestamp(stat.st_mtime)
        named = old is not None and old.session_id.lower() in resumed
        if not (old is None or old.size != stat.st_size or old.exit is Exit.RUNNING or named
                or (has_proc and written >= since)):
            continue  # as it was, and nobody can have it open
        fresh = _read_again(path, (stat.st_mtime_ns, stat.st_size))
        if fresh is None or (old is None and fresh.entrypoint not in ("", "cli")):
            continue
        if has_proc:
            _mark_open(fresh, resumed, codexes, now)
        if old is not None and (old.live_state, fresh.live_state) == ("resting", "idle"):
            fresh.live_state = "resting"  # store.rest's word for a team member's idle
        if old is None or fresh != old:
            changed[fresh.session_id] = fresh
    for path in _read_last.keys() - paths.keys():
        del _read_last[path]
    return changed


_read_last: dict[Path, tuple[tuple[int, int], Session | None]] = {}  # those the last poll looked at -> as last read


def _read_again(path: Path, sig: tuple[int, int]) -> Session | None:
    """A rollout as it is now, a copy to mark: read only when it was written to since."""
    hit = _read_last.get(path)
    if hit is None or hit[0] != sig:
        hit = _read_last[path] = (sig, read(path))
    return replace(hit[1], files=list(hit[1].files)) if hit[1] is not None else None


def digest(session: Session) -> str:
    """Your prompts and Codex's last replies, for an AI summary."""
    prompts: list[str] = []
    replies: list[str] = []
    opened, _ = _opened(session.path)
    with io.TextIOWrapper(opened, encoding="utf-8", errors="replace") as f:
        for line in f:
            if '"event_msg"' not in line:
                continue
            try:
                record = json.loads(line)
            except ValueError:
                continue
            message = _message(record)
            if not message or not message[1]:
                continue
            role, text = message
            if role == "user":
                prompts.append(_shorten(text, 300))
            else:
                replies.append(_shorten(text, 600))
    parts = [f"Folder: {session.cwd}", "Your messages:", *(f"- {p}" for p in prompts[-40:])]
    parts += ["Codex's last replies:", *(f"- {r}" for r in replies[-3:])]
    if session.files:
        parts.append("Files edited: " + ", ".join(session.files))
    return "\n".join(parts)
