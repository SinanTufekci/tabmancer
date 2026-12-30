"""Antigravity CLI (agy) sessions, from its conversation index and JSONL transcripts.

agy keeps an index of its conversations in
~/.gemini/antigravity-cli/conversation_summaries.db (SQLite): title, folder, times and
run state. Newer agy builds also write a compact JSONL transcript at
~/.gemini/antigravity-cli/brain/<conversation-id>/.system_generated/logs/transcript.jsonl
with prompts, model names, token counts and tool calls. Both are opened read-only and
never written.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable, Iterable
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import BinaryIO
from urllib.parse import unquote, urlparse

from . import agystatus, asks, clis, teambus
from .config import kept_json, locked, read_json, tries_here, write_json
from .sessions import (
    ACTION_MOST,
    Exit,
    Session,
    Status,
    _shorten,
    closing_words,
    command_beside,
    command_words,
    commits,
    dialog_questions,
    keep_warm_seconds,
    letters,
    question_words,
    questions_asked,
)

INDEX = "conversation_summaries.db"
USER_REQUEST = re.compile(r"<USER_REQUEST>\s*(.*?)\s*</USER_REQUEST>", re.DOTALL)
TEAM_TAG = re.compile(r"\[tabmancer:([a-z0-9][a-z0-9-]*)\]", re.IGNORECASE)
EDIT_TOOLS = {"edit_file", "write_file", "multi_replace_file_content", "replace_file_content", "write_to_file"}

_transcript_cache: dict[str, tuple[tuple[int, int], dict]] = {}  # path -> ((mtime_ns, size), parsed)


def home() -> Path:
    return Path.home() / ".gemini" / "antigravity-cli"


def transcript_path(session_id: str) -> Path:
    return home() / "brain" / session_id / ".system_generated" / "logs" / "transcript.jsonl"


def _when(value) -> datetime | None:
    """'2026-10-16 11:57:27.4323262+00:00' -> local time; Go writes 7 digits of fraction."""
    if not isinstance(value, str) or not value:
        return None
    text = value.strip().replace("T", " ")
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    zone = ""
    for sign in ("+", "-"):
        cut = text.rfind(sign)
        if cut > 10:
            text, zone = text[:cut], text[cut:]
            break
    if "." in text:
        whole, fraction = text.split(".", 1)
        text = f"{whole}.{fraction[:6]}"
    try:
        moment = datetime.fromisoformat(text + zone)
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    if moment.year < 1980:
        return None  # Go's zero time: never set
    try:
        return moment.astimezone().replace(tzinfo=None)
    except (OverflowError, OSError, ValueError):
        return None


def _uri_folder(uri: object) -> str:
    if not isinstance(uri, str) or not uri.startswith("file:"):
        return ""
    path = unquote(urlparse(uri).path)
    if len(path) > 2 and path[0] == "/" and path[2] == ":":  # /C:/Users -> C:/Users
        path = path[1:]
    return str(Path(path))


def _key(folder: str) -> str:
    return os.path.normcase(os.path.normpath(folder)).rstrip("\\/")


def _bus_roots() -> list[str]:
    """Every place teambus.bus_root() puts team buses, as _key gives them, without making any (bus_root
    makes its folder on Linux and macOS)."""
    temp = Path(tempfile.gettempdir())
    places = [temp / teambus.BUS_FOLDER, Path.home() / ".cache" / teambus.BUS_FOLDER,
              Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "tabmancer" / "bus"]
    if hasattr(os, "getuid"):
        places.append(temp / f"{teambus.BUS_FOLDER}-{os.getuid()}")
    if os.environ.get(teambus.BUS_ENV):
        places.append(Path(os.environ[teambus.BUS_ENV]))
    return [_key(str(place)) for place in places]


def _inside(folder: str, roots: list[str]) -> bool:
    here = _key(folder)
    return any(here == root or here.startswith(root + os.sep) for root in roots)


def _folder(uris) -> str:
    """The conversation's folder: the first of its workspace folders that is not a team bus's. A team
    member's agy has its team's bus folder added (--add-dir), and agy lists that before the project."""
    try:
        found = json.loads(uris) if isinstance(uris, str) and uris else []
    except (ValueError, TypeError):
        return ""
    folders = [_uri_folder(uri) for uri in found] if isinstance(found, list) else []
    if not folders or not folders[0]:
        return ""
    roots = _bus_roots()
    return next((folder for folder in folders if folder and not _inside(folder, roots)), folders[0])


def lineage(rows: list[dict] | None = None) -> dict[str, tuple[str, str]]:
    """Per conversation id: (the conversation it belongs to, its folder). A nested conversation (a
    subagent another one started) belongs to the one that started it, as a Claude subagent does, and
    has its folder; one whose parent the index does not hold stands for itself."""
    rows = _rows() if rows is None else rows
    by_id = {str(row.get("conversation_id") or ""): row for row in rows}
    by_id.pop("", None)
    found: dict[str, tuple[str, str]] = {}
    for sid, row in by_id.items():
        top = sid
        for _ in range(len(by_id)):  # a parent loop in the index ends here
            parent = str(by_id[top].get("parent_conversation_id") or "")
            if not parent or parent not in by_id or parent == top:
                break
            top = parent
        found[sid] = (top, _folder(by_id[top].get("workspace_uris")) or _folder(row.get("workspace_uris")))
    return found


def _clean_user_text(raw: str) -> str:
    """Extract the user's own message from agy's <USER_REQUEST>...</USER_REQUEST> wrapper."""
    found = USER_REQUEST.search(raw)
    return found.group(1).strip() if found else raw.strip()


def _with_picture(record: dict) -> bool:
    """Whether a message of yours came with a picture: agy lists what was sent along with it, each by its type."""
    media = record.get("media") if isinstance(record.get("media"), list) else []
    return any(isinstance(m, dict) and str(m.get("mime_type") or "").startswith("image/") for m in media)


def _of_prompt(meta: dict) -> dict:
    """What a Session holds of your last prompt beside its words."""
    return {"prompt_picture": bool(meta.get("picture")), "prompt_letters": letters(str(meta.get("last_prompt") or "")),
            "prompt_at": meta.get("asked_at")}


def team_tag(text: str) -> str:
    """Session name embedded in an agy team member's first prompt ('[tabmancer:shop-ui]'), or ''."""
    found = TEAM_TAG.search(text or "")
    return found.group(1).lower() if found else ""


def _parse_arg_string(value: object) -> str:
    """agy logs tool_call args as JSON-encoded strings (e.g. '\"C:/foo/bar.py\"')."""
    if not isinstance(value, str):
        return ""
    if len(value) >= 2 and value[0] == '"' and value[-1] == '"':
        try:
            decoded = json.loads(value)
            if isinstance(decoded, str):
                return decoded
        except ValueError:
            pass
    return value


# A command agy runs in the background is one line in the transcript when it starts ("Tool is running as a
# background task with task id: <conversation>/task-N", GENERIC or RUN_COMMAND, with its command as the task
# description) and one when it ends: a SYSTEM_MESSAGE ("Task id ... finished with result", or "was canceled")
# or, when the model cancels it, a GENERIC line ('Task "..." cancelled.'). A start with no end is still running
# (or was, in an agy that has since gone: background_work leaves those out).
EXITED = re.compile(r"^[ \t]*(?:Command exited with code|The command (?:exited with code|failed with exit code:)) (-?\d+)"
                    r"|^[ \t]*The command completed successfully", re.MULTILINE)  # above a command's output
TASK_START = re.compile(r"running as a background task with task id: (\S+)\s*\nTask Description: ([^\n]*)")
TASK_END = re.compile(r'Task id "([^"]+)" (?:finished with|was canceled)')
TASK_CANCELLED = re.compile(r'Task "([^"]+)" cancelled')
TASK_RECORDS = ("GENERIC", "RUN_COMMAND", "SYSTEM_MESSAGE")


def _note_task(tasks: dict[str, tuple[datetime | None, str]], rtype: str, content: str, when: datetime | None,
               listens: dict[str, tuple[datetime | None, str]]) -> None:
    """One transcript record's word on the background commands: one started, or one ended. listens: the team bus's
    listens, kept apart as they are no work."""
    if rtype == "SYSTEM_MESSAGE":
        for found in TASK_END.finditer(content):
            tasks.pop(found.group(1), None)
            listens.pop(found.group(1), None)
        return
    started = TASK_START.search(content)
    if started:
        desc = started.group(2).strip()
        if _is_bus_listen(desc):
            listens[started.group(1)] = (when, "listen")
            return
        if keep_warm_seconds(desc) is not None:
            return
        tasks[started.group(1)] = (when, _shorten(desc, 60))
        return
    for found in TASK_CANCELLED.finditer(content):
        tasks.pop(found.group(1), None)
        listens.pop(found.group(1), None)


class _Transcript:
    """A transcript.jsonl read as far as it was written: agy only adds lines to it, so each read goes on
    from where the last one stopped. One that was cut short or written anew is read from its start."""

    TAIL = 64  # bytes before the stop that must still be there, or it is another file by now

    def __init__(self) -> None:
        self.stop = 0  # bytes read, always at the end of a record
        self.tail = b""
        self.info: dict = {"started": None, "model": "", "context": 0, "first_prompt": "", "last_prompt": "",
                           "last_reply": "", "tag": "", "committed": None, "picture": False, "asked_at": None, "left": [],
                           "answers": []}
        self.tasks: dict[str, tuple[datetime | None, str]] = {}
        self.listens: dict[str, tuple[datetime | None, str]] = {}
        self.files: list[str] = []
        self.events: list[dict] = []
        self.last_type = ""
        self.last_status = ""
        self.last_had_tools = False
        self.calls: list[dict] = []  # the last reply's tool calls, and how many of them have their result
        self.results = 0
        self.replied: datetime | None = None  # when that reply was written
        self.last_at: datetime | None = None  # when the last record was written
        self.ends: tuple[str, float, str] | None = None  # the last reply: its time as written, and in seconds, its words

    def goes_on(self, file: BinaryIO, size: int) -> bool:
        """Whether this file is the one read before, with nothing taken away."""
        if size < self.stop:
            return False
        file.seek(self.stop - len(self.tail))
        return file.read(len(self.tail)) == self.tail

    def read(self, file: BinaryIO) -> None:
        file.seek(self.stop)
        for line in file:
            whole = line.endswith(b"\n")
            try:
                record = json.loads(line.decode("utf-8", errors="replace")) if line.strip() else None
            except ValueError:
                if not whole:
                    return  # still being written: the next read takes it
                record = None
            self.stop += len(line)
            self.tail = (self.tail + line)[-self.TAIL:]
            if isinstance(record, dict):
                self.take(record)

    def take(self, record: dict) -> None:
        info = self.info
        when = self.last_at = _when(record.get("created_at"))
        if info["started"] is None and when is not None:
            info["started"] = when
        rtype = str(record.get("type") or "")
        self.last_type, self.last_status = rtype, str(record.get("status") or "")
        if rtype in TASK_RECORDS:
            _note_task(self.tasks, rtype, str(record.get("content") or ""), when, self.listens)
        if rtype in RESULT_RECORDS:
            if self.committed(str(record.get("content") or "")):
                info["committed"] = self.replied
            self.heard(record, when)
            self.results += 1
        elif rtype == "USER_INPUT":
            self.calls, self.results = [], 0  # what was cut off never gets its result
            if record.get("source") == "USER_EXPLICIT":
                text = _clean_user_text(str(record.get("content") or ""))
                if text:
                    info["first_prompt"] = info["first_prompt"] or text
                    info["tag"] = info["tag"] or team_tag(text)
                    info["last_prompt"] = text
                    if when:
                        self.answered(asks.said_rows(str(record.get("created_at")), when.timestamp(), text, self.ends[2] if self.ends else ""))
                    info["picture"], info["asked_at"] = _with_picture(record), when
                    self.events.append({"kind": "you", "at": when or datetime.now(), "text": text, "picture": info["picture"]})
        elif rtype == "PLANNER_RESPONSE":
            info["model"] = str(record.get("model") or "") or info["model"]
            used = int(record.get("input_tokens") or 0) + int(record.get("cache_read_tokens") or 0)
            if used > 0:
                info["context"] = used
            said = str(record.get("content") or "").strip()
            info["last_reply"] = asks.rest(said) or info["last_reply"]
            self.ends = (str(record.get("created_at")), when.timestamp(), said) if said and when else None
            if self.ends:
                info["left"] = [*info["left"], *asks.rows(*self.ends)][-asks.ROWS:]
                self.answered(asks.settled_rows(*self.ends))
            calls = record.get("tool_calls") if isinstance(record.get("tool_calls"), list) else []
            self.last_had_tools = bool(calls)
            self.calls, self.results, self.replied = [call if isinstance(call, dict) else {} for call in calls], 0, when
            for call in self.calls:
                if str(call.get("name") or "") in EDIT_TOOLS:
                    args = call.get("args") if isinstance(call.get("args"), dict) else {}
                    target = _parse_arg_string(args.get("Path") or args.get("TargetFile") or args.get("path"))
                    if target and target not in self.files:
                        self.files.append(target)

    def answered(self, rows: list[list]) -> None:
        if rows:
            self.info["answers"] = [*self.info["answers"], *rows][-asks.ROWS:]

    def heard(self, record: dict, when: datetime | None) -> None:
        """The result of the call at work: your answer to its question, or a message of the inbox's off the team's bus."""
        content, key = str(record.get("content") or ""), str(record.get("created_at"))
        if when is None:
            return
        if asks.FROM_INBOX in content:
            self.answered(asks.said_rows(key, when.timestamp(), content))
        elif self.asked():
            self.answered(asks.result_rows(key, when.timestamp(), dialog_questions(self.question()), content))

    def committed(self, result: str) -> bool:
        """Whether this result of the call at work is of a git commit that ended with no error. One sent to the
        background is not known to have."""
        call = self.calls[self.results] if self.results < len(self.calls) else {}
        args = call.get("args")
        if str(call.get("name") or "").strip() != "run_command" or not isinstance(args, dict):
            return False
        ended = EXITED.search(result) if commits(_arg_str(args, "CommandLine", "command")) else None
        return ended is not None and ended[1] in (None, "0")

    def doing(self) -> str:
        """The tool call at work, in a few words: agy writes a reply's calls down before it runs them, one
        after another, so it is the first one with no result yet. "" when all have theirs."""
        if self.results >= len(self.calls):
            return ""
        call = self.calls[self.results]
        args = call.get("args")
        return _call_action(str(call.get("name") or "").strip(), args if isinstance(args, dict) else {})

    def ran(self) -> list[str]:
        """Session.ran of the call at work: agy's sentence beside a command, and the command."""
        call = self.calls[self.results] if self.results < len(self.calls) else {}
        args = call.get("args")
        if str(call.get("name") or "").strip() != "run_command" or not isinstance(args, dict):
            return []
        return command_beside(_arg_str(args, "CommandLine", "command"), _arg_str(args, "toolSummary", "summary"))

    def asked(self) -> str:
        """The question put to you with no answer yet, in short: the call at work is agy's ask_question. Its plans
        are not one: agy leaves plan mode by itself (76 of 76 went on within 4 seconds, on 2026-12-24)."""
        call = self.calls[self.results] if self.results < len(self.calls) else {}
        return question_words(questions_asked(str(call.get("name") or "").strip(), self.question()))

    def question(self) -> dict:
        """What the call at work is given, for one that asks."""
        call = self.calls[self.results] if self.results < len(self.calls) else {}
        args = dict(call["args"]) if isinstance(call.get("args"), dict) else {}
        if isinstance(args.get("questions"), str):  # some of agy's arguments are JSON in a string
            try:
                args["questions"] = json.loads(args["questions"])
            except ValueError:
                args = {}
        return args

    def since(self) -> datetime | None:
        """When it began to wait for you, where its records say so: it asks, or its last reply runs nothing more. One
        that needs your OK leaves no record of that."""
        ended = self.last_type == "PLANNER_RESPONSE" and not self.last_had_tools and self.last_status in ("", "DONE")
        return self.last_at if ended or self.asked() else None

    def summary(self, size: int) -> dict:
        busy = (self.last_status not in ("", "DONE") or self.last_type == "USER_INPUT"
                or (self.last_type == "PLANNER_RESPONSE" and self.last_had_tools))
        return {**self.info, "files": self.files[-12:], "busy": busy, "size": size, "doing": self.doing(),
                "ran": self.ran(), "asked": self.asked(), "since": self.since(), "closing": closing_words(self.info["last_reply"]),
                "for_you": [*self.info["left"], *(asks.last_row(*self.ends) if self.ends and not busy and not self.asked() else ())],
                "tasks": dict(self.tasks),  # task id -> (when it started, its command in a few words): no end yet
                "listens": dict(self.listens),
                "events": list(self.events)}


