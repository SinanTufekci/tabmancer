"""What agy tells its status line, kept for the dashboard: a tee in front of the statusLine command.

agy runs the command named in its settings.json (statusLine: {"type": "command", "command": ...}) and
hands it a JSON object on stdin: the model, how full its context window is and how big, the quota left
per bucket with its reset, the plan, the count of background tasks. Only an interactive agy does (`agy -p`
does not), and nothing else on disk holds the window's size or the live quota. This module sits in front of
that command: it keeps the fields tabmancer shows (a few small ones, never a path, a cost or a prompt), runs
the command the person had (the same stdin, its output and exit code as they were), and so changes nothing
they see.

    python -I -m tabmancer.agystatus [-- <command>]     the tee: what the status line runs
    tabmancer agy-statusline install|remove|status      change agy's settings (a step of its own)

`install` wraps the statusLine command already there (kept in agy-statusline.json, so that a command with
pipes or quotes is run as it was, by a shell) or adds a statusLine that only keeps the fields; `remove`
puts it back as it was. The fields are kept per conversation (agy-statusline/<conversation>.json, the id
from the transcript path agy names), read back with read(). The names of the fields are NOT verified: they are
the ones a status-line script of the person's own reads, and no real agy run has been checked against them yet
(AGY_STATUSLINE_DEBUG=1 agy, then its statusline-debug.json, settles it). Every field is read defensively (one
that is not there, or not the type it should be, is left out), and the dashboard shows what is there and
nothing else, so a wrong name costs a figure, not a crash.

The tee imports only the standard library, and keeps its work to a few milliseconds: it runs every time
agy redraws its status line.
"""

from __future__ import annotations

import json
import math
import os
import re
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

MARK = "tabmancer.agystatus"  # what tells a statusLine command that is ours
DIR = "agy-statusline"
SIDECAR = "agy-statusline.json"  # {"inner": the command the person had, "added": whether there was none}
KEEP = 60  # conversations kept: the newest by time
MAX_STDIN = 1_000_000  # bytes: a status line's JSON is a few hundred
SAVE_EVERY = 2.0  # seconds: a status line redrawn within this of the last save, with the same fields, is not saved again
QUOTA_BUCKETS = 24
TRANSCRIPT = re.compile(r"[\\/]brain[\\/]([0-9A-Za-z][0-9A-Za-z-]{7,63})[\\/]")
ID_KEYS = ("conversation_id", "conversationId", "session_id", "sessionId")
UNKNOWN = "_unknown"


# --- what is kept ----------------------------------------------------------------------------------

def _text(value: object, limit: int = 80) -> str:
    return value.strip()[:limit] if isinstance(value, str) else ""


def _number(value: object) -> float | None:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) else None


def _whole(value: object) -> int | None:
    number = _number(value)
    return int(number) if number is not None and number >= 0 else None


def _pick(mapping: dict, *keys: str) -> object:
    """First present non-None value across snake_case / camelCase key aliases."""
    for key in keys:
        if key in mapping and mapping[key] is not None:
            return mapping[key]
    return None


def conversation_of(data: dict) -> str:
    """The conversation a status line's JSON belongs to: an id it names, else the one in its transcript path.
    '' when it names neither."""
    for key in ID_KEYS:
        found = _text(data.get(key), 64)
        if re.fullmatch(r"[0-9A-Za-z][0-9A-Za-z-]{7,63}", found):
            return found
    path = _pick(data, "transcript_path", "transcriptPath")
    found = TRANSCRIPT.search(path) if isinstance(path, str) else None
    return found.group(1) if found else ""


