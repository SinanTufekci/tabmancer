"""Local message bus and live presence for mixed-CLI teams (Claude Code + Antigravity).

Pure Claude Code teams use Claude's own SendMessage/ListAgents cross-session messaging.
When a team includes any Antigravity (agy) member, Claude and agy cannot talk through
Claude's private socket, so every member in that team uses this bus instead:

- `tabmancer team send <team> <to> <message>` appends to `<bus>/<team>/messages.jsonl`.
- `tabmancer team listen <team> <member>` blocks until an unread message arrives for that
  member (or returns immediately if one is waiting), prints it and exits; only once it is
  printed is it marked read in `receipts.jsonl`, so a listener killed before that loses
  nothing (the next one delivers it again). Both Claude Code (`run_in_background`) and agy
  (`WaitMsBeforeAsync`) wake up automatically when a background command finishes, so
  neither polls in a loop.
- One listener per member: each claims `presence/<member>.listen`; a newer one takes the
  claim over and the older one leaves without marking anything (it says so, and that no
  other is to be started). A listener ends when its agent does: the pid `team run` hands
  down, else the claude/agy process up its parent chain (its own parent is only the shell).
- `tabmancer team run <team> <member> -- agy ...` sets the terminal tab title, records live
  process presence in `presence/<member>.json`, binds the agy conversation id, and cleans up
  when agy exits.
- The log is bounded: past ROTATE_BYTES, messages.jsonl and receipts.jsonl move to .1 (.1 to
  .2 ...) together, under a lock, and the oldest pair beyond KEEP_ROTATED goes. Reads take
  every file kept, so a rotation neither drops a waiting message nor brings back a read one.

The bus lives under the system temp directory (`<temp>/tabmancer-bus`, overridable via
TABMANCER_BUS_DIR) so agy's default terminal sandbox can read and write it without leaving
untracked files in the project repository.
"""

from __future__ import annotations

import contextlib
import ctypes
import errno
import functools
import json
import os
import stat
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from collections.abc import Callable, Iterator
from datetime import datetime, timedelta
from pathlib import Path

# Only the standard library: this file is also copied into the bus folder (install) and run there
# by agy members, whose sandbox cannot read the tabmancer package.

BUS_ENV = "TABMANCER_BUS_DIR"
YOU = "you"  # a person at a terminal (teams.YOU)
TEAM_FILE = "team.json"  # what a copy in the bus folder knows of its team: when it was made, its members
CLI_FILE = "teambus_cli.py"  # this file, copied into a team's bus folder
AGENT_PID_ENV = "TABMANCER_AGENT_PID"  # set by `team run`: the process a member's listener lives and dies with
BUS_FOLDER = "tabmancer-bus"
SKEW = timedelta(minutes=2)
DEFAULT_LISTEN_TIMEOUT = 3300.0  # 55 minutes: also keeps Claude's 1h prompt cache warm
POLL_SECONDS = 0.25
ROTATE_BYTES = 1_000_000  # messages.jsonl past this moves aside
KEEP_ROTATED = 3  # rotated files kept: messages.1.jsonl (newest) to messages.3.jsonl
ROTATE_LOCK = "rotate.lock"
STALE_LOCK_SECONDS = 30.0  # a rotation lock older than this was left by a process that died
AGENTS = {"claude", "agy", "node", "antigravity", "codex"}  # executables an agent runs as (node: npm's claude)
CHAIN_DEPTH = 12  # parents looked at, at most
AGENT_MARKERS = ("AI_AGENT", "CLAUDECODE")  # set in the environment of what Claude Code runs
PRINT_TIMEOUT_EXIT = 3  # agy 1.5+: an expired --print-timeout, not a failure of the model
INTERRUPTED = {130, -2, 0xC000013A, -1073741510}  # Ctrl+C on POSIX and Windows
# Windows refuses to replace or read a file while another handle has it open (a listener reading its claim
# every poll): a moment later it works. Tried this often, a little longer each time (0.3 s in all).
BUSY_TRIES = 10
SEND_SECONDS = 1.0  # a message the log does not take, or does not keep, is tried again for so long, then said to be not sent
BIND_SECONDS = 10.0  # whose conversation is whose is waited for so long: whoever writes it may stand still on a slow disk
OLDER_WRITES = 0.005  # seconds: a tabmancer up to 0.7.1 that had found the end of the log has written by then (send)


class Superseded(Exception):
    """A newer listener for the same member took over: this one leaves without marking anything."""


_PRIVATE: set[str] = set()  # folders seen to be this user's alone
# Windows: the bus in %TEMP% (True) or in %LOCALAPPDATA%/tabmancer/bus (False). %TEMP% it stays:
# agy's terminal sandbox refuses writes in an --add-dir folder outside %TEMP% too (the 2026-11-23
# retest), so moving it gains nothing; agy members write through the plugin's tools, or the listen
# says [acks off]. Members already running keep theirs: they were started with TABMANCER_BUS_DIR.
WINDOWS_BUS_IN_TEMP = True


def _private(path: Path) -> bool:
    """Whether the folder is this user's alone (made so, 0700, when it is not there yet). A folder
    someone else made, or a link, is not: on a shared /tmp another user could read the messages,
    or put a bus copy (teambus_cli.py) there for a member to run."""
    key = str(path)
    if key in _PRIVATE:
        return True
    try:
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
        info = os.lstat(path)
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid():  # type: ignore[attr-defined]
            return False
        if stat.S_IMODE(info.st_mode) & 0o077:
            os.chmod(path, 0o700)
    except OSError:
        return False
    _PRIVATE.add(key)
    return True


def bus_root() -> Path:
    """Root folder for team buses: TABMANCER_BUS_DIR, else <temp>/tabmancer-bus. On Windows the temp
    folder is the user's own already; on Linux and macOS /tmp is shared, so the folder is named for
    the user and kept 0700 (<temp>/tabmancer-bus-<uid>), else ~/.cache/tabmancer-bus. Everything
    in it (messages, the bus copy, roles, mcp configs) is under that."""
    override = os.environ.get(BUS_ENV)
    if override:
        return Path(override)
    if sys.platform == "win32":
        if WINDOWS_BUS_IN_TEMP:
            return Path(tempfile.gettempdir()) / BUS_FOLDER
        local = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(local) / "tabmancer" / "bus"
    shared = Path(tempfile.gettempdir()) / f"{BUS_FOLDER}-{os.getuid()}"  # type: ignore[attr-defined]
    if _private(shared):
        return shared
    own = Path.home() / ".cache" / BUS_FOLDER
    _private(own)
    return own


