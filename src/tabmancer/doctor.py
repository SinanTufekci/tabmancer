"""`tabmancer doctor`: check everything tabmancer leans on, and say what is off.

The transcript format is internal to Claude Code, so the most useful check is
whether recent transcripts still read the way tabmancer expects.
"""

from __future__ import annotations

import ntpath
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timedelta

from . import (
    __version__,
    accounts,
    claudeupdate,
    clis,
    extras,
    installs,
    sixel,
    summarize,
    tokens,
    updates,
    workspaces,
)
from .bitart import way_of
from .config import config_dir, read_json
from .launch import clean_env, terminal_kind
from .sessions import (
    CACHE_FILE,
    UNREADABLE,
    Exit,
    Status,
    _agents_json,
    _registry_sessions,
    claude_dir,
    other_sessions,
    read_session,
)
from .shutdowns import recent_shutdowns

SAMPLE = 30
MARKS = {"ok": "✓", "warn": "!", "fail": "✗"}
Result = tuple[str, str]  # (level, message); level is ok, warn or fail
SHUTDOWN_RECORDS = {"win32": "the System event log", "darwin": "`last shutdown`",
                    "linux": "the systemd journal or wtmp (`last -x`)"}
# The Claude Code tabmancer was last checked with: see CONTRIBUTING.md, "Releasing".
TESTED_WITH = "2.1.358"
# What tabmancer runs claude with, by subcommand ("" for claude itself), and what each is for.
USES = {
    "": {
        "--resume": "reopening sessions", "--fork-session": "fork", "--continue": "workspaces",
        "--bg": "background sessions", "--print": "summaries, handovers, reports, renames, plan limits",
        "--model": "summaries, handovers, teams, new sessions", "--effort": "teams, new sessions",
        "--session-id": "new sessions with a model or effort", "--tools": "summaries and plan limits",
        "--no-session-persistence": "summaries and plan limits", "--name": "teams",
        "--autocompact": "the context cap of new sessions and teams",
        "--strict-mcp-config": "summaries, the router and suggestions (no MCP servers started)",
        "--append-system-prompt": "teams, notes in the inbox", "--settings": "teams", "--allowedTools": "a lead that picks its team",
        "agents": "which sessions are open", "attach": "background sessions", "stop": "background sessions",
        "rm": "background sessions",
    },
    "agents": {"--json": "which sessions are open", "--all": "background sessions (B)"},
}


def _claude_version(claude: str) -> str:
    try:
        result = subprocess.run([claude, "--version"], capture_output=True, text=True, timeout=20,
                                check=False, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError):
        return ""
    return result.stdout.strip()


def version_check(version: str) -> Result:
    """Claude Code's version, and a word when it is newer than the one tabmancer was checked with."""
    found = re.search(r"(\d+)\.(\d+)\.(\d+)", version)
    tested = tuple(int(part) for part in TESTED_WITH.split("."))
    if found and tuple(int(part) for part in found.groups())[:2] > tested[:2]:
        return ("warn", (f"Claude Code CLI: {version}, newer than the {TESTED_WITH} tabmancer was last checked "
                         "with. If something looks off, its formats may have changed: please report it."))
    return ("ok", f"Claude Code CLI: {version} (tabmancer was last checked with {TESTED_WITH}).")