def keep(data: object) -> dict:
    """The fields of a status line's JSON worth keeping, each only when it is there and of the type it should
    be: {'model': {'id', 'display_name', 'effort'}, 'context_window': {'used_percentage', 'context_window_size',
    'total_input_tokens'}, 'quota': {bucket: {'remaining_fraction', 'reset_time' | 'reset_in_seconds',
    'disabled'}}, 'plan_tier', 'task_count', 'artifact_count'}. Accepts both snake_case and camelCase keys.
    {} for anything that is no object."""
    if not isinstance(data, dict):
        return {}
    kept: dict = {}
    model = data.get("model")
    if isinstance(model, dict):
        fields = {
            "id": _text(_pick(model, "id")),
            "display_name": _text(_pick(model, "display_name", "displayName")),
            "effort": _text(_pick(model, "effort")),
        }
        fields = {key: text for key, text in fields.items() if text}
        if fields:
            kept["model"] = fields
    window = _pick(data, "context_window", "contextWindow")
    if isinstance(window, dict):
        used = _number(_pick(window, "used_percentage", "usedPercentage"))
        fields = {
            "used_percentage": round(used, 1) if used is not None and 0 <= used <= 100 else None,
            "context_window_size": _whole(_pick(window, "context_window_size", "contextWindowSize")),
            "total_input_tokens": _whole(_pick(window, "total_input_tokens", "totalInputTokens")),
        }
        fields = {key: number for key, number in fields.items() if number is not None}
        if fields:
            kept["context_window"] = fields
    quota = data.get("quota")
    if isinstance(quota, dict):
        buckets = {}
        for name, bucket in list(quota.items())[:QUOTA_BUCKETS]:
            if not isinstance(bucket, dict) or not _text(name):
                continue
            left = _number(_pick(bucket, "remaining_fraction", "remainingFraction"))
            seconds = _number(_pick(bucket, "reset_in_seconds", "resetInSeconds"))
            disabled = bucket.get("disabled")
            fields = {
                "remaining_fraction": round(left, 4) if left is not None and 0 <= left <= 1 else None,
                "reset_time": _text(_pick(bucket, "reset_time", "resetTime"), 40) or None,
                "reset_in_seconds": seconds if seconds is not None and seconds >= 0 else None,
                "disabled": disabled if isinstance(disabled, bool) else None,
            }
            fields = {key: value for key, value in fields.items() if value is not None}
            if fields:
                buckets[_text(name, 60)] = fields
        if buckets:
            kept["quota"] = buckets
    plan_tier = _text(_pick(data, "plan_tier", "planTier"))
    if plan_tier:
        kept["plan_tier"] = plan_tier
    for canonical, alias in (("task_count", "taskCount"), ("artifact_count", "artifactCount")):
        whole = _whole(_pick(data, canonical, alias))
        if whole is not None:
            kept[canonical] = whole
    return kept


# --- the tee -----------------------------------------------------------------------------------------

def _config_dir() -> Path:
    from .config import config_dir

    return config_dir()


def _file(name: str) -> str:
    return f"{DIR}/{name}.json"


def save(data: object, now: float | None = None) -> bool:
    """Keep what a status line's JSON says, under its conversation: the fields (keep) and when. Nothing when it
    has none, or when the same fields were saved a moment ago. Never raises: a note that is not kept costs
    the dashboard a figure, not the person their status line."""
    try:
        from .config import read_json, write_json

        kept = keep(data)
        if not kept:
            return False
        now = time.time() if now is None else now
        name = _file(conversation_of(data) or UNKNOWN)  # type: ignore[arg-type]
        before = read_json(name, 1)
        if isinstance(before, dict) and before.get("fields") == kept and now - float(before.get("saved_at") or 0) < SAVE_EVERY:
            return False
        fresh = not isinstance(before, dict)
        write_json(name, {"saved_at": now, "fields": kept}, indent=None)
        if fresh:
            _prune()
        return True
    except Exception:  # noqa: BLE001 - see above
        return False


def _prune() -> None:
    """The newest KEEP conversations stay."""
    folder = _config_dir() / DIR
    try:
        files = sorted((p for p in folder.glob("*.json") if p.is_file()), key=lambda p: p.stat().st_mtime, reverse=True)
    except OSError:
        return
    for old in files[KEEP:]:
        try:
            old.unlink()
        except OSError:
            pass


def _inner() -> str:
    from .config import read_json

    saved = read_json(SIDECAR, 1)
    return str(saved.get("inner") or "") if isinstance(saved, dict) else ""


