"""What the dashboard says about workspaces (named sets of project folders that open together:
workspaces.py), with no UI behind it: w's name prompt, o's list and its keys, and the notes as one is
saved, deleted or opened. Parts are (words, style) as in teamwords. The terminal dashboard (app) puts
them into rich Text, the desktop window into its own; both say the same. Kept apart from workspaces.py,
which `tabmancer open` loads without the dashboard's notes (actions)."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from .actions import Note
from .bgjobs import ago
from .palette import MUTED, TEXT
from .teamwords import Part
from .workspaces import NEW, Workspace

TITLE = "Workspaces"  # o's list
PLACEHOLDER = "e.g. PCB work"  # w's name
NAME_KEYS = [("Enter", "save"), ("Esc", "cancel")]
LIST_KEYS = [("Enter", "open"), ("d", "delete"), ("Esc", "close")]


def tick_first_note() -> Note:
    """w with nothing ticked."""
    return Note("Tick the sessions for the workspace first (Space).", severity="warning")


def none_yet_note() -> Note:
    """o with no workspace saved."""
    return Note("No workspaces yet. Tick sessions and press w to save one.", severity="warning")


def name_heading(count: int) -> str:
    """w's question, for count sessions ticked."""
    what = "this session's folder" if count == 1 else f"these {count} sessions' folders"
    return f"Name for a workspace with {what}"


def option_parts(workspace: Workspace) -> list[Part]:
    """A workspace in o's list: its name, then its folders."""
    return [(workspace.name, f"bold {TEXT}"), ("   ", ""), (workspace.summary, MUTED)]


def opens_words(workspace: Workspace) -> str:
    """What opening it does, as the window's foot says it: 'Opens 3 tabs: 2 go on where they were, 1 starts new.'"""
    many = len(workspace.entries)
    new = sum(entry.mode == NEW for entry in workspace.entries)
    kept = many - new
    if many == 1:
        return f"Opens 1 tab, {'a new session' if new else 'going on where it was'}."
    how = [f"{kept} go{'es' * (kept == 1)} on where {'it was' if kept == 1 else 'they were'}" if kept else "",
           f"{new} start{'s' * (new == 1)} new" if new else ""]
    return f"Opens {many} tabs: {', '.join(part for part in how if part)}." if kept and new else (
        f"Opens {many} tabs, {'each going on where it was' if kept else 'each a new session'}.")


def opened_words(workspace: Workspace) -> str:
    """When its tabs were last opened: '3d ago'; '' for one not opened since that is noted."""
    try:
        return ago(datetime.fromisoformat(workspace.opened))
    except (ValueError, TypeError):
        return ""


def folders_words(workspace: Workspace) -> str:
    """Its folders by name, a fresh one marked: 'web-app, docs-site (new)'."""
    return ", ".join((Path(entry.cwd).name or entry.cwd) + " (new)" * (entry.mode == NEW) for entry in workspace.entries)


def saved_note(workspace: Workspace) -> Note:
    return Note(f"Saved workspace '{workspace.name}': {workspace.summary}")


def delete_again_words() -> str:
    """The first d in the window's list, whose button asks whether really: what a second one leaves."""
    return "d again deletes it; its folders and sessions stay."


def deleted_note(name: str) -> Note:
    return Note(f"Deleted workspace '{name}'.")


def not_kept_note(name: str, deleting: bool = False) -> Note:
    """workspaces.keep or drop refused: the file left as it is."""
    return Note(f"Workspace '{name}' not {'deleted' if deleting else 'saved'}: workspaces.json could not be "
                "read or written, or another tabmancer was changing it, so it was left as it is.",
                severity="error", seconds=12)


def nothing_note(notes: list[str]) -> Note:
    """o found nothing to open: why, folder by folder (workspaces.resolve's notes)."""
    return Note("\n".join(notes) or "Nothing to open.", severity="warning")
