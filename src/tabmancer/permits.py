"""Which of a session's permission requests may be allowed or refused from tabmancer, and how one is written out so that
nothing of it stays unseen.

left() is asked by the hook that holds a request (asking.py): it names why one is left to its tab, and that one is never
offered. What it knows of protected files and of commands that delete is a brake for the hasty, not a wall: a command
can say the same thing in a hundred ways, and reading it is what protects. written() is for the window: the whole
request, with everything that does not show by itself (hidden characters, letters that look like others, long gaps,
tabs) as a mark.

The hook runs from a copy of this file beside its own, where there is no tabmancer: nothing of it is imported here."""

from __future__ import annotations

import difflib
import json
import os
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .asking import Permit

SHELLS = ("Bash", "PowerShell")
KEYS = {  # what each tool's input may hold: written() has a place for all of it
    **{shell: {"command", "description", "timeout", "run_in_background"} for shell in SHELLS},
    "Edit": {"file_path", "old_string", "new_string", "replace_all"},
    "Write": {"file_path", "content", "description"},
    "NotebookEdit": {"notebook_path", "new_source", "cell_id", "cell_type", "edit_mode"},
}
NEEDS = {**dict.fromkeys(SHELLS, ("command",)), "Edit": ("file_path", "old_string", "new_string"),
         "Write": ("file_path", "content"), "NotebookEdit": ("notebook_path", "new_source")}
TOOLS = tuple(KEYS)
MODES = ("default", "manual", "acceptEdits")  # the others decide by themselves, or let nothing through
MOST = 20_000  # characters of one request
GAP = 4  # spaces side by side inside a line: a mark from here on
INDENT = 16  # what a line may be set in before that is a mark too


# --- what is left to the tab -------------------------------------------------------------------------------

# Claude Code's own protected paths (docs/en/permission-modes, 2026-12-26)
PROTECTED = (
    ".git", ".config/git", ".vscode", ".idea", ".husky", ".cargo", ".devcontainer", ".yarn", ".mvn", ".claude",
    ".gitconfig", ".gitmodules", ".bashrc", ".bash_profile", ".bash_login", ".bash_aliases", ".bash_logout", ".zshrc",
    ".zprofile", ".zshenv", ".zlogin", ".zlogout", ".profile", ".envrc", ".npmrc", ".yarnrc", ".yarnrc.yml", ".pnp.cjs",
    ".pnp.loader.mjs", ".pnpmfile.cjs", "bunfig.toml", ".bunfig.toml", ".bazelrc", ".bazelversion", ".bazeliskrc",
    ".pre-commit-config.yaml", "lefthook.yml", "lefthook.yaml", ".lefthook.yml", ".lefthook.yaml",
    "gradle-wrapper.properties", "maven-wrapper.properties", ".devcontainer.json", ".ripgreprc", "pyrightconfig.json",
    ".mcp.json", ".claude.json", "remote-settings.json",
    ".ssh", "microsoft.powershell_profile.ps1", "profile.ps1", ".codex", ".gemini",  # and these
    "start menu/programs/startup")
_PROTECTED = re.compile(  # .claude-…: a plugin's own folder, and what a second account's is mostly called
    rf"(?<![\w.-])(?:{'|'.join(map(re.escape, PROTECTED))}|\.claude-[\w-]+)(?![\w-])")
_WORKTREE = re.compile(r"/\.claude/worktrees/[^/\s\"']+")  # a session's own copy of the project: not protected
_OWN = re.compile(r"(?:appdata\W*|roaming/|\.config/)tabmancer\b|tabmancer/(?:asking|hooks|config\.json)")

_ENDS = re.compile(r"""  # one look over the whole command: what comes down a pipe is run
      \|&?\s*(?:\w+=\S*\s+)*(?:(?:[^\s|;&]*/)?(?:env|sudo|nohup|exec|command|time)\s+(?:(?:-\S+|\w+=\S*)\s+)*)*
      (?:(?:[^\s|;&]*/)?(?:ba|z|da|k)?sh\b | (?:iex|invoke-expression|pwsh|powershell)\b
         | (?:[^\s|;&]*/)?(?:python|node|perl|ruby)[\d.]*\s*(?:-(?=\s)|-?\s*(?:$|[;|&\n])))
    """, re.VERBOSE)