def tee(argv: list[str], stdin: bytes) -> int:
    """What the status line runs: keep the fields, then run the person's command with the same stdin, its
    output going out as it is. argv: the command after `--` (run as it stands); none: the one install kept
    (run by a shell, as agy would have). No command at all: nothing is printed."""
    try:
        data = json.loads(stdin.decode("utf-8", errors="replace") or "null")
    except ValueError:
        data = None
    save(data)
    command: str | list[str] = argv or _inner()
    if not command:
        return 0
    try:
        done = subprocess.run(command, shell=isinstance(command, str), input=stdin, check=False)  # the person's own command
    except OSError as problem:
        print(f"tabmancer agy-statusline: cannot run the status line command: {problem}", file=sys.stderr)
        return 127
    return done.returncode


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else list(argv)
    if args[:1] in (["install"], ["remove"], ["status"]):
        return _control(args[0])
    if args[:1] == ["--"]:
        args = args[1:]
    try:
        raw = sys.stdin.buffer.read(MAX_STDIN)
    except (OSError, ValueError, AttributeError):
        raw = b""
    return tee(args, raw)


# --- agy's settings: wrap the status line, or put it back -----------------------------------------------

class SettingsError(Exception):
    """agy's settings are there but not something a status line can be added to."""


def settings_file() -> Path:
    from . import agyplugin

    return agyplugin.settings_file()


def wrapper() -> str:
    """The command the statusLine gets: tabmancer's own interpreter (never pythonw: a status line is read from
    stdout), quoted as a hook is."""
    import shlex

    from . import agyplugin, isolated

    exe = sys.executable
    if exe.lower().endswith("pythonw.exe"):
        exe = exe[:-5] + exe[-4:]
    if os.name == "nt":
        return f"{agyplugin._cmd_word(exe)} {isolated.arguments(MARK, agyplugin._cmd_word)}"
    return f"'{exe}' {isolated.arguments(MARK, shlex.quote)}"


def _read_settings() -> dict:
    path = settings_file()
    if not path.exists():
        return {}
    try:
        settings = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as problem:
        raise SettingsError(f"{path} cannot be read as JSON ({problem})") from problem
    if not isinstance(settings, dict):
        raise SettingsError(f"{path} is not a JSON object")
    line = settings.get("statusLine")
    if line is not None and (not isinstance(line, dict) or line.get("type", "command") != "command"
                             or not isinstance(line.get("command", ""), str)):
        raise SettingsError(f"{path}: statusLine is not a command status line")
    return settings


def _write_settings(settings: dict) -> None:
    from . import agyplugin

    agyplugin._write_settings(settings)


def is_ours(command: object) -> bool:
    return isinstance(command, str) and MARK in command


def status() -> str:
    """'installed' (agy's status line is ours), 'missing', or 'unreadable' (its settings cannot be read)."""
    try:
        line = _read_settings().get("statusLine")
    except SettingsError:
        return "unreadable"
    return "installed" if isinstance(line, dict) and is_ours(line.get("command")) else "missing"


def install() -> tuple[bool, str]:
    """Wrap agy's status line. Idempotent: one that is ours already is only pointed at this interpreter. What the
    person had is kept in agy-statusline.json (before agy's settings change, so a failure in between loses
    nothing). Not done, and said so, while another tabmancer changes agy's settings."""
    return _one_at_a_time(_install)


def _one_at_a_time(change: Callable[[], tuple[bool, str]]) -> tuple[bool, str]:
    from . import agyplugin
    from .config import Busy

    try:
        with agyplugin.settings_lock():
            return change()
    except Busy as problem:
        return False, f"not changed: {problem}"


def _install() -> tuple[bool, str]:
    from .config import write_json

    try:
        settings = _read_settings()
    except SettingsError as problem:
        return False, f"not changed: {problem}"
    line = settings.get("statusLine") if isinstance(settings.get("statusLine"), dict) else None
    command = wrapper()
    if line is not None and is_ours(line.get("command")):
        if line.get("command") == command:
            return True, "agy's status line is already wrapped: nothing changed."
        line["command"] = command
        _write_settings(settings)
        return True, "agy's status line was wrapped already: now it names this tabmancer's interpreter."
    had = str(line.get("command") or "") if line else ""
    write_json(SIDECAR, {"inner": had, "added": line is None}, indent=1)
    settings["statusLine"] = {**(line or {}), "type": "command", "command": command}
    _write_settings(settings)
    return True, (f"agy's status line now goes through tabmancer ({settings_file()}): it keeps the context size and "
                  f"the quota agy tells it, then runs {'yours as before' if had else 'nothing (you had none)'}. "
                  "tabmancer agy-statusline remove puts it back.")


def remove() -> tuple[bool, str]:
    """Put agy's status line back as it was, and drop what was kept."""
    return _one_at_a_time(_remove)