# One for each tool call, in the order of the calls. Newer agy versions call most of them GENERIC; the older names are
# in transcripts on disk (547 of them counted on 2026-12-24: each followed its own tool).
RESULT_RECORDS = ("GENERIC", "RUN_COMMAND", "VIEW_FILE", "CODE_ACTION", "LIST_DIRECTORY", "GREP_SEARCH", "GENERATE_IMAGE",
                  "SEARCH_WEB", "READ_URL_CONTENT", "MCP_TOOL", "ASK_QUESTION")
_transcripts: dict[str, _Transcript] = {}  # path -> how far it was read
_transcript_lock = threading.Lock()  # the poll's thread and one that opens a preview may both read


def _read_transcript(path: Path) -> dict:
    """Read key metadata from an agy transcript.jsonl, cached by (mtime_ns, size)."""
    try:
        st = path.stat()
    except OSError:
        return {}
    sig = (st.st_mtime_ns, st.st_size)
    key = str(path)
    with _transcript_lock:
        hit = _transcript_cache.get(key)
        if hit is not None and hit[0] == sig:
            return hit[1]
        try:
            with path.open("rb") as file:
                reading = _transcripts.get(key)
                if reading is None or not reading.goes_on(file, st.st_size):
                    reading = _Transcript()
                reading.read(file)
        except OSError:
            return {}
        _transcripts[key] = reading
        info = reading.summary(st.st_size)
        _transcript_cache[key] = (sig, info)
        return info


# A conversation's steps (conversations/<id>.db, table steps) carry agy's CORTEX_STEP_STATUS_* as a
# number, in the enum's order as agy's binary lists it: 0 unspecified, 1 pending, 2 running, 3 done,
# ... 7 error, 8 generating, 9 waiting, 10 queued. The mapping is read from that order, not from a
# descriptor; the data fits it (a denied permission is 7, a done step 3), and the one step ever seen at
# 9 was an MCP tool call held for an OK in the member's tab that nobody gave (2026-11-20).
STEP_WAITING = 9
STEP_RUNNING = 2  # a tool, a command
STEP_GENERATING = 8
STEP_ERROR = 17  # CORTEX_STEP_TYPE_ERROR_MESSAGE (carries 429 RESOURCE_EXHAUSTED / QUOTA_EXHAUSTED in step_payload)
STEP_TOOL_CALL = 132
STEP_NOT_REACHED = (0, 1, 10)  # unspecified, pending, queued: behind the one held, not yet run
_CONVERSATION_ID = re.compile(r"[0-9A-Za-z][0-9A-Za-z-]{7,63}")
_QUOTA_RESET_TS = re.compile(rb'"quotaResetTimeStamp"\s*:\s*"([^"]+)"')
_QUOTA_MODEL = re.compile(rb'"model"\s*:\s*"([^"]+)"')


STEP_AT_WORK = (STEP_RUNNING, STEP_GENERATING)  # running (a tool, a command), generating (the model writing)


_DB_LOCKED = -1  # transient SQLite read contention during checkpoint/write: preserve previous live_state
_EDIT_ACTION_TOOLS = {"edit_file", "replace_file_content", "multi_replace_file_content"}
_WRITE_ACTION_TOOLS = {"write_file", "write_to_file"}
_READ_ACTION_TOOLS = {"read_file", "view_file"}


def _pb_raw(blob: bytes, wanted: tuple[int, ...]) -> dict[int, bytes]:
    """Defensively decode top-level length-delimited fields as raw bytes from a protobuf wire blob."""
    out: dict[int, bytes] = {}
    i, end = 0, len(blob)
    want = set(wanted)
    while i < end and len(out) < len(want):
        # Read varint tag
        tag = 0
        shift = 0
        while i < end and shift < 64:
            b = blob[i]
            i += 1
            tag |= (b & 0x7F) << shift
            if not (b & 0x80):
                break
            shift += 7
        else:
            break
        field_num, wire_type = tag >> 3, tag & 7
        if field_num == 0:
            break
        if wire_type == 0:  # varint
            shift = 0
            while i < end and shift < 70:
                b = blob[i]
                i += 1
                if not (b & 0x80):
                    break
                shift += 7
        elif wire_type == 1:  # 64-bit
            i += 8
        elif wire_type == 2:  # length-delimited
            length = 0
            shift = 0
            while i < end and shift < 35:
                b = blob[i]
                i += 1
                length |= (b & 0x7F) << shift
                if not (b & 0x80):
                    break
                shift += 7
            else:
                break
            if length < 0 or i + length > end:
                break
            if field_num in want and field_num not in out:
                out[field_num] = blob[i:i + length]
            i += length
        elif wire_type == 5:  # 32-bit
            i += 4
        else:
            break
    return out


def _pb_strings(blob: bytes, wanted: tuple[int, ...] = (2, 3)) -> dict[int, str]:
    """Defensively decode length-delimited UTF-8 fields from a protobuf wire blob."""
    return {k: v.decode("utf-8", errors="replace") for k, v in _pb_raw(blob, wanted).items()}


def _pb_tool_call(blob: bytes) -> dict[int, str]:
    """Extract (2: tool_name, 3: json_args) from either a StepMetadata blob (nested in field 4)
    or a flat ToolCall blob."""
    top = _pb_raw(blob, (2, 3, 4))
    inner = top.get(4)
    if inner:
        nested = _pb_strings(inner, (2, 3))
        if nested.get(2):
            return nested
    return {k: top[k].decode("utf-8", errors="replace") for k in (2, 3) if k in top}


def _arg_str(args: dict, *keys: str) -> str:
    for key in keys:
        val = args.get(key)
        if val is None:
            continue
        text = _parse_arg_string(val) if isinstance(val, str) else ""
        if text.strip():
            return text.strip()
    return ""


def _is_bus_listen(cmd: str) -> bool:
    low = cmd.lower()
    return ("teambus_cli.py" in low and "listen" in low) or ("tabmancer" in low and " team listen " in low)


def _call_action(tool: str, args: dict) -> str:
    """One tool call in words (ACTION_MOST letters at most): "Edit app.py", "Msg → lead". "" for one
    that is only waiting (the team bus's listen, a keep-warm sleep), or has no name."""
    if not tool:
        return ""
    if tool in _EDIT_ACTION_TOOLS:
        path = _arg_str(args, "Path", "TargetFile", "path", "file_path")
        return _shorten(f"Edit {Path(path).name}", ACTION_MOST) if path else "Editing"
    if tool in _WRITE_ACTION_TOOLS:
        path = _arg_str(args, "Path", "TargetFile", "path", "file_path")
        return _shorten(f"Write {Path(path).name}", ACTION_MOST) if path else "Writing"
    if tool in _READ_ACTION_TOOLS:
        path = _arg_str(args, "Path", "AbsolutePath", "path", "file_path")
        return _shorten(f"Read {Path(path).name}", ACTION_MOST) if path else "Reading"
    if tool == "run_command":
        cmd = _arg_str(args, "CommandLine", "command")
        if _is_bus_listen(" ".join(cmd.split())):
            return ""
        said = command_words(cmd, _arg_str(args, "toolSummary", "summary"))
        return said if said or cmd else "Running"
    if tool == "call_mcp_tool":
        mcp_tool = _arg_str(args, "ToolName", "tool_name")
        raw_mcp_args = args.get("Arguments")
        mcp_args: dict = {}
        if isinstance(raw_mcp_args, dict):
            mcp_args = raw_mcp_args
        elif isinstance(raw_mcp_args, str):
            try:
                decoded = json.loads(raw_mcp_args)
                if isinstance(decoded, dict):
                    mcp_args = decoded
            except ValueError:
                pass
        if mcp_tool == "team_send":
            to = str(mcp_args.get("to") or "").strip()
            short_to = to.rsplit("-", 1)[-1] if "-" in to else to
            return _shorten(f"Msg → {short_to}", ACTION_MOST) if short_to else "Messaging"
        return _shorten(mcp_tool.replace("_", " "), ACTION_MOST) if mcp_tool else "MCP tool"
    if tool in ("search_web", "read_url_content"):
        q = " ".join(_arg_str(args, "query", "Url", "url").split())
        return _shorten(f"Web {q}", ACTION_MOST) if q else "Browsing"
    if tool in ("grep_search", "find_by_name"):
        pat = " ".join(_arg_str(args, "Query", "Pattern", "pattern", "query").split())
        return _shorten(f"Search {pat}", ACTION_MOST) if pat else "Searching"
    if tool == "invoke_subagent":
        role = " ".join(_arg_str(args, "Role", "role", "TypeName").split())
        return _shorten(f"Agent {role}", ACTION_MOST) if role else "Subagent"
    return _shorten(tool.replace("_", " "), ACTION_MOST)


def _step_action(step_type: int, status: int, metadata: bytes | None) -> str:
    """Concise live action label (<=24 chars) decoded from a conversation DB step row."""
    if step_type == STEP_TOOL_CALL and isinstance(metadata, (bytes, bytearray, memoryview)) and metadata:
        fields = _pb_tool_call(bytes(metadata))
        tool = (fields.get(2) or "").strip()
        raw_args = fields.get(3) or ""
        args: dict = {}
        if raw_args:
            try:
                parsed = json.loads(raw_args)
                if isinstance(parsed, dict):
                    args = parsed
            except ValueError:
                pass
        if not tool:
            return "Replying" if status == STEP_GENERATING else ""
        return _call_action(tool, args)
    if status == STEP_GENERATING:
        return "Replying"
    return ""


_step_info_cache: dict[str, tuple[tuple[int, int, int, int], tuple[int | None, str, datetime | None, str]]] = {}
_TICK_NS = 50_000_000  # a file's time moves in ticks (4 to 16 ms): what is written in one tick has one time
_noted_limits: set[tuple[str, str]] = set()


def _db_sig(path: Path) -> tuple[int, int, int, int] | None:
    try:
        st = path.stat()
    except OSError:
        return None
    wal = path.with_name(path.name + "-wal")
    try:
        wst = wal.stat()
        return (st.st_mtime_ns, st.st_size, wst.st_mtime_ns, wst.st_size)
    except OSError:
        return (st.st_mtime_ns, st.st_size, 0, 0)


def _quota_from_payload(payload: bytes | bytearray | memoryview | None,
                        now: datetime | None = None) -> tuple[bool, datetime | None, str]:
    """Extract (is_quota_error, local_reset_datetime, model_id) from a step_type=17 step_payload blob."""
    if not isinstance(payload, (bytes, bytearray, memoryview)) or not payload:
        return False, None, ""
    raw = bytes(payload)
    text = raw.decode("utf-8", errors="ignore")
    if not QUOTA_ERROR.search(text):
        return False, None, ""
    reset_local: datetime | None = None
    ts_match = _QUOTA_RESET_TS.search(raw)
    if ts_match is not None:
        utc_dt = _utc(ts_match.group(1).decode("ascii", errors="ignore"))
        reset_local = _local(utc_dt)
    if reset_local is None:
        delta = resets_in(text)
        if delta is not None:
            reset_local = (now or datetime.now()) + delta
    model_match = _QUOTA_MODEL.search(raw)
    model = model_match.group(1).decode("ascii", errors="ignore").strip() if model_match is not None else ""
    return True, reset_local, model


def _note_limit_once(model: str, reset_local: datetime) -> None:
    """Record a newly observed individual model quota exhaustion in agy_quota.json once per (model, reset). One that
    could not be kept (another process was changing the file) is tried again at the next look at the session."""
    if not model:
        return
    stamp = reset_local.isoformat(timespec="seconds")
    key = (model, stamp)
    if key in _noted_limits:
        return
    try:
        kept = note_out_of_quota(model, reset_local.astimezone(timezone.utc))
    except (OSError, ValueError):
        return
    if not kept:
        return
    if len(_noted_limits) >= 64:
        _noted_limits.clear()
    _noted_limits.add(key)


def _experimental_telemetry() -> bool:
    """Opt-in flag (config.json 'agy_experimental_telemetry', default False) gating undocumented
    Antigravity internal probes: protobuf metadata tool actions, step_type=17 quota payload scraping,
    and global .db-shm sidecar scanning."""
    from . import clis

    return clis.agy_experimental()


