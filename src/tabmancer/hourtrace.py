"""What one session did when, read out of its transcript as it grows: at work from and to, the calls it made and how
each ended, the questions it asked, and when you wrote. For the last hour (lasthour), whatever CLI wrote the file.

A transcript can be hundreds of megabytes: the first reading begins a little before the time asked for, found by
halving, and each later one where the last stopped. Times are epoch seconds. No word of yours is kept."""

from __future__ import annotations

import json
import os
import re
from bisect import bisect_right
from collections.abc import Callable
from dataclasses import dataclass
from itertools import islice
from pathlib import Path
from typing import BinaryIO

from . import agy, codex
from .lasthour import ASKS, FAILED, LIMIT, NEEDS, OK, TURNED_DOWN, WORKING, Act
from .launch import CONTINUE_BECAUSE, DEFAULT_CONTINUE_PROMPT, continue_prompt
from .sessions import (
    CLAUDE_TAG,
    LOCAL_PREFIXES,
    TASK_DONE,
    TASK_NAMED,
    Status,
    _conversation_status,
    _is_real_prompt,
    _shorten,
    _text,
    _tool_action,
    questions_asked,
    typed_mid_turn,
    whole_lines,
    work_of,
)
from .sessions import commits as makes_commit
from .talk import STARTED

SILENT = 15 * 60.0  # nothing written this long and no call that runs: it was not at work, its process had gone
LONG = 60.0  # a call that took longer to begin, or to end where its beginning is not told, may have waited for your OK
JOINED = 3.0  # a turn begun this soon after the last one is the same work
BEFORE = 256 * 1024  # bytes read ahead of the time asked for: what it was in the middle of
RAN_MOST = 160  # letters kept of a command
HUGE = 200_000  # bytes: of a longer record that gives back what a tool said (a picture, a file) only the ends are read
GIVEN_BACK = re.compile(rb'"tool_use_id":"([^"]+)"')
STAMP = re.compile(rb'"(?:timestamp|created_at)":\s*"([^"]+)"')
BUS_WORDS = re.compile(r"Messages from your team\b|You are taking over from an earlier |You are the new lead of the team ")
# The words of a call that only reads or sends messages, or its command (tabmancer team, the script agy runs for it)
MESSAGES = re.compile(r"^(?:Msg →|Messaging|team \w+$)|\bteam (?:send|listen|who)\b|teambus_cli")
SAID_NO = "The user doesn't want to "  # what a call turned down gives back, in Claude Code
NEVER_ASKED = ("Agent", "Task", "ToolSearch", "SendMessage", "TaskOutput", "TaskStop", "Monitor", "ListAgents")
EXIT_CODE = re.compile(r"^Command exited with code (-?\d+)\.", re.MULTILINE)  # agy's, near the top of what it gives back
CONTINUED = (DEFAULT_CONTINUE_PROMPT, *CONTINUE_BECAUSE.values())  # what continues a session, by itself at the limit's end
COMPLETED = re.compile(r"^Completed At: (\S+)", re.MULTILINE)
TASK_FAILED = re.compile(r"<status>(?:failed|killed|stopped)</status>")
FIRST_COMMAND = re.compile(r'"cmd"\s*:\s*("(?:[^"\\]|\\.)*")')  # the first command in the script Codex runs its calls by


@dataclass
class Turn:
    """A stretch as it is being read: work, a question, a wait for the limit."""

    start: float
    end: float | None
    state: str
    reply: str = ""  # the reply that ended it: more of the same one takes it up again
    over: bool = False  # it came to its end; False: it goes on, or stopped with its process


@dataclass
class Call:
    at: float
    words: str
    ran: str
    begun: float | None = None  # when it really began (after your OK), where the CLI says so
    end: float | None = None
    ended: str = ""
    waits: bool = False  # may have needed your OK
    commits: bool = False  # it runs git commit
    left: float | None = None  # when it was left to run in the background: the next one began then