def _remove() -> tuple[bool, str]:
    from .config import read_json

    try:
        settings = _read_settings()
    except SettingsError as problem:
        return False, f"not changed: {problem}"
    line = settings.get("statusLine")
    if not isinstance(line, dict) or not is_ours(line.get("command")):
        return True, "agy's status line is not wrapped: nothing changed."
    saved = read_json(SIDECAR, 1)
    inner = str(saved.get("inner") or "") if isinstance(saved, dict) else ""
    if inner:
        line["command"] = inner
    else:
        del settings["statusLine"]
    _write_settings(settings)
    base = _config_dir()
    try:
        (base / SIDECAR).unlink(missing_ok=True)
        for old in (base / DIR).glob("*.json"):
            old.unlink(missing_ok=True)
    except OSError:
        pass
    return True, "agy's status line is as it was."


def _control(action: str) -> int:
    if action == "status":
        state = status()
        print({"installed": "installed: agy's status line goes through tabmancer",
               "missing": "not installed: tabmancer agy-statusline install",
               "unreadable": f"agy's settings cannot be read ({settings_file()})"}[state])
        seen = latest()
        if seen:
            print("last seen:", ", ".join(describe(seen)) or "nothing tabmancer shows")
        return 0
    done, said = install() if action == "install" else remove()
    print(said, file=sys.stdout if done else sys.stderr)
    return 0 if done else 1


# --- what the dashboard reads ---------------------------------------------------------------------------------

_seen: dict[str, tuple[tuple[int, int], dict | None]] = {}  # file -> ((mtime_ns, size), what it held)


def read(conversation: str) -> dict | None:
    """What was last kept for this conversation: {'saved_at': time, **keep()'s fields}; None when nothing was.
    A file read again only when it changed."""
    if not conversation or not re.fullmatch(r"[0-9A-Za-z_][0-9A-Za-z_-]{0,63}", conversation):
        return None
    path = _config_dir() / DIR / f"{conversation}.json"
    try:
        stat = path.stat()
    except OSError:
        return None
    stamp = (stat.st_mtime_ns, stat.st_size)
    hit = _seen.get(str(path))
    if hit is not None and hit[0] == stamp:
        return hit[1]
    entry = None
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(saved, dict):
            fields = keep(saved.get("fields"))  # kept through the same filter on the way out
            when = _number(saved.get("saved_at"))
            if fields and when is not None:
                entry = {"saved_at": when, **fields}
    except (OSError, ValueError):
        entry = None
    _seen[str(path)] = (stamp, entry)
    return entry


def latest() -> dict | None:
    """The most recently kept entry of any conversation (agy-statusline status), None when there is none."""
    try:
        files = sorted((p for p in (_config_dir() / DIR).glob("*.json") if p.is_file()), key=lambda p: p.stat().st_mtime)
    except OSError:
        return None
    return read(files[-1].stem) if files else None


def context_size(conversation: str) -> int:
    """The window of the model this conversation runs on, in tokens, as agy told its status line; 0 when
    it did not."""
    entry = read(conversation) or {}
    return int((entry.get("context_window") or {}).get("context_window_size") or 0)


def describe(entry: dict) -> list[str]:
    """What an entry holds, in words, only for the fields that are there."""
    words: list[str] = []
    model = entry.get("model") or {}
    named = model.get("display_name") or model.get("id")
    if named:
        words.append(f"{named} ({model['effort']})" if model.get("effort") else str(named))
    window = entry.get("context_window") or {}
    if "used_percentage" in window:
        size = window.get("context_window_size")
        words.append(f"context {window['used_percentage']:g}%" + (f" of {size:,} tokens" if size else ""))
    elif window.get("context_window_size"):
        words.append(f"context window {window['context_window_size']:,} tokens")
    for name, bucket in (entry.get("quota") or {}).items():
        part = name
        if "remaining_fraction" in bucket:
            part += f" {bucket['remaining_fraction'] * 100:.0f}% left"
        if bucket.get("disabled"):
            part += " (off)"
        words.append(part)
    if entry.get("plan_tier"):
        words.append(f"plan {entry['plan_tier']}")
    if "task_count" in entry:
        words.append(f"{entry['task_count']} background task{'' if entry['task_count'] == 1 else 's'}")
    return words


if __name__ == "__main__":
    raise SystemExit(main())