def _newest_step_detail(session_id: str, *, immutable: bool = False) -> tuple[int | None, str, datetime | None, str]:
    """The newest reached step's (status, live_action, limit_reset_local, limit_model) from the
    conversation's own db, read-only. Returns (None, '', None, '') when there is no db/step, or
    (_DB_LOCKED, '', None, '') on transient SQLite lock/error.
    In default safe mode (_experimental_telemetry() is False), only reads the integer step status
    without decoding undocumented protobuf metadata or scraping step_type=17 payloads.
    With immutable=True (used for closed/non-open dbs with no active WAL), opens with ?mode=ro&immutable=1
    so SQLite never creates or touches a .db-shm file."""
    if not _CONVERSATION_ID.fullmatch(session_id or ""):
        return None, "", None, ""  # "agy:<member>" before its conversation is known, or anything odd
    path = home() / "conversations" / f"{session_id}.db"
    asked = time.time_ns()
    sig = _db_sig(path)
    if sig is None:
        return None, "", None, ""
    settled = asked - max(sig[0], sig[2]) > _TICK_NS  # else the next step may leave the same time and size: not kept
    experimental = _experimental_telemetry()
    cache_key = f"{path}|exp={int(experimental)}"
    hit = _step_info_cache.get(cache_key)
    if hit is not None and hit[0] == sig:
        return hit[1]
    uri = f"file:{path.as_posix()}?mode=ro&immutable=1" if immutable else f"file:{path.as_posix()}?mode=ro"
    try:
        con = sqlite3.connect(uri, uri=True, timeout=2)
    except sqlite3.Error:
        return _DB_LOCKED, "", None, ""
    try:
        marks = ",".join("?" * len(STEP_NOT_REACHED))
        if not experimental:
            try:
                row = con.execute(
                    f"SELECT status FROM steps WHERE status NOT IN ({marks}) ORDER BY idx DESC LIMIT 1",
                    STEP_NOT_REACHED,
                ).fetchone()
            except sqlite3.Error:
                return _DB_LOCKED, "", None, ""
            res = (int(row[0]), "", None, "") if row else (None, "", None, "")
            if settled:
                if len(_step_info_cache) >= 128:
                    _step_info_cache.clear()
                _step_info_cache[cache_key] = (sig, res)
            return res
        try:
            rows = con.execute(
                f"SELECT step_type, status, metadata, CASE WHEN step_type = {STEP_ERROR} THEN step_payload ELSE NULL END "
                f"FROM steps WHERE status NOT IN ({marks}) ORDER BY idx DESC LIMIT 4",
                STEP_NOT_REACHED,
            ).fetchall()
        except sqlite3.OperationalError as err:
            low = str(err).lower()
            if "metadata" not in low and "step_payload" not in low:
                return _DB_LOCKED, "", None, ""
            try:
                rows = con.execute(
                    f"SELECT step_type, status, metadata, NULL FROM steps WHERE status NOT IN ({marks}) "
                    "ORDER BY idx DESC LIMIT 4",
                    STEP_NOT_REACHED,
                ).fetchall()
            except sqlite3.OperationalError as err2:
                if "metadata" not in str(err2).lower():
                    return _DB_LOCKED, "", None, ""
                rows = con.execute(
                    f"SELECT step_type, status, NULL, NULL FROM steps WHERE status NOT IN ({marks}) "
                    "ORDER BY idx DESC LIMIT 4",
                    STEP_NOT_REACHED,
                ).fetchall()
    except sqlite3.Error:
        return _DB_LOCKED, "", None, ""
    finally:
        con.close()
    if not rows or not isinstance(rows[0][1], int):
        res: tuple[int | None, str, datetime | None, str] = (None, "", None, "")
    else:
        newest_type, newest_status = rows[0][0], rows[0][1]
        if newest_type == STEP_ERROR:
            is_quota, reset_local, limit_model = _quota_from_payload(rows[0][3])
            res = (newest_status, "", reset_local, limit_model) if is_quota else (newest_status, "", None, "")
        elif newest_status not in (*STEP_AT_WORK, STEP_WAITING):
            res = (newest_status, "", None, "")
        else:
            action = ""
            for step_type, st, meta, _pl in rows:
                if not isinstance(st, int) or st not in (*STEP_AT_WORK, STEP_WAITING):
                    continue
                if isinstance(step_type, int) and step_type == STEP_TOOL_CALL:
                    label = _step_action(step_type, st, meta)
                    if label:
                        action = label
                        break
            if not action and newest_status == STEP_GENERATING:
                action = "Replying"
            res = (newest_status, action, None, "")
    if settled:
        if len(_step_info_cache) >= 128:
            _step_info_cache.clear()
        _step_info_cache[cache_key] = (sig, res)
    return res


def _newest_step_info(session_id: str) -> tuple[int | None, str]:
    """The newest reached step's (status, live_action) from the conversation's own db, read-only."""
    status, action, _, _ = _newest_step_detail(session_id)
    return status, action


def _newest_step(session_id: str) -> int | None:
    """The status of the agy conversation's newest step that has been reached, from its own db, read
    only; None when there is none, _DB_LOCKED on transient SQLite lock/error."""
    return _newest_step_info(session_id)[0]


_REAL_NEWEST_STEP = _newest_step


def live_action(session_id: str, now: datetime | None = None) -> str:
    """Compact label of the active tool/action in an agy conversation, or '' if not active/unreadable."""
    touched = _db_touched(session_id)
    if touched is None or (now or datetime.now()) - touched > LIVE_WITHIN:
        return ""
    status, action = _newest_step_info(session_id)
    return _action_now(session_id, status, action)


def _action_now(session_id: str, status: int | None, action: str = "") -> str:
    """What an agy conversation whose newest step is at this status is doing, in a few words: the action read
    from its db when there is one (only with the experimental telemetry on), else by its transcript."""
    if status not in (*STEP_AT_WORK, STEP_WAITING):
        return ""
    if action:
        return action
    if status == STEP_GENERATING:
        return "Replying"
    return str(_read_transcript(transcript_path(session_id)).get("doing") or "")


def waiting_for_you(session_id: str) -> bool:
    """Whether the agy conversation stopped at a step held for your OK (a permission prompt in its
    tab: an MCP tool, a command): its newest step that has been reached is WAITING. Only read, from
    its own db; False when there is none or it cannot be read."""
    return _newest_step(session_id) == STEP_WAITING


def step_state(session_id: str) -> str:
    """What an agy conversation is doing, by its newest reached step: "permission" (held for your
    OK), "busy" (running a tool or the model writing), "" (done, stopped, or not known). One small
    read-only query: the caller keeps it to recently active conversations, as a step left running
    by a killed agy stays "busy" in its db."""
    status = _newest_step(session_id)
    if status == _DB_LOCKED:
        return ""
    return "permission" if status == STEP_WAITING else "busy" if status in STEP_AT_WORK else ""


# Live state for any agy conversation in the list, a team's or not: agy keeps no record of the
# conversations open right now, so its own db says. Only one written to lately is asked (a stat of
# its db and WAL, then step_state): a conversation is at work, or waits for your OK, only while its
# db moves, and a step left running by an agy that was killed is no longer believed after LIVE_WITHIN.
# A command that runs longer than that without a step written shows as not at work.
LIVE_WITHIN = timedelta(minutes=10)
LIVE_STATES = ("busy", "permission")


def _db_touched(session_id: str) -> datetime | None:
    """When the conversation's db (or its non-empty write-ahead log) was last written, or None."""
    if not _CONVERSATION_ID.fullmatch(session_id or ""):
        return None
    base = home() / "conversations" / f"{session_id}.db"
    times = []
    try:
        times.append(base.stat().st_mtime)
    except OSError:
        pass
    try:
        wst = base.with_name(base.name + "-wal").stat()
        if wst.st_size > 0:
            times.append(wst.st_mtime)
    except OSError:
        pass
    return datetime.fromtimestamp(max(times)) if times else None


# Which conversations an agy has open now. One resumed names it on its command line
# (--conversation <id>); one started fresh names none, and agy's index marks the conversation it has
# loaded not_fully_idle (on 2026-11-30 the one row so marked, of some 700, was the one an agy.exe had
# open). Only the id is taken from a command line; nothing else of it is kept. Processes are listed on
# Windows only (winprocs); elsewhere nothing is known of them and agy's db alone
# says, as before: open while its newest step is at work or waits for your OK.
AGY_EXE = "agy.exe"
CONVERSATION_ARG = re.compile(r'(?:^|\s)--conversation(?:=|\s+)"?([0-9A-Za-z][0-9A-Za-z-]{7,63})(?=["\s]|$)')


def conversation_arg(command: str) -> str:
    """The id a command line resumes (--conversation <id>), or ""."""
    found = CONVERSATION_ARG.search(command or "")
    return found.group(1) if found else ""


def _windows_pids(exe: str) -> list[int] | None:
    """The pids of the processes running this executable (lower case); None when they cannot be listed."""
    from . import winprocs

    return winprocs.pids(exe)


def _agy_processes() -> list[tuple[int, str]] | None:
    """Each agy running now: its pid and the conversation its command line resumes ("" for none, or one
    that cannot be read); None where processes are not listed (not Windows, or the snapshot failed)."""
    if sys.platform != "win32":
        return None
    from . import actor

    try:
        pids = _windows_pids(AGY_EXE)
    except (OSError, ValueError, AttributeError):
        return None
    if pids is None:
        return None
    found = []
    for pid in pids:
        process = actor.process(pid)
        found.append((pid, conversation_arg(process[1]) if process else ""))
    return found


def _running_agys() -> list[str] | None:
    """For each agy running now, the conversation its command line resumes ("" for none, or one that
    cannot be read); None where processes are not listed (not Windows, or the snapshot failed)."""
    found = _agy_processes()
    return None if found is None else [sid for _, sid in found]


_REAL_RUNNING_AGYS = _running_agys


def choose_pid(processes: list[tuple[int, str]], session_id: str, loaded: set[str]) -> int | None:
    """The pid of the agy that holds this conversation, or None where that is not certain. One that
    resumed it names it on its command line: it is that one, unless two name it. One started fresh names
    nothing: it is this conversation's only when exactly one agy names none and this is the one
    conversation the index marks loaded that no named agy accounts for. Never a guess between two."""
    if not session_id:
        return None
    named = [pid for pid, sid in processes if sid == session_id]
    if named:
        return named[0] if len(named) == 1 else None
    fresh = [pid for pid, sid in processes if not sid]
    if len(fresh) != 1:
        return None
    unnamed = loaded - {sid for _, sid in processes if sid}
    return fresh[0] if unnamed == {session_id} else None


def _holds_another(session_id: str, pids: set[int], holding: set[int], fresh: bool = True) -> bool:
    """Whether the agy that has this conversation open has another top-level one open too, or that cannot
    be told. Its own subagents' conversations are not another."""
    rows = _rows()
    others = _loaded_live([row for row in rows if not row.get("nesting_depth")]) - {session_id}
    for other in others:
        held = _agys_holding(other, pids, fresh=fresh)
        if held is None or held & holding:
            return True
    return False


def _member_pid(session_id: str, pids: set[int]) -> int | None:
    """The pid of the agy a team's runner started for this conversation, by the team bus's own notes: the
    conversation bound to a member since that member's agy started, and its process still running."""
    try:
        teams = [folder.name for folder in teambus.bus_root().iterdir() if (folder / "bindings.json").is_file()]
    except OSError:
        return None
    found = set()
    for team in teams:
        bound = {who: info for who, info in teambus.read_bindings(team).items() if info.get("session_id") == session_id}
        if not bound:
            continue
        presence = teambus.read_presence(team)
        for who, info in bound.items():
            here = presence.get(who) or {}
            if not here.get("runner_alive") or here.get("cli") != "agy" or here.get("pid") not in pids:
                continue
            since = (_when(info.get("updated")), _when(here.get("started")))
            if all(since) and since[0] >= since[1]:  # its presence's own session_id may be an earlier run's
                found.add(here["pid"])
    return found.pop() if len(found) == 1 else None


def pid_for(session_id: str, processes: list[tuple[int, str]] | None = None,
            loaded: set[str] | None = None, kept: bool = False) -> int | None:
    """The pid of the agy running this conversation, None where it is not certain or processes are not
    listed here: words are typed into its tab and its tab is closed by it, so never a guess.

    Its team's runner knows it (_member_pid), or its command line names it; Windows then says who has the
    conversation's db open, asked now, and must not say another. With neither, Windows alone says it, when
    one agy has it open. Either way that agy must have no other conversation open: one gone to with /resume
    is then on its screen, or it is left unsaid which is. Told of but open in none: gone from it to a new
    conversation, which no file tells of yet. Where Windows cannot be asked (a window's own thread),
    choose_pid as before.

    kept: for a poll, which types nothing: Windows' last answers serve (_agys_holding), asked again once this
    conversation was written to."""
    procs = _agy_processes() if processes is None else processes
    if not procs or not session_id:
        return None
    pids = {pid for pid, _ in procs}
    told = {pid for pid, sid in procs if sid == session_id}
    runner = _member_pid(session_id, pids)
    if runner is not None:
        told.add(runner)
    if len(told) > 1:
        return None
    holding = _agys_holding(session_id, pids, fresh=not kept or _written_since_asked(session_id))
    if holding is not None:
        if len(holding) != 1 or (told and holding != told) or _holds_another(session_id, pids, holding, fresh=not kept):
            return None
        return next(iter(holding))
    if told:
        return told.pop()
    if loaded is None:
        named = [pid for pid, sid in procs if sid == session_id]
        if named:
            return named[0] if len(named) == 1 else None
        if sum(1 for _, sid in procs if not sid) != 1:
            return None
        loaded = _loaded_live(_rows(), procs)
    return choose_pid(procs, session_id, loaded)


def _started(pid: int) -> datetime | None:
    """When this process started (local time), None where that cannot be read: Windows keeps it as 100 ns
    ticks since 1601 (actor.process)."""
    from . import actor

    found = actor.process(pid)
    if not found or sys.platform != "win32":
        return None
    try:
        return datetime.fromtimestamp(int(found[0]) / 10_000_000 - 11_644_473_600)
    except (ValueError, OverflowError, OSError):
        return None


def background_work(session_id: str, processes: list[tuple[int, str]] | None = None) -> list[str]:
    """The commands this conversation's agy still runs in the background, in a few words each. Only
    those begun since that agy started count: a command left running by an agy that has since gone, and
    never reported ended, is not running. Nothing where its agy is not known for certain (pid_for) or its
    start cannot be read: not aside is the safe word."""
    return _still_running(session_id, _read_transcript(transcript_path(session_id)).get("tasks"), processes)