def team_dir(team: str) -> Path:
    return bus_root() / team


def _messages_path(team: str) -> Path:
    return team_dir(team) / "messages.jsonl"


def _receipts_path(team: str) -> Path:
    return team_dir(team) / "receipts.jsonl"


def _rotated(path: Path, n: int) -> Path:
    """messages.jsonl -> messages.<n>.jsonl."""
    return path.with_name(f"{path.stem}.{n}{path.suffix}")


def _log_files(path: Path) -> list[Path]:
    """A log and the files rotated from it, oldest first."""
    return [*(_rotated(path, n) for n in range(KEEP_ROTATED, 0, -1)), path]


def _presence_dir(team: str) -> Path:
    return team_dir(team) / "presence"


def _presence_path(team: str, member: str) -> Path:
    return _presence_dir(team) / f"{member}.json"


def _claim_path(team: str, member: str) -> Path:
    return _presence_dir(team) / f"{member}.listen"


def _bindings_path(team: str) -> Path:
    return team_dir(team) / "bindings.json"


def roles_dir(team: str) -> Path:
    return team_dir(team) / "roles"


def _now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _parse_time(stamp: object) -> datetime | None:
    if not isinstance(stamp, str) or not stamp:
        return None
    try:
        moment = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    except ValueError:
        return None
    return moment if moment.tzinfo else moment.astimezone()


def _local_naive(stamp: object) -> datetime:
    moment = _parse_time(stamp)
    if moment is None:
        return datetime.now()
    return moment.astimezone().replace(tzinfo=None)


def _append_jsonl(path: Path, *records: dict) -> None:
    """These records at the end of a log, each a line of its own, all in one write."""
    path.parent.mkdir(parents=True, exist_ok=True)
    _append(path, "".join(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + os.linesep for record in records)
            .encode("utf-8"))


def _append(path: Path, data: bytes) -> None:
    """data at the end of a file, wherever that is at the moment of writing. open(path, "a") does it so on macOS and Linux;
    on Windows it goes to the end and then writes, in two steps: of two members that sent within the same millisecond the
    second wrote over the first, and both had been told 'Sent'. A handle that may only append is moved to the end by
    Windows itself, in the write (FILE_APPEND_DATA without FILE_WRITE_DATA), so nobody waits and no lock is left behind."""
    if os.name != "nt":
        with path.open("ab", buffering=0) as f:
            written = f.write(data)
    else:
        kernel32 = _append_calls()
        handle = kernel32.CreateFileW(str(path), 0x4, 0x3, None, 4, 0x80, None)  # append only, shared, made if not there
        if handle == INVALID_HANDLE:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            count = ctypes.c_uint32(0)
            if not kernel32.WriteFile(handle, data, len(data), ctypes.byref(count), None):
                raise ctypes.WinError(ctypes.get_last_error())
            written = count.value
        finally:
            kernel32.CloseHandle(handle)
    if written != len(data):
        raise OSError(errno.EIO, "only a part of it was written", str(path))


INVALID_HANDLE = ctypes.c_void_p(-1).value


@functools.cache
def _append_calls():
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateFileW.restype = ctypes.c_void_p
    kernel32.CreateFileW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32,
                                     ctypes.c_uint32, ctypes.c_void_p]
    kernel32.WriteFile.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint32),
                                   ctypes.c_void_p]
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    return kernel32


@contextlib.contextmanager
def _alone(path: Path, seconds: float) -> Iterator[bool]:
    """One process at a time in a read-then-write of this file: True inside while it is ours, False when another still had
    it after so many seconds. The system's own lock on <name>.lock, which goes with the process that held it, however that
    ended; the empty file stays."""
    path.parent.mkdir(parents=True, exist_ok=True)
    end = time.monotonic() + seconds
    with path.with_name(f"{path.name}.lock").open("ab") as held:
        while not (ours := _system_lock(held.fileno(), True)) and time.monotonic() < end:
            time.sleep(0.01)
        try:
            yield ours
        finally:
            if ours:
                _system_lock(held.fileno(), False)


def _system_lock(fd: int, take: bool) -> bool:
    try:
        if os.name == "nt":
            import msvcrt

            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_NBLCK if take else msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB if take else fcntl.LOCK_UN)
    except OSError:
        return False
    return True


