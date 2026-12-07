"""The team monitor in a desktop window: `tabmancer desktop --monitor [team]`.

The terminal monitor's team (`tabmancer --terminal team watch`) in the dashboard's black, with room: the team
as a picture that moves in the middle (teamgraph: messages fly along the wires, members breathe),
and as panels you can drag, split, float and close (View puts them back): a card a member, the
conversation as lanes, the messages, the team's hours and the plan limits as rings. The menus name
every key of the monitor and the key bar stays under the window; View also says how much moves.

Every key of the terminal monitor works here, on your keys only. The team is read through the one-team
store on a thread of its own, every two seconds. Enter goes to a member's open tab (a click on it in the
picture too; a right-click: its actions), and opens a closed one. What changes the team (s a d g h H x p)
acts through a dashboard window, the monitor's hands: the one M was pressed in, or, opened on its own
(`tabmancer desktop --monitor`), one of its own that is never shown, as the terminal monitor acts through
the dashboard under it (MainWindow with monitor: it never acts, never claims the actor lock, has no door
for `tabmancer` to knock at). So the dialogs are the window's (teamkeysdialogs; h's and H's shown over this
one), and so are the presses, the openings and the handovers (teamkeys.TeamKeys: one copy); what they say
comes here while you are in this window. What runs by itself (continuing at a reset, desktop notes) stays
with the dashboard that acts. D brings the dashboard forward: the one M was pressed in, or one open
already; else it starts one (`tabmancer desktop`), never the hidden hands. Ctrl+K finds any of the
monitor's commands by a few of its words, or a member by name (commandbar).
"""

from __future__ import annotations

import subprocess
import sys
import threading
import weakref
from collections.abc import Callable
from datetime import datetime
from functools import partial
from typing import TYPE_CHECKING