def listening(session_id: str) -> bool:
    """Whether this conversation's agy runs a listen on the team bus, by its transcript: one started inside agy's
    sandbox cannot say so in the bus folder ([acks off])."""
    return bool(_still_running(session_id, _read_transcript(transcript_path(session_id)).get("listens")))


def _still_running(session_id: str, tasks: dict[str, tuple[datetime | None, str]] | None,
                   processes: list[tuple[int, str]] | None = None) -> list[str]:
    if not tasks:
        return []
    pid = pid_for(session_id, processes=processes, kept=True)
    started = _started(pid) if pid else None
    if started is None:
        return []
    since = started - timedelta(seconds=TASK_SLACK)
    return [text for when, text in tasks.values() if when is not None and when >= since]


TASK_SLACK = 5  # seconds: a command begun as agy came up is its own, whatever the two clocks say


WAL_MAX_AGE = timedelta(hours=24)  # fallback age bound when a fresh agy's process start time is unreadable
SHM_MAX_AGE = timedelta(hours=2)  # active SQLite WAL shared-memory index (.db-shm): deleted on clean close
WAL_SLACK = timedelta(minutes=2)


def _active_shm(session_id: str, since: datetime | None = None, now: datetime | None = None) -> bool:
    """Whether this conversation holds an active SQLite WAL shared-memory file (.db-shm, size > 0).
    In WAL mode SQLite keeps .db-shm on disk for the entire lifetime of an open connection — even when
    a checkpoint truncates .db-wal to 0 bytes — and removes both .db-shm and .db-wal on clean exit."""
    if not _CONVERSATION_ID.fullmatch(session_id or ""):
        return False
    conv = home() / "conversations"
    shm = conv / f"{session_id}.db-shm"
    try:
        st = shm.stat()
    except OSError:
        return False
    if st.st_size <= 0:
        return False
    # Measure recency from actual writes (.db and non-empty .db-wal), ignoring .db-shm and empty
    # 0-byte .db-wal files because a read-only SQLite open on an old closed database creates both
    # with fresh mtimes without writing anything. A real checkpoint that truncates .db-wal to 0
    # updates .db's mtime at the same time.
    times = []
    try:
        times.append((conv / f"{session_id}.db").stat().st_mtime)
    except OSError:
        pass
    try:
        wst = (conv / f"{session_id}.db-wal").stat()
        if wst.st_size > 0:
            times.append(wst.st_mtime)
    except OSError:
        pass
    if not times:
        times.append(st.st_mtime)
    mtime = datetime.fromtimestamp(max(times))
    if since is not None:
        return mtime >= since - WAL_SLACK
    return (now or datetime.now()) - mtime <= SHM_MAX_AGE


def _active_wal(session_id: str, since: datetime | None = None, now: datetime | None = None,
                experimental: bool | None = None) -> bool:
    """Whether this conversation holds an active SQLite WAL: an uncheckpointed non-empty .db-wal,
    plus (when experimental telemetry is enabled) an open .db-shm index. experimental: that setting,
    from a caller that asks for many (None: read here)."""
    if not _CONVERSATION_ID.fullmatch(session_id or ""):
        return False
    if (_experimental_telemetry() if experimental is None else experimental) and _active_shm(session_id, since=since, now=now):
        return True
    wal = home() / "conversations" / f"{session_id}.db-wal"
    try:
        st = wal.stat()
    except OSError:
        return False
    if st.st_size <= 0:
        return False
    mtime = datetime.fromtimestamp(st.st_mtime)
    if since is not None:
        return mtime >= since - WAL_SLACK
    return (now or datetime.now()) - mtime <= WAL_MAX_AGE


def _loaded(rows: list[dict]) -> set[str]:
    """The conversations agy's index marks loaded (not_fully_idle)."""
    return {str(row.get("conversation_id") or "") for row in rows if row.get("not_fully_idle")} - {""}


def _shm_open(rows: list[dict] | None = None, now: datetime | None = None, *,
              require_loaded: bool = False) -> set[str]:
    """Top-level, non-killed conversations currently holding a live SQLite .db-shm file.
    Catches conversations open in any Antigravity host (or switched via /new or /resume inside agy.exe)
    so they stay steadily online between turns instead of flickering offline when step_state pauses.
    When no agy.exe process is running (require_loaded=True), also requires the index row to be marked
    not_fully_idle so stale/read-only SHM leftovers after agy.exe exits are never treated as open."""
    conv = home() / "conversations"
    if not conv.is_dir():
        return set()
    by_id = {str(r.get("conversation_id") or ""): r for r in (rows or []) if r.get("conversation_id")}
    now = now or datetime.now()
    found: set[str] = set()
    try:
        entries = list(conv.glob("*.db-shm"))
    except OSError:
        return set()
    for path in entries:
        sid = path.name.removesuffix(".db-shm")
        if not _CONVERSATION_ID.fullmatch(sid):
            continue
        row = by_id.get(sid)
        if row is not None and (row.get("nesting_depth") or row.get("killed")):
            continue
        if require_loaded and not (row is not None and row.get("not_fully_idle")):
            continue
        if _active_shm(sid, now=now):
            found.add(sid)
    return found


def _with_sidecars() -> set[str]:
    """The conversations with a write-ahead log or its index beside their db: the few that can be open, by one
    listing of the folder. Only the names are used: what a listing says of a file held open can be old."""
    try:
        with os.scandir(home() / "conversations") as entries:
            return {entry.name[:-len(".db-wal")] for entry in entries if entry.name.endswith((".db-wal", ".db-shm"))}
    except OSError:
        return set()


# agy marks a conversation loaded (not_fully_idle) and, when it is killed or its tab is closed at the wrong
# moment, never takes the mark off: on 2026-12-24 two last written ten days before were still marked, and
# showed as open whenever any agy ran. One last written before every agy now running began is in doubt, and
# Windows says whether an agy has its db open. The answer is kept HELD_FOR, so no poll waits for it twice.
HELD_FOR = 300.0  # seconds; a conversation gone back to with /resume in an open agy is seen then, or once it is written
_held: dict[str, tuple[float, frozenset[int], set[int] | None]] = {}  # conversation -> (asked at, the agys then, holders)


def _agys_holding(session_id: str, pids: Iterable[int], fresh: bool = False) -> set[int] | None:
    """Which of these agys have this conversation's db open; None where that cannot be told. An answer kept
    HELD_FOR serves while the same agys run; fresh: asked again now. A window's own thread is never held up:
    it gets the kept answer, or None."""
    from . import winprocs

    agys = frozenset(pids)
    kept = _held.get(session_id)
    if kept is not None and not fresh and kept[1] == agys and time.monotonic() - kept[0] < HELD_FOR:
        return kept[2]
    if not _CONVERSATION_ID.fullmatch(session_id or "") or not winprocs.may_wait():
        return None
    found = winprocs.holders(home() / "conversations" / f"{session_id}.db")
    answer = None if found is None else found & agys
    if len(_held) >= 256:
        _held.clear()
    _held[session_id] = (time.monotonic(), agys, answer)
    return answer


def _written_since_asked(session_id: str) -> bool:
    """Whether this conversation was written to since Windows was last asked who has it open."""
    kept, touched = _held.get(session_id), _db_touched(session_id)
    return kept is not None and touched is not None and (
        touched > datetime.now() - timedelta(seconds=time.monotonic() - kept[0]))


def _left_marked(session_id: str, since: datetime, pids: Iterable[int]) -> bool:
    """Whether a conversation marked loaded is only left so by an agy that is gone: last written before
    every agy running now began (since), and none of them has it open."""
    touched = _db_touched(session_id)
    if touched is None or touched >= since - WAL_SLACK:
        return False
    return _agys_holding(session_id, pids) == set()


def _loaded_live(rows: list[dict], processes: list[tuple[int, str]] | None = None) -> set[str]:
    """Conversations currently loaded in an unnamed agy.exe: rows marked not_fully_idle plus top-level,
    non-killed conversations that hold an active SQLite WAL/SHM (so an idle fresh agy waiting at
    its prompt stays open instead of dropping to done). A mark an agy that is gone left behind
    (_left_marked) is not one."""
    found = _loaded(rows)
    since: datetime | None = None
    if processes:
        starts = [t for pid, sid in processes if not sid and (t := _started(pid)) is not None]
        if starts:
            since = min(starts)
            pids = [pid for pid, _ in processes]
            found = {sid for sid in found if not _left_marked(sid, since, pids)}
    now, experimental, sidecars = datetime.now(), _experimental_telemetry(), _with_sidecars()
    for row in rows:
        sid = str(row.get("conversation_id") or "")
        if sid not in sidecars or sid in found or row.get("nesting_depth") or row.get("killed"):
            continue
        if _active_wal(sid, since=since, now=now, experimental=experimental):
            found.add(sid)
    return found


def open_conversations(rows: list[dict] | None = None,
                       processes: list[tuple[int, str]] | None = None) -> set[str] | None:
    """The agy conversations open now: those a running agy resumed by id, any conversation actively
    holding a live SQLite .db-shm handle (e.g. switched inside agy or hosted by Antigravity), and while
    an unnamed agy runs, those the index marks loaded or holding an active WAL. None when processes are
    not listed here."""
    if processes is not None and _running_agys is _REAL_RUNNING_AGYS:
        agys: list[str] | None = [sid for _, sid in processes]
    else:
        agys = _running_agys()
    if agys is None:
        return None
    named = {sid for sid in agys if sid}
    experimental = _experimental_telemetry()
    need_rows = "" in agys or (experimental and not agys)
    loaded_rows = rows if rows is not None else (_rows() if need_rows else None)
    live_shm = _shm_open(loaded_rows, require_loaded=not agys) if experimental else set()
    if "" not in agys:
        return named | live_shm
    procs = processes if processes is not None else _agy_processes()
    return named | live_shm | _loaded_live(loaded_rows or [], procs)


def live_state(session_id: str, now: datetime | None = None) -> str:
    """"busy" or "permission" for a conversation written to within LIVE_WITHIN, else ""."""
    touched = _db_touched(session_id)
    if touched is None or (now or datetime.now()) - touched > LIVE_WITHIN:
        return ""
    return step_state(session_id)


_REAL_LIVE_STATE = live_state


def _step_detail(session_id: str, *, immutable: bool = False) -> tuple[int | None, str, datetime | None, str]:
    """Fetch (status, action, limit_reset, limit_model), honoring any monkeypatch on `_newest_step`."""
    if _newest_step is not _REAL_NEWEST_STEP:
        return _newest_step(session_id), "", None, ""
    return _newest_step_detail(session_id, immutable=immutable)


def _step_info(session_id: str) -> tuple[int | None, str]:
    """Fetch (status, action), honoring any monkeypatch on `_newest_step` in tests."""
    status, action, _, _ = _step_detail(session_id)
    return status, action


def live_limit(session_id: str) -> datetime | None:
    """Local reset datetime if this agy conversation's newest step stopped on a quota limit, else None."""
    return _step_detail(session_id)[2]


def _refresh_live_fields(session: Session) -> dict:
    """Fast 2s telemetry refresh for active/open agy sessions: transcript tail + agystatus metadata.

    Only returns keys whose value differs from `session` so callers preserve object identity when
    nothing changed.
    """
    updates: dict = {}
    sid = session.session_id
    if not _CONVERSATION_ID.fullmatch(sid or ""):
        return updates
    tpath = transcript_path(sid)
    try:
        st = tpath.stat()
    except OSError:
        st = None
    if st is not None and (session.path is None or session.path.suffix != ".jsonl" or st.st_size != session.size):
        meta = _read_transcript(tpath)
        if meta:
            if session.path != tpath:
                updates["path"] = tpath
            size = int(meta.get("size") or st.st_size)
            if size != session.size:
                updates["size"] = size
            first_prompt = _shorten(str(meta.get("first_prompt") or ""), 300)
            if first_prompt and not session.first_prompt:
                updates["first_prompt"] = first_prompt
            last_prompt = _shorten(str(meta.get("last_prompt") or ""), 300)
            if last_prompt and last_prompt != session.last_prompt:
                updates["last_prompt"] = last_prompt
            updates |= {name: value for name, value in _of_prompt(meta).items() if value != getattr(session, name)}
            last_reply = _shorten(str(meta.get("last_reply") or ""), 400)
            if last_reply and last_reply != session.last_reply:
                updates["last_reply"] = last_reply
            closing = str(meta.get("closing") or "")
            if closing and closing != session.closing:
                updates["closing"] = closing
            for what in ("for_you", "answers"):
                if (rows := _for_you(session.session_id, meta, what)) != getattr(session, what):
                    updates[what] = rows
            ran = list(meta.get("ran") or ())
            if ran and ran != session.ran:
                updates["ran"] = ran
            asked = str(meta.get("asked") or "")
            if asked != session.asked:
                updates["asked"] = asked
            if meta.get("since") != session.since:
                updates["since"] = meta.get("since")
            if meta.get("committed") != session.committed:
                updates["committed"] = meta.get("committed")
            model = str(meta.get("model") or "")
            if model and model != session.model:
                updates["model"] = model
            ctx = int(meta.get("context") or 0)
            if ctx > 0 and ctx != session.context:
                updates["context"] = ctx
            mtime = datetime.fromtimestamp(st.st_mtime)
            if session.last_active is None or mtime > session.last_active:
                updates["last_active"] = mtime
    entry = agystatus.read(sid)
    if entry:
        ctx_size = int((entry.get("context_window") or {}).get("context_window_size") or 0)
        if ctx_size > 0 and ctx_size != session.context_size:
            updates["context_size"] = ctx_size
        eff = str((entry.get("model") or {}).get("effort") or "").strip().lower()
        if eff and eff != session.effort:
            updates["effort"] = eff
    return updates