def seconds(moment) -> float | None:
    return moment.timestamp() if moment is not None else None


def ours(text: str) -> bool:
    """Words tabmancer gave a session, not you."""
    text = text.lstrip()
    return bool(STARTED.match(text) or BUS_WORDS.match(text) or text.startswith(CONTINUED) or text.strip() == continue_prompt())


class Trace:
    """One transcript from `begin` on, read on by read()."""

    def __init__(self, path: Path, cli: str, begin: float) -> None:
        self.path, self.cli, self.begin = path, cli, begin
        self.offset = -1  # not read yet
        self.turns: list[Turn] = []
        self.calls: dict[str, Call] = {}
        self.open: dict[str, Call] = {}  # those of them with no result yet, those left in the background aside
        self.you: list[float] = []  # you wrote, or answered
        self.here: list[float] = []  # ...or did something else in it: stopped it, turned a call down, typed a command
        self.unsure: list[tuple[float, float]] = []  # when it may have waited for your OK
        self.faults: list[float] = []  # when an error of the API, not the usage limit, ended a turn
        self.last = 0.0  # when the last record was written
        self.prior = 0.0  # ...and the one before it
        self.cwd = ""
        self.sure = False  # a mode that never asks
        self.starts: dict[str, float] = {}  # begun, and the call itself not written down yet: Claude Code does it in that order
        # Begun long after they were asked for, behind another of the same reply or your OK: each with those others.
        self.late: list[tuple[Call, list[Call]]] = []
        self.tells = False  # this transcript says when its calls begin: one without that is of a kind that asks nobody
        self.tasks: dict[str, str] = {}  # a background command's own id -> its call's
        self.reply = ""  # the reply being read
        self.queue: list[str] = []  # agy's calls with no result yet, in order: its results name none

    # --- what the readers tell --------------------------------------------------------------------

    def tick(self, at: float) -> None:
        """A record written then. After a long silence with nothing running, what went on had ended before it."""
        turn = self.turns[-1] if self.turns else None
        if (turn is not None and turn.end is None and turn.state == WORKING and at - self.last > SILENT
                and not self.open):
            turn.end = max(self.last, turn.start)
        self.prior, self.last = self.last, max(self.last, at)

    def work(self, at: float, reply: str = "") -> None:
        """At work from then on, if it was not."""
        turn = self.turns[-1] if self.turns else None
        if turn is not None and turn.state == WORKING:
            if turn.end is None:
                return
            if at - turn.end < JOINED or (reply and reply == turn.reply):
                turn.end, turn.over = None, False
                return
        elif turn is not None and turn.end is None:
            turn.end = max(at, turn.start)
        self.turns.append(Turn(at, None, WORKING))

    def rest(self, at: float, then: str = "") -> None:
        """Its turn is over; then: what it stands in from there on (a question, the limit), "": it rests."""
        turn = self.turns[-1] if self.turns else None
        if turn is not None and turn.end is None and turn.state != then:
            turn.end, turn.reply, turn.over = max(at, turn.start), self.reply, True
        if then and (turn is None or turn.end is not None):
            self.turns.append(Turn(at, None, then))

    def fault(self, at: float) -> None:
        self.rest(at)
        if self.turns:
            self.faults.append(self.turns[-1].end)

    def prompt(self, at: float) -> None:
        """Something new to do: the calls with no result never get one."""
        self.leave(at)
        self.queue.clear()
        self.starts.clear()
        self.work(at)

    def leave(self, at: float) -> None:
        """It goes on without the results that are not there: how those calls went is not known, nor when they ended."""
        if self.open:
            self.open.clear()
            turn = self.turns[-1] if self.turns else None
            if turn is not None and turn.end is None and at - self.prior > SILENT:
                turn.end = max(self.prior, turn.start)

    def call(self, key: str, at: float, words: str, ran: str = "", waits: bool = False, command: str = "") -> None:
        self.work(at, self.reply)
        if key not in self.calls:
            self.calls[key] = self.open[key] = Call(at, words, _shorten(ran, RAN_MOST), waits=waits, commits=makes_commit(command))
            if (begun := self.starts.pop(key, None)) is not None:
                self.begun(key, begun)

    def asks(self, key: str, at: float) -> None:
        """It puts a question to you, by this call."""
        self.work(at, self.reply)
        self.rest(at, ASKS)
        self.calls[key] = self.open[key] = Call(at, "", "")

    def begun(self, key: str, at: float) -> None:
        self.tells = True
        if (call := self.calls.get(key)) is None:
            self.starts[key] = at
        elif call.begun is None:
            call.begun = max(at, call.at)
            if at - call.at > LONG:
                self.late.append((call, self._with(call)))

    def result(self, key: str, at: float, ended: str = "") -> None:
        self.open.pop(key, None)
        call = self.calls.get(key)
        if call is None or call.end is not None:
            return
        began = max(call.at, self._before(call, at))
        if call.begun is None and call.waits and not self.tells and at - began > LONG:
            self.doubt(began, at)
        call.end, call.ended = max(at, call.at), ended

    def behind(self, key: str, at: float) -> None:
        """It goes on in the background."""
        if (call := self.open.pop(key, None)) is not None:
            call.left = at

    def _with(self, call: Call) -> list[Call]:
        """The others called with it: they run one after another."""
        return [c for c in islice(reversed(self.calls.values()), 40) if c is not call and abs(c.at - call.at) < LONG]

    def _before(self, call: Call, at: float) -> float:
        """When the last of those before it ended."""
        return _ended(self._with(call), call, at)

    def judge(self) -> None:
        """Which of the late ones may have waited for your OK. A call's result is written down after the next one has
        begun, so this is asked once those with it have theirs."""
        still, self.late = self.late, []
        running = {id(c) for c in self.open.values()}
        for call, others in still:
            if any(id(c) in running for c in others):
                self.late.append((call, others))
            elif call.begun - (began := max(call.at, _ended(others, call, call.begun))) > LONG:
                self.doubt(began, call.begun)

    def doubt(self, start: float, end: float) -> None:
        if not self.sure:
            self.unsure.append((start, end))

    # --- reading ----------------------------------------------------------------------------------

    def read(self) -> bool:
        """Read what was added since the last time; whether anything was. A file cut short or written anew is read
        from the beginning again."""
        size = self.path.stat().st_size
        if size == self.offset:
            return False
        if 0 <= size < self.offset:
            self.__init__(self.path, self.cli, self.begin)
        with self.path.open("rb", buffering=1 << 20) as f:
            if self.offset < 0:
                self.offset = where(f, self.begin)
            f.seek(self.offset)
            take = TAKERS.get(self.cli, _claude)
            before = self.offset
            for line in whole_lines(f):
                self.offset += len(line)
                try:
                    take(self, line)
                except (ValueError, TypeError, AttributeError, KeyError, OverflowError, OSError):
                    continue  # a record of a shape not known tells nothing
        self.judge()
        return self.offset != before

    def forget(self, before: float) -> None:
        """Let go of what ended before then."""
        self.begin = max(self.begin, before)
        self.turns = [t for t in self.turns if t.end is None or t.end > before]
        runs = self.running()
        self.calls = {k: c for k, c in self.calls.items() if (c.end or c.at) > before or k in runs}
        self.you = [at for at in self.you if at > before]
        self.here = [at for at in self.here if at > before]
        self.unsure = [(a, b) for a, b in self.unsure if b > before]

    def works(self) -> list[float]:
        """When it called for something, messages to other sessions aside."""
        return [c.at for c in self.calls.values() if c.words and not MESSAGES.search(c.words) and not MESSAGES.search(c.ran)]

    def committed(self) -> list[tuple[float, float]]:
        """From when to when it ran a git commit that did not fail."""
        return [(c.begun or c.at, c.end) for c in self.calls.values() if c.commits and c.end is not None and c.ended in (OK, "")]

    def running(self) -> set[str]:
        """The calls that may still run."""
        return set(self.open) | set(self.tasks.values())

    def acts(self, start: float) -> tuple[Act, ...]:
        runs = self.running()
        return tuple(sorted((Act(c.begun or c.at, c.end, c.words, "" if c.ran == c.words else c.ran, c.ended) for k, c in self.calls.items()
                             if c.words and (k in runs or (c.end or c.at) > start)), key=lambda a: a.at))

    def doing(self) -> Callable[[float, float | None], str]:
        """Tells what it did most lately between two times."""
        did = sorted((c.at, c.words) for c in self.calls.values() if c.words)
        times = [at for at, _ in did]

        def between(start: float, end: float | None) -> str:
            n = len(did) if end is None else bisect_right(times, end)
            return did[n - 1][1] if n and times[n - 1] >= start else ""

        return between