_ALONE = re.compile(r"""  # in one part of it
      \b(?:rmdir|rd|del|erase|shred|sdelete|truncate|mkfs|diskpart|vssadmin|bcdedit)\b | \bformat\s+[a-z]:
    | \b(?:remove-item|ri|clear-content|remove-itemproperty|clear-disk|format-volume|clear-recyclebin)\b
    | \b(?:shutdown|reboot|halt|poweroff|stop-computer|restart-computer|taskkill|pkill|killall|stop-process)\b
    | (?:rmtree|\bos\.remove(?:dirs)?|\.(?:rm|unlink|rmdir)|\b(?:rm|unlink|rmdir)sync|\.delete|::delete)\s*\( | \b(?:rimraf|trash(?:-\w+)?)\s
    | \b(?:set-executionpolicy|setx|netsh|register-scheduledtask)\b | \$profile\b | \bcrontab\s+(?!-l\b|\s|$)
    | \bsc(?:\.exe)?\s+(?:delete|stop)\b | \bnet\s+stop\b | \bflush(?:all|db)\b
    | \s--remove-files\b | \s-verb\s+runas\b | \s--(?:allow-)?dangerously-[\w-]+ | \bbypasspermissions\b
    | \bkill\s+- | \b(?:icacls|takeown|cacls)\b | \b(?:sudo|doas|runas|su)\s | \breg(?:\.exe)?\s+(?:delete|add|import)\b
    | \b(?:iex|invoke-expression)\b | \beval\s | \bdelete\s+from\b
    | \b(?:drop|truncate)\s+(?:table|database|schema)\b | \b(?:dropdb|dropuser)\b
    | (?<![\w.-])(?:rm|unlink)(?=[\s"')]|$) | \bscriptblock\]::create\b | \bstop-service\b
    | \b(?:npm|pnpm|yarn|cargo|uv|poetry|flit|hatch)\s+(?:un)?publish\b | \btwine\s+upload\b | \bgem\s+push\b
    """, re.VERBOSE)
_DROPS = (r"\b(?:clean|restore|filter-(?:branch|repo)|stash\s+(?:drop|clear)|reflog\s+(?:expire|delete)|worktree\s+remove)\b"
          r"|--prune")
_TOGETHER = [tuple(map(re.compile, both)) for both in (  # all of a row in one part of it
    (r"(?:^|[\s/(\"'])(?:(?:ba|z|da|k)?sh|source|\.|python[\d.]*|node|perl|ruby)\s",  # a script from the net, run at once
     r"(?:[<$]\(|`)\s*(?:curl|wget)\b"),
    (r"\brsync\b", r"\s--(?:del\b|delete|remove-source-files)"),
    (r"\brobocopy\b", r"\s/(?:mir|purge|move?)\b"),
    (r"\b(?:mv|move)\b", r"(?<![>\s])\s+/dev/null\b"),
    (r"\bgit\b", r"\bconfig\b", r"\s--(?:global|system)\b"),
    (r"\bgh\b", r"\b(?:release\s+(?:create|upload|edit)|pr\s+merge|repo\s+(?:edit|rename|archive))\b"),
    (r"\b(?:vercel|netlify|firebase|wrangler|flyctl|fly|surge)\b", r"\bdeploy\b|\s--prod\b"),
    (r"\bdd\b", r"\bof="),
    (r"\b(?:curl|irm|iwr|invoke-(?:restmethod|webrequest))\b", r"\s(?:-x|--request|-method)[\s=]*[\"']?delete\b"),
    (r"\b(?:pwsh|powershell)\b", r"\s-e(?:c|n\w*)?\s"),
    (r"\bwsl\b", r"\s--unregister\b"),
    (r"\bschtasks\b", r"\s/(?:create|change|delete)\b"),
    (r"\bfind\b", r"\s-(?:delete|exec|execdir)\b"),
    (r"\b(?:chmod|chown|chgrp)\b", r"\s-{1,2}\w*r"),
    (r"\bgit\b", r"\bpush\b", r"\s-\w*[fd]\b|\s--(?:force|delete|mirror|prune)|\s[+:]"),
    (r"\bgit\b", r"\breset\b", r"--(?:hard|merge)"),
    (r"\bgit\b", r"\b(?:checkout|switch)\b", r"\s(?:--|\.|-f|--force|--discard-changes)(?:\s|$)"),
    (r"\bgit\b", r"\b(?:branch|tag|update-ref)\b", r"\s(?:-\w*d|--delete)\b"),
    (r"\bgit\b", _DROPS),
    (r"\b(?:docker|podman)\b", r"\s(?:prune|rm|rmi|push)\b|\bdown\b"),
    (r"\b(?:kubectl|gh|helm|gcloud|az)\b", r"\b(?:delete|uninstall)\b"),
    (r"\baws\b", r"\s(?:rb|delete-|terminate-)|\s--delete\b"),
    (r"\bkubectl\b", r"\bapply\b"),
    (r"\b(?:terraform|tofu|pulumi)\b", r"\b(?:destroy|apply|up)\b"))]