def _help(claude: str, command: str) -> str | None:
    try:
        result = subprocess.run([claude, *([command] if command else []), "--help"], capture_output=True,
                                text=True, encoding="utf-8", errors="replace", timeout=30, check=False,
                                env=clean_env(), creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout if result.returncode == 0 and result.stdout.strip() else None


def _listed(name: str, text: str) -> bool:
    """Whether the help lists it as a flag or a subcommand of its own, not only in another's words."""
    if name.startswith("-"):  # "  --bg, --background", "  -n, --name <name>"
        line = rf"^\s+(?:-\w, )?(?:--[\w-]+, )*{re.escape(name)}(?![\w-])"
    else:                     # "  stop|kill <id>", "  agents [options]"
        line = rf"^\s+(?:[\w-]+\|)*{re.escape(name)}(?:\|[\w-]+)*(?:\s|$)"
    return re.search(line, text, re.MULTILINE) is not None


def missing_from_cli(claude: str) -> list[str] | None:
    """What tabmancer runs claude with that its help no longer lists, each with what it is for;
    None when the help could not be read."""
    missing = []
    for command, uses in USES.items():
        text = _help(claude, command)
        if text is None:
            return None
        missing += [f"{' '.join(filter(None, ['claude', command, name]))} ({what})"
                    for name, what in uses.items() if not _listed(name, text)]
    return missing


def checks() -> list[Result]:
    found: list[Result] = [update_check()]
    if several := installs_check():
        found.append(several)
    claude = shutil.which("claude")
    if claude:
        found.append(version_check(_claude_version(claude) or claude))
        found.append(claude_update_check())
        account = accounts.claude()
        found.append(("ok", f"Signed in as {account.email}" + (f" ({account.plan})" if account.plan else "")
                      if account else f"No account in {accounts.claude_file()}: an API key, or not signed in."))
        missing = missing_from_cli(claude)
        if missing:
            found.append(("fail", ("Claude Code no longer lists what tabmancer runs it with: "
                                   f"{'; '.join(missing)}. Please report it with your Claude Code "
                                   f"version (tabmancer {__version__}).")))
        elif missing is not None:
            found.append(("ok", "Every flag and command tabmancer runs claude with is still there."))
    else:
        found.append(("fail", "Claude Code CLI (claude) is not on PATH: sessions cannot be reopened."))

    live = _agents_json() if claude else None
    if live is not None:
        found.append(("ok", "Open sessions come from `claude agents --json`."))
    else:
        live = _registry_sessions()
        found.append(("warn", ("`claude agents --json` did not answer; open sessions come from the "
                               "internal pid files in ~/.claude/sessions instead.")))

    terminal = terminal_kind()
    if terminal == "none":
        found.append(("warn", ("No terminal tabmancer can open tabs in (Windows Terminal, tmux, WezTerm, kitty, "
                               "iTerm2, Terminal.app, GNOME Terminal, Konsole): it prints the commands "
                               "instead.")))
    else:
        found.append(("ok", f"Tabs open in: {terminal}"))

    found += _transcript_checks({entry["sessionId"] for entry in live})

    for name in clis.enabled():
        if name == "claude":
            continue
        where = clis.installed(name)
        listed = len(other_sessions(30, [name]))
        if where:
            found.append(("ok", f"{clis.label(name)}: {where}, {listed} sessions in the last 30 days."))
        else:
            found.append(("warn", (f"{clis.label(name)} is on but not on PATH: its {listed} sessions are "
                                   "listed but cannot be opened.")))

    plugin = agy_plugin_check()
    if plugin is not None:
        found.append(plugin)
    desktop = shortcut_check()
    if desktop is not None:
        found.append(desktop)

    shutdowns = recent_shutdowns()
    if shutdowns:
        found.append(("ok", f"Shutdown records readable (latest {shutdowns[0]:%d %b %H:%M})."))
    else:
        found.append(("warn", (f"No shutdown records in {SHUTDOWN_RECORDS.get(sys.platform, SHUTDOWN_RECORDS['linux'])}: "
                               "sessions that ended together are ticked as open at the last shutdown "
                               "instead.")))

    found.append(bit_check())

    cache = read_json(CACHE_FILE)
    cached = len(cache.get("entries", {})) if isinstance(cache, dict) else 0
    found.append(("ok", (f"Own files in {config_dir()}: {len(workspaces.load())} workspaces, "
                         f"{len(summarize.load_cache())} summaries, {cached} cached sessions.")))
    return found


def agy_plugin_check() -> Result | None:
    """Whether agy members of tabmancer teams have the plugin (the bus as tools, messages handed
    over at work and when a turn ends): its version, whether agy has it turned on, and offered, never installed
    from here, since it changes agy's plugins. None when agy is not installed, or when the plugin is
    missing and no team has an agy member to want it."""
    from . import __version__, agyplugin

    if agyplugin._agy() is None:
        return None
    state = agyplugin.status()
    if state == "missing":
        if not _an_agy_member():
            return None
        return "ok", ("agy team members can get the team bus as tools, and messages handed over when a turn "
                      "ends: tabmancer agy-plugin install (it adds a plugin to agy; tabmancer agy-plugin remove "
                      "takes it away).")
    version = agyplugin.installed_version() or "unknown"
    if agyplugin.enabled() is False:
        return "warn", (f"The tabmancer agy plugin ({version}) is installed but turned off in agy, so agy members "
                        f"go without the team_* tools: agy plugin enable {agyplugin.NAME}")
    if state == "outdated":
        return "warn", (f"The tabmancer agy plugin is older than this tabmancer ({version}, now {__version__}): "
                        "tabmancer agy-plugin install brings it up to date.")
    asked = agyplugin.asked_tools()
    if asked:
        return "warn", (f"The tabmancer agy plugin {version} is installed, but agy will ask for {', '.join(asked)} "
                        f"(not in permissions.allow of {agyplugin.settings_file()}), and a member waits at "
                        "each prompt: tabmancer agy-plugin install adds them.")
    return "ok", f"The tabmancer agy plugin {version} is installed (agy team members get the team_* tools)."


def _an_agy_member() -> bool:
    """Whether a saved team has an agy member."""
    try:
        from . import teams

        return any(m.cli == "agy" for team in teams.load().values() for m in team.members)
    except Exception:  # noqa: BLE001  (a teams file doctor cannot read is said by its own check)
        return False


def shortcut_check() -> Result | None:
    """Whether the desktop shortcut starts the dashboard as it is now: the window (shortcuts.window_argv),
    or without Qt the terminal dashboard (--terminal, the terminal extra) in its own named Windows Terminal
    window; a --terminal one where Textual is gone (a 0.1.x install upgraded) says how to add it. One
    written before the window took over starts bare `tabmancer` in a terminal tab, which now opens the
    window from a console it closes with (or, without Qt, says how to get it and is gone); one older
    still also sends what opens by itself to the window used last. Only read: tabmancer shortcut writes
    it again. None off Windows, with no desktop shortcut, or with one that is neither."""
    if sys.platform != "win32":
        return None
    from . import desktop, shortcuts

    try:
        folder = shortcuts.special_folder("Desktop")
    except OSError:
        return None
    found = shortcuts.read_shortcut(folder / f"{shortcuts.PICKER_TITLE}.lnk")
    if found is None:
        return None
    target, args = ntpath.basename(found[0]).lower(), found[1].split()  # a Windows path, read as one
    again = "tabmancer shortcut writes it again."
    if target in (f"{shortcuts.PROG}-desktop.exe", "pythonw.exe", "python.exe") and (
            target.endswith("-desktop.exe") or args[-1:] == ["desktop"]):
        if desktop.available():
            return "ok", "The desktop shortcut opens the dashboard's window."
        return "warn", ("The desktop shortcut opens the dashboard's window, which needs Qt: "
                        f"{extras.install(extras.DESKTOP)}")
    if target != "wt.exe":
        return None
    if shortcuts.TERMINAL in found[1] and not extras.installed(extras.TERMINAL):  # 0.1.x's, upgraded past 0.2.0
        return "warn", ("The desktop shortcut starts the terminal dashboard, which is the terminal extra since "
                        f"{extras.SINCE}: {extras.install(extras.TERMINAL)}, or for the window {again}")
    if desktop.available() or shortcuts.TERMINAL not in found[1]:
        return "warn", ("The desktop shortcut opens the dashboard in a terminal tab, as before the window took "
                        f"over: {again}")
    if "--tabs-window" in found[1]:
        return "ok", "The desktop shortcut starts the terminal dashboard in a window of its own name."
    return "warn", ("The desktop shortcut predates the dashboard's named window: what opens by itself (a "
                    f"session whose limit lifted) goes to the window used last. {again}")


def update_check() -> Result:
    """tabmancer's own version, and whether a newer one is out (updates: PyPI, once a day)."""
    if not updates.enabled():
        return "ok", f"tabmancer {__version__} (the update check is off: tabmancer updates on)."
    command = updates.how_to_upgrade()
    if command is None:
        return "ok", f"tabmancer {__version__}, run from its source (git pull updates it)."
    found = updates.latest()
    if found and updates.newer(found):
        return "warn", f"tabmancer {__version__}; {found} is out. To upgrade: {command}"
    return "ok", f"tabmancer {__version__}" + (", the latest." if found else " (PyPI did not answer).")


def installs_check() -> Result | None:
    """Two tabmancers on this computer, or more: which one the command `tabmancer` starts, and how to take the others
    away. None for one."""
    here = installs.found()
    if len(here) < 2:
        return None
    first = next(iter(installs.on_path()), None)
    lines = []
    for one in here:
        starts = first is not None and any(installs.same(first, own) for own in one.commands)
        lines.append(f"\n    {installs.CAME[one.how]}{', from its source' if one.source else ''} ({one.env})"
                     f"{', the one `tabmancer` starts' if starts else ''}. To take it away: {one.take_away()}")
    movable = any(one.how in ("uv", "pipx") and not one.source for one in here)
    ways = ("\n    To keep the setup's: start tabmancer-setup.exe again and let it take the other's place. It also sets right "
            "what points to the old one: shortcuts, hooks.") if movable and any(one.how == "setup" for one in here) else ""
    return "warn", f"{len(here)} tabmancers are on this computer, with the same settings and teams.{''.join(lines)}{ways}"


def claude_update_check() -> Result:
    """Whether tabmancer runs claude update before sessions open (claudeupdate.py), and its last run."""
    done = claudeupdate.last()
    when = f" Last run {done['at'].replace('T', ' ')}: {done.get('after', '?')}." if done.get("at") else ""
    if claudeupdate.enabled():
        return "ok", f"claude update runs once a day before sessions open.{when}"
    return "ok", f"tabmancer does not run claude update (tabmancer claude-updates on).{when}"


def bit_check() -> Result:
    """How Bit is drawn in this terminal: in real pixels (and at what cell size), in block
    characters (and why), or not at all. What to look at first when Bit looks wrong somewhere. Without
    the terminal extra there is no terminal dashboard to draw it in: the terminal is not asked."""
    if not extras.installed(extras.TERMINAL):
        return "ok", "Tabmancer lives in the window here: the terminal dashboard (the terminal extra) is not installed."
    saved = read_json("config.json")
    way = way_of(saved.get("mascot") if isinstance(saved, dict) else None)
    if way == "away":
        return "ok", "Tabmancer is away (b in the dashboard brings it back)."
    if os.environ.get("TABMANCER_SIXEL") == "0":
        return "ok", "Tabmancer is drawn in block characters: TABMANCER_SIXEL=0."
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        return "ok", "Tabmancer: not run in a terminal here, so the terminal could not be asked about Sixel images."
    found = sixel.probe()
    if found is None:
        return "ok", ("Tabmancer is drawn in block characters: this terminal does not say it draws Sixel images, "
                      "or not its cell size.")
    cells = f"{found.cell[0]}x{found.cell[1]} pixel cells" + (", synchronized output" if found.sync else "")
    if way == "blocks":
        return "ok", f"Tabmancer is drawn in block characters, as chosen with b; this terminal draws Sixel ({cells})."
    return "ok", f"Tabmancer is drawn in real pixels (Sixel, {cells})."


def _transcript_checks(open_ids: set[str]) -> list[Result]:
    projects = claude_dir() / "projects"
    if not projects.is_dir():
        return [("fail", f"No transcripts folder at {projects}.")]
    cutoff = (datetime.now() - timedelta(days=30)).timestamp()
    recent = []
    for path in projects.glob("*/*.jsonl"):
        try:
            mtime = path.stat().st_mtime
        except OSError:
            continue
        if mtime >= cutoff:
            recent.append((mtime, path))
    recent.sort(reverse=True)
    UNREADABLE.clear()
    sessions = [s for s in (read_session(p) for _, p in recent[:SAMPLE]) if s is not None]
    found: list[Result] = []
    if UNREADABLE:
        reason, _ = UNREADABLE.most_common(1)[0]
        found.append(("fail", (f"{sum(UNREADABLE.values())} of the {min(len(recent), SAMPLE)} newest transcripts "
                               f"could not be read ({reason}), so the list leaves them out: Claude Code's "
                               "transcript format may have changed. Please report it with your Claude Code "
                               f"version (tabmancer {__version__}).")))
    if not sessions:
        return [*found, ("warn", f"No readable sessions in the last 30 days under {projects}.")]

    found.append(("ok", f"Read {len(sessions)} of the {min(len(recent), SAMPLE)} newest transcripts."))
    unknown = sum(s.status is Status.UNKNOWN for s in sessions)
    no_reply = sum(not s.last_reply for s in sessions)
    if unknown > len(sessions) * 0.3 or no_reply > len(sessions) * 0.5:
        found.append(("fail", (f"{unknown} sessions with an unreadable ending and {no_reply} where no "
                               "reply from Claude could be found: Claude Code's transcript format may "
                               "have changed. Please report it with your Claude Code version "
                               f"(tabmancer {__version__}).")))
    else:
        found.append(("ok", f"Endings readable: {len(sessions) - unknown} of {len(sessions)}."))

    counted = tokens.collect(30).per_session(whole_life=True)
    replied = [s for s in sessions if s.last_reply]
    uncounted = sum(not counted.get(s.session_id, tokens.Tokens()).total for s in replied)
    if replied and uncounted > len(replied) * 0.5:
        found.append(("warn", (f"No token counts in {uncounted} of {len(replied)} sessions with replies: "
                               "Claude Code may have changed how it records usage, so the token "
                               "figures are too low.")))
    else:
        found.append(("ok", f"Token counts readable: {len(replied) - uncounted} of {len(replied)}."))

    # Open sessions have no exit record yet; they would all look killed.
    ended = [s for s in sessions if s.session_id not in open_ids]
    killed = sum(s.exit is Exit.KILLED for s in ended)
    if len(ended) >= 5 and killed > len(ended) * 0.6:
        found.append(("warn", (f"{killed} of {len(ended)} sessions look killed. If you closed them "
                               "normally, Claude Code may have stopped writing its exit record and the "
                               "Process column is unreliable.")))
    return found


def run() -> int:
    results = checks()
    for level, message in results:
        print(f"{MARKS[level]} {message}")
    return 1 if any(level == "fail" for level, _ in results) else 0