def _ended(others: list[Call], call: Call, at: float) -> float:
    """When the last of the others that were over by then ended."""
    over = (c.end if c.left is None else c.left for c in others)
    return max((end for end in over if end is not None and call.at <= end <= at + JOINED), default=0.0)


def where(f: BinaryIO, begin: float) -> int:
    """Where to start reading for the records from `begin` on: some way before them, at the start of a line. A
    transcript is written in order, so by halving."""
    from . import tokens

    low, high = 0, f.seek(0, os.SEEK_END)
    while high - low > BEFORE:
        middle = (low + high) // 2
        f.seek(middle)
        f.readline()
        moment = None
        while moment is None and f.tell() < high and (line := f.readline()):
            found = STAMP.search(line)
            moment = tokens._moment(found[1].decode("ascii", "replace")) if found else None
        if moment is None or moment >= begin:
            high = middle
        else:
            low = middle
    if (low := low - BEFORE) <= 0:
        return 0
    f.seek(low)
    f.readline()
    return f.tell()


# --- Claude Code ------------------------------------------------------------------------------------------

def _claude(trace: Trace, line: bytes) -> None:
    if line.startswith(b'{"type":"api-') or b'"isSidechain":true' in line:
        return
    if not (b'"type":"assistant"' in line or b'"type":"user"' in line or b'"type":"call-started"' in line
            or b'"queued_command"' in line or b"<task-notification>" in line or b'"turn_duration"' in line or b'"permissionMode"' in line):
        return
    if len(line) > HUGE and (key := GIVEN_BACK.search(line)) and (when := STAMP.search(line)):
        at = seconds(codex._stamp(when[1].decode("ascii", "replace")))
        if at is not None:  # parsed whole, a picture of megabytes held up the window
            trace.tick(at)
            trace.result(key[1].decode("ascii", "replace"), at, FAILED if b'"is_error":true' in line else OK)
        return
    record = json.loads(line)
    kind = record.get("type")
    if kind == "permission-mode":
        trace.sure = record.get("permissionMode") == "bypassPermissions"
        return
    at = seconds(codex._stamp(record.get("timestamp")))
    if at is None or record.get("queueTranscriptOnly"):
        return
    trace.tick(at)
    if kind == "assistant":
        _claude_reply(trace, record, at)
    elif kind == "call-started":
        trace.begun(str(record.get("toolUseId")), at)
    elif kind == "user":
        trace.cwd = str(record.get("cwd") or trace.cwd)
        _claude_user(trace, record, at)
    elif kind == "system" and record.get("subtype") == "turn_duration":
        trace.rest(at)
    elif kind == "attachment" and typed_mid_turn(record):
        trace.you.append(at)
    _claude_tasks(trace, record, at)