def with_live_state(session: Session, now: datetime | None = None, opened: set[str] | None = None, *,
                    processes: list[tuple[int, str]] | None = None) -> Session:
    """The agy session with what it is doing now put on it, as a Claude session's live state is.
    Open in an agy (opened: open_conversations()), it is open: at work, waiting for your OK, or at its
    prompt ("idle": waiting for you). Not known to be open, it is open only while its db says it is at
    work or waits for your OK. One marked open before and no longer is back to done. Any other session,
    or one with nothing new, is returned as it is (the same object), so a caller can tell a change by
    identity."""
    if session.cli != "agy":
        return session
    if opened is not None and session.session_id in opened:
        status, action, limit_reset, limit_model = _step_detail(session.session_id)
        if status == _DB_LOCKED and session.exit is Exit.RUNNING and session.live_state:
            return session  # transient SQLite checkpoint lock: hold current state instead of flickering
        if limit_reset is not None and limit_model and limit_reset > (now or datetime.now()):
            _note_limit_once(limit_model, limit_reset)
        state = "permission" if status == STEP_WAITING else "busy" if status in STEP_AT_WORK else "idle"
        work = (background_work(session.session_id) if processes is None
                else background_work(session.session_id, processes=processes)) if state == "idle" and limit_reset is None else []
        if work:
            state = "aside"
        last_action = _action_now(session.session_id, status, action)
        calling = status == STEP_RUNNING
        kept_state = session.live_state if (state, session.live_state) == ("idle", "resting") else state
        extra = _refresh_live_fields(session)
        if ((session.exit, session.status) == (Exit.RUNNING, Status.RUNNING) and session.aside == work
                and session.live_state == kept_state and session.last_action == last_action and session.calling == calling
                and session.resets == limit_reset and not extra):
            return session  # resting: store.rest's word for a team member's idle
        return replace(session, exit=Exit.RUNNING, status=Status.RUNNING, live_state=kept_state, aside=work,
                       last_action=last_action, calling=calling, resets=limit_reset, **extra)
    if live_state is not _REAL_LIVE_STATE:
        state = live_state(session.session_id, now)
        if state:
            if (session.exit, session.status, session.live_state) == (Exit.RUNNING, Status.RUNNING, state):
                return session
            return replace(session, exit=Exit.RUNNING, status=Status.RUNNING, live_state=state)
    else:
        touched = _db_touched(session.session_id)
        now_dt = now or datetime.now()
        if touched is not None and now_dt - touched <= LIVE_WITHIN:
            status, action, limit_reset, limit_model = _step_detail(session.session_id)
            if limit_reset is not None:
                if limit_model and limit_reset > now_dt:
                    _note_limit_once(limit_model, limit_reset)
                if (session.exit, session.status, session.resets, session.live_state) == (
                    Exit.UNKNOWN, Status.LIMIT, limit_reset, ""
                ):
                    return session
                return replace(session, exit=Exit.UNKNOWN, status=Status.LIMIT, live_state="", aside=[],
                               last_action="", calling=False, resets=limit_reset)
            if status == _DB_LOCKED and session.exit is Exit.RUNNING:
                return session  # transient SQLite lock while active: do not drop offline
            state = "permission" if status == STEP_WAITING else "busy" if status in STEP_AT_WORK else ""
            if state:
                last_action = _action_now(session.session_id, status, action)
                extra = _refresh_live_fields(session)
                calling = status == STEP_RUNNING
                if ((session.exit, session.status, session.live_state, session.last_action, session.calling, session.resets)
                        == (Exit.RUNNING, Status.RUNNING, state, last_action, calling, None) and not extra):
                    return session
                return replace(session, exit=Exit.RUNNING, status=Status.RUNNING, live_state=state,
                               last_action=last_action, calling=calling, resets=None, **extra)
        elif _experimental_telemetry() and touched is not None and now_dt - touched <= NOTED_FOR:
            # Opt-in experimental: check recently closed DBs (within 5h quota window) for step_type=17 quota limit
            wal = home() / "conversations" / f"{session.session_id}.db-wal"
            use_imm = not (wal.is_file() and wal.stat().st_size > 0)
            _, _, limit_reset, limit_model = _step_detail(session.session_id, immutable=use_imm)
            if limit_reset is not None:
                if limit_model and limit_reset > now_dt:
                    _note_limit_once(limit_model, limit_reset)
                if (session.exit, session.status, session.resets, session.live_state) == (
                    Exit.UNKNOWN, Status.LIMIT, limit_reset, ""
                ):
                    return session
                return replace(session, exit=Exit.UNKNOWN, status=Status.LIMIT, live_state="", aside=[],
                               last_action="", calling=False, resets=limit_reset)
        elif session.exit is Exit.RUNNING and _step_detail(session.session_id)[0] == _DB_LOCKED:
            return session  # transient SQLite lock while active: do not drop offline
    closed = (opened is not None and _CONVERSATION_ID.fullmatch(session.session_id or "") is not None
              and session.live_state in ("idle", "resting", "aside"))
    if session.exit is Exit.RUNNING and (session.live_state in LIVE_STATES or closed):
        return replace(session, exit=Exit.UNKNOWN, status=Status.DONE, live_state="", aside=[], last_action="", calling=False,
                       resets=None)
    return session


def live_updates(known: dict[str, Session], now: datetime | None = None) -> dict[str, Session]:
    """For a live poll (the dashboard's, the desktop store's): session id -> the agy sessions among
    `known` whose live state changed (with_live_state), plus any newly opened agy sessions not yet
    in `known`. Processes are listed once per poll."""
    changed: dict[str, Session] = {}
    if not any(s.cli == "agy" for s in known.values()):
        from . import clis

        if "agy" not in clis.enabled():
            return changed
    procs = _agy_processes() if _running_agys is _REAL_RUNNING_AGYS else None
    opened = open_conversations(processes=procs)
    for sid, old in known.items():
        fresh = with_live_state(old, now, opened, processes=procs)
        if fresh is not old:
            changed[sid] = fresh
    if opened:
        missing = {sid for sid in opened if sid not in known and _CONVERSATION_ID.fullmatch(sid)}
        if missing:
            for row in _rows():
                sid = str(row.get("conversation_id") or "")
                if sid not in missing:
                    continue
                built = _session_from_row(row, opened=opened, processes=procs)
                if built is not None and built.entrypoint in ("", "cli"):
                    changed[sid] = built
    return changed


def user_events(path: Path) -> list[dict]:
    """User prompts from an agy transcript.jsonl, for team conversation logs."""
    return _read_transcript(path).get("events", []) if path.suffix == ".jsonl" else []


def digest(session: Session, max_prompts: int = 40, keep_replies: int = 6) -> str:
    """User prompts, last replies and edited files from an agy transcript.jsonl."""
    path = session.path if session.path and session.path.suffix == ".jsonl" else transcript_path(session.session_id)
    if not path.is_file():
        raise FileNotFoundError(f"No readable Antigravity transcript at {path}")
    prompts: list[str] = []
    replies: list[str] = []
    files: list[str] = []
    with path.open("r", encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                record = json.loads(line)
            except ValueError:
                continue
            if not isinstance(record, dict):
                continue
            rtype = str(record.get("type") or "")
            if rtype == "USER_INPUT" and record.get("source") == "USER_EXPLICIT":
                text = _clean_user_text(str(record.get("content") or ""))
                if text:
                    prompts.append(_shorten(text, 300))
            elif rtype == "PLANNER_RESPONSE":
                content = str(record.get("content") or "").strip()
                if content:
                    replies = [*replies[-(keep_replies - 1):], _shorten(content, 600)] if keep_replies > 1 else [
                        _shorten(content, 600)]
                calls = record.get("tool_calls") if isinstance(record.get("tool_calls"), list) else []
                for call in calls:
                    if isinstance(call, dict) and str(call.get("name") or "") in EDIT_TOOLS:
                        args = call.get("args") if isinstance(call.get("args"), dict) else {}
                        target = _parse_arg_string(args.get("Path") or args.get("TargetFile") or args.get("path"))
                        if target and target not in files:
                            files.append(target)
    if len(prompts) > max_prompts:
        prompts = [*prompts[:5], "(…)", *prompts[-(max_prompts - 5):]]
    parts = [f"Title: {session.title}", f"Folder: {session.cwd}",
             f"How it ended: {session.status.value}", "", "User messages, oldest first:"]
    parts += [f"- {p}" for p in prompts]
    if replies:
        parts += ["", "Antigravity's last replies:", *[f"- {r}" for r in replies]]
    if files:
        parts += ["", "Files edited:", ", ".join(files[-20:])]
    return "\n".join(parts)


# What is read of the index: never its raw_summary, which is most of its bytes. An older agy's index
# may lack one of these: it is then left out, as if it were empty.
INDEX_COLUMNS = ("conversation_id", "title", "preview", "step_count", "last_modified_time", "workspace_uris", "status",
                 "parent_conversation_id", "nesting_depth", "not_fully_idle", "killed")


def _rows() -> list[dict]:
    path = home() / INDEX
    if not path.exists():
        return []
    try:
        con = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True, timeout=2)
    except sqlite3.Error:
        return []
    try:
        con.row_factory = sqlite3.Row
        there = {str(row[1]) for row in con.execute("PRAGMA table_info(conversation_summaries)")}
        wanted = ", ".join(name for name in INDEX_COLUMNS if name in there)
        rows = con.execute(f"SELECT {wanted} FROM conversation_summaries").fetchall() if wanted else []
        return [dict(row) for row in rows]
    except sqlite3.Error:
        return []
    finally:
        con.close()


BACKGROUND_DIR = "tabmancer-bg"


def background_dir() -> Path:
    """The folder tabmancer's own background agy calls run in (summarize.ask): a folder of their own,
    so they are told from your conversations by it and never listed."""
    return Path(tempfile.gettempdir()) / BACKGROUND_DIR


def _is_tool_call(folder: str) -> bool:
    """A one-shot agy run a Claude Code session made through an MCP tool (antigravity_ask and the like):
    it runs in that session's scratchpad, <temp>/claude/<project>/<session>/scratchpad, or a folder in
    it. Told by the folder alone; listed as a non-terminal session is, so shown only with them (X)."""
    if not folder:
        return False
    try:
        inside = Path(os.path.relpath(_key(folder), _key(tempfile.gettempdir()))).parts
    except ValueError:  # on another drive
        return False
    return len(inside) >= 4 and inside[0].casefold() == "claude" and inside[3].casefold() == "scratchpad"


def _is_background(folder: str) -> bool:
    if not folder:
        return False
    try:
        return os.path.normcase(os.path.normpath(folder)) == os.path.normcase(os.path.normpath(background_dir()))
    except (TypeError, ValueError):
        return False


def _session_from_row(row: dict, *, opened: set[str] | None = None,
                      processes: list[tuple[int, str]] | None = None) -> Session | None:
    sid = str(row.get("conversation_id") or "")
    last = _when(row.get("last_modified_time"))
    if not sid or last is None or row.get("nesting_depth"):
        return None
    folder = _folder(row.get("workspace_uris"))
    if _is_background(folder):
        return None
    title = str(row.get("title") or row.get("preview") or "").strip()
    preview = str(row.get("preview") or "").strip()
    status = str(row.get("status") or "")
    tpath = transcript_path(sid)
    meta = _read_transcript(tpath) if tpath.is_file() else {}
    tag = meta.get("tag") or team_tag(preview) or team_tag(title)
    first_prompt = meta.get("first_prompt") or preview or title
    session = Session(
        session_id=sid,
        path=tpath if tpath.is_file() else home() / "conversations" / f"{sid}.db",
        cli="agy",
        cwd=folder,
        title=tag or _shorten(title or "(untitled)", 80),
        first_prompt=_shorten(first_prompt, 300),
        last_prompt=_shorten(meta.get("last_prompt") or "", 300),
        **_of_prompt(meta),
        last_reply=_shorten(meta.get("last_reply") or "", 400),
        closing=str(meta.get("closing") or ""),
        for_you=_for_you(sid, meta),
        answers=_for_you(sid, meta, "answers"),
        ran=list(meta.get("ran") or ()),
        asked=str(meta.get("asked") or ""),
        since=meta.get("since"),
        committed=meta.get("committed"),
        entrypoint="tool-call" if _is_tool_call(folder) else "cli",
        started=meta.get("started"),
        last_active=last,
        exit=Exit.UNKNOWN,
        size=int(meta.get("size") or row.get("step_count") or 0),
        model=str(meta.get("model") or ""),
        context=int(meta.get("context") or 0),
        files=list(meta.get("files") or ()),
        context_size=agystatus.context_size(sid),  # the window agy told its status line, when tabmancer keeps that
    )
    turn_over = bool(meta) and not meta.get("busy") and status.endswith("IDLE")
    if row.get("killed") or (row.get("not_fully_idle") and not turn_over):
        session.status = Status.CUT_OFF  # stopped while still working, unless an agy has it open (below)
    elif status.endswith("IDLE"):
        session.status = Status.DONE
    return with_live_state(session, opened=opened, processes=processes)


def _for_you(sid: str, meta: dict, what: str = "for_you") -> list[list]:
    """Session.for_you or .answers: a reply's time is its own in its conversation only."""
    return [[f"{sid}:{key}", *rest] for key, *rest in meta.get(what) or ()]


def find(days: float = 14) -> list[Session]:
    since = datetime.now() - timedelta(days=days)
    sessions = []
    rows = _rows()
    procs = _agy_processes() if rows and _running_agys is _REAL_RUNNING_AGYS else None
    opened = open_conversations(rows, processes=procs) if rows else None
    for row in rows:
        last = _when(row.get("last_modified_time"))
        if last is None or last < since:
            continue
        built = _session_from_row(row, opened=opened, processes=procs)
        if built is not None:
            sessions.append(built)
    return sessions


# --- which model an agy session runs on ----------------------------------------------------------
# Never a Claude model through agy, nor a GPT one (agy bills both to its "Claude and GPT models"
# quota): the chain's models in order, each while its quota lasts (Neon, then Hydrogen, unless
# config.json "agy_models" says otherwise), and none when all are out: the user then picks or waits.
# Any other model asked for by name (gemini-4-argon-high, say) is kept as it is. Claude Code's own
# picks (picks.py) are not touched by any of this.
#
# agy says what is left with `agy -p /usage` (1.1.11 and later): no agent turn, no quota spent,
# some 3 s. One tab-separated row per limit, e.g.
#   Gemini 4 Argon<TAB>Gemini 4 Argon Weekly Limit<TAB>37%<TAB>2026-11-25T07:02:59Z
# refresh_quota() reads it (blocking: call it off the UI thread) and keeps it in QUOTA_FILE;
# pick_model() only reads that file, so it is cheap. A run that fails on quota can be noted with
# note_out_of_quota(), which holds until the reset it names.

