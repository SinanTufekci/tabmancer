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
from datetime import datetime, timedelta
from pathlib import Path

from .sessions import (
    Exit,
    Session,
    Status,
    _glob,
    _parse_lines,
    _path_leaf,
    _read_cached,
    _relative,
    _shorten,
    keep_warm_seconds,
)

HEAD_BYTES = 256 * 1024
MAX_HEAD_BYTES = 8 * 1024 * 1024
TAIL_BYTES = 2 * 1024 * 1024
LIVE_ACTIVE_SECONDS = 90.0  # a rollout written within this window while codex runs is live
_PROC_CACHE_TTL = 3.0  # seconds to cache live codex process probe across rapid dashboard polls
_proc_cache: tuple[float, tuple[bool, frozenset[str]]] = (0.0, (False, frozenset()))
PATCHED = re.compile(r"^\*\*\* (?:Add|Update|Delete) File: (.+?)\s*$", re.MULTILINE)
LIMIT_WORDS = re.compile(r"\b(?:rate[- ]?limit|usage[- ]?limit|quota|too many requests|429|limit reached)\b", re.IGNORECASE)
WORK = {"agent_message", "agent_reasoning", "exec_command_begin", "exec_command_end", "patch_apply_begin",
        "patch_apply_end", "mcp_tool_call_begin", "mcp_tool_call_end", "web_search_begin",
        "web_search_end", "item_completed"}
BUSY_EVENTS = {"task_started", "agent_reasoning", "exec_command_begin", "patch_apply_begin",
               "mcp_tool_call_begin", "web_search_begin"}
APPROVAL_EVENTS = {"exec_approval_request", "apply_patch_approval_request"}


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
        return " ".join(str(part) for part in raw if part is not None).strip()
    if isinstance(raw, str):
        return " ".join(raw.split())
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
    if low in ("shell", "shell_command", "exec_command", "local_shell", "container.exec"):
        cmd = _cmd_text(parsed.get("command") or parsed.get("cmd") or (args if isinstance(args, str) and not parsed else ""))
        if not cmd or keep_warm_seconds(cmd) is not None:
            return ""
        return _shorten(f"Run {cmd}", 24)
    if low in ("read_file", "view_file", "cat"):
        leaf = _path_leaf(str(parsed.get("path") or parsed.get("file_path") or ""))
        return f"Read {leaf}" if leaf else "Reading"
    if low in ("write_file", "edit_file", "replace_file_content", "write_to_file"):
        leaf = _path_leaf(str(parsed.get("path") or parsed.get("file_path") or ""))
        return f"Edit {leaf}" if leaf else "Editing"
    if low in ("grep", "glob", "grep_search", "find_by_name", "rg"):
        pat = str(parsed.get("pattern") or parsed.get("query") or "")
        return _shorten(f"Search {pat}", 24) if pat else "Searching"
    if low in ("web_search", "search_web", "web_fetch"):
        q = str(parsed.get("query") or parsed.get("q") or parsed.get("url") or "")
        return _shorten(f"Web {q}", 24) if q else "Browsing"
    if low == "team_send" or low.endswith("__team_send"):
        to = str(parsed.get("to") or "")
        short_to = to.rsplit("-", 1)[-1] if "-" in to else to
        return f"Msg → {short_to}" if short_to else "Messaging"
    if "__" in name:
        parts = [p for p in name.split("__") if p]
        return _shorten(parts[-1].replace("_", " "), 22) if parts else ""
    return _shorten(name.replace("_", " "), 20)


def _event_action(kind: str, payload: dict) -> str:
    """Compact live action label from a Codex event_msg begin/approval event."""
    if kind in ("exec_command_begin", "exec_approval_request"):
        cmd = _cmd_text(payload.get("command") or payload.get("parsed_cmd") or payload.get("cmd"))
        if not cmd or keep_warm_seconds(cmd) is not None:
            return ""
        return _shorten(f"Run {cmd}", 24)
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
        return _shorten(f"Web {q}", 24) if q else "Browsing"
    return ""