def _claude_reply(trace: Trace, record: dict, at: float) -> None:
    message = record["message"]
    if not (reply := str(message.get("id") or "")) or reply != trace.reply:
        trace.leave(at)
    trace.reply = reply
    status = _conversation_status(record)
    if record.get("isApiErrorMessage"):
        if record.get("error") == "rate_limit":
            trace.rest(at, LIMIT)
        else:
            trace.fault(at)
        return
    content, asked = message.get("content"), False
    for block in content if isinstance(content, list) else []:
        if block.get("type") != "tool_use":
            continue
        name, given = str(block.get("name") or ""), block.get("input") if isinstance(block.get("input"), dict) else {}
        key = str(block.get("id"))
        if questions_asked(name, given):
            trace.asks(key, at)
            asked = True
            continue
        command = str(given.get("command") or "")
        path = str(given.get("file_path") or given.get("notebook_path") or "")
        trace.call(key, at, _tool_action(name, given), work_of(command) if command else short_path(path, trace.cwd),
                   waits=name not in NEVER_ASKED, command=command)
    if asked:
        return
    trace.work(at, trace.reply)  # one that only answered was at work for it
    if status in (Status.DONE, Status.STOPPED):
        trace.rest(at)


def _claude_user(trace: Trace, record: dict, at: float) -> None:
    content = (record.get("message") or {}).get("content")
    results = [b for b in content if isinstance(b, dict) and b.get("type") == "tool_result"] if isinstance(content, list) else []
    given = record.get("toolUseResult") if isinstance(record.get("toolUseResult"), dict) else {}
    for block in results:
        key = str(block.get("tool_use_id"))
        said = _text(block.get("content"))[:200]
        call = trace.calls.get(key)
        if call is not None and given.get("backgroundTaskId"):  # it goes on in the background
            trace.behind(key, at)
            trace.tasks[str(given["backgroundTaskId"])] = key
            continue
        asked = trace.turns and trace.turns[-1].state == ASKS and trace.turns[-1].end is None
        no = said.startswith(SAID_NO)
        if no:
            trace.here.append(at)
        elif isinstance(given.get("answers"), dict):
            trace.you.append(at)
        trace.result(key, at, TURNED_DOWN if no else FAILED if block.get("is_error") is True else OK)
        if call is not None and asked and not call.words:
            trace.work(at)
    origin = record.get("origin") if isinstance(record.get("origin"), dict) else {}
    if results or (record.get("isMeta") and not origin.get("kind")) or record.get("isCompactSummary") or record.get("isVisibleInTranscriptOnly"):
        return
    text = _text(content).strip()
    if text.startswith("[Request interrupted"):
        trace.here.append(at)
        trace.prompt(at)
        trace.rest(at)
    elif text.startswith(LOCAL_PREFIXES):
        if not text.startswith(("<local-command", "<bash-std")):
            trace.here.append(at)
    elif text:
        if origin.get("kind") in (None, "human") and _is_real_prompt(record) and not CLAUDE_TAG.match(text) and not ours(text):
            trace.you.append(at)
        trace.prompt(at)