def _ways(command: str) -> set[str]:
    """A command as it stands, and as a shell takes it: PowerShell and cmd read r`m and r^m as rm, Bash r\\m, r""m and
    rm${IFS}-r."""
    said = command.lower().replace("\\\n", "").replace("`\n", " ")  # Bash joins what stands round its line's end
    bare = re.sub(r"[\"'`^]", "", re.sub(r"\$(?:\{ifs\}|ifs\b)", " ", said))
    return {said, re.sub(r"[`^]", "", said), bare, re.sub(r"\\(?=\S)", "", bare)}


def _destructive(ways: set[str]) -> bool:
    for way in ways:
        if _ENDS.search(way):
            return True
        for part in re.split(r"[;|&\n]+", way):
            if _ALONE.search(part) or any(all(word.search(part) for word in words) for words in _TOGETHER):
                return True
    return False


def left(event: dict, own: Path) -> str:
    """Why this request (a PermissionRequest hook's event) is answered in its tab only; "" when it may be offered.
    own: tabmancer's folder."""
    tool, given = event.get("tool_name"), event.get("tool_input")
    if event.get("agent_id"):
        return "One of its helpers asks."
    if event.get("permission_mode") not in MODES:
        return "Its permission mode decides by itself."
    if tool not in KEYS or not isinstance(given, dict):
        return "Only commands and changes to files can be allowed from here."
    if set(given) - KEYS[tool] or not all(isinstance(given.get(key), str) for key in NEEDS[tool]) or not _plain(given):
        return "It asks for something tabmancer does not know."
    if sum(len(value) for value in given.values() if isinstance(value, str)) > MOST:
        return "It is too long to read here."
    if tool in SHELLS:
        said = given["command"]
        if not said.strip():
            return "It asks for something tabmancer does not know."
        ways = _ways(said)
        if _destructive(ways):
            return "The command may delete, publish or set something for good."
        return next(filter(None, (_guarded(way, own) for way in sorted(ways))), "") or _guarded(str(event.get("cwd") or ""), own)
    path = file_of(tool, given)
    if not path.strip() or path.startswith(("\\\\", "//")):  # looking at one on the network may sign in there
        return "The file is not on this computer."
    try:
        full = os.path.join(str(event.get("cwd") or ""), os.path.expanduser(path))
        real = os.path.realpath(full)
        return _guarded(os.path.normpath(full), own) or _guarded(real, own) \
            or ("It changes a plugin of Claude Code." if _of_a_plugin(real) else "")
    except (OSError, ValueError):
        return "It asks for something tabmancer does not know."


def _plain(given: dict) -> bool:
    kinds = {"timeout": (int, float), "run_in_background": bool, "replace_all": bool}
    return all(value is None or isinstance(value, kinds.get(key, str)) for key, value in given.items())


def _guarded(said: str, own: Path) -> str:
    flat = _flat(said)
    if _OWN.search(flat) or _names(flat, str(own)):
        return "It touches tabmancer's own folder."
    flat = _WORKTREE.sub("", flat)
    return "It touches a protected file or folder." if _PROTECTED.search(flat) \
        or any(_names(flat, folder) for folder in _accounts(own)) else ""


