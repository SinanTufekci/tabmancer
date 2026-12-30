"""The dashboard in a desktop window: `tabmancer desktop`.

The terminal dashboard in its black, with room: monospace, its accent (one look: no theme here), panels you
can drag, split, float and close (Panels puts them back), menus that name every key of the dashboard, and the
key bar under the window. The top bar says what the terminal dashboard's says, in the same words
(viewmodel): the sessions listed, who each CLI is signed in as, the plan limits and agy's chain,
a live dot and the clock. The Sessions panel opens on the Table (table.py), the terminal dashboard's list
row for row, drawn with Space's faces (its teams unfold in their blocks), with no switch over it (Sinan's call, 2026-11-30: the
window was too busy). The Board (board.py), as cards in lanes by what they want from you, and the Live
view, the open sessions by what each does (l, as in the terminal, and l again goes back), are in the Views
menu and Ctrl+K. The pick is one across them: the row or card picked stays picked when the view changes.

It acts as the terminal dashboard does (Sinan's call, 2026-11-26): it takes the actor lock when it is free,
at its start or once the dashboard that held it closes (tick_actor looks every ten seconds, on a thread of its
own), and then continues sessions at their reset, sends the desktop notes, runs the updates and records the plan
limits (its Engine decides, the terminal's one copy; WindowFront starts what acting runs on a timer). While
another dashboard holds the lock it watches, as a second dashboard does, and Bit's line says who acts. The
dashboard's store (store.DashboardStore) is read on a thread of its own every two seconds. What a key asks for, it
does as the terminal's keys do. Enter opens the ticked sessions, or the picked one, in new tabs, and
brings an open one's tab to the front (a team's card: the Teams panel eases onto it); j goes to the next open
session waiting for you, and m changes how the picked one opens (opening.py, each on a thread of its
own); p opens a closed one with a prompt, in a new tab or in the background, and r renames one (naming.py,
in prompting.py's and rename.py's words); B lists the background sessions, to attach to, stop, remove
and clean up (backgrounds.py, in backgroundwords.py's), , picks which CLIs are listed and the main one
(clisettings.py, in clis.py's), and A (or a click on the accounts in the top bar) lists the Claude accounts you
use, to sign in with another one in Claude Code's own sign-in (signin.py, in accountwords.py's). M opens the picked team's monitor (a member's: its team's) in a window of its own (monitor.py), on
another screen when there is one; open already, here or from the terminal, it comes to the front. Space
and a tick (a click on a row's [ ] too), f pins, x hides (with the keys on the rail, the project; on a
team with members open, x twice closes their tabs, as on /exit), X shows the hidden ones, e and E unfold teams in the Table, Tab moves between the rail and
the sessions, Esc clears what the list is narrowed to. Pins and hides go to marks.json as every
dashboard changes it (marks.change): what another one changed meanwhile stays, and each shows them at
its next read; Bit says what a key did. A key not done here is greyed in its menu, the palette and the key bar,
saying why (done_where). The Teams panel (graphspace) holds every active team in one space: a click on a
team's name or its lead, a team's row in the Table, or Enter on a team's card eases it onto that team (the rest
dim; Esc, a click on the ground or a double click lets go), and the Preview says the team, its members and its
messages. T brings the panel to the front, and T again there, or the New team in its head, makes a new team.
On a team (its card or row, else the team in focus) s starts it, a adds members and g changes its goal; on the
member clicked in the space (its row picked in the Table; a right-click gives its menu) d twice takes it off and
H hands it alone over: the terminal team view's keys (teamkeys, one copy), g, d and H in a Team menu of their
own. Ctrl+K finds any command by a few of its
words (commandbar): every key as the menus name it, and a team, a project or a session by name.

The board narrows as the terminal dashboard's list does (viewmodel.visible): to a project (a click
on the rail, rail.py), to what a card counts (1 2 3, or a click on a lane's heading) and to words (/,
the box over the board: a project, a title, or anything said in a session, as search.py indexes the
conversations, on a thread of its own). The top bar says what it is narrowed to. The rail also holds
each team as a small picture (a click picks its card, the Teams panel eases onto it) and the week's tokens.

The Preview panel is the drawer (drawer.py): the picked card as the terminal dashboard's preview says
it, with a button for each key its footer offers there (greyed, saying why, while this window does
not do that key). A right-click on a card or a row picks it and offers the same as a menu, its keys
beside them; the menu key (or Shift+F10) offers it for the one picked.
"""

from __future__ import annotations

import contextlib
import math
import sys
import threading
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from datetime import date, datetime
from functools import partial
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, QPoint, QPointF, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QActionGroup, QCursor, QKeySequence, QResizeEvent
from PySide6.QtNetwork import QLocalServer
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QDockWidget,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMenuBar,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QTextEdit,
    QToolButton,
    QVBoxLayout,
    QWidget,
)
from shiboken6 import isValid

from .. import (
    __version__,
    accounts,
    accountwords,
    actions,
    actor,
    alerts,
    asking,
    awaysum,
    backgroundwords,
    clis,
    commands,
    diskclean,
    engine,
    errorlog,
    facemarks,
    handoverwords,
    inbox,
    limitwords,
    marks,
    newforms,
    permits,
    prompting,
    rename,
    rowwords,
    search,
    sessionwords,
    shortcuts,
    teambus,
    teamkeys,
    teams,
    teamtints,
    toast,
    typein,
    updates,
    updating,
    wake,
    wakehook,
    workspaces,
    workspacewords,
    wrapdays,
    wrapped,
    wrapstory,
    wraptell,
)
from .. import viewmodel as VM
from ..bgjobs import Job
from ..config import NOT_SAVED, UI_TRIES, Busy
from ..demo import HELLO as DEMO_HELLO
from ..keys import KEYS, MONITOR_KEYS
from ..launch import Mode
from ..sessions import Exit, Session, Status, folder_key, unreadable_words
from ..store import DAYS, DashboardStore, DashSnapshot, Read
from ..teamforms import JoinTeam, TellTeam
from ..wrapstory import Story
from . import (
    actmenu,
    awaycard,
    awaydesk,
    bitpet,
    bitsays,
    commandbar,
    commandwho,
    flowing,
    frame,
    icon,
    jobmenu,
    limit,
    limitrows,
    listdraw,
    look,
    newsession,
    panelparts,
    panelpeople,
    peek,
    peeknews,
    permitswitch,
    spacetalk,
    taskbar,
    teamgraph,
    teamkeysdialogs,
    tintmenu,
    touch,
    tour,
    tray,
    unifiednew,
    updatecard,
    wrapday,
)
from .arrangepanel import ArrangeMenu, ArrangePanel
from .awaydesk import AwayDesk
from .backgrounds import OPEN, BackgroundDialog, Jobs
from .bands import Bands
from .bitspeech import Spoken
from .board import TITLES, title_of
from .cleanup import CleanupDialog
from .clisettings import CliSettingsDialog
from .closing import CloseDialog, waits
from .columns import Columns
from .crewcards import Head
from .dockhead import DockHead
from .drawer import BUTTONS, ROOM, TEAM_BUTTONS, Drawer, member_ids
from .formparts import screen_room
from .frame import made_up_world, sequences
from .front import WindowFront
from .graphspace import TeamsSpace
from .hourfeed import HourFeed
from .inboxdesk import DEMO_BUS, DEMO_TAB, InboxDesk, whose
from .keyslist import KeysDialog
from .listanswers import ListAnswers
from .livedot import LiveDot
from .livehour import LiveHour
from .loading import Loading, transcripts_words
from .naming import PromptDialog, RenameDialog, Renamer, WorkspaceDialog
from .opening import Opener
from .panelparts import CutLabel
from .permitcard import PermitCard
from .rail import Rail, TokensPanel
from .raisedesk import RaiseDesk
from .shows import hues
from .signin import Accounts, AccountsDialog, AccountsLabel, Seen
from .spacearrange import NAMES as WHOLE_NAMES
from .spacearrange import Ahead, RoomSlide, load_room
from .spacebubble import AnswerCard, NoteCard
from .spacecanvas import MARGIN, SKY_TOP, ActivityItem, SpaceCanvas, session_project_name
from .spacemessages import notes_to_you
from .spaceshapes import BACK, BACK_WORDS, NAMES, shape_icon
from .stats import StatsDialog
from .summaries import Summarizer
from .table import Table, drawer_key
from .widgets import KeyBar, text_label, tone_colour
from .workspacelist import WorkspacesDialog
from .wrapped import WrappedDialog

POLL_MS = 2000  # as often as the terminal dashboard reads its pid files (LIVE_REFRESH_SECONDS)
ACTOR_MS = engine.ACTOR_SECONDS * 1000  # the actor lock looked at (tick_actor), as often as the terminal looks
LOOK_WAIT = 2.0  # seconds a look at the lock under way is waited for on closing: it could take the lock let go
TICK_MS = 100  # the live dot breathes and the clock goes on
# How long a thread at work (a reading, the tokens counted) may keep Python from the window once it asks, in
# seconds. A frame asks many times over, so at Python's own 5 ms one drawn during a count took 84 ms (95th
# percentile, 124 at worst), at 1 ms 32 (47), the count itself no slower; shorter still slows the count.
SWITCH_SECONDS = 0.001
INFO_LEAST = 20  # characters the info line keeps before the accounts give way
CARD_FRAMES = 48  # Bit's, at the most, on its way to the card in the window's middle
ASK_AFTER_MS = 600  # the day of your Wrapped is asked for this long after the tour, or the card before it
UPDATE_WAIT_MS = 2000  # how often one that is ready looks whether something here is still unfinished
IN_TRAY = "tabmancer_in_tray"  # a window of the window's that went to the tray with it
LAYOUT_KEY = "main"  # desktop.json's
ELSEWHERE = "Not in the window yet."
# Keys the window does without, in their own words: V lays out the terminal's list and preview, where the window's
# panels drag, split and float.
TERMINALS = {"V": "Not needed in the window: its panels drag, split and float (Panels)."}
# Why a member cannot be woken, in the few words a menu's line has room for (wake.Offer.why).
NOT_WOKEN = {wake.NOT_WINDOWS: "only on Windows", wake.NOT_SURE: "its tab is not certain", wake.LISTENS: "it listens already"}
# The keys the window leaves out altogether: t (one theme here), M (teams live in Canvas Space now).
LEFT_OUT = {"t", "M"}
# The dashboard's keys that work here (KEYS names them all); the rest are greyed, saying why (done_where).
HERE = {"?", "q", "T", "/", "1", "2", "3", "l", "Space", "a", "e", "E", "x", "X", "f", "Tab", "Esc", "Enter", "m",
        "y", "j", "h", "r", "p", "B", ",", "A", "w", "o", "n", "s", "g", "d", "H", "c", "u", "W", "b", "Del"}
# The window's own words for a key it does its own way: b, Bit here has no pixels or blocks to pick between; T, the
# Teams panel holds the teams (the terminal's list of them), and T again there makes a new one.
OWN_WORDS = {"b": "Tabmancer lively, calm, or away (remembered, for the terminal dashboard too)",
             "2": f"only the sessions waiting for you, as the Board's {TITLES['waiting']} counts them; again shows all",
             "T": ("teams: several sessions on one project with an orchestrator, talking to each other: Space (in Classic "
                   "Panels the Teams panel) to the front, and T again there a new team")}
# A key's words in the menus and the palette, where keys.py's cut at their first comma lose their sense (commands.short):
# half of what it does ("Find by project"), or none ("This list").
MENU_WORDS = {
    "Enter": "Open it: its tab, or the ticked ones", "Space": "Tick it, or untick it", "a": "Tick all shown (on a team: add members)",
    "m": "Change how it opens", "e": "Unfold it: how it ended, or a team's members", "E": "Unfold every team, or fold them",
    "/": "Find by project, title or anything said", "1": "Only the open ones, or all again",
    "2": "Only those waiting for you, or all again", "3": "Only those to continue, or all again",
    "Tab": "Between the projects and the sessions", "x": "Hide it, or bring it back", "X": "Show the hidden ones too, or not",
    "f": "Pin it above the rest, or unpin it", "p": "Write to it", "j": "Go to the next that needs you",
    "h": "Hand it over to a fresh session", "r": "Rename it", "c": "Continue those stopped at a limit", "s": "Summarize it (on a team: start it)",
    "n": "New session", "g": "Change the team's goal", "l": "Switch to Live, or back", "u": "Stats and the report",
    "W": "Wrapped: your week as a film", "y": "While you were away", "T": "Teams: to the front, then a new one", "V": "The preview beside the list, or under it",
    "o": "Open a workspace, or delete one", "A": "Claude accounts: sign in with another", "b": "Tabmancer: lively, calm, or away",
    "?": "All keys", "Esc": "Clear the filter, or quit"}
TEAM_GROUP = "The team"
# The terminal team view's own keys (keys.MONITOR_KEYS' "The team": its a, s, h and x are the dashboard's
# too, on a team's card): g the team's goal; on a member, clicked in the Teams panel or its row in the Table, d
# takes it off and H hands it alone over. A menu of their own after a session's, in their words.
# Del, the window's own: the saved teams, to delete one (d twice), as the terminal's T list deletes one.
TEAM_KEYS = [*(entry for entry in dict(MONITOR_KEYS)[TEAM_GROUP] if entry[0] in {"g", "d", "H"}),
             ("Del", "delete_team", teamkeys.DELETE_KEY)]
AFTER_SESSION = [group for group, _ in KEYS].index("Work with a session") + 1
# y, the window's own too: beside W, among the views.
AWAY_KEY = ("y", "away", "while you were away: who waits for you, what was finished and what is stuck since you left")
WINDOW_KEYS = [(group, [(key, action, OWN_WORDS.get(key, words)) for one in entries
                        for key, action, words in ((one, AWAY_KEY) if one[0] == "W" else (one,)) if key not in LEFT_OUT])
               for group, entries in [*KEYS[:AFTER_SESSION], (TEAM_GROUP, TEAM_KEYS), *KEYS[AFTER_SESSION:]]]
# The window's own keys, no dashboard's in the terminal: bound beside the menus (build_menus), first in the ? list.
OWN_GROUP = "This window"
OWN_KEYS = [
    (commandbar.KEY, "find_command", "find a command, a view, a team, a project or a session by its name, and run it"),
    ("v", "toggle_mode", "from Space to the view behind it, and back"),
    ("[", "toggle_rail", "fold the projects and the tokens away, or bring them back"),
    ("↑ ↓", "", "the row or card above or below; Home and End: the first and the last; ← → the next lane of the Board"),
    ("+ −", "", "in Live: less or more time in sight, 15 minutes, an hour or today; the wheel with Ctrl too"),
    ("Menu key", "", "what can be done with the picked one, as a right click on it shows"),
]
# Space's own keys, there only (GraphSpace.keyPressEvent): in the ? list, not in the menus.
SPACE_GROUP = "In Space"
SPACE_KEYS = [
    ("Arrows", "space_step", "pick the nearest session that way; the Preview follows"),
    ("Shift+Arrows", "space_more", "pick that one too: several together, as Shift+click does (on a team's name: all of it)"),
    ("Ctrl+Enter", "space_message", "write one message to all those picked together; Esc lets them go"),
    ("Drag", "space_drag", "put it anywhere, it stays there; a lead or a team's name takes the whole team along"),
    ("Alt+Drag", "space_drag_lead", "a lead alone, without its team"),
    ("Shift+Drag", "space_frame", "on the ground: a frame round those to pick together"),
    ("Home", "space_fit", "everyone in view again"),
    ("1–9", "space_answer", "with a question open there: that option; Enter sends the answer, Esc closes it"),
    ("Ctrl+Z", "space_undo", "undo the last link, pin or move by hand (never a message sent or a tab closed)"),
]
SPACE_RUNS = {"Home", "Ctrl+Z", "Ctrl+Enter"}  # those of them the ? list can run there (canvas_run_key)
CANVAS_STEPS = 50  # as many of those are kept
PICK_MEMBER = "d and H act on a team's member: click one in the Teams panel (T), or pick its row in the Table."
GOAL_PICK = "g changes a team's goal: pick its row or a member's, or click its name in the Teams panel (T)."
TEAMS_SAID = "The Teams panel: T again (or New team in its head) starts a new team."
IN_SPACE = {  # the same said where Space fills the window and there is no Teams panel (say_where)
    PICK_MEMBER: "d and H act on a team's member: click its head in Space (v), or pick its row in the Table (e unfolds a team).",
    GOAL_PICK: "g changes a team's goal: pick its row or a member's, or click its name in Space (v).",
    TEAMS_SAID: "Your teams, in Space: T again (or + Team below) starts a new one.",
}
ALL_BEHIND = "a ticks every session shown in {}: v goes there. In Space, with a team picked, it adds members."
NEW_TEAM = "New team"  # in the Teams panel's head
NEW_TEAM_TIP = "A new team: several sessions on one project with an orchestrator (T too, with the Teams panel in front)"
START_ELSEWHERE = "s starts a team, or summarizes a session: pick one."
# u and W before the store's first count of the tokens (snap.report None till then).
NOT_COUNTED = "{key} waits for the first count of the tokens: a moment."
# A goal the new-team dialog found a team at work has already, or adds to, with typing into tabs off
# (front.TYPES_INTO_TABS): its words on the clipboard instead.
TELL_ELSEWHERE = ("{team} is on this goal already: nothing was made. The message for {to} is on the clipboard, to "
                  "paste into its tab (Ctrl+V, Enter).")
JOIN_ELSEWHERE = ("{team} is at work on this goal: nothing was made. Adding members to a team at work tells its "
                  "lead in its tab, and this window types into none; the goal is on the clipboard.")
# c in a window that watches, on sessions the dashboard that acts continues at their reset (config.json's, read
# with the list): it changes nothing of that dashboard's. Gone on now, one is left alone there (actions.due takes
# only the still stopped); handed over, the old one would go on there too, so that waits for c there. A window
# that acts saves them itself (Engine.choose), as the terminal's c.
STAYS_ARMED = "{names}: still set to continue at the reset in the dashboard that acts, which leaves alone what has gone on."
HANDOVER_ARMED = ("{names}: set to continue at the reset in the dashboard that acts, which would go on with the old "
                  "session too: c there takes that off, then hand it over here.")
# What Bit says at rest, in its bubble: who acts (show_bit).
NOTHING_YET = "Nothing here yet. Start one and it shows up here."
ACTS_HERE = "This window acts: it continues sessions at their reset, sends the desktop notes and runs the updates."
ACTS_THERE = "Another tabmancer dashboard acts: this window watches."
NONE_ACTS = "No dashboard acts now: this window takes over in a few seconds."
# Settings ▸ Free disk space: `tabmancer cleanup` in the window (a command of its own, not a dashboard key)
CLEAN_UP = "Free disk space…"
CLEAN_UP_TIP = f"Old sessions to the {diskclean.BIN}, biggest first, as tabmancer cleanup does"
CLEAN_UP_DEMO = "Not in the demo: its sessions are made up"
# Settings ▸ Wake idle members for team messages: wakehook, a hook of each Claude Code member's
PEEK_NAMES = "Names at the taskbar"
PEEK_NAMES_TIP = ("While the window is away, Tabmancer's card at the taskbar says who needs you and what for, over your other "
             "programs. Off: how many need you, no names.")
# Settings ▸ Your Wrapped: the day it comes (wrapdays)
WRAPPED_DAY = "Your Wrapped"
WRAPPED_DAY_TIP = "The day of the week your Wrapped comes; every fourth brings your month too"
# Settings ▸ While you were away: the summary that opens by itself (awaysum)
AWAY_TIP = ("After 4 hours away or more, what was finished and who waits for you opens by itself, once; after an hour Tabmancer says a "
            "line. Off: only when you press y")
# Settings ▸ Questions in the inbox too: inbox.SETTING
LISTING = "Questions in the inbox too"
LISTING_TIP = ("What a session asks as its turn ends stands on its face and in its row. On: the inbox lists it as well, "
               "with the notes sessions leave on purpose")
# Settings ▸ Special message animations: flowing's special ways
SPECIALS = "Special message animations"
SPECIALS_TIP = ("In Space a message now and then becomes something small on its way: a flag for work that is done, a train for a "
                "long report. Off: every message goes in its plain form")
WAKING = "Wake idle members for team messages"
WAKING_TIP = (f"A Claude Code member of a team that sits idle wakes when a message comes for it: a turn of its own, at most "
              f"{wakehook.MOST} an hour until you write to it. Never one you stopped with Esc. Members opened from now on")
# Settings ▸ Desktop shortcut: `tabmancer shortcut` in the window (Windows), made on a thread (PowerShell writes it)
SHORTCUT = "Desktop shortcut"
SHORTCUT_TIP = ("Put tabmancer's shortcut on the desktop, or make it again, as tabmancer shortcut does: the robot's head on "
                "it, and pinned to the taskbar it is this window's button")
SHORTCUT_DEMO = "Not in the demo: it writes to your desktop"
SHORTCUT_ELSEWHERE = "Windows only: elsewhere `tabmancer shortcut`, typed, puts tabmancer into the applications menu"
SHORTCUT_MADE = "The desktop shortcut is there: Tabmancer's head on it, and pinned it is this window's taskbar button."
SHORTCUT_AGAIN = "The desktop shortcut is made again: Tabmancer's head on it, and pinned it is this window's taskbar button."
SHORTCUT_FAILED = "Could not make the desktop shortcut: {error}"
NAMELESS_REST = "This window only watches: it could not read its own start time (another tabmancer dashboard can act)."
# The terminal dashboard's NAMELESS (app.py), the window's words: one that cannot read its own start time never
# takes the lock (actor.claim), since the others could not tell it still runs.
NAMELESS = ("This window could not read its own start time, so it only shows sessions: it does not continue them at "
            "their reset, send desktop notes or run updates. Another tabmancer dashboard can.")
NEW_TEAM_SECONDS = 60  # a team just made: picked, the Teams panel on it, once a reading shows it, for this long
REST_S = 7  # seconds the bubble says this window acts (the others stay up while they are true: keys do nothing then)
BITS_WORDS = (ACTS_THERE, NONE_ACTS, NAMELESS_REST)  # what stays in the bubble till it changes, or a click on Bit
AFTER_OPEN_MS = 5000  # the sessions read again this soon after tabs opened: they show open by then
TYPED_KEPT = "What you typed is kept: T has it again."  # beside why a new team was not made
TICKED_MENU = "{} ticked sessions"  # its heading on one of several ticked rows
MENU_TITLE = 48  # a right-click menu's heading: the title clipped to this
SEVERITY = {"warning": look.AMBER, "error": look.RED}  # how loud what Bit says is (actions.Note's)
MENUS = {"Pick and open": "&Open", "Keep the list tidy": "&Tidy", "Work with a session": "&Session",
         TEAM_GROUP: "Te&am",
         "Views": "&Views", "Workspaces": "&Workspaces", "Settings and the rest": "Se&ttings"}
KEY_BAR = [("Enter", "open"), ("n", "new"), ("T", "teams"), ("h", "hand over"), ("c", "continue"),
           ("j", "needs you"), ("/", "filter"), ("A", "accounts"), (commandbar.KEY, "commands"), ("?", "all keys"),
           ("q", "quit")]
# The top bar's tones (viewmodel.usage_parts, account_parts) as colours.
TONES = {"muted": look.MUTED, "text": look.TEXT, "empty": "#2a2a2a", "ok": look.GREEN, "low": look.AMBER,
         "out": look.RED}
PANELS = ("Sessions", "Preview", "Projects", "Tokens", "Teams")
TOKENS_ROOM = 76  # the Tokens panel's card under Projects: the week's chart; a resize or a longer list is Projects'
ANY_HEIGHT = 16777215  # Qt's QWIDGETSIZE_MAX: no limit
TEAMS_SHARE = 0.5  # the right column's share the Teams panel starts with, over Preview (a team's words and keys)
VIEWS = (("board", "Board"), ("table", "Table"), ("live", "Live"))  # what the Sessions panel shows
IN_WORDS = {"board": "the Board", "table": "the Table", "live": "Live"}  # each in a sentence
HINTS = {
    "board": f"↑ ↓ ← → pick a card · 1 2 3 or a lane's heading narrows it · / finds · {commandbar.KEY} any command",
    "table": f"↑ ↓ pick a row · Enter opens · e or a click on ▸ unfolds a team · 1 2 3 narrows · / finds · {commandbar.KEY} any command",
    "live": f"what each open session did and does · ↑ ↓ pick · + and − less or more time · l again goes back · / finds · {commandbar.KEY} any command",
}
VIEW_TIPS = {"board": "The sessions as cards, by what they want from you",
             "table": "The sessions as the terminal dashboard lists them, its teams under their rows",
             "live": "The open sessions, and what each did in the last hour (l)"}
FILTER_WORDS = "Find by project, title or anything said  ( / )"
TEAM_GONE = "There is no team {team} any more."  # a team key on a team gone meanwhile (teamkeys' words for Join)


def done_where(key: str) -> str:
    """Why the window does not do a key: not yet (ELSEWHERE), or its own words (TERMINALS)."""
    return TERMINALS.get(key, ELSEWHERE)


DOT = " · "  # before a limit's time


def parts_html(parts: list[tuple[str, str]], mono: Callable[[str], bool] | None = None) -> str:
    """The top bar's (words, tone) parts as HTML for a QLabel; mono: which words are ids, in mono."""
    shown = []
    for words, tone in parts:
        bold, _, name = tone.rpartition(" ")
        colour = TONES.get(name, look.TEXT)
        shown.append(look.span(words, f"bold {colour}" if bold else colour, mono=bool(mono and mono(words))))
    return f'<span style="white-space:pre">{"".join(shown)}</span>'


class LimitsLine(QLabel):
    """The top bar's plan limits. Cut off by a narrow window right where a time begins, it has no " ·" before nothing.
    text() is all of it."""

    def __init__(self) -> None:
        super().__init__()
        self.setFont(look.ui_font(9.5))
        self.setStyleSheet(f"color:{look.TEXT}; background:transparent;")
        self.setTextFormat(Qt.TextFormat.RichText)
        self.parts: list[tuple[str, str]] = []
        self.hints: tuple[QSize, QSize] | None = None  # of all of it: the row gives it the same room, cut or not

    def say(self, parts: list[tuple[str, str]]) -> None:
        self.parts, self.hints = parts, None
        self.setText(parts_html(parts))
        self.hints = super().sizeHint(), super().minimumSizeHint()
        self.fit()

    def fit(self) -> None:
        if self.hints is None:
            return
        shown = parts_html(self.parts)
        if self.width() < self.hints[0].width():
            for k, (words, tone) in enumerate(self.parts):
                if words.startswith(DOT) and self.wide([*self.parts[:k], (DOT[:1], tone)]) < self.width() \
                        < self.wide([*self.parts[:k], (words[:len(DOT) + 1], tone)]):
                    shown = parts_html(self.parts[:k])
        if shown != super().text():
            self.setText(shown)

    def text(self) -> str:
        return parts_html(self.parts) if self.parts else ""

    def wide(self, parts: list[tuple[str, str]]) -> int:
        self.setText(parts_html(parts))
        return super().sizeHint().width()

    def sizeHint(self) -> QSize:
        return self.hints[0] if self.hints is not None else super().sizeHint()

    def minimumSizeHint(self) -> QSize:
        return self.hints[1] if self.hints is not None else super().minimumSizeHint()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self.fit()


def watching_store(days: float = DAYS, include_all: bool = False) -> DashboardStore:
    # As the terminal dashboard that watches (another one acts): it asks for the plan limits when it
    # has no fresh reading of the acting dashboard's, and records neither them nor an account. days
    # and include_all as `tabmancer --days N --all` give them.
    # The first reading as soon as the list and its teams are in (loading.Loading till then), the rest next.
    return DashboardStore(days=days, include_all=include_all, ask_limits=True, quick_first=True)


def permit_words() -> dict[str, str]:
    """What your OK can be given for from here, by session, in few words: the command, or "change retry.py"."""
    out = {}
    for session, permit in asking.permits_waiting().items():
        told = permits.written(permit)
        said = "".join(text for text, _ in told.row)
        file = permits.file_of(permit.tool, permit.input)
        name = said.replace("\\", "/").rpartition("/")[2]
        out[session] = f"{told.verb.split()[0]} {name}" if file else said
    return out


def failure_words(caught: Exception) -> str:
    """Why a reading failed, as the window says it: a file the system refused by its words and the path as it
    is ('Permission denied: ' and the folder, never the error's repr with its quoted, doubled backslashes),
    anything else by its type and words."""
    if isinstance(caught, OSError) and caught.strerror:
        return f"{caught.strerror}: {caught.filename}" if caught.filename is not None else caught.strerror
    return f"{type(caught).__name__}: {caught}"


def read_store(store: DashboardStore, relay: Relay) -> None:
    """A reading of the store on a thread of its own, sent back by the relay. It holds the store and the
    relay, never the window: a window gone meanwhile is never let go of here, off the GUI thread."""
    try:
        snap, error = store.poll(), ""
        while store.more:  # the list and its teams (Loading ends), then what they said: the rest now
            relay.early.emit(store, snap)
            snap = store.poll()
        first = bool(snap.agy_bar) and clis.main_cli() == "agy"  # agy the main CLI: its chain before the limits
    except Exception as caught:  # noqa: BLE001 - said in the window, tried again at the next poll
        errorlog.log_error("desktop.read_store", caught)
        snap, first, error = None, False, failure_words(caught)
    try:
        relay.polled.emit(store, snap, first, error)
    except RuntimeError:
        pass  # the window has gone meanwhile


def look_at_lock(acts: bool, relay: Relay) -> None:
    """The actor lock looked at on a thread of its own (engine.look: reading another process can take a moment,
    `ps` on macOS, and actor.json held open is waited for), what it found sent back by the relay; as read_store,
    it holds the relay, never the window."""
    try:
        found = engine.look(False, acts)
    except Exception as caught:  # noqa: BLE001 - logged; the next ACTOR_MS tick looks again (tick_actor)
        errorlog.log_error("desktop.look_at_lock", caught)
        return
    try:
        relay.actor_seen.emit(found)
    except RuntimeError:
        pass  # the window has gone meanwhile


def read_words(index: search.Index | None, sessions: list[Session], relay: Relay) -> None:
    """What was said in each session, read on a thread of its own (as read_store: never the window)."""
    try:
        index = index if index is not None else search.Index.load()
        more = index.update(sessions)
    except Exception as caught:  # noqa: BLE001 - the words are still found in titles and prompts
        errorlog.log_error("desktop.read_words", caught)
        index, more = None, False
    try:
        relay.indexed.emit(index, more)
    except RuntimeError:
        pass  # the window has gone meanwhile


def shortcut_offered() -> bool:
    """Settings ▸ Desktop shortcut is there to use: on Windows (shortcuts are its own)."""
    return sys.platform == "win32"


def write_shortcut(relay: Relay) -> None:
    """Settings ▸ Desktop shortcut on a thread of its own (shortcuts.window_shortcut: PowerShell writes it, a
    moment), what came of it sent back by the relay (as read_store: never the window)."""
    try:
        folder = shortcuts.special_folder("Desktop")
        there = (folder / f"{shortcuts.PICKER_TITLE}.lnk").is_file()
        shortcuts.window_shortcut(folder)
        words, severity = SHORTCUT_AGAIN if there else SHORTCUT_MADE, ""
    except Exception as caught:  # noqa: BLE001 - said in the window; the menu tries again
        errorlog.log_error("desktop.write_shortcut", caught)
        words, severity = SHORTCUT_FAILED.format(error=caught), "warning"
    try:
        relay.shortcut_made.emit(words, severity)
    except RuntimeError:
        pass  # the window has gone meanwhile


class Relay(QObject):
    """Brings what the worker thread read back to the window's thread."""

    polled = Signal(object, object, bool, str)  # the store asked, its DashSnapshot, agy first in the bar, an error
    indexed = Signal(object, bool)  # the conversations' search.Index (None: it failed), whether it read more
    actor_seen = Signal(object)  # what a look at the actor lock found (engine.Look)
    shortcut_made = Signal(str, str)  # what came of Settings ▸ Desktop shortcut, and how loud ('' all well)
    progress = Signal(str, int, int, object)  # the first reading's step, the transcripts read, of how many, whose (Read)
    early = Signal(object, object)  # the store asked, its first reading's quick part (no tokens or limits yet)
    update_checked = Signal(object, object, bool)  # (latest_version, command, is_newer) from Help ▸ Check for updates
    quick_typed = Signal(object, str, bool)  # (Session, words, sent_ok) from non-blocking Canvas Quick Reply typein


class Told(QObject):
    """What the demo's stand-ins say would have happened (demo.stand_ins' tell), from any thread."""

    said = Signal(str)


@dataclass
class CanvasStep:
    """One thing done by hand in Space, and what puts it back (Ctrl+Z): only links tied by hand, pins and places.
    Nothing sent, closed or changed in a team is ever here."""

    words: str
    links_on: set[tuple[str, str]] = field(default_factory=set)  # tied again
    links_off: set[tuple[str, str]] = field(default_factory=set)  # untied again
    homes: dict = field(default_factory=dict)
    pins: dict = field(default_factory=dict)  # a session: where it was pinned, None for not


class FilterBox(QLineEdit):
    """The words the board is narrowed to (/): Esc clears them, Enter or ↓ goes back to the board."""

    left = Signal()

    def keyPressEvent(self, event) -> None:
        key = event.key()
        if key == Qt.Key.Key_Escape:
            self.clear()
            self.left.emit()
            return
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Down):
            self.left.emit()
            return
        super().keyPressEvent(event)


class OtherKey(QObject):
    """A window's, while one Enter on a closed team waits for its second: whatever else is pressed takes it back."""

    MODIFIERS = (Qt.Key.Key_Shift, Qt.Key.Key_Control, Qt.Key.Key_Alt, Qt.Key.Key_Meta)

    def eventFilter(self, _watched: QObject, event: QEvent) -> bool:
        kind = event.type()
        pressed = kind in (QEvent.Type.KeyPress, QEvent.Type.ShortcutOverride)
        if (kind == QEvent.Type.MouseButtonPress
                or pressed and event.key() not in (Qt.Key.Key_Return, Qt.Key.Key_Enter, *self.MODIFIERS)):
            QApplication.instance().removeEventFilter(self)
            self.parent().front.team_keys().take_back_enter()
        return False