def _claude_tasks(trace: Trace, record: dict, at: float) -> None:
    """A background command's end, in whichever record tells it first."""
    if not trace.tasks:
        return
    text = record.get("content") if isinstance(record.get("content"), str) else _text((record.get("message") or {}).get("content"))
    text = text or str((record.get("attachment") or {}).get("prompt") or "")
    if "<task-notification>" not in text:
        return
    done = [*TASK_DONE.findall(text), *(trace.tasks[t] for t in TASK_NAMED.findall(text) if t in trace.tasks)]
    for key in dict.fromkeys(done):
        if key in trace.tasks.values():
            trace.tasks = {t: k for t, k in trace.tasks.items() if k != key}
            if (call := trace.calls.get(key)) is not None and call.end is None:
                call.end, call.ended = at, FAILED if TASK_FAILED.search(text) else OK if "<status>completed<" in text else ""


def short_path(path: str, cwd: str) -> str:
    """A file as from the session's folder, where it is in it."""
    path, folder = path.replace("\\", "/"), cwd.replace("\\", "/").rstrip("/")
    return path[len(folder) + 1:] if folder and path.lower().startswith(folder.lower() + "/") else path


# --- Codex ------------------------------------------------------------------------------------------------

def _codex(trace: Trace, line: bytes) -> None:
    if not (b'"event_msg"' in line or b'"response_item"' in line) or b'"token_count"' in line:
        return
    record = json.loads(line)
    payload, at = record.get("payload"), seconds(codex._stamp(record.get("timestamp")))
    if not isinstance(payload, dict) or at is None:
        return
    kind, key = str(payload.get("type") or ""), str(payload.get("call_id") or "")
    if record.get("type") == "response_item":
        if kind in ("function_call", "custom_tool_call"):
            trace.tick(at)
            given = payload.get("input") or payload.get("arguments")
            name = str(payload.get("name") or "")
            if questions_asked(name, codex._arguments(payload)):
                trace.asks(key, at)
                return
            script = FIRST_COMMAND.search(given) if name == "exec" and isinstance(given, str) else None
            command = json.loads(script[1]) if script else ""
            trace.call(key, at, codex.command_words(command) if command else codex._tool_action(name, given), work_of(command),
                       command=command)
        elif kind in ("function_call_output", "custom_tool_call_output"):
            trace.tick(at)
            asked = trace.calls.get(key)
            trace.result(key, at, _codex_ended(payload.get("output")))
            if asked is not None and not asked.words and trace.turns[-1].state == ASKS:
                trace.you.append(at)
                trace.work(at)
        return
    trace.tick(at)
    message = codex._message(record)
    if message is not None and message[0] == "user":
        if message[1].strip() and not ours(message[1]):
            trace.you.append(at)
        trace.prompt(at)
    elif kind == "task_started":
        trace.work(at)
    elif kind in ("task_complete", "turn_aborted"):
        if kind == "turn_aborted":
            trace.here.append(at)
        trace.rest(at)
    elif kind in ("error", "stream_error"):
        if codex.LIMIT_WORDS.search(str(payload.get("message") or payload.get("error") or "")):
            trace.rest(at, LIMIT)
        else:
            trace.fault(at)
    elif kind in codex.APPROVAL_EVENTS or kind == "request_user_input":
        trace.work(at)
        trace.rest(at, ASKS if kind == "request_user_input" else NEEDS)
    elif kind == "item_completed":
        _codex_item(trace, payload.get("item"), at)
    elif kind in codex.CALL_EVENTS:
        trace.work(at)
        if kind.endswith("_begin"):
            command = codex._cmd_text(payload.get("command"))
            trace.call(key, at, codex._event_action(kind, payload), work_of(command), command=command)
        else:
            code = payload.get("exit_code")
            good = payload.get("success", code == 0 if isinstance(code, int) else None)
            trace.result(key, at, "" if good is None else OK if good else FAILED)
    elif message is not None or kind in codex.WORK:
        trace.work(at)