def _names(flat: str, folder: str) -> bool:
    """Whether a flat text has this folder in it, in one of the ways a shell takes it."""
    here, home = _flat(folder).rstrip("/"), _flat(os.path.expanduser("~")).rstrip("/")
    ways = [here]
    if here[1:2] == ":":
        ways.append(f"/{here[0]}{here[2:]}")  # Git Bash's
    if here.startswith(home + "/"):
        ways += (start + here[len(home):] for start in ("~", "$home", "${home}", "$env:userprofile", "%userprofile%"))
    return any(re.search(rf"{re.escape(way)}(?![\w-])", flat) for way in ways if way)


def _accounts(own: Path) -> list[str]:
    """The folders of your other Claude accounts, whatever they are called: each is a .claude of its own."""
    out = [os.environ.get("CLAUDE_CONFIG_DIR") or ""]
    try:
        named = json.loads((own / "config.json").read_text(encoding="utf-8")).get("claude_accounts")
        out += (os.path.expanduser(os.path.expandvars(str(one.get("dir") or ""))) for one in named)
    except (OSError, ValueError, TypeError, AttributeError):
        pass  # none, or none that reads
    return [folder for folder in out if folder.strip()]


def _of_a_plugin(full: str) -> bool:
    """Whether a file lies in a Claude Code plugin's folder: what a session runs may be changed there."""
    return any(os.path.isdir(os.path.join(folder, ".claude-plugin")) for folder in map(str, Path(full).parents))


def _flat(said: str) -> str:
    """One way of writing a path: small letters, slashes, none of Windows' ways to write the same name twice."""
    flat = re.sub(r"[\\/]+", "/", said.lower())
    return re.sub(r"::?\$(?:data|index_allocation)|(?<=\w)[. ]+(?=/)", "", flat).replace("/./", "/")


def file_of(tool: str, given: dict) -> str:
    """The file a request is about; "" for a command."""
    return "" if tool in SHELLS else str(given.get("notebook_path" if tool == "NotebookEdit" else "file_path") or "")


# --- how it is written out ---------------------------------------------------------------------------------

Runs = tuple[tuple[str, bool], ...]  # (text, mark): mark, the text stands for something that does not show by itself


@dataclass(frozen=True)
class Line:
    side: str  # "" a command's; of a file: "-" gone, "+" new, " " as it was
    runs: Runs
    ends: str = ""  # whose text has a line end behind it: "-" only the old, "+" only the new, " " all that have the line


@dataclass(frozen=True)
class Written:
    """All of one request."""

    verb: str  # "run a command", "change a file"...
    where: Runs  # the file, or the folder the command runs in
    note: Runs  # Claude's own words for it, () without any: beside the request, never in its place
    also: tuple[str, ...]  # what else it does, a short sentence each
    lines: tuple[Line, ...]
    whole: bool  # one line with nothing hidden and nothing more to say: fit for a row, if the row shows all of it

    @property
    def row(self) -> Runs:
        """What a row shows of it: the command, its line ends as marks, or the file. All of the request only if whole."""
        if self.lines and self.lines[0].side:
            return self.where
        return tuple(run for n, line in enumerate(self.lines) for run in ((("↵", True),) * bool(n) + line.runs))


def written(permit: Permit) -> Written:
    tool, given, cwd = permit.tool, permit.input, permit.cwd
    note, also = runs(str(given.get("description") or "").strip()), []
    if tool in SHELLS:
        lines = _lines("", str(given.get("command") or ""))
        if given.get("run_in_background"):
            also.append("It runs on in the background.")
        whole = len(lines) == 1 and not also and not any(mark for _, mark in (*lines[0].runs, *note))
        return Written("run a command" if tool == "Bash" else "run a PowerShell command", runs(cwd), note, tuple(also),
                       lines, whole)
    where = file_of(tool, given)
    if tool == "Edit":
        verb = "change a file"
        lines = _changes(str(given.get("old_string") or ""), str(given.get("new_string") or ""))
        if given.get("replace_all"):
            also.append("Every place in the file that reads so is changed.")
    else:
        mode = str(given.get("edit_mode") or "replace")
        verb = "write a file" if tool == "Write" else "change a notebook"
        text = str(given.get("content" if tool == "Write" else "new_source") or "")
        lines = _lines("+", text)
        full = os.path.join(cwd, where)
        if tool == "Write" and not full.startswith(("\\\\", "//")) and os.path.exists(full):
            also.append("The file is there already: all of it is replaced.")
        if tool == "NotebookEdit":
            cell = f" {_bare(given['cell_id'])}" if given.get("cell_id") else ""
            also.append({"insert": f"A new cell{f', after{cell}' if cell else ', the first one'}.",
                         "delete": f"The cell{cell} is deleted.",
                         "replace": f"All of the cell{cell} is replaced."}.get(mode, f"The cell{cell}: {_bare(mode)}."))
            if given.get("cell_type"):
                also.append(f"The cell's kind: {_bare(given['cell_type'])}.")
    return Written(verb, runs(where), note, tuple(also), lines, False)