# The models agy's sessions get, in order, each while its quota lasts: config.json "agy_models" (a
# list of agy model ids), else these. With all of them out of quota there is no model: the one who
# starts the session picks one or waits; nothing else is put in their place.
DEFAULT_CHAIN = ("gemini-4-neon-high", "gemini-4-hydrogen-high")
CHAIN_SETTING = "agy_models"
# The /usage family a model draws on: one named after it ("Gemini 4 Argon" for Argon), else, for a
# Gemini model, "Gemini Models" (Hydrogen: a live 429 on it came with that row at 0%; Neon names no
# row of its own as of agy 1.5.15, 2026-11-23). That family has a five-hour and a weekly window:
# either at 0% is out.
SHARED_FAMILY = "Gemini Models"
MODEL_NAME = re.compile(r"^gemini-[\d.]+-([a-z]+)-(none|minimal|low|medium|high|xhigh|max)$")
EFFORT_ORDER = ("none", "minimal", "low", "medium", "high", "xhigh", "max")
EFFORT_LABELS = {
    "none": "None",
    "minimal": "Minimal",
    "low": "Low",
    "medium": "Medium",
    "high": "High",
    "xhigh": "XHigh",
    "max": "Max",
}
QUOTA_FILE = "agy_quota.json"
MODELS_FILE = "agy_models.json"
MODELS_REREAD_AFTER = 60.0  # seconds: a model list read this recent serves the next caller too
MODEL_ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{2,}$")
STALE = timedelta(hours=2)  # a /usage read older than this says nothing about now
SHOWN = timedelta(days=30)  # the stats still show a saved table this old, with its age: older says nothing
NOTED_FOR = timedelta(hours=5)  # a quota failure noted with no reset time holds this long
USAGE_SINCE = (1, 1, 11)  # older agy hands "/usage" to the model as a prompt, which spends quota
CLAUDE_WORDS = re.compile(r"claude|\b(opus|sonnet|haiku|fable)\b", re.IGNORECASE)
GPT_WORDS = re.compile(r"gpt", re.IGNORECASE)  # gpt-oss-120b, chatgpt-4o; o3/o4 are left alone
REREAD_AFTER = 30.0  # seconds: a quota read this recent serves the next caller too
NAME = clis.label("agy")  # how every word a dashboard shows names it: Antigravity, never agy
NO_MODEL = f"no {NAME} model"  # its why after it says till when: a dialog's line holds some 80 characters
UNREADABLE = f"couldn't read {NAME}'s quota"
LOW_LEFT = 15  # percent left of a model's quota from which the top bar shows it amber

_version: tuple[int, ...] | None = None  # agy's version once read; a failed read is tried again
_reading = threading.Lock()  # one `agy -p /usage` at a time; the others wait for its answer
_last_read: tuple[float, bool] | None = None  # (time.monotonic() of the last read, whether it worked)
_reading_models = threading.Lock()  # one `agy models` at a time; the others wait for its answer
_last_models_read: tuple[float, bool] | None = None  # (time.monotonic() of the last read, whether it worked)


def is_claude(model: str) -> bool:
    """A Claude model by id, alias or display name: claude-opus-5-5-high, sonnet, 'Claude Opus 5.5 (High)'."""
    return bool(CLAUDE_WORDS.search(model or ""))


def barred(model: str) -> bool:
    """A model never run through agy: Claude's, or GPT's (gpt-oss-120b-medium, chatgpt-4o), by any name."""
    return is_claude(model) or bool(GPT_WORDS.search(model or ""))


_exe = ""  # where agy was found last


def installed() -> bool:
    """Whether agy is there. Asked at each reading: every folder of PATH is looked through only while it is not where it was."""
    global _exe
    if not _exe or not os.path.isfile(_exe):
        _exe = shutil.which("agy") or ""
    return bool(_exe)


def chain() -> tuple[str, ...]:
    """The models agy's sessions get, in order: config.json "agy_models", else DEFAULT_CHAIN. A
    Claude or GPT model in that list is left out (never through agy); a list with none left, or
    no list, gives the default."""
    saved = read_json("config.json")
    listed = saved.get(CHAIN_SETTING) if isinstance(saved, dict) else None
    if isinstance(listed, list):
        models = tuple(dict.fromkeys(model_id(m) for m in listed if isinstance(m, str) and m.strip()))
        models = tuple(m for m in models if m and not barred(m))
        if models:
            return models
    return DEFAULT_CHAIN


def model_id(model: str) -> str:
    """An agy model id from its id or its display name: 'Gemini 4 Neon (High)' -> 'gemini-4-neon-high'."""
    return re.sub(r"[^a-z0-9.]+", "-", (model or "").strip().lower()).strip("-")


def chain_id(model: str) -> str:
    """The chain's id for a model written as its id or its display name ('Gemini 4 Neon (High)'); '' if none."""
    plain = model_id(model)
    return plain if plain in chain() else ""


def effort(model: str) -> str:
    """An agy model's effort tier: 'gemini-4-neon-high' -> 'high', 'Gemini 4 Neon (XHigh)' -> 'xhigh'; '' if none."""
    found = MODEL_NAME.match(model_id(model))
    return found[2] if found else ""


def effort_label(level: str) -> str:
    """Display label for an agy effort tier: 'xhigh' -> 'XHigh', 'high' -> 'High'."""
    low = (level or "").strip().lower()
    return EFFORT_LABELS.get(low, low.capitalize() if low else "")


def base_model(model: str) -> str:
    """An agy model id without its trailing effort tier: 'gemini-4-neon-high' -> 'gemini-4-neon'."""
    plain = model_id(model)
    return plain.rsplit("-", 1)[0] if MODEL_NAME.match(plain) else plain


def name(model: str) -> str:
    """A model's short name: 'gemini-4-neon-high' -> 'Neon', 'gemini-3.8-flash-high' -> 'Flash'; any
    other model as written."""
    plain = model_id(model)
    found = MODEL_NAME.match(plain)
    if found:
        return found[1].capitalize()
    base_match = re.match(r"^gemini-[\d.]+-([a-z]+)$", plain)
    return base_match[1].capitalize() if base_match else (model or "").strip()


def label(model: str) -> str:
    """An agy model as a list names it: 'gemini-4-neon-high' or 'Gemini 4 Neon (High)' -> 'Neon (High)';
    'gemini-4-neon-xhigh' -> 'Neon (XHigh)'; '' for a model that is not agy's (a Claude one, say)."""
    plain = model_id(model)
    found = MODEL_NAME.match(plain)
    if not found:
        return ""
    return f"{found[1].capitalize()} ({effort_label(found[2])})"


def parse_models(stdout: str) -> list[tuple[str, str]]:
    """Parse `agy models` output into [(model_id, display_name)] for non-barred Gemini models.

    Skips status headers ('Fetching available models...'), Claude/GPT models (barred), and internal
    orchestrator profiles.
    """
    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    for line in (stdout or "").splitlines():
        fields = _fields(line)
        if len(fields) < 2:
            continue
        mid = fields[0].strip().lower()
        display = fields[1].strip()
        if not mid or not display or not MODEL_ID_RE.fullmatch(mid):
            continue
        if barred(mid) or barred(display):
            continue
        if "orchestrator" in mid or "orchestrator" in display.lower():
            continue
        if mid not in seen:
            seen.add(mid)
            out.append((mid, display))
    return out


def _run_models(timeout: float) -> str | None:
    """stdout of `agy models`, or None when agy is missing or the command fails."""
    exe = shutil.which("agy")
    if not exe:
        return None
    done = _captured([exe, "models"], timeout)
    return done[1] if done and done[0] == 0 else None


def load_models() -> list[tuple[str, str]]:
    """Cached non-barred Antigravity models from agy_models.json as [(model_id, display_name)]."""
    saved = read_json(MODELS_FILE)
    raw = saved.get("models") if isinstance(saved, dict) else None
    if not isinstance(raw, list):
        return []
    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    for item in raw:
        if not isinstance(item, (list, tuple)) or len(item) < 2:
            continue
        mid = str(item[0] or "").strip().lower()
        display = str(item[1] or "").strip()
        if not mid or not display or barred(mid) or barred(display):
            continue
        if "orchestrator" in mid or "orchestrator" in display.lower():
            continue
        if mid not in seen:
            seen.add(mid)
            out.append((mid, display))
    return out


def refresh_models(timeout: float = 20, now: datetime | None = None) -> bool:
    """Refresh available Antigravity models via `agy models` and cache them in agy_models.json.

    Blocking: call off the UI thread. Concurrent callers share one read; reads within
    MODELS_REREAD_AFTER seconds reuse the last outcome. Never overwrites a good cache on failure.
    """
    global _last_models_read
    if not _reading_models.acquire(timeout=max(timeout, 0)):
        return bool(_last_models_read and _last_models_read[1])
    try:
        if _last_models_read is not None and time.monotonic() - _last_models_read[0] < MODELS_REREAD_AFTER:
            return _last_models_read[1]
        said = _run_models(timeout) or ""
        parsed = parse_models(said)
        if not parsed:
            _last_models_read = (time.monotonic(), False)
            return False
        now = now or datetime.now(timezone.utc)
        try:
            write_json(MODELS_FILE, {"read_at": now.isoformat(timespec="seconds"),
                                     "models": [[m, d] for m, d in parsed]}, indent=1)
        except OSError:
            pass
        _last_models_read = (time.monotonic(), True)
        return True
    finally:
        _reading_models.release()


def _effort_rank(level: str) -> tuple[int, str]:
    low = level.lower()
    return (EFFORT_ORDER.index(low) if low in EFFORT_ORDER else len(EFFORT_ORDER), low)


def available_models() -> list[tuple[str, str]]:
    """All selectable non-barred Antigravity models as [(model_id, display_name)].

    Uses cached `agy models` discovery when available (merged with `chain()` so chain models always
    appear first in chain family order); falls back to `chain()` when no discovery cache exists yet.
    """
    chain_models = chain()
    cached = load_models()
    if not cached:
        return [(m, label(m) or name(m)) for m in chain_models]
    by_id: dict[str, str] = {m: d for m, d in cached}
    for m in chain_models:
        by_id.setdefault(m, label(m) or name(m))
    # Order by family: chain families first in chain order, then other discovered families in discovery order.
    family_order: list[str] = []
    for m in (*chain_models, *(mid for mid, _ in cached)):
        base = base_model(m)
        if base not in family_order:
            family_order.append(base)
    grouped: dict[str, list[tuple[str, str]]] = {base: [] for base in family_order}
    for mid, disp in by_id.items():
        grouped.setdefault(base_model(mid), []).append((mid, disp))
    ordered: list[tuple[str, str]] = []
    for base in family_order:
        items = grouped.get(base, [])
        items.sort(key=lambda pair: (_effort_rank(effort(pair[0])), pair[0]))
        ordered.extend(items)
    return ordered


def selectable_models() -> list[str]:
    """Model ids available for selection in New Session pickers (chain + discovered non-barred models)."""
    return [mid for mid, _ in available_models()]


def model_families(models: list[tuple[str, str]] | None = None) -> list[dict]:
    """Group available Antigravity models by base family with their supported effort tiers.

    Each item is {'base': str, 'name': str, 'default': str, 'efforts': [(effort, model_id)],
    'displays': {model_id: display_name}}. Chain families appear first.
    """
    items = available_models() if models is None else models
    chain_set = set(chain())
    families: dict[str, dict] = {}
    order: list[str] = []
    for mid, disp in items:
        base = base_model(mid)
        eff = effort(mid)
        if base not in families:
            order.append(base)
            families[base] = {"base": base, "name": name(mid), "default": "", "efforts": [], "displays": {}}
        entry = families[base]
        entry["displays"][mid] = disp
        if eff and not any(e == eff for e, _ in entry["efforts"]):
            entry["efforts"].append((eff, mid))
        if not entry["default"] or mid in chain_set:
            entry["default"] = mid
    result: list[dict] = []
    for base in order:
        entry = families[base]
        entry["efforts"].sort(key=lambda pair: _effort_rank(pair[0]))
        if entry["default"] not in chain_set:
            high = next((mid for eff, mid in entry["efforts"] if eff == "high"), "")
            if high:
                entry["default"] = high
        result.append(entry)
    return result


def with_effort(model: str, level: str, models: list[tuple[str, str]] | None = None, *, strict: bool = False) -> str:
    """Resolve `model` (full id or base id) to its variant at effort `level`.

    Prefers an exact match from `available_models()` (or `models`). When `strict` is False and the
    family is a standard Gemini model without a cached match, constructs `<base>-<level>`.
    """
    lvl = (level or "").strip().lower()
    if not model or not lvl:
        return model
    base = base_model(model)
    pool = available_models() if models is None else models
    for mid, _ in pool:
        if base_model(mid) == base and effort(mid) == lvl:
            return mid
    if strict:
        return ""
    candidate = f"{base}-{lvl}"
    return candidate if MODEL_NAME.match(candidate) else model


def chain_words(model: str, models: tuple[str, ...] | None = None) -> str:
    """Where a model stands in the chain, in a few words: said where the model is picked."""
    models = models if models is not None else chain()
    if model not in models:
        return "picked by you, outside the chain"
    at = models.index(model)
    if at == 0:
        return "the first choice, while its quota lasts"
    return f"when {' and '.join(name(m) for m in models[:at])} {'is' if at == 1 else 'are'} out of quota"


def chain_line(models: tuple[str, ...] | None = None) -> str:
    """'Neon while its quota lasts, then Hydrogen; both out: you pick one or wait'."""
    models = models if models is not None else chain()
    names = [name(m) for m in models]
    first = f"{names[0]} while its quota lasts" + "".join(f", then {n}" for n in names[1:])
    return f"{first}; {'both' if len(names) == 2 else 'all'} out: you pick one or wait"


class NoModel(OSError):
    """No agy model to start with: every model of the chain is out of quota. An OSError so that
    each place that opens tabs says it, as it says a terminal that would not start."""


def _utc(value) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        found = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if found.year < 1980:
        return None  # Go's zero/epoch time (e.g. 1970-01-01T00:00:00Z): never set
    return found if found.tzinfo else found.replace(tzinfo=timezone.utc)


PERCENT = re.compile(r"^\s*(<)?\s*(\d+(?:[.,]\d+)?)\s*%?\s*$")


def _percent(value) -> float | None:
    """'37%' -> 37.0, '37,5%' -> 37.5, '<1%' -> 0.5 (some left, under one); None when it is no share."""
    found = PERCENT.match(str(value))
    if not found:
        return None
    number = float(found[2].replace(",", "."))
    return number / 2 if found[1] else number


def _fields(line: str) -> list[str]:
    """A /usage line's fields: split at tabs, or else at runs of two spaces or more."""
    parts = line.split("\t") if "\t" in line else re.split(r"\s{2,}", line.strip())
    return [part.strip() for part in parts]


def parse_usage(stdout: str) -> list[list[str]]:
    """agy's /usage table as [family, limit, remaining, resets] rows; lines that are not one are left out."""
    rows = []
    for line in (stdout or "").splitlines():
        fields = _fields(line)
        if len(fields) >= 3 and fields[0] and _percent(fields[2]) is not None:
            rows.append([fields[0], fields[1], fields[2], fields[3] if len(fields) > 3 else ""])
    return rows