def _codex_item(trace: Trace, item: object, at: float) -> None:
    """A command of the script it ran, told once it is over: it takes the place of the script's own line."""
    trace.work(at)
    if not isinstance(item, dict) or item.get("type") != "CommandExecution":
        return
    took = item.get("duration")
    if isinstance(took, dict):  # Rust's: whole seconds and nanoseconds
        took = float(took.get("secs") or 0) + float(took.get("nanos") or 0) / 1e9
    code, command = item.get("exit_code"), codex._cmd_text(item.get("command"))
    start = at - (took if isinstance(took, int | float) and 0 <= took < 86400 else 0)
    trace.calls[str(item.get("id") or at)] = Call(start, codex.command_words(command), _shorten(work_of(command), RAN_MOST), start, at,
                                                  "" if not isinstance(code, int) else FAILED if code else OK,
                                                  commits=makes_commit(command))
    for call in trace.open.values():
        if call.ran:
            call.words = ""  # told by its commands from now on


def _codex_ended(output: object) -> str:
    said = output if isinstance(output, str) else next((str(b.get("text") or "") for b in output or [] if isinstance(b, dict)), "")
    found = re.search(r'(?:Process exited with code|Exit code:|"exit_code":)\s*(-?\d+)', said[:2000])
    if found:
        return OK if int(found[1]) == 0 else FAILED
    return OK if said.startswith("Script completed") else FAILED if said.startswith("Script failed") else ""