def _bare(said: object) -> str:
    """A word of the request inside a sentence of ours, its marks as text."""
    return "".join(text for text, _ in runs(str(said)))


def _lines(side: str, text: str) -> tuple[Line, ...]:
    """A text by itself: every line but its last has a line end behind it."""
    *ended, last = text.split("\n")
    return (*(Line(side, runs(line), " ") for line in ended), Line(side, runs(last)))


def _changes(old: str, new: str) -> tuple[Line, ...]:
    gone, come = old.split("\n"), new.split("\n")
    olds, news = _lines("-", old), _lines("+", new)
    out: list[Line] = []
    for what, a, b, c, d in difflib.SequenceMatcher(None, gone, come, autojunk=False).get_opcodes():
        if what == "equal":
            for was, now in zip(olds[a:b], news[c:d], strict=True):  # the last line of one may go on in the other
                out.append(Line(" ", was.runs, was.ends if was.ends == now.ends else "-" if was.ends else "+"))
        else:
            out += (*olds[a:b], *news[c:d])
    return tuple(out)


_NAMES = {"\t": "TAB", "\r": "CR", "\n": "LF", "\u00a0": "NBSP"}
_BLANK = "\u115f\u1160\u2800\u3164\uffa0"  # letters and signs without a shape
_LIKE = re.compile(r"SOLIDUS|SLASH|HYPHEN|DASH|MINUS|QUOTATION|APOSTROPHE|PRIME|COLON|COMMA|FULL STOP|VERTICAL|TILDE|ASTERISK"
                   r"|AMPERSAND|GREATER-THAN|LESS-THAN|DOLLAR|NUMBER SIGN|EXCLAMATION|PERCENT")


def runs(line: str) -> Runs:
    """A line's text and marks, in turn. A mark takes the place of what does not show; a letter that looks like another
    stays, its code behind it."""
    out: list[tuple[str, bool]] = []
    text = ""
    for found in re.finditer(r" +|[^ ]", line):
        piece = found.group()
        if piece[0] == " ":
            start, end = found.span()
            long = end == len(line) or len(piece) >= (GAP if start else INDENT + 1)
            shown, mark = ("", f"␣×{len(piece)}") if long else (piece, "")
        elif " " < piece <= "~":
            shown, mark = piece, ""
        else:
            shown, mark = _shown(piece)
        text += shown
        if mark:
            out += [(text, False)] * bool(text) + [(mark, True)]
            text = ""
    return (*out, (text, False)) if text else tuple(out)


def _shown(sign: str) -> tuple[str, str]:
    """(what is drawn, the mark behind it) for one sign outside of ASCII, or a control one."""
    code = f"U+{ord(sign):04X}"
    kind = unicodedata.category(sign)
    if kind[0] in "CZM" or sign in _BLANK:
        return "", _NAMES.get(sign, code)
    name = unicodedata.name(sign, "")
    if kind[0] == "L":
        latin = name.startswith("LATIN") and (sign < "\u0180" or unicodedata.normalize("NFD", sign)[0] < "\x80")
        odd = not latin or unicodedata.normalize("NFKC", sign) != sign
    else:
        odd = kind[0] == "N" or unicodedata.normalize("NFKC", sign) != sign or bool(_LIKE.search(name))
    return sign, code if odd else ""