def _read_jsonl(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    out: list[dict] = []
    try:
        with path.open("r", encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    record = json.loads(line)
                except ValueError:
                    continue
                if isinstance(record, dict):
                    out.append(record)
    except OSError:
        return out
    return out


def _read_log(path: Path) -> list[dict]:
    """Every record of a log, the rotated files' first, oldest first."""
    return [row for part in _log_files(path) for row in _read_jsonl(part)]


def _atomic_write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(f".{os.getpid()}.{uuid.uuid4().hex[:6]}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    for k in range(BUSY_TRIES):
        try:
            os.replace(tmp, path)
            return
        except OSError as problem:
            # Windows: open in another handle this moment, a little later it works (refused for good: the last try says)
            if isinstance(problem, PermissionError) and k + 1 < BUSY_TRIES:
                time.sleep(0.005 * (k + 1))
                continue
            with contextlib.suppress(OSError):
                tmp.unlink(missing_ok=True)
            raise


def normalize_member(team: str, name: str) -> str:
    """A member's name from its session name ('<team>-<member>'): the prefix goes only when what is
    left is a member and the whole is not (a member may be called shop-api itself). With no
    member list in the bus folder, it goes whenever it is there."""
    cleaned = name.strip()
    prefix = f"{team}-"
    if not (cleaned.lower().startswith(prefix.lower()) and len(cleaned) > len(prefix)):
        return cleaned
    members = {m.lower() for m in _read_team_file(team)[1]}
    if members and (cleaned.lower() in members or cleaned[len(prefix):].lower() not in members):
        return cleaned
    return cleaned[len(prefix):]


def write_role_file(team: str, session_name: str, text: str) -> Path | None:
    """Write a member's role inside the bus folder so sandboxed agy sessions can read it."""
    path = roles_dir(team) / f"{session_name}.md"
    try:
        if not path.is_file() or path.read_text(encoding="utf-8") != text:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
    except OSError:
        return None
    return path


# --- processes: whose listener is it --------------------------------------------------------

RUNNING, GONE, UNKNOWN = "running", "gone", "unknown"  # what asking about a process can say
ERROR_INVALID_PARAMETER = 87  # OpenProcess on a pid no process has


@functools.cache
def _process_calls():
    """Windows' calls about processes, made once: every WinDLL is a class of its own with one more for each call, some 100
    objects in cycles, and the dashboard asks about each session every two seconds."""
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    kernel32.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
    kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    for call in (kernel32.Process32FirstW, kernel32.Process32NextW):
        call.argtypes = [wintypes.HANDLE, ctypes.POINTER(_entry_type())]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    return kernel32


def _windows_query(pid: int) -> tuple[str, int | None]:
    """(RUNNING, its start time) / (GONE, None) / (UNKNOWN, None) for a pid on Windows. GONE only when
    Windows says so: no process has the pid, or it has exited. A refused question (agy's terminal
    sandbox denies OpenProcess on processes outside it) is UNKNOWN, never GONE."""
    import ctypes
    from ctypes import wintypes

    kernel32 = _process_calls()
    handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return (GONE if ctypes.get_last_error() == ERROR_INVALID_PARAMETER else UNKNOWN), None
    try:
        code = wintypes.DWORD()
        if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
            return UNKNOWN, None
        if code.value != 259:  # 259 = STILL_ACTIVE
            return GONE, None
        times = [wintypes.FILETIME() for _ in range(4)]
        if not kernel32.GetProcessTimes(handle, *(ctypes.byref(t) for t in times)):
            return UNKNOWN, None
        return RUNNING, (times[0].dwHighDateTime << 32) | times[0].dwLowDateTime
    finally:
        kernel32.CloseHandle(handle)


def _windows_process_start(pid: int) -> int | None:
    """A running process's start time on Windows, else None (gone, or Windows would not say)."""
    state, started = _windows_query(pid)
    return started if state == RUNNING else None


def _process_state(pid: int) -> tuple[str, int | None]:
    """(RUNNING, start time or None) / (GONE, None) / (UNKNOWN, None): see _windows_query."""
    if sys.platform == "win32":
        return _windows_query(pid)
    try:
        os.kill(pid, 0)  # signal 0 only probes on POSIX (on Windows it would kill)
    except ProcessLookupError:
        return GONE, None
    except PermissionError:
        return RUNNING, None  # it exists, another user's
    except OSError:
        return UNKNOWN, None
    return RUNNING, None


def process_info(pid: int) -> dict:
    """{pid, procStart}: this process told apart from a later one given its pid (runs)."""
    return _pid_info(pid)


def runs(info: dict) -> bool:
    """Whether the process in info (process_info) is still the one running (_alive)."""
    return _alive(info)


def _alive(info: dict) -> bool:
    """Whether the process in info ({pid, procStart}) still runs: on Windows, the same one (a pid
    is reused after a restart, its start time is not). Dead means gone, or a different start time;
    a process this one may not ask about counts as alive (a listen in agy's sandbox quit within
    seconds when it took a refused question for a dead agent)."""
    try:
        pid = int(info["pid"])
    except (KeyError, TypeError, ValueError):
        return False
    state, started = _process_state(pid)
    if state != RUNNING:
        return state == UNKNOWN
    expected = info.get("procStart")
    return started is None or not expected or str(expected) == str(started)


@functools.cache
def _entry_type() -> type:
    """Windows' PROCESSENTRY32W, made once: ctypes never lets go of a type a pointer was made to. Not at the
    top of the file: a bus copy also runs where there is no ctypes."""
    import ctypes
    from ctypes import wintypes

    class Entry(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                    ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD),
                    ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
                    ("pcPriClassBase", ctypes.c_long), ("dwFlags", wintypes.DWORD),
                    ("szExeFile", ctypes.c_wchar * 260)]

    return Entry


def _windows_parent(pid: int) -> tuple[int, str] | None:
    """(parent pid, executable name) from a Toolhelp snapshot, or None."""
    import ctypes
    from ctypes import wintypes

    Entry = _entry_type()
    kernel32 = _process_calls()
    snapshot = kernel32.CreateToolhelp32Snapshot(0x2, 0)  # TH32CS_SNAPPROCESS
    if not snapshot or snapshot == wintypes.HANDLE(-1).value:
        return None
    try:
        entry = Entry()
        entry.dwSize = ctypes.sizeof(Entry)
        more = kernel32.Process32FirstW(snapshot, ctypes.byref(entry))
        while more:
            if entry.th32ProcessID == pid:
                return int(entry.th32ParentProcessID), entry.szExeFile
            more = kernel32.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        kernel32.CloseHandle(snapshot)
    return None


def _parent(pid: int) -> tuple[int, str] | None:
    """(parent pid, executable name) of a process, or None when it cannot be read."""
    try:
        if sys.platform == "win32":
            return _windows_parent(pid)
        stat = Path(f"/proc/{pid}/stat")
        if stat.is_file():  # Linux: "pid (comm) state ppid ...", comm may hold spaces and parentheses
            text = stat.read_text(encoding="utf-8", errors="replace")
            name, rest = text[text.index("(") + 1:text.rindex(")")], text[text.rindex(")") + 2:].split()
            return int(rest[1]), name
        result = subprocess.run(["ps", "-o", "ppid=,comm=", "-p", str(pid)], capture_output=True, text=True,
                                timeout=5, check=False)
        ppid, _, name = result.stdout.strip().partition(" ")
        return (int(ppid), name.strip()) if ppid.isdigit() else None
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return None


def _is_agent(name: str) -> bool:
    base = Path(name.strip()).name.lower()
    return base.removesuffix(".exe") in AGENTS


def _find_agent(pid: int) -> tuple[int | None, int | None]:
    """(the first claude/agy process up pid's parent chain, pid's own parent), either None."""
    first_parent, seen, current = None, {pid}, pid
    for _ in range(CHAIN_DEPTH):
        found = _parent(current)
        if found is None:
            break
        ppid, _name = found
        if first_parent is None:
            first_parent = ppid or None
        if ppid <= 0 or ppid in seen:
            break
        up = _parent(ppid)
        if up is not None and _is_agent(up[1]):
            return ppid, first_parent
        seen.add(ppid)
        current = ppid
    return None, first_parent


def agent_pid(pid: int | None = None) -> int | None:
    """The process a listener lives and dies with: the pid `team run` handed down, else the first
    claude/agy process up the parent chain, else the parent (only the shell between them)."""
    named = os.environ.get(AGENT_PID_ENV, "")
    if named.isdigit():
        return int(named)
    found, parent = _find_agent(os.getpid() if pid is None else pid)
    return found or parent


def agent_caller() -> bool:
    """Whether a coding agent (not a person in a terminal) runs this command."""
    if any(os.environ.get(marker) for marker in AGENT_MARKERS):
        return True
    return _find_agent(os.getpid())[0] is not None


# --- messaging -------------------------------------------------------------------------

def send(team: str, sender: str, receiver: str, text: str, summary: str = "") -> dict:
    """Append a message to the team bus and return its record, once its line stands in the log. NotSent (an OSError) when
    it does not after SEND_SECONDS."""
    record = {
        "id": uuid.uuid4().hex[:12],
        "at": _now_iso(),
        "from": normalize_member(team, sender),
        "to": normalize_member(team, receiver),
        "summary": " ".join(summary.split()) if summary else "",
        "text": text,
    }
    _put(_messages_path(team), record)
    _rotate_if_big(team)
    return record


class NotSent(OSError):
    """The message is not in the log, and nobody will read it."""


def _put(path: Path, record: dict) -> None:
    """The record in the log, looked at again after it was written: on Windows an older tabmancer, or an older copy of this
    file in a team's folder, still writes over what came between its two steps (_append). It is written anew then."""
    end = time.monotonic() + SEND_SECONDS
    written, why = False, ""
    while True:
        try:
            if not written:
                _append_jsonl(path, record)
                written = True
            if sys.platform != "win32":
                return
            time.sleep(OLDER_WRITES)
            if _stands(path, record["id"]):
                return
            written, why = False, "another tabmancer wrote over it"
            _append(path, os.linesep.encode())  # after what is left of a line written over: ours begins on its own
        except OSError as problem:
            if written:
                return  # it was written, and only cannot be looked at
            why = problem.strerror or str(problem)
        if time.monotonic() >= end:
            raise NotSent(errno.EIO, f"the team's message file could not be written ({why})")
        time.sleep(0.02)


def _stands(path: Path, mid: str) -> bool:
    """Whether the message with this id is in the log, whole; read from its end, where it was just put. OSError: it could
    not be read."""
    with path.open("rb") as f:
        f.seek(max(0, f.seek(0, os.SEEK_END) - 65_536))
        tail = f.read()
    for line in reversed(tail.splitlines()):
        if mid.encode() in line:
            with contextlib.suppress(ValueError):
                return json.loads(line).get("id") == mid
    return any(row.get("id") == mid for row in _read_log(path))  # a long one, or the log was moved aside meanwhile


def _take_lock(path: Path) -> bool:
    """Create the lock file, or take over one left longer than STALE_LOCK_SECONDS ago."""
    for _ in range(2):
        try:
            os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
            return True
        except FileExistsError:
            try:
                if time.time() - path.stat().st_mtime < STALE_LOCK_SECONDS:
                    return False
                path.unlink()
            except OSError:
                return False
        except OSError:
            return False
    return False


def _rotate_if_big(team: str) -> None:
    """Move the log aside once it is past ROTATE_BYTES: receipts with their messages, under a lock
    only one process holds. A rotation that cannot be done now (the lock held, a file open
    elsewhere on Windows) is left to the next send."""
    messages_path = _messages_path(team)
    try:
        if messages_path.stat().st_size <= ROTATE_BYTES:
            return
    except OSError:
        return
    lock = team_dir(team) / ROTATE_LOCK
    if not _take_lock(lock):
        return
    try:
        if messages_path.stat().st_size <= ROTATE_BYTES:
            return  # another process rotated it in the meantime
        for path in (_receipts_path(team), messages_path):
            _rotated(path, KEEP_ROTATED).unlink(missing_ok=True)
            for n in range(KEEP_ROTATED, 0, -1):
                source = path if n == 1 else _rotated(path, n - 1)
                if source.exists():
                    os.replace(source, _rotated(path, n))
    except OSError:
        pass
    finally:
        with contextlib.suppress(OSError):
            lock.unlink()


def _read_receipts(team: str) -> dict[str, set[str]]:
    """member -> set of message ids delivered to it."""
    seen: dict[str, set[str]] = {}
    for row in _read_log(_receipts_path(team)):
        mid, by = row.get("id"), row.get("by")
        if isinstance(mid, str) and isinstance(by, str):
            seen.setdefault(by, set()).add(mid)
    return seen


def mark_delivered(team: str, member: str, message_ids: list[str]) -> None:
    if not message_ids:
        return
    who = normalize_member(team, member)
    now = _now_iso()
    _append_jsonl(_receipts_path(team), *({"id": mid, "by": who, "at": now} for mid in message_ids))


ack = mark_delivered  # what a listener calls once the messages are out


def _logs_now(team: str) -> tuple:
    """The team's logs as they are now: each file's size and time."""
    out: list[tuple[int, int] | None] = []
    for path in (*_log_files(_messages_path(team)), *_log_files(_receipts_path(team))):
        try:
            found = path.stat()
            out.append((found.st_size, found.st_mtime_ns))
        except OSError:
            out.append(None)
    return tuple(out)


_told: dict[tuple[str, datetime | None], tuple[tuple, list[dict]]] = {}  # (bus folder, since) -> its logs then, what messages() gave


def messages(team: str, since: datetime | None = None) -> list[dict]:
    """Every bus message for this team still kept (optionally since a team generation's creation
    time), each annotated with `delivered: bool` and `when: datetime` (local naive). While its logs do not change the
    same rows are given again: they are to be read, not changed."""
    key, logs = (str(team_dir(team)), since), _logs_now(team)  # looked at first: what is written meanwhile is read next time
    if (told := _told.get(key)) is None or told[0] != logs:
        told = _told[key] = logs, _messages(team, since)
    return list(told[1])


def _messages(team: str, since: datetime | None) -> list[dict]:
    receipts = _read_receipts(team)
    since_aware = (since if since.tzinfo else since.astimezone()) - SKEW if since is not None else None
    out: list[dict] = []
    for row in _read_log(_messages_path(team)):
        mid = str(row.get("id") or "")
        sender = str(row.get("from") or "?")
        receiver = str(row.get("to") or "?")
        text = str(row.get("text") or "")
        if not mid or not text:
            continue
        moment = _parse_time(row.get("at"))
        if since_aware is not None and moment is not None and moment < since_aware:
            continue
        delivered = mid in receipts.get(receiver, set())
        out.append({
            "id": mid,
            "at": _local_naive(row.get("at")),
            "from": sender,
            "to": receiver,
            "summary": str(row.get("summary") or ""),
            "text": text,
            "delivered": delivered,
        })
    return out


def unread(team: str, member: str, mark_read: bool = False, since: datetime | None = None) -> list[dict]:
    """Unread messages addressed to `member` (or broadcast to '*'/'all')."""
    who = normalize_member(team, member)
    receipts = _read_receipts(team).get(who, set())
    since_aware = (since if since.tzinfo else since.astimezone()) - SKEW if since is not None else None
    pending: list[dict] = []
    for row in _read_log(_messages_path(team)):
        mid = str(row.get("id") or "")
        if not mid or mid in receipts:
            continue
        to = str(row.get("to") or "")
        sender = str(row.get("from") or "")
        if to != who and not (to in ("*", "all") and sender != who):
            continue
        moment = _parse_time(row.get("at"))
        if since_aware is not None and moment is not None and moment < since_aware:
            continue
        pending.append({
            "id": mid,
            "at": _local_naive(row.get("at")),
            "from": sender,
            "to": who,
            "summary": str(row.get("summary") or ""),
            "text": str(row.get("text") or ""),
        })
    if mark_read and pending:
        mark_delivered(team, who, [m["id"] for m in pending])
    return pending


def _pid_info(pid: int) -> dict:
    info: dict[str, object] = {"pid": pid}
    _, started = _process_state(pid)  # a start time on Windows only
    if started is not None:
        info["procStart"] = str(started)
    return info


# --- one listener per member ----------------------------------------------------------------

def _write_claim(team: str, member: str, claim: dict) -> None:
    _atomic_write_json(_claim_path(team, member), claim)


def _read_claim(team: str, member: str) -> dict:
    return _read_json_file(_claim_path(team, member))


def _json_now(path: Path) -> dict | None:
    """What a file holds: {} when there is none (or it is no dict), None when it could not be read, still so after
    BUSY_TRIES: not to be written over."""
    for k in range(BUSY_TRIES):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (FileNotFoundError, ValueError):
            return {}
        except OSError:
            if k + 1 < BUSY_TRIES:
                time.sleep(0.005 * (k + 1))
    return None


def _claim_now(team: str, member: str) -> dict | None:
    """The member's claim as it is: {} when there is none (or it is not a claim), None when it could not
    be read (Windows: another listener replacing it this moment, still so after BUSY_TRIES). Telling the
    two apart is what keeps a listener from taking a newer one's claim back over a read that failed."""
    return _json_now(_claim_path(team, member))


def listener(team: str, member: str) -> dict | None:
    """The live listener's claim for a member ({pid, procStart, token, since}), or None."""
    claim = _read_claim(team, normalize_member(team, member))
    return claim if claim and _alive(claim) else None


def _wakes_path(team: str, member: str) -> Path:
    return team_dir(team) / "wakes" / f"{normalize_member(team, member)}.json"


def read_wakes(team: str, member: str) -> dict:
    """What wakehook keeps of a Claude Code member: {"session", "stopped": you ended its turn, "wakes": when it was
    woken, "capped": too often, "read": how far its transcript was looked through for words of yours}; {} for none."""
    return _read_json_file(_wakes_path(team, member))


def write_wakes(team: str, member: str, kept: dict) -> None:
    _atomic_write_json(_wakes_path(team, member), kept)


def held(team: str, member: str) -> str:
    """Why no message wakes a member until you write to it; "" for one that hears them."""
    kept = read_wakes(team, member)
    if kept.get("stopped"):
        return "stopped by you, waits for you"
    if kept.get("capped") and listener(team, member) is None:  # its own listen still brings them
        return f"woken {len(kept.get('wakes') or [])} times in an hour, waits for you"
    return ""


def listen(team: str, member: str, timeout: float = DEFAULT_LISTEN_TIMEOUT,
           poll: float = POLL_SECONDS, since: datetime | None = None,
           watch_pid: int | None = None, ack: bool = True,
           stop: Callable[[], bool] | None = None, report: dict | None = None, hook: bool = False,
           hold: Callable[[], bool] | None = None) -> list[dict]:
    """Wait until unread message(s) arrive for `member` and return them: marked delivered with
    ack, else left for the caller to mark once they are out (`ack()`).

    Returns at once if unread messages are already waiting, and [] if `timeout` expires or
    `watch_pid` is no longer alive (or `stop()` says so: an MCP wait cancelled). Claims the member's listener file first; when a newer
    listener takes the claim over, raises Superseded without marking anything or touching the
    newer one's claim.

    A bus folder it may read but not write (agy's terminal sandbox) does not stop it: it waits
    without a claim (nobody sees it listening, and it is never superseded) and says so in
    `report["claimed"]`.

    hook: wakehook's, which stands in for the member's own listen (its claim says so). hold: while true,
    what is there stays where it is.
    """
    who = normalize_member(team, member)
    token = uuid.uuid4().hex
    claim = {**_pid_info(os.getpid()), "token": token, "since": _now_iso(),
             **({"hook": True} if hook else {})}
    try:
        _write_claim(team, who, claim)
        claimed = True
    except OSError:
        claimed = False
    if report is not None:
        report["claimed"] = claimed

    def mine() -> bool | None:
        """Whether the claim is still this listener's; None: it could not be read just now."""
        if not claimed:
            return True
        current = _claim_now(team, who)
        if current is None:
            return None
        if not current:  # removed from outside (a cleared presence folder): claimed again
            with contextlib.suppress(OSError):
                _write_claim(team, who, claim)
            return True
        return current.get("token") == token

    watch_info = _pid_info(watch_pid) if watch_pid else None
    msg_file = _messages_path(team)
    last_stat: tuple[int, int] | None = (-1, -1)
    deadline = time.monotonic() + max(0.0, timeout)
    checks = 0
    try:
        while True:
            if mine() is False:
                raise Superseded(who)
            try:
                st = msg_file.stat()
                sig: tuple[int, int] | None = (st.st_mtime_ns, st.st_size)
            except OSError:
                sig = None
            if sig != last_stat:
                last_stat = sig
                ready = unread(team, who, since=since)
                owned = mine() if ready else True
                if owned is False:
                    raise Superseded(who)
                if owned is None or (ready and hold is not None and hold()):  # not sure it is still ours, or held: looked at again next poll
                    last_stat = None
                elif ready:
                    if ack:
                        mark_delivered(team, who, [m["id"] for m in ready])
                    return ready
            checks += 1
            if watch_info is not None and checks % 4 == 0 and not _alive(watch_info):
                return []
            if time.monotonic() >= deadline or (stop is not None and stop()):
                return []
            time.sleep(min(poll, max(0.01, deadline - time.monotonic())))
    finally:
        if claimed and (_claim_now(team, who) or {}).get("token") == token:
            with contextlib.suppress(OSError):
                _claim_path(team, who).unlink()


# --- presence and session bindings -----------------------------------------------------

def _read_json_file(path: Path) -> dict:
    for k in range(BUSY_TRIES):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except PermissionError:
            # Windows: file is being atomically replaced by another listener or runner; retry briefly.
            if k + 1 < BUSY_TRIES:
                time.sleep(0.005 * (k + 1))
                continue
            return {}
        except (OSError, ValueError):
            return {}
    return {}


def write_presence(team: str, member: str, cli: str = "agy", session_id: str = "",
                   pid: int | None = None, state: str = "working") -> dict:
    who = normalize_member(team, member)
    existing = _read_json_file(_presence_path(team, who))
    proc = _pid_info(os.getpid() if pid is None else pid)
    data = {
        **existing,
        "team": team,
        "member": who,
        "cli": cli,
        "pid": proc["pid"],
        "procStart": proc.get("procStart"),
        "session_id": session_id or str(existing.get("session_id") or ""),
        "state": state,
        "started": str(existing.get("started") or _now_iso()),
        "updated": _now_iso(),
    }
    try:
        _atomic_write_json(_presence_path(team, who), data)
    except OSError:
        pass
    return data


def update_presence(team: str, member: str, **fields: object) -> None:
    who = normalize_member(team, member)
    path = _presence_path(team, who)
    existing = _read_json_file(path)
    if not existing and not fields.get("pid"):
        existing = {"team": team, "member": who}
    existing.update(fields)
    existing["updated"] = _now_iso()
    try:
        _atomic_write_json(path, existing)
    except OSError:
        pass


def clear_presence(team: str, member: str) -> None:
    who = normalize_member(team, member)
    try:
        _presence_path(team, who).unlink(missing_ok=True)
    except OSError:
        pass


def read_presence(team: str) -> dict[str, dict]:
    """member -> live presence dict, only for members whose runner or listener process is alive.
    The listener is its claim file's (a listener_pid in the presence file, from before claims,
    counts too)."""
    folder = _presence_dir(team)
    if not folder.is_dir():
        return {}
    names = {path.stem for path in folder.glob("*.json")} | {path.stem for path in folder.glob("*.listen")}
    live: dict[str, dict] = {}
    for name in sorted(names):
        info = _read_json_file(folder / f"{name}.json")
        who = str(info.get("member") or name)
        runner_alive = bool(info.get("pid")) and _alive(info)
        listener_alive = listener(team, name) is not None
        if not listener_alive and info.get("listener_pid"):
            linfo = {"pid": info["listener_pid"]}
            if info.get("listener_start"):
                linfo["procStart"] = info["listener_start"]
            listener_alive = _alive(linfo)
        if not runner_alive and not listener_alive:
            continue
        live[who] = {
            **info,
            "member": who,
            "runner_alive": runner_alive,
            "listening": listener_alive,
        }
    return live


def is_alive(team: str, member: str) -> bool:
    info = read_presence(team).get(normalize_member(team, member))
    return bool(info and info.get("runner_alive"))


def read_bindings(team: str) -> dict[str, dict]:
    """member -> {session_id, cli, created, updated} for this team."""
    data = _read_json_file(_bindings_path(team))
    raw = data.get("members") if isinstance(data.get("members"), dict) else {}
    return {str(k): v for k, v in raw.items() if isinstance(v, dict)}


def save_binding(team: str, member: str, session_id: str, cli: str = "agy", created: str = "",
                 seconds: float = BIND_SECONDS) -> bool:
    """Remember which conversation/session id belongs to this team member. One at a time (_alone): members that start
    together each wrote back what they had read, without the others. False when it was not: another still wrote after
    so many seconds, or the file could not be read or written. It is as it was then, and the caller tries again or says so."""
    if not session_id:
        return False
    who = normalize_member(team, member)
    path = _bindings_path(team)
    with contextlib.suppress(OSError), _alone(path, seconds) as ours:
        data = _json_now(path) if ours else None
        if data is None:
            return False  # the others' are in it
        members = data.get("members") if isinstance(data.get("members"), dict) else {}
        members[who] = {
            "session_id": session_id,
            "cli": cli,
            "created": created or _now_iso(),
            "updated": _now_iso(),
        }
        _atomic_write_json(path, {"members": members})
        return True
    return False


# --- transparent tab runner for agy team members ---------------------------------------

def _set_tab_title(title: str) -> None:
    """Set the terminal tab/console title so Windows Terminal focus/close can find it."""
    if sys.platform == "win32":
        import ctypes

        with contextlib.suppress(Exception):
            ctypes.windll.kernel32.SetConsoleTitleW(title)
    try:
        sys.stdout.write(f"\033]0;{title}\007")
        sys.stdout.flush()
    except OSError:
        pass


def _after_agy_failed(code: int) -> None:
    """agy ended with a failure: read its quota afresh, so the next pick follows a model that ran
    out (its interactive screen is the tab's, so its words cannot be read here). An expired
    --print-timeout and Ctrl+C are no failure of the model."""
    if code in (0, PRINT_TIMEOUT_EXIT) or code in INTERRUPTED:
        return
    with contextlib.suppress(Exception):  # a quota read is a courtesy: the member's exit code stands
        from . import agy

        agy.refresh_quota(timeout=25)
        model, why = agy.pick_model()
        print(f"agy ended (code {code}); its quota was read again: next pick {model or 'none'}"
              f"{f' ({why})' if why else ''}.", file=sys.stderr)


def run_member(team: str, member: str, argv: list[str], cli: str = "agy", created: str = "",
               beside: Callable[[threading.Event], None] | None = None) -> int:
    """Run a team member CLI inside its tab while tracking its live process presence. beside: run
    on a thread for as long as the CLI runs, told to stop by the event (Codex's deliverer)."""
    who = normalize_member(team, member)
    session_name = f"{team}-{who}"
    _set_tab_title(session_name)

    session_id, bound = "", True
    if "--conversation" in argv:
        idx = argv.index("--conversation")
        if idx + 1 < len(argv):
            session_id = argv[idx + 1]
            bound = save_binding(team, who, session_id, cli=cli, created=created)

    env = dict(os.environ)
    env["TABMANCER_TEAM"] = team
    env["TABMANCER_MEMBER"] = who
    env[BUS_ENV] = str(bus_root())
    env[AGENT_PID_ENV] = str(os.getpid())  # this runner lives exactly as long as the member's CLI

    write_presence(team, who, cli=cli, session_id=session_id, pid=os.getpid(), state="working")
    stop = threading.Event()
    helper = threading.Thread(target=beside, args=(stop,), daemon=True) if beside is not None else None
    try:
        proc = subprocess.Popen(argv, env=env)
        write_presence(team, who, cli=cli, session_id=session_id, pid=proc.pid, state="working")
        if helper is not None:
            helper.start()
        code = proc.wait()
    except OSError as error:
        print(f"Could not start {argv[0] if argv else cli}: {error}", file=sys.stderr)
        return 127
    finally:
        stop.set()
        if helper is not None and helper.is_alive():
            helper.join(timeout=5)
        clear_presence(team, who)
    if session_id and not bound and not save_binding(team, who, session_id, cli=cli, created=created):
        print(f"Which conversation is {session_name}'s could not be noted ({_bindings_path(team)}): tabmancer may not "
              f"find it again. It is {session_id}.", file=sys.stderr)  # till now its presence told it
    if cli == "agy":
        _after_agy_failed(code)
    return code


# --- the commands: `tabmancer team send/listen/who`, and this file run on its own -----------

def send_command(team: str, to: str, text: str, sender: str = "", summary: str = "",
                 members: set[str] | None = None, deaf: Callable[[str, str], str] | None = None) -> int:
    """`send`: one message on the bus. The sender is --from, else the member this runs for
    (TABMANCER_MEMBER); with neither, a person at a terminal is you, an agent is told to say. deaf: what to add
    for (sender, receiver) where nobody listens (wake.deaf; a copy in the bus folder cannot tell)."""
    sender = sender or os.environ.get("TABMANCER_MEMBER", "")
    if not sender:
        if agent_caller():  # a member without its name: never sent as you
            print(f"Say who sends it: add --from <your member name> (`who {team}` lists them).", file=sys.stderr)
            return 1
        sender = YOU
    text = text.strip()
    if not text:
        print("Message cannot be empty.", file=sys.stderr)
        return 1
    to = normalize_member(team, to)
    if members and to not in ("*", "all") and to not in members:
        print(f"No member {to} on team {team}. Members: {', '.join(sorted(members))}.", file=sys.stderr)
        return 1
    try:
        record = send(team, sender, to, text, summary=summary)
    except OSError as problem:
        print(f"NOT sent to {to}: {problem.strerror or problem}. Send it again in a moment.", file=sys.stderr)
        return 1
    print(f"Sent to {record['to']} (id {record['id']}).", flush=True)
    if deaf is not None:
        with contextlib.suppress(Exception):  # the message is out, whatever cannot be read of its receiver
            if said := deaf(record["from"], record["to"]):
                print(said)
    return 0


def header(msg: dict) -> str:
    """How a listen (and agy's Stop hook) heads a message it prints: '[12:41:59 from lead]'. The
    Stop hook looks for it in an agy member's transcript to tell what a listen already showed."""
    return f"[{msg['at'].strftime('%H:%M:%S')} from {msg.get('from')}]"


def listen_command(team: str, member: str, timeout: float = DEFAULT_LISTEN_TIMEOUT,
                   since: datetime | None = None) -> int:
    """`listen`: wait for this member's messages, print them, and only then mark them read."""
    who = normalize_member(team, member)
    report: dict = {}
    try:
        # It lives as long as its agent: the shell between them is not the agent.
        arrived = listen(team, who, timeout=timeout, since=since, watch_pid=agent_pid(), ack=False, report=report,
                         hold=lambda: bool(read_wakes(team, who).get("stopped")))
    except Superseded:
        print(f"[superseded] A newer listen for {who} on team {team} is waiting for {who}'s messages; "
              "it delivers them. Nothing to do here: do not start another.")
        return 0
    if not arrived:
        print(f"[timeout] No messages for {who} in team {team}.")
        return 0
    for msg in arrived:
        print(f"{header(msg)}: {msg['text']}")
    sys.stdout.flush()
    try:
        ack(team, who, [msg["id"] for msg in arrived])  # read only once it is out
    except OSError:
        print(ACKS_OFF)
    else:
        if report.get("claimed") is False:
            print(PRESENCE_OFF)
    return 0


# What a listen says when it may read the bus folder but not write it (agy's terminal sandbox).
ACKS_OFF = ("[acks off] This command could not write the bus folder (a sandbox?), so these messages "
            "are still unread and the next listen shows them again. Mark them read now: call the "
            "team_inbox tool with ack: true if you have it, else run your bus commands outside the "
            "sandbox (BypassSandbox).")
PRESENCE_OFF = ("[presence off] This command could not write the bus folder, so your team does not see "
                "you listening.")


DELIVERY_MOST = 120  # characters of a delivery note in who and team_status


def delivery_words(info: object) -> str:
    """What happened last when the bus handed a member its messages (a Codex member's `codex queue`,
    codexbus), from its live presence: 'delivery: queued', 'delivery failed: ...'; '' when none."""
    note = " ".join(str(info.get("delivery") or "").split()) if isinstance(info, dict) else ""
    if not note:
        return ""
    note = note if note.startswith("delivery") else f"delivery: {note}"
    return note if len(note) <= DELIVERY_MOST else note[:DELIVERY_MOST - 3] + "..."


def who_command(team: str, members: list[str]) -> int:
    """`who` as a copy in the bus folder sees it: each member, open or not, listening or not."""
    live = read_presence(team)
    for name in members or sorted(live):
        info = live.get(name)
        state = "listening" if info and info.get("listening") else "open" if info else "closed"
        delivery = delivery_words(info)
        print(f"{name} ({team}-{name}) · {info.get('cli', '?') if info else '?'} · {state}"
              + (f" · {delivery}" if delivery else ""))
    return 0


def _team_file(team: str) -> Path:
    return team_dir(team) / TEAM_FILE


def _read_team_file(team: str) -> tuple[datetime | None, list[str]]:
    data = _read_json_file(_team_file(team))
    members = data.get("members") if isinstance(data.get("members"), list) else []
    return _parse_time(data.get("created")), [str(m) for m in members]


def _plain_path(path: str) -> str:
    """A path as a shell takes it without quotes: Windows' short form when it holds a space
    (quotes would make PowerShell take the path for a string, not a command)."""
    if " " not in path:
        return path
    if sys.platform == "win32":
        import ctypes

        with contextlib.suppress(Exception):
            buffer = ctypes.create_unicode_buffer(1024)
            if ctypes.windll.kernel32.GetShortPathNameW(path, buffer, 1024) and " " not in buffer.value:
                return buffer.value
    return f'"{path}"'


def install(team: str, created: str = "", members: list[str] | None = None) -> str:
    """Put this file and what it needs to know of the team into the team's bus folder, for members
    whose sandbox cannot read the tabmancer package (agy): they run it with the plain interpreter
    and no site-packages. Rewritten only when it changed. Returns the command that runs it, for
    their prompts: `<command> listen <team> <member>`, `<command> send <team> <to> "..." --from x`."""
    folder = team_dir(team)
    folder.mkdir(parents=True, exist_ok=True)
    code = (f"# Generated by tabmancer from teambus.py when the team starts: edits here are overwritten.\n"
            f"{Path(__file__).read_text(encoding='utf-8')}\n\n"
            "if __name__ == \"__main__\":\n    raise SystemExit(main(standalone=True))\n")
    target = folder / CLI_FILE
    with contextlib.suppress(OSError):
        if not target.is_file() or target.read_text(encoding="utf-8") != code:
            tmp = target.with_suffix(f".{os.getpid()}.tmp")
            tmp.write_text(code, encoding="utf-8")
            os.replace(tmp, target)
    info = {"name": team, "created": created, "members": list(members or [])}
    with contextlib.suppress(OSError):
        if _read_json_file(_team_file(team)) != info:
            _atomic_write_json(_team_file(team), info)
    return command(team)


def console_python(python: str = "") -> str:
    """The Python for a child tabmancer starts that has a console or pipes of its own to read and write
    (a member's tab, an MCP server, a hook, a helper): python (sys.executable by default), but never
    pythonw.exe, which has no console: started windowless (the tabmancer-startup or tabmancer-desktop
    launcher, the monitor's window), sys.executable is pythonw, and a tab running it would show
    nothing. python.exe beside it instead; off Windows, or with none beside it, as given. The one copy:
    here, as this file also runs on its own (teambus_cli.py)."""
    python = python or sys.executable
    folder, name = os.path.split(python)
    if sys.platform == "win32" and name.lower() == "pythonw.exe":
        found = os.path.join(folder, "python.exe")
        if os.path.isfile(found):
            return found
    return python


def command(team: str) -> str:
    """The command that runs the team's copy of this file (what install writes), for prompts:
    `<command> listen <team> <member>`. Writes nothing."""
    # not a venv's: its files may be hidden
    python = console_python(getattr(sys, "_base_executable", "") or sys.executable)
    return f"{_plain_path(python)} -I {_plain_path(str(team_dir(team) / CLI_FILE))}"


def main(argv: list[str] | None = None, standalone: bool = False) -> int:
    """This file run on its own (`python -I teambus_cli.py listen|send|who <team> ...`): the bus
    folder is the one it lies in unless TABMANCER_BUS_DIR says otherwise."""
    import argparse

    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass
    if standalone and not os.environ.get(BUS_ENV):
        os.environ[BUS_ENV] = str(Path(__file__).resolve().parent.parent)
    parser = argparse.ArgumentParser(prog=CLI_FILE)
    commands = parser.add_subparsers(dest="command", required=True)
    listening = commands.add_parser("listen", help="wait for this member's messages, print them and exit")
    listening.add_argument("team")
    listening.add_argument("member", nargs="?", default="")
    listening.add_argument("--timeout", type=float, default=DEFAULT_LISTEN_TIMEOUT)
    sending = commands.add_parser("send", help="send a message to a member (or 'all')")
    sending.add_argument("team")
    sending.add_argument("--from", dest="sender", default="")
    sending.add_argument("--summary", default="")
    sending.add_argument("to")
    sending.add_argument("message", nargs="+")
    who = commands.add_parser("who", help="the team's members, and who is listening")
    who.add_argument("team")
    try:
        opts = parser.parse_args(argv)
    except SystemExit as exc:
        return int(exc.code) if isinstance(exc.code, int) else 2
    created, members = _read_team_file(opts.team)
    if opts.command == "listen":
        member = opts.member or os.environ.get("TABMANCER_MEMBER", "")
        if not member:
            print("Name the member to listen for (or set TABMANCER_MEMBER).", file=sys.stderr)
            return 1
        return listen_command(opts.team, member, timeout=opts.timeout, since=created)
    if opts.command == "send":
        return send_command(opts.team, opts.to, " ".join(opts.message), sender=opts.sender, summary=opts.summary,
                            members=set(members) or None)
    return who_command(opts.team, members)