# --- Antigravity ------------------------------------------------------------------------------------------

def _agy(trace: Trace, line: bytes) -> None:
    record = json.loads(line)
    at = seconds(agy._when(record.get("created_at")))
    if at is None:
        return
    kind, status, content = str(record.get("type") or ""), str(record.get("status") or ""), str(record.get("content") or "")
    trace.tick(at)
    if kind == "USER_INPUT":
        if record.get("source") == "USER_EXPLICIT" and (text := agy._clean_user_text(content)) and not ours(text):
            trace.you.append(at)
        trace.prompt(at)
    elif kind == "PLANNER_RESPONSE":
        calls = [c for c in record.get("tool_calls") or [] if isinstance(c, dict)]
        trace.work(at)
        trace.queue.clear()
        for n, one in enumerate(calls):
            name, given = str(one.get("name") or "").strip(), one.get("args") if isinstance(one.get("args"), dict) else {}
            key = f"{trace.offset}:{n}"
            trace.queue.append(key)
            if name == "ask_question":
                trace.asks(key, at)
                continue
            command = agy._arg_str(given, "CommandLine", "command") if name == "run_command" else ""
            path = agy._arg_str(given, "TargetFile", "AbsolutePath", "Path", "path", "file_path")
            trace.call(key, at, agy._call_action(name, given), work_of(command) if command else path.replace("\\", "/"), waits=True,
                       command=command)
        if not calls and status in ("", "DONE", "CANCELED"):
            trace.rest(at)
    elif kind in agy.RESULT_RECORDS:
        _agy_result(trace, kind, status, content, at)
    elif kind == "SYSTEM_MESSAGE":
        for task in agy.TASK_END.findall(content):
            if (call := trace.calls.get(trace.tasks.pop(task, ""))) is not None and call.end is None:
                call.end, call.ended = at, _agy_ended(content)
    elif kind == "ERROR_MESSAGE":
        if agy.QUOTA_ERROR.search(content):
            trace.rest(at, LIMIT)
        else:
            trace.fault(at)


def _agy_result(trace: Trace, kind: str, status: str, content: str, at: float) -> None:
    for task in agy.TASK_CANCELLED.findall(content[:400]):
        if (call := trace.calls.get(trace.tasks.pop(task, ""))) is not None:
            call.end = at
    if not trace.queue:
        return
    key = trace.queue.pop(0)
    call = trace.calls.get(key)
    if call is None:
        return
    if (task := agy.TASK_START.search(content[:2000])) is not None:
        trace.behind(key, at)
        trace.tasks[task[1]] = key
        return
    done = COMPLETED.search(content[:400])
    end = max(at, (seconds(agy._when(done[1])) or at) if done else at)
    trace.result(key, end, FAILED if status == "ERROR" else "" if status == "CANCELED" else _agy_ended(content) or OK)
    trace.last = max(trace.last, end)
    if not call.words and trace.turns and trace.turns[-1].state == ASKS:
        trace.you.append(end)
        trace.work(end)


def _agy_ended(content: str) -> str:
    code = EXIT_CODE.search(content[:2000])
    return "" if code is None else FAILED if int(code[1]) else OK


TAKERS: dict[str, Callable[[Trace, bytes], None]] = {"claude": _claude, "codex": _codex, "agy": _agy}