def _families(model: str, rows: list) -> set[str]:
    """The /usage families a model draws on, as the rows name them: a family named after the model
    ('Gemini 4 Argon'), else the shared one for a Gemini model; none for another model."""
    plain = model_id(model)
    short = name(plain).lower()
    named = {str(row[0]).strip() for row in rows if row and MODEL_NAME.match(plain)
             and re.search(rf"\b{re.escape(short)}\b", str(row[0]).lower())}
    if named:
        return named
    return {SHARED_FAMILY} if plain.startswith("gemini") else set()


def load_quota() -> dict:
    """What is known of agy's quota, as saved in agy_quota.json; every key is always there:

    - 'read_at': str, UTC ISO time of the last /usage read that gave a table; '' when none. A read
      older than STALE (2 h) says nothing about now.
    - 'rows': list of [family, limit, remaining, resets, ...] as /usage printed them, all str:
      ["Gemini 4 Argon", "Gemini 4 Argon Weekly Limit", "37%", "2026-11-25T07:02:59Z"]. remaining
      reads with _percent() ("37,5%", "<1%"); _families() says which family a model draws on.
    - 'out': {model id: UTC ISO time it is back}: models noted out of quota (note_out_of_quota).
    - 'unreadable': str, UTC ISO time agy last answered something that was no table; '' otherwise.

    For a front end, standing() and quota_view() turn this into percent left and local times."""
    saved = read_json(QUOTA_FILE)
    saved = saved if isinstance(saved, dict) else {}
    rows, out = saved.get("rows"), saved.get("out")
    rows = rows if isinstance(rows, list) else []
    out = out if isinstance(out, dict) else {}
    return {"read_at": str(saved.get("read_at") or ""),
            "rows": [r for r in rows if isinstance(r, list) and len(r) >= 3],
            "out": {str(k): str(v or "") for k, v in out.items()},
            "unreadable": str(saved.get("unreadable") or "")}


def _save_quota(data: dict) -> None:
    write_json(QUOTA_FILE, data, indent=1)


def _change_quota(change: Callable[[dict], object]) -> dict | None:
    """What is known of agy's quota read, changed in place by change and saved, one process at a time (config.locked):
    agy's hooks, the dashboard and a team's bus all note here. What was saved, or None when it was not: another
    process held the lock too long (UI_TRIES on the main thread), or the file could not be read or written. The file
    is as it was then, and nobody is told: a note that is not kept costs one failed run at most."""
    try:
        with locked(QUOTA_FILE, tries_here()):
            if kept_json(QUOTA_FILE, aside=True) is None:
                return None  # held, or not ours to write over
            data = load_quota()
            change(data)
            _save_quota(data)
            return data
    except OSError:  # config.Busy too
        return None


def note_out_of_quota(model: str, resets: datetime | None = None, now: datetime | None = None) -> bool:
    """Remember that a model failed on quota, until resets (or NOTED_FOR from now), or until a fresh
    /usage read shows its quota has some left. False when that could not be kept (_change_quota)."""
    model_id = chain_id(model) or (model or "").strip().lower()
    if not model_id:
        return False
    now = now or datetime.now(timezone.utc)
    until = (resets or now + NOTED_FOR).astimezone(timezone.utc).isoformat(timespec="seconds")
    return _change_quota(lambda data: data["out"].update({model_id: until})) is not None


def _captured(argv: list[str], timeout: float, env: dict[str, str] | None = None) -> tuple[int, str] | None:
    """(exit code, stdout) of a short agy command, or None when it failed to start or ran out of
    time. The time is a hard one: subprocess.run's kills agy alone, and a child of agy still holding
    the pipe kept the read waiting after it (Windows); here the whole tree goes, and the read after
    that waits 2 s at most."""
    try:
        proc = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
                                text=True, encoding="utf-8", errors="replace", env=env,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except OSError:
        return None
    try:
        out, _ = proc.communicate(timeout=timeout)
        return proc.returncode, out or ""
    except subprocess.TimeoutExpired:
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True, check=False,
                           timeout=10, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        else:
            proc.kill()
        try:
            proc.communicate(timeout=2)
        except subprocess.TimeoutExpired:
            pass
        return None
    except (OSError, subprocess.SubprocessError):
        return None


def _agy_version() -> tuple[int, ...]:
    """agy's version, (1, 5, 13); () when it could not be read, which is tried again next time."""
    global _version
    if _version is None:
        exe = shutil.which("agy")
        done = _captured([exe, "--version"], 10) if exe else None
        found = re.search(r"(\d+)\.(\d+)\.(\d+)", done[1]) if done else None
        if found is None:
            return ()
        _version = tuple(int(n) for n in found.groups())
    return _version


def _run_usage(timeout: float) -> str | None:
    """stdout of `agy -p /usage`, or None. Only on an agy that answers it itself (no quota spent)."""
    exe = shutil.which("agy")
    version = _agy_version()
    if not exe or not version or version < USAGE_SINCE:
        return None
    # No shell, and MSYS_NO_PATHCONV: started from Git Bash, "/usage" would become a path and go
    # to the model as a prompt.
    done = _captured([exe, "--print-timeout", "20s", "-p", "/usage"], timeout,
                     env={**os.environ, "MSYS_NO_PATHCONV": "1"})
    return done[1] if done and done[0] == 0 else None


def refresh_quota(timeout: float = 25, now: datetime | None = None) -> bool:
    """Read agy's quota now and keep it for pick_model(). Blocks for a few seconds: never on the UI
    thread. False when it could not be read (no agy, too old, or a table it did not recognise) or kept.
    Callers at the same moment (the n dialog and the router, say) share one read: the others wait
    for it, no longer than their own timeout, and a read under REREAD_AFTER seconds old is not made
    again."""
    global _last_read
    if not _reading.acquire(timeout=max(timeout, 0)):
        return bool(_last_read and _last_read[1])
    try:
        if _last_read is not None and time.monotonic() - _last_read[0] < REREAD_AFTER:
            return _last_read[1]
        done = _refresh(timeout, now)
        _last_read = (time.monotonic(), done)
        return done
    finally:
        _reading.release()


def _refresh(timeout: float, now: datetime | None) -> bool:
    noted = load_quota()["out"]  # before agy is asked: it takes seconds, and the file is not locked meanwhile
    said = _run_usage(timeout) or ""
    rows = parse_usage(said)
    now = now or datetime.now(timezone.utc)
    read_at = now.isoformat(timespec="seconds")
    if not rows:
        if said.strip():  # agy answered, but not with a table this can read: said where the pick is
            _change_quota(lambda data: data.update(unreadable=read_at))
        return False

    def still_out(model: str, until: str) -> bool:
        """A note holds until its time, unless a family named after the model shows some left: the
        shared family having some says nothing of one model's own quota ("Individual quota reached").
        One made while agy was asked is newer than its table, which says nothing of it."""
        if (_utc(until) or now) <= now:
            return False
        if noted.get(model) != until:
            return True
        own = _families(model, rows) - {SHARED_FAMILY}
        shares = [_percent(remaining) for family, _, remaining, *_ in rows if family.strip() in own]
        return not shares or min(s or 0 for s in shares) <= 0

    def take(data: dict) -> None:
        data.update(read_at=read_at, rows=rows, unreadable="",
                    out={model: until for model, until in data["out"].items() if still_out(model, until)})

    kept = _change_quota(take)
    _keep_reading({"read_at": read_at, "rows": rows})  # a history of its own, kept either way
    return kept is not None


def _keep_reading(data: dict) -> None:
    """Keep this read's table in the stats' history of agy's quota, at the time it was read."""
    from . import usage

    read_at, limits = quota_limits(data)
    if read_at is not None and limits:
        usage.record(limits, now=read_at, name=usage.AGY_HISTORY)  # an OSError is its own to swallow


def _fresh(quota: dict, now: datetime) -> datetime | None:
    """When the saved /usage table was read, if that still says something about now."""
    read_at = _utc(quota["read_at"])
    return read_at if read_at is not None and now - read_at <= STALE else None


def _out_until(model: str, quota: dict, now: datetime) -> datetime | None:
    """When a model is back if it is out of quota now; None when it is not known to be out. Out by
    a note on it (only on it: one model's 429 says nothing of another's quota, so the next in the
    chain is tried), or by any of its family's rows at 0% (a five-hour window and a weekly one each
    count: then every model of that family is out); back once the last of those lifts."""
    backs = []
    for noted, until in quota["out"].items():
        if noted == model:
            back = _utc(until) or now + NOTED_FOR
            if back > now:
                backs.append(back)
    read_at = _fresh(quota, now)
    if read_at is not None:
        families = _families(model, quota["rows"])
        for family, _, remaining, *rest in quota["rows"]:
            if family.strip() in families and _percent(remaining) == 0:
                back = _utc(rest[0] if rest else "") or read_at + STALE
                if back > now:
                    backs.append(back)
    return max(backs) if backs else None


def _left(model: str, quota: dict, now: datetime) -> str:
    """'37% of its week left' from a fresh read, or '' when it is not known."""
    if _fresh(quota, now) is None:
        return ""
    families = _families(model, quota["rows"])
    found = [(limit, remaining) for family, limit, remaining, *_ in quota["rows"] if family.strip() in families]
    if not found:
        return ""
    limit, remaining = min(found, key=lambda row: _percent(row[1]) or 0)
    span = "5 hours" if "five" in limit.lower() else "week" if "week" in limit.lower() else "limit"
    return f"{remaining} of its {span} left"


def _when_back(moment: datetime) -> str:
    return moment.astimezone().strftime("%b %d %H:%M")


def pick_model(usage: dict | None = None, now: datetime | None = None, start: str = "") -> tuple[str, str]:
    """The model an agy session should run on, and why: the first of the chain (chain()) not known
    to be out of quota, from `start` on when given. ('', why) when every one is out ("Neon and
    Hydrogen out until Nov 23 12:16: pick one or wait"): nothing else is put in their place, the
    one who starts the session decides. ('', why) too when there is no agy. Never a Claude or GPT
    model. Reads only the saved quota (refresh_quota() reads agy's), so it is cheap; never raises."""
    if not installed():
        return "", f"{NAME} is not installed"
    return _pick(usage, now, start)


def _quota(usage: dict | None) -> dict:
    quota = usage if usage is not None else load_quota()
    return {"read_at": str(quota.get("read_at") or ""), "rows": list(quota.get("rows") or []),
            "out": dict(quota.get("out") or {}), "unreadable": str(quota.get("unreadable") or "")}


def _pick(usage: dict | None, now: datetime | None, start: str) -> tuple[str, str]:
    models = chain()
    try:
        quota = _quota(usage)
        now = now or datetime.now(timezone.utc)
        skipped: list[tuple[str, datetime]] = []
        for model in models[models.index(start) if start in models else 0:]:
            back = _out_until(model, quota, now)
            if back is not None:
                skipped.append((model, back))
                continue
            if skipped:
                gone = "; ".join(f"{name(m)} out of quota until {_when_back(b)}" for m, b in skipped)
                return model, f"{gone}: {name(model)} next"
            left = _left(model, quota, now)
            if left:
                return model, f"{name(model)}: {left}"
            if _fresh(quota, now) is not None:
                return model, f"{name(model)} first"
            unreadable = _utc(quota["unreadable"])
            known = unreadable is not None and now - unreadable <= STALE
            return model, f"{name(model)} first ({UNREADABLE if known else 'quota not read yet'})"
        return "", out_words(skipped)
    except Exception:  # noqa: BLE001 - a guess beats a crash: the chain's first
        return models[0], f"{name(models[0])} first ({UNREADABLE})"


PICK_OR_WAIT = ": pick one or wait"  # where you choose (a dialog): the end of out_words


def out_words(skipped: list[tuple[str, datetime]]) -> str:
    """'Neon and Hydrogen out until Nov 23 12:16: pick one or wait', short: a dialog's line holds
    some 80 characters. The time is when the first of them is back."""
    names = [name(m) for m, _ in skipped]
    back = min(b for _, b in skipped)
    who = " and ".join(names) if len(names) <= 2 else f"all {NAME} models"
    return f"{who} out until {_when_back(back)}{PICK_OR_WAIT}"


def resolve(model: str = "", usage: dict | None = None, now: datetime | None = None) -> tuple[str, str]:
    """The model an agy session is started with, for what was asked: the one guard on the way to
    `agy --model`. Empty or "auto" gives the chain's model by quota; a chain model is kept (the
    chain goes on from it if that one is out); a Claude or GPT model gives the chain's, with a note
    saying so; any other model is kept as asked (a model typed is the user's choice, Argon too).
    Never "auto". ('', why) when the chain is needed and all of it is out of quota: the caller
    asks, or refuses where it can be seen; it never picks another model."""
    word = (model or "").strip()
    if word and word.lower() != "auto" and not barred(word) and not chain_id(word):
        return word, ""
    asked = chain_id(word)
    picked, why = _pick(usage, now, asked)
    if asked:
        return picked, ("" if picked == asked else why)
    if barred(word):
        # With the chain out, only why: the short line a dialog holds (the model asked for is not run anyway).
        return picked, f"{word} never runs through {NAME}: {name(picked)} instead ({why})" if picked else why
    return picked, why


def no_model(why: str) -> NoModel:
    return NoModel(f"{NO_MODEL}: {why}" if why else NO_MODEL)


def wait_words(why: NoModel) -> str:
    """Why it would not open, where nothing is chosen (a session's preview): which models are out and
    until when, and that nothing opens it until the quota is back. Never another model."""
    said = str(why).removeprefix(NO_MODEL).removeprefix(": ").removesuffix(PICK_OR_WAIT)
    return f"{said or NO_MODEL}: nothing opens it until the quota is back"


