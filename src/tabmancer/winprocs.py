"""The processes running on Windows, by the name of their executable, cheap enough for every poll.

A Toolhelp snapshot names every process there is, and reading some 700 of them from Python takes about
20 ms. The pids alone take a tenth of a millisecond (EnumProcesses), so each pid's name is remembered
once read: a poll asks only about the pids it has not seen, and again about the ones it is about to
name, as Windows gives a pid to another program once its own is gone. A pid remembered under another
program's name could hide a new one that way, so all are read afresh every ALL_AGAIN seconds.

holders() says which processes have a file open. Windows takes 20 to 350 ms to say it, so it is asked
only where something is in doubt, never at every poll and never on a window's own thread (may_wait).

Nothing here changes a process, and nothing of a command line is read. Not on Windows: None.
"""

from __future__ import annotations

import ctypes
import functools
import sys
import threading
import time
from ctypes import wintypes
from pathlib import Path

ALL_AGAIN = 30.0  # seconds a remembered name is believed without a look at every process
MOST_PIDS = 1 << 16
QUERY_LIMITED = 0x1000  # PROCESS_QUERY_LIMITED_INFORMATION

_lock = threading.Lock()  # the poll's thread and one opening tabs may both ask
_names: dict[int, str] = {}  # pid -> its executable's name, lower case
_all_at = 0.0  # when every process was last read (monotonic), 0.0: not yet


# Windows' own structures, each made once: ctypes keeps every type a pointer was made to for good, so one made
# at each call is never let go (7 KB a call: at every poll for two and a half days, 0.8 GB).
class Entry(ctypes.Structure):
    _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD),
                ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
                ("pcPriClassBase", ctypes.c_long), ("dwFlags", wintypes.DWORD),
                ("szExeFile", ctypes.c_wchar * 260)]


class Unique(ctypes.Structure):
    _fields_ = [("pid", wintypes.DWORD), ("started", wintypes.FILETIME)]


class Info(ctypes.Structure):
    _fields_ = [("process", Unique), ("app", ctypes.c_wchar * 256), ("service", ctypes.c_wchar * 64),
                ("kind", ctypes.c_int), ("status", wintypes.ULONG), ("session", wintypes.DWORD),
                ("restartable", wintypes.BOOL)]


@functools.cache
def _calls() -> tuple:
    """(kernel32, psapi), made once: every WinDLL is a class of its own with one more for each call, some 100 objects in
    cycles, and these are asked every few seconds for as long as a dashboard is open."""
    psapi, kernel32 = (ctypes.WinDLL(name, use_last_error=True) for name in ("psapi", "kernel32"))
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                                    ctypes.POINTER(wintypes.DWORD)]
    kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    for call in (kernel32.Process32FirstW, kernel32.Process32NextW):
        call.argtypes = [wintypes.HANDLE, ctypes.POINTER(Entry)]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    return kernel32, psapi


def _enum() -> list[int] | None:
    """Every pid there is; None when Windows does not say."""
    _, psapi = _calls()
    room = 4096
    while room <= MOST_PIDS:
        found, used = (wintypes.DWORD * room)(), wintypes.DWORD()
        if not psapi.EnumProcesses(found, ctypes.sizeof(found), ctypes.byref(used)):
            return None
        count = used.value // ctypes.sizeof(wintypes.DWORD)
        if count < room:
            return list(found[:count])
        room *= 4  # full: there may be more
    return None


def _name(pid: int) -> str | None:
    """The file name of this process's executable, lower case; None where it cannot be opened (a
    protected one, or gone)."""
    kernel32, _ = _calls()
    handle = kernel32.OpenProcess(QUERY_LIMITED, False, pid)
    if not handle:
        return None
    try:
        path, size = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
        if not kernel32.QueryFullProcessImageNameW(handle, 0, path, ctypes.byref(size)):
            return None
        return path.value.rsplit("\\", 1)[-1].lower()
    finally:
        kernel32.CloseHandle(handle)


def _snapshot() -> dict[int, str] | None:
    """Every process's pid and executable name (lower case), from one Toolhelp snapshot; None when it fails."""
    kernel32, _ = _calls()
    snapshot = kernel32.CreateToolhelp32Snapshot(0x2, 0)  # TH32CS_SNAPPROCESS
    if not snapshot or snapshot == wintypes.HANDLE(-1).value:
        return None
    names: dict[int, str] = {}
    try:
        entry = Entry()
        entry.dwSize = ctypes.sizeof(Entry)
        more = kernel32.Process32FirstW(snapshot, ctypes.byref(entry))
        while more:
            names[int(entry.th32ProcessID)] = entry.szExeFile.lower()
            more = kernel32.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        kernel32.CloseHandle(snapshot)
    return names


def is_named(name: str, exe: str) -> bool:
    """Whether a process's executable is this one. One that updated itself while it ran goes on from its old
    file under a new name (agy.exe.1797923607848820000.old): it is still that program."""
    return name == exe or name.startswith(exe + ".")


def pids(exe: str) -> list[int] | None:
    """The pids of the processes running this executable (lower case: "agy.exe"); None where they cannot be
    listed (not Windows, or it does not say)."""
    global _all_at, _names
    if sys.platform != "win32":
        return None
    with _lock:
        there = _enum()
        now = time.monotonic()
        if there is None or not _all_at or now - _all_at >= ALL_AGAIN:
            every = _snapshot()
            if every is None:
                return None
            _names, _all_at = every, now
            return [pid for pid, name in _names.items() if is_named(name, exe)]
        known = {pid: _names[pid] for pid in there if pid in _names}
        for pid in there:
            if pid not in known or is_named(known[pid], exe):  # new, or about to be named: asked now
                known[pid] = _name(pid) or known.get(pid, "")  # one that cannot be opened keeps its name
        _names = known
        return [pid for pid, name in known.items() if is_named(name, exe)]


def may_wait() -> bool:
    """Whether this thread may take a third of a second: any but the one a window or the terminal dashboard
    draws on."""
    drawing = "PySide6.QtWidgets" in sys.modules or "textual.app" in sys.modules
    return not (drawing and threading.current_thread() is threading.main_thread())


MORE_DATA = 234  # ERROR_MORE_DATA: more processes than there was room for


def holders(path: Path) -> set[int] | None:
    """The pids of the processes that have this file open, as Windows' Restart Manager says (it only looks);
    None where it cannot be asked, or does not answer."""
    if sys.platform != "win32":
        return None
    try:
        manager = ctypes.WinDLL("rstrtmgr")
        session, key = wintypes.DWORD(), ctypes.create_unicode_buffer(33)
        if manager.RmStartSession(ctypes.byref(session), 0, key) != 0:
            return None
        try:
            files = (wintypes.LPCWSTR * 1)(str(path))
            if manager.RmRegisterResources(session, 1, files, 0, None, 0, None) != 0:
                return None
            room = 16
            for _ in range(3):  # it may grow between two asks
                found, needed = (Info * room)(), wintypes.UINT()
                count, reasons = wintypes.UINT(room), wintypes.DWORD()
                said = manager.RmGetList(session, ctypes.byref(needed), ctypes.byref(count), found,
                                         ctypes.byref(reasons))
                if said == 0:
                    return {int(one.process.pid) for one in found[:count.value]}
                if said != MORE_DATA:
                    return None
                room = needed.value + 8
            return None
        finally:
            manager.RmEndSession(session)
    except (OSError, AttributeError):
        return None