def _read_tail(records: list[dict], session: Session) -> None:
    status = Status.UNKNOWN
    worked = False  # anything happened since the last prompt
    files: dict[str, None] = {}
    live_state = ""
    last_action = ""
    turn_over = False
    latest_rate_limits: dict | None = None
    for record in records:
        payload = record.get("payload")
        if not isinstance(payload, dict):
            continue
        rtype = record.get("type")
        if rtype == "response_item":
            pkind = payload.get("type")
            pname = str(payload.get("name") or "")
            if pname == "apply_patch":
                text = payload.get("input") or payload.get("arguments") or ""
                for target in PATCHED.findall(text if isinstance(text, str) else ""):
                    files.pop(target, None)
                    files[target] = None
            if pkind in ("function_call", "custom_tool_call") and pname:
                act = _tool_action(pname, payload.get("input") or payload.get("arguments"))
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
            continue
        if rtype != "event_msg":
            continue
        kind = str(payload.get("type") or "")
        if kind == "thread_settings_applied":  # ...and so does a change made in the middle of one
            _settings(payload, session)
            continue
        if kind == "token_count":  # after each reply: how much it was sent with, in how big a window
            _tokens(payload, session)
            rl = payload.get("rate_limits")
            if isinstance(rl, dict):
                latest_rate_limits = rl
            continue
        message = _message(record)
        if message and message[0] == "user":
            session.last_prompt = _shorten(message[1], 300)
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
            elif kind in ("exec_command_end", "patch_apply_end", "mcp_tool_call_end", "web_search_end"):
                live_state, turn_over = "busy", False
            if kind == "patch_apply_begin" and isinstance(payload.get("changes"), dict):
                for target in payload["changes"]:
                    if isinstance(target, str) and target:
                        files.pop(target, None)
                        files[target] = None
            if message and message[1]:
                session.last_reply = _shorten(message[1], 500)
            if status is Status.UNANSWERED:
                status = Status.CUT_OFF  # working on it, and nothing says it finished
        elif kind == "task_complete":
            status = Status.DONE
            live_state, turn_over, last_action = "idle", True, ""
            if payload.get("last_agent_message"):
                session.last_reply = _shorten(str(payload["last_agent_message"]), 500)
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
    session.last_action = last_action
    session.turn_over = turn_over
    if status is Status.LIMIT and session.resets is None and latest_rate_limits is not None:
        session.resets = _resets_from_rate_limits(latest_rate_limits)
    absolute = [f if Path(f).is_absolute() else str(Path(session.cwd) / f) for f in reversed(files)]
    session.files = _relative(absolute, session.cwd)[:8]


def _windows_has_codex() -> bool:
    """Fast (<1ms) Win32 Toolhelp check for whether any codex.exe process is running."""
    import ctypes
    from ctypes import wintypes

    class Entry(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
            ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD),
            ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
            ("pcPriClassBase", wintypes.LONG), ("dwFlags", wintypes.DWORD), ("szExeFile", wintypes.WCHAR * 260),
        ]

    k32 = ctypes.windll.kernel32
    snap = k32.CreateToolhelp32Snapshot(0x00000002, 0)
    if snap in (0, -1, ctypes.c_void_p(-1).value):
        return False
    try:
        entry = Entry(dwSize=ctypes.sizeof(Entry))
        if not k32.Process32FirstW(snap, ctypes.byref(entry)):
            return False
        while True:
            if entry.szExeFile.lower() in ("codex.exe", "codex"):
                return True
            if not k32.Process32NextW(snap, ctypes.byref(entry)):
                return False
    finally:
        k32.CloseHandle(snap)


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
            has_proc = _windows_has_codex()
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


def find(days: float = 14) -> list[Session]:
    sessions = _read_cached(rollouts(days), read)
    if not sessions:
        return sessions
    has_proc, resumed_ids = _live_codex_processes()
    if not has_proc:
        return sessions
    now = datetime.now()
    for session in sessions:
        if session.exit is Exit.RUNNING:
            continue
        age = (now - session.last_active).total_seconds() if session.last_active else 9999.0
        if session.session_id.lower() in resumed_ids or (
            -5.0 <= age <= LIVE_ACTIVE_SECONDS and session.live_state in ("busy", "permission", "waiting")
        ):
            session.exit = Exit.RUNNING
            if not session.live_state:
                session.live_state = "idle"
    return sessions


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