def model_flags(model: str, options: tuple[str, ...] | list[str] = (), session_id: str = "",
                usage: dict | None = None, now: datetime | None = None) -> tuple[list[str], list[str], str]:
    """For an agy command line: (--model flags to add, the options with any --model in them made
    safe, a note when a model was replaced). A --model X or --model=X in the options goes through
    resolve() too. With no model of its own, a new session (no session_id) gets the chain's; a
    resumed one keeps the model its transcript says it ran on while that is one of the chain, else
    (Argon from an older chain, a Claude or GPT one, not known) it gets the chain's. "auto" never
    reaches agy. Raises NoModel when the chain is needed and all of it is out of quota: the tab
    is not opened, and why is said, rather than another model run in its place."""
    opts, notes, found = list(options), [], False
    for index, word in enumerate(opts):
        value = opts[index + 1] if word == "--model" and index + 1 < len(opts) else (
            word.split("=", 1)[1] if word.startswith("--model=") else None)
        if value is None:
            continue
        found = True
        safe, note = resolve(value, usage, now)
        if not safe:
            raise no_model(note)
        notes += [note] if note and (barred(value) or chain_id(value)) else []
        if word == "--model":
            opts[index + 1] = safe
        else:
            opts[index] = f"--model={safe}"
    if found:
        return [], opts, "; ".join(notes)
    word = (model or "").strip()
    if not word and session_id:
        ran_on = str(_read_transcript(transcript_path(session_id)).get("model") or "")
        if ran_on and chain_id(ran_on):
            return [], opts, ""  # it goes on with the model it ran on
        safe, why = resolve("", usage, now)
        if not safe:
            raise no_model(why)
        if not ran_on:
            return ["--model", safe], opts, ""
        said = f"never runs through {NAME}" if barred(ran_on) else "is not in the chain"
        return ["--model", safe], opts, f"it ran on {ran_on}, which {said}: {why}"
    safe, note = resolve(word, usage, now)
    if not safe:
        raise no_model(note)
    return ["--model", safe], opts, note if barred(word) or chain_id(word) else ""


# --- what the dashboard shows of agy's quota -------------------------------------------------------
# Read from the saved quota only (load_quota): showing it never runs agy.

def _local(moment: datetime | None) -> datetime | None:
    """A moment as local time without a zone, as the dashboard's other times are (Unix epoch 1970 -> None)."""
    if moment is None or moment.year <= 1970:
        return None
    try:
        return moment.astimezone().replace(tzinfo=None)
    except OSError:
        return None


def standing(model: str, usage: dict | None = None, now: datetime | None = None) -> dict:
    """How a model stands: {'model', 'name', 'left': percent of its tightest limit left (None when
    not known), 'span': 'week' | '5 hours' | 'limit' | '', 'back': when it is back if it is out of
    quota now, else None}. Only what a fresh read (or a noted failure) says; never runs agy."""
    plain = chain_id(model) or (model or "").strip()
    out = {"model": plain, "name": name(plain), "left": None, "span": "", "back": None}
    try:
        quota = _quota(usage)
        now = now or datetime.now(timezone.utc)
        out["back"] = _local(_out_until(plain, quota, now))
        if _fresh(quota, now) is not None:
            families = _families(plain, quota["rows"])
            found = [(limit, _percent(remaining)) for family, limit, remaining, *_ in quota["rows"]
                     if family.strip() in families]
            if found:
                limit, left = min(found, key=lambda row: row[1] if row[1] is not None else 101)
                out["left"] = left
                out["span"] = "5 hours" if "five" in limit.lower() else "week" if "week" in limit.lower() else "limit"
        if out["back"] is not None:
            out["left"] = 0.0
    except Exception:  # noqa: BLE001 - nothing known beats a crash in a view
        return {**out, "left": None, "span": "", "back": None}
    return out


def quota_limits(quota: dict | None = None) -> tuple[datetime | None, list]:
    """The saved /usage table as plan limits: (when it was read, local time, usage.Limit per row). Limit
    percent is how much is USED, as Claude's are (the table says what is left); the label is 'agy <family>
    <window>' ('agy Gemini Models 5h'). Whatever age the table is: the caller says how old it is. Rows
    that give no share are left out."""
    from .usage import Limit

    quota = quota if quota is not None else load_quota()
    read_at = _local(_utc(str(quota.get("read_at") or "")))
    limits = []
    for family, limit, remaining, *rest in quota.get("rows") or []:
        left = _percent(remaining)
        if left is None:
            continue
        text = str(limit).lower()
        span = "5h" if "five" in text else "week" if "week" in text else "limit"
        limits.append(Limit(f"agy {str(family).strip().replace('Models', 'models')} {span}", int(max(0.0, min(100.0, 100 - left))),
                            _local(_utc(str(rest[0] if rest else ""))), ""))
    return read_at, limits


def status_limits(entry: dict | None = None) -> tuple[datetime | None, list]:
    """The quota agy told its status line (agystatus.latest) as plan limits, as quota_limits gives them:
    (when it was kept, local time; usage.Limit per bucket, labelled 'agy <bucket>'). None and [] when
    tabmancer keeps nothing of it. The bucket names are agy's own."""
    from .usage import Limit

    entry = entry if entry is not None else agystatus.latest()
    if not entry or not entry.get("quota"):
        return None, []
    saved = datetime.fromtimestamp(float(entry["saved_at"]))
    limits = []
    for bucket, fields in entry["quota"].items():
        left = fields.get("remaining_fraction")
        if left is None or fields.get("disabled"):
            continue
        resets = None
        if fields.get("reset_in_seconds") is not None:
            resets = saved + timedelta(seconds=float(fields["reset_in_seconds"]))
        elif fields.get("reset_time"):
            resets = _local(_utc(str(fields["reset_time"])))
        limits.append(Limit(f"agy {bucket}", int(max(0.0, min(100.0, 100 - left * 100))), resets, ""))
    return (saved, limits) if limits else (None, [])


def quota_readings(days: float = 7, now: datetime | None = None, quota: dict | None = None,
                   entry: dict | None = None) -> list:
    """agy's quota as usage.Readings for the stats: the table of each /usage read kept in the last `days`
    (usage.AGY_HISTORY, one per read: agy is asked only when a session opens, the router asks or a run fails,
    so they are sparse), the saved table as the newest when it is not among them yet (whatever its age up to
    SHOWN: the stats say how old it is), and the status line's quota when that is newer than the table.
    Oldest first; at is when agy told it, not now."""
    from . import usage

    now = now or datetime.now()
    found = usage.history(days, now, name=usage.AGY_HISTORY)
    read_at, limits = quota_limits(quota)
    if read_at is not None and limits and now - read_at <= SHOWN and not any(
            r.at == read_at.replace(microsecond=0) for r in found):
        found += [usage.Reading(read_at.replace(microsecond=0), limit.label, limit.percent, limit.resets)
                  for limit in limits]
    saved, fresh = status_limits(entry)
    if saved is not None and fresh and (read_at is None or saved > read_at) and now - saved <= SHOWN:
        found += [usage.Reading(saved.replace(microsecond=0), limit.label, limit.percent, limit.resets)
                  for limit in fresh]
    return sorted(found, key=lambda r: r.at)


def read_when(read_at: datetime, now: datetime | None = None) -> str:
    """When a /usage table was read, for a quota that is too old to say anything: its time of day for a read
    made in the last day ('09:12'), else how many days ago ('9d ago'): a bare time of a read from some other
    day looks like today's. read_at and now are local times. The table is only read again when a new session
    is opened, a router run asks, or an agy session ends in failure: no timer does it."""
    days = ((now or datetime.now()) - read_at).days
    return f"{read_at:%H:%M}" if days < 1 else f"{days}d ago"


def quota_view(usage: dict | None = None, now: datetime | None = None) -> dict:
    """agy's quota for the dashboard: {'read_at': local time of the /usage read or None, 'unreadable':
    bool, 'chain': [standing() of each model in chain()], 'pick': the model a new session gets ('' when
    all are out), 'why'};
    {} when agy is not installed."""
    if not installed():
        return {}
    quota = usage if usage is not None else load_quota()
    now = now or datetime.now(timezone.utc)
    pick, why = _pick(quota, now, "")
    read_at = _utc(str(quota.get("read_at") or ""))
    unreadable = _utc(str(quota.get("unreadable") or ""))
    return {"read_at": _local(read_at), "unreadable": unreadable is not None and now - unreadable <= STALE,
            "chain": [standing(model, quota, now) for model in chain()], "pick": pick, "why": why}


def all_out(usage: dict | None = None, now: datetime | None = None) -> datetime | None:
    """When the first model of the chain is back, if every one is out of quota now; else None.
    Reads only the saved quota."""
    try:
        quota = _quota(usage)
        now = now or datetime.now(timezone.utc)
        backs = [_out_until(model, quota, now) for model in chain()]
    except Exception:  # noqa: BLE001 - not known to be out
        return None
    return None if any(back is None for back in backs) else min(b for b in backs if b is not None)


def bar_limits(usage: dict | None = None, now: datetime | None = None) -> list:
    """Shared Antigravity quota rows for the chain's models as usage.Limit objects (used %, 5h before week),
    matching Claude Code and Codex in the top bar. Never duplicates models that share a family bucket, and
    returns [] when the saved quota is missing or stale (unless every chain model is noted out locally)."""
    from .usage import Limit

    now = now or datetime.now(timezone.utc)
    local_now = _local(now)
    quota = _quota(usage)
    back = all_out(quota, now)
    out: list[tuple[int, str, object]] = []
    if _fresh(quota, now) is not None:
        rows = quota.get("rows") or []
        families: set[str] = set()
        for model in chain():
            families.update(_families(model, rows))
        multi = len(families) > 1
        seen: dict[tuple[str, str], Limit] = {}
        for family, limit, remaining, *rest in rows:
            fam = str(family).strip()
            if fam not in families:
                continue
            left = _percent(remaining)
            if left is None:
                continue
            text = str(limit).lower()
            span = "5h" if "five" in text else "week" if "week" in text else "limit"
            used = round(max(0.0, min(100.0, 100.0 - left)))
            resets = _local(_utc(str(rest[0] if rest else "")))
            if resets is not None and local_now is not None and resets <= local_now:
                used, resets = 0, None
            label = f"{NAME} {fam.replace('Models', 'models')} {span}" if multi else f"{NAME} {span}"
            key = (fam, span)
            prev = seen.get(key)
            if prev is None or used > prev.percent:
                seen[key] = Limit(label, used, resets, f"{resets:%b %d, %H:%M}" if resets else "")
        rank = {"5h": 0, "week": 1}
        for (_fam, span), lim in seen.items():
            out.append((rank.get(span, 2), lim.label, lim))
    limits = [lim for _, _, lim in sorted(out, key=lambda item: (item[0], item[1]))]
    if back is not None:
        local_back = _local(back)
        if limits:
            if all(lim.percent < 100 for lim in limits):
                first = limits[0]
                limits[0] = Limit(first.label, 100, local_back or first.resets, first.resets_text)
        else:
            limits = [Limit(f"{NAME} 5h", 100, local_back, f"{local_back:%b %d, %H:%M}" if local_back else "")]
    return limits


def bar_view(usage: dict | None = None, now: datetime | None = None) -> dict:
    """Antigravity's quota as the dashboard's top bar, monitor, and Bit show it, with no UI in it.
    From the saved quota only: it never runs agy. {} when agy is not installed; else

    - 'limits': [usage.Limit] for the chain's shared Gemini quota windows (5h, week; used % + reset time),
      rendered in the exact same 8-cell bar style as Claude Code and Codex; [] when not read or stale.
    - 'parts': [(words, tone)] compact summary for pills or stale/unread fallback
      ('Antigravity 5h 52%', 'ok') or ('Antigravity quota not read', 'unknown').
    - 'all_out': when the first model is back (local time) while every model is out; else None.
    - 'said': what Bit says while all are out ('Antigravity: Neon and Hydrogen out until …'); else ''.
    """
    now = now or datetime.now(timezone.utc)
    usage = usage if usage is not None else load_quota()  # read once for all of it
    view = quota_view(usage, now)
    if not view:
        return {}
    limits = bar_limits(usage, now)
    if limits:
        parts = [
            (f"{lim.label} {lim.percent}%", "ok" if lim.percent < 60 else "low" if lim.percent < 85 else "out")
            for lim in limits
        ]
    else:
        read_at = view["read_at"]
        parts = [(f"{NAME} quota not read" if read_at is None else f"{NAME} quota read {read_when(read_at)}", "unknown")]
    back = all_out(usage, now)
    said = ""
    if back is not None:
        quota = _quota(usage)
        said = f"{NAME}: " + out_words([(m, b) for m in chain() if (b := _out_until(m, quota, now)) is not None])
    return {"limits": limits, "parts": parts, "all_out": _local(back), "said": said}


# --- a run that failed on quota ----------------------------------------------------------------
# agy's error for it: "RESOURCE_EXHAUSTED (429): Individual quota reached ... Resets in 4h7m". A 429
# that says "overloaded" (capacity), or a rate limit that names no quota, passes in minutes: not noted.

QUOTA_ERROR = re.compile(r"resource[_ ]exhausted|quota (?:reached|exceeded|exhausted)|individual quota|"
                         r"out of quota", re.IGNORECASE)
RESETS_IN = re.compile(r"resets?\s+in\s+~?\s*((?:\d+(?:[.,]\d+)?\s*(?:d|h|m|s)\w*\s*)+)", re.IGNORECASE)
SPAN = re.compile(r"(\d+(?:[.,]\d+)?)\s*(d|h|m|s)", re.IGNORECASE)
SECONDS = {"d": 86400, "h": 3600, "m": 60, "s": 1}


def resets_in(text: str) -> timedelta | None:
    """'Resets in 4h7m' -> 4 h 7 min; '1d2h', '~75h', '35m', '45s' too; None when it says no time."""
    found = RESETS_IN.search(text or "")
    if found is None:
        return None
    seconds = sum(float(n.replace(",", ".")) * SECONDS[unit.lower()] for n, unit in SPAN.findall(found[1]))
    return timedelta(seconds=seconds) if seconds > 0 else None


def _quota_model(model: str) -> str:
    """The chain model whose quota a model draws on: its own id for a chain model, by its id or
    display name; the chain's model of the same name at another effort ('Gemini 4 Hydrogen (Low)');
    else its id ('Gemini 3.8 Flash (High)' -> 'gemini-3.8-flash-high')."""
    found = chain_id(model)
    if found:
        return found
    plain = model_id(model)
    for chain_model in chain():
        if name(chain_model).lower() in plain.split("-"):
            return chain_model
    return plain


def note_quota_error(text: str, model: str, now: datetime | None = None) -> datetime | None:
    """For a failed agy run's error text: when it says the model is out of quota, note it (its whole
    family) until the time it gives ("Resets in 4h7m"), or NOTED_FOR when it gives none, and return
    that time (UTC). None, and nothing noted, for any other error (a 429 'overloaded', say). model:
    the one the run used, its id or display name."""
    if not text or not QUOTA_ERROR.search(text) or not (model or "").strip():
        return None
    now = now or datetime.now(timezone.utc)
    back = now + (resets_in(text) or NOTED_FOR)
    note_out_of_quota(_quota_model(model), back, now)
    return back