class MainWindow(QMainWindow):
    update_moved = Signal(object)  # updating.Progress, from the update's thread
    update_placed = Signal()  # the new version is in place, from there too: the window closes and comes back
    quit_now = Signal()  # tabmancer quit (the window closed for good, not to the tray): run ends the app

    def __init__(self, *, store: Callable[[], DashboardStore] = watching_store, poll_ms: int = POLL_MS,
                 start: bool = True, brand: str = "◆ tabmancer", demo: bool = False,
                 in_tray: bool = False, view: str = "table",
                 workspace: str | None = None) -> None:
        super().__init__()
        self.workspace_mode = workspace if workspace in ("canvas", "classic") else frame.load_workspace()
        self.dock_boxes: dict[str, QVBoxLayout] = {}
        self.dock_folded: dict[str, bool] = {"Projects": False, "Tokens": False}
        self.fold_buttons: dict[str, QWidget] = {}
        self._classic_hidden: set[str] = set()
        self._drawer_dirty = False
        self._list_dirty = False
        self._last_minimap_t = 0.0
        self.collected = frame.collector().hold(self)  # Python's cycle collector on this thread while it is up
        self.store = store()
        self.demo = demo  # over the made-up sessions: nothing opens, and Bit says what would have
        if not demo:
            facemarks.load()  # who joined which team in which order: whose face has what
            teamtints.CHOSEN.load()
        self.peek: peek.Peek | None = None  # Bit by the clock while the window is away (peek_now)
        self.bit_read: DashSnapshot | None = None  # the reading Bit was told of last
        self.bit_notes: dict[str, str] = {}  # the sessions that call you by a note alone, and that note's words
        self.bit_met: set[str] = set()  # those it has heard of
        self.hidden_in_tray = False  # X put it in the tray (to_tray), till it comes forward
        self.snap: DashSnapshot | None = None
        self.agy_first = False
        self.waiting = False
        self.reader: threading.Thread | None = None
        self.accent = look.accent()
        self.brand_words = brand
        self.relay = Relay(self)  # the window's, on its thread: never freed with a cycle on a reader's
        self.relay.polled.connect(self.take)
        self.relay.progress.connect(self.reading_told)
        self.relay.early.connect(self.take_early)
        self.store.progress = self.relay.progress.emit  # from the reading's thread, queued to this one
        self.relay.indexed.connect(self.take_index)
        self.relay.shortcut_made.connect(self.shortcut_made)
        self.relay.update_checked.connect(self._update_check_done)
        self.relay.quick_typed.connect(self._quick_reply_typed)
        self.shortcutter: threading.Thread | None = None  # Settings ▸ Desktop shortcut being made
        self._update_checker: threading.Thread | None = None
        self._tour: tour.TourOverlay | None = None
        self._update_card: updatecard.UpdateCard | None = None
        self._day_card: wrapday.DayCard | None = None
        self._update_command = ""  # what upgrades by hand
        self.new_here: tuple[str, tuple[str, ...]] | None = None  # what is new, at a version's first start
        self.updater: updating.Updater | None = None  # the update asked for: it outlives its card
        self.update_wanted = False  # asked for in the desktop's note, before its card is there
        self.update_held = False  # 'Later' was pressed on a version that is ready: only 'Restart now' puts it in
        self.update_timer = QTimer(self, interval=UPDATE_WAIT_MS)  # one that is ready, and something here is unfinished
        self.update_timer.timeout.connect(self.update_goes_on)
        self.update_moved.connect(self.update_told)
        self.update_placed.connect(self.restart_for_update)
        self.other_key = OtherKey(self)
        self.reopening = False  # 'Restart now': once closed, the window opens again (run)
        self._pending_update: tuple[str, str] | None = None
        self.nothing_yet = False  # the first reading found no session
        self.opener = Opener(self, update=not demo)  # Enter, j and m: what they keep, and their threads
        self.opener.said.connect(self.say_note)
        self.opener.opened.connect(self.took_open)
        self.opener.prompted.connect(self.prompt_sent)
        self.writing_to: Session | None = None  # p: the session its dialog writes to
        self.front = WindowFront(self, update=not demo)  # what each reading turns up, and h: the terminal's one copy decides
        # It acts once it holds the actor lock (Engine.mount, took_over). What opened from here is one copy: Enter's
        # and the engine's (h's fresh one).
        self.engine = engine.Engine(self.front, datetime.now, engine.EngineState(openings=self.opener.openings))
        self.relay.actor_seen.connect(self.engine.seen)
        self.acting: dict[str, QTimer] = {}  # what acting runs on a timer, by engine.SCHEDULE's name: stopped if lost
        self.looker: threading.Thread | None = None  # the actor lock being looked at (tick_actor)
        self.limits_read = 0  # the store's plan readings the Engine has heard of (Engine.usage)
        self.asker = newsession.Asker(self)  # n and T: the router's pick, a rewrite, a line-up, agy's quota
        self.drafts = unifiednew.Drafts()  # what was typed in the New window as it was closed without starting
        self.summarizer = Summarizer(self)  # s on a session: its summary written on a thread, shown in the drawer
        self.summarizer.said.connect(self.tell_note)
        self.summarizer.done.connect(self.summary_came)
        self.new_heads: tuple[list[Head], str, str] = ([], "", "")  # where a new team's heads stood in its window, their colour, and if you chose it
        self.new_team_shown: tuple[str, float] | None = None  # a team just made, its tab picked until then
        self.view = view if view in dict(VIEWS) else "table"  # what the Sessions panel shows (VIEWS)
        self.before_live = self.view if self.view != "live" else "table"  # the view l goes back to
        self.project = VM.ALL_PROJECTS  # what the board is narrowed to: a project (the rail),
        self.card: str | None = None  # what a card counts (1 2 3),
        self.words = ""  # and words (/)
        self.selected: set[str] = set()  # the sessions ticked (Space), by id
        self.preselected: set[str] = set()  # of those, the ones ticked at the start: open at the last shutdown
        self.canvas_was = ""  # Space or List, before the last switch
        self.ticked_by_you = False  # one ticked by hand: from then on the ticks are for every key, not for Enter alone
        self.show_hidden = False  # X: the hidden ones listed too
        self.remark: marks.Marks | None = None  # saved while a read was under way: its snapshot gets them too
        self.index: search.Index | None = None  # what was said in each session, read on a thread of its own
        self.finder: search.Finder | None = None
        self.indexing = False
        self.indexer: threading.Thread | None = None
        self.door = QLocalServer(self)  # `tabmancer desktop` again knocks here instead of opening a second window
        self.door.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        self.door.newConnection.connect(self.answer_door)
        frame.listen(self.door, door())
        self.setStyleSheet(look.sheet(self.accent))
        self.setWindowTitle("tabmancer demo" if demo else "tabmancer")
        self.resize(QSize(1500, 950).boundedTo(screen_room(self)))  # a small screen, or one of 150 %: all of it in sight
        self.build()
        self.drawer.modes = self.table.modes = self.board.modes = self.opener.modes  # m: what the preview and Open as say
        self.default_state = self.saveState(frame.LAYOUT_VERSION)
        known = frame.restore_layout(self, LAYOUT_KEY)
        frame.place_new(self, known, self.docks["Teams"], [self.docks["Preview"]],  # new in look 2: over Preview
                        Qt.DockWidgetArea.RightDockWidgetArea, over=self.docks["Preview"])
        for dock in (self.docks["Tokens"], self.docks["Projects"]):
            dock.visibilityChanged.connect(self.fit_tokens)
            dock.topLevelChanged.connect(self.fit_tokens)
            dock.dockLocationChanged.connect(self.fit_tokens)  # and shown: its height under Projects from the start
        if self.workspace_mode == "canvas":
            self.apply_workspace("canvas", save=False)
        self.started = time.monotonic()
        self.ticker = QTimer(self)
        self.ticker.timeout.connect(self.tick)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.rest_said = ""  # what Bit's bubble said at rest last (show_bit), and whether a click put it away
        self.rest_put_away = False
        self.said_kind = ""  # what of its speech Bit said last (bitsays)
        self.said_timer = QTimer(self)
        self.said_timer.setSingleShot(True)
        self.said_timer.timeout.connect(self.show_bit)
        self.said_timer.timeout.connect(self.front.said)  # after it: Bit's words that waited their turn
        self.after_open = QTimer(self)
        self.after_open.setSingleShot(True)
        self.after_open.timeout.connect(self.poll)
        self.actor_timer = QTimer(self)
        self.actor_timer.timeout.connect(self.tick_actor)
        self.opener.closed.connect(self.closed_tabs)
        self.renamer = Renamer(self)  # r on a closed session: /rename run in it on a thread
        self.renamer.done.connect(self.renamed)
        self.renamer.failed.connect(self.rename_failed)
        self.naming: Session | None = None  # r: the session its dialog names
        self.workspace_from: list[Session] = []  # w: the sessions ticked when it was pressed, their folders saved
        self.jobs = Jobs(self)  # B: the background sessions read, and stopped or removed, on threads
        self.jobs.read.connect(self.background_read)
        self.listing_background = False  # B pressed, its list not read yet
        self.signin = Accounts(self, demo)  # A: the accounts read, and the sign-in opened, on threads
        self.signin.read.connect(self.accounts_read)
        self.signin.said.connect(self.say_note)
        self.reading_accounts = False  # A pressed, its accounts not read yet
        self.accounts_over: unifiednew.UnifiedNewDialog | None = None  # the New window they were asked from
        self.for_pick = False  # a button, or a menu's row, of the picked one is being done (as_picked)
        self.popup: actmenu.Menu | None = None  # a card's or a row's menu, while it is shown
        self.leaving = False  # closing anyway: the handovers queued here dropped (CloseDialog), or the app quit
        self.close_after = False  # closed while a handover was written: closes once it is (finish_closing)
        self.quitting = False  # q, or Quit in the tray's menu: a close quits, never to the tray
        self.closed = False  # closed for good: the lock let go, the door shut
        self.tray: tray.Tray | None = None  # where X puts the window (run's window only, where there is a tray)
        if in_tray and tray.available():
            self.tray = tray.Tray(self)
            self.tray.opened.connect(self.come_forward)
            self.tray.quit.connect(self.quit_key)
        self.sign = taskbar.Sign()  # how many need you, on its button in the taskbar
        self.tick()
        if self.workspace_mode == "canvas":
            self.teams.space.setFocus()
        else:
            self.shown_now().setFocus()  # the arrows pick a row (or a card) from the start
        if start:
            self.mount()
            self.ticker.start(TICK_MS)
            self.timer.start(poll_ms)
            self.poll()
            if not demo and not frame.load_tutorial_seen():
                QTimer.singleShot(900, self.start_tour)

    def mount(self) -> None:
        """At its start, as the terminal dashboard's: the actor lock taken when it is free (Engine.mount), and then
        what acting runs starts; else the sessions to continue as saved, and Bit says who acts (or that this one
        could not read its own start time: it never acts then). The lock looked at every ACTOR_MS from now."""
        self.engine.mount()
        if self.engine.state.acts:
            self.front.start_acting()
        else:
            self.engine.load_armed()
            if actor.nameless():
                self.say(NAMELESS, 12, look.AMBER)
            else:
                self.front.say_who_acts()
        self.actor_timer.start(ACTOR_MS)

    def tick_actor(self) -> None:
        """Every ACTOR_MS, as the terminal dashboard's tick_actor: the lock looked at on a thread of its own, one
        look at a time; what it found to the Engine (Engine.seen: the one that acts steps back when another holds
        it, one that watches takes over when the one that acted is gone, or shows the sessions it continues)."""
        if self.looker is not None and self.looker.is_alive():
            return
        self.looker = threading.Thread(target=look_at_lock, args=(self.engine.state.acts, self.relay), daemon=True,
                                       name="tabmancer-actor")
        self.looker.start()

    def every(self, name: str, then: Callable[[], None]) -> None:
        """One of what acting runs on a timer (engine.SCHEDULE's acting entries, by name): then every its seconds,
        the first time after its first when it has one. Stopped when the lock is lost or the window closes."""
        entry = next(each for each in engine.SCHEDULE if each.acting and each.name == name)
        self.stop_every(name)
        timer = QTimer(self)
        timer.timeout.connect(then)
        every_ms = int(entry.seconds * 1000)
        if entry.first is not None:  # once the first is over, every its seconds
            timer.timeout.connect(partial(timer.setInterval, every_ms))
        timer.start(every_ms if entry.first is None else int(entry.first * 1000))
        self.acting[name] = timer

    def stop_every(self, *names: str) -> None:
        """What acting runs on a timer stopped: these, or all of it."""
        for name in names or list(self.acting):
            timer = self.acting.pop(name, None)
            if timer is not None:
                timer.stop()
                timer.deleteLater()

    # --- building ---------------------------------------------------------------------------------

    def build(self) -> None:
        self.canvas = SpaceCanvas(self.accent)
        self.canvas.setMaximumSize(0, 0)  # zero-sized in Classic mode; full-window in Canvas mode
        self.setCentralWidget(self.canvas)
        self.setDockNestingEnabled(True)
        self.setMenuWidget(self.build_top())  # the menus, and the top bar under them
        self.pet = bitpet.Pet(self.accent, parent=self)  # no panel of its own: it walks the others' heads
        self.pet.way = bitpet.saved_way()
        self.pet.set_motion(teamgraph.motion())
        self.pet.asked.connect(self.bit_asked)
        self.pet.lent_out.connect(self.free_bit)
        self.pet.holding.connect(self.hold_said)
        self.pet.meant.connect(self.bubble_picked)
        self.pet.says_changed.connect(self.says_changed)
        self.pet.lend("loading")  # Loading has Bit till it is on its floor (bit_landed: shown again, never earlier)
        self.docks = {name: self.dock(name) for name in PANELS}
        self.setContentsMargins(10, 0, 10, 4)  # the cards off the window's edges, on its floor
        # The projects beside the board, the teams and the preview beside them both: in the side areas,
        # which run the window's height (the top one would take what is left over). Projects alone take the
        # left column's height; the right one is the teams over the preview (Sinan's pick C, 2026-12-02).
        docks = self.docks
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, docks["Projects"])
        self.splitDockWidget(docks["Projects"], docks["Sessions"], Qt.Orientation.Horizontal)
        self.splitDockWidget(docks["Projects"], docks["Tokens"], Qt.Orientation.Vertical)  # its own, at the corner
        self.pet.set_stage(bitpet.Stage(
            self, self.bit_area, [*docks.values(), *self.canvas.bit_perches()],
            extra_floors=self.canvas_extra_floors,
        ))
        self.pet.stage.moved.connect(self.place_update_card)
        self.pet.stage.speech.heads = bitpet.weakly(self.heads_here)
        self.pet.written = bitpet.weakly(self.words_here)
        self.listing = False  # the Table being listed again (refilter): a pick it makes is its own
        self.sessions_in_front = False  # shown, not closed nor behind a tab: Qt says so (sessions_seen)
        docks["Sessions"].visibilityChanged.connect(self.sessions_seen)  # Bit walks to a card or row in sight
        self.board.card.connect(self.toggle_card)
        self.board.picked.connect(self.list_moved)
        self.table.picked.connect(self.list_moved)
        self.table.ticking.connect(self.tick_key)
        self.last_hour.picked.connect(self.list_moved)
        self.last_hour.bit_here.connect(self.bit_in_live)
        self.last_hour.bit_free = lambda lent=self.pet.lent: not lent - {"live"}  # one Bit: not while Loading has it
        for listed in (self.board, self.table, self.last_hour):
            listed.menu.connect(self.pick_menu)
            listed.open_requested.connect(self._double_click_open)
        self.rail.projects.left.connect(self.back_to_board)
        self.drawer.act.connect(self.run_key)
        self.drawer.extra_action.connect(self._drawer_extra_action)
        self.drawer.summarizer = self.summarizer  # the summaries it shows, and the ones being written
        self.drawer.faces = partial(panelpeople.faces_for, self.teams.space)  # as Space has them
        self.drawer.talk_lines = partial(panelpeople.talk_for, self.teams.space)
        self.teams.space.talk_picked.connect(self.pick_talk)
        self.rail.projects.picked.connect(self.set_project)
        self.rail.projects.face_picked.connect(self.canvas_face_picked)
        self.teams.faces_worn.connect(self.rail.set_faces)
        self.teams.teams.picked.connect(self.pick_team)
        self.teams.space.team_picked.connect(self.pick_team)
        self.teams.space.picked.connect(self.pick_member)
        self.teams.space.menu_asked.connect(self.member_menu)
        self.teams.space.team_menu_asked.connect(self.team_menu)
        self.teams.space.background_clicked.connect(self.canvas_background_clicked)
        self.teams.space.background_menu.connect(self.canvas_background_menu)
        self.teams.space.zoom_changed.connect(self.canvas.zoom_hud.set_percent)
        self.teams.space.node_hovered.connect(self.canvas_node_hovered)
        self.teams.space.drop_merge.connect(self.canvas_drop_merge)
        self.teams.space.viewport_changed.connect(self.sync_canvas_minimap)
        self.canvas_links: set[tuple[str, str]] = set(frame.load_canvas_links())
        self.teams.space.set_related_links(self.canvas_links)
        self.teams.space.set_pinned_positions(frame.load_canvas_pins())
        self.teams.space.on_mail = self.pet.mail  # Bit sees the messages fly
        self.pet.set_guide(self.canvas_spot_beside, self.spot_of)  # and goes up to a head with news
        self.teams.space.viewport_changed.connect(self.pet.keep_beside)
        self.teams.space.pins_changed.connect(self.save_canvas_pins)
        self.teams.space.set_homes(frame.load_canvas_homes())
        self.teams.space.homes_changed.connect(self.save_canvas_homes)
        self.canvas_steps: list[CanvasStep] = []  # what Ctrl+Z puts back, the last first to go
        self.teams.space.moved_by_hand.connect(self.canvas_moved)
        self.teams.space.undo_asked.connect(self.canvas_undo)
        self.teams.space.link_menu_asked.connect(self.canvas_link_menu)
        self.teams.space.answer_asked.connect(self.canvas_answer)
        self.answer_card = AnswerCard(self.accent, self.canvas)
        self.answer_card.answered.connect(self.canvas_answered)
        self.answer_card.tab_asked.connect(self.canvas_answer_in_tab)
        self.answer_card.failed.connect(self.canvas_answer_failed)
        self.answer_card.opened.connect(self.canvas_card_opened)
        self.answer_card.closed.connect(self.canvas_answer_closed)
        self.answer_card.looks.timeout.connect(self.canvas_answer_follow)
        self.permit_row: QRect | None = None  # where it was opened from, when not at a head in Space
        self.strangers_told: set[str] = set()  # the permissions some other program answered, by token
        self.permit_card = PermitCard(self.accent, self.canvas)
        self.permit_card.settled.connect(self.permit_settled)
        self.permit_card.tab_asked.connect(self.canvas_answer_in_tab)
        self.permit_card.failed.connect(self.canvas_answer_failed)
        self.permit_card.opened.connect(self.canvas_card_opened)
        self.permit_card.closed.connect(self.canvas_answer_closed)
        self.permit_card.looks.timeout.connect(self.canvas_answer_follow)
        self.teams.space.background_clicked.connect(self.permit_card.leave)
        self.teams.permits = permit_words
        self.teams.space.background_clicked.connect(self.answer_card.leave)
        self.teams.space.viewport_changed.connect(self.canvas_answer_follow)
        self.canvas.mode_changed.connect(self.canvas_answer_follow)
        self.teams.space.many_changed.connect(self.canvas_many_changed)
        self.teams.space.message_asked.connect(self.canvas.many_hud.box.setFocus)
        self.canvas.many_hud.sent.connect(self.canvas_message_many)
        self.canvas.many_hud.cleared.connect(self.canvas_let_go)
        self.canvas.action_pill.action_triggered.connect(self.canvas_node_action)
        self.canvas.minimap_hud.navigate_world.connect(self.teams.space.pan_to_world)
        self.canvas.top_hud.needs_you_clicked.connect(self.jump_needs_you_canvas)
        self.canvas.open_clicked.connect(self.only_open)
        self.canvas.list_view_requested.connect(self.pick_view)
        self.canvas.team_start_requested.connect(self._start_team_by_name)
        self.canvas.menu_requested.connect(self.open_canvas_menu)
        self.canvas.clear_filters_requested.connect(self.clear_filters)
        self.canvas.untick_requested.connect(self.untick_all)
        self.canvas.open_ticked_requested.connect(self.open_ticked)
        self.canvas.top_hud.limit_clicked.connect(self.continue_key)
        self.canvas.top_hud.scope_toggled.connect(self.canvas_scope_changed)
        self.canvas.top_hud.search_changed.connect(self.words_changed)
        self.canvas.top_hud.search_closed.connect(self.back_to_board)
        self.canvas.top_hud.search_input.installEventFilter(self)  # its ↓
        self.canvas.set_motion(teamgraph.motion())
        self.canvas.activity_hud.item_clicked.connect(self.activity_picked)
        self.canvas.right_hud.reply_sent.connect(self.canvas_quick_reply)
        self.raisedesk = RaiseDesk(self, self.teams.space, self.pet, self.in_canvas_space, self.read_now, agy=not self.demo)  # closed ones brought back
        self.note_card = None
        self.inbox = InboxDesk(self.canvas.inbox_hud, self.teams.space, demo=self.demo)
        self.inbox.changed.connect(self.tell_sign)
        self.inbox.changed.connect(self.sync_counts)
        self.inbox.changed.connect(self.notes_to_space)
        self.inbox.changed.connect(self.notes_to_bit)
        self.teams.space.inbox_wanted.connect(self.open_inbox)
        self.inbox.said.connect(self.say_note)
        self.canvas.inbox_hud.notes.freed.connect(self.keys_back)
        self.inbox.sent.connect(self.teams.space.shoot_to_session)
        self.inbox.tab_wanted.connect(self.note_to_tab)
        self.inbox.face_wanted.connect(self.canvas_turn_question)
        self.inbox.sent.connect(self.note_card_away)
        self.teams.space.background_clicked.connect(self.note_card_away)
        self.inbox.open_wanted.connect(self.note_to_open)
        self.inbox.answer_wanted.connect(self.canvas_answer)
        self.asked_shown: set[tuple[str, str, float]] = set()  # the questions you asked for that opened by themselves
        self.away = AwayDesk(self)
        self.canvas.preview_closed.connect(self.talk_closed)
        self.teams.space.set_guests(self.bit_over_space)
        self.canvas.bottom_hud.new_session.connect(self.new_sessions_key)
        self.canvas.bottom_hud.new_team.connect(self.new_team)
        self.canvas.bottom_hud.search.connect(self.find_words)
        self.canvas.zoom_hud.physics.connect(self.open_canvas_physics)
        self.teams.space.room = load_room()
        self.ahead = Ahead(self.teams.space, self)  # the arrangements of the whole space, for its panel and its menu
        self.room_slide = RoomSlide(self.teams.space, self.ahead, self)
        self.arrange_panel: ArrangePanel | None = None
        self.canvas.zoom_hud.arrange.connect(self.open_canvas_arrange)
        self.canvas.bottom_hud.wrapped.connect(self.wrapped_key)
        self.canvas.zoom_hud.zoom_in.connect(self.canvas_zoom_in)
        self.canvas.zoom_hud.zoom_out.connect(self.canvas_zoom_out)
        self.canvas.zoom_hud.fit_view.connect(self.teams.space.fit)
        self.canvas.left_hud.layout_changed.connect(self.save_canvas_prefs)
        self.canvas.stats_requested.connect(self.stats_key)
        self.canvas.accounts_requested.connect(self.accounts_key)
        self.canvas.mode_changed.connect(self._on_canvas_mode_changed)
        self.canvas.set_list_view(self.view)
        self.table.picked.connect(self.focus_picked)  # a team's row: the Teams panel eases onto it
        docks["Teams"].titleBarWidget().add_button(NEW_TEAM, NEW_TEAM_TIP, self.new_team)
        self.teams.add_tuning(docks["Teams"].titleBarWidget())  # the space's settings, right of New team
        for foldable, slot in (("Projects", self.toggle_projects_fold), ("Tokens", self.toggle_tokens_fold)):
            head = docks[foldable].titleBarWidget()
            self.fold_buttons[foldable] = head.add_fold(slot)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, docks["Teams"])
        self.splitDockWidget(docks["Teams"], docks["Preview"], Qt.Orientation.Vertical)  # the preview under them
        self.resizeDocks([docks["Projects"], docks["Sessions"], docks["Teams"]], [210, 900, 390],
                         Qt.Orientation.Horizontal)
        self.columns = Columns(self, list(docks.values()))  # their widths, kept over a narrower window
        teams = round(self.height() * TEAMS_SHARE)
        self.resizeDocks([docks["Teams"], docks["Preview"]], [teams, self.height() - teams], Qt.Orientation.Vertical)
        self.loading: Loading | None = Loading(self, with_bit=self.pet.way != "away")
        self.loading.retry.connect(self.poll)
        self.loading.landed.connect(self.bit_landed)
        self.loading.over.connect(self.loading_over)
        self.build_menus()
        self.keybar = KeyBar(KEY_BAR, "",
                             dim={key for key, _ in KEY_BAR if key not in HERE and key != commandbar.KEY})
        self.statusBar().addWidget(self.keybar, 1)

    def build_top(self) -> QWidget:
        holder = QWidget()
        holder.setObjectName("central")  # the sheet's black
        column = QVBoxLayout(holder)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        self.menus = QMenuBar()  # its own, not menuBar(): setMenuWidget would drop that one
        column.addWidget(self.menus)
        self.topbar = QWidget()
        self.topbar.setObjectName("topbar")
        self.topbar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.topbar.setStyleSheet(
            f"QWidget#topbar {{ background:{look.GROUND}; border-bottom: 1px solid {look.LINE}; }}"
        )
        row = QHBoxLayout(self.topbar)
        row.setContentsMargins(12, 6, 12, 6)
        row.setSpacing(14)
        self.menu_btn = QToolButton()
        self.menu_btn.setObjectName("canvas-menu-btn")
        self.menu_btn.setText("☰")
        self.menu_btn.setFont(look.ui_font(10.5))
        self.menu_btn.setFixedSize(28, 26)
        self.menu_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.menu_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.menu_btn.setToolTip("Menu (Views, Session, Team, Settings, Help)")
        self.menu_btn.setStyleSheet(
            f"QToolButton {{ background: {look.RAISED}; color: {look.TEXT};"
            f" border: 1px solid {look.LINE}; border-radius: {look.RADIUS_SMALL}px; }}"
            f"QToolButton:hover {{ background: {look.LIFTED}; }}"
        )
        self.menu_btn.clicked.connect(self.open_canvas_menu)
        self.menu_btn.hide()
        self.brand = text_label(self.brand_words, self.accent, 10, bold=True)
        self.info = text_label("Reading your sessions…", look.MUTED, 9.5)
        self.info.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)  # gives way first
        self.pills = text_label("", self.accent, 9.5)  # what the list is narrowed to: with the list
        self.pills.setCursor(Qt.CursorShape.PointingHandCursor)
        self.pills.setToolTip("Click to clear the filters, then the ticks")
        self.pills.installEventFilter(self)
        self.account = AccountsLabel()  # a click: A
        self.account.clicked.connect(self.accounts_key)
        self.usage = LimitsLine()
        self.usage.setCursor(Qt.CursorShape.PointingHandCursor)
        self.usage.setToolTip("Click to open Stats (u)")
        self.usage.installEventFilter(self)
        # As tall from the start as with the plan limits in it (their ▰▱ from a fallback font where the UI's has
        # none, a little taller): they come in a moment after the list (the quick first reading),
        # and the top bar growing then would push every panel, and Bit's floors, down under the eye.
        self.usage.setText(parts_html([("● ▲ ▰▱ · ", "muted"), ("0%", "bold muted")]))
        self.usage.setMinimumHeight(self.usage.sizeHint().height())
        self.usage.setText("")
        self.live = LiveDot()  # its dot alone drawn again as it breathes
        self.clock = text_label("", look.MUTED, 9.5, mono=True)
        row.addWidget(self.menu_btn)
        row.addWidget(self.brand)
        row.addWidget(self.info, 1)
        for part in (self.pills, self.account, self.usage, self.live, self.clock):
            row.addWidget(part)
        # Lock topbar height so rich-text glyphs (account/usage/status) never shift panels by 1px on Linux fonts
        self.topbar.setFixedHeight(max(34, self.topbar.sizeHint().height() + 2))
        column.addWidget(self.topbar)
        self.toolbar = self.build_toolbar()
        column.addWidget(self.toolbar)
        return holder

    def build_toolbar(self) -> QWidget:
        """Under the top bar: the switch between Space and the List, key hint, and filter box (/)."""
        bar = QWidget()
        bar.setObjectName("toolbar")
        bar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        bar.setStyleSheet(f"QWidget#toolbar {{ background:{look.GROUND}; }}")
        row = QHBoxLayout(bar)
        row.setContentsMargins(12, 5, 12, 6)
        row.setSpacing(10)

        # Shared Obsidian Hairline workspace/view switcher so Classic List feels part of Space.
        nav = QFrame()
        nav.setObjectName("classic-nav")
        nav.setStyleSheet(
            f"QFrame#classic-nav {{ background: {look.CARD}; border: 1px solid {look.LINE};"
            f" border-radius: {look.RADIUS}px; }}"
        )
        nav_row = QHBoxLayout(nav)
        nav_row.setContentsMargins(3, 2, 3, 2)
        nav_row.setSpacing(2)
        self.classic_space_btn = QPushButton("◉ Space")
        self.classic_space_btn.setFont(look.ui_font(8.6))
        self.classic_space_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.classic_space_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.classic_space_btn.setToolTip("Switch to Canvas Space workspace")
        self.classic_space_btn.setStyleSheet(look.segment_qss(False, self.accent, pad="2px 9px"))
        self.classic_space_btn.clicked.connect(self.open_space_workspace)
        nav_row.addWidget(self.classic_space_btn)

        sep = QFrame()
        sep.setFixedSize(1, 14)
        sep.setStyleSheet(f"background: {look.LINE}; border: none;")
        nav_row.addWidget(sep)

        self.classic_view_btns: dict[str, QPushButton] = {}
        for key_name, label_txt in (("table", "Table"), ("board", "Board"), ("live", "Live")):
            btn = QPushButton(label_txt)
            btn.setFont(look.ui_font(8.6, bold=(key_name == self.view)))
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            btn.setToolTip(f"Show {label_txt} view")
            btn.setProperty("view_key", key_name)
            btn.clicked.connect(self._classic_view_clicked)
            nav_row.addWidget(btn)
            self.classic_view_btns[key_name] = btn
        row.addWidget(nav)

        self.hint = CutLabel(look.ui_font(8.5), look.DIM)  # in a narrow window it ends in dots
        self.hint.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
        self.hint.say(HINTS[self.view])
        row.addWidget(self.hint, 1)
        self.filter_box = FilterBox()
        self.filter_box.setObjectName("filter")
        self.filter_box.setFont(look.ui_font(9))
        self.filter_box.setPlaceholderText(FILTER_WORDS)
        self.filter_box.setClearButtonEnabled(True)
        words = self.filter_box.fontMetrics().horizontalAdvance(FILTER_WORDS)  # all of them seen, whatever the font
        self.filter_box.setMinimumWidth(words + 40)
        self.filter_box.setMaximumWidth(max(300, words + 40))
        self.filter_box.textChanged.connect(self.words_changed)
        self.filter_box.left.connect(self.back_to_board)
        row.addWidget(self.filter_box)
        self._sync_classic_view_btns()
        return bar

    def open_space_workspace(self) -> None:
        self.apply_workspace("canvas")

    def _classic_view_clicked(self) -> None:
        btn = self.sender()
        if isinstance(btn, QPushButton):
            key_name = str(btn.property("view_key") or "")
            if key_name:
                self.pick_view(key_name)

    def _sync_classic_view_btns(self) -> None:
        if not hasattr(self, "classic_view_btns"):
            return
        for key_name, btn in self.classic_view_btns.items():
            active = key_name == self.view
            btn.setFont(look.ui_font(8.6, bold=active))
            btn.setStyleSheet(look.segment_qss(active, self.accent, pad="2px 9px"))

    def rich_label(self) -> QLabel:
        made = text_label("", look.TEXT, 9.5)
        made.setTextFormat(Qt.TextFormat.RichText)
        return made

    def dock(self, title: str) -> QDockWidget:
        made = QDockWidget(title, self)
        made.setObjectName(f"dock-{title.lower()}")  # saveState keeps each panel by it
        made.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetMovable
                         | QDockWidget.DockWidgetFeature.DockWidgetFloatable
                         | QDockWidget.DockWidgetFeature.DockWidgetClosable)
        made.setFont(look.ui_font(9))
        made.setTitleBarWidget(DockHead(made))  # 52 px: the title, a count, float and close; Bit's room between
        inside = QWidget()  # the card under the head (its top Bit's floor: no room above it)
        inside.setObjectName("card")
        inside.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        inside.setStyleSheet(
            f"QWidget#card {{ background:{look.CARD}; border-left: 1px solid {look.LINE};"
            f" border-right: 1px solid {look.LINE}; border-bottom: 1px solid {look.LINE};"
            f" border-top: none; border-bottom-left-radius:{look.RADIUS}px;"
            f" border-bottom-right-radius:{look.RADIUS}px; }}"
        )
        box = QVBoxLayout(inside)
        box.setContentsMargins(12, 10, 12, 10)
        self.dock_boxes[title] = box
        if title == "Sessions":
            self.board = Bands(self.accent)
            self.board.set_motion(teamgraph.motion())
            self.table = Table(self.accent)
            self.table.set_motion(teamgraph.motion())
            self.last_hour = LiveHour(self.accent)  # Live: a lane for each open session
            self.last_hour.set_motion(teamgraph.motion())
            self.hours = HourFeed(self.last_hour, self)
            self.list_answers = ListAnswers(self)  # a question's answers are buttons in its row, its card, its lane
            for listed, again in ((self.board, self.board.show_again), (self.table, self.table.show_rows),
                                  (self.last_hour, self.last_hour.show_rows)):
                listed.asks, listed.given = self.list_answers.waiting, self.list_answers.option
                listed.answer.connect(self.list_answers.give)
                self.list_answers.changed.connect(again)
            self.table.wants = self.list_answers.wants
            turns = bitpet.weakly(self.inbox_turns)  # the table holds no window: closed, it goes at once
            self.table.questions = lambda: asked() if (asked := turns()) is not None else {}
            self.table.decided.connect(self.list_answers.decide)
            self.table.look_asked.connect(self.look_from_row)
            self.table.pressed.connect(self.row_card_away)
            self.list_answers.taken.connect(self.list_answered)
            self.list_answers.settled.connect(self.list_permitted)
            self.list_answers.failed.connect(self.list_answer_failed)
            self.sessions_shown = QStackedWidget()  # the board, the table, or Live
            for listed in (self.board, self.table, self.last_hour):
                self.sessions_shown.addWidget(listed)
            self.sessions_shown.setCurrentWidget(self.shown_now())  # the Table, unless another was asked for
            box.setContentsMargins(0, 0, 0, 0)
            box.addWidget(self.sessions_shown)
        elif title == "Projects":
            self.rail = Rail(self.accent)
            box.setContentsMargins(6, 0, 0, 0)
            box.addWidget(self.rail)
        elif title == "Tokens":
            self.token_panel = TokensPanel(self.accent)
            box.setContentsMargins(6, 0, 0, 0)
            box.addWidget(self.token_panel)
            inside.setMinimumHeight(TOKENS_ROOM)  # and at most that under Projects (fit_tokens)
            made.titleBarWidget().set_count(self.token_panel.count)  # 'counting…' till the first count
        elif title == "Teams":
            self.teams = TeamsSpace(self.accent)
            for listed in (self.board, self.table, self.last_hour):
                listed.tint_of_team = self.teams.space.tint  # a team has one colour everywhere
                self.teams.told.connect(listed.tell_of)  # a message between two of its faces
            box.setContentsMargins(10, 2, 8, 0)
            box.addWidget(self.teams)
        elif title == "Preview":
            self.drawer = Drawer(self.accent)
            box.setContentsMargins(12, 10, 6, 0)
            box.addWidget(self.drawer)
        made.setWidget(inside)
        return made

    def build_menus(self) -> None:
        """A menu a group of the dashboard's keys, every key in it: the ones done here, and the ones
        it does not (greyed, saying why). Views also picks what the Sessions panel shows (Board, Table, Live, at
        its top), and Panels brings closed panels back."""
        bar = self.menus
        bar.setFont(look.ui_font(9.5))
        self.actions_by_key: dict[str, QAction] = {}
        doing = {"?": self.show_keys, "q": self.quit_key, "T": self.teams_key, "/": self.find_words,
                 "1": self.only_open, "2": self.only_waiting, "3": self.only_continue, "l": self.toggle_live,
                 "Space": self.toggle, "a": self.toggle_all, "e": self.expand, "E": self.fold_teams, "x": self.hide,
                 "X": self.toggle_hidden, "f": self.pin, "Tab": self.switch_focus, "Esc": self.back,
                 "Enter": self.open_key, "m": self.cycle_mode, "j": self.next_waiting,
                 "h": self.handover_key, "r": self.rename_key, "p": self.prompt_key,
                 "B": self.background_key, ",": self.settings_key,
                 "A": self.accounts_key, "w": self.save_workspace_key, "o": self.open_workspace_key,
                 "n": self.new_sessions_key, "s": self.start_key, "g": self.goal_key, "d": self.remove_key,
                 "H": self.member_handover_key, "c": self.continue_key, "u": self.stats_key,
                 "W": self.wrapped_key, "y": self.away.key, "b": self.bit_key, "Del": self.delete_team_key}
        self.menus_by_group = {}
        for group, keys in WINDOW_KEYS:
            menu = bar.addMenu(MENUS.get(group, group))
            self.menus_by_group[group] = menu
            menu.setToolTipsVisible(True)
            for key, _action, words in keys:
                made = QAction((MENU_WORDS.get(key) or commands.short(words)).replace("&", "&&"), self)
                made.setShortcuts(sequences(key))
                made.setAutoRepeat(False)  # held down it comes again by itself: never the second press x, d and h wait for
                made.setShortcutContext(Qt.ShortcutContext.WindowShortcut)
                said = words if key in HERE else f"{words}. {done_where(key)}"
                made.setToolTip(said)
                made.setStatusTip(said)
                made.setData(key)
                made.setEnabled(key in HERE)
                if key in doing:
                    made.triggered.connect(doing[key])
                menu.addAction(made)
                self.addAction(made)  # the key works with the menu closed
                self.actions_by_key[key] = made
        views = self.menus_by_group["Views"]
        first = next(iter(views.actions()), None)  # the views go above its keys
        self.view_group = QActionGroup(self)  # one checked: the view shown
        self.view_actions: dict[str, QAction] = {}
        for name, words in VIEWS:
            made = QAction(words, self)
            made.setCheckable(True)
            made.setChecked(name == self.view)
            made.setToolTip(VIEW_TIPS[name])
            made.setStatusTip(VIEW_TIPS[name])
            made.setData(name)
            self.view_group.addAction(made)
            views.insertAction(first, made)
            self.view_actions[name] = made
        views.insertSeparator(first)
        self.view_group.triggered.connect(self.view_picked)
        views.addSeparator()
        self.workspace_group = QActionGroup(self)
        self.workspace_actions: dict[str, QAction] = {}
        for mode_id, mode_label, mode_tip in (
            ("canvas", "Canvas Space", "Full-screen Session Space with floating frosted-glass HUDs"),
            ("classic", "Classic Panels", "Classic 5-panel dock layout (Projects, Sessions, Teams, Preview, Tokens)"),
        ):
            ws_act = QAction(mode_label, self)
            ws_act.setCheckable(True)
            ws_act.setChecked(mode_id == self.workspace_mode)
            ws_act.setToolTip(mode_tip)
            ws_act.setStatusTip(mode_tip)
            ws_act.setData(mode_id)
            self.workspace_group.addAction(ws_act)
            views.addAction(ws_act)
            self.workspace_actions[mode_id] = ws_act
        self.workspace_group.triggered.connect(self.workspace_picked)
        # Quick workspace shortcuts: v (Space <-> List in Canvas), [ (collapse left Projects/Tokens)
        act_toggle_mode = QAction("Space, or the view behind it", self)
        act_toggle_mode.setShortcut(Qt.Key.Key_V)
        act_toggle_mode.setShortcutContext(Qt.ShortcutContext.WindowShortcut)
        act_toggle_mode.triggered.connect(self.toggle_canvas_mode)
        self.addAction(act_toggle_mode)
        act_toggle_rail = QAction("Collapse left sidebar", self)
        act_toggle_rail.setShortcut(Qt.Key.Key_BracketLeft)
        act_toggle_rail.setShortcutContext(Qt.ShortcutContext.WindowShortcut)
        act_toggle_rail.triggered.connect(self.toggle_left_rail)
        self.addAction(act_toggle_rail)
        views.addSeparator()
        self.motion = teamgraph.MotionMenu(self, views.addMenu("Reduce motion"))
        self.motion.changed.connect(self.motion_changed)
        settings = self.menus_by_group["Settings and the rest"]
        settings.addSeparator()
        cleaning = QAction(CLEAN_UP, self)
        cleaning.setToolTip(CLEAN_UP_DEMO if self.demo else CLEAN_UP_TIP)
        cleaning.setStatusTip(cleaning.toolTip())
        cleaning.setEnabled(not self.demo)  # it reads and moves what is on the disk
        cleaning.triggered.connect(self.clean_up)
        settings.addAction(cleaning)
        self.waking = QAction(WAKING, self)
        self.waking.setCheckable(True)
        self.waking.setChecked(wakehook.enabled())
        self.waking.setToolTip(WAKING_TIP)
        self.waking.setStatusTip(WAKING_TIP)
        self.waking.triggered.connect(self.set_waking)
        settings.addAction(self.waking)
        self.away_action = QAction(awaycard.TITLE, self)
        self.away_action.setCheckable(True)
        self.away_action.setChecked(awaysum.on())
        self.away_action.setToolTip(AWAY_TIP)
        self.away_action.setStatusTip(AWAY_TIP)
        self.away_action.triggered.connect(self.away.switch)
        settings.addAction(self.away_action)
        self.listing = QAction(LISTING, self)
        self.listing.setCheckable(True)
        self.listing.setChecked(inbox.questions_listed())
        self.listing.setToolTip(LISTING_TIP)
        self.listing.setStatusTip(LISTING_TIP)
        self.listing.triggered.connect(self.list_questions)
        settings.addAction(self.listing)
        self.permitting = QAction(permitswitch.SWITCH, self)
        self.permitting.setCheckable(True)
        self.permitting.setChecked(not self.demo and asking.permits_on())
        self.permitting.setEnabled(not self.demo)
        self.permitting.setToolTip(permitswitch.DEMO if self.demo else permitswitch.TIP)
        self.permitting.setStatusTip(self.permitting.toolTip())
        self.permitting.triggered.connect(self.set_permitting)
        settings.addAction(self.permitting)
        self.specials = QAction(SPECIALS, self)
        self.specials.setCheckable(True)
        self.specials.setChecked(flowing.specials_on())
        self.specials.setToolTip(SPECIALS_TIP)
        self.specials.setStatusTip(SPECIALS_TIP)
        self.specials.triggered.connect(self.set_specials)
        settings.addAction(self.specials)
        self.names_action = QAction(PEEK_NAMES, self)
        self.names_action.setCheckable(True)
        self.names_action.setChecked(peeknews.names_on())
        self.names_action.setToolTip(PEEK_NAMES_TIP)
        self.names_action.setStatusTip(PEEK_NAMES_TIP)
        self.names_action.triggered.connect(self.set_names)
        settings.addAction(self.names_action)
        coming = settings.addMenu(WRAPPED_DAY)
        coming.setToolTip(WRAPPED_DAY_TIP)
        self.wrapped_days = QActionGroup(self)
        for day in (*range(7), None):
            if day is None:
                coming.addSeparator()
            one = QAction(wrapday.NOT if day is None else f"On {wrapstory.DAYS[day]}s", self)
            one.setCheckable(True)
            one.setData(day)
            self.wrapped_days.addAction(one)
            coming.addAction(one)
        self.wrapped_days.triggered.connect(self.wrapped_day_picked)  # no lambda: it would hold a closed window
        coming.aboutToShow.connect(self.check_wrapped_day)
        shortcut = QAction(SHORTCUT, self)
        windows = shortcut_offered()
        shortcut.setToolTip(SHORTCUT_TIP if windows and not self.demo else
                            SHORTCUT_DEMO if windows else SHORTCUT_ELSEWHERE)
        shortcut.setStatusTip(shortcut.toolTip())
        shortcut.setEnabled(windows and not self.demo)  # it writes to the desktop
        shortcut.triggered.connect(self.make_shortcut)
        settings.addAction(shortcut)
        panels = bar.addMenu("&Panels")
        for dock in self.docks.values():
            panels.addAction(dock.toggleViewAction())
        panels.addSeparator()
        reset = QAction("Put the panels back", self)
        reset.triggered.connect(self.reset_layout)
        panels.addAction(reset)
        helping = bar.addMenu("&Help")
        finding = QAction("Find a command…", self)
        finding.setShortcut(QKeySequence(commandbar.KEY))
        finding.setShortcutContext(Qt.ShortcutContext.WindowShortcut)
        finding.triggered.connect(self.open_commands)
        helping.addAction(finding)
        self.addAction(finding)
        self.command_bar = commandbar.CommandBar(self, self.accent)
        self.command_bar.chosen.connect(self.palette_chose)
        keys = QAction("All keys…", self)
        keys.triggered.connect(self.show_keys)
        helping.addAction(keys)
        quick_tour = QAction("Quick Tour…", self)
        quick_tour.setToolTip("Five short cards: Space, a session, teams, keys and Tabmancer")
        quick_tour.triggered.connect(self.start_tour)
        helping.addAction(quick_tour)
        check_upd = QAction("Check for updates…", self)
        check_upd.setToolTip("Ask PyPI right now whether a newer tabmancer release is available")
        check_upd.triggered.connect(self.check_updates_now)
        helping.addAction(check_upd)
        self.update_action = check_upd
        helping.addSeparator()
        about = QAction(f"tabmancer {__version__}", self)
        about.setEnabled(False)
        helping.addAction(about)

    # --- reading ----------------------------------------------------------------------------------

    def read_now(self, others: bool = False) -> bool:
        """Read again, the other CLIs' sessions too (others); whether that began: not while a reading is under way."""
        began = not self.waiting
        if began and others:
            self.store.due.pop("others", None)  # due now
        self.poll()
        return began

    def poll(self) -> None:
        """Read the dashboard on a thread of its own (one read at a time): the window never waits on it."""
        if self.waiting:
            return
        self.waiting = True
        self.store.acts = self.engine.state.acts  # acting, it records the plan limits it reads (read_limits)
        self.reader = threading.Thread(target=read_store, args=(self.store, self.relay), daemon=True,
                                       name="tabmancer-main")
        self.reader.start()

    def settle(self, seconds: float = 10) -> None:
        """Wait for a read under way (on closing, and in tests before what it reads goes)."""
        for thread in (self.reader, self.indexer, self.looker):
            if thread is not None:
                thread.join(seconds)
        self.away.settle(seconds)
        self.hours.settle(seconds)
        self.opener.settle(seconds)
        self.renamer.settle(seconds)
        self.jobs.settle(seconds)
        self.signin.settle(seconds)
        self.asker.settle(seconds)
        self.raisedesk.settle(seconds)
        self.front.settle(seconds)
        for shown in [*self.findChildren(StatsDialog), *self.findChildren(WrappedDialog)]:
            shown.worker.settle(seconds)  # u's and W's counting, on threads of their own
        deadline = time.monotonic() + seconds  # s's summaries, written into the config folder: all in seconds
        for thread in list(self.summarizer.workers):
            thread.join(max(0.0, deadline - time.monotonic()))

    def take_early(self, store: DashboardStore, snap: DashSnapshot) -> None:
        """The first reading's quick part (the list and its teams): shown, the tokens and limits still being read."""
        self.take(store, snap, False, "", more=True)

    def take(self, store: DashboardStore, snap: DashSnapshot | None, first: bool, error: str,
             more: bool = False) -> None:
        self.waiting = more  # more: the same read goes on (take_early), no other one begun meanwhile
        if error or snap is None:
            self.info.setText(f"Could not read the sessions: {error}")
            self.info.setStyleSheet(f"color:{look.AMBER}; background:transparent;")
            if self.loading is not None:
                self.loading.failed(error)  # why, and Try again; never waiting on for nothing
            return
        if self.remark is not None:  # read before the window changed the marks: as they are now (the file
            now = marks.Marks.read(tries=1)  # held or unreadable now: as this window saved them; no wait here)
            snap, self.remark = snap.with_marks(now if now is not None else self.remark), None
        starting, before, self.snap, self.agy_first = self.snap is None, self.snap, snap, first
        facemarks.meet(snap.team_states.values(), keep=not self.demo)
        self.inbox.seen = self.workspace_mode == "canvas"
        self.inbox.refresh(snap)
        noted = self.note_calls()
        self.pet.set_wanting(self.wanting())
        self.tell_sign()
        if starting:  # the ones open at the last shutdown come ticked, as in the terminal dashboard
            if self.loading is not None:
                self.loading.list_read()
            self.selected = VM.preselect(snap.sessions, snap.open_at_shutdown, lambda s: s.session_id in snap.hidden)
            self.preselected = set(self.selected)
        listed = snap.sessions.keys()
        self.selected, self.preselected = self.selected & listed, self.preselected & listed
        down = self.newly_down(before, snap)
        self.front.live(snap)  # what changed is said and lit, one open after all unticked (Engine.live)
        for session_id in () if starting else noted:
            self.note_calls_bit(session_id)
        asked = bitpet.questions(snap.sessions.values(), snap.hidden)
        self.tell_bit()
        new = self.pet.set_questions(asked, {s.session_id for s in snap.sessions.values() if s.exit is Exit.RUNNING},
                                     self.spot_of)
        self.engine.limit_seen(s for s in map(snap.sessions.get, down) if VM.at_limit(s))
        for session_id in down:
            self.pet.stopped(partial(self.spot_of, session_id), session_id)
            if self.peek is not None:
                self.peek.stopped(snap.sessions[session_id])
        if new:
            self.free_bit()
            words = self.front.question_of(new[0]) if len(new) == 1 else f"{len(asked)} are asking you"
            if (self.pet.speech or ("",))[0] != words:  # not said yet: the note of one that was at work says it
                self.say(words, 10, kind=bitsays.NEEDS, spoken=self.spoken_of(new if len(new) == 1 else asked))
        if snap.limits_read != self.limits_read:  # a new plan reading: Bit on a limit filling up, every agy model out
            self.limits_read = snap.limits_read
            self.engine.usage(snap.limits, snap.agy_bar)
        self.show_top()
        if starting and self.demo and self._tour is None:
            self.say(DEMO_HELLO, 15)
        elif starting and self.preselected:
            self.say(VM.shutdown_hello(len(self.preselected)), 6, kind=bitsays.TIPS)
        elif not self.said_timer.isActive():
            self.show_bit()
        if starting and (unread := unreadable_words()):  # as the terminal says it once its list is up; after the hello
            self.front.show_bit(alerts.Bit("say", unread, tone="amber", seconds=15))
        elif starting and not (self.demo or self.preselected) and self.engine.state.acts and (off := clis.off_words()):
            self.front.put(alerts.Bit("say", off, seconds=15), bitsays.TIPS)
        if starting and self.engine.state.acts:
            self.front.start_wrapped()  # after Bit's hello: the word on the week
        came_up = self.opener.seen(snap.sessions)  # opened from here a while ago, and never showed open?
        if came_up is not None:
            self.say_note(came_up.words, came_up.seconds or 4, came_up.severity)
        self.refilter()
        self.hours.refresh(snap, self.engine.state.acts and not self.demo)
        self.away.refresh(snap)
        self.open_asked()
        self.pick_new_team()
        if starting:
            self.loaded()
        if len(self.words.strip()) >= search.SHORTEST:
            self.index_words()  # what the sessions said since
        if not more and self.timer.isActive():
            frame.collector().loaded()
            frame.collector().quiet(self.moment())

    def newly_down(self, before: DashSnapshot | None, snap: DashSnapshot) -> list[str]:
        """The sessions Bit goes to look at, worried: each that lost its connection since, and of those stopped at a usage
        limit the first, once a limit (Engine.limit_news)."""
        if before is None:
            return []
        down = [snap.sessions[sid] for sid in bitpet.stopped(before.sessions, snap.sessions, snap.hidden)]
        news = self.engine.limit_news(s for s in down if VM.at_limit(s))
        return [s.session_id for s in down if s.session_id in news or not VM.at_limit(s)]

    def moment(self) -> int:
        """For what holds the window up a moment (frame.Collector): out of sight, or behind another window or untouched for half
        a minute and nothing in it moves (a touch is told once in touch.REST_MS)."""
        if self.isMinimized() or not self.isVisible():
            return frame.QUIET
        if self.touch_is_near():
            return frame.BUSY
        moves = self.loading is not None or self.teams.space.frames.isActive() or self.pet.life.moving() or QApplication.activeModalWidget() is not None
        return frame.ALONE if moves else frame.QUIET

    def touch_is_near(self) -> bool:
        """It or a dialog of it is in front, and somebody was at it lately."""
        return QApplication.activeWindow() is not None and time.monotonic() - self.away.last_touch <= touch.REST_MS / 1000 + 30

    def reading_told(self, step: str, done: int, of: int, read: Read | None = None) -> None:
        """The first reading under way (DashboardStore.progress): in Loading and in the top bar."""
        if self.loading is None or self.snap is not None:  # over with the first reading
            return
        self.loading.told(step, done, of, read)
        self.info.setText(f"Reading your sessions…  {transcripts_words(done, of)}" if of else "Reading your sessions…")
        self.info.setStyleSheet(f"color:{look.MUTED}; background:transparent;")

    def loaded(self) -> None:
        """The first reading in and shown: the window is yours; Loading brings Bit down and goes by itself."""
        loading = self.loading
        if loading is None:
            return
        self.nothing_yet = self.snap is not None and not self.snap.sessions
        if self.nothing_yet and self.workspace_mode == "canvas":
            self.pet.wait_on(self.canvas.bottom_hud, 0.5)  # beside New Session
        loading.list_shown()

    def bit_landed(self) -> None:
        """Bit on its floor, the first reading's flight over (or none flown): the window's own from here, with
        what it had to say meanwhile."""
        if self.closed:
            return
        self.pet.give_back("loading")
        if self.said_timer.isActive():
            self.said_timer.start()  # its words from now on, as long as they were to stay
        if self.nothing_yet:
            self.say(NOTHING_YET, 20)
        if self.new_here is not None or self._pending_update is not None:
            self.next_card()

    def loading_over(self) -> None:
        if self.loading is not None:
            self.loading.deleteLater()
            self.loading = None

    # --- narrowing --------------------------------------------------------------------------------

    def shown(self) -> list[Session]:
        """The sessions shown: the terminal dashboard's list over the same filters (the open ones alone,
        by what they do, in the live view; in Space, where Live is not in sight, all of them)."""
        snap = self.snap
        if snap is None:
            return []
        return VM.visible(snap.sessions.values(), lambda s: s.session_id in snap.hidden, show_hidden=self.show_hidden,
                          text=self.words, said_in=self.said_in, project=self.project, card=self.card,
                          live=self.view == "live" and not self.in_canvas_space())

    def said_in(self) -> set[str]:
        if self.finder is None or self.snap is None:
            return set()
        return self.finder.said_in(self.words, self.snap.sessions.keys())

    def narrowed(self) -> bool:
        return self.project != VM.ALL_PROJECTS or self.card is not None or bool(self.words.strip())

    def _sync_list_widget(self, shown: list[Session] | None = None) -> None:
        snap = self.snap
        if snap is None:
            return
        self._list_dirty = False
        rows = self.shown() if shown is None else shown
        if self.view == "board":
            self.board.set(snap, rows, self.card, self.selected)
        elif self.view == "live":
            self.last_hour.set(snap, rows, self.selected)
        else:
            self.listing = True  # the Table's own pick, if it changes, is not yours (focus_picked)
            try:
                self.table.set(snap, rows, self.selected)
            finally:
                self.listing = False

    def _on_canvas_mode_changed(self, mode: str) -> None:
        self.canvas.layout_huds()
        self.drawer.set_in_space(self.in_canvas_space())
        self.show_pills()
        if self.view == "live" and self.snap is not None:  # Live lists the open ones alone, Space has them all
            shown = self.shown()
            self.teams.space.set_search_matches({s.session_id for s in shown} if self.words.strip() else None)
            self.count_heads(shown)
        before, self.canvas_was = self.canvas_was, mode
        if mode == "space" and before == "list" and self.snap is not None and (row := self.picked_in_list()):
            self.row_to_space(row)
            self.show_pick(self.picked_now() or row)
            return
        if mode == "list" and self._list_dirty:
            self._sync_list_widget()
        if mode == "list":
            head = self.picked_in_space()
            if head and head != self.picked_in_list():
                self.reveal(head)  # the List moved its row by itself meanwhile
            self.board.mean("")  # its card is in sight now, picked: the keys are about that
        if self.drawer.key:
            self.show_pick(self.drawer.key)

    def refilter(self) -> None:
        snap = self.snap
        if snap is None:
            return
        shown = self.shown()
        self.rail.set(snap, self.project, self.show_hidden)
        self.teams.set(snap)  # first: it gives the teams their colours, which the list and Tokens wear too
        self.tell_strangers()
        if self.workspace_mode == "canvas" and self.canvas.mode == "space":
            self._list_dirty = True
        else:
            self._sync_list_widget(shown)
        self.token_panel.set(snap, self.project, self.rail.project_name(self.project), self.teams.space.tints)
        self.teams.space.set_search_matches({s.session_id for s in shown} if self.words.strip() else None)
        self.count_heads(shown)
        if self.workspace_mode == "canvas" and not self.canvas.preview_open:
            self._drawer_dirty = True
        else:
            self._drawer_dirty = False
            open_talk = self.drawer.key if self.teams.space.talk_open else None  # it stays till another is picked
            self.show_pick(open_talk or self.picked_now())
        self.show_pills()

    def count_heads(self, shown: list[Session] | None = None) -> None:
        """The counts in the panels' heads: the sessions listed (how many of them are open), the projects."""
        shown = self.shown() if shown is None else shown
        if self.workspace_mode != "canvas":
            running = sum(1 for session in shown if session.exit is Exit.RUNNING)
            self.docks["Sessions"].titleBarWidget().set_count(f"{running} open · {len(shown)}" if shown else "")
            projects = sum(1 for row in self.rail.projects.rows if row.key != VM.ALL_PROJECTS)
            self.docks["Projects"].titleBarWidget().set_count(str(projects) if projects else "")
            self.docks["Tokens"].titleBarWidget().set_count(self.token_panel.count)  # 'today 1.4B'
            self.docks["Teams"].titleBarWidget().set_count(self.teams.count_words())  # '6 teams · 4 lone'
        self.sync_canvas_hud(shown)

    def picked_now(self) -> str:
        """What the keys, the Preview and the menus are about, in the drawer's words ('' for nothing): the card or row
        picked in the view shown, or, in Space, the head picked there."""
        return self.picked_in_space() if self.in_canvas_space() else self.picked_in_list()

    def picked_in_list(self) -> str:
        if self._list_dirty:
            self._sync_list_widget()
        if self.view == "board":
            return self.board.meant()
        return drawer_key((self.last_hour if self.view == "live" else self.table).pick or "")

    def picked_in_space(self) -> str:
        """The head with the ring round it (one never started: its team), else the session whose head was picked and
        went by itself (never its whole team instead), else the team in focus, else what the open Preview shows. Never
        the List's own row: it is not in sight, and it moves by itself as the List is narrowed or folded."""
        space = self.teams.space
        if space.talk_open and self.canvas.preview_open:
            return self.drawer.key or ""
        head = space.space.nodes.get(space.chosen) if space.chosen else None
        if head is not None and (head.session or head.team):
            return head.session or VM.TEAM_CARD + head.team
        if space.left:
            return space.left
        if space.focused is not None and self.snap is not None and space.focused in self.snap.team_states:
            return VM.TEAM_CARD + space.focused
        return (self.drawer.key or "") if self.canvas.preview_open else ""

    def pick_in_space(self, session: str) -> None:
        """Space's own pick put on this session's head ('' or one without a head there: on none)."""
        space = self.teams.space
        space.left = ""
        head = next((n for n in space.space.alive() if session and n.session == session), None)
        if head is None and session and space.focused is not None:
            space.focus(None)  # not the team in focus either
        if space.chosen != (head.key if head is not None else None):
            space.chosen = head.key if head is not None else None
            space.redraw()

    def row_to_space(self, key: str) -> None:
        """From the List to Space with this row picked: its head has the ring there (a team's row: the team in
        focus). The view stays as it is when that is in sight, and else moves only as far as it must."""
        space = self.teams.space
        if key.startswith(VM.TEAM_CARD):
            team = key[len(VM.TEAM_CARD):]
            heads = [n for n in space.space.alive() if n.team == team]
            space.chosen, space.left = None, ""
            if heads and space.focused != team and space.in_view(heads):
                space.focused, space.fitting = team, False
                space.redraw()
            elif space.focused != team:
                space.focus(team if heads else None)
            return
        self.pick_in_space(key)  # with no head there: on none, and every team in view
        head = space.space.nodes.get(space.chosen) if space.chosen else None
        if head is None:
            return
        if space.focused is not None and space.focused != head.team:
            if space.in_view([head]):
                space.focused, space.fitting = None, False
            else:
                space.focus(None)
        elif not space.in_view([head]):
            space.keep_in_sight(head)
        space.redraw()

    def on_unstarted(self, team: str) -> bool:
        """The ring in Space is on a member of this team that never started: it has no session to pick."""
        space = self.teams.space
        head = space.space.nodes.get(space.chosen) if space.chosen else None
        return head is not None and not head.session and head.team == team

    def reveal(self, key: str) -> bool:
        """A session's card or row (or its team's) picked and in view, in the view shown."""
        if self._list_dirty:
            self._sync_list_widget()
        return self.board.reveal(key) if self.view == "board" else self.shown_now().show_key(key)

    def shown_now(self) -> Bands | Table | LiveHour:
        return {"board": self.board, "live": self.last_hour}.get(self.view, self.table)

    def bit_in_live(self, here: bool) -> None:
        """There is one Bit: while it tells in Live what you missed, it is nowhere else; then it comes from there."""
        if here:
            self.pet.lend("live")
        else:
            box = self.last_hour.bit_stood
            self.pet.give_back("live", self.mapFromGlobal(self.last_hour.viewport().mapToGlobal(box.center())) if box.isValid() else None)

    def view_picked(self, action: QAction) -> None:
        """Views ▸ Board, Table or Live."""
        self.pick_view(str(action.data()))

    def behind(self) -> str:
        """The view that stands behind Space, or is shown now, as it is called in a sentence."""
        return IN_WORDS[self.view]

    def pick_view(self, name: str) -> None:
        """A view picked (the Views menu, Ctrl+K, `tabmancer live` at the door): the live one goes back, on l,
        to the one shown before it."""
        if name == "live" and self.view != "live":
            self.before_live = self.view
        if name == self.view and self.in_canvas_space():  # it is behind Space
            self.canvas.set_mode("list")
            self.shown_now().setFocus()
        self.set_view(name)

    def toggle_live(self) -> None:
        """l: the live view, and l again goes back to the view before it."""
        if self.view == "live" and self.in_canvas_space():
            self.pick_view("live")
        elif self.view == "live":
            self.set_view(self.before_live)
        else:
            self.before_live = self.view
            self.set_view("live")

    def set_view(self, name: str) -> None:
        """What the Sessions panel shows: the board, the table or the live view; the pick goes with it."""
        if name == self.view:
            return
        picked = self.picked_now()
        self.row_card_away()
        self.view = name
        self.view_actions[name].setChecked(True)
        if hasattr(self, "canvas"):
            self.canvas.set_list_view(name)
        self._sync_classic_view_btns()
        self.hint.say(HINTS[name])
        self.sessions_shown.setCurrentWidget(self.shown_now())
        self.refilter()
        if picked:
            self.reveal(picked)
        if self.workspace_mode == "canvas":
            self.canvas.set_mode("list")
        else:
            dock = self.docks["Sessions"]
            dock.show()
            dock.raise_()
        self.shown_now().setFocus()

    def list_moved(self, key: str) -> None:
        """Another card or row picked in the List: the Preview follows; not in Space, where it is about the head."""
        self.show_pick(self.picked_now() if self.in_canvas_space() else key)

    def show_pick(self, key: str) -> None:
        """The card picked on the board, in the drawer; the filter's words where they were said in it."""
        found = None
        words = self.words.strip()
        if key and len(words) >= search.SHORTEST and self.index is not None and key in self.said_in():
            found = self.index.snippet(key, words, width=2 * ROOM)
        why = {button: self.why_not(button) for button, _, _ in (*BUTTONS, *TEAM_BUTTONS)}
        why["r"] = self.why_not("r")
        self.drawer.set_in_space(self.in_canvas_space())
        self.drawer.ticked = frozenset(self.ticks(opening=True))  # what its Enter opens
        self.drawer.marked = frozenset(self.ticks())  # what its Pin and Hide are for
        self.drawer.set(self.snap, key or None, found, why)
        self.teams.space.show_talk_open(spacetalk.pairs_of_talk(key) if key.startswith(spacetalk.TALK_CARD) else ())
        extras: list[tuple[str, str, str]] = []
        session = self.snap.sessions.get(key) if self.snap is not None and key else None
        if session is not None:
            if session.cli == "claude" and session.status is not Status.RUNNING and len(accounts.claude_folders()) >= 2:
                extras.append(("resume_account", "Resume on account…", "Go on with this session on another of your Claude accounts"))
            cross_target = "agy" if session.cli == "claude" else "claude" if session.cli == "agy" else ""
            if cross_target and cross_target in clis.enabled() and clis.installed(cross_target) and self.why_not("h") is None:
                lbl = clis.CLIS[cross_target].label
                extras.append((f"handover_cli:{cross_target}", f"Hand over to {lbl}",
                               f"Write a handover from the transcript and continue in {lbl}"))
            woken = self.wake_offer(key)
            if woken is not None:
                extras.insert(0, ("wake", woken.label if not woken.why else f"{woken.label} (not now)", woken.tip))
        self.drawer.set_extra_actions(extras)
        if self.workspace_mode == "canvas" and self.canvas.preview_open:
            self._sync_right_hud(key or "")  # another picked in the list: the reply goes to that one; none: to nobody

    def _drawer_extra_action(self, action_id: str) -> None:
        snap = self.snap
        picked = self.picked_now()
        session = snap.sessions.get(picked) if snap is not None and picked else None
        if session is None:
            return
        if action_id.startswith("handover_cli:"):
            self.handover_to_cli(session, action_id.partition(":")[2])
            return
        if action_id == "wake":
            self.wake_member(session.session_id)
            return
        if action_id == "resume_account":
            profiles = accounts.claude_folders()
            if len(profiles) < 2:
                return
            menu = actmenu.Menu(self)
            self.account_acts(menu, session, profiles)
            menu.popup(QCursor.pos())

    def account_acts(self, menu: actmenu.Menu, session: Session, profiles: list[accounts.ClaudeProfile]) -> None:
        for prof in profiles:
            own, name = session.account.casefold() == prof.name.casefold(), accountwords.folder_name(prof)
            menu.act(f"{actmenu.TICKED if own else ''}{name[0].upper()}{name[1:]}", partial(self.resume_on_account, session, prof),
                     tip=actions.resume_account_warning(session, prof) or "")

    def _double_click_open(self, key: str) -> None:
        """Double-clicking a session card/row opens or focuses that specific item directly."""
        snap = self.snap
        if snap is None or not key:
            return
        if key.startswith(VM.TEAM_CARD):
            team = key[len(VM.TEAM_CARD):]
            state = snap.team_states.get(team)
            if (self.workspace_mode == "canvas" and state is not None
                    and not VM.members_open(state, snap.sessions)
                    and actions.start_team(state.team, self.members_now(state), self.front.recent()).launches):
                self.front.start_team(state.team, self.members_now(state))
            else:
                self.show_teams()
                self.teams.space.focus(team)
            return
        session = snap.sessions.get(key)
        if session is None:
            return
        if session.status is Status.RUNNING:
            self.opener.go_to(session)
        else:
            warn = actions.resume_account_warning(session)
            if warn:
                self.say_note(warn, 8, "warning")
            self.opener.open([session], snap)
        if self.workspace_mode == "canvas" and self.canvas.preview_open:
            self._sync_right_hud(key)

    def why_not(self, key: str) -> str | None:
        """None when this window does the key on what is picked; else why its button is greyed."""
        action = self.actions_by_key.get(key)
        if action is None or not action.isEnabled():
            return done_where(key)
        return None

    def run_key(self, key: str) -> None:
        """A drawer's button: the window's own action for its key, as the menu runs it."""
        action = self.actions_by_key.get(key)
        if action is None or not action.isEnabled():
            return
        if key == "Enter" and self.picked_team() is None:
            action.trigger()  # the drawer's says how many it opens: all the ticked
        else:
            self.as_picked(action.trigger)

    def as_picked(self, act: Callable[[], object]) -> None:
        """Done to the one picked, whose name the button or the menu stands under, wherever the keys are."""
        was, self.for_pick = self.for_pick, True
        try:
            act()
        finally:
            self.for_pick = was

    def ticks(self, opening: bool = False) -> set[str]:
        """The ticked sessions that what is done now is for. None in Space, where no tick is seen, and in
        Live only of those it lists (not the closed ones ticked after a restart); from a row's menu
        or a button under its name, only when that row is one of them. Those tabmancer ticked by itself after a
        restart are there to be opened: until you tick one, they count for Enter alone (opening)."""
        if self.in_canvas_space() or not (self.ticked_by_you or opening and not self.for_pick):
            return set()
        ticked = self.selected & set(self.last_hour.keys) if self.view == "live" else self.selected
        if self.for_pick:
            own = self.tick_ids(self.picked_now())
            return ticked if own and own <= ticked else set()
        return ticked

    def ticked_menu(self) -> int:
        """How many ticked sessions the picked row's menu is for; 0: for that row alone."""
        was, self.for_pick = self.for_pick, True
        ticks, self.for_pick = self.ticks(), was
        return len(ticks) if ticks > self.tick_ids(self.picked_now()) else 0

    def pick_menu(self, at: QPoint) -> None:
        """A card or a row right-clicked (picked by it), or the menu key: the drawer's buttons for it as a
        menu at this place, each with its key, greyed as there and saying why. On one of several ticked rows it is
        for all of those, and says how many."""
        if self._drawer_dirty:  # read again while the Preview was closed: the drawer is as it was before that
            self._drawer_dirty = False
            self.show_pick(self.picked_now())
        many = self.ticked_menu()
        offered = self.drawer.offered_ticked(self.snap) if many and self.snap is not None else self.drawer.alone
        if not offered:
            return
        if self.popup is not None:
            self.popup.close()
        menu, snap, picked = actmenu.Menu(self), self.snap, self.picked_now()
        session = snap.sessions.get(picked) if snap is not None and picked else None
        heading = self.menu_heading(picked, session)
        if many:
            heading = replace(heading, words=TICKED_MENU.format(many), says=f"{heading.words} and {many - 1} more", ink=look.QUIET)
            session = None  # what only one can be asked is left out
        menu.head(heading, heading.words if many else self.pick_name())
        actmenu.keyed(menu, offered, self.menu_why, team=not many and picked.startswith(VM.TEAM_CARD))
        if not many and picked.startswith(VM.TEAM_CARD):
            self.colour_acts(menu, picked.removeprefix(VM.TEAM_CARD))
        if session is not None:
            self.job_acts(menu, session)
            if team := member_ids(snap.team_states).get(session.session_id, ("", ""))[0]:
                self.colour_acts(menu, team, "Team's colour")
        if session is not None and session.cli == "claude" and session.status is not Status.RUNNING:
            profiles = accounts.claude_folders()
            if len(profiles) >= 2:
                self.account_acts(menu.sub("Resume on account", "resume"), session, profiles)
        if session is not None:
            cross_target = "agy" if session.cli == "claude" else "claude" if session.cli == "agy" else ""
            if cross_target and cross_target in clis.enabled() and clis.installed(cross_target):
                label = clis.CLIS[cross_target].label
                menu.act(f"Hand over to {label}", partial(self.handover_to_cli, session, cross_target), lines="handover",
                         why=self.why_not("h"), tip=f"Write a handover from the transcript and continue in {label}")
        menu.triggered.connect(self.menu_chose)
        menu.aboutToHide.connect(self.popup_gone)  # at once, not when it is deleted later
        self.popup = menu
        menu.popup(at)

    def colour_acts(self, menu: actmenu.Menu, name: str, words: str = "Colour") -> None:
        """A team's colours, in its own menu and in each member's: one looked at is on it in every view, Enter or a
        click keeps it."""
        state = self.snap.team_states.get(name) if self.snap is not None else None
        if state is None or menu.top is None:
            return
        space, seat = self.teams.space, menu.top.heading.seat
        seat = replace(seat, head=replace(seat.head, state="waiting", opened=True), r=9.0)
        picked = teamtints.CHOSEN.of(name, state.team.created)
        own = space.next_tint(name, fresh=True) if picked else space.tint(name)
        worn = {team: tint for team, tint in self.worn_tints().items() if team != name}
        colours = tintmenu.Colours(menu, lambda p, at, tint: listdraw.draw_face(p, replace(seat, at=at), tint, sign=False), picked, own, worn)

        def look_at(tint: str | None) -> None:
            space.try_tint(*(() if tint is None else (name, tint)))
            menu.top.heading = replace(menu.top.heading, tint=space.tint(name))
            menu.top.update()
            self.recolour()

        colours.tried.connect(look_at)
        colours.chosen.connect(lambda tint: self.give_tint(state.team, tint))
        menu.sub(words, "colour", colours)

    def job_acts(self, menu: actmenu.Menu, session: Session) -> None:
        """What a member does, for what it wears; its lead has its antenna instead."""
        states = self.snap.team_states if self.snap is not None else {}
        name, who = member_ids(states).get(session.session_id, ("", ""))
        member = next((m for m in states[name].team.members if m.name == who), None) if name else None
        if member is None or member.lead:
            return

        def pick(job: str) -> None:
            if not facemarks.pick_job(name, who, member.focus, job, keep=not self.demo) and not self.demo:
                self.say(f"{who} wears it, but it could not be written down: it is gone when tabmancer closes.", 8, look.AMBER)
            self.recolour()

        jobmenu.fill(menu.sub("Its work", "work"), name, member, session.cli, self.teams.space.tint(name), pick)

    def worn_tints(self) -> dict[str, str]:
        """The teams there are, open or not, and the colour each has now."""
        tints = self.teams.space.tints
        return {name: tints[name] for name in (self.snap.team_states if self.snap is not None else ()) if name in tints}

    def give_tint(self, team: teams.Team, tint: str) -> None:
        self.keep_tint(team, tint)
        had, own = self.token_panel.had, folder_key(team.cwd)
        for key in [key for key, one in had.items() if key == own or one == tint]:
            del had[key]  # its project's bars go along, here and in the stats
        self.recolour()

    def recolour(self) -> None:
        """A team has another colour, or a member something else on: into every view and panel at once."""
        self.teams.fed = None  # its cards were of this reading already
        self.refilter()
        self.teams.space.redraw()
        self.table.redraw()

    def keep_tint(self, team: teams.Team, tint: str) -> None:
        """tint: the colour you gave it, "" for tabmancer's choice; kept but in the demo."""
        if not teamtints.CHOSEN.choose(team.name, team.created, tint, keep=not self.demo):
            self.say(f"{team.name} has its colour, but it could not be written down: it is gone when tabmancer closes.", 8, look.AMBER)

    def menu_why(self, key: str) -> tuple[str, str] | None:
        """Why the picked thing's menu does not do a key now: in a few words and in full (None: it does it): what the
        window leaves out, and what would do nothing to a team as it is."""
        if (why := self.why_not(key)) is not None:
            return why, why
        snap, picked = self.snap, self.picked_now()
        name = picked.removeprefix(VM.TEAM_CARD)
        state = snap.team_states.get(name) if snap is not None and picked.startswith(VM.TEAM_CARD) else None
        if state is None or key == "h" and name in self.engine.state.kept_handovers:  # that one is only shown again
            return None
        return actmenu.team_why(key, state.team, self.members_now(state), self.front.recent())

    def menu_heading(self, key: str, session: Session | None) -> actmenu.Heading:
        """Who the picked thing's menu is for, with the face and the colour it has in Space."""
        if session is not None:
            return actmenu.session_heading(session, session.title or key, self.table.lone_tint(key))
        name = key.removeprefix(VM.TEAM_CARD)
        state = self.snap.team_states.get(name) if self.snap is not None else None
        return actmenu.team_heading(name, state.team.ordered if state is not None else [],
                                    self.members_now(state) if state is not None else {}, self.table.team_tint(name))

    def pick_name(self) -> str:
        """The menu's heading: the picked session's title, or the team's name."""
        key, snap = self.picked_now(), self.snap
        if key.startswith(VM.TEAM_CARD):
            return f"Team {key[len(VM.TEAM_CARD):]}"
        session = snap.sessions.get(key) if snap is not None else None
        return actions.clip(session.title if session is not None else key, MENU_TITLE)

    def menu_chose(self, item: QAction) -> None:
        key = item.data()
        if isinstance(key, str):
            self.as_picked(partial(self.run_key, key))

    def popup_gone(self) -> None:
        if self.popup is self.sender():  # not a newer one
            self.popup = None

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.MouseButtonRelease:
            if watched is self.pills and self.pills.text():
                self.clear_pill()
                return True
            if watched is self.usage and self.usage.text():
                self.stats_key()
                return True
        elif (event.type() == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Down
              and watched is self.canvas.top_hud.search_input):
            self.back_to_board()  # ↓ from the words to the list, as in the classic window's box
            return True
        return super().eventFilter(watched, event)

    def show_pills(self) -> None:
        """What the board is narrowed to, in the top bar."""
        parts = []
        if self.project != VM.ALL_PROJECTS:
            name = next((row.name for row in self.rail.projects.rows if row.key == self.project), self.project)
            parts.append(f"in {name}")
        if self.card is not None:
            key, title = VM.CARDS[self.card][0], title_of(self.card)
            parts.append(f"only {title} · {key} shows all")
        if self.words.strip():
            parts.append(f"“{self.words.strip()}”")
        if self.selected:
            ticked = VM.ticked_words(self.selected, self.preselected)
            if not self.ticked_by_you:
                ticked += (" · Enter opens them" if self.ticks(opening=True)
                           else f" · Enter in {self.behind() if self.in_canvas_space() else 'the Table'} opens them")
            parts.append(ticked)
        shown = "  ·  ".join(parts)
        if shown != self.pills.text():
            self.pills.setText(shown)
            self.fit_accounts()
        if hasattr(self, "canvas"):
            narrowed = " · ".join(part.split(" · ")[0] for part in parts[:len(parts) - bool(self.selected)])
            self.canvas.top_hud.set_chosen(narrowed, len(self.selected), self.ticks_tip())

    def ticks_tip(self) -> str:
        """Over how many are ticked: which they are, and what a click does."""
        if not self.selected or self.snap is None:
            return ""
        names = [s.title or s.project for sid in self.selected if (s := self.snap.sessions.get(sid)) is not None]
        some = [actions.clip(name, 48) for name in sorted(names, key=str.casefold)[:8]]
        more = [f"and {len(names) - len(some)} more"] if len(names) > len(some) else []
        since = " They were open at the last shutdown." if self.selected <= self.preselected else ""
        return "\n".join((f"Opens them, each in a tab.{since}", *some, *more))

    def set_project(self, key: str) -> None:
        """A click on the rail: only that project's sessions, or every project again; in Canvas Space,
        spotlight that project's nodes and ease the camera onto them."""
        self.project = key or VM.ALL_PROJECTS
        if self.workspace_mode == "canvas":
            if self.project == VM.ALL_PROJECTS:
                self.teams.space.spotlight_project(None)
            else:
                name = ""
                if self.snap is not None:
                    found = next((p.name for p in self.snap.view.projects if p.folder == self.project), "")
                    name = found or Path(self.project).name
                self.teams.space.spotlight_project(name or None)
        self.refilter()

    def toggle_card(self, card: str) -> None:
        """1 2 3, or a click on a lane's heading: only what that card counts; the same again shows all. With
        nothing there it says so, as the terminal does, and the list stays as it was."""
        was, self.card = self.card, VM.toggle_card(self.card, card)
        if self.card is not None and self.snap is not None and not self.shown():
            self.card = was
            self.say(f"Nothing for {title_of(card)} right now.", 3)
            return
        self.refilter()

    def only_open(self) -> None:
        self.toggle_card("open")

    def only_waiting(self) -> None:
        self.toggle_card("waiting")

    def only_continue(self) -> None:
        self.toggle_card("continue")

    def find_words(self) -> None:
        """/: the search in the canvas's lower bar (staying in Space with live spotlight dimming,
        or filtering List), or focus toolbar filter in Classic."""
        if self.workspace_mode == "canvas":
            self.canvas.top_hud.open_search(self.words)
            self.canvas.layout_huds()
            return
        self.filter_box.setFocus()
        self.filter_box.selectAll()

    def in_canvas_space(self) -> bool:
        """Whether the user is currently interacting with the Canvas Space view (List/Board hidden)."""
        return self.workspace_mode == "canvas" and hasattr(self, "canvas") and self.canvas.mode == "space"

    def words_changed(self, words: str) -> None:
        self.words = words
        if self.filter_box.text() != words:
            self.filter_box.blockSignals(True)
            self.filter_box.setText(words)
            self.filter_box.blockSignals(False)
        if hasattr(self, "canvas") and self.canvas.top_hud.search_input.text() != words:
            self.canvas.top_hud.search_input.blockSignals(True)
            self.canvas.top_hud.search_input.setText(words)
            self.canvas.top_hud.search_input.blockSignals(False)
        self.refilter()
        if len(words.strip()) >= search.SHORTEST:
            self.index_words()

    def back_to_board(self) -> None:
        if self.in_canvas_space():
            self.teams.space.setFocus()
        else:
            self.shown_now().setFocus()

    def back(self) -> None:
        """Esc: the words cleared, or the search put away though nothing is typed in it, else those picked together in Space let go, else Canvas preview closed, else the
        update's card put away, else the Teams panel's focus let go, else a card's narrowing, else the project's; with nothing to clear, the window closes."""
        searching = self.workspace_mode == "canvas" and self.canvas.top_hud.searching  # wherever the keys are
        step = VM.back_step(bool(self.words) or self.filter_box.hasFocus() or searching, self.card)
        if step == "search":
            self.filter_box.clear()
            self.canvas.top_hud.close_search(clear=True)
            self.canvas.layout_huds()
            self.back_to_board()
        elif self.workspace_mode == "canvas" and self.teams.space.many:
            self.canvas_let_go()
        elif self.workspace_mode == "canvas" and self.canvas.preview_open:
            self.canvas.close_preview()
        elif self._update_card is not None:
            self._update_card.put_away()  # not in the seconds it is put in place: nothing then
        elif self.teams.space.focused is not None:
            self.teams.space.fit()
        elif step == "card" and self.card is not None:
            self.toggle_card(self.card)
        elif self.project != VM.ALL_PROJECTS:
            self.set_project(VM.ALL_PROJECTS)
        elif self.teams.space.raising.busy():  # those coming back are there at once: the window does not close for that
            self.teams.space.raising.clear()
        else:
            self.close()

    def switch_focus(self) -> None:
        """Tab: the keys to the rail's projects (↑ ↓ narrow to one, x hides it), or back to the sessions."""
        if self.rail.projects.hasFocus():
            self.back_to_board()
            return
        if self.workspace_mode == "canvas":
            self.canvas.left_hud.set_collapsed(False)
        else:
            dock = self.docks["Projects"]
            dock.show()
            dock.raise_()
        self.rail.projects.setFocus()

    def clear_filters(self) -> None:
        self.project, self.card, self.words = VM.ALL_PROJECTS, None, ""
        self.filter_box.blockSignals(True)
        self.filter_box.clear()
        self.filter_box.blockSignals(False)
        if hasattr(self, "canvas"):
            self.canvas.top_hud.search_input.blockSignals(True)
            self.canvas.top_hud.close_search(clear=True)
            self.canvas.top_hud.search_input.blockSignals(False)
            self.canvas.layout_huds()
        self.refilter()

    def clear_pill(self) -> None:
        """A click on the bar's words: what the list is narrowed to goes; with nothing but ticks said there, those
        (never both at once: the ticks may be a choice of yours, made one by one)."""
        if self.narrowed():
            self.clear_filters()
        else:
            self.untick_all()

    def untick_all(self) -> None:
        if self.selected:
            self.flip(set(self.selected))

    def index_words(self) -> None:
        """What was said in each session, read on a thread of its own (only what was added since the last
        time, search.json keeps the rest); the board narrows again when it is read."""
        if self.indexing or self.snap is None:
            return
        self.indexing = True
        self.indexer = threading.Thread(target=read_words, args=(self.index, list(self.snap.sessions.values()),
                                                                 self.relay), daemon=True, name="tabmancer-search")
        self.indexer.start()

    def take_index(self, index: search.Index | None, more: bool) -> None:
        self.indexing = False
        if index is None:
            return
        if index is not self.index:
            self.index, self.finder = index, search.Finder(index)
        elif more and self.finder is not None:
            self.finder.renew()
        else:
            return
        if len(self.words.strip()) >= search.SHORTEST:
            self.refilter()

    # --- showing ----------------------------------------------------------------------------------

    def show_top(self) -> None:
        snap = self.snap
        if snap is None:
            return
        info, _line = VM.info_words(len(snap.sessions), len(snap.hidden), self.store.days, show_hidden=self.show_hidden)
        self.info.setText(info)
        self.info.setStyleSheet(f"color:{look.MUTED}; background:transparent;")
        self.info.setToolTip(info)
        self.usage.say(VM.usage_parts(snap.limits, VM.agy_bar_items(snap.agy_bar), self.agy_first))
        if hasattr(self, "canvas"):
            who = next((a for a in snap.accounts if a.cli == "claude"), None)
            signed_in = accounts.words(who, 80, org=who.email in snap.shared_emails) if who is not None else ""
            self.canvas.top_hud.set_limits([replace(row, who=signed_in) if row.name == limitrows.NAMES["claude"] else row for row
                                            in limitrows.rows(snap.limits, snap.agy_bar, self.agy_first, clis.enabled())])
        self.fit_accounts()

    def fit_accounts(self) -> None:
        """The accounts in the room the rest of the top bar leaves (as the terminal dashboard's: Codex's
        goes first, then Claude Code's plan, then its email is cut in the middle); the info line keeps
        a little room, unless Claude Code's account would not fit at all."""
        snap = self.snap
        if snap is None:
            return
        row = self.topbar.layout()
        margins = row.contentsMargins()
        taken = (sum(part.sizeHint().width() for part in (self.brand, self.pills, self.usage, self.live, self.clock))
                 + row.spacing() * 6 + margins.left() + margins.right())
        cell = max(1, self.account.fontMetrics().horizontalAdvance("0"))
        bar_w = self.width() if self.topbar.isHidden() else self.topbar.width()
        room = (bar_w - taken) // cell
        parts: list[tuple[str, str]] = []
        for least in (INFO_LEAST, 0):
            parts, claude_shown = VM.account_parts(snap.accounts, snap.shared_emails, room - least)
            if claude_shown or not any(account.cli == "claude" for account in snap.accounts):
                break
        shown = parts_html(parts, mono=look.an_email)  # its email an id: mono
        if shown != self.account.text():
            self.account.setText(shown)

    def show_bit(self) -> None:
        """Bit's words at rest: who acts. This window once it holds the lock; else another dashboard when the last
        reading found the lock held (this window's own, read just before it lost it, means another took it);
        else none, and this one takes over at its next look, unless it cannot read its own start time (it
        never takes the lock then). Said when it changes: this window acts for REST_S seconds, the others till
        they change (keys do nothing then) or a click on Bit puts them away (bit_asked); always in Bit's tooltip."""
        snap = self.snap
        if snap is None:
            words = "Reading your sessions…"
        elif self.demo:  # it acts on nothing: who acts is not said
            self.pet.tip(DEMO_HELLO)
            return
        elif self.engine.state.acts:
            words = ACTS_HERE
        elif snap.acting is not None:
            words = ACTS_THERE
        else:
            words = NAMELESS_REST if actor.nameless() else NONE_ACTS
        self.pet.tip(words)
        if words != self.rest_said:
            self.rest_said, self.rest_put_away = words, False
            if words == ACTS_HERE and not bitsays.says(bitsays.TIPS):
                return
            self.pet.say(words, look.MUTED, None if words in BITS_WORDS else REST_S)
        elif words in BITS_WORDS and not self.rest_put_away and (self.pet.speech or ("",))[0] != words:
            self.pet.say(words, look.MUTED)  # what was said meanwhile has had its time: back to it

    @property
    def bit_line(self) -> bitpet.Said:
        """What Bit's bubble says now, or said at rest when none shows (text(), styleSheet())."""
        return bitpet.Said(self.pet, self.rest_said)

    def bit_asked(self) -> None:
        """Bit clicked: what it says at rest comes back, or, while it stays in the bubble, goes away till it
        changes."""
        shown = (self.pet.speech or ("",))[0]
        if shown == self.rest_said and self.rest_said in BITS_WORDS:
            self.rest_put_away = True
            self.pet.hush()
        elif self.rest_said:
            self.rest_put_away = False
            self.pet.say(self.rest_said, look.MUTED, None if self.rest_said in BITS_WORDS else REST_S)

    def say_where(self, words: str) -> None:
        """Words that name the place to go to, by what this window has: Space, or the Teams panel."""
        self.say(IN_SPACE[words] if self.workspace_mode == "canvas" else words)

    def say(self, words: str, seconds: float = 4, colour: str = look.TEXT, kind: str = "", spoken: Spoken | None = None) -> None:
        """Bit says what a key just did, or news, in its bubble, as long as the words take to read (at least seconds where
        those are many, bitsays.NEWS), then who acts again. kind: what of its speech this is, "" for what is always said;
        spoken: the sessions it is about."""
        if not bitsays.says(kind):
            if not self.said_timer.isActive() and self.front.waiting:
                self.front.said()
            return
        lasts = (bitsays.lasts(spoken.words, news=True) if spoken is not None else
                 bitsays.lasts(words, colour in (look.AMBER, look.RED), seconds if seconds > bitsays.NEWS else 0.0))
        self.said_kind = kind
        self.said_timer.start(int(lasts * 1000))
        self.pet.say(words, spoken.tone if spoken is not None else colour, lasts, spoken)

    def say_note(self, words: str, seconds: float, severity: str, kind: str = "", spoken: Spoken | None = None) -> None:
        """What came of a key that reached past the window (opening.py), as loud as it is."""
        self.say(words, seconds, SEVERITY.get(severity, look.TEXT), kind, spoken)

    def spoken_of(self, sessions: Iterable[str], *, done: bool = False) -> Spoken | None:
        """What Bit says of these sessions, with their faces: they need you, or (done) one is done. None for none known."""
        snap = self.snap
        found = [snap.sessions[sid] for sid in sessions if sid in snap.sessions] if snap is not None else []
        if not found:
            return None
        whos = peeknews.needing(found, partial(panelpeople.faces_for, self.teams.space, snap), {} if done else self.bit_notes)
        teams_of = [self.front.members.get(session.session_id, ("", ""))[0] for session in found]
        names = [f"{who.name} · {team}" if team else who.name for who, team in zip(whos, teams_of)]
        if len(found) > 1:
            asking = all(who.state == "asks" for who in whos)
            return Spoken(f"{len(found)} sessions", "are asking you" if asking else "need you", whos, ", ".join(names),
                          tone=look.TEXT if asking else look.RED)
        if done:
            return Spoken(names[0], "is done", (replace(whos[0], state="waiting"),), found[0].title, tone=look.GREEN)
        how, what, code = peeknews.wanted(whos[0].words)
        if found[0].status is Status.BACKGROUND and found[0].session_id not in self.bit_notes:  # nowhere to answer but in it
            what, code = "It runs in the background: Enter on its row attaches to it.", False
        return Spoken(names[0], how, whos, what, code, look.TEXT if whos[0].state == "asks" else look.RED)

    def hold_said(self, on: bool) -> None:
        """The pointer on Bit's bubble, or off it: what is said there stays meanwhile, and what waits its turn waits on."""
        bitpet.hold(self.said_timer, on)

    def bubble_heard(self) -> None:
        """What Bit says has been taken in: it goes, and soon what waited comes."""
        self.pet.hush()
        if self.said_timer.isActive():
            self.said_timer.start(bitpet.HELD_MS)  # then what waited

    def bubble_picked(self, session_id: str) -> None:
        """A click on what Bit says of a session: its note, where it calls by one; else in Space its head, or its row or card."""
        self.bubble_heard()
        if session_id == awaydesk.LINK:
            self.away.open_line()
            return
        if session_id == alerts.WRAPPED:  # it said that your week is ready
            self.peek_wrapped()
            return
        if self.snap is None or session_id not in self.snap.sessions:
            return
        if session_id in self.bit_notes:
            self.inbox.show(session_id)
        elif self.in_canvas_space():
            self.activity_picked(session_id, False)
        else:
            self.show_in_list(session_id)

    def show_in_list(self, session_id: str) -> None:
        """Its card or row picked and in view, the list in front of Space and unnarrowed where it takes that."""
        if self.in_canvas_space():
            self.canvas.set_mode("list")
        if not self.reveal(session_id) and self.narrowed():
            self.clear_filters()
            self.reveal(session_id)

    def heads_here(self) -> list[QRect]:
        """The heads in Space, in the window: Bit's bubble keeps off them where it can."""
        return [QRect(self.mapFromGlobal(head.topLeft()), head.size()) for head in self.teams.space.heads_on_screen()
                ] if self.in_canvas_space() else []

    def words_here(self) -> list[QRect]:
        """What there is to read in Space, in the window: a spell is written clear of it."""
        space = self.teams.space
        corner = space.mapTo(self, QPoint(0, 0))
        return [box.toAlignedRect().translated(corner) for box in space.words_now()] if self.in_canvas_space() else []

    def says_changed(self, saved: bool) -> None:
        """What Bit speaks of ticked otherwise, in its menu here or by the clock: what is off is not said from now."""
        if not saved:
            self.say(NOT_SAVED, 8)
            return
        self.front.keep_said()
        if not bitsays.says(self.said_kind) and self.said_timer.isActive():
            self.pet.hush()
            self.said_timer.start(1)
        self.tell_peek()

    def demo_told(self, words: str) -> None:
        """The demo's word for what would have happened (Told)."""
        self.say(words, 10)

    # --- the keys that tidy the list --------------------------------------------------------------

    def picked_team(self) -> str | None:
        """The team picked (its card, or its row in the Table), by name."""
        key = self.picked_now()
        return key[len(VM.TEAM_CARD):] if key.startswith(VM.TEAM_CARD) else None

    def team_of_pick(self) -> str | None:
        """The team picked, or the team of the member picked (its row in the Table)."""
        team, snap = self.picked_team(), self.snap
        if team is not None or snap is None:
            return team
        key = self.picked_now()
        return next((name for name, state in snap.team_states.items()
                     if any(s is not None and s.session_id == key for s in state.sessions.values())), None)

    def resume_on_account(self, session: Session, profile: accounts.ClaudeProfile) -> None:
        """Resume/open a closed Claude session on one of the Claude Code folders (accounts.claude_folders)."""
        snap = self.snap
        if snap is None:
            return
        warn = actions.resume_account_warning(session, profile)
        if warn:
            answer = QMessageBox.warning(
                self, f"Open on {profile.name}?",
                f"{warn}\n\nOpen this session with {profile.name} anyway?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        self.opener.open_on_account(session, profile, snap)
        self.say(f"Opening on {accountwords.folder_name(profile)}…", 4)

    def handover_to_cli(self, session: Session, target_cli: str) -> None:
        """One-click cross-CLI handover (e.g. Claude -> Antigravity or Antigravity -> Claude)."""
        self.engine.handover(session, "transcript", target_cli=target_cli)

    def chosen(self, opening: bool = False) -> list[Session]:
        """The ticked sessions (ticks), or else the one picked (none for a team's card)."""
        snap = self.snap
        if snap is None:
            return []
        if ticks := self.ticks(opening):
            return [s for s in snap.sessions.values() if s.session_id in ticks]  # in the list's order
        session = snap.sessions.get(self.picked_now())
        return [session] if session is not None else []

    def tick_ids(self, key: str) -> set[str]:
        """What Space ticks on a card or row (its key in the drawer's words): the session, or a team's
        members not open, all at once; none for one open in a terminal."""
        snap = self.snap
        if snap is None:
            return set()
        if key.startswith(VM.TEAM_CARD):
            state = snap.team_states.get(key[len(VM.TEAM_CARD):])
            return VM.members_closed(state, snap.sessions) if state is not None else set()
        session = snap.sessions.get(key)
        return {key} if session is not None and VM.tickable(session) else set()

    def flip(self, ids: set[str]) -> None:
        """These ticked, or unticked when they all were. Ticking makes all the ticks yours; unticking one of those
        made after a restart leaves the others as they were: there for Enter."""
        self.ticked_by_you = self.ticked_by_you or not ids <= self.selected
        self.selected = self.selected - ids if ids <= self.selected else self.selected | ids
        self.show_ticked()

    def show_ticked(self) -> None:
        if self.view == "board":
            self.board.set_ticked(self.selected)
        else:
            (self.last_hour if self.view == "live" else self.table).set_ticked(self.selected)
        self.show_pills()
        self.show_pick(self.picked_now())  # the drawer: what Enter opens now

    def toggle(self) -> None:
        """Space: the picked session ticked or unticked (a closed team's members as one), the pick on down."""
        key = self.picked_now()
        ids = self.tick_ids(key)
        if not ids and not key.startswith(VM.TEAM_CARD):
            return  # open in a terminal, or nothing picked
        if ids:
            self.flip(ids)
        if not self.in_canvas_space():
            self.shown_now().step(1)

    def tick_key(self, key: str) -> None:
        """A click on a row's [ ]: as Space there, the pick staying."""
        ids = self.tick_ids(key)
        if ids:
            self.flip(ids)

    def toggle_all(self) -> None:
        """a: every session shown ticked, or unticked when they all were; on a team (its card or row, else the one
        the Teams panel is on), new members asked for and added (teamkeysdialogs.ask_add: TeamKeys.add, at work
        they open and introduce themselves to the lead, closed they join it). In Space, where no tick is seen, none."""
        state = self.team_at_hand()
        if state is not None:
            teamkeysdialogs.ask_add(self, self.accent, self.front.team_keys, state.team,
                                    self.team_members(state.team.name), self.crew_of(state.team.name))
            return
        if self.in_canvas_space():
            self.say(ALL_BEHIND.format(self.behind()))
            return
        ids = {s.session_id for s in self.shown() if VM.tickable(s)}
        if ids:
            self.flip(ids)

    def expand(self) -> None:
        """e: a team's row in the Table unfolded or folded again; else the picked one in the Preview panel,
        which says how it ended (the terminal shows that under its title)."""
        team = self.picked_team()
        if team is not None and self.view != "board":
            self.table.fold(team)
            return
        if self.in_canvas_space() and not self.picked_now():
            self.say("e opens the Preview: pick one.")
            return
        if self.workspace_mode == "canvas":
            if self._drawer_dirty:
                self._drawer_dirty = False
                self.show_pick(self.picked_now())
            self.canvas.open_preview()
            self._sync_right_hud(self.picked_now())  # picked while it was closed
        else:
            dock = self.docks["Preview"]
            dock.show()
            dock.raise_()

    def fold_teams(self) -> None:
        """E: every team in the Table unfolded, or every one folded again."""
        if self.view == "board":
            self.say("The board shows each team as one card: E unfolds them in the Table.")
        elif self.view == "live":
            self.say("Live shows every member already: E unfolds the teams in the Table.")
        elif not self.table.fold_teams():
            self.say("No team in the Table to unfold.")

    def toggle_hidden(self) -> None:
        """X: the hidden sessions (and projects) listed too, or not."""
        self.show_hidden = not self.show_hidden
        self.show_top()
        self.refilter()

    def pin(self) -> None:
        """f: the ticked sessions, or the picked one, pinned above the rest; again, unpinned."""
        chosen = self.chosen()
        if not chosen:
            self.say("f pins a session above the rest: pick one.")
            return
        self.remarked(marks.change(partial(marks.pin, chosen=chosen)))

    def hide(self) -> None:
        """x: the ticked sessions, or the picked one (a closed team's members), out of sight; one hidden
        already (listed with X), back in sight. With the keys on the rail, its project. On a team with members
        open, the terminal's team view's x: its open members' tabs closed (x twice)."""
        snap = self.snap
        if snap is None:
            return
        if self.rail.projects.hasFocus():
            self.hide_project()
            return
        ticked = bool(self.ticks())
        state = self.team_at_hand(panel_else=False) if not ticked else None
        if state is not None and (self.keys_on_team() or VM.members_open(state, snap.sessions)):
            self.close_team(state)  # the keys on the Teams panel: its team's x (none open: it says so)
            return
        if state is not None:
            chosen = [snap.sessions.get(s.session_id, s) for s in state.sessions.values() if s is not None]
        else:  # the keys on the Teams panel with no team in it: the list's pick is not what they are on
            chosen = [] if self.keys_on_team() and not ticked else self.chosen()
        if not chosen:
            self.say("x hides a session: pick one.")
            return
        self.remarked(marks.change(partial(marks.hide, chosen=chosen)))

    def close_team(self, state: teams.TeamState) -> None:
        """x on a team with members open says what x again does; x again on it soon after closes every open
        member's tab, as on /exit (the sessions stay: s starts them), on a thread of its own: the terminal's x
        (TeamKeys.close, one copy; the first press kept with the engine's state)."""
        self.front.team_keys().close(state.team, self.members_now(state))

    def members_now(self, state: teams.TeamState) -> dict[str, Session | None]:
        """A team's members, each with its session as the last reading has it (one never started: None)."""
        snap = self.snap
        sessions = snap.sessions if snap is not None else {}
        return {name: sessions.get(s.session_id, s) if s is not None else None for name, s in state.sessions.items()}

    def _summarize_session(self, session: Session) -> None:
        """Start writing a short AI summary for a single session (never starts a team)."""
        snap = self.snap
        if snap is None:
            return
        account = next((a for a in snap.accounts if a.cli == "claude"), None)
        note = accountwords.elsewhere_note(session, sessionwords.SUMMARY_GOES, account)
        if note is not None:
            self.tell_note(note)
        if self.summarizer.start(session):
            self.show_pick(self.picked_now())  # "asking Claude (haiku)…" in the drawer

    def start_key(self) -> None:
        """s on a team's card (or its row in the Table, else the team the Teams panel is on): every member not open
        started, a closed one resumed as itself, one never started new, the lead last, as the terminal
        dashboard's s starts them (WindowFront.start_team: teamkeys.TeamKeys.start, one copy; the members
        claimed under a lock, waited for UI_TRIES at most here); its cache gone, s again starts it. On a
        session (a member's too): its short summary written on a thread (Summarizer: summarize.summarize, as
        the terminal's s), shown in the drawer when it comes; one that ran on another organisation says what
        goes where first. The team at hand as h takes it: with a session picked, that session."""
        snap = self.snap
        if snap is None:
            return
        session = None if self.keys_on_team() else snap.sessions.get(self.picked_now())
        state = self.team_at_hand(panel_else=session is None)
        if state is not None:
            self.front.start_team(state.team, self.members_now(state))
            return
        if session is None:
            self.say(START_ELSEWHERE)
            return
        self._summarize_session(session)

    def summary_came(self, sid: str) -> None:
        """A summary written (or not): the drawer drawn again when it shows that session."""
        if self.picked_now() == sid:
            self.show_pick(sid)

    def team_at_hand(self, panel_else: bool = True) -> teams.TeamState | None:
        """The team a, s, g, h and x act on: with the keys on the Teams panel (teams_in_front), the team it is
        eased onto; else the one picked (its card, or its row in the Table), and with none picked the one the
        Teams panel is on (panel_else: a, s and g; h and x act on the picked session then)."""
        snap = self.snap
        if snap is None or self.picked_now().startswith(spacetalk.TALK_CARD):  # what two said to each other: no team's
            return None
        focused = self.teams.space.focus_on()
        if self.keys_on_team():  # the terminal's team view's keys: the panel's team
            name = focused or self.picked_team()  # a closed one has no head there: the one picked in the List
        else:
            name = self.picked_team()
            if name is None and panel_else:
                name = focused
        return snap.team_states.get(name) if name is not None else None

    def team_members(self, name: str) -> Callable[[], dict[str, Session | None]]:
        """A team's members as the newest reading has them when a dialog's answer comes, not when it opened:
        it stays open while the window reads the sessions again."""
        return partial(self.members_of, name)

    def members_of(self, name: str) -> dict[str, Session | None]:
        snap = self.snap
        state = snap.team_states.get(name) if snap is not None else None
        return self.members_now(state) if state is not None else {}

    def member_at_hand(self) -> tuple[teams.TeamState, teams.Member, Session | None] | None:
        """The member d and H act on: with the keys on the Teams panel, the member whose dot is picked there
        (none: nobody); else the one whose row is picked in the Table (a click on its dot picks it there too);
        with its session as the newest reading has it (None: never run)."""
        snap = self.snap
        if snap is None:
            return None
        key = self.picked_now()
        if self.keys_on_team():
            space = self.teams.space
            node = space.space.nodes.get(space.chosen) if space.chosen else None
            key = node.session if node is not None and node.team else ""
        found = next(((team, name) for team, state in snap.team_states.items()
                      for name, session in state.sessions.items() if session is not None
                      and session.session_id == key), None)
        state = snap.team_states.get(found[0]) if found is not None else None
        member = next((m for m in state.team.members if m.name == found[1]), None) if state and found else None
        if state is None or member is None:
            return None
        return state, member, self.members_now(state).get(member.name)

    def goal_key(self) -> None:
        """g: the team's goal in a box of several lines (teamkeysdialogs.ask_goal); saved, its lead told
        (TeamKeys.change_goal: over the team bus, or on the clipboard with you in its tab), as the terminal's
        team view's g. On a member, its team's."""
        member = self.member_at_hand() if self.picked_team() is None and not self.keys_on_team() else None
        state = member[0] if member is not None else self.team_at_hand()
        if state is None:
            self.say_where(GOAL_PICK)
            return
        teamkeysdialogs.ask_goal(self, self.accent, self.front.team_keys, state.team,
                                 self.team_members(state.team.name), self.crew_of(state.team.name))

    def crew_of(self, team: str) -> list[panelparts.Face]:
        """A team's faces as Space has them, for a small window about it."""
        return panelpeople.faces_for(self.teams.space, self.snap, VM.TEAM_CARD + team) if self.snap is not None else []

    def remove_key(self) -> None:
        """d, twice: the member at hand taken off its team, its sessions kept (TeamKeys.remove: the first press
        says what the second does, never the lead; under the teams' lock, waited for UI_TRIES at most); then
        the teams read again and the lead told (TeamKeys.changed)."""
        found = self.member_at_hand()
        if found is None:
            self.say_where(PICK_MEMBER)
            return
        state, member, session = found
        keys = self.front.team_keys()
        changed = keys.remove(state.team, member, session)
        if changed is None:
            return
        keys.changed(changed, self.members_now(state))

    def delete_team_key(self) -> None:
        """Del, a team card's Delete team…, or the palette: the saved teams, the picked one (or the picked member's)
        first in view; d twice deletes one, its sessions kept (teamkeysdialogs.ask_delete: TeamKeys.delete)."""
        teamkeysdialogs.ask_delete(self, self.accent, self.front.team_keys, self.team_of_pick(), self.teams.space.tint)

    def member_handover_key(self) -> None:
        """H: the member at hand alone handed over to a fresh session with its name and role, asked how first
        as h asks (TeamKeys.hand_over, then WindowFront.hand_over: Engine.handover); one never run has
        nothing to hand over: said."""
        found = self.member_at_hand()
        if found is None:
            self.say_where(PICK_MEMBER)
            return
        _state, member, session = found
        self.front.team_keys().hand_over(member, session)

    def closed_tabs(self) -> None:
        """The members' tabs closed: the sessions read again soon, to show them closed."""
        self.after_open.start(AFTER_OPEN_MS)

    def hide_project(self) -> None:
        """x on the rail: the project picked there out of sight (its open sessions still show), or back."""
        snap, key = self.snap, self.project
        if snap is None or key == VM.ALL_PROJECTS:
            self.say("Pick a project on the rail, or a session, to hide it.")
            return
        sessions = [s for s in snap.sessions.values() if folder_key(s.cwd) == key]
        done = marks.change(partial(marks.hide_project, key=key, sessions=sessions))
        if not isinstance(done, marks.Refused) and key in done[0].projects and not self.show_hidden:
            self.project = VM.ALL_PROJECTS  # gone from the rail: every project again
        self.remarked(done)

    def remarked(self, done: tuple[marks.Marks, marks.Changed] | marks.Refused) -> None:
        """The marks as just saved, shown at once (and over a read under way); what was hidden, unticked.
        Refused: marks.json is as it was (it could not be read, or the change written), and Bit says so."""
        if isinstance(done, marks.Refused):
            self.say(done.words, 8, look.AMBER)
            return
        now, changed = done
        self.selected -= changed.hid
        self.remark = now if self.waiting else None
        if self.snap is not None:
            self.snap = self.snap.with_marks(now)
            self.show_top()
            self.refilter()
        self.say(changed.words, changed.seconds)

    def tick(self) -> None:
        """The live dot breathes (a slow sine between dim and bright green), the clock goes on. Minimised or in the tray,
        nothing: nobody sees it, and the first beat after it is back shows it as it is."""
        if self.isMinimized() or not self.isVisible():
            return
        now = time.monotonic()
        phase = (math.sin((now - self.started) * 2.2) + 1) / 2
        self.live.breathe(phase)
        clock = datetime.now().strftime("%H:%M:%S")
        if self.clock.text() != clock:
            self.clock.setText(clock)
        self.shown_now().tick(now)  # the faces in sight move, a lit row fades

    def show_keys(self) -> None:
        KeysDialog(self, "Keys · tabmancer", [(OWN_GROUP, OWN_KEYS), *WINDOW_KEYS, (SPACE_GROUP, SPACE_KEYS)],
                   HERE | {key for key, _, _ in [*OWN_KEYS, *SPACE_KEYS]}, ELSEWHERE, own=TERMINALS, run=self.canvas_run_key,
                   by_hand={key for key, _, _ in SPACE_KEYS if key not in SPACE_RUNS or not self.in_canvas_space()},
                   accent=self.accent).open()

    def open_commands(self) -> None:
        """Ctrl+K: the palette, over every key of the dashboard (the ones not done here greyed, saying
        why), the views, the teams, the projects and the sessions in sight."""
        entries = [replace(entry, why=done_where(entry.key)) if not entry.enabled and entry.key in TERMINALS else entry
                   for entry in commands.commands(WINDOW_KEYS, HERE, ELSEWHERE, named=MENU_WORDS)]
        entries += commands.view_jumps(VIEWS, VIEW_TIPS, self.view)
        if self.in_canvas_space():
            entries += [commands.Command("view", f"Arrange {f'team {team}' if team else 'all teams'}: {name.lower()}",
                                         group="Space", target=f"arrange:{shape}:{team}")
                        for team in dict.fromkeys((self.teams.space.focused or "", "")) if self.teams.space.can_shape(team)
                        for shape, name in NAMES.items()]
            entries += [commands.Command("view", f"Arrange the space: {name.lower()}", group="Space", target=f"whole:{kind}")
                        for kind, name in (*WHOLE_NAMES.items(), *([(BACK, BACK_WORDS)] if self.teams.space.can_unarrange() else []))]
        sessions = {}
        if self.snap is not None:
            entries += commands.team_jumps(self.snap.view.teams)
            entries += commands.project_jumps(self.rail.projects.rows[1:])
            entries += commands.session_jumps(view for view in self.snap.view.sessions if not view.hidden)
            sessions = self.snap.sessions
        told = commandwho.Told(self.snap, self.table.team_tint, "Space" if self.in_canvas_space() else self.behind())
        self.command_bar.offer(entries, sessions, told.wants(entries), told.who)

    def palette_chose(self, command: commands.Command) -> None:
        """Ctrl+K: as run_command; in Space a team or a session is gone to there, as from Up next."""
        if self.in_canvas_space() and command.kind in ("team", "session"):
            self.activity_picked(command.target, command.kind == "team")
        else:
            self.run_command(command)

    def run_command(self, command: commands.Command) -> None:
        """What the palette picked: a key runs its menu action; a view is shown; a project narrows the list
        to it; a team or a session picks its row or card (the filters cleared if they kept it out)."""
        if command.kind == "key":
            action = self.actions_by_key.get(command.key)
            if action is not None and action.isEnabled():
                action.trigger()
            return
        if command.kind == "view" and command.target.startswith("whole:"):
            self.canvas_whole(command.target.removeprefix("whole:"))
            return
        if command.kind == "view" and command.target.startswith("arrange:"):
            self.canvas_arrange(*command.target.split(":", 2)[1:])
            return
        if command.kind == "view":
            self.pick_view(command.target)
            return
        if self.workspace_mode != "canvas":
            dock = self.docks["Sessions"]
            dock.show()
            dock.raise_()
        if command.kind == "project":
            self.set_project(command.target)
        else:
            card = VM.TEAM_CARD + command.target if command.kind == "team" else command.target
            if not self.reveal(card) and self.narrowed():
                self.clear_filters()
                self.reveal(card)
        if self.in_canvas_space():
            if command.kind == "session":
                self.pick_in_space(command.target)
            elif command.kind == "team" and not self.on_unstarted(command.target):  # that one's ring stays, and the view
                self.pick_in_space("")
                if self.teams.space.focused != command.target:
                    self.teams.space.focus(command.target)
            self.teams.space.setFocus()
        else:
            self.shown_now().setFocus()

    def pick_team(self, name: str) -> None:
        """A team on the rail, or its name or lead clicked in the Teams panel: its card or row picked (the filters
        cleared if they kept it out; the Preview says it), the Teams panel eased onto it."""
        self.new_team_shown = None  # another team picked meanwhile: the one just made is not picked over it
        self.teams.space.focus(name)
        self.run_command(commands.Command("team", name, target=name))
        if self.workspace_mode == "canvas":
            self._drawer_dirty = False
            self.show_pick(VM.TEAM_CARD + name)
            self.canvas.open_preview()
            self._sync_right_hud(VM.TEAM_CARD + name)

    def pick_talk(self, pairs: spacetalk.Pairs) -> None:
        """A link clicked in Space: what its two said to each other, in the Preview."""
        key = spacetalk.key_of_talk(pairs)
        self._drawer_dirty = False
        self.show_pick(key)
        if self.workspace_mode == "canvas":
            self.canvas.open_preview()
            self._sync_right_hud(key)

    def talk_closed(self) -> None:
        """The Preview closed: the talk it showed is over, its link as the others again."""
        if self.teams.space.talk_open:
            self.drawer.key = None
            self.teams.space.show_talk_open(())

    def bit_over_space(self) -> list[QRect]:
        """Where Bit stands, the card of a question or a permission that is open, and the menu at a head, on the screen."""
        at = self.pet.at
        cards = [QRect(card.mapToGlobal(QPoint(0, 0)), card.size()) for card in
                 (self.answer_card, self.permit_card, self.canvas.action_pill) if card.isVisible()]
        return cards if at.isNull() else [QRect(self.mapToGlobal(at.topLeft()), at.size()), *cards]

    def team_menu(self, name: str, at: QPoint) -> None:
        """A team header right-clicked in Canvas Space: pick the team and open its context menu."""
        self.pick_team(name)
        self.pick_menu(at)
        if self.popup is not None:
            self.canvas_arrange_menu(self.popup, name)

    def pick_member(self, team: str, session: str) -> None:
        """A member in the Teams panel's space: its session picked in the list (the Preview follows; d and H act
        on it); its team's card when it has no session. A lone session (team ''): its session only."""
        self.new_team_shown = None  # this one picked meanwhile: the team just made does not take the keys from it
        self.run_command(commands.Command("session", team, target=session) if session
                         else commands.Command("team", team, target=team))
        if self.view == "board":
            self.board.mean(session)
        if self.workspace_mode == "canvas":
            self._drawer_dirty = False
            self.show_pick(session or VM.TEAM_CARD + team)  # one with no head in Space too
            self.canvas.open_preview()
            self._sync_right_hud(session or (VM.TEAM_CARD + team))

    def _start_team_by_name(self, name: str) -> None:
        snap = self.snap
        state = snap.team_states.get(name) if snap is not None else None
        if state is not None:
            self.front.start_team(state.team, self.members_now(state))

    def member_menu(self, team: str, session: str, at: QPoint) -> None:
        """A dot right-clicked in the Teams panel: picked (pick_member), then its menu, with Canvas Space
        Resume team / Pin / Unlink / Introduce actions appended when relevant."""
        self.pick_member(team, session)
        self.pick_menu(at)
        if self.workspace_mode == "canvas" and self.popup is not None:
            snap = self.snap
            if team and snap is not None and team in snap.team_states:
                state = snap.team_states[team]
                if actions.start_team(state.team, self.members_now(state), self.front.recent()).launches:
                    self.popup.line()
                    label = f"Start team {team}" if not VM.members_open(state, snap.sessions) else f"Start rest of {team}"
                    self.popup.act(label, partial(self._start_team_by_name, team), key="s", lines="team")
            woken = self.wake_offer(session) if session else None
            if woken is not None:
                self.popup.line()
                self.popup.act(f"{woken.label}: read its unread messages", partial(self._wake_from_menu, session),
                               lines="mail", why=NOT_WOKEN.get(woken.why, "not now") if woken.why else None, full=woken.why,
                               tip=woken.tip)
            if session:
                has_rel = any(session in p for p in self.canvas_links)
                self.popup.line()
                pinned = self.teams.space.is_pinned(session)
                self.popup.act("Unpin position" if pinned else "Pin position", partial(self.canvas_toggle_pin, session), lines="pin")
                if team:
                    self.canvas_arrange_menu(self.popup, team)
                if team or has_rel:
                    if team:
                        self.popup.act(f"Introduce team {team} (connect live)", partial(self.introduce_team, team), lines="introduce")
                    lbl = f"Unlink from team {team}" if team else "Remove visual link"
                    self.popup.act(lbl, partial(self.canvas_unlink_node, team, session), lines="unlink")

    def _wake_from_menu(self, session: str, _checked: bool = False) -> None:
        self.wake_member(session)

    def focus_picked(self, key: str) -> None:
        """A team's row picked in the Table by you (a click, the arrows): the Teams panel eases onto that team. The
        row the Table picks itself as a reading lists the sessions again (the first one, the next for a row gone)
        moves nothing."""
        if key.startswith(VM.TEAM_CARD) and not self.listing:
            self.teams.space.focus(key[len(VM.TEAM_CARD):])

    def motion_changed(self) -> None:
        """View ▸ Reduce motion picked (or b made Bit calm, or lively again): the Teams panel, the table and Bit
        move as it says now."""
        self.teams.set_motion(teamgraph.motion())
        self.table.set_motion(teamgraph.motion())
        self.last_hour.set_motion(teamgraph.motion())
        self.board.set_motion(teamgraph.motion())
        self.canvas.set_motion(teamgraph.motion())
        self.pet.set_motion(teamgraph.motion())
        if self._update_card is not None:
            self._update_card.set_motion(teamgraph.motion(), self.pet.way != "away")

    def bit_key(self) -> None:
        """b: Bit lively, calm or away, in turn, as the terminal's b (one choice for both: config.json "mascot");
        calm, the team views go calm with it (teamgraph.motion)."""
        way = bitpet.next_way(self.pet.way)
        saved = bitpet.save_way(way)
        self.pet.way = way
        self.motion_changed()
        said = bitpet.SAID[way]
        self.say(said if saved else f"{said} {NOT_SAVED}", 3 if saved else 8)

    def bit_reacts(self, how: str, session_id: str) -> None:
        """A session needing you (front's alert) or done (celebrate): Bit walks to its card on the board or its
        row in the table and calls or cheers there; on the board, a card gone to another lane, it carries the
        card's picture there (bitpet.Pet.needs_you, done). Where the card was is read now; where it is, once the
        board or table has moved it (this reading's refilter). A hidden session sends it nowhere: Bit counts only
        the ones in sight (bitpet.mood), as the terminal's."""
        if self.snap is not None and session_id in self.snap.hidden:
            return
        self.free_bit()

        def where_now() -> QRect | None:
            return self.spot_of(session_id)

        if how == "alert":
            self.pet.needs_you(where_now, session_id)
            if len(self.pet.wanting) > 1 and self.in_canvas_space():  # it goes up to one of them: which, and how many
                name = self.teams.space.name_of(self.pet.wanting[0])
                self.say(f"{len(self.pet.wanting)} need you" + (f", {name} the longest" if name else ""), 10,
                         kind=bitsays.NEEDS, spoken=self.spoken_of(self.pet.wanting))
        elif how == "celebrate":
            at = self.spot_of(session_id)
            card = (self.board.picture_of(self.board.card_of(session_id))
                    if at is not None and self.view == "board" else None)
            self.pet.done(at, card, where_now, session_id)

    def spot_of(self, session_id: str) -> QRect | None:
        """Where Bit goes for a session, on the screen: in Canvas Space mode, directly onto the node in
        GraphSpace (jetpack spatial guide!); otherwise its card on the board or its face in its row of the Table."""
        if not self.pet.isVisible():
            return None
        if self.workspace_mode == "canvas" and self.canvas.mode == "space":
            return self.teams.space.node_global_rect(session_id)
        if self.workspace_mode == "classic":
            dock = self.docks["Sessions"]
            if not self.sessions_in_front or dock.isFloating():
                return None
        if self.view == "board":
            card = self.board.card_of(session_id)
            lane = self.board.place_of(card)
            if lane is None:
                return None
            edge = self.board.edge_of(card)
            return QRect(lane.left(), lane.top() if edge is None else edge, lane.width(), 1)
        if self.view == "live":
            return self.last_hour.place_of(session_id)
        table, key = self.table, session_id
        members = table.listing.grouped.members if table.listing is not None else {}
        if key not in table.keys and key in members:
            key = rowwords.TEAM_ROW + members[key][0]
        if key not in table.keys or not table.isVisible():
            return None
        row = table.visualRect(table.grid.index(table.keys.index(key), 0))
        port = table.viewport()
        if not row.isValid() or row.bottom() < 0 or row.top() >= port.height():
            return None  # scrolled away
        face = table.spots.get(session_id)
        if face is None:  # not painted yet
            return QRect(port.mapToGlobal(QPoint(0, row.top())), QSize(port.width(), row.height()))
        wide = bitpet.SPRITE_W + 2 * bitpet.EDGE  # Bit stands under its face
        return QRect(port.mapToGlobal(QPoint(round(face[0].at.x()) - wide // 2, row.top())), QSize(wide, row.height()))

    def bit_area(self) -> QRect:
        """Where Bit lives, in the window: all of it under the top bar, over the key bar."""
        top = self.menuWidget().geometry().bottom() + 1 if self.menuWidget() is not None else 0
        bottom = self.statusBar().geometry().top() if self.statusBar().isVisible() else self.height()
        return QRect(0, top, self.width(), max(0, bottom - top))

    def sessions_seen(self, shown: bool) -> None:
        """The Sessions panel in front or not, as Qt says (behind a tab it stays isVisible): Bit walks only to
        a card or row in sight."""
        self.sessions_in_front = shown

    def show_teams(self) -> None:
        """The Teams panel to the front (back where it was, if it was closed), the keys in it: T, Enter on a
        team's card, a team just made."""
        if self.workspace_mode == "canvas":
            self.canvas.set_mode("space")
            self.teams.space.setFocus()
            return
        dock = self.docks["Teams"]
        dock.show()
        dock.raise_()
        self.teams.space.setFocus()

    def teams_in_front(self) -> bool:
        """The Teams panel shown with the keys in it (T brought it, or a click)."""
        if self.workspace_mode == "canvas":
            return self.canvas.mode == "space" and self.teams.space.hasFocus()
        return self.docks["Teams"].isVisible() and self.teams.space.hasFocus()

    def keys_on_team(self) -> bool:
        """Whether s, h, x and the like are for the team the Teams panel is on: the keys are in it, and it is not one
        head picked in Space they are for, whose name the Preview says."""
        if self.for_pick or not self.teams_in_front():
            return False
        if self.workspace_mode != "canvas":
            return True
        picked = self.picked_now()  # Space's own: a head, a team in focus, or the one the Preview shows
        return not picked or picked.startswith(VM.TEAM_CARD)

    def teams_key(self) -> None:
        """T: the Teams panel to the front (show_teams); with it in front already, a new team (new_team), as the
        terminal dashboard's T lists the teams and makes a new one."""
        if self.teams_in_front():
            self.new_team()
            return
        self.show_teams()
        self.say_where(TEAMS_SAID)

    # --- n and T: fresh sessions, a new team -------------------------------------------------------------

    def _working_teams(self) -> list[tuple[teams.Team, set[str]]]:
        snap = self.snap
        working: list[tuple[teams.Team, set[str]]] = []
        for state in snap.team_states.values() if snap is not None else []:
            open_now = {name for name, s in self.members_now(state).items() if s is not None and s.exit is Exit.RUNNING}
            if open_now:
                working.append((state.team, open_now))
        return working

    def _open_unified(self, initial_mode: str, ticked: set[str], initial_folder: str = "") -> None:
        snap = self.snap
        found = newforms.projects(list(snap.sessions.values()) if snap is not None else [])
        asked = unifiednew.UnifiedNewDialog(
            self, found, ticked, set(teams.load(UI_TRIES)), self._working_teams(),
            self.asker, self.accent, initial_mode=initial_mode, initial_folder=initial_folder, drafts=self.drafts,
            tint=self.teams.space.next_tint(), worn=self.worn_tints(),
        )
        asked.said.connect(self.tell_note)
        asked.accounts_wanted.connect(partial(self.accounts_from_new, asked))
        asked.session_requested.connect(self.start_unified_sessions)
        asked.heads_go.connect(lambda heads, tint: self.keep_heads(heads, tint, asked.picked_tint))  # just before team_made
        asked.team_made.connect(self.team_made)
        asked.open()

    def new_sessions_key(self) -> None:
        """n: unified New session / team dialog opened in Session mode, on the rail's project."""
        ticked = {self.project} if self.project != VM.ALL_PROJECTS else set()
        self._open_unified(unifiednew.SESSION_MODE, ticked)

    def start_unified_sessions(self, request: unifiednew.SessionRequest) -> None:
        """Session mode submission: one fresh session per ticked folder with the prompt kept whole."""
        if not request.folders:
            return
        self.engine.open(unifiednew.build_launches(request), failed=self.drafts.give_back)

    def start_new(self, request: newforms.Request) -> None:
        """Legacy newforms.Request launcher (kept for callers constructing requests directly)."""
        if not request.folders:
            return
        try:
            built = newforms.build(request, UI_TRIES)
        except Busy as error:
            self.tell_note(actions.Note(teams.not_saved_words("Nothing was started", error), "warning", 8))
            return
        if built.team is None:
            self.engine.open(built.launches)
            return
        self.front.open_team(built.team, built.launches)
        self.show_new_team(built.team.name)

    def new_team(self) -> None:
        """T again with the Teams panel in front (teams_key), or New team in its head: unified dialog
        opened directly in Team mode on team_folder."""
        folder = self.team_folder()
        ticked = {folder_key(folder)} if folder else set()
        self._open_unified(unifiednew.TEAM_MODE, ticked, initial_folder=folder)

    def team_folder(self) -> str:
        """Where T's new team starts: the project the rail narrows to, else the picked session's folder (a
        picked team's: its own), else your home."""
        snap = self.snap
        if snap is None:
            return str(Path.home())
        if self.project != VM.ALL_PROJECTS:
            found = next((s.cwd for s in snap.sessions.values() if s.cwd and folder_key(s.cwd) == self.project), "")
        elif (team := self.picked_team()) is not None and team in snap.team_states:
            found = snap.team_states[team].team.cwd
        else:
            picked = snap.sessions.get(self.picked_now())
            found = picked.cwd if picked is not None else ""
        return found or str(Path.home())

    def keep_heads(self, heads: object, tint: str, picked: str = "") -> None:
        self.new_heads = heads, tint, picked

    def team_made(self, made: object) -> None:
        """The new team's Ctrl+S: saved under the teams' lock (UI_TRIES), started, its members first and the
        lead last, and shown in the Teams panel; not made, and that is said, while another tabmancer changes the
        teams, teams.json can't be read, or a team of that name was made meanwhile. A goal a team at work has
        already (Tell: its lead, or the peer it concerns, is told) or adds to (Join: the members join and open, and
        it is told), as the terminal's T does (teamkeys.TeamKeys, one copy): the message typed into its tab once it
        waits for you. With typing into tabs off (front.TYPES_INTO_TABS) neither: said, its words on the
        clipboard."""
        if isinstance(made, TellTeam):
            if self.front.types_in([], made.message):  # the terminal's Tell: typed in once it waits, a closed one opens
                if not self.front.team_keys().tell_team(made.team, made.to, made.message):
                    self.drafts.give_back()
                return
            self.tell_note(actions.Note(TELL_ELSEWHERE.format(team=made.team, to=made.to), "warning", 14))
            return
        if isinstance(made, JoinTeam):
            if self.front.types_in([], made.goal):  # the terminal's join: the goal grows, they open, it is told
                if not self.front.team_keys().join_team(made):
                    self.drafts.give_back()
                return
            self.tell_note(actions.Note(JOIN_ELSEWHERE.format(team=made.team), "warning", 14))
            return
        if not isinstance(made, teams.Team):
            return
        (heads, tint, chosen), self.new_heads = self.new_heads, ([], "", "")
        try:
            teams.make(made, UI_TRIES)  # a team of that name made meanwhile: Taken
        except Busy as error:
            self.drafts.give_back()
            self.tell_note(actions.Note(f"{teams.not_saved_words(f'{made.name} was not made', error)} {TYPED_KEPT}", "warning", 10))
            return
        if chosen:
            self.keep_tint(made, chosen)
        self.front.open_team(made, teams.start(made, {}))
        self.show_new_team(made.name)
        facemarks.greet(made, keep=not self.demo)
        self.teams.space.arrive(made, [(head.name, head.at, head.r) for head in heads], tint)

    def show_new_team(self, name: str) -> None:
        """A team just made: the Teams panel to the front, on that team as soon as a member of it is open, and its
        row picked once a reading shows it, for NEW_TEAM_SECONDS."""
        self.new_team_shown = (name, time.monotonic() + NEW_TEAM_SECONDS)
        self.show_teams()
        self.teams.space.focus(name)
        self.pick_new_team()

    def pick_new_team(self) -> None:
        """The team just made: picked once a reading has it (each reading asks), then forgotten; forgotten too
        once NEW_TEAM_SECONDS have gone by, or another team is picked meanwhile (pick_team)."""
        if self.new_team_shown is None:
            return
        name, deadline = self.new_team_shown
        snap = self.snap
        if time.monotonic() > deadline:
            self.new_team_shown = None
        elif snap is not None and any(view.name == name for view in snap.view.teams):
            self.pick_team(name)

    # --- the keys that reach past the window -------------------------------------------------------

    def open_key(self) -> None:
        """Enter: from the words' box or the rail, back to the sessions. Else the ticked sessions open, or
        the picked one: an open one's tab comes to the front, and on a team's card the Teams panel comes to the
        front, eased onto it (as Enter on its row opens the team's view in the terminal); a closed one opens on the
        second press (enter_team), in Space the rest of one at work too."""
        if (self.filter_box.hasFocus() or self.rail.projects.hasFocus()
                or (hasattr(self, "canvas") and self.canvas.top_hud.search_input.hasFocus())):
            self.back_to_board()
            return
        snap = self.snap
        if snap is None:
            return
        in_space, ticks = self.in_canvas_space(), self.ticks(opening=True)
        team = self.picked_team()
        if team is not None and not ticks:
            state = snap.team_states.get(team)
            starts = (state is not None and (not VM.members_open(state, snap.sessions) or in_space and self.workspace_mode == "canvas")
                      and actions.start_team(state.team, self.members_now(state), self.front.recent()).launches)
            if starts and in_space and self.for_pick:  # a button's or a menu's: the click is a yes
                self.front.start_team(state.team, self.members_now(state))
                return
            if starts and not self.for_pick:  # its button and its menu say Focus in Teams, and do that
                self.enter_team(state)
                if self.workspace_mode == "canvas":
                    return
            self.show_teams()
            self.teams.space.focus(team)
            return
        chosen = self.chosen(opening=True)
        if not chosen:
            self.say("Pick a session first, or tick some with Space.")
        elif not ticks and chosen[0].status is Status.RUNNING:
            self.opener.go_to(chosen[0])
        else:
            self.open_all(chosen, snap)

    def open_all(self, chosen: list[Session], snap: DashSnapshot) -> None:
        for item in chosen:
            warn = actions.resume_account_warning(item)
            if warn:
                self.say_note(warn, 8, "warning")
                break
        self.opener.open(chosen, snap)

    def open_ticked(self) -> None:
        """A click on how many are ticked, in Space too, where Enter is about the head: every one of them opens."""
        snap = self.snap
        if snap is not None and (chosen := [s for s in snap.sessions.values() if s.session_id in self.selected]):
            self.open_all(chosen, snap)

    def enter_team(self, state: teams.TeamState) -> None:
        """Enter on a closed team, in the List or in Space: the second press opens all of it; any other key, a click or some
        seconds take the first back (TeamKeys.enter)."""
        app = QApplication.instance()
        app.removeEventFilter(self.other_key)
        self.front.team_keys().enter(state.team, self.members_now(state))
        if self.front.team_keys().entered is not None:
            app.installEventFilter(self.other_key)

    def took_open(self, opened) -> None:
        """What an Enter came to (actions.Opened): the ones opened, or open already, unticked; said (the
        demo's tell says it there); with no terminal that opens tabs, the commands on the clipboard. Read
        again soon: the new ones show open."""
        self.selected -= opened.opened_ids | opened.skipped_ids
        self.show_ticked()
        if opened.leftover:
            QApplication.clipboard().setText("\n".join(opened.leftover))
        note = self.opener.took(opened)
        if note is not None and not (self.demo and opened.opened):
            self.say_note(note.words, note.seconds or 4, note.severity)
        if opened.opened or opened.skipped:
            self.after_open.start(AFTER_OPEN_MS)
        self.raisedesk.begin(opened.resumed_ids, self.snap)

    def cycle_mode(self) -> None:
        """m: how the picked session opens next (resume, auto-continue, fork, new), as its preview and the
        Table's Open as column say it."""
        snap = self.snap
        session = snap.sessions.get(self.picked_now()) if snap is not None else None
        if session is None or not self.opener.cycle(session):
            self.say("m changes how a closed session opens: pick one.")
            return
        self.refilter()

    def handover_key(self) -> None:
        """h: the picked session handed over to a fresh one that starts from a full handover, as the terminal
        dashboard's h does it (Engine.handover: the checks, the dialog, a busy one queued till it finishes,
        the handover written on a thread). h again on one queued from here: not after all. On a team: the
        whole team, twice (Engine.team_handover: its lead writes the handover and the line-up on a thread,
        the team handover dialog shows them, Ctrl+S there starts the new generation); a handover written
        and not taken yet is shown again."""
        snap = self.snap
        if snap is None:
            return
        state = self.team_at_hand(panel_else=False)  # the Teams panel's with the keys on it, else a team picked
        if state is not None:
            self.engine.team_handover(state.team, self.members_now(state))
            return
        gone = self.picked_team()
        if gone is not None and not self.keys_on_team():
            self.say_note(TEAM_GONE.format(team=gone), 6, "warning")  # its card not yet taken away by a reading
            return
        session = None if self.keys_on_team() else snap.sessions.get(self.picked_now())
        if session is None:
            self.say("h hands a session over to a fresh one: pick one.")
            return
        self.engine.handover(session)

    def stats_key(self) -> None:
        """u: the stats (StatsDialog: statsmodel.py's counting and words, one copy with the terminal's u
        screen), over the report the store counted; said while it has not counted yet."""
        snap = self.snap
        if snap is None or snap.report is None:
            self.say(NOT_COUNTED.format(key="u"))
            return
        tints = {team: tint for team, tint in self.teams.space.tints.items() if tint}  # the colours Space shows now
        dialog = StatsDialog(self, snap.report, snap.sessions, self.accent, tints=tints, had=self.token_panel.had)
        dialog.picked.connect(self.show_picked)
        dialog.open()

    def show_picked(self, sid: str) -> None:
        """A session picked in the stats: shown in the list, as one picked with Ctrl+K."""
        self.run_command(commands.Command("session", sid, target=sid))

    def wrapped_key(self) -> None:
        """W: tabmancer Wrapped (WrappedDialog), the finished week told by wraptell.told off this thread, its teams and
        projects in the colours they have in Space and on the stats' pages now."""
        if any(isinstance(one, WrappedDialog) and one.isVisible() for one in self.children()):
            return  # a click on the desktop's note, and it is open
        WrappedDialog(self, self.week_teller(), self.accent, still=teamgraph.motion() == "off", first_time=not wraptell.album(),
                      keep=not self.demo).open()

    def week_teller(self) -> Callable[[date, str], Story]:
        """What tells a finished week or month, on another thread: (its last day, the period) -> its Story."""
        return partial(wraptell.told, hues=hues.of_space(self.teams.space.tints, self.token_panel.had))

    def rename_key(self) -> None:
        """r: the picked session renamed, as the terminal dashboard's r does it and in its words (rename.py):
        refused for another CLI, a team's member or a background session; else its name asked for."""
        snap = self.snap
        session = snap.sessions.get(self.picked_now()) if snap is not None else None
        if session is None:
            self.say("r renames a session: pick one.")
            return
        refused = rename.refusal(session)
        if refused:
            self.say_note(refused, 6, "warning")
            return
        self.naming = session
        asked = RenameDialog(self, session, self.accent)
        asked.named.connect(self.rename_to)
        asked.open()

    def rename_to(self, name: str) -> None:
        """The name given: an open session renames itself (renamed from outside, its next turn would write the
        old name back), so /rename goes on the clipboard and its tab comes forward, to paste; a closed one is
        renamed on a thread (Renamer). As the list has it now: it may have opened while the dialog stood."""
        session, self.naming = self.naming, None
        if session is None or name == session.title:
            return
        snap = self.snap
        session = snap.sessions.get(session.session_id, session) if snap is not None else session
        if session.exit is Exit.RUNNING:
            if self.demo:
                self.say(f"Nothing is renamed in the demo. For real, /rename is ready to paste in the tab of {session.project}.", 8)
                return
            told = rename.open_told(session, name)
            QApplication.clipboard().setText(told.clipboard)
            self.opener.go_to(session)
            self.say_note(told.words, float(told.seconds or 4), told.severity)
            return
        self.renamer.rename(session, name)

    def renamed(self, session: Session) -> None:
        """Renamed and read again: said, and in the next reading (no poll reads a closed session again)."""
        note = rename.renamed_note(session.title)
        self.say_note(note.words, float(note.seconds or 4), note.severity)
        self.store.take(session)
        self.poll()

    def rename_failed(self, note: actions.Note) -> None:
        self.tell_note(note)

    def tell_note(self, note: actions.Note) -> None:
        """A note (actions.Note) said by Bit, as loud and for as long as it says."""
        self.say_note(note.words, float(note.seconds or 4), note.severity)

    # --- w and o: workspaces ------------------------------------------------------------------------

    def save_workspace_key(self) -> None:
        """w: the ticked sessions' folders saved as a workspace, its name asked for, as the terminal
        dashboard's w does it and in its words (workspacewords)."""
        snap = self.snap
        chosen = [s for s in snap.sessions.values() if s.session_id in self.selected] if snap is not None else []
        if not chosen:
            self.tell_note(workspacewords.tick_first_note())
            return
        self.workspace_from = chosen
        fresh = {s.session_id for s in chosen if self.opener.modes.get(s.session_id) is Mode.NEW}
        asked = WorkspaceDialog(self, chosen, fresh, workspaces.load(UI_TRIES), self.accent)
        asked.named.connect(self.save_workspace_as)
        asked.open()

    def save_workspace_as(self, name: str) -> None:
        """The name given: the workspace kept (workspaces.keep: the others as the file has them now), each
        folder continued, or new as m set its row; said, or why it was not kept."""
        chosen, self.workspace_from = self.workspace_from, []
        if not chosen or not workspaces.clean_name(name):
            return
        workspace = workspaces.from_sessions(name, chosen, self.opener.modes)
        kept = workspaces.keep(workspace, UI_TRIES)
        self.tell_note(workspacewords.saved_note(workspace) if kept else workspacewords.not_kept_note(workspace.name))

    def open_workspace_key(self) -> None:
        """o: the workspaces saved (WorkspacesDialog), as the terminal dashboard's o lists them."""
        saved = workspaces.load(UI_TRIES)
        if not saved:
            self.tell_note(workspacewords.none_yet_note())
            return
        asked = WorkspacesDialog(self, saved, self.accent)
        asked.chosen.connect(self.open_workspace)
        asked.said.connect(self.tell_note)
        asked.open()

    def open_workspace(self, name: str) -> None:
        """Enter on a workspace: its folders opened on a thread (Opener.open_workspace), with the sessions as
        the list has them now, newest first; what came of it said, as for Enter (took_open)."""
        snap = self.snap
        workspace = workspaces.load(UI_TRIES).get(name)
        if workspace is None or snap is None:
            return
        newest = sorted(snap.sessions.values(), key=lambda s: s.last_active, reverse=True)
        self.opener.open_workspace(workspace, newest, snap.background)

    def prompt_key(self) -> None:
        """p: a prompt for the picked session, as the terminal dashboard's p asks for it (prompting.py): an open
        one's tab comes to the front instead (nothing types into it from outside), one in the background is
        attached to, not prompted; a closed one opens with it, in a new tab (Enter) or the background (Ctrl+B)."""
        snap = self.snap
        session = snap.sessions.get(self.picked_now()) if snap is not None else None
        if session is None:
            self.say("p writes to a session: pick one.")
            return
        if session.status is Status.RUNNING:
            self.opener.go_to(session)
            return
        refused = prompting.refusal(session)
        if refused:
            self.say_note(refused, 6, "warning")
            return
        self.writing_to = session
        view = next((view for view in snap.view.sessions if view.id == session.session_id), None)
        asked = PromptDialog(self, session, self.accent, view.context if view else None, bool(view and view.crowded))
        asked.sent.connect(self.prompt_to)
        asked.open()

    def prompt_to(self, how: str, prompt: str) -> None:
        """The prompt given: sent on a thread (Opener.write), the session as the list has it now (it may have
        opened while the dialog stood: then nothing opens, said)."""
        session, self.writing_to = self.writing_to, None
        snap = self.snap
        if session is None or snap is None:
            return
        self.teams.space.shoot_to_session(session.session_id, prompt)
        self.opener.write(snap.sessions.get(session.session_id, session), how, prompt, snap.background)

    def prompt_sent(self, sent: prompting.Sent) -> None:
        """What a p came to (prompting.Sent): said (the demo's tell says what would have opened), with no
        terminal that opens tabs the command on the clipboard; read again, soon where a tab opened or a
        background session started."""
        if sent.leftover:
            QApplication.clipboard().setText("\n".join(sent.leftover))
        if not (self.demo and sent.outcome == "opened"):
            self.say_note(sent.note.words, float(sent.note.seconds or 4), sent.note.severity)
        if sent.outcome == "elsewhere":
            self.poll()
        elif sent.outcome in ("opened", "started"):
            self.after_open.start(AFTER_OPEN_MS)

    def background_key(self) -> None:
        """B: the background sessions listed (BackgroundDialog), as the terminal dashboard's B lists them, read
        on a thread first (`claude agents --json`)."""
        if not self.listing_background:
            self.listing_background = True
            self.jobs.fetch(OPEN)

    def background_read(self, why: str, found: list[Job] | None) -> None:
        if why != OPEN:
            return  # the list shown, reading itself again
        self.listing_background = False
        if found is None:
            self.say_note(backgroundwords.NO_ANSWER, 8, "warning")
            return
        listed = BackgroundDialog(self, found, self.jobs, self.accent)
        listed.attach.connect(self.attach_job)
        listed.changed.connect(self.poll)  # stopped or removed: shown so at once
        listed.open()

    def attach_job(self, job: Job) -> None:
        """Enter on a background session: a tab attached to it (`claude attach`), opened as any other."""
        self.engine.open([backgroundwords.attach_launch(job)])

    def settings_key(self) -> None:
        """,: which CLIs are listed and the main one (CliSettingsDialog), as the terminal dashboard's ,
        picks them."""
        asked = CliSettingsDialog(self, self.accent)
        asked.saved.connect(self.settings_saved)
        asked.open()

    def clean_up(self) -> None:
        """Settings ▸ Free disk space: the sessions on disk, the picked ones moved to the Recycle Bin
        (CleanupDialog), as `tabmancer cleanup` does; the sessions read again once some moved."""
        listed = CleanupDialog(self, self.accent)
        listed.changed.connect(self.poll)
        listed.open()

    def make_shortcut(self) -> None:
        """Settings ▸ Desktop shortcut: tabmancer's on the desktop, made or made again (write_shortcut, on a thread),
        Bit saying what came of it; once at a time."""
        if self.shortcutter is not None and self.shortcutter.is_alive():
            return
        self.shortcutter = threading.Thread(target=write_shortcut, args=(self.relay,), daemon=True,
                                            name="tabmancer-shortcut")
        self.shortcutter.start()

    def shortcut_made(self, words: str, severity: str) -> None:
        self.say_note(words, 6, severity)

    def settings_saved(self, saved: clis.Saved) -> None:
        """Saved: other CLIs listed now are said, and the list is read again with them (the terminal
        dashboard's reload_sessions); config.json there but unreadable, that nothing was saved."""
        if saved.words:
            self.say_note(saved.words, 4 if saved.kept else 8, "" if saved.kept else "warning")
        if saved.changed:
            self.store.relist()
            self.store.limits_again = True
            self.poll()

    def continue_key(self) -> None:
        """c: the sessions stopped at a usage limit, and what becomes of the ticked ones (limit.LimitDialog, in
        the terminal's words: limitwords). Now and the handover go on from here (Engine.choose: a closed one
        opens with the continue prompt, an open one's is handed to you, WindowFront.types_in); continuing when
        the limit lifts is the dashboard's that acts: offered where this window acts, else the dialog says why."""
        snap = self.snap
        if snap is None:
            return
        account = next((a for a in snap.accounts if a.cli == "claude"), None)
        others = accountwords.other_accounts_words(account.key if account is not None else None)
        asked = limitwords.ask(snap.sessions, snap.limits, account, others, snap.armed)
        if isinstance(asked, actions.Note):
            self.tell_note(asked)
            return
        dialog = limit.LimitDialog(self, asked, self.accent, acts=self.engine.state.acts, types=self.front.types())
        dialog.chosen.connect(partial(self.continue_chosen, asked))
        dialog.open()

    def continue_chosen(self, asked: limitwords.Ask, way: str, ids: list[str]) -> None:
        """The c dialog's answer for the ticked: carried out as the terminal's (Engine.choose); the rows read
        again when it changed them. Where this window acts it saves the sessions to continue itself; where it
        watches, the ones the dashboard that acts continues at their reset stay so (it saves no armed list then):
        gone on now, Bit says so; handed over, not here (STAYS_ARMED, HANDOVER_ARMED)."""
        snap = self.snap
        armed = [s for s in asked.stopped if s.session_id in ids and snap is not None and s.session_id in snap.armed
                 and not self.engine.state.acts]
        names = ", ".join(dict.fromkeys(self.front.who(s) for s in armed))
        if way == "handover" and armed:
            ids = [sid for sid in ids if sid not in {s.session_id for s in armed}]
            self.front.show_bit(alerts.Bit("say", HANDOVER_ARMED.format(names=names), seconds=14))
            if not ids:
                return
        if self.engine.choose(way, ids, asked.stopped, asked.when):
            self.poll()
        if way == "now" and armed:
            self.front.show_bit(alerts.Bit("say", STAYS_ARMED.format(names=names), tone="plain", seconds=10))

    def accounts_key(self) -> None:
        """A (or a click on the top bar's accounts or limits): the Claude accounts you use (AccountsDialog), as the terminal
        dashboard's A lists them, read on a thread first."""
        if not self.reading_accounts:
            self.reading_accounts = True
            self.signin.fetch()

    def accounts_from_new(self, asked: unifiednew.UnifiedNewDialog) -> None:
        """The same over the New window, which stays: a folder added there is one to pick in it at once."""
        self.accounts_over = asked
        self.accounts_key()

    def accounts_read(self, shown: Seen | None) -> None:
        """The accounts read: the dialog, saying how many sessions are stopped at a usage limit only once c,
        which continues them, is done here too. None: they could not be read (said in red): no dialog, and A
        reads them again."""
        self.reading_accounts = False
        over, self.accounts_over = self.accounts_over, None
        if shown is None:
            return
        snap = self.snap
        stopped = sum(1 for s in snap.sessions.values() if VM.at_limit(s)) if snap is not None and "c" in HERE else 0
        new = over if over is not None and isValid(over) and over.isVisible() else None
        asked = AccountsDialog(new or self, shown, stopped, self.accent)
        asked.chosen.connect(self.signin.sign_in)
        asked.folder_chosen.connect(self.signin.sign_in)
        asked.profiles_changed.connect(self.profiles_changed)
        if new is not None:
            asked.profiles_changed.connect(new.accounts_changed)
        asked.open()

    def profiles_changed(self) -> None:
        """The Claude Code folders changed in AccountsDialog: relist sessions & re-read quotas."""
        self.store.relist()
        self.store.read_limits_again()
        self.poll()
        self.say("Claude accounts changed: reading sessions and limits again.", 4)

    def next_waiting(self) -> None:
        """j: the next open session that needs you, else the next one waiting for you: picked in the list
        (on the board, its team's card for a member) and its tab brought to the front."""
        snap = self.snap
        if snap is None:
            return
        session = self.opener.next_waiting(snap.sessions.values())
        if session is not None and self.in_canvas_space():
            self.activity_picked(session.session_id, False)  # its head, as a click on it in Up next
            return
        if session is not None and not self.reveal(session.session_id) and self.narrowed():
            self.clear_filters()  # narrowed away: shown again
            self.reveal(session.session_id)

    # --- one window -------------------------------------------------------------------------------

    def answer_door(self) -> None:
        """A knock: the window in front, and on the view the knock names (`tabmancer live` with the window open)
        as its words come; a knock with none leaves the view. The caller hangs up once it has said them."""
        while (caller := self.door.nextPendingConnection()) is not None:
            caller.readyRead.connect(partial(self.heard_at_door, caller))
            caller.disconnected.connect(partial(self.door_hung_up, caller))
            self.heard_at_door(caller)  # what came with the knock already
        self.come_forward()

    def heard_at_door(self, caller) -> None:
        for word in bytes(caller.readAll().data()).decode("utf-8", "replace").split():
            if word in dict(VIEWS):  # nothing else is taken from a knock
                self.pick_view(word)

    def door_hung_up(self, caller) -> None:
        self.heard_at_door(caller)  # the last words, should they come with the hang-up
        caller.deleteLater()

    def come_forward(self) -> None:
        """`tabmancer desktop` again, the tray's Open or a click on its icon: the window in front, from the tray
        too, with what went there with it (to_tray), and a click on Bit by the clock (peek_now). As large as it was:
        one that was maximised or full screen is that again."""
        self.hidden_in_tray = False
        if self.isMinimized():
            self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
        self.show()
        for aside in self.findChildren(QWidget):
            if aside.property(IN_TRAY):
                aside.setProperty(IN_TRAY, False)
                aside.show()
        self.raise_()
        self.activateWindow()
        self.peek_now()
        self.tell_sign()

    def note_to_tab(self, session: Session) -> None:
        self.opener.go_to(session)

    def note_to_open(self, session: Session) -> None:
        self.open_all([session], self.snap)

    def open_asked(self) -> None:
        """The question you asked for with Ask me opens by itself, once, where it stands in Space: only while you look at
        this window and nothing in it is open or being written."""
        wanted = [one for one in self.inbox.questions_there() if one not in self.asked_shown]
        if not wanted or not self.in_canvas_space() or not self.away.free():
            return
        for one in wanted:
            team, session_id, _at = one
            if session_id in asking.waiting() and self.canvas_answer_spot(session_id) is not None:
                self.asked_shown.add(one)
                self.canvas_answer(team, session_id)
                return

    def keys_back(self) -> None:
        """The line they were in has gone: to what is in sight."""
        (self.shown_now() if self.canvas.mode == "list" else self.teams.space).setFocus()

    def notes_to_space(self) -> None:
        """What waits for you in the inbox, beside your ring in the space: each with the session it is of today. None in the
        classic panels, which have no inbox to read it in."""
        if (snap := self.snap) is not None:
            self.teams.space.set_turn_asks({sid: note.words for sid, note in self.inbox.turn_questions().items()})
            self.teams.space.set_notes(notes_to_you(
                (note, session.session_id if (session := whose(note, snap).session) is not None else "")
                for note in (self.inbox.listed() if self.inbox.seen else ())))

    def canvas_turn_question(self, session_id: str, row: QRect | None = None) -> bool:
        """The question a turn ended with, opened beside its head in Space; beside row (on the screen) in another view."""
        note = self.inbox.turn_questions().get(session_id)
        if note is None:
            return False
        spot = None if row is not None else self.canvas_answer_spot(session_id)
        space = self.teams.space
        if spot is None:  # not in Space just now: beside its row, or in the middle of what is there
            middle = row or QRect(self.canvas.mapToGlobal(self.canvas.rect().center()), QSize(1, 1))
            spot = self.canvas_row_spot(middle, self.canvas)
        if self.note_card is None:
            self.note_card = NoteCard(self.accent, self.canvas)
            self.note_card.gone.connect(space.set_opened)
            self.note_card.note.answered.connect(self.inbox.answer)
            self.note_card.note.tab_wanted.connect(self.inbox.go)
            self.note_card.note.away_wanted.connect(self.inbox.put_away)
            self.note_card.note.away_wanted.connect(self.note_card.hide)
        in_space = row is None and self.canvas_answer_spot(session_id) is not None
        taken = [QRect(self.canvas.mapFromGlobal(space.mapToGlobal(one.topLeft())), one.size())
                 for one in space.head_rects(session_id)] if in_space else []
        panels: list[QRect] = []
        if in_space:  # anywhere on the canvas no panel or head is, not only in the sky between the panels
            spot = spot[0], self.canvas.rect().adjusted(8, 8, -8, -8)
            panels = [QRect(self.canvas.mapFromGlobal(one.topLeft()), one.size()) for one in self.canvas.panels(but=self.note_card)]
        bubble = space.bubble_box_of(session_id) if in_space else None
        by = QRect(self.canvas.mapFromGlobal(space.mapToGlobal(bubble.topLeft())), bubble.size()) if bubble is not None else None
        self.note_card.show_for(self.inbox.slip(note), *spot, lively=space.lively(), taken=taken, by=by, panels=panels)
        card = self.note_card.geometry()
        space.set_opened(session_id, QRect(space.mapFromGlobal(self.canvas.mapToGlobal(card.topLeft())), card.size())
                         if in_space else None)
        self.inbox.box.read(note.id)
        return True

    def note_card_away(self, *_: object) -> None:
        if self.note_card is not None and not self.note_card.isHidden():
            self.note_card.hide()

    def list_questions(self, on: bool) -> None:
        if not self.inbox.list_questions(on):
            self.say(awaycard.NOT_SAVED, 8)
        self.listing.setChecked(self.inbox.questions_too)
        self.notes_to_space()

    def inbox_turns(self) -> dict[str, inbox.Note]:
        return self.inbox.turn_questions() if hasattr(self, "inbox") else {}

    def open_inbox(self) -> None:
        self.inbox.show("")

    def note_calls(self) -> list[str]:
        """Read anew who calls you by a note alone, for Bit; those that did not before."""
        self.bit_notes = self.inbox.calls_with()
        if not self.inbox.seen:
            return []  # nobody calls in the classic window, and back in Space they are no news
        before, self.bit_met = self.bit_met, set(self.inbox.callers())
        return [sid for sid in self.bit_notes if sid not in before]

    def wanting(self) -> list[str]:
        """Who needs you, for Bit: in its tab, or by a note you have not read; each once."""
        snap = self.snap
        waiting = bitpet.wanting(snap.sessions.values(), snap.hidden) if snap is not None else []
        return list(dict.fromkeys([*waiting, *self.inbox.callers()]))

    def tell_bit(self) -> None:
        """How many are at work and how many need you, to Bit here and by the clock: it calls while one does, but for a
        question."""
        snap = self.bit_read = self.snap
        if snap is None:
            return
        self.tell_peek()
        self.pet.set_mood(bitpet.mood(snap.sessions.values(), snap.hidden)[0], len(self.wanting()),
                          asking=sum(VM.needs_attention(snap.sessions[sid]) for sid in bitpet.questions(snap.sessions.values(), snap.hidden)))

    def notes_to_bit(self) -> None:
        """A note read or put away between two readings: one less may need you. (A reading tells Bit itself, once the news
        has sent it on its way.)"""
        if self.snap is not None and self.snap is self.bit_read:
            self.note_calls()
            self.pet.set_wanting(self.wanting())
            self.tell_bit()

    def note_calls_bit(self, session_id: str) -> None:
        """A new note that needs something of you: Bit says it and goes there, as for a session that waits in its tab."""
        spoken = self.spoken_of((session_id,))
        if spoken is not None:
            self.say(spoken.words, 10, kind=bitsays.NEEDS, spoken=spoken)
        self.bit_reacts("alert", session_id)

    def tell_sign(self) -> None:
        """How many need you, whatever the list shows, in the inbox too: on the taskbar's button and in the tray."""
        snap = self.snap
        count = 0 if snap is None else len({sid for sid, s in snap.sessions.items() if VM.needs_attention(s) and sid not in snap.hidden}
                                           .union(self.inbox.callers()))
        self.sign.tell(self, count)
        if self.tray is not None:
            self.tray.tell(count)

    def peek_now(self) -> None:
        """Bit by the clock (desktop.peek) while the window is away, minimised or in the tray (b away: it knows,
        and shows none); none while the window is in sight."""
        away = (self.isMinimized() and self.isVisible()) or self.hidden_in_tray
        if away and self.peek is None:
            self.peek = peek.Peek(self.accent)
            self.peek.forward.connect(self.come_forward)
            self.peek.opened.connect(self.peek_picked)
            self.peek.wrapped.connect(self.peek_wrapped)
            self.peek.home.connect(self.bit_home)
            self.peek.names_asked.connect(self.names_action.trigger)
            self.peek.says_changed.connect(self.says_changed)
            self.tell_peek()
            self.pet.set_peek(self.peek)
        if self.peek is not None:
            self.tell_peek()
            if away:
                self.pet.lend("taskbar")
            place = self.screen().availableGeometry() if self.isMaximized() or self.isFullScreen() else self.normalGeometry()
            self.peek.set_away(away, self.screen(), place.topLeft() + (self.pet.last_at or QPoint(place.width() // 2, place.height() // 2)))  # Bit comes from where it stood

    def bit_home(self, seen: bool) -> None:
        """Bit gone from the taskbar, the window back (seen: it went down behind the edge): it comes up here."""
        below = self.peek.geometry().center().x() if self.peek is not None else 0
        self.pet.give_back("taskbar", QPoint(self.mapFromGlobal(QPoint(below, 0)).x(), self.height() + bitpet.SPRITE_H) if seen else None)

    def tell_peek(self) -> None:
        """Who needs you and who is at work, for Bit by the clock, with the faces and colours they have in Space."""
        snap = self.snap
        if self.peek is None or snap is None:
            return
        names = peeknews.names_on()
        listed = [s for sid, s in snap.sessions.items() if sid not in snap.hidden]
        needs = [snap.sessions[sid] for sid in self.wanting() if sid in snap.sessions] if names else []
        self.peek.know(peeknews.needing(needs, partial(panelpeople.faces_for, self.teams.space, snap), self.bit_notes),
                       bitpet.at_work(listed), names)

    def peek_picked(self, session_id: str) -> None:
        """A click on one that needs you, in Bit's list by the clock: its tab, or the note it left."""
        session = self.snap.sessions.get(session_id) if self.snap is not None else None
        if session_id in self.bit_notes:
            self.come_forward()
            self.inbox.show(session_id)
        elif session is not None:
            self.front.go_to_tab(session)

    def peek_wrapped(self) -> None:
        """A click on the week's present by the clock: the window, and Wrapped."""
        self.pet.gift_due = None  # taken here: Bit in the window brings no second one
        self.come_forward()
        self.wrapped_key()

    def set_names(self, on: bool) -> None:
        """Settings ▸ Names at the taskbar: who needs you and what for, on Bit's card there."""
        if not peeknews.set_names(on):
            self.names_action.setChecked(peeknews.names_on())
            self.say(NOT_SAVED, 8)
            return
        self.tell_peek()
        self.say("While the window is away, Tabmancer's card says who needs you and what for, over your other programs." if on else
                 "While the window is away, Tabmancer's card says how many need you, no names.", 7)

    # --- the window -------------------------------------------------------------------------------

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.columns.resized()
        self.fit_accounts()
        if self._tour is not None and self._tour.isVisible():
            self._tour.reposition()
        self.place_update_card()
        if hasattr(self, "away") and self.away.card is not None:
            self.away.card.place()

    def start_tour(self) -> None:
        """The Quick Tour over the window, from its first card; in the canvas window over Space, which it speaks of. A card
        that only asks or tells something goes aside for it, and comes back after it."""
        if self.closed:
            return
        if self._tour is not None:
            self._tour.finished.disconnect(self._tour_finished)  # it begins anew, nothing is over
            self._tour.dismiss()
        overlay = tour.TourOverlay(self, self.accent)
        overlay.finished.connect(self._tour_finished)
        self._tour = overlay
        self.put_day_card_away()
        card = self._update_card
        if card is not None and (card.new is not None or card.now.stage == ""):
            if card.new is not None:
                self.new_here = card.new
            else:
                self._pending_update = (card.now.version, self._update_command)
            card.put_away()
        overlay.show()
        overlay.reposition()
        overlay.raise_()
        overlay.setFocus()

    def _tour_finished(self) -> None:
        self._tour = None
        if not self.demo:
            frame.save_tutorial_seen(True)
        self.next_card()

    def check_updates_now(self) -> None:
        """Help ▸ Check for updates…: ask PyPI on a worker thread and let Bit announce any newer release. One under way,
        or ready: its card again."""
        if self.updater is not None and self.updater.progress.stage not in updatecard.OVER:
            self.open_update_card()
            return
        if self.demo:
            self.say("Not in the demo: PyPI is not asked.", 5)
            return
        if self._update_checker is not None and self._update_checker.is_alive():
            self.say("Already checking PyPI for updates…", 3)
            return
        self.say("Checking PyPI for a newer tabmancer…", 4)
        relay = self.relay

        def worker() -> None:
            found, cmd, is_newer = updates.check_now()
            try:
                relay.update_checked.emit(found, cmd, is_newer)
            except RuntimeError:
                pass

        self._update_checker = threading.Thread(target=worker, daemon=True, name="tabmancer-update-check")
        self._update_checker.start()

    def _update_check_done(self, found: str | None, cmd: str | None, is_newer: bool) -> None:
        if found is None:
            self.say("Could not reach PyPI to check for updates.", 5, look.AMBER)
            return
        if is_newer:
            self.front.show_newer(found)
            self.show_update(found, cmd or "uv tool upgrade tabmancer")
            return
        self.say(f"You're on the latest tabmancer ({__version__}).", 5, look.GREEN)

    def show_update(self, version: str, command: str, *, defer_while_loading: bool = False) -> None:
        """A newer tabmancer is out: its card (updatecard), once Bit is on its floor (found during the first reading) and the
        tour is over (next_card). command: what upgrades by hand."""
        if self.closed:
            return
        if defer_while_loading and (self._tour is not None or not self.bit_is_down()):
            self._pending_update = (version, command)
            return
        self._pending_update = None
        if self.updater is None or self.updater.progress.stage in updatecard.OVER:
            self.updater = updating.Updater(version, self.update_moved.emit)
            self.update_held = False
        self._update_command = command
        self.open_update_card()
        if self.update_wanted:
            self.update_now()

    def bit_is_down(self) -> bool:
        """The first reading's flight is over."""
        return self.loading is None or self.loading.down

    def next_card(self) -> None:
        """The cards that come by themselves, one at a time and none over the tour: what is new here, a newer version, and
        which day you want your Wrapped on."""
        if self.closed or self._tour is not None or self._update_card is not None or not self.bit_is_down():
            return
        if self.new_here is not None:
            new, self.new_here = self.new_here, None
            self.open_update_card(new)
        elif self._pending_update is not None and self.snap is not None:
            self.show_update(*self._pending_update)
        else:
            QTimer.singleShot(ASK_AFTER_MS, self.ask_wrapped_day)

    def tell_newer(self, version: str) -> None:
        """A newer version, told on the desktop too while this window is not the one you look at."""
        if self.tray is not None and not self.isActiveWindow() and toast.enabled() and updates.upgrade_argv() is not None:
            self.tray.note(f"tabmancer {version} is out", tray.NEWER, self.update_now)

    def update_now(self) -> None:
        """The desktop's note was clicked: the window in front, and the update begins, as with its card's Update."""
        self.come_forward()
        self.update_wanted = self._pending_update is not None
        if self.update_wanted and self._tour is not None and self.bit_is_down():
            self.show_update(*self._pending_update)  # it waited for the tour: you want it now
            return
        if self.update_wanted or self.updater is None:
            return  # still loading: once its card is there (show_update)
        self.open_update_card()
        if self.updater.progress.stage in updatecard.OVER:
            self._update_card.press("Update")

    def open_update_card(self, new: tuple[str, tuple[str, ...]] | None = None) -> None:
        """The card of the update there is, at the stage it is in; new: what is new in this version instead, told once."""
        if self._update_card is not None:
            if new is None and self._update_card.new is None and self._update_card.updater is self.updater:
                self._update_card.raise_()
                return
            self._update_card.put_away()
        self.put_day_card_away()  # one at a time: it asks again after this one
        card = updatecard.UpdateCard(self, self.accent, self.updater, command=self._update_command, new=new,
                                     motion=teamgraph.motion(), with_bit=self.pet.way != "away")
        card.restart.connect(self.put_update_in_place)
        card.later.connect(self.hold_update)
        card.closed.connect(self.update_card_closed)
        card.seated.connect(self.bit_seated)
        card.moved.connect(self.update_card_moved)
        card.needs.connect(self.card_needs)
        card.grower.finished.connect(self.bit_to_update_card)
        self._update_card = card
        self.place_update_card()
        card.open()
        if self.pet.stage is not None:
            self.pet.stage.raise_all()
        if card.motion != "full":
            self.bit_to_update_card()

    def room_for_card(self) -> None:
        """The inbox leaves the card that stands on the bar the room it needs, and has it back when the card goes."""
        card = self._update_card
        self.canvas.set_card_room(*(card.room() if card is not None and card.high else
                                    (self._day_card.high,) if self._day_card is not None else ()))

    def card_needs(self) -> None:
        if (card := self._update_card) is not None:
            self.room_for_card()
            card.corner(*self.corner_for(card.wide))

    def place_update_card(self) -> None:
        self.room_for_card()
        for card in (self._update_card, self._day_card):
            if card is not None:
                card.place(*self.corner_for(card.wide))
        if self._day_card is not None and self._day_card.bit:
            self.pet.seat = self._day_card.bit_at()
            self.pet.speak()

    def corner_for(self, wide: int) -> tuple[int, int, int]:
        """Where a card's lower right corner is, and how far up it may go: in the empty part of the right column, on the
        bars under it; left of the Preview while that is open. Over the list, and in the classic window's Sessions panel,
        only its words, in the lower corner: a scene would cover rows."""
        if self.workspace_mode == "canvas":
            canvas = self.canvas
            at = canvas.mapTo(self, QPoint(0, 0))
            right, floor, top = canvas.width() - MARGIN, canvas.height() - MARGIN, SKY_TOP
            if canvas.preview_open:
                right = canvas.slides[canvas.right_hud].at.x() - MARGIN  # where it stands, not where it glides now
            for bar in (canvas.zoom_hud, canvas.bottom_hud, canvas.many_hud):
                if bar.isVisibleTo(canvas) and bar.x() < right and bar.geometry().right() > right - wide:
                    floor = min(floor, bar.y() - MARGIN)
            up = canvas.activity_hud
            if canvas.inbox_hud.isVisibleTo(canvas) and canvas.mode == "space":
                up = canvas.inbox_hud  # it stands under Up next
            if up.isVisibleTo(canvas) and not canvas.preview_open and up.geometry().right() > right - wide:
                top = min(floor, up.geometry().bottom() + 1 + MARGIN)
            if canvas.mode != "space":
                top = floor
            return at.x() + right, at.y() + floor, at.y() + top
        dock = self.docks["Sessions"]
        within = dock.geometry() if dock.isVisibleTo(self) and not dock.isFloating() else self.bit_area()
        return within.right() - MARGIN, within.bottom() - MARGIN, within.bottom() - MARGIN

    def update_card_moved(self) -> None:
        """The card grows or moves: its upper edge is a floor for Bit, and Bit's words go with it."""
        card = self._update_card
        if card is None or self.pet.stage is None:
            return
        if card.scene is not None:
            self.pet.seat = card.bit_at()
            self.pet.speak()
        else:
            self.pet.stage.later.start()  # the floors read again

    def bit_to_update_card(self) -> None:
        """Bit onto the card's upper edge, while it says something new and has no Bit in it."""
        card, pet = self._update_card, self.pet
        if (card is None or card.scene is not None or not (card.new or card.now.stage == "") or not pet.isVisible()
                or pet.way == "away" or pet.settle_in() is None):
            return
        if card.motion == "off":
            pet.wait_on(card, 0.9)
            pet.draw()
            return
        pet.life.set_ledges(pet.ledges())
        edge = next((ledge for ledge in pet.life.ledges if ledge.name == card.objectName()), None)
        if edge is not None and not pet.life.holding():
            pet.life.run_to((edge.holds(edge.right - 2), edge.y), "wave")
            pet.resume()

    def bit_to_card(self, panel: QWidget) -> None:
        """Bit onto the upper edge of the card in the window's middle: by jetpack, or calm and still at once."""
        pet = self.pet
        if pet.way == "away" or not pet.isVisible() or pet.settle_in() is None or pet.life.holding():
            return
        if teamgraph.motion() != "full":
            if pet.wait_on(panel, 0.86) and pet.life.action in bitpet.AIR:
                pet.life.fall_now()  # it was on its way somewhere
            pet.draw()
            return
        pet.life.set_ledges(pet.ledges())
        edge = next((ledge for ledge in pet.life.ledges if ledge.name == panel.objectName()), None)
        if edge is not None:
            life = pet.life
            life.goal, life.ahead, life.then, life.pace = None, None, "wave", "hurry"
            life.hop_to((edge.holds(edge.left + 0.86 * (edge.right - edge.left)), edge.y), edge.name, jetpack=True)
            life.left = life.hop_for = min(life.left, CARD_FRAMES)
            pet.resume()

    def bit_seated(self, seated: bool) -> None:
        """Bit in the card, and the window's own out of sight; or it is back, where the card's edge was."""
        card, pet = self._update_card, self.pet
        if seated and card is not None:
            pet.seat = card.bit_at()
            pet.lend("update")
        elif not seated:
            pet.seat = None
            if card is not None and pet.wait_on(card, 0.5):
                pet.life.fall_now()  # it was hidden on its way somewhere: standing on the edge now
            pet.give_back("update")
            pet.refloor()

    def free_bit(self) -> None:
        """A session needs you, or is done: Bit out of the update's card, to go there."""
        if self._update_card is not None and self._update_card.scene is not None:
            self._update_card.fold()

    def update_told(self, now: updating.Progress) -> None:
        """Where the update is (updating.Updater, from its thread). A version that is ready goes in at once, unless
        something here is unfinished (update_waits_for). Put away, its card comes back when it has something to say: the
        new version waits, or did not come."""
        waits = now.stage in ("ready", "restart_waits")
        if now.stage == "ready" and not self.closed and not self.update_held:
            if not self.update_waits_for():
                self.put_update_in_place()
                return
            self.update_timer.start()
        self.update_action.setText(f"tabmancer {now.version} is ready…" if waits else "Check for updates…")
        if self.closed:
            return
        if self._update_card is not None and self._update_card.new is None:
            self._update_card.tell(now)
        elif waits or now.stage == "failed":
            self.open_update_card()
        if now.stage == "ready" and self._update_card is not None and self._update_card.new is None:
            self._update_card.wait_for("" if self.update_held else self.update_waits_for())

    def update_waits_for(self) -> str:
        """What a restart would cut short here, in the card's words; "" for nothing."""
        if self.engine.state.queued or self.front.handing_now():
            return "It goes in once the handover is done."
        if any(asked.isVisible() for asked in self.findChildren(QDialog)):
            return "It goes in once the window you have open is closed."
        return "It goes in once you are done typing." if self.typing() else ""

    def typing(self) -> bool:
        """Whether something half written stands in this window or one of its others."""
        # Where the keys were last in each window, not QApplication's: that one is empty while you are in another program,
        # and half an answer stands here all the same. The two for a message count without the keys too: a click on the map
        # takes them. What only narrows a list is no answer, and may stand there for hours.
        homes = (self, *(w for w in QApplication.topLevelWidgets() if w is not self and w.isVisible()))
        fields = [(home.focusWidget(), home) for home in homes]
        fields += [(box, self) for box in (self.canvas.right_hud.reply_input, self.canvas.many_hud.box)]
        for typed, home in fields:
            if typed is None or typed is self.canvas.top_hud.search_input or not typed.isVisibleTo(home):
                continue
            words = (typed.text() if isinstance(typed, QLineEdit) and not isinstance(typed, FilterBox) and not typed.isReadOnly() else
                     typed.toPlainText() if isinstance(typed, (QPlainTextEdit, QTextEdit)) and not typed.isReadOnly() else "")
            if words.strip():
                return True
        return False

    def update_goes_on(self) -> None:
        """Every few seconds while a version that is ready waits: in, once nothing is unfinished."""
        now = self.updater.progress if self.updater is not None else None
        if self.closed or self.update_held or now is None or now.stage != "ready":
            self.update_timer.stop()
        elif why := self.update_waits_for():
            if self._update_card is not None and self._update_card.new is None:
                self._update_card.wait_for(why)
        else:
            self.update_timer.stop()
            self.put_update_in_place()

    def hold_update(self) -> None:
        """'Later' on a version that is ready: it stays aside till 'Restart now' (Help ▸ tabmancer … is ready…)."""
        if self.updater is not None and self.updater.progress.stage == "ready":
            self.update_held = True

    def put_update_in_place(self) -> None:
        """Once the new version is in the old one's place, the window closes and comes back."""
        self.update_timer.stop()
        if self.updater is not None:
            self.updater.restart(self.update_placed.emit)
            if self._update_card is not None:
                self._update_card.tell(self.updater.progress)

    def update_card_closed(self) -> None:
        self._update_card = None
        self.room_for_card()
        if self.pet.stage is not None:
            self.pet.stage.later.start()  # its edge is no floor any more
        self.next_card()

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange:
            self.peek_now()  # minimised: Bit by the clock; back: none

    def fit_tokens(self, *_) -> None:
        """The Tokens panel under Projects keeps its height (a taller window, a longer list: Projects' room);
        anywhere else (alone in its column, beside another panel, floating, a tab with Projects) it takes the room
        it is given, its chart with it."""
        tokens, projects = self.docks["Tokens"], self.docks["Projects"]
        if self.dock_folded.get("Tokens"):
            tokens.widget().setMinimumHeight(0)
            tokens.widget().setMaximumHeight(0)
            return
        tokens.widget().setMinimumHeight(TOKENS_ROOM)
        under = (not projects.isHidden() and not projects.isFloating() and not tokens.isFloating()
                 and self.dockWidgetArea(projects) == self.dockWidgetArea(tokens)
                 and projects not in self.tabifiedDockWidgets(tokens))
        tokens.widget().setMaximumHeight(TOKENS_ROOM if under else ANY_HEIGHT)

    # --- Canvas Space workspace (Option B) & collapsible left rail --------------------------------

    def apply_workspace(self, mode: str, *, save: bool = True) -> None:
        """Switch cleanly between Option B Canvas Space (infinite GraphSpace + glass HUDs) and Classic 5 docks."""
        if mode not in ("canvas", "classic"):
            return
        prev = self.workspace_mode
        if prev == "classic" and mode == "canvas":
            self._classic_hidden = {name for name, d in self.docks.items() if d.isHidden()}
        self.row_card_away()
        self.workspace_mode = mode
        self.inbox.seen = mode == "canvas"
        if mode == "canvas" and prev == "classic":
            self.teams.space.notes_met = None  # what came meanwhile stands there, as at the start: none of it flies in now
        self.notes_to_space()
        if hasattr(self, "workspace_actions") and mode in self.workspace_actions:
            self.workspace_actions[mode].setChecked(True)
        if mode == "canvas":
            for dock in self.docks.values():
                dock.hide()
            self.menus.hide()
            self.topbar.hide()
            self.menu_btn.hide()
            self.toolbar.hide()
            self.statusBar().hide()
            self.setContentsMargins(0, 0, 0, 0)
            self.teams.space.set_canvas_mode(True)
            show_all = frame.load_canvas_scope()
            self.canvas.top_hud.set_scope(show_all)
            self.teams.set_include_recent(show_all)
            self.canvas.setMaximumSize(16777215, 16777215)
            self.canvas.attach(self.teams, self.sessions_shown, self.rail, self.token_panel, self.drawer)
            left_col, tok_fold = frame.load_canvas_prefs()
            self.canvas.left_hud.set_collapsed(left_col)
            self.canvas.left_hud.set_tokens_folded(tok_fold)
            self.canvas.show()
            self.layout().invalidate()  # Qt keeps the room of nothing it had beside the panels, until the window is resized
            self.layout().activate()
            self.canvas.layout_huds()
            self.sync_canvas_hud()
            self.teams.space.setFocus()
        else:
            self.canvas.hide()
            self.canvas.setMaximumSize(0, 0)
            self.teams.space.set_canvas_mode(False)
            self.teams.set_include_recent(False)
            self.menu_btn.hide()
            self.topbar.show()
            self.menus.show()
            self.toolbar.show()
            self.statusBar().show()
            self.setContentsMargins(10, 0, 10, 4)
            self.dock_boxes["Sessions"].addWidget(self.sessions_shown)
            self.dock_boxes["Projects"].addWidget(self.rail)
            self.dock_boxes["Tokens"].addWidget(self.token_panel)
            self.dock_boxes["Teams"].addWidget(self.teams)
            self.dock_boxes["Preview"].addWidget(self.drawer)
            self.drawer.set_corner(0)
            for w in (self.sessions_shown, self.rail, self.token_panel, self.teams, self.drawer):
                w.show()
            for name, dock in self.docks.items():
                if name not in self._classic_hidden:
                    dock.show()
            self.fit_tokens()
            if self.snap is not None:
                if self._list_dirty:
                    self._sync_list_widget()
                self.count_heads()
                if self._drawer_dirty:
                    self._drawer_dirty = False
                    self.show_pick(self.picked_now())
            self.shown_now().setFocus()
        if save:
            frame.save_workspace(mode)

    def save_canvas_prefs(self) -> None:
        if self.workspace_mode == "canvas":
            frame.save_canvas_prefs(self.canvas.left_hud.collapsed, self.canvas.left_hud.tokens_folded)
            frame.save_canvas_scope(self.canvas.top_hud.show_all_space)

    def save_canvas_pins(self, pins: dict[str, tuple[float, float]]) -> None:
        frame.save_canvas_pins(pins)

    def save_canvas_homes(self, homes: dict) -> None:
        frame.save_canvas_homes(homes)

    def canvas_did(self, step: CanvasStep) -> None:
        self.canvas_steps = [*self.canvas_steps[-(CANVAS_STEPS - 1):], step]

    def canvas_moved(self, words: str, homes: dict, pins: dict) -> None:
        self.canvas_did(CanvasStep(words, homes=homes, pins=pins))

    def canvas_undo(self) -> None:
        """Ctrl+Z in Space: the last link, pin or move by hand put back."""
        if not self.canvas_steps:
            self.say("Nothing to undo in Space.", 3)
            return
        step = self.canvas_steps.pop()
        if step.links_on or step.links_off:
            self.canvas_set_links((self.canvas_links | step.links_on) - step.links_off)
        if step.homes or step.pins:
            self.teams.space.put_back(step.homes, step.pins)
            self.room_slide.undone()
        self.say(f"Undone: {step.words}.", 3)

    def canvas_set_links(self, links: set[tuple[str, str]]) -> None:
        self.canvas_links = links
        frame.save_canvas_links(links)
        self.teams.space.set_related_links(links)

    def canvas_remove_link(self, sid_a: str, sid_b: str) -> None:
        """One link tied by hand removed, the others of the two left."""
        key = (sid_a, sid_b) if sid_a <= sid_b else (sid_b, sid_a)
        if key in self.canvas_links:
            self.canvas_did(CanvasStep("the link removed", links_on={key}))
            self.canvas_set_links(self.canvas_links - {key})
            self.say("Link removed. Ctrl+Z puts it back.", 4)

    def canvas_link_menu(self, sid_a: str, sid_b: str, at: QPoint) -> None:
        """A link tied by hand right-clicked."""
        menu = actmenu.Menu(self)
        self.canvas_link_action(menu, sid_a, sid_b)
        menu.popup(at)

    def canvas_link_action(self, menu: actmenu.Menu, sid: str, other: str) -> None:
        ends = " and ".join(self.teams.space.name_of(s) or "a closed session" for s in (sid, other))
        menu.act(f"Remove the link between {ends}", partial(self.canvas_remove_link, sid, other), lines="unlink")

    def canvas_let_go(self) -> None:
        self.teams.space.pick_together([])
        self.teams.space.setFocus()

    def canvas_many_changed(self, sessions: list[str]) -> None:
        self.canvas.many_hud.set_picked([self.teams.space.name_of(sid) for sid in sessions])
        self.canvas.layout_huds()

    def canvas_message_many(self, words: str) -> None:
        """One message to every session picked together: a team's member over its bus, any other typed into its tab
        as soon as it waits for you (Engine.deliver). A closed one is left out, and said."""
        snap = self.snap
        if snap is None:
            return
        found = [snap.sessions.get(sid) for sid in self.teams.space.many]
        there = [s for s in found if s is not None and s.status is Status.RUNNING]
        closed = len(found) - len(there)
        if not there:
            self.say("None of them is open: nothing was sent.", 5)
            return
        members = {s.session_id: bus for s in there if (bus := self._bus_member(s.session_id)) is not None}
        others = [s for s in there if s.session_id not in members]
        left = f" {closed} closed, left out." if closed else ""
        if self.demo:
            self.teams.space.shoot_to_many([s.session_id for s in there], words)
            self.say(f"Nothing is sent in the demo. For real, this goes to {len(there)} sessions.{left}", 5)
            self.canvas_let_go()
            return
        failed, sent = 0, []
        for s in there:
            if s.session_id in members:
                team, member = members[s.session_id]
                try:
                    teambus.send(team, teams.YOU, member, words)
                except OSError:
                    failed += 1
                    continue
                sent.append(s.session_id)
        typed = bool(others) and self.front.types_in(others, words)
        if typed:
            queue = self.front.notes()
            for s in others:
                who = self.teams.space.name_of(s.session_id) or s.project
                waiting = queue.get(s.session_id)  # one on its way already: both go
                queue[s.session_id] = (who, f"{waiting[1]}\n\n{words}" if waiting else words)
                sent.append(s.session_id)
        self.teams.space.shoot_to_many(sent, words)
        if typed:
            self.front.deliver_notes()
        parts = []
        if len(members) - failed:
            parts.append(f"{len(members) - failed} over the team bus")
        if others:
            parts.append(f"{len(others)} typed in once each waits for you" if typed
                         else f"for {len(others)} it is on the clipboard, to paste")
        if failed:
            parts.append(f"{failed} could not be written")
        self.say(f"Message: {', '.join(parts)}.{left}", 7)
        self.canvas_let_go()

    def canvas_run_key(self, key: str) -> None:
        """A line of the ? list run: one of the window's own keys, one of Space's there, any other as its menu does."""
        space = self.teams.space
        own = {commandbar.KEY: self.open_commands, "v": self.toggle_canvas_mode, "[": self.toggle_left_rail}
        if key in {k for k, _, _ in OWN_KEYS}:
            own.get(key, lambda: None)()
            return
        does = {"Home": space.fit, "Ctrl+Z": self.canvas_undo, "Ctrl+Enter": self.canvas.many_hud.box.setFocus}
        if key in {k for k, _, _ in SPACE_KEYS}:
            if self.in_canvas_space():
                space.setFocus()
                does.get(key, lambda: None)()
            return
        self.run_key(key)

    def canvas_toggle_pin(self, session_id: str) -> None:
        self.canvas_did(CanvasStep("the pin", pins={session_id: self.teams.space.pinned_positions.get(session_id)}))
        pinned = self.teams.space.toggle_pin_session(session_id)
        self.say("Node pinned in place." if pinned else "Node unpinned.", 3)

    def canvas_unpin_all(self) -> None:
        before = dict(self.teams.space.pinned_positions)
        n = self.teams.space.unpin_all()
        if n:
            self.canvas_did(CanvasStep("the unpinning", pins=before))
            self.say(f"Unpinned {n} {'node' if n == 1 else 'nodes'}.", 3)

    def toggle_canvas_mode(self) -> None:
        """v: toggle Space <-> List inside Canvas Mode."""
        if self.workspace_mode != "canvas":
            return
        target = "list" if self.canvas.mode == "space" else "space"
        self.canvas.set_mode(target)
        (self.shown_now() if target == "list" else self.teams.space).setFocus()

    def toggle_left_rail(self) -> None:
        """[: collapse/expand LeftHud in Canvas Mode, or toggle Projects+Tokens in Classic Mode."""
        if self.workspace_mode == "canvas":
            self.canvas.left_hud.toggle_collapsed()
            return
        projects, tokens = self.docks["Projects"], self.docks["Tokens"]
        hide_now = projects.isVisible() or tokens.isVisible()
        projects.setVisible(not hide_now)
        tokens.setVisible(not hide_now)

    def workspace_picked(self, action: QAction) -> None:
        self.apply_workspace(str(action.data()))

    def toggle_projects_fold(self) -> None:
        self.toggle_dock_fold("Projects")

    def toggle_tokens_fold(self) -> None:
        self.toggle_dock_fold("Tokens")

    def toggle_dock_fold(self, name: str) -> None:
        """Collapse or expand a Classic dock's content down to its 52 px header strip."""
        dock = self.docks.get(name)
        btn = self.fold_buttons.get(name)
        if dock is None or btn is None:
            return
        folded = not self.dock_folded.get(name, False)
        self.dock_folded[name] = folded
        dock.titleBarWidget().set_folded(btn, folded)
        inside = dock.widget()
        if name == "Tokens":
            self.fit_tokens()
        elif inside is not None:
            inside.setMaximumHeight(0 if folded else ANY_HEIGHT)

    def sync_counts(self, shown: list[Session] | None = None) -> None:
        """How many need you, are open and stand at a limit, on the bar."""
        snap = self.snap
        if snap is None:
            return
        shown = self.shown() if shown is None else shown
        calling = set(self.inbox.callers())  # a session is counted once, whether it waits in its tab or left you a note
        needs = [s for s in shown if VM.needs_attention(s) or s.session_id in calling]
        self.canvas.top_hud.set_counts(
            len(needs), sum(1 for s in shown if s.exit is Exit.RUNNING),
            sum(1 for s in shown if VM.at_limit(s) or s.status is Status.LIMIT), len(shown),
            [face for s in sorted(needs, key=VM.in_turn)[:5] for face in panelpeople.faces_for(self.teams.space, snap, s.session_id)])

    def sync_canvas_hud(self, shown: list[Session] | None = None) -> None:
        """Push live project, token, open, needs-you, and limit counts into Canvas floating HUDs."""
        if not hasattr(self, "canvas"):
            return
        snap = self.snap
        projects = sum(1 for row in self.rail.projects.rows if row.key != VM.ALL_PROJECTS)
        shown = self.shown() if shown is None else shown
        waiting = sum(1 for s in shown if VM.needs_attention(s))
        self.canvas.left_hud.set_summary(projects, self.token_panel.count, waiting=waiting,
                                         summary=self.token_panel.summary)
        self.sync_counts(shown)
        self.canvas.zoom_hud.set_percent(self.teams.space.zoom_percent())
        if snap is not None:
            items: list[ActivityItem] = []
            # Priority 1: Teams sorted by urgency (needs you, the longest first -> waits for you, the same -> open ->
            # to continue), filtered by project
            team_by_sid = {m.session: tv for tv in snap.view.teams for m in tv.members if m.session}
            proj_teams = [
                tv for tv in snap.view.teams
                if self.project == VM.ALL_PROJECTS or not tv.folder or folder_key(tv.folder) == self.project
            ]
            wants = {tv.name: min((s for m in tv.members if m.session and (s := snap.sessions.get(m.session)) is not None
                                   and VM.urgency(s) < 2), key=VM.in_turn, default=None) for tv in proj_teams}
            ranked_teams = sorted(
                proj_teams,
                key=lambda tv: (
                    VM.in_turn(first) if (first := wants[tv.name]) is not None else (2 if tv.open else 3, 0.0),
                    -tv.open,
                    tv.name.casefold(),
                ),
            )
            active_teams = [
                tv for tv in ranked_teams
                if tv.open or any(m.needs_you or m.tone.startswith("to-continue") for m in tv.members)
            ]
            picked_teams = list(active_teams[:2])
            if len(picked_teams) < 2:
                seen_names = {tv.name for tv in picked_teams}
                for tv in ranked_teams:
                    if tv.name not in seen_names:
                        picked_teams.append(tv)
                        seen_names.add(tv.name)
                        if len(picked_teams) >= 2:
                            break
            shown_team_sids: set[str] = set()
            for tv in picked_teams:
                called = teamgraph.calls(tv)
                at_work = any(teamgraph.standing(m) == "working" for m in tv.members)
                colour = (called[0][2] if called else tone_colour("working") if at_work
                          else look.QUIET if tv.open else look.AMBER)
                status_part = (" · ".join(teamgraph.counted(names, said) for _, said, _, names in called) if called
                               else (f"{tv.open} open" if tv.open else f"{len(tv.members)} to continue"))
                sub = f"{tv.project} · {status_part}" if tv.project else status_part
                head_tip = f"Team {tv.name}" + (f" · {tv.project}" if tv.project else "")
                tip = "\n".join(p for p in (head_tip, tv.goal, status_part) if p)
                state = snap.team_states.get(tv.name)
                can_start = bool(
                    state is not None
                    and actions.start_team(state.team, self.members_now(state), self.front.recent()).launches
                )
                face = panelpeople.pressing(panelpeople.faces_for(self.teams.space, snap, VM.TEAM_CARD + tv.name))
                items.append(ActivityItem(tv.name, f"Team {tv.name}", sub, colour, "team", is_team=True,
                                          tooltip=tip, can_start=can_start, face=face,
                                          since=VM.waited(first) if len(called) == 1 and (first := wants[tv.name]) else ""))
                shown_team_sids.update(m.session for m in tv.members if m.session)
            # Priority 2: Actionable / recent sessions (waiting, limit, cut off, then recent)
            ordered = sorted(
                shown,
                key=lambda s: VM.in_turn(s) if VM.urgency(s) < 2 else (
                    2 if VM.at_limit(s) or s.status is Status.LIMIT else 3 if s.exit is Exit.RUNNING else 4,
                    -s.last_active.timestamp(),
                ),
            )
            more = [tv.name for tv in active_teams[2:]]  # after the four: who wants something too
            turns = self.inbox_turns()
            for s in ordered:
                if s.session_id in shown_team_sids:
                    continue
                if len(items) >= 4:
                    if s.session_id not in team_by_sid and (
                            VM.at_limit(s) or s.status is Status.LIMIT or VM.urgency(s) < 2):
                        more.append(s.project or actions.clip(s.title, 22))
                    continue
                if VM.at_limit(s):
                    st_words, tone = VM.limit_words(s)  # till when, or that it lifted, as the List has it
                    st_words = st_words.replace(" · ", " until ")  # what follows a dot is the title here
                    if (due := snap.armed.get(s.session_id)) and VM.goes_on(due) == "in a minute":
                        st_words = "goes on in a minute"
                elif s.exit is Exit.RUNNING:
                    st_words, tone = VM.state_of(s)[:2]
                else:
                    st_words, tone = VM.STATUS[s.status]
                clean_st = st_words.lstrip("●▲◐✓‖○×? ").strip()
                asks = s.exit is Exit.RUNNING and bool(s.asks) and not VM.at_limit(s)
                if asks:  # a Codex or Antigravity session that asks says 'working' itself
                    clean_st = f"asks: {s.asks}" if teamgraph.question(s.asks) else teamgraph.NO_WORDS
                col = teamgraph.ASK if asks else tone_colour(tone)  # white as its ring: red is for what needs your OK
                tv = team_by_sid.get(s.session_id)
                proj = session_project_name(s.cwd, team_project=tv.project if tv else "",
                                            fallback_title=actions.clip(s.title, 22))
                title = proj or actions.clip(s.title, 22)
                turn = turns.get(s.session_id)
                words = " ".join(turn.words.split()) if turn is not None else s.title
                sub = f"{clean_st} · {words}" if words and words != title else clean_st
                tip = "\n".join(p for p in (f"{title} · {clean_st}", s.title, s.cwd) if p)
                face = next(iter(panelpeople.faces_for(self.teams.space, snap, s.session_id)), None)
                items.append(ActivityItem(s.session_id, title, sub, col, VM.ago(s.last_active), tooltip=tip, face=face,
                                          since=VM.waited(s)))
            self.canvas.activity_hud.set_items(items, more)
        if snap is not None and self.workspace_mode == "canvas":
            self.canvas.layout_huds()
            self.sync_canvas_minimap(force=True)

    def canvas_scope_changed(self, show_all: bool) -> None:
        frame.save_canvas_scope(show_all)
        self.teams.set_include_recent(show_all)
        self.teams.space.fit()
        self.canvas.layout_huds()

    def open_canvas_menu(self) -> None:
        """Unified dropdown menu from top-left ☰ button in Canvas Mode (replaces bulky QMenuBar)."""
        menu = QMenu(self)
        menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        for act in self.menus.actions():
            sub = act.menu()
            if sub is not None:
                menu.addMenu(sub)
        anchor = self.canvas.top_hud.menu_btn if self.workspace_mode == "canvas" else self.menu_btn
        menu.popup(anchor.mapToGlobal(QPoint(0, anchor.height() + 4)))

    def canvas_extra_floors(self) -> list[tuple[str, QRect, int, tuple[int, int]]]:
        """Extra canvas perches (team cluster headers are intentionally excluded so Bit never blocks them): the upper
        edge of the update's card."""
        if hasattr(self, "away") and self.away.card is not None:  # over all the others while it is open
            at = self.away.card.at
            return [(awaycard.NAME, at, at.top(), (at.left() + 8, at.right() - 8))]
        card = self._update_card
        if card is None or not card.isVisible() or card.scene is not None:
            return []
        at = card.geometry()
        return [(card.objectName(), at, at.top(), (at.left() + 8, at.right() - 8))]

    def canvas_zoom_in(self) -> None:
        self.teams.space.zoom_by(1.22)

    def canvas_zoom_out(self) -> None:
        self.teams.space.zoom_by(1.0 / 1.22)

    def activity_picked(self, key: str, is_team: bool) -> None:
        if is_team:
            self.pick_team(key)
        else:
            self.teams.space.focus_session(key)
            self.pick_member("", key)

    def _bus_member(self, session_id: str) -> tuple[str, str] | None:
        """(team_name, member_name) if session_id belongs to a member of a team-bus team, else None."""
        snap = self.snap
        if snap is None or not session_id:
            return None
        for name, state in snap.team_states.items():
            if not state.team.uses_bus:
                continue
            for member_name, sess in state.sessions.items():
                if sess is not None and sess.session_id == session_id:
                    return name, member_name
        return None

    def set_waking(self, on: bool) -> None:
        """Settings ▸ Wake idle members for team messages: read by each member's hook as it fires (wakehook)."""
        if not wakehook.set_enabled(on):
            self.waking.setChecked(wakehook.enabled())
            self.say(NOT_SAVED, 8)
            return
        self.say("An idle Claude Code member wakes by itself for a team message, at most "
                 f"{wakehook.MOST} times an hour without a word from you." if on else
                 "Members no longer wake by themselves; their own listen goes on as before.", 7)

    def ask_wrapped_day(self) -> None:
        """Once: on which day your Wrapped shall come. Not over another card or the tour: later then (Front.tell_wrapped
        asks again). Answered in another window meanwhile, the card goes by itself."""
        if self._day_card is not None and (wrapdays.asked() or not self.engine.state.acts):
            self.put_day_card_away()
            return
        if (self.demo or self.closed or self._day_card is not None or self._update_card is not None or self._tour is not None
                or self.snap is None or not self.engine.state.acts or wrapdays.asked()):
            return
        bit = self.pet.way != "away"
        card = self._day_card = wrapday.DayCard(self, moves=teamgraph.motion() == "full", bit=bit)
        card.picked.connect(self.set_wrapped_day)
        card.closed.connect(self.day_card_closed)
        if bit:
            self.pet.lend("wrapped day")  # one Bit: it asks, and what it says meanwhile it says from there
        self.place_update_card()
        card.show()
        card.raise_()

    def asking_the_day(self) -> bool:
        return self._day_card is not None

    def put_day_card_away(self) -> None:
        card, self._day_card = self._day_card, None
        if card is not None:
            self.room_for_card()
            card.hide()
            card.deleteLater()
            self.pet.seat = None
            self.pet.give_back("wrapped day")
            self.pet.speak()

    def set_wrapped_day(self, day: int | None) -> None:
        """Your day, from the card or Settings ▸ Your Wrapped; None: it is not said any more."""
        self.put_day_card_away()
        today = date.today()
        if not (wrapped.set_enabled(False) if day is None else wrapdays.choose(day, today)):
            self.say(NOT_SAVED, 8)
        elif day is None:
            self.say("Your Wrapped is not announced any more. W shows it all the same.", 7)
        else:
            self.say(f"Your Wrapped comes on {wrapstory.DAYS[day]}s: the next one {wrapdays.on(wrapdays.coming(today), today)}.", 7)

    def wrapped_day_picked(self, one: QAction) -> None:
        self.set_wrapped_day(one.data())

    def day_card_closed(self) -> None:
        """Without a word it stays Friday; a day chosen in another window meanwhile stays that one."""
        if wrapdays.asked():
            self.put_day_card_away()
        else:
            self.set_wrapped_day(wrapdays.FRIDAY)

    def check_wrapped_day(self) -> None:
        day = wrapdays.days().day if wrapped.enabled() else None
        for one in self.wrapped_days.actions():
            one.setChecked(one.data() == day)

    def set_permitting(self, on: bool) -> None:
        """Settings ▸ Allow or refuse from here: off at once, on only after its risk was told (PermitSwitch)."""
        if not on:
            self.permitting_is(False)
            return
        self.permitting.setChecked(False)  # till you said so there
        asked = permitswitch.PermitSwitch(self, self.accent)
        asked.accepted.connect(self.permitting_on)
        asked.open()

    def permitting_on(self) -> None:
        self.permitting_is(True)

    def permitting_is(self, on: bool) -> None:
        saved = asking.switch_permits(on)
        self.permitting.setChecked(asking.permits_on())
        self.permits_switched()
        self.say(NOT_SAVED if not saved else
                 "A Claude Code session that needs your OK can be answered in the List and in Space now." if on else
                 "Permissions are answered in the session's own tab again.", 8 if not saved else 7)

    def set_specials(self, on: bool) -> None:
        """Settings ▸ Special message animations: read anew for each message (flowing.specials_on)."""
        if not flowing.set_specials(on):
            self.specials.setChecked(flowing.specials_on())
            self.say(NOT_SAVED, 8)
            return
        self.say("Now and then a message in Space becomes something small on its way." if on else
                 "Every message in Space goes in its plain form now.", 5)

    def wake_offer(self, session_id: str) -> wake.Offer | None:
        """The Wake click of a team's member: it has mail, sits at its prompt and does not listen; None: none to show."""
        snap, bus = self.snap, self._bus_member(session_id)
        if snap is None or bus is None:
            return None
        view = next((m for team in snap.view.teams if team.name == bus[0] for m in team.members if m.name == bus[1]), None)
        return wake.offer(view, snap.sessions.get(session_id)) if view is not None else None

    def wake_member(self, session_id: str) -> None:
        """Its Wake clicked: a line typed into its tab, on a thread of its own (wake.wake looks at it all anew)."""
        snap, bus, offer = self.snap, self._bus_member(session_id), self.wake_offer(session_id)
        if snap is None or bus is None or offer is None:
            self.say("It has nothing to be woken for any more.", 5)
            return
        if offer.why:
            self.say(offer.why, 10)
            return
        if self.demo:
            self.say(f"Nothing is typed in the demo. For real, this types a line into the tab of {bus[1]}, so that it reads its messages.", 5)
            return
        team = snap.team_states[bus[0]].team
        member = next(m for m in team.members if m.name == bus[1])
        self.front.start(self._wake_now, team, member, snap.sessions[session_id])

    def _wake_now(self, team: teams.Team, member: teams.Member, session: Session) -> None:
        self.front.emit("told", wake.wake(team, member, session))

    def _team_lead_session(self, team_name: str) -> Session | None:
        snap = self.snap
        state = snap.team_states.get(team_name) if snap is not None else None
        if state is None:
            return None
        members = self.members_now(state)
        if state.team.lead is not None:
            lead_sess = members.get(state.team.lead.name)
            if lead_sess is not None:
                return lead_sess
        return next((s for s in members.values() if s is not None), None)

    def _sync_right_hud(self, key: str) -> None:
        snap = self.snap
        team = key[len(VM.TEAM_CARD):] if key.startswith(VM.TEAM_CARD) else ""
        if snap is not None and not team:
            team = member_ids(snap.team_states).get(key, ("", ""))[0]
        self.canvas.activity_hud.set_picked(team or key)
        if snap is None or not key:
            self.canvas.right_hud.set_target("Preview", can_reply=False)
            return
        if key.startswith(VM.TEAM_CARD):
            team_name = key[len(VM.TEAM_CARD):]
            lead_sess = self._team_lead_session(team_name)
            if lead_sess is not None:
                if lead_sess.status is Status.RUNNING:
                    placeholder = f"Message {team_name} lead…"
                else:
                    placeholder = f"Message {team_name} lead (opens in new tab)…"
                self.canvas.right_hud.set_target(f"Team {team_name}", can_reply=True, placeholder=placeholder, key=key)
            else:
                self.canvas.right_hud.set_target(f"Team {team_name}", can_reply=False, key=key)
            return
        session = snap.sessions.get(key)
        if session is None:
            self.canvas.right_hud.set_target("Messages" if key.startswith(spacetalk.TALK_CARD) else "Preview", can_reply=False)
            return
        whose = member_ids(snap.team_states).get(session.session_id)
        title = whose[1] if whose is not None else session.project or session.title or "Session"
        if session.status is Status.RUNNING:
            bus = self._bus_member(session.session_id)
            if bus is not None:
                placeholder = f"Send to {bus[1]} over team bus…"
            elif self.front.types() and sys.platform == "win32" and session.cli in ("claude", "agy"):
                placeholder = f"Send to {title} (or focus tab)…"
            else:
                placeholder = f"Write prompt (copies & focuses {title}'s tab)…"
            self.canvas.right_hud.set_target(title, can_reply=True, placeholder=placeholder, key=key)
        else:
            self.canvas.right_hud.set_target(title, can_reply=True, key=key,
                                             placeholder=f"Reply to {title} (opens in new tab)…")

    def sync_canvas_minimap(self, force: bool = False) -> None:
        if self.workspace_mode == "canvas" and self.canvas.mode == "space":
            now = time.monotonic()
            if not force and self.teams.space.full and now - self._last_minimap_t < 0.065:
                return
            self._last_minimap_t = now
            self.canvas.update_minimap(self.teams.space.minimap_data())

    def link_related_sessions(self, sid_a: str, sid_b: str) -> None:
        """Create a lightweight visual-only relation link between two sessions (saved in desktop.json,
        never modifying teams.json)."""
        if not sid_a or not sid_b or sid_a == sid_b:
            return
        key = (sid_a, sid_b) if sid_a <= sid_b else (sid_b, sid_a)
        if key not in self.canvas_links:
            self.canvas_did(CanvasStep("the link", links_off={key}))
        self.canvas_set_links(self.canvas_links | {key})
        self.say("Linked visually as related (dashed line). Right-click the line to remove it.", 5)

    def unlink_related_sessions(self, sid: str) -> bool:
        """Remove all visual-only relation links touching sid."""
        gone = {p for p in self.canvas_links if sid in p}
        if not gone:
            return False
        self.canvas_did(CanvasStep("the links removed" if len(gone) > 1 else "the link removed", links_on=gone))
        self.canvas_set_links(self.canvas_links - gone)
        self.say("Visual link removed. Ctrl+Z puts it back." if len(gone) == 1
                 else f"{len(gone)} visual links removed. Ctrl+Z puts them back.", 4)
        return True

    def introduce_team(self, team_name: str) -> int:
        """Install the team bus and deliver concise introduction prompts to every open member of team_name
        so already-running sessions can genuinely message each other without restarting."""
        snap = self.snap
        if snap is None or not team_name:
            return 0
        team = teams.load().get(team_name)
        if team is None:
            return 0
        notes = teams.introduce_notes(team)
        state = snap.team_states.get(team_name)
        members_now = self.members_now(state) if state is not None else {}
        open_targets: list[tuple[teams.Member, Session, str]] = []
        for m in team.members:
            msg = notes.get(m.name)
            sess = members_now.get(m.name) or (snap.sessions.get(m.session_id) if m.session_id else None)
            if msg and sess is not None and sess.exit is Exit.RUNNING:
                open_targets.append((m, sess, msg))
        if not open_targets:
            self.say(f"No open members in {team_name} to introduce right now. Resume them with s to connect.", 6)
            return 0
        can_type = self.front.types_in([s for _, s, _ in open_targets], open_targets[0][2])
        if not can_type:
            joined = "\n\n".join(f"[{team.session_name(m)}]\n{msg}" for m, _, msg in open_targets)
            self.front.put_on_clipboard(joined)
            self.say(f"Team bus ready for {team_name}. Intro notes copied to clipboard for {len(open_targets)} open sessions.", 8)
            return len(open_targets)
        queue = self.front.notes()
        for m, sess, msg in open_targets:
            queue[sess.session_id] = (team.session_name(m), msg)
            self.teams.space.shoot_to_session(sess.session_id)
        self.front.deliver_notes()
        self.say(f"Introduced {len(open_targets)} open members in team {team_name} over the team bus.", 6)
        return len(open_targets)

    def merge_into_team(self, source_sid: str, target_team: str, target_sid: str, *, introduce: bool = False) -> str:
        """Bind existing session(s) into a real team in teams.json, optionally introducing open members."""
        snap = self.snap
        if snap is None:
            return ""
        src_s = snap.sessions.get(source_sid)
        if src_s is None:
            return ""
        try:
            if target_team and target_team in snap.team_states:
                joined = teams.join_session(target_team, src_s, tries=UI_TRIES)
                if joined is None:
                    return ""
                team, member = joined
                # Remove redundant visual link if they were previously visually linked
                self.canvas_links = {p for p in self.canvas_links if not ({source_sid, target_sid} <= set(p))}
                frame.save_canvas_links(self.canvas_links)
                self.teams.space.set_related_links(self.canvas_links)
                self.say(f"{member.name} joined team {team.name}.", 6)
                team_name = team.name
            else:
                tgt_s = snap.sessions.get(target_sid)
                if tgt_s is None or tgt_s.session_id == src_s.session_id:
                    return ""
                team = teams.form_from_sessions([tgt_s, src_s], tries=UI_TRIES)
                self.canvas_links = {p for p in self.canvas_links if not ({source_sid, target_sid} <= set(p))}
                frame.save_canvas_links(self.canvas_links)
                self.teams.space.set_related_links(self.canvas_links)
                names = " + ".join(m.name for m in team.members)
                self.say(f"Formed team {team.name} ({names}).", 6)
                team_name = team.name
        except Busy as error:
            self.tell_note(actions.Note(teams.not_saved_words("Could not update team", error), "warning", 8))
            return ""
        self.teams.space.focus(team_name)
        if introduce:
            self.introduce_team(team_name)
        self.poll()
        return team_name

    def canvas_unlink_asked(self, team: str, session_id: str) -> None:
        """Unlink on a dot: done at once when it can mean one thing only; else which link, or the team."""
        tied = sorted(b if a == session_id else a for a, b in self.canvas_links if session_id in (a, b))
        if len(tied) + bool(team) <= 1:
            self.canvas_unlink_node(team, session_id)
            return
        menu = actmenu.Menu(self)
        for other in tied:
            self.canvas_link_action(menu, session_id, other)
        if len(tied) > 1:
            menu.act(f"Remove all {len(tied)} links", partial(self.unlink_related_sessions, session_id), lines="unlink")
        if team:
            menu.line()
            menu.act(f"Take it off team {team}", partial(self.canvas_unlink_node, team, session_id), lines="close")
        menu.popup(QCursor.pos())

    def canvas_unlink_node(self, team: str, session_id: str) -> None:
        """Detach a node from its team (dissolving 1-member leftovers) or remove its visual relation link."""
        snap = self.snap
        if not session_id:
            return
        if team and snap is not None:
            state = snap.team_states.get(team)
            member_name = ""
            if state is not None:
                member_name = next((name for name, s in state.sessions.items()
                                    if s is not None and s.session_id == session_id), "")
                if not member_name:
                    member_name = next((m.name for m in state.team.members if m.session_id == session_id), "")
            if member_name:
                try:
                    _, dissolved = teams.unlink_member(team, member_name, tries=UI_TRIES)
                except Busy as error:
                    self.tell_note(actions.Note(teams.not_saved_words("Could not unlink", error), "warning", 8))
                    return
                if dissolved:
                    self.say(f"Dissolved team {team} — sessions are standalone again.", 6)
                else:
                    self.say(f"Unlinked {member_name} from team {team}.", 5)
                self.teams.space.focus(None)
                self.poll()
                return
        self.unlink_related_sessions(session_id)

    def canvas_drop_merge(self, source_sid: str, target_team: str, target_sid: str, at: QPoint) -> None:
        """Show a compact Look 2 choice menu right at the drop point: lightweight visual link vs real team
        (with optional live Introduce)."""
        snap = self.snap
        if snap is None:
            return
        src_s = snap.sessions.get(source_sid)
        tgt_s = snap.sessions.get(target_sid) if target_sid else None
        if src_s is None:
            return
        if self.popup is not None:
            self.popup.close()
        menu = actmenu.Menu(self)
        menu.aboutToHide.connect(self.popup_gone)
        self.popup = menu
        merge = partial(self.merge_into_team, source_sid)
        menu.act("Link as related  (visual dashed line)", partial(self.link_related_sessions, source_sid, target_sid), lines="link")
        menu.line()
        both_live = src_s.exit is Exit.RUNNING and (
            (tgt_s is not None and tgt_s.exit is Exit.RUNNING)
            or (bool(target_team) and target_team in snap.team_states
                and any(s is not None and s.exit is Exit.RUNNING
                        for s in snap.team_states[target_team].sessions.values()))
        )
        if target_team and target_team in snap.team_states:
            menu.act(f"Join team {target_team}", partial(merge, target_team, target_sid, introduce=False), lines="add")
            if both_live:
                menu.act(f"Join team {target_team} & introduce live", partial(merge, target_team, target_sid, introduce=True),
                         lines="introduce")
        else:
            menu.act("Make real team", partial(merge, "", target_sid, introduce=False), lines="add")
            if both_live:
                menu.act("Make real team & introduce live", partial(merge, "", target_sid, introduce=True), lines="introduce")
        menu.popup(at)

    def canvas_face_picked(self, team: str, session: str) -> None:
        """A small face in Projects clicked: that session picked, as its head in Space is, and Space goes to it."""
        self.pick_member(team, session)
        if self.in_canvas_space():
            self.teams.space.focus_session(session)

    def canvas_node_hovered(self, team: str, session_id: str, pos: QPointF, live: bool, context: float,
                            can_unlink: bool, can_introduce: bool) -> None:
        if self.workspace_mode != "canvas" or self.canvas.mode != "space":
            return
        if not session_id and not team:
            self.canvas.schedule_hide_node_actions()
            return
        mapped = self.teams.space.mapTo(self.canvas, QPoint(round(pos.x()), round(pos.y())))
        team_has_closed = False
        if team:
            team_has_closed = self.teams.space.team_has_closed(team)
            if not team_has_closed and self.snap is not None and team in self.snap.team_states:
                st = self.snap.team_states[team]
                team_has_closed = bool(actions.start_team(st.team, self.members_now(st), self.front.recent()).launches)
        status_text = ""
        if session_id and self.snap is not None:
            sess = self.snap.sessions.get(session_id)
            if asks := self.teams.space.question_of(session_id):
                status_text = f"? {asks}" if teamgraph.question(asks) else asks
            elif sess is not None:
                if live and sess.last_action:
                    status_text = sess.last_action
                else:
                    words = VM.state_of(sess)[0] if live else VM.STATUS[sess.status][0]
                    clean = words.lstrip("●▲◐✓‖○×? ").strip()
                    pct = f" · {round(context * 100)}%" if live and context > 0 else ""
                    status_text = f"{clean}{pct}" if clean else ""
        elif team:
            status_text = f"Team {team} · not started"
        self.canvas.show_node_actions(team, session_id, mapped, live=live, context=context,
                                      can_unlink=can_unlink, can_introduce=can_introduce,
                                      pinned=bool(session_id) and self.teams.space.is_pinned(session_id),
                                      team_has_closed=team_has_closed, status_text=status_text,
                                      can_arrange=bool(team) and self.teams.space.can_shape(team),
                                      can_go_back=bool(team) and self.teams.space.can_unshape(team))

    def canvas_arrange(self, shape: str, team: str = "", _checked: bool = False) -> None:
        """A team (none named: every one) into a shape, or back to where it stood before (BACK)."""
        space, who = self.teams.space, team or "The teams"
        if shape == BACK:
            if space.unshape(team):
                self.say(f"{who}: as before.", 3)
        elif space.shape(shape, team):
            self.say(f"{who}: {NAMES[shape].lower()}. Drag anyone on from there; Ctrl+Z puts it back.", 4)
        self.canvas.action_pill.shapes.set_back(space.can_unshape(self.canvas.action_pill.team))

    def open_canvas_arrange(self) -> None:
        """The panel with every arrangement of the whole space, over the bar down on the right."""
        space, canvas = self.teams.space, self.canvas
        if not space.space.alive():
            self.say("Nobody in Space to arrange yet.", 3)
            return
        if self.arrange_panel is None:
            panel = self.arrange_panel = ArrangePanel(canvas, self.ahead, self.accent)
            panel.looked.connect(self.canvas_look_at)
            panel.chosen.connect(self.canvas_whole)
            panel.back_asked.connect(partial(self.canvas_whole, BACK))
            panel.roomed.connect(self.room_slide.to)
            panel.room_kept.connect(self.room_slide.let_go)
        over = canvas.height() - canvas.zoom_hud.y() if canvas.zoom_hud.isVisibleTo(canvas) else 60
        self.arrange_panel.open_at(QRect(canvas.mapToGlobal(QPoint(0, 0)), canvas.size()), over,
                                   sum(n.pinned for n in space.space.alive()), space.can_unarrange())

    def canvas_look_at(self, kind: str | None) -> None:
        """An arrangement under the pointer, on the map till it leaves."""
        self.room_slide.look(kind or "")

    def canvas_whole(self, kind: str) -> None:
        """The whole space arranged (one of spacewhole.WHOLE), or as it was before (BACK)."""
        space = self.teams.space
        self.room_slide.drop()
        if kind == BACK:
            if space.unarrange():
                self.say("The space as it was.", 3)
        elif space.arrange_whole(self.ahead.of(kind), kind):
            self.room_slide.remember(kind)
            self.say(f"{WHOLE_NAMES[kind]}. Drag anyone on from there; Ctrl+Z puts it back.", 4)

    def canvas_whole_menu(self, menu: actmenu.Menu) -> None:
        """The arrangements of the whole space in the ground's menu."""
        space = self.teams.space
        if not space.space.alive():
            return
        whole = ArrangeMenu(menu, self.ahead)
        whole.looked.connect(self.canvas_look_at)
        whole.chosen.connect(self.canvas_whole)
        whole.line()
        whole.act(BACK_WORDS, partial(self.canvas_whole, BACK), lines="back", why=None if space.can_unarrange() else "not arranged yet")
        whole.act("Each team, the pinned…", self.open_canvas_arrange, lines="whole", tip="Every arrangement on a small map, and a shape for each team")
        menu.sub("Arrange the space", "whole", whole)

    def canvas_arrange_menu(self, menu: actmenu.Menu, team: str = "") -> None:
        """The shapes in a menu: a team's, or the ground's for every team."""
        space = self.teams.space
        if not space.can_shape(team):
            return
        shapes = menu.sub(f"Arrange team {team}" if team else "Arrange all teams", "arrange")
        for shape, name in NAMES.items():
            shapes.act(name, partial(self.canvas_arrange, shape, team)).setIcon(shape_icon(shape))
        shapes.line()
        shapes.act(BACK_WORDS, partial(self.canvas_arrange, BACK, team), lines="back",
                   why=None if space.can_unshape(team) else "no shape yet")

    def canvas_answer(self, team: str, session_id: str) -> None:
        """A click on a question's bubble: the question opens there with its options (spacebubble) when it can be
        answered from here; else to its tab, as Enter does on its dot, and why."""
        space = self.teams.space
        n = next((n for n in space.space.alive() if n.session == session_id), None)
        if n is not None and n.state not in ("asks", "needs") and self.canvas_turn_question(session_id):
            return
        if n is not None and n.state == "needs" and self.look_permit(session_id):
            return
        asked = asking.waiting().get(session_id)
        spot = self.canvas_answer_spot(session_id) if asked is not None and n is not None else None
        if spot is not None:
            self.canvas.action_pill.hide()
            self.permit_card.leave()
            who = f"{n.name} · {team}" if team else n.name
            self.answer_card.show_for(asked, team, session_id, who, space.colour_of(n), *spot, lively=space.lively())
            if self.canvas.preview_open:
                self.show_pick(self.picked_now())  # its head has the ring now
            return
        self.canvas_node_action("focus", team, session_id)
        session = self.snap.sessions.get(session_id) if self.snap is not None else None
        if session is not None:
            self.say(asking.not_from_here(session) if n is not None and n.state == "needs" else asking.why_not(session), 6)

    def look_permit(self, session_id: str, row: QRect | None = None) -> bool:
        """What a session wants your OK for, whole, to allow or refuse it (permitcard): at its head in Space, or beside row,
        on the screen, in another view. False: it cannot be answered here, or not any more."""
        permit = asking.permits_waiting().get(session_id)
        n = next((n for n in self.teams.space.space.alive() if n.session == session_id), None)
        host = self.canvas if self.workspace_mode == "canvas" else self.table.window()  # a dock may be a window of its own
        spot = self.canvas_answer_spot(session_id) if row is None else self.canvas_row_spot(row, host)
        if permit is None or n is None or spot is None:
            return False
        self.canvas.action_pill.hide()
        self.answer_card.leave()
        if self.permit_card.parentWidget() is not host:
            self.permit_card.leave()
            self.permit_card.setParent(host)
        self.permit_row = row
        who = f"{n.name} · {n.team}" if n.team else n.name
        self.permit_card.show_for(permit, n.team, session_id, who, self.teams.space.colour_of(n), *spot, lively=self.teams.space.lively())
        return True

    def canvas_row_spot(self, row: QRect, host: QWidget) -> tuple[QRect, QRect]:
        return QRect(host.mapFromGlobal(row.topLeft()), row.size()), host.rect().adjusted(8, 8, -8, -8)

    def look_from_row(self, session_id: str, button: QRect) -> None:
        """Look or Answer in a row of the List: the card beside it, or why there is none."""
        if self.canvas_turn_question(session_id, button):
            return
        if not self.look_permit(session_id, button):
            session = self.snap.sessions.get(session_id) if self.snap is not None else None
            waits = session_id in asking.permits_waiting()
            self.say("Answer in its tab." if waits or session is None else asking.not_from_here(session), 6)

    def row_card_away(self, *_: object) -> None:
        """The card opened from a row goes when you click elsewhere in the List, or leave it."""
        if hasattr(self, "permit_card") and self.permit_row is not None:
            self.permit_card.leave()

    def canvas_card_opened(self, session_id: str) -> None:
        self.teams.space.set_opened(session_id)
        if self.pet.spoken is not None and any(who.session == session_id for who in self.pet.spoken.whos):
            self.bubble_heard()  # it is on the card now, which it would lie over

    def permit_settled(self, _team: str, session_id: str, allowed: bool, words: str) -> None:
        self.table.answered(session_id, refused=not allowed)
        self.table.show_rows()
        self.teams.permitted_here(session_id, allowed, words)

    def canvas_answer_spot(self, session_id: str) -> tuple[QRect, QRect] | None:
        """Where a session's head is on the canvas, and the sky its question may take; None: not in sight."""
        space, canvas = self.teams.space, self.canvas
        head = space.node_global_rect(session_id) if self.in_canvas_space() else None
        if head is None:
            return None
        sky = space.open_sky().toRect()
        if sky.width() < 420:  # the panels leave too little: over them
            sky = space.rect().adjusted(8, 8, -8, -8)
        return (QRect(canvas.mapFromGlobal(head.topLeft()), head.size()),
                QRect(canvas.mapFromGlobal(space.mapToGlobal(sky.topLeft())), sky.size()))

    def canvas_answer_follow(self, _mode: str = "") -> None:
        """The open question stays by its head while the view moves, and closes with the space."""
        if _mode:
            self.note_card_away()
        for card in (self.answer_card, self.permit_card):
            if card.isVisible() and (card is self.answer_card or self.permit_row is None or _mode):
                spot = self.canvas_answer_spot(card.session) if self.permit_row is None or card is self.answer_card else None
                if spot is None:
                    card.leave()
                else:
                    card.follow(*spot, along=self.teams.space.by_hand)

    def canvas_spot_beside(self, session_id: str, size: QSize) -> QRect | None:
        """A free place for Bit by a session's head in Space, on the screen (GraphSpace.spot_beside): off the canvas's
        panels, the open question and the update's card as well. None: no Space, not in sight, or no room there."""
        if not self.in_canvas_space():
            return None
        taken, card = self.canvas.panels(), self._update_card
        if card is not None and card.isVisible():
            taken.append(QRect(card.mapToGlobal(QPoint(0, 0)), card.size()))
        return self.teams.space.spot_beside(session_id, size, taken)

    def canvas_answer_in_tab(self, team: str, session_id: str) -> None:
        self.canvas_node_action("focus", team, session_id)

    def canvas_answer_closed(self) -> None:
        self.teams.space.set_opened()
        (self.teams.space if self.in_canvas_space() else self.shown_now()).setFocus()

    def canvas_answered(self, _team: str, session_id: str, words: str) -> None:
        self.teams.answered_here(session_id, words)

    def list_answered(self, session_id: str, words: str) -> None:
        self.shown_now().answered(session_id)
        self.teams.answered_here(session_id, words)

    def list_permitted(self, session_id: str, allowed: bool) -> None:
        self.table.answered(session_id, refused=not allowed)
        self.teams.permitted_here(session_id, allowed, "")

    def tell_strangers(self) -> None:
        """A permission answered through here, but not by this window: some program wrote the answer. Said once, loud."""
        for one in asking.strangers() if asking.permits_on() else ():
            if one.token not in self.strangers_told:
                self.strangers_told.add(one.token)
                name = self.teams.space.name_of(one.session_id) or "A session"
                self.say(f"{name}: a permission was {'allowed' if one.allowed else 'refused'} by another program, not by you.", 30, look.RED)

    def permits_switched(self) -> None:
        """Settings has switched answering permissions from here on or off: seen at once."""
        self.permit_card.leave()
        self.table.show_rows()
        if self.snap is not None:
            self.teams.set(self.snap)

    def list_answer_failed(self, session_id: str, why: str) -> None:
        name = self.teams.space.name_of(session_id)
        self.say(f"{name}: {why}" if name else why, 8, look.RED)

    def canvas_answer_failed(self, _team: str, session_id: str) -> None:
        self.say(f"{self.teams.space.name_of(session_id)} did not take the answer. Please answer in its tab.", 8, look.RED)

    def canvas_node_action(self, action: str, team: str, session_id: str) -> None:
        if action.startswith("arrange:"):
            self.canvas_arrange(action.removeprefix("arrange:"), team)
            return
        if action == "start_team":
            if team:
                self._start_team_by_name(team)
            return
        if not session_id:
            return
        if action == "reply":
            self.pick_member(team, session_id)
            self.canvas.right_hud.reply_input.setFocus()
            return
        if action in ("focus", "resume"):
            snap = self.snap
            session = snap.sessions.get(session_id) if snap is not None else None
            self.pick_member(team, session_id)
            if session is None or snap is None:
                return
            if session.status is Status.RUNNING:
                self.opener.go_to(session)
            else:
                warn = actions.resume_account_warning(session)
                if warn:
                    self.say_note(warn, 8, "warning")
                self.opener.open([session], snap)
            return
        if action == "handover":
            self.pick_member(team, session_id)
            self.as_picked(self.member_handover_key if team else self.handover_key)
            return
        if action == "summary":
            snap = self.snap
            session = snap.sessions.get(session_id) if snap is not None else None
            self.pick_member(team, session_id)
            if session is not None:
                self._summarize_session(session)
            return
        if action == "introduce":
            if team:
                self.introduce_team(team)
            return
        if action == "pin":
            self.canvas_toggle_pin(session_id)
            return
        if action == "unlink":
            self.canvas_unlink_asked(team, session_id)
            return
        if action == "close":
            self.pick_member(team, session_id)
            self.as_picked(self.hide)

    def canvas_background_clicked(self) -> None:
        if self.workspace_mode == "canvas":
            if self.canvas.preview_open:
                self.canvas.close_preview()
            if self.project != VM.ALL_PROJECTS:
                self.set_project(VM.ALL_PROJECTS)

    def canvas_background_menu(self, at: QPoint) -> None:
        if self.workspace_mode != "canvas":
            return
        menu, space = actmenu.Menu(self), self.teams.space
        menu.act("New Session", self.new_sessions_key, key="n", lines="add")
        menu.act("New Team", self.new_team, key="T", lines="add")
        menu.line()
        menu.act("Fit space", space.fit, key="Home", lines="fit")
        menu.act("Tidy up: place everyone again", space.arrange_again, lines="tidy")
        self.canvas_whole_menu(menu)
        self.canvas_arrange_menu(menu)
        if self.canvas_steps:
            menu.act(f"Undo {self.canvas_steps[-1].words}", self.canvas_undo, key="Ctrl+Z", lines="back")
        pinned_n = len(space.pinned_positions)
        if pinned_n:
            menu.act(f"Unpin all nodes ({pinned_n})", self.canvas_unpin_all, lines="pin")
        menu.line()
        cluster_act = menu.act("Cluster by project")
        cluster_act.setCheckable(True)
        cluster_act.setChecked(space.space.cluster_projects)
        cluster_act.toggled.connect(space.set_cluster_projects)
        menu.act("Physics settings", self.open_canvas_physics, lines="tune")
        menu.act(f"Switch to {self.behind()}", self.toggle_canvas_mode, key="v", lines="list")
        menu.popup(at)

    def jump_needs_you_canvas(self) -> None:
        """A click on the top bar's 'needs you': focus the waiting node in Space and open its Preview; with none but in the
        inbox, that."""
        snap = self.snap
        if snap is None:
            return
        if not any(VM.needs_attention(s) for s in self.shown()) and (calls := self.inbox.callers()):
            self.inbox.show(calls[0])
            return
        waiting = min((s for s in self.shown() if VM.urgency(s) < 2), key=VM.in_turn, default=None)
        if waiting is None:
            self.next_waiting()
            return
        if self.canvas.mode != "space":
            self.canvas.set_mode("space")
        self.teams.space.focus_session(waiting.session_id)
        self.pick_member("", waiting.session_id)

    def canvas_quick_reply(self, words: str) -> None:
        """Inline Quick Reply inside RightHud: deliver directly over team bus (bus members), type into
        running Claude/Antigravity console (or copy + focus tab without losing text), or resume closed session."""
        snap = self.snap
        whose = self.canvas.right_hud.key  # the card it was written to, whatever is picked by now
        if snap is not None and whose.startswith(VM.TEAM_CARD):
            session = self._team_lead_session(whose[len(VM.TEAM_CARD):])
        else:
            session = snap.sessions.get(whose) if snap is not None else None
        if session is None:
            self.canvas.right_hud.put_back(whose, words)
            self.say("Pick a session first to send a prompt.")
            return
        if session.status is Status.RUNNING:
            bus = self._bus_member(session.session_id)
            if bus is not None:
                team_name, member_name = bus
                if not self.demo:
                    try:
                        teambus.send(team_name, teams.YOU, member_name, words)
                    except OSError:
                        self.canvas.right_hud.put_back(whose, words)
                        self.say(f"Not sent to {member_name}: the team's message file could not be written. Try again.", 8)
                        return
                self.teams.space.shoot_to_session(session.session_id, words)
                self.say(f"Sent to {member_name} over the team bus." if not self.demo
                         else DEMO_BUS.format(who=member_name), 4)
                return
            if not self.demo and self.front.types() and sys.platform == "win32" and session.cli in ("claude", "agy"):
                relay = self.relay
                target = session

                def _send_live() -> None:
                    ok = typein.type_into(target.session_id, words, cli=target.cli)
                    try:
                        relay.quick_typed.emit(target, words, ok)
                    except RuntimeError:
                        pass

                threading.Thread(target=_send_live, daemon=True, name="tabmancer-quick-reply").start()
                self.say(f"Sending prompt to {session.project}…", 3)
                return
            if self.demo:
                self.teams.space.shoot_to_session(session.session_id, words)
                self.say(DEMO_TAB.format(who=session.project), 8)
                return
            QApplication.clipboard().setText(words)
            self.opener.go_to(session)
            self.say(f"Copied prompt and focused {session.project} — press Ctrl+V, Enter.", 5)
            return
        refused = prompting.refusal(session)
        if refused:
            self.canvas.right_hud.put_back(whose, words)
            self.say_note(refused, 6, "warning")
            return
        self.writing_to = session
        self.prompt_to("tab", words)

    def _quick_reply_typed(self, session: Session, words: str, ok: bool) -> None:
        if self.closed:
            return
        if ok:
            self.teams.space.shoot_to_session(session.session_id, words)
            self.say(f"Sent prompt to {session.project}.", 4)
            return
        QApplication.clipboard().setText(words)
        self.opener.go_to(session)
        self.say(f"Copied prompt and focused {session.project} — press Ctrl+V, Enter.", 5)

    def open_canvas_physics(self) -> None:
        """Anchor GraphSpace's TunePopover upward above the zoom bar's Physics."""
        if self.teams.tuner is None:
            from .spacetune import TunePopover

            self.teams.tuner = TunePopover(
                self.teams,
                self.teams.space.space.tuning,
                cluster_projects=self.teams.space.space.cluster_projects,
            )
            self.teams.tuner.changed.connect(self.teams.space.tune)
            self.teams.tuner.cluster_changed.connect(self.teams.space.set_cluster_projects)
        self.teams.tuner.open_under(self.canvas.zoom_hud.physics_btn, prefer_above=True)

    def reset_layout(self) -> None:
        if self.workspace_mode == "canvas":
            self.canvas.left_hud.set_collapsed(False)
            self.canvas.left_hud.set_tokens_folded(False)
            self.canvas.close_preview()
            self.canvas.set_mode("space")
            self.teams.space.fit()
            return
        self.restoreState(self.default_state, frame.LAYOUT_VERSION)
        for dock in self.docks.values():
            dock.setFloating(False)
            dock.show()
        self.columns.soon.start()  # these widths now

    def closeEvent(self, event) -> None:
        """With a tray, X (or Alt+F4: the window system's own close, spontaneous) puts the window there and
        tabmancer goes on (to_tray). Any other close quits: q or the tray's Quit (quit_key), Esc, and the app
        told to quit (a logoff, say: Qt closes its windows first, and an ignored close would call the quit off).
        Quitting, handovers queued here go with the window, so it asks first (CloseDialog). One being written is
        never cut short (a session closed to write its own would lose it): the window says so and stays till it
        is written and its fresh session opened (finish_closing)."""
        if self.tray is not None and event.spontaneous() and not (self.quitting or self.leaving):
            event.ignore()
            self.to_tray()
            return
        if self.engine.state.queued and not self.leaving:
            event.ignore()
            self.ask_to_close()
            return
        if self.front.handing_now() or (self.close_after and self.engine.state.updating_claude):
            event.ignore()
            self.close_after = True
            if handing := self.front.handing_now():
                note = handoverwords.finishing_note(handing)
                self.say_note(note.words, float(note.seconds or 4), note.severity)
            return
        self.door.close()
        self.timer.stop()
        self.ticker.stop()
        self.actor_timer.stop()
        self.inbox.stop()
        self.stop_every()
        if self.popup is not None:
            self.popup.close()
        frame.save_workspace(self.workspace_mode)
        if self.workspace_mode == "classic":
            frame.save_layout(self, LAYOUT_KEY)
        else:
            frame.save_geometry(self, LAYOUT_KEY)
            self.save_canvas_prefs()
        if self.looker is not None:
            self.looker.join(LOOK_WAIT)  # a look under way could take the lock just as it goes
        self.away.close()
        self.hours.close()  # before the lock goes: it writes only while this window acts
        self.engine.unmount()  # a real quit, never the tray: the actor lock goes, for another dashboard to take
        if self.tray is not None:
            self.tray.remove()
        if self.peek is not None:  # Bit by the clock goes with the window
            self.peek.close_all()
            self.peek = self.pet.peek = None
        self.hidden_in_tray = False
        self.closed = True
        super().closeEvent(event)
        self.collected()
        self.quit_now.emit()

    def to_tray(self) -> None:
        """X with a tray: the window hides, its layout kept, and the rest goes on: the reading, the actor lock and
        what acting runs, the desktop notes (it is not looked at now), the monitors M opened, the door. The first
        time in a run, the tray says where it went and how to quit, unless the desktop notes are off."""
        frame.save_workspace(self.workspace_mode)
        if self.workspace_mode == "classic":
            frame.save_layout(self, LAYOUT_KEY)
        else:
            frame.save_geometry(self, LAYOUT_KEY)
            self.save_canvas_prefs()
        for aside in self.findChildren(QWidget):  # its windows: Qt hides none of them with it
            if not (aside.isWindow() and aside.isVisible()):
                continue
            if aside.windowType() == Qt.WindowType.Popup:  # a menu, the palette: gone, as a click elsewhere
                aside.close()
            else:  # a floating panel, the keys: with the window, and back with it (come_forward)
                aside.setProperty(IN_TRAY, True)
                aside.hide()
        self.hidden_in_tray = True
        self.setVisible(False)  # QWidget's hide (hide() is the x key here)
        self.peek_now()  # Bit by the clock
        if self.tray is not None and toast.enabled():
            self.tray.tell_kept()

    def quit_key(self) -> None:
        """q, or Quit in the tray's menu: tabmancer quits, as the window's close did before the tray (closeEvent).
        From the tray, the window comes forward first when it has something to ask or say (handovers queued
        here, one being written); asked and kept open, the next X goes to the tray again (stay)."""
        self.quitting = True
        if self.engine.state.queued or self.front.handing_now():
            self.come_forward()
        self.close()

    def restart_for_update(self) -> None:
        """The new version is in place: the window closes its own way, asking what it always asks, and run opens it
        again."""
        self.reopening = True
        self.quit_key()

    def stay(self) -> None:
        """The close asked about was not wanted: X goes to the tray again."""
        self.quitting = False
        if self.reopening:
            self.reopening = False
            if self.updater is not None:
                self.updater.stayed()

    def ask_to_close(self) -> None:
        """The handovers queued here, by name: closed anyway (accepted), they are dropped; else nothing changes."""
        if any(asked.isVisible() for asked in self.findChildren(CloseDialog)):
            return  # asked already
        sessions, snap = self.engine.state.sessions, self.snap
        waiting = []
        for sid in self.engine.state.queued:
            session = sessions.get(sid)
            face = next(iter(panelpeople.faces_for(self.teams.space, snap, sid)), None) if snap is not None else None
            waiting.append(waits(sid, self.front.who(session) if session else sid[:8], self.about(sid), face))
        asked = CloseDialog(self, waiting, self.accent)
        asked.accepted.connect(self.close_anyway)
        asked.rejected.connect(self.stay)
        asked.open()

    def about(self, sid: str) -> str:
        """What a session is about in a few words: a member's part in its team, else its title."""
        session = self.engine.state.sessions.get(sid)
        team, name = self.front.members.get(sid, ("", ""))
        state = self.snap.team_states.get(team) if self.snap is not None else None
        part = next((m.focus for m in state.team.members if m.name == name), "") if state is not None else ""
        return part or (session.title if session is not None else "")

    def close_anyway(self) -> None:
        """The handovers queued here dropped, the other dashboards told (they showed them queued), and closed. On
        the UI thread: a queue another window is saving is waited for a moment (UI_TRIES), not ~1 s; then left,
        its entries by this window going once its process has (actions.save_queued keeps a running one's)."""
        self.leaving = True
        self.engine.state.queued.clear()
        actions.save_queued({}, UI_TRIES)
        self.close()

    def finish_closing(self) -> None:
        """A handover's thread over, or a claude update done: a window closed meanwhile closes now, unless
        another is still written, or the fresh session still waits for the update (closeEvent decides)."""
        if self.close_after:
            self.close()


def door() -> str:
    """The name the open dashboard window listens on: one per tabmancer folder (the demo's is one
    of its own), so `tabmancer desktop` again brings it forward."""
    return frame.door("main")


def knock(view: str = "") -> bool:
    """Whether the dashboard window is open already; if it is, it comes to the front, on view when one is
    named (VIEWS: `tabmancer live` with the window open)."""
    return frame.knock(door(), view)


def run(demo: bool = False, days: float = DAYS, include_all: bool = False, view: str = "") -> int:
    """The window, till tabmancer quits: closed where there is no tray; else q, or Quit in the tray's menu (X
    puts the window in the tray, so the app outlives its last window: quit_now ends it). With demo, over the
    made-up sessions of `tabmancer --demo`: nothing real is read (frame.made_up_world). days and include_all:
    the sessions it lists, as `tabmancer --days N --all` (the last days; sessions started by tools too).
    view: the Sessions panel's view to open on (VIEWS), as `tabmancer live` asks for the live one; "" the
    window's own."""
    look.fonts_for_offscreen()
    app = QApplication.instance() or QApplication(["tabmancer"])
    look.english_days()
    icon.use(app)  # Bit's head on every window (title bar, Alt+Tab, taskbar), as in the tray
    last_closed_quits = app.quitOnLastWindowClosed()
    switched = sys.getswitchinterval()
    told = Told(app)  # the demo's stand-ins say what would have happened, from any thread
    with made_up_world(demo, told.said.emit):
        window = None
        try:
            if knock(view):  # open already (the command twice): that window comes forward, on the view asked
                return 0
            window = MainWindow(store=partial(watching_store, days, include_all),
                                brand="◆ tabmancer demo" if demo else "◆ tabmancer", demo=demo, in_tray=True)
            told.said.connect(window.demo_told)
            sys.setswitchinterval(SWITCH_SECONDS)
            if window.tray is not None:  # a monitor or a dialog closed while the window is in the tray: no quit
                app.setQuitOnLastWindowClosed(False)
                window.quit_now.connect(app.quit)
            if view:
                window.set_view(view)
            window.show()
            if not demo:  # an update got ready and never put in place
                threading.Thread(target=updating.tidy, daemon=True, name="tabmancer-update-tidy").start()
            code = app.exec()
            if not window.closed:  # the app was told to quit (a logoff, say), the window not closed: closed
                window.leaving = True  # now, never to the tray, its lock let go and its layout kept; nothing
                window.close()  # can be asked now; a handover being written: settle waits for it
            return code
        finally:
            app.setQuitOnLastWindowClosed(last_closed_quits)
            sys.setswitchinterval(switched)
            if window is not None:
                window.timer.stop()
                window.ticker.stop()
                window.settle()
                window.deleteLater()  # gone here, on the GUI thread: never freed by a collection on another one
            told.deleteLater()
            QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)
            if window is not None and window.reopening and window.closed and not demo:
                with contextlib.suppress(OSError):  # it is up to date all the same, and opened by hand
                    updating.reopen(["--days", f"{days:g}", *(["--all"] if include_all else [])])