from PySide6.QtCore import QEvent, QObject, QPoint, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtNetwork import QLocalServer
from PySide6.QtWidgets import (
    QApplication,
    QDockWidget,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMainWindow,
    QMenu,
    QScrollArea,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from .. import (
    __version__,
    agy,
    bitart,
    clis,
    commands,
    engine,
    errorlog,
    focus,
    launch,
    shortcuts,
    teams,
    teamwatch,
    teamwords,
)
from ..commands import short
from ..config import config_dir
from ..keys import MONITOR_KEYS
from ..sessions import Exit, Session, Status
from ..store import Snapshot, TeamStore
from ..tokens import human
from . import commandbar, frame, icon, look, teamgraph, teamkeysdialogs
from .conversation import Conversation, fixed
from .frame import DEMO_ENV, LAYOUT_FILE, LAYOUT_VERSION, KeysDialog, made_up_world  # noqa: F401  (the first two: named here for the tests)
from .naming import NameDialog
from .widgets import (
    HourChart,
    KeyBar,
    LimitRing,
    MemberCard,
    Pill,
    bit_pixmap,
    facts_html,
    last_words,
    text_label,
    tone_colour,
)

if TYPE_CHECKING:
    from .main import MainWindow

POLL_MS = 2000  # as often as the terminal monitor reads its team
SAID_MS = 7000  # how long Bit says what just happened before it says how the team stands again
ACTOR_MS = engine.ACTOR_SECONDS * 1000  # whether any dashboard acts, looked at as often as the terminal monitor did
CARD_WIDTH = 340  # a card's least width: as many columns as fit
# The monitor's keys that work here: every one MONITOR_KEYS names, as in the terminal monitor.
HERE = {key for _group, keys in MONITOR_KEYS for key, _action, _words in keys}
MEMBER_KEYS = ("Enter", "p", "H", "d")  # what a right-click on a member offers: what acts on the picked one
MENUS = {"Members": "&Members", "The team": "&Team", "Windows": "&Windows"}
KEY_BAR = [("← →", "member"), ("Enter", "its tab"), ("j", "needs you"), ("p", "write"), ("Esc", "everyone"),
           ("s", "start"), ("a", "add"), ("d", "take off"), ("g", "goal"), ("h", "hand over"), ("H", "member over"),
           ("x", "close"), ("T", "teams"), ("D", "dashboard"), (commandbar.KEY, "commands"), ("?", "keys"),
           ("q", "quit")]
PICK_FIRST = "Pick a member first: ← →, or its name here."  # a command on the picked member, nobody picked
NOT_READ = "{team} is not read yet: a moment."  # a team key before the first reading
# The window M was pressed in has closed meanwhile (it closes its monitors, so rarely seen).
NO_HANDS = "The dashboard this monitor acts through has closed: D opens one, and M there this monitor again."
DASHBOARD_FRONT = "The dashboard is in front."
DASHBOARD_OPENS = "The dashboard opens in a window of its own."
DASHBOARD_DEMO = "D would start the dashboard (tabmancer desktop) now: the demo starts nothing."
MESSAGE_ABOUT = "Typed into its tab once it waits for you; over the team bus for a team on it; a closed one opens with it."
MESSAGE_KEYS = [("Enter", "send"), ("Esc", "cancel")]
QUIT_AGAIN_MS = 8000  # q (or X) once with something unfinished: again this soon closes it
SEVERITY = {"error": look.RED, "warning": look.AMBER}  # a note's colour on Bit's line
AGY_TONE = {"ok": look.CYAN, "low": look.AMBER, "out": look.RED, "unknown": look.MUTED}
GROUND = {look.AMBER: "#221b0c", look.RED: "#2a0f0e"}  # a pill's patch under amber or red words


def sequences(key: str) -> list[QKeySequence]:
    """The shortcuts of a key as MONITOR_KEYS writes it: 'j', 'T' (Shift+T), 'Enter', 'Esc', '?'."""
    # '?' as typed: with Shift on most layouts, which some platforms' key maps keep in the key.
    named = {"Enter": ["Return", "Enter"], "Esc": ["Escape"], "?": ["?", "Shift+?"], "← →": [], "Space": ["Space"],
             "Tab": ["Tab"], "Del": ["Delete"]}
    if key in named:
        return [QKeySequence(k) for k in named[key]]
    if len(key) == 1 and key.isalpha() and key.isupper():
        return [QKeySequence(f"Shift+{key}")]
    return [QKeySequence(key.upper())]


def nobody() -> None:
    """No hands yet (a monitor's hands_ref before its first team key)."""


def quit_words(queued: int, writing: list[str]) -> str:
    """What q (or X) says the first time when closing this monitor leaves something of its own hands undone, as the
    terminal monitor's q (monitorview.quit_note): handovers queued here for when a member finishes go with it, and
    one being written still ends first (the window waits for it) but its fresh session does not open; "" for none."""
    if not queued and not writing:
        return ""
    words = "q again closes the monitor"
    if queued:
        words += (f", and loses {queued} handover{'s' if queued != 1 else ''} queued here for when "
                  f"{'its member finishes' if queued == 1 else 'their members finish'}")
    if writing:
        words += (f". The handover of {' and '.join(writing)} being written still ends first (the window waits for "
                  "it), but what it would open next does not open")
    return words + "."


def open_dashboard(demo: bool) -> tuple[str, str]:
    """D in a monitor opened on its own: the dashboard window open already comes to the front (it is knocked at,
    main.knock); else `tabmancer desktop` starts in a process of its own, as teamwatch.open_desktop starts a
    monitor (in tabmancer's folder, no console). Never its own hands (MainWindow with monitor: no door to knock
    at). What to say, and its colour."""
    from .main import knock as knock_dashboard  # here: main imports this module

    if knock_dashboard():
        return DASHBOARD_FRONT, look.MUTED
    if demo:
        return DASHBOARD_DEMO, look.MUTED
    command = teamwatch.desktop_command("")
    command = command[:command.index("--monitor")]  # `tabmancer desktop` on the same Python, pythonw where there is one
    try:
        home = config_dir()
        home.mkdir(parents=True, exist_ok=True)
        subprocess.Popen(command, cwd=home, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                         start_new_session=sys.platform != "win32")
    except OSError as error:
        return f"Could not start the dashboard: {error}", look.RED
    return DASHBOARD_OPENS, look.MUTED


class Relay(QObject):
    """Brings what a worker thread found back to the window's thread."""

    polled = Signal(object, object, object, str)  # the store asked, its Snapshot (None: no such team), agy's bar, an error
    said = Signal(str, str)  # words, colour
    alone = Signal(bool)  # a look at the actor lock: no dashboard acts


def read_team(store: TeamStore, relay: Relay) -> None:
    """A reading of the team on a thread of its own, sent back by the relay. It holds the store and the
    relay, never the window: a window gone meanwhile is never let go of here, off the GUI thread."""
    try:
        snap, error = store.poll(), ""
        bar = agy_bar() if snap is not None and snap.agy_quota else {}
    except Exception as caught:  # noqa: BLE001 - said in the window, tried again at the next poll
        errorlog.log_error("desktop.monitor.read_team", caught)
        snap, bar, error = None, {}, f"{type(caught).__name__}: {caught}"
    try:
        relay.polled.emit(store, snap, bar, error)
    except RuntimeError:
        pass  # the window has gone meanwhile


def look_alone(relay: Relay) -> None:
    """Whether any dashboard acts, looked at on a thread of its own (engine.look as a monitor: reading another
    process can take a moment, `ps` on macOS), sent back by the relay; as read_team, it holds the relay, never
    the window. A look that fails is logged (errors.log) and the next tick looks again."""
    try:
        alone = engine.look(True, False).alone
    except Exception as error:  # noqa: BLE001 - looked at again at the next tick
        errorlog.log_error("desktop.monitor.look_alone", error)
        return
    try:
        relay.alone.emit(alone)
    except RuntimeError:
        pass  # the window has gone meanwhile


def switch_tab(relay: Relay, session: Session, name: str) -> None:
    """Enter's tab switch on a thread of its own (finding the tab takes a moment), what it came to said on
    Bit's line; as switch_failed, it holds the relay, never the window."""
    found = focus.focus_session(session)
    try:
        relay.said.emit(f"Switched to {name}'s tab." if found else
                        f"Could not find {name}'s tab. It may be open outside Windows Terminal, or renamed.",
                        look.TEXT if found else look.AMBER)
    except RuntimeError:
        pass  # the window has gone meanwhile


def switch_failed(relay: Relay, error: BaseException, path) -> None:
    """Enter's tab switch raised: said on Bit's line (the details in errors.log); it holds the relay, never the
    window."""
    try:
        relay.said.emit(errorlog.failed_words("switch", error, path), look.RED)
    except RuntimeError:
        pass  # the window has gone meanwhile


class CardsArea(QScrollArea):
    """The members' cards in a panel: says when it is resized, so they fill as many columns as fit."""

    resized = Signal()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.resized.emit()


def words_label(words: str = "", colour: str = look.TEXT, size: float = 9.5, bold: bool = False,
                wrap: bool = False) -> QLabel:
    """A label of words: text_label in the UI font. Ids, paths, numbers and models inside its rich text go in
    fixed()."""
    out = text_label(words, colour, size, bold, wrap)
    out.setFont(look.ui_font(size, bold))
    return out


def bit_pose(snap: Snapshot | None) -> bitart.Pose:
    """Bit beside the team: alert when someone needs you, at work with it, glad when all is quiet."""
    if snap is not None and any(m.needs_you for m in snap.view.members):
        return bitart.Pose(eyes="wide", beacon=1.0, beacon_colour=(248, 81, 73), right=bitart.Arm("raise", 20))
    if snap is not None and any(m.tone == "working" for m in snap.view.members):
        return bitart.Pose(eyes="focused", look=(0.4, 0.0))
    return bitart.Pose(eyes="happy")


def bit_words(snap: Snapshot | None, team: str, bar: dict | None = None) -> tuple[str, str]:
    """What Bit says of the team, and in which colour: who needs you first, then agy's chain when
    all of it is out (agy.bar_view's words), then who is at work."""
    if snap is None:
        return f"Reading {team}…" if team else "No team picked: T picks one.", look.MUTED
    waiting = [m.name for m in snap.view.members if m.needs_you]
    if waiting:
        who = ", ".join(waiting)
        return f"{who} {'needs' if len(waiting) == 1 else 'need'} you: j picks them in turn.", look.RED
    if bar and bar.get("said"):
        return str(bar["said"]), look.AMBER
    working = [m.name for m in snap.view.members if m.tone == "working"]
    if working:
        return f"{', '.join(working)} at work.", look.BLUE
    if not snap.view.open:
        return f"Nobody of {team} is open.", look.MUTED
    return "All quiet.", look.MUTED


class MonitorWindow(QMainWindow):
    def __init__(self, team: str, *, store: Callable[[str], TeamStore] = TeamStore, poll_ms: int = POLL_MS,
                 start: bool = True, hands: Callable[[], MainWindow | None] | None = None, own_hands: bool = False,
                 demo: bool = False) -> None:
        """hands: the dashboard window the team's keys act through, asked for at a key (a weak reference to the one
        M was pressed in; run's maker of the monitor's own, never shown: own_hands); None, the keys say so."""
        super().__init__()
        self.collected = frame.collector().hold(self)  # Python's cycle collector on this thread while it is up
        self.make_hands = hands
        self.own_hands = own_hands
        self.hands_ref: Callable[[], MainWindow | None] = nobody  # the hands heard so far (front.over looks)
        self.demo = demo  # D starts nothing over the made-up team
        self.quitting = False  # q (or X) once with something unfinished: the next one closes it
        self.leaving = False  # run closes it as the app quits: nothing is asked
        self.make_store = store
        self.team = team
        self.store: TeamStore | None = store(team) if team else None
        self.snap: Snapshot | None = None
        self.picked: str | None = None
        self.needs_turn = -1
        self.waiting = False
        self.reader: threading.Thread | None = None
        self.looker: threading.Thread | None = None  # a look at the actor lock under way (tick_actor)
        self.told_alone = False  # said that no dashboard acts, till one does again (Engine.seen's told_alone)
        self.accent = look.accent()
        self.colours: dict[str, str] = {}
        self.cards: dict[str, MemberCard] = {}
        self.columns = 0
        self.bar: dict = {}
        self.shown_pills: list = []
        self.ring_widgets: list[LimitRing] = []
        self.relay = Relay(self)  # the window's, on its thread: never freed with a cycle on a reader's
        self.relay.polled.connect(self.take)
        self.relay.said.connect(self.say)
        self.relay.alone.connect(self.seen_alone)
        self.said_timer = QTimer(self)
        self.said_timer.setSingleShot(True)
        self.said_timer.timeout.connect(self.show_bit)
        self.door = QLocalServer(self)  # a second monitor of this team knocks here instead of opening
        self.door.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        self.door.newConnection.connect(self.answer_door)
        self.open_door()
        self.setStyleSheet(look.sheet(self.accent))
        self.resize(1500, 950)
        self.build()
        self.default_state = self.saveState(LAYOUT_VERSION)
        known = frame.restore_layout(self, "monitor")
        frame.place_new(self, known, self.docks["members"], [self.docks["messages"], self.docks["usage"]],
                        Qt.DockWidgetArea.RightDockWidgetArea)
        self.name_window()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.actor_timer = QTimer(self)  # as the terminal monitor's tick_actor: the first look after ACTOR_MS
        self.actor_timer.timeout.connect(self.tick_actor)
        if start:
            self.timer.start(poll_ms)
            self.actor_timer.start(ACTOR_MS)
            self.poll()

    # --- building ---------------------------------------------------------------------------------

    def build(self) -> None:
        central = QWidget()
        central.setObjectName("central")
        box = QVBoxLayout(central)
        box.setContentsMargins(16, 12, 16, 8)
        box.setSpacing(8)
        top = QHBoxLayout()
        self.head = words_label(size=11)
        self.head.setTextFormat(Qt.TextFormat.RichText)
        top.addWidget(self.head)
        top.addStretch()
        self.pills = QHBoxLayout()
        self.pills.setSpacing(6)
        top.addLayout(self.pills)
        box.addLayout(top)
        self.goal = words_label(size=9.5, wrap=True)
        self.goal.setTextFormat(Qt.TextFormat.RichText)
        box.addWidget(self.goal)
        self.needs = words_label(size=9.5, wrap=True)
        self.needs.setTextFormat(Qt.TextFormat.RichText)
        self.needs.setStyleSheet(f"background:#1f0d0c; border-left:3px solid {look.RED}; padding:5px 10px;")
        self.needs.hide()
        box.addWidget(self.needs)
        self.grid_host = QWidget()
        column = QVBoxLayout(self.grid_host)
        column.setContentsMargins(0, 0, 0, 0)
        self.grid = QGridLayout()
        self.grid.setSpacing(8)
        column.addLayout(self.grid)
        column.addStretch(1)  # the cards as tall as they need, the room left under them
        scroll = CardsArea()
        scroll.resized.connect(self.reflow_cards)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(self.grid_host)
        scroll.setStyleSheet(f"QScrollArea {{ background:{look.BLACK}; }} QWidget {{ background:{look.BLACK}; }}")
        self.cards_area = scroll
        self.graph = teamgraph.TeamGraph()
        self.graph.member_clicked.connect(self.click_member)
        self.graph.member_menu.connect(self.member_menu)
        self.member_popup: QMenu | None = None
        box.addWidget(self.graph, 1)
        self.picked_lines = words_label(size=9.5, wrap=True)
        self.picked_lines.setTextFormat(Qt.TextFormat.RichText)
        self.picked_lines.setStyleSheet(f"background:{look.SURFACE}; border-radius:4px; padding:6px 10px;")
        box.addWidget(self.picked_lines)
        floor = QHBoxLayout()
        self.bit = QLabel()
        self.bit.setStyleSheet("background:transparent;")
        self.bit_line = words_label(size=9.5)
        floor.addWidget(self.bit, 0, Qt.AlignmentFlag.AlignBottom)
        floor.addWidget(self.bit_line, 1, Qt.AlignmentFlag.AlignVCenter)
        box.addLayout(floor)
        self.setCentralWidget(central)

        self.lanes = Conversation()
        self.messages = QTextBrowser()
        self.messages.setFont(look.ui_font(9.5))
        self.messages.setOpenLinks(False)
        usage = QWidget()
        usage.setStyleSheet(f"background:{look.SUNKEN};")
        usage_box = QVBoxLayout(usage)
        usage_box.setContentsMargins(8, 8, 8, 8)
        self.hours = HourChart(self.accent)
        usage_box.addWidget(self.hours, 1)
        self.rings = QHBoxLayout()
        self.rings.setSpacing(4)
        usage_box.addLayout(self.rings)
        self.docks = {
            "members": self.dock("Members", scroll, Qt.DockWidgetArea.RightDockWidgetArea),
            "conversation": self.dock("Conversation", self.lanes, Qt.DockWidgetArea.BottomDockWidgetArea),
            "messages": self.dock("Messages", self.messages, Qt.DockWidgetArea.RightDockWidgetArea),
            "usage": self.dock("Usage", usage, Qt.DockWidgetArea.RightDockWidgetArea),
        }
        self.tabifyDockWidget(self.docks["members"], self.docks["messages"])  # the cards a tab behind the messages
        self.docks["messages"].raise_()
        self.resizeDocks([self.docks["messages"]], [560], Qt.Orientation.Horizontal)
        self.resizeDocks([self.docks["conversation"]], [240], Qt.Orientation.Vertical)
        self.build_menus()
        self.keybar = KeyBar(KEY_BAR)
        self.statusBar().addWidget(self.keybar, 1)
        self.show_bit()

    def dock(self, title: str, widget: QWidget, area: Qt.DockWidgetArea) -> QDockWidget:
        made = QDockWidget(title, self)
        made.setObjectName(f"dock-{title.lower()}")  # saveState keeps each panel by it
        made.setWidget(widget)
        made.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetMovable
                         | QDockWidget.DockWidgetFeature.DockWidgetFloatable
                         | QDockWidget.DockWidgetFeature.DockWidgetClosable)
        made.setFont(look.ui_font(9))
        self.addDockWidget(area, made)
        return made

    def build_menus(self) -> None:
        """A menu a group of the monitor's keys, every key in it, as MONITOR_KEYS has them. View brings closed
        panels back."""
        bar = self.menuBar()
        bar.setFont(look.ui_font(9.5))
        self.actions_by_key: dict[str, list[QAction]] = {}
        doing = {"← →": None, "Enter": self.go_to_tab, "j": self.next_needs, "p": self.message, "Esc": self.clear_pick,
                 "s": self.start_team, "a": self.add_members, "d": self.remove_member, "g": self.edit_goal,
                 "h": self.handover_team, "H": self.handover_member, "x": self.close_team, "T": self.choose_team,
                 "D": self.dashboard, "?": self.show_keys, "q": self.close}
        for group, keys in MONITOR_KEYS:
            menu = bar.addMenu(MENUS.get(group, group))
            menu.setToolTipsVisible(True)
            for key, _action, words in keys:
                if key == "← →":
                    made = [self.action(menu, "Next member", [QKeySequence("Right")], self.pick_next, words),
                            self.action(menu, "Previous member", [QKeySequence("Left")], self.pick_previous, words)]
                else:
                    made = [self.action(menu, short(words), sequences(key), doing.get(key), words)]
                for action in made:
                    action.setData(words)
                self.actions_by_key[key] = made
        view = bar.addMenu("&View")
        for dock in self.docks.values():
            view.addAction(dock.toggleViewAction())
        view.addSeparator()
        reset = QAction("Put the panels back", self)
        reset.triggered.connect(self.reset_layout)
        view.addAction(reset)
        view.addSeparator()
        self.motion = teamgraph.MotionMenu(self, view.addMenu("Reduce motion"))
        self.motion.changed.connect(self.motion_changed)
        self.motions = self.motion.group
        helping = bar.addMenu("&Help")
        finding = QAction("Find a command…", self)
        finding.setShortcut(QKeySequence(commandbar.KEY))
        finding.setShortcutContext(Qt.ShortcutContext.WindowShortcut)
        finding.triggered.connect(self.open_commands)
        helping.addAction(finding)
        self.addAction(finding)
        self.command_bar = commandbar.CommandBar(self, self.accent, "a command or a member…")
        self.command_bar.chosen.connect(self.run_command)
        keys = QAction("All keys…", self)
        keys.triggered.connect(self.show_keys)
        helping.addAction(keys)
        about = QAction(f"tabmancer {__version__}", self)
        about.setEnabled(False)
        helping.addAction(about)

    def action(self, menu, text: str, keys: list[QKeySequence], does, words: str) -> QAction:
        made = QAction(text, self)
        made.setShortcuts(keys)
        made.setShortcutContext(Qt.ShortcutContext.WindowShortcut)
        made.setStatusTip(words)
        made.setToolTip(words)
        if does is not None:
            made.triggered.connect(does)
        menu.addAction(made)
        self.addAction(made)  # the key works with the menu closed
        return made

    # --- reading ----------------------------------------------------------------------------------

    def poll(self) -> None:
        """Read the team on a thread of its own (one read at a time): the window never waits on it."""
        if self.waiting or self.store is None:
            return
        self.waiting = True
        self.reader = threading.Thread(target=read_team, args=(self.store, self.relay), daemon=True,
                                       name="tabmancer-monitor")
        self.reader.start()

    def settle(self, seconds: float = 10) -> None:
        """Wait for a read under way, and a look at the actor lock (on closing, and in tests before what it
        reads goes)."""
        for thread in (self.reader, self.looker):
            if thread is not None:
                thread.join(seconds)

    def tick_actor(self) -> None:
        """Every ACTOR_MS: whether any dashboard acts at all, on a thread of its own, one look at a time. A
        monitor never acts: with no dashboard open, nothing continues sessions or brings desktop notes, and
        Bit says so (seen_alone)."""
        if self.looker is not None and self.looker.is_alive():
            return
        self.looker = threading.Thread(target=look_alone, args=(self.relay,), daemon=True,
                                       name="tabmancer-monitor-actor")
        self.looker.start()

    def seen_alone(self, alone: bool) -> None:
        """What a look found: said once each time no dashboard is open (engine.ALONE, as Engine.seen says it in
        a terminal monitor), for as long as the note is meant to stay; again only after one was open."""
        if alone and not self.told_alone:
            self.put_bit(engine.ALONE.words, look.AMBER)
            self.said_timer.start(int((engine.ALONE.seconds or SAID_MS / 1000) * 1000))
        self.told_alone = alone

    def take(self, store: TeamStore, snap: Snapshot | None, bar: dict, error: str) -> None:
        self.waiting = False
        if store is not self.store:
            return  # another team picked meanwhile
        self.bar = bar
        if error:
            self.say(f"Could not read {self.team}: {error}", look.AMBER)
            return
        if snap is None:
            self.snap = None
            self.say(f"There is no team {self.team} (any more). T picks another.", look.AMBER)
            return
        if self.snap is None:
            team = teams.load().get(self.team)
            self.colours = teamwords.colours(team, self.accent) if team is not None else {}
        self.snap = snap
        if [m.name for m in snap.view.members] != list(self.cards):
            team = teams.load().get(self.team)
            self.colours = teamwords.colours(team, self.accent) if team is not None else self.colours
        self.show_team()

    # --- showing ----------------------------------------------------------------------------------

    def name_window(self) -> None:
        self.setWindowTitle(f"{self.team} · tabmancer monitor" if self.team else "tabmancer monitor")

    def show_team(self) -> None:
        snap = self.snap
        if snap is None:
            return
        view = snap.view
        if self.picked is not None and self.picked not in {m.name for m in view.members}:
            self.picked = None
        said = len(snap.state.said)
        counts = f"{view.open} of {len(view.members)} open  ·  {said} message{'s' * (said != 1)}"
        if view.tokens:
            counts += f"  ·  {human(view.tokens)} tokens"
        head = (look.span("TEAM ", f"bold {look.TEXT}") + look.span(view.name, f"bold {self.accent}")
                + look.span("  ·  ", look.MUTED) + fixed(counts, "", look.MUTED))  # the counts: a readout, in mono
        self.head.setText(head)
        self.goal.setText(look.span("Goal  ", look.MUTED) + look.span(view.goal or "no goal written", look.TEXT))
        needs = teamwords.needs_parts(view, self.colours, tone_colour)  # as the terminal monitor says it
        self.needs.setVisible(needs is not None)
        if needs is not None:
            self.needs.setText("".join(look.span(words, style) for words, style in needs))
        self.show_pills(snap)
        motion = teamgraph.motion()  # b in the dashboard calms them, as it calms Bit
        self.graph.set_motion(motion)
        self.lanes.set_motion(motion)
        self.graph.set(view, snap.state.said, self.colours, self.picked)
        self.show_cards(view)
        self.show_picked()
        self.lanes.set(snap.state.team, snap.state.said, view, self.colours, self.picked)
        self.show_messages(view)
        self.hours.set(snap.hours)
        self.show_rings(snap)
        if not self.said_timer.isActive():
            self.show_bit()

    def show_pills(self, snap: Snapshot) -> None:
        """The plan limits ('Claude session 34%', 'week 61%', as the terminal monitor's quota line says
        them; when each lifts in its tip) and agy's chain as the dashboard's top bar says it."""
        pills = []
        for i, limit in enumerate(snap.limits):
            colour = look.percent_colour(limit.percent)
            lifts = f"lifts {limit.resets:%a %H:%M}" if limit.resets else limit.resets_text or ""
            pills.append((f"{'' if i else 'Claude '}{limit.label} {limit.percent}%", colour,
                          GROUND.get(colour, "#1c1c1c"), lifts))
        if self.bar.get("limits"):
            for i, limit in enumerate(self.bar["limits"]):
                colour = look.percent_colour(limit.percent)
                lifts = f"lifts {limit.resets:%a %H:%M}" if limit.resets else limit.resets_text or ""
                prefix = f"{agy.NAME} "
                label = limit.label[len(prefix):] if (i and limit.label.startswith(prefix)) else limit.label
                pills.append((f"{label} {limit.percent}%", colour, GROUND.get(colour, "#1c1c1c"), lifts))
        else:
            for words, tone in self.bar.get("parts") or []:
                pills.append((words, AGY_TONE.get(tone, look.MUTED), "#0f2326", ""))
        if pills == self.shown_pills:
            return
        self.shown_pills = pills
        clear(self.pills)
        for words, colour, ground, tip_words in pills:
            pill = Pill(words, colour, ground)
            pill.setToolTip(tip_words)
            self.pills.addWidget(pill)

    def show_cards(self, view) -> None:
        names = [m.name for m in view.members]
        columns = max(1, min(len(names) or 1, self.cards_area.viewport().width() // CARD_WIDTH))
        if names != list(self.cards) or columns != self.columns:
            for card in self.cards.values():
                card.deleteLater()
            self.cards = {name: MemberCard() for name in names}
            for i, card in enumerate(self.cards.values()):
                self.grid.addWidget(card, i // columns, i % columns)
            self.columns = columns
        for member in view.members:
            self.cards[member.name].set(member, self.colours, member.name == self.picked, self.accent)

    def show_picked(self) -> None:
        snap = self.snap
        if snap is None:
            return
        view = snap.view
        member = next((m for m in view.members if m.name == self.picked), None)
        if member is None:
            first = look.span("everyone", f"bold {look.TEXT}") + look.span("  ·  ", look.MUTED) + fixed(
                f"{view.open} of {len(view.members)} open", "", look.MUTED)
            newest = view.latest[-1] if view.latest else None
            second = (look.span("last ", look.DIM) + fixed(f"{newest.at:%H:%M}", "", look.DIM) + look.span("  ", look.DIM)
                      + look.span(f"{newest.sender} → {newest.receiver}: {newest.text}", look.TEXT)
                      if newest is not None else look.span("Nothing said yet.", look.MUTED))
        else:
            first = (look.span(member.name, f"bold {self.colours.get(member.name, look.TEXT)}")
                     + look.span("  ·  ", look.DIM)
                     + look.span(teamwords.member_status_words(member), tone_colour(member.tone))
                     + look.span("  ·  ", look.DIM) + facts_html(member, leave_out_model=False))
            second = last_words(member, self.colours)
        self.picked_lines.setText(f"{first}<br>{second}")

    def show_messages(self, view) -> None:
        rows = []
        for message in reversed(view.latest):
            when = f"{message.at:%H:%M}" if message.at else "     "
            rows.append(fixed(when, "", look.DIM) + look.span("  ", look.DIM)
                        + look.span(message.sender, f"bold {self.colours.get(message.sender, look.TEXT)}")
                        + look.span(" → ", look.MUTED)
                        + look.span(message.receiver, f"bold {self.colours.get(message.receiver, look.TEXT)}")
                        + "<br>" + look.span(message.text, look.TEXT))
        html = "<br><br>".join(rows) or look.span("Nothing said yet.", look.MUTED)
        if html != getattr(self, "messages_html", None):
            self.messages_html = html
            self.messages.setHtml(html)

    def show_rings(self, snap: Snapshot) -> None:
        """A ring a Claude plan limit (how much is used) and a model of agy's chain (how much is left)."""
        rings = []
        for limit in snap.limits:
            under = f"lifts {limit.resets:%a %H:%M}" if limit.resets else limit.resets_text or ""
            colour = look.percent_colour(limit.percent)
            rings.append((f"Claude {limit.label}", limit.percent / 100, f"{limit.percent}%", under,
                          colour if colour != look.TEXT else self.accent))
        today = datetime.now().date()
        agy_label = clis.label("agy")
        for standing in snap.agy_quota.get("chain") or []:
            name, left, back = standing.get("name") or standing.get("model", "?"), standing.get("left"), standing.get("back")
            if back is not None:  # 'Neon out till 14:00', as the terminal monitor says it
                when = f"{back:%H:%M}" if back.date() == today else f"{back:%a %H:%M}"
                rings.append((agy_label, 0.0, "out", f"{name}\nout till {when}", look.RED))
            elif left is None:
                rings.append((agy_label, 0.0, "?", f"{name}\nquota not known now", look.MUTED))
            else:  # its colour as the terminal monitor's: amber from 60% used, red from 85%
                colour = look.percent_colour(100 - left)
                rings.append((agy_label, left / 100, f"{left:.0f}%", f"{name}\nleft · {standing.get('span') or 'limit'}",
                              look.CYAN if colour == look.TEXT else colour))
        if len(rings) != len(self.ring_widgets):
            clear(self.rings)
            self.ring_widgets = [LimitRing() for _ in rings]
            for ring in self.ring_widgets:
                self.rings.addWidget(ring, 0, Qt.AlignmentFlag.AlignTop)  # rings of two under-lines are taller
            self.rings.addStretch()
        for ring, shown in zip(self.ring_widgets, rings, strict=True):
            ring.set(*shown)

    def show_bit(self) -> None:
        words, colour = bit_words(self.snap, self.team, self.bar)
        self.put_bit(words, colour)

    def put_bit(self, words: str, colour: str) -> None:
        pixmap = bit_pixmap(bit_pose(self.snap), 0.6)
        self.bit.setPixmap(pixmap)
        self.bit_line.setText(words)
        self.bit_line.setStyleSheet(f"color:{colour}; background:transparent;")

    def say(self, words: str, colour: str = look.TEXT) -> None:
        """Bit says what just happened for a few seconds, then how the team stands again."""
        self.put_bit(words, colour)
        self.said_timer.start(SAID_MS)

    # --- keys -------------------------------------------------------------------------------------

    def members(self) -> list:
        return list(self.snap.view.members) if self.snap is not None else []

    def pick_next(self) -> None:  # methods, not lambdas: a lambda holds the window, closed yet alive
        self.pick(1)

    def pick_previous(self) -> None:
        self.pick(-1)

    def pick(self, step: int) -> None:
        members = self.members()
        if not members:
            return
        names = [m.name for m in members]
        at = names.index(self.picked) if self.picked in names else (-1 if step > 0 else 0)
        self.picked = names[(at + step) % len(names)]
        self.refresh_pick()

    def clear_pick(self) -> None:
        self.picked = None
        self.refresh_pick()

    def next_needs(self) -> None:
        waiting = [m.name for m in self.members() if m.needs_you]
        if not waiting:
            self.say("Nobody needs you right now.", look.MUTED)
            return
        self.needs_turn = (self.needs_turn + 1) % len(waiting)
        self.picked = waiting[self.needs_turn]
        self.refresh_pick()

    def refresh_pick(self) -> None:
        if self.snap is None:
            return
        self.show_cards(self.snap.view)
        self.show_picked()
        state = self.snap.state
        self.lanes.set(state.team, state.said, self.snap.view, self.colours, self.picked)
        self.graph.set(self.snap.view, state.said, self.colours, self.picked)

    def click_member(self, name: str) -> None:
        """A click on a member in the picture: picked, and its tab to the front (Enter)."""
        self.picked = name
        self.refresh_pick()
        self.go_to_tab()

    def member_menu(self, name: str, at: QPoint) -> None:
        """A right-click on a member: picked, and what can be done to it, as the menus name it."""
        self.picked = name
        self.refresh_pick()
        if self.member_popup is not None:
            self.member_popup.close()
        menu = QMenu(self)
        menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        menu.setToolTipsVisible(True)
        title = menu.addAction(name)
        title.setEnabled(False)
        menu.addSeparator()
        for key in MEMBER_KEYS:
            for action in self.actions_by_key.get(key, []):
                menu.addAction(action)
        menu.aboutToHide.connect(lambda menu=menu: self.popup_gone(menu))  # at once, not when deleted later
        self.member_popup = menu
        menu.popup(at)

    def popup_gone(self, menu: QMenu) -> None:
        if self.member_popup is menu:  # not a newer one
            self.member_popup = None

    def motion_changed(self) -> None:
        """View ▸ Reduce motion picked: the picture moves as it says now."""
        self.graph.set_motion(teamgraph.motion())
        self.lanes.set_motion(teamgraph.motion())

    def go_to_tab(self) -> None:
        """Enter: the picked member's tab to the front, where it is open in one; a closed one opens, resumed when it
        has a session (TeamKeys.open_member, through the hands)."""
        if self.snap is None or self.picked is None:
            self.say("Pick a member with ← → first.", look.MUTED)
            return
        state = self.snap.state
        session = state.sessions.get(self.picked)
        name = self.picked
        if session is None or session.exit is not Exit.RUNNING:
            hands = self.hands()
            if hands is not None:
                member = next((m for m in state.team.members if m.name == name), None)
                hands.front.team_keys().open_member(state.team, member, session)
            return
        if session.status is Status.BACKGROUND:
            self.say(f"{name} runs in the background, with no tab: B in the dashboard attaches to it.", look.MUTED)
            return
        threading.Thread(target=errorlog.guarded, args=("desktop.monitor.switch", switch_tab, self.relay,
                                                        session, name),
                         kwargs={"failed": partial(switch_failed, self.relay)}, daemon=True,
                         name="tabmancer-focus").start()

    def choose_team(self) -> None:
        names = sorted(teams.load())
        if not names:
            self.say("There is no team yet: T in the dashboard makes one.", look.AMBER)
            return
        at = names.index(self.team) if self.team in names else 0
        name, ok = QInputDialog.getItem(self, "Teams", "Watch which team?", names, at, False)
        if ok and name:
            self.switch_team(name)

    def switch_team(self, name: str) -> None:
        if name == self.team and self.store is not None:
            return
        if knock(name):  # watched in a window of its own already: that one comes forward, this one stays
            self.say(f"{name} is open in another window: brought to the front.", look.MUTED)
            return
        self.team, self.store, self.snap, self.picked, self.needs_turn = name, self.make_store(name), None, None, -1
        self.graph.clear()  # the new team's messages so far stay put
        self.lanes.clear()
        for card in self.cards.values():
            card.deleteLater()
        self.cards, self.columns = {}, 0
        self.name_window()
        self.open_door()
        self.show_bit()
        self.poll()

    def open_commands(self) -> None:
        """Ctrl+K: the palette, over every key of the monitor (the ones on the picked member greyed while nobody
        is picked: p goes to the lead then) and the team's members."""
        entries = commands.commands(MONITOR_KEYS, HERE, "", needs_pick={"Enter", "d", "H"},
                                    picked=self.picked is not None, pick_first=PICK_FIRST)
        self.command_bar.offer(entries + commands.member_jumps(self.members()))

    def run_command(self, command: commands.Command) -> None:
        """What the palette picked: a key runs its menu action (← →: the next member); a member is picked."""
        if command.kind == "member":
            self.picked = command.target
            self.refresh_pick()
            return
        made = [action for action in self.actions_by_key.get(command.key, []) if action.isEnabled()]
        if made:
            made[0].trigger()

    def show_keys(self) -> None:
        KeysDialog(self, "Keys · tabmancer monitor", MONITOR_KEYS, HERE, "").show()

    # --- the team's keys, through the hands ----------------------------------------------------------

    def hands(self) -> MainWindow | None:
        """The dashboard window the team's keys act through (its front's teamkeys.TeamKeys, as its own Team menu's:
        the same dialogs, presses, openings and handovers): the one M was pressed in, or this monitor's own, never
        shown (run makes it at the first key). Its notes are said here too (hear). None: said why."""
        hands = self.make_hands() if self.make_hands is not None else None
        if hands is None:
            self.say(NO_HANDS, look.AMBER)
            return None
        if self.hands_ref() is not hands:
            self.hands_ref = weakref.ref(hands)
            hands.front.heard.connect(self.hear)
        return hands

    def hear(self, words: str, seconds: float, severity: str) -> None:
        """A note the hands said: on Bit's line here too while you are in this monitor (always for its own hands,
        which nobody sees), for as long as it is meant to stay."""
        if self.own_hands or self.looked_at():
            self.put_bit(words, SEVERITY.get(severity, look.TEXT))
            self.said_timer.start(max(SAID_MS, int(seconds * 1000)))

    def looked_at(self) -> bool:
        """Whether you are in this monitor: it, or a dialog of its, is the active window."""
        active = QApplication.activeWindow()
        return active is not None and (active is self or active.parent() is self)

    def team_now(self) -> teams.TeamState | None:
        """The team as the newest reading has it; before the first, said."""
        if self.snap is None:
            self.say(NOT_READ.format(team=self.team or "The team"), look.MUTED)
            return None
        return self.snap.state

    def members_now(self) -> dict[str, Session | None]:
        """The members, each with its session (None: never run), as the newest reading has them: a dialog's answer
        comes after the readings made while it was open."""
        return dict(self.snap.state.sessions) if self.snap is not None else {}

    def member_now(self) -> tuple[teams.TeamState, teams.Member, Session | None] | None:
        """The picked member, its team and its session; nobody picked: said."""
        state = self.team_now()
        if state is None:
            return None
        member = next((m for m in state.team.members if m.name == self.picked), None)
        if member is None:
            self.say(PICK_FIRST, look.MUTED)
            return None
        return state, member, state.sessions.get(member.name)

    def start_team(self) -> None:
        """s: every member not open, the lead last (WindowFront.start_team: TeamKeys.start; its cache gone, said
        first, s again starts it)."""
        state = self.team_now()
        hands = self.hands() if state is not None else None
        if state is not None and hands is not None:
            hands.front.start_team(state.team, self.members_now())

    def add_members(self) -> None:
        """a: new members asked for, then added (teamkeysdialogs.ask_add: TeamKeys.add)."""
        state = self.team_now()
        hands = self.hands() if state is not None else None
        if state is not None and hands is not None:
            teamkeysdialogs.ask_add(self, self.accent, hands.front.team_keys, state.team, self.members_now)

    def remove_member(self) -> None:
        """d, twice: the picked member taken off the team, its sessions kept (TeamKeys.remove: the first press says
        what the second does, never the lead), then the lead told (TeamKeys.changed)."""
        found = self.member_now()
        hands = self.hands() if found is not None else None
        if found is None or hands is None:
            return
        state, member, session = found
        keys = hands.front.team_keys()
        changed = keys.remove(state.team, member, session)
        if changed is None:
            return
        self.picked = None
        self.refresh_pick()
        keys.changed(changed, self.members_now())
        self.poll()

    def edit_goal(self) -> None:
        """g: the team's goal in a box of several lines (teamkeysdialogs.ask_goal); saved, its lead told."""
        state = self.team_now()
        hands = self.hands() if state is not None else None
        if state is not None and hands is not None:
            teamkeysdialogs.ask_goal(self, self.accent, hands.front.team_keys, state.team, self.members_now)

    def handover_team(self) -> None:
        """h, twice: the whole team handed over (Engine.team_handover, the hands' engine; its dialog over this
        window, WindowFront.over)."""
        state = self.team_now()
        hands = self.hands() if state is not None else None
        if state is not None and hands is not None:
            hands.engine.team_handover(state.team, self.members_now())

    def handover_member(self) -> None:
        """H: the picked member alone handed over to a fresh session, asked how first (TeamKeys.hand_over)."""
        found = self.member_now()
        hands = self.hands() if found is not None else None
        if found is not None and hands is not None:
            _state, member, session = found
            hands.front.team_keys().hand_over(member, session)

    def close_team(self) -> None:
        """x, twice: every open member's tab closed, the sessions kept (TeamKeys.close)."""
        state = self.team_now()
        hands = self.hands() if state is not None else None
        if state is not None and hands is not None:
            hands.front.team_keys().close(state.team, self.members_now())

    def message(self) -> None:
        """p: a message for the picked member, or the lead with nobody picked, asked on one line and sent as the
        dashboard sends one (TeamKeys.tell_team: typed in once it waits for you, over the bus, or it opens with it)."""
        state = self.team_now()
        if state is None:
            return
        member = next((m for m in state.team.members if m.name == self.picked), None) or state.team.lead
        if member is None:
            self.say(PICK_FIRST, look.MUTED)
            return
        dialog = NameDialog(self, f"A message for {member.name}", "", "what it should hear", MESSAGE_KEYS,
                            self.accent, about=MESSAGE_ABOUT)
        dialog.named.connect(partial(self.send_message, state.team.name, state.team.session_name(member)))
        dialog.open()

    def send_message(self, team: str, to: str, text: str) -> None:
        hands = self.hands()
        if hands is not None and text.strip():
            hands.front.team_keys().tell_team(team, to, text)

    def dashboard(self) -> None:
        """D: the dashboard to the front: the window M was pressed in; for a monitor opened on its own, one open
        already, else one started (open_dashboard), never its hidden hands."""
        if self.own_hands or self.make_hands is None:
            self.say(*open_dashboard(self.demo))
            return
        hands = self.hands()
        if hands is not None:
            hands.come_forward()

    def unfinished(self) -> str:
        """What closing now would leave undone of this monitor's own hands (quit_words); the hands of the window M
        was pressed in stay with it: nothing."""
        hands = self.hands_ref() if self.own_hands else None
        if hands is None:
            return ""
        return quit_words(len(hands.engine.state.queued), hands.front.handing_now())

    def quit_off(self) -> None:
        self.quitting = False

    # --- one window a team ------------------------------------------------------------------------

    def open_door(self) -> None:
        """Listen under the team's name (door), so M or the command again brings this window forward."""
        self.door.close()
        if not self.team:
            return
        frame.listen(self.door, door(self.team))

    def answer_door(self) -> None:
        while (caller := self.door.nextPendingConnection()) is not None:
            caller.disconnectFromServer()
            caller.deleteLater()
        self.come_forward()

    def reopen(self) -> None:
        """Shown again once closed (M again in the dashboard window): at its door again, and read again
        as often as before."""
        self.open_door()
        self.timer.start()
        self.poll()
        self.come_forward()

    def come_forward(self) -> None:
        if self.isMinimized():
            self.showNormal()
        self.show()
        self.raise_()
        self.activateWindow()

    # --- the window -------------------------------------------------------------------------------

    def reflow_cards(self) -> None:
        if self.snap is not None:
            self.show_cards(self.snap.view)

    def reset_layout(self) -> None:
        self.restoreState(self.default_state, LAYOUT_VERSION)
        for dock in self.docks.values():
            dock.setFloating(False)
            dock.show()

    def closeEvent(self, event) -> None:
        """q or X: closed; the first time with something of its own hands unfinished, said first (unfinished)."""
        words = "" if self.quitting or self.leaving else self.unfinished()
        if words:
            event.ignore()
            self.quitting = True
            QTimer.singleShot(QUIT_AGAIN_MS, self, self.quit_off)
            self.say(words, look.AMBER)
            return
        self.door.close()
        self.timer.stop()
        self.actor_timer.stop()
        self.said_timer.stop()
        frame.save_layout(self, "monitor")
        super().closeEvent(event)
        self.collected()


def door(team: str) -> str:
    """The name a team's open monitor listens on: one per team and tabmancer folder (the demo's is
    a folder of its own), so the same team's monitor opened again comes forward instead."""
    return frame.door("monitor", team)


def knock(team: str) -> bool:
    """Whether a window watches this team already; if one does, it comes to the front."""
    return bool(team) and frame.knock(door(team))


def agy_bar() -> dict:
    """agy's chain as the dashboard's top bar says it (agy.bar_view: from the saved quota, never
    running agy); {} where this agy module has no bar_view yet."""
    bar_view = getattr(agy, "bar_view", None)
    return bar_view() if bar_view is not None else {}


def clear(layout) -> None:
    """Take every widget out of a layout (and drop it)."""
    while layout.count():
        item = layout.takeAt(0)
        widget = item.widget() if item is not None else None
        if widget is not None:
            widget.deleteLater()


def run(team: str, demo: bool = False, tabs_window: str = "") -> int:
    """The window, till it is closed. With demo, over the made-up sessions and team of `tabmancer
    --demo`, in a folder of its own that goes when it closes: nothing real is read, and what the
    demo put in place of the world is put back after it. Its team's keys act through hands of its own (made at
    the first, never shown: MainWindow with monitor), whose tabs go into the dashboard's named Windows Terminal
    window (tabs_window, else shortcuts.DASHBOARD_WINDOW, as launch.gui_tabs says); closed with it, a handover
    being written there waited for (settle)."""
    look.fonts_for_offscreen()
    app = QApplication.instance() or QApplication(["tabmancer"])
    icon.use(app)  # Bit's head, and a taskbar button of its own
    made: list[MainWindow] = []

    def hands() -> MainWindow:
        if not made:
            from .main import MainWindow  # here: main imports this module

            made.append(MainWindow(monitor=True, demo=demo))
        return made[0]

    with made_up_world(demo), launch.gui_tabs(tabs_window or shortcuts.DASHBOARD_WINDOW, chosen=bool(tabs_window)):
        team = team or ("shop" if demo else "")  # the demo's team
        window = None
        try:
            if knock(team):  # watched already (M again, or the command twice): that window comes forward
                return 0
            window = MonitorWindow(team, hands=hands, own_hands=True, demo=demo)
            window.show()
            if not team:
                QTimer.singleShot(0, window.choose_team)
            code = app.exec()
            if window.isVisible():  # the app was told to quit, the window not closed: its layout is kept too
                window.leaving = True
                window.close()
            return code
        finally:
            if window is not None:
                window.timer.stop()
                window.actor_timer.stop()
                window.settle()
                window.deleteLater()  # gone here, on the GUI thread: never freed by a collection on another one
            for shown in made:  # the hands: closed (nothing asked), a handover being written there waited for
                shown.leaving = True
                shown.close()
                shown.timer.stop()
                shown.ticker.stop()
                shown.settle()
                shown.deleteLater()
            QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)
