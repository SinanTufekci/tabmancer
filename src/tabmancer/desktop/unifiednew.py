"""The one New window (Qt): n opens it for sessions, T (twice) and the Teams panel's button for a team.

What is wanted is one box of many lines (Enter is always a line more). A session opens in the project highlighted, or
in every one ticked; a team works in one. What starts stands there as a card: the session with what it runs on
(crewsession.py), or the team, a card a member (crewcards.py) over the line-up's text (Ctrl+P shows that instead).
Ctrl+R asks unirouter.suggest_plan, off the window's thread, what fits: a session, a new team, or a team at work.

This file holds what the window does; how it looks is crewview.py's, its frame house.py's.
"""

from __future__ import annotations

import os
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QKeyEvent,
    QKeySequence,
    QMouseEvent,
    QResizeEvent,
    QShortcut,
    QShowEvent,
    QTextCursor,
    QTextDocument,
)
from PySide6.QtWidgets import QApplication, QLineEdit, QPlainTextEdit, QWidget

from .. import (
    accounts,
    accountwords,
    agy,
    clis,
    improve,
    newforms,
    picks,
    summarize,
    teamforms,
    teams,
    unirouter,
    usage,
)
from ..actions import Note
from ..launch import Launch, Mode
from ..newforms import ADVISOR_SHORT, CAP_SHORT, Project, home_as_tilde
from ..sessions import folder_key
from ..teamforms import JoinTeam, TellTeam
from . import look, tintmenu
from .crewcards import Crew, MemberCard
from .crewmoves import Moves
from .crewparts import small_head
from .crewsession import HEADS, STEPS, Segments, SessionCard
from .crewview import GoalCard, ModeSwitch, ProjectsCard, TeamStage, WideAct
from .formparts import screen_room, scroll_area
from .graphspace import TINTS
from .house import House, scroll_qss, words
from .memberrole import RoleDialog
from .naming import NameDialog
from .newsession import IMPROVE, QUOTA, ROUTE, SEVERITY, SPIN_MS, Asker, Improving, put_improved, quota_now

SESSION_MODE, TEAM_MODE = "session", "team"
WIDE, TALL = 1200, 760  # the window at its best
LEAST_WIDE, LEAST_TALL = 1060, 600
GROUND_LEAST = 420  # its middle, with two lines told under the box; for more of them it scrolls where it must
SESSION_NEEDS = 372  # the session's card with its rows well apart
EDGE = 6  # a press this near the window's edge sizes it

KEYS = [
    ("Ctrl+S", "starts what the foot says"), ("Enter", "in the projects: starts there at once (Team: picks it)"),
    ("Ctrl+M", "Session or Team"), ("Ctrl+R", "Route: what fits the task, a session or a team, and on which CLI"),
    ("Ctrl+J", "after Route: the other way it could be done, and back"),
    ("Ctrl+Shift+R", "takes Route's plan back: all as it was before, but for what you wrote"),
    ("Ctrl+E", "Improve: the prompt or goal, better said (Ctrl+Z brings yours back)"),
    ("Space", "ticks a project; several open together"), ("Tab", "to the next thing; arrows change the one you are on"),
    ("Ctrl+O", "Session: the next CLI. Team: own git worktrees"), ("Ctrl+T", "the next line-up"),
    ("Ctrl+L", "keeps the line-up as your own; on a kept one, twice forgets it"),
    ("Ctrl+P", "the line-up as text, and back to cards"), ("Ctrl+G", "what a member is told"),
    ("Ctrl+B", "the members in tabs or in the background"), ("Ctrl+K", "quiet workers"),
    ("Ctrl+N", "a new team after all, when a team at work was picked"),
    ("Arrows", "on the cards: from card to card; Enter goes in, Esc comes out"),
    ("+  Del  F2", "on a card: one more member, this one out, another name"),
    ("Ctrl+Z", "on a card: the last change taken back, a new line-up too"), ("Esc", "closes; what you typed is kept"),
]


CHANGED = {"cli": "the CLI", "model": "the model", "effort": "the effort", "cap": "the context", "advisor": "the advisor",
           "agy-model": "the model", "agy-effort": "the effort", "codex-model": "the model", "name": "the team's name",
           "members": "the members", "most": "how many at most"}  # what a plan lays out, as a note calls it


@dataclass(frozen=True)
class SessionRequest:
    """Single-mode launch request from the unified dialog (one prompt kept whole per folder)."""

    folders: list[str]
    cli: str
    prompt: str = ""
    pick: picks.Pick = field(default_factory=picks.Pick)
    account: str = ""  # the Claude Code folder of another account than your usual one


def build_launches(request: SessionRequest) -> list[Launch]:
    """One fresh session per ticked folder with the multi-line prompt kept whole."""
    prompt = teams.tidy(request.prompt) if request.prompt.strip() else None
    first_line = prompt.splitlines()[0].strip() if prompt else ""
    about = first_line if not first_line or len(first_line) <= 32 else first_line[:31] + "…"
    out: list[Launch] = []
    for cwd in request.folders:
        title = f"{Path(cwd).name or cwd}: {about or 'new'}"
        base = Launch(title=title, cwd=cwd, mode=Mode.NEW, session_id="", prompt=prompt, cli=request.cli)
        if request.cli in ("claude", "agy"):
            out.append(picks.fresh(base, request.pick))
        else:
            out.append(Launch(title=title, cwd=cwd, mode=Mode.NEW, session_id="", prompt=prompt, cli=request.cli,
                              model=request.pick.model))
    if request.cli == "claude" and request.account and not accounts.is_usual(request.account):
        out = [replace(one, env=(*one.env, ("CLAUDE_CONFIG_DIR", request.account))) for one in out]
    return out


# --- background workers ----------------------------------------------------------------------------------

def route_plan_now(seq: int, goal: str, folders: list[str], working: list[tuple[teams.Team, set[str]]],
                   taken: set[str]) -> tuple[int, str, unirouter.Plan | None, str]:
    """Run the unified router off the UI thread: (seq, goal, Plan, '') or (seq, goal, None, error)."""
    try:
        return seq, goal, unirouter.suggest_plan(goal, folders, working=working, taken=taken, refresh_agy=True), ""
    except Exception as problem:  # noqa: BLE001 - any failure surfaces on the router banner
        return seq, goal, None, str(problem) or type(problem).__name__


def improve_prompt_now(text: str, folders: list[str], team: bool) -> tuple[str, str, str, tuple[str, ...]]:
    """Rewrite a single or multi-line prompt/goal while keeping line breaks: (sent, better, why not, what it asks)."""
    try:
        got = improve.better(text, folders, team=team)
        return text, got.text, "", tuple(got.asks)
    except Exception as problem:  # noqa: BLE001 - no rewrite leaves text intact and says why
        return text, "", str(problem) or type(problem).__name__, ()



def quota_headroom(cli: str, account: str = "") -> tuple[str, str]:
    """What is left of the CLI's quota, from what is kept on this computer only (it never waits), and its colour.
    account: the name of the Claude account it is for; "": the usual one without a name."""

    def tone(left: float) -> str:
        return look.RED if left <= 15 else look.AMBER if left < 40 else look.GREEN

    try:
        if cli == "agy":
            view = agy.quota_view()
            chain = view.get("chain") if isinstance(view, dict) else None
            if not isinstance(chain, list) or not chain:
                return "", ""
            usable = [item for item in chain if item.get("back") is None and item.get("left") is not None]
            if usable:
                left = float(usable[0]["left"])
                return f"{usable[0]['name']} {left:.0f}% left", tone(left)
            return ("▲ chain out", look.AMBER) if all(item.get("back") is not None for item in chain) else ("", "")
        parts: list[str] = []
        worst = 100.0
        for limit in usage.latest(max_age=unirouter.QUOTA_MAX_AGE) or []:
            label = limit.label.removeprefix(f"{account} ") if account else limit.label
            if account and label == limit.label:
                continue  # another account's
            whose, kind = usage.split_label(label)
            if whose == cli and kind in ("session", "week"):
                left = max(0.0, 100.0 - float(limit.percent))
                worst = min(worst, left)
                parts.append(f"{kind} {left:.0f}% left")
        return ("▲ " * (worst <= 15) + " · ".join(parts), tone(worst)) if parts else ("", "")
    except Exception:  # noqa: BLE001 - a broken file of quotas must not keep the window from opening
        return "", ""



NOTE_SECONDS = 6  # a note that names no time of its own
KEPT = Note("What you typed is kept: it is there again the next time you open New session or team.", seconds=6)


def plan_size(plan: unirouter.Plan) -> str:
    """'a lead and 3 members': the router counts the lead apart, the tabs that open count it in."""
    members = f"{plan.count} member{'s' * (plan.count != 1)}"
    return f"a lead and {members}" if plan.lead else f"{members}, as peers"


@dataclass
class Drafts:
    """What stood in the New window as it was closed without starting, for its next opening while the dashboard
    runs: the words by mode, and each mode's other fields where they were changed. Gone once started."""

    words: dict[str, str] = field(default_factory=dict)
    fields: dict[str, dict[str, Any]] = field(default_factory=dict)
    told: bool = False  # KEPT is said once
    as_text: bool = False  # the line-up as text, not as cards: as it was left
    started: tuple[dict[str, str], dict[str, dict[str, Any]]] = field(default_factory=lambda: ({}, {}))  # what start took

    def start(self, words: dict[str, str], fields: dict[str, dict[str, Any]]) -> None:
        """Something starts: words and fields as they were before it took its own."""
        self.started = words, fields

    def give_back(self) -> None:
        """It did not start after all: what was typed for it is there again, but where something newer is."""
        words, fields = self.started
        self.words, self.fields, self.started = {**words, **self.words}, {**fields, **self.fields}, ({}, {})

    def __bool__(self) -> bool:
        return bool(self.words or self.fields)



class Ground(QWidget):
    """What the window's three parts stand on; it asks for them to be laid out when its size changes."""

    def __init__(self, lay_out: Callable[[], None]) -> None:
        super().__init__()
        self.lay_out = lay_out
        self.setMinimumSize(1004, GROUND_LEAST)  # the least window's, less a scroll bar's room

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self.lay_out()


def text_box(accent: str, hint: str = "", *, mono: bool = False) -> QPlainTextEdit:
    out = QPlainTextEdit()
    out.setPlaceholderText(hint)
    out.setFont(look.font(9.6) if mono else look.ui_font(10))
    out.setTabChangesFocus(True)
    out.document().setDocumentMargin(6)
    out.setStyleSheet(f"QPlainTextEdit {{ color:{look.TEXT}; background:{look.GROUND}; border:1px solid {look.LINE};"
                      f" border-radius:{look.RADIUS_SMALL}px; padding:2px 4px; }}"
                      f"QPlainTextEdit:focus {{ border-color:{accent}; }}{scroll_qss()}")
    return out


class AllKeys(House):
    """? : every key of the New window."""

    def __init__(self, parent: QWidget, accent: str) -> None:
        super().__init__(parent, "Every key of this window", bit="idle", wide=640, accent=accent)
        rows = "".join(f'<tr><td style="padding:2px 18px 2px 0; white-space:nowrap;">{look.span(key, f"bold {look.TEXT}")}'
                       f'</td><td style="padding:2px 0;">{look.span(does, look.MUTED)}</td></tr>' for key, does in KEYS)
        table = words("", size=9.6)
        table.setTextFormat(Qt.TextFormat.RichText)
        table.setText(f"<table>{rows}</table>")
        self.add(table)
        self.tell("")
        self.act("Close", "Esc", do=self.reject)
        self.finished.connect(self.deleteLater)


class UnifiedNewDialog(House):
    """Emits session_requested (SessionRequest) in Session mode, or team_made (Team | JoinTeam | TellTeam) in Team
    mode. Window-modal, never waited on."""

    session_requested = Signal(object)  # SessionRequest
    team_made = Signal(object)          # teams.Team | teamforms.JoinTeam | teamforms.TellTeam
    heads_go = Signal(object, str)      # just before a new Team: its heads as they stand (crewcards.Head), their colour
    accounts_wanted = Signal()          # the accounts window, over this one: accounts_changed() once it added a folder
    said = Signal(object)               # a Note for the dashboard to say, as the window closes

    def __init__(self, parent: QWidget, found: list[Project], ticked: set[str], taken: set[str],
                 working: list[tuple[teams.Team, set[str]]], asker: Asker, accent: str,
                 initial_mode: str = SESSION_MODE, initial_folder: str = "",
                 clock: Callable[[], float] = time.monotonic, drafts: Drafts | None = None,
                 tint: str = TINTS[3], worn: Mapping[str, str] | None = None) -> None:
        """tint: the colour the next new team gets in Space; worn: the ones the teams there have."""
        super().__init__(parent, "New session", accent=accent)
        self.setWindowTitle("New session or team")
        self.drafts = drafts if drafts is not None else Drafts()
        self.asker = asker

        self.clock = clock
        self.mode = TEAM_MODE if initial_mode == TEAM_MODE else SESSION_MODE
        self.answered = False
        self.routing = False
        self.route_since: float | None = None
        self.last_plan: unirouter.Plan | None = None
        self.route_error = ""
        self._route_seq = 0
        self._routed_prompt = ""
        self._routed_where: tuple[str, ...] | None = None  # the projects Route was asked about
        self._plan_where: tuple[str, ...] | None = None  # and those its plan is laid out for
        self.ways: tuple[unirouter.Plan, ...] = ()  # Route's plan, and the other way it could be done
        self.gone_to: list[unirouter.Plan] = []  # those of them laid out already: going back to one changes nothing on it
        self.left_toward: dict[int, tuple] = {}  # which way: a message to a team at work, as he left it
        self.before: dict[str, Any] | None = None  # the fields (state) just before the plan...
        self.laid: dict[str, Any] = {}  # ...and as it laid them out
        self.sure: dict[str, Any] | None = None  # as they stood when he was told what an undo takes along
        self.improving: str | None = None
        self.asks: tuple[str, ...] = ()  # what Improve could not know: it stays while he writes his answer
        self.after = ""  # ROUTE or IMPROVE, pressed while the other was at it: goes next
        self._rewriting = False  # Improve's words going into the box: the plan stays good for them
        self.user_named = False
        self._setting_name = False
        self._agy_families: list[dict] = []

        projects = list(found)
        known_keys = {folder_key(p.cwd) for p in projects}
        init_key = ""
        if initial_folder:
            expanded = os.path.expanduser(initial_folder.strip())
            if expanded:
                resolved = str(Path(expanded).resolve()) if Path(expanded).is_dir() else expanded
                raw_key, res_key = folder_key(expanded), folder_key(resolved)
                if raw_key in known_keys:
                    init_key = raw_key
                elif res_key in known_keys:
                    init_key = res_key
                else:
                    projects.insert(0, Project(resolved))
                    known_keys.add(res_key)
                    init_key = res_key

        init_ticked = set(ticked)
        if not init_ticked and init_key:
            init_ticked = {init_key}
        if self.mode == TEAM_MODE and len(init_ticked) > 1:
            first = next((folder_key(p.cwd) for p in projects if folder_key(p.cwd) in init_ticked),
                         next(iter(init_ticked)))
            init_ticked = {first}
        # Session mode: the project it opens on is highlighted, not ticked. A tick is his: it stays and wins, while
        # what the window picked gives way to the row he goes to (active_folders).
        self.start_key = next(iter(init_ticked)) if len(init_ticked) == 1 else ""
        if self.mode == SESSION_MODE and self.start_key:
            init_ticked = set()
        self.session_ticks: set[str] = set()  # Session's ticks while Team shows its one project
        self.team_pick = ""  # Team's project as it was left
        self.listed_for = ""  # the filter's words the list was last made for

        self.session_form = newforms.NewForm(found=projects, ticked=init_ticked)
        self.team_form = teamforms.TeamForm(set(taken), list(working))
        self.improve_note = Improving("", lambda: f"with {summarize.asker_label(improve.MODEL)}", clock)

        room = screen_room(parent)
        self.setMinimumSize(min(LEAST_WIDE, room.width()), min(LEAST_TALL, room.height()))
        self.setMouseTracking(True)

        # --- the title: Session or Team ---
        self.mode_choice = ModeSwitch(((SESSION_MODE, "Session"), (TEAM_MODE, "Team")), self.mode, accent)
        self.mode_choice.changed.connect(self.set_mode)
        self.title.setMinimumWidth(self.title.sizeHint().width())  # "New team" is shorter: the switch stays in its place
        self.layout().itemAt(0).layout().insertWidget(1, self.mode_choice)

        # --- the projects ---
        self.projects = ProjectsCard(accent)
        self.filter, self.folders = self.projects.filter, self.projects.list
        self.filter.setStyleSheet(
            f"QLineEdit {{ color:{look.TEXT}; background:{look.GROUND}; border:1px solid {look.LINE};"
            f" border-radius:{look.RADIUS_SMALL}px; padding:0 9px; }} QLineEdit:focus {{ border-color:{accent}; }}")

        # --- what is wanted ---
        self.prompt = text_box(accent, "Describe what you want done")
        self.improve_btn, self.route_btn = WideAct("Improve", "Ctrl+E"), WideAct("✦ Route", "Ctrl+R")
        self.improve_btn.setToolTip("The same, better said; Ctrl+Z in the box brings yours back")
        self.route_btn.setToolTip("Reads it with your projects and quotas, and picks a session or a team, the CLIs and "
                                  "the models")
        self.goal = GoalCard(self.prompt, self.improve_btn, self.route_btn)

        # --- a session: its card ---
        self.card = SessionCard(accent)
        on = clis.enabled()
        self.cli_choice = Segments(on, self.session_form.cli, accent, {c: clis.label(c) for c in on}, kind=HEADS, high=28)
        self.cli_choice.changed.connect(self.cli_picked)
        self.card.put("cli", "Runs on", self.cli_choice)
        self.accounts: dict[str, accounts.ClaudeProfile] = {}  # to pick from, the usual one first; none with one folder
        self.account = Segments([""], "", accent)
        self.account.changed.connect(self.show_session_pick)
        self.account.door_opened.connect(self.accounts_wanted)
        self.card.put("account", "Account", self.account)
        self.read_accounts()
        specs = {spec.name: spec for spec in newforms.choices()}
        self.rows: dict[str, Segments] = {}
        for name, called in (("model", "Model"), ("agy-model", "Model"), ("codex-model", "Model"), ("effort", "Effort"),
                             ("agy-effort", "Effort"), ("cap", "Context"), ("advisor", "Advisor")):
            spec = specs.get(name)
            row = Segments(spec.values, spec.value, accent, spec.labels, kind=STEPS if name == "effort" else "words"
                           ) if spec is not None and name != "agy-model" else Segments([picks.DEFAULT], picks.DEFAULT, accent)
            row.changed.connect(self._agy_model_changed if name == "agy-model" else self.show_session_pick)
            self.rows[name] = row
            self.card.put(name, called, row)
        self.rows["model"].means = picks.MODEL_WORDS
        self._refresh_agy_choices()

        # --- a team: its stage ---
        self.team_name = QLineEdit()
        self.team_name.setPlaceholderText("name the team")
        self.team_name.setAccessibleName("The team's name")
        self.members = text_box(accent, mono=True)
        self.members.setPlainText(teamforms.first_lineup())
        self.members.setAccessibleName("The line-up as text")
        self.crew = Crew(self.members, accent, tint)
        self.stage = TeamStage(self.team_name, self.members, self.crew, accent, tint)
        self.own_tint, self.worn = tint, dict(worn or {})
        self.picked_tint = ""  # the colour you gave it; else it has the one tabmancer does
        self.stage.colour.asked.connect(self.list_colours)
        self.team_cap = self.stage.cap
        self.team_advisor = picks.NO_ADVISOR
        self.most = teams.DECIDE_MOST  # where the lead picks the members: how many at the most
        self.stage.show_as(self.drafts.as_text)

        # --- what moves ---
        self.moves = Moves(self, self.beat)
        self.finished.connect(self.moves.stop)  # not in hideEvent: that also comes while it is being deleted
        self.crew.moves = self.card.moves = self.mode_choice.moves = self.moves
        self.has_idea = False  # Bit, just after an answer

        # --- the three of them ---
        self.ground = Ground(self.lay_out)
        for part in (self.projects, self.goal, self.card, self.stage):
            part.setParent(self.ground)
        self.scroll = scroll_area(self.ground, min_height=200)  # only a screen smaller than the least needs it
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.scroll.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.add(self.scroll, 1)

        # --- the foot ---
        self.now.setTextFormat(Qt.TextFormat.RichText)
        self.now.setFont(look.ui_font(9.8))  # its first words alone are bold
        self.noted: Note | None = None
        self.cancel_btn = self.act("Cancel", "Esc", do=self.reject)
        self.submit_btn = self.act("Open session", "Ctrl+S", "start", lambda: self.submit(force=True))

        # --- the keys ---
        self.shortcuts: list[QShortcut] = []
        for key, act in (
            ("Ctrl+S", lambda: self.submit(force=True)),
            ("Ctrl+R", self.route),
            ("Ctrl+J", self.go_other_way),
            ("Ctrl+Shift+R", self.undo_route),
            ("Ctrl+E", self.improve_text),
            ("Ctrl+M", self.toggle_mode),
            ("Ctrl+O", self.ctrl_o),
            ("Ctrl+T", self.next_lineup),
            ("Ctrl+L", self.keep_lineup),
            ("Ctrl+P", self.toggle_text),
            ("Ctrl+B", self.toggle_background),
            ("Ctrl+K", self.toggle_quiet_workers),
            ("Ctrl+G", self.show_role),
            ("Ctrl+N", self.new_team_instead),
            ("F1", self.show_keys),
        ):
            made = QShortcut(QKeySequence(key), self)
            made.setAutoRepeat(False)  # a key held down is one press
            made.activated.connect(act)
            self.shortcuts.append(made)

        self.spinner = QTimer(self)
        self.spinner.setInterval(SPIN_MS)
        self.spinner.timeout.connect(self.tick_spinner)

        self.note_until: Callable[[], bool] | None = None
        self.note_timer = QTimer(self)
        self.note_timer.setSingleShot(True)
        self.note_timer.timeout.connect(self.hush)

        self.goal.other.clicked.connect(lambda _key: self.go_other_way())
        self.goal.undo.clicked.connect(lambda _key: self.undo_route())
        self.improve_btn.clicked.connect(self.improve_text)
        self.route_btn.clicked.connect(lambda *_: self.route())
        self.filter.textChanged.connect(self.show_folders)
        self.filter.down.connect(self.folders.setFocus)
        self.folders.tick.connect(lambda: self.toggle_folder(self.current_key()))
        self.folders.tick_at.connect(self.toggle_folder)
        self.folders.typed.connect(self.typed_in_list)
        self.folders.itemDoubleClicked.connect(lambda item: self.toggle_folder(item.data(Qt.ItemDataRole.UserRole)))
        self.folders.currentRowChanged.connect(self.folder_cursor_changed)
        self.prompt.textChanged.connect(self.prompt_changed)
        self.team_name.textChanged.connect(self.team_name_changed)
        self.team_name.editingFinished.connect(self.name_the_crew)
        self.stood: dict[str, str] = {}  # a line-up put in the box, or gone from it: which one was picked with it
        self.put_beside: str | None = None  # the goal as the last one was put: Ctrl+Z there takes that back first
        self.members.textChanged.connect(self.line_up_changed)
        self.prompt.installEventFilter(self)
        self.team_cap.changed.connect(self.show_help)
        self.crew.told.connect(self.show_role)
        self.crew.said.connect(lambda said: self.say(Note(said)))
        self.crew.advisor_changed.connect(self.set_team_advisor)
        self.crew.most_changed.connect(self.set_most)
        self.crew.read.connect(self.order_tabs)
        self.stage.presets.changed.connect(self.pick_preset)
        self.stage.keep.clicked.connect(lambda _key: self.keep_lineup())
        self.stage.text_btn.clicked.connect(lambda _key: self.toggle_text())
        self.stage.instead.clicked.connect(lambda _key: self.new_team_instead())
        self.stage.runs.changed.connect(lambda how: self.set_background(how == "background"))
        self.stage.worktrees.asked.connect(self.toggle_worktrees)
        self.stage.quiet.asked.connect(self.toggle_quiet_workers)
        asker.answered.connect(self.answered_by)

        app = QApplication.instance()
        assert isinstance(app, QApplication)
        focus = app.focusChanged
        focus.connect(self.focus_moved)
        self.finished.connect(lambda: focus.disconnect(self.focus_moved))
        self.finished.connect(self.deleteLater)

        self.show_folders()
        self.highlight(self.start_key)
        self.apply_mode_visibility()
        self.show_cli_rows()
        self.order_tabs()
        self.fresh = {mode: self.fields_of(mode) for mode in (SESSION_MODE, TEAM_MODE)}
        self.words_of = {self.mode}  # the modes whose words the box holds
        self.take_drafts()
        self.refresh_view()

    # --- what moves --------------------------------------------------------------------------------------

    def beat(self, now: float) -> None:
        """The faces breathe and look about."""
        (self.crew if self.mode == TEAM_MODE else self.card).tick(now)

    def idea(self) -> None:
        """Bit has read it: an idea, for a moment."""
        self.has_idea = True

        def over() -> None:
            self.has_idea = False
            self.show_told()

        self.moves.run("idea", 1.3, lambda _u: None, done=over)

    # --- where it all stands -----------------------------------------------------------------------------

    def fit(self) -> None:
        """As large as its window and its screen have room for, and never larger than it is at its best."""
        room, window = screen_room(self), self.parentWidget().window()
        self.resize(min(WIDE, room.width(), max(LEAST_WIDE, window.width() - 40)),
                    min(TALL, room.height(), max(LEAST_TALL, window.height() - 40)))

    def lay_out(self) -> None:
        w, h = self.ground.width(), self.ground.height()
        left = 300 if w > 1100 else 262
        self.projects.setGeometry(0, 0, left, h)
        x = left + 10
        least, best = self.goal.asks(w - x)
        more = max(0, self.goal.strip(w - x) - self.goal.TWO)
        if self.ground.minimumHeight() != GROUND_LEAST + more:
            self.ground.setMinimumHeight(GROUND_LEAST + more)  # the card under it keeps its room
            h = max(h, GROUND_LEAST + more)
        need = self.stage.asks() if self.mode == TEAM_MODE else SESSION_NEEDS
        goal = max(least, min(best, h - 10 - need))
        self.goal.setGeometry(x, 0, w - x, goal)
        self.goal.arrange()
        for part in (self.card, self.stage):
            part.setGeometry(x, goal + 10, w - x, h - goal - 10)
        self.stage.arrange()

    def order_tabs(self) -> None:
        """Tab goes on as the eye does: the projects, what is wanted, then the card or the team."""
        stage = self.stage
        for one, two in ((self.filter, self.folders), (self.folders, self.prompt), (self.prompt, self.cli_choice),
                         (self.rows["advisor"], self.team_name), (self.team_name, stage.colour), (stage.colour, stage.presets),
                         (stage.presets, self.crew.row()[0]), (self.crew.add_card, self.members),
                         (self.members, stage.runs), (stage.runs, stage.worktrees), (stage.worktrees, stage.quiet),
                         (stage.quiet, stage.cap)):
            QWidget.setTabOrder(one, two)

    def edges_at(self, at: QPointF) -> Qt.Edge:
        """The window's edges this near, to size it by: it has no frame of its own."""
        out = Qt.Edge(0)
        for near, edge in ((at.x() < EDGE, Qt.Edge.LeftEdge), (at.x() > self.width() - EDGE, Qt.Edge.RightEdge),
                           (at.y() < EDGE, Qt.Edge.TopEdge), (at.y() > self.height() - EDGE, Qt.Edge.BottomEdge)):
            if near:
                out |= edge
        return out

    def mousePressEvent(self, event: QMouseEvent) -> None:
        edges = self.edges_at(event.position())
        if event.button() == Qt.MouseButton.LeftButton and edges and self.windowHandle() is not None:
            self.windowHandle().startSystemResize(edges)
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        edges, one, both = self.edges_at(event.position()), Qt.CursorShape, Qt.Edge
        slash = edges in (both.LeftEdge | both.BottomEdge, both.RightEdge | both.TopEdge)
        self.setCursor(one.ArrowCursor if not edges else one.SizeHorCursor if edges in (both.LeftEdge, both.RightEdge)
                       else one.SizeVerCursor if edges in (both.TopEdge, both.BottomEdge)
                       else one.SizeBDiagCursor if slash else one.SizeFDiagCursor)
        super().mouseMoveEvent(event)

    # --- What was typed, kept over a closing -------------------------------------------------------------

    def fields_of(self, mode: str) -> dict[str, Any]:
        """A mode's fields as they stand, but for the prompt or goal (the box is one for both)."""
        if mode == SESSION_MODE:
            ticks = self.session_form.ticked if self.mode == SESSION_MODE else self.session_ticks
            return {"cli": self.session_form.cli, "account": self.account.value, "rows": {name: row.value for name, row in self.rows.items()},
                    "ticks": (self.start_key, frozenset(ticks))}
        form = self.team_form
        return {"name": (self.team_name.text(), self.user_named), "members": self.members.toPlainText(),
                "lineup": form.picked(), "most": self.most, "cap": self.team_cap.value,
                "advisor": self.team_advisor, "tint": self.picked_tint,
                "runs": (form.background, form.worktrees, form.quiet_workers)}

    def put_rows(self, values: dict[str, str]) -> None:
        for name, value in values.items():
            if name == "codex-model":
                self.set_codex_model(value)
            elif value in self.rows[name].words_:
                self.rows[name].pick(value)
            if name == "agy-model":
                self._sync_agy_efforts()  # the efforts are the model's

    def take_drafts(self) -> None:
        """The words and fields left the last time put back, over the ones it opened with."""
        self.prompt.setPlainText(self.drafts.words.get(self.mode, ""))
        kept = self.drafts.fields.get(SESSION_MODE)
        if kept is not None:
            if kept["cli"] in clis.enabled():
                self.session_form.cli = kept["cli"]
            self.account.pick(kept["account"])
            self.put_rows(kept["rows"])
            start, ticks = kept["ticks"]
            if start == self.start_key and ticks:  # opened on another project since: that one counts
                known = {folder_key(p.cwd) for p in self.session_form.everything()}
                self.session_ticks = set(ticks) & known
                if self.mode == SESSION_MODE:
                    self.session_form.ticked = set(self.session_ticks)
                    self.show_folders()
            self.show_cli_rows()
        kept = self.drafts.fields.get(TEAM_MODE)
        if kept is not None:
            form = self.team_form
            if kept["lineup"] in form.lineups:
                form.template = form.lineups.index(kept["lineup"])
            form.background, form.worktrees, form.quiet_workers = kept["runs"]
            self.members.setPlainText(kept["members"])
            self.most = kept["most"]
            self.team_cap.pick(kept["cap"])
            self.team_advisor = kept["advisor"]
            self.pick_tint(kept["tint"])
            name, by_hand = kept["name"]
            self.set_team_name(name)
            self.user_named = by_hand

    def keep_drafts(self, started: str = "") -> None:
        """What was typed kept for the next opening; the mode started and its words taken away (Drafts.give_back)."""
        if started:
            self.keep_drafts()
            self.drafts.start(dict(self.drafts.words), dict(self.drafts.fields))
        if self.team_form.toward is not None:  # the team's own line-up, not the message to another
            self.members.setPlainText(self.team_form.leave_toward(self.members.toPlainText()))
        typed = self.prompt.toPlainText()
        for mode in self.words_of:
            if started or not typed.strip():
                self.drafts.words.pop(mode, None)
            else:
                self.drafts.words[mode] = typed
        for mode in (SESSION_MODE, TEAM_MODE):
            now = self.fields_of(mode)
            if mode == started or now == self.fresh[mode]:
                self.drafts.fields.pop(mode, None)
            else:
                self.drafts.fields[mode] = now

    # --- The new team's colour ---------------------------------------------------------------------------

    def list_colours(self) -> None:
        """The colours under their button; the whole stage wears the one looked at."""
        stage, button = self.stage, self.stage.colour
        menu = tintmenu.Colours(self, lambda p, at, tint: small_head(p, at, 9, button.cli(), tint), self.picked_tint,
                                self.own_tint, self.worn)
        menu.tried.connect(lambda tint: stage.dye((self.picked_tint if tint is None else tint) or self.own_tint))
        menu.chosen.connect(self.pick_tint)
        menu.popup(button.mapToGlobal(QPoint(0, button.height() + 3)))

    def pick_tint(self, tint: str) -> None:
        """tint: "" for the one tabmancer gives it."""
        self.picked_tint = tint
        self.stage.dye(tint or self.own_tint)

    def words_through(self, mode: str) -> None:
        """The box's words go along to mode; an empty box takes the ones left there."""
        there, here = self.drafts.words.get(mode, ""), self.prompt.toPlainText()
        if there and not here.strip():
            self.prompt.setPlainText(there)
            self.words_of = {mode}
        elif there in ("", here):
            self.words_of.add(mode)

    def reject(self) -> None:
        """Esc, Cancel or its window's X: nothing starts, and what was typed is kept."""
        if not self.answered:
            self.crew.stop_writing(keep=True)  # typed on a card, and not yet in the line-up
            self.answered = True
            self.keep_drafts()
            if self.drafts and not self.drafts.told:
                self.drafts.told = True
                self.said.emit(KEPT)
        super().reject()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self.moves.start()
        if self.mode == TEAM_MODE:
            self.crew.deal_all()
        if self.mode == TEAM_MODE and self.primary_folder():
            self.prompt.setFocus()
        else:
            self.folders.setFocus()

    # --- Mode switching ----------------------------------------------------------------------------------

    def toggle_mode(self) -> None:
        self.set_mode(TEAM_MODE if self.mode == SESSION_MODE else SESSION_MODE)

    def set_mode(self, mode: str, *, words: bool = True) -> None:
        """words: the box's go along (words_through); else they are left as they are."""
        if mode not in (SESSION_MODE, TEAM_MODE) or mode == self.mode:
            return
        self.mode = mode
        if self.mode_choice.value != mode:
            self.mode_choice.pick(mode)
        if mode == TEAM_MODE:
            self.enforce_single_folder()
        else:
            self.ticks_back()
        if words:
            self.words_through(mode)
        else:
            self.words_of.add(mode)
        self.apply_mode_visibility()
        if mode == TEAM_MODE:
            self.crew.deal_all()
        self.show_folders()
        self.refresh_view()

    def apply_mode_visibility(self) -> None:
        is_team = self.mode == TEAM_MODE
        self.card.setVisible(not is_team)
        self.stage.setVisible(is_team)
        self.title.setText("New team" if is_team else "New session")
        self.goal.title = "Goal" if is_team else "Prompt"
        self.folders.one = is_team
        self.lay_out()


    def _ordered_chosen(self) -> list[str]:
        """Ticked folders in the list's own order (deterministic, most recent first)."""
        seen: set[str] = set()
        out: list[str] = []
        for project in [*self.session_form.everything(), *self.session_form.shown.values()]:
            key = folder_key(project.cwd)
            if key in self.session_form.ticked and key not in seen:
                seen.add(key)
                out.append(project.cwd)
        return out

    def enforce_single_folder(self) -> None:
        """Team mode targets one project: the one it was left with, else the first ticked (or the highlighted one).
        Session's ticks are kept for the way back (ticks_back)."""
        now = set(self.session_form.ticked)
        if not self.team_pick or now != self.session_ticks:
            chosen = self._ordered_chosen()
            self.team_pick = folder_key(chosen[0]) if chosen else self.current_key() or ""
            if len(now) > 1:
                name = Path(chosen[0]).name or chosen[0]
                self.say(Note(f"A team works in one project: {name}. Your {len(now)} ticks come back with Session.",
                              "information", 6))
        self.session_ticks = now
        self.session_form.ticked = {self.team_pick} if self.team_pick else set()

    def ticks_back(self) -> None:
        """Session again: its ticks as they were left. Team's project is highlighted; one ticked alone moves to it."""
        self.team_pick = next(iter(self.session_form.ticked), "")
        if len(self.session_ticks) == 1 and self.team_pick:
            self.session_ticks = {self.team_pick}
        self.session_form.ticked = set(self.session_ticks)
        self.highlight(self.team_pick)

    # --- Folders -----------------------------------------------------------------------------------------

    def current_key(self) -> str | None:
        item = self.folders.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item is not None else None

    def highlight(self, key: str) -> None:
        """The row of key picked, when it is listed."""
        if key in self.session_form.shown:
            self.folders.setCurrentRow(list(self.session_form.shown).index(key))

    def primary_folder(self) -> str:
        chosen = self._ordered_chosen()
        if chosen:
            return chosen[0]
        cur = self.session_form.shown.get(self.current_key() or "")
        return cur.cwd if cur is not None else ""

    def active_folders(self) -> list[str]:
        chosen = self._ordered_chosen()
        if chosen:
            return chosen[:1] if self.mode == TEAM_MODE else chosen
        cur = self.primary_folder()
        return [cur] if cur else []

    def where(self) -> tuple[str, ...]:
        """The projects it is all about now, to tell whether they changed."""
        return tuple(folder_key(cwd) for cwd in self.active_folders())

    def show_folders(self) -> None:
        was = self.current_key() or ""
        typed = self.filter.text()
        if typed.strip() and typed != self.listed_for:
            was = ""  # other words: the best match first
        self.listed_for = typed
        self.session_form.listed(typed)
        none = (f"Nothing matches “{typed.strip()}”. A folder path works too." if typed.strip() else
                "No recent projects. Type a folder path in the box above.")
        self.projects.fill(self.session_form.shown, none)
        if self.session_form.shown:
            self.folders.setCurrentRow(0)
            self.highlight(was)
        everything = len(self.session_form.everything())
        self.projects.count = f"{len(self.session_form.shown)} of {everything}" if typed.strip() else str(everything)
        self.projects.title = "Project" if self.mode == TEAM_MODE else "Projects"
        self.refresh_view()

    def show_projects(self) -> None:
        """What is ticked, what opens, and the folder of the row picked."""
        project = self.session_form.shown.get(self.current_key() or "")
        self.projects.path = home_as_tilde(project.cwd) if project else ""
        self.projects.enter = ("Enter picks it" if self.mode == TEAM_MODE else
                               "Enter starts the ticked · Space ticks more" if self.session_form.ticked else
                               "Enter starts here at once · Space ticks more")
        self.projects.mark(self.session_form.ticked, {folder_key(cwd) for cwd in self.active_folders()})

    def folder_cursor_changed(self, *_row: int) -> None:
        self.refresh_view()

    def typed_in_list(self, text: str) -> None:
        if text == "?":
            self.show_keys()
            return
        self.filter.setFocus()
        self.filter.insert(text)

    def toggle_folder(self, key: str | None) -> None:
        if key is None or key not in self.session_form.shown:
            return
        if self.mode == TEAM_MODE:
            self.session_form.ticked = {key}
            if key not in {folder_key(p.cwd) for p in self.session_form.everything()}:
                self.session_form.extra.insert(0, self.session_form.shown[key])
        elif not self.session_form.toggle(key):
            return
        self.refresh_view()

    # --- Session CLI & pick rows -------------------------------------------------------------------------

    def cli_picked(self, cli: str) -> None:
        if cli in clis.enabled():
            self.session_form.cli = cli
            self.show_cli_rows()
            self.refresh_view()

    def ctrl_o(self) -> None:
        """Ctrl+O: cycle CLI in Session mode; toggle own git worktrees in Team mode."""
        if self.mode == TEAM_MODE:
            self.toggle_worktrees()
            return
        self.session_form.next_cli()
        self.cli_choice.pick(self.session_form.cli)
        self.show_cli_rows()
        self.refresh_view()

    def show_cli_rows(self) -> None:
        cli = self.session_form.cli
        if self.cli_choice.value != cli and cli in self.cli_choice.words_:
            self.cli_choice.pick(cli)
        whose = ("account",) if self.accounts or self.account.door else ()
        self.card.show_rows({"claude": ("cli", *whose, "model", "effort", "cap", "advisor"), "agy": ("cli", "agy-model", "agy-effort"),
                             "codex": ("cli", "codex-model")}.get(cli, ("cli",)))
        if cli == "agy":
            self._sync_agy_efforts()
        if self.session_form.wants_quota():
            self.asker.ask(self, QUOTA, quota_now)
        self.show_session_pick()

    def _refresh_agy_choices(self) -> None:
        """Populate Antigravity model family pills and effort pills from discovered/chain models."""
        self._agy_families = agy.model_families()
        words = [newforms.AGY_CHAIN, *(fam["base"] for fam in self._agy_families)]
        labels = {newforms.AGY_CHAIN: "chain", **{fam["base"]: fam["name"] for fam in self._agy_families}}
        cur = self.rows["agy-model"].value
        keep = cur if cur in words else newforms.AGY_CHAIN
        self.rows["agy-model"].set_options(words, keep, labels)
        self.rows["agy-model"].means = {newforms.AGY_CHAIN: agy.chain_line(),
                                       **{fam["base"]: agy.chain_words(fam["default"]) for fam in self._agy_families}}
        self._sync_agy_efforts()

    def _agy_family(self, base: str) -> dict | None:
        return next((fam for fam in self._agy_families if fam["base"] == base), None)

    def _sync_agy_efforts(self, preferred_effort: str | None = None) -> None:
        """Update the Antigravity Effort pills for the currently picked model family (or active chain model)."""
        chosen = self.rows["agy-model"].value
        cur_eff = self.rows["agy-effort"].value if preferred_effort is None else preferred_effort
        if chosen == newforms.AGY_CHAIN:
            resolved, _ = agy.resolve("")
            chain_eff = agy.effort(resolved) if resolved else ""
            fam = self._agy_family(agy.base_model(resolved)) if resolved else None
            effs = [eff for eff, _ in fam["efforts"]] if fam else []
            auto_label = f"auto ({agy.effort_label(chain_eff)})" if chain_eff else "auto"
            if len(effs) > 1:
                words = [newforms.AGY_CHAIN, *effs]
                labels = {newforms.AGY_CHAIN: auto_label, **{e: agy.effort_label(e) for e in effs}}
            else:
                words = [newforms.AGY_CHAIN]
                labels = {newforms.AGY_CHAIN: auto_label}
            keep = cur_eff if cur_eff in words else newforms.AGY_CHAIN
            self.rows["agy-effort"].set_options(words, keep, labels)
            return
        fam = self._agy_family(chosen)
        if fam and fam["efforts"]:
            words = [eff for eff, _ in fam["efforts"]]
            labels = {e: agy.effort_label(e) for e in words}
            default_eff = agy.effort(fam["default"]) or words[0]
            keep = cur_eff if cur_eff in words else (default_eff if default_eff in words else words[0])
            self.rows["agy-effort"].set_options(words, keep, labels)
            return
        eff = agy.effort(chosen)
        if eff:
            self.rows["agy-effort"].set_options([eff], eff, {eff: agy.effort_label(eff)})
        else:
            self.rows["agy-effort"].set_options([picks.DEFAULT], picks.DEFAULT, {picks.DEFAULT: "default"})

    def _agy_model_changed(self, *_value: str) -> None:
        self._sync_agy_efforts()
        self.show_session_pick()

    def _resolve_agy_selection(self) -> tuple[str, str]:
        """Resolve the current Antigravity Model + Effort selection to (model_id, why)."""
        chosen = self.rows["agy-model"].value
        eff = self.rows["agy-effort"].value
        if chosen == newforms.AGY_CHAIN:
            resolved, why = agy.resolve("")
            if resolved and eff not in (newforms.AGY_CHAIN, picks.DEFAULT, ""):
                variant = agy.with_effort(resolved, eff, strict=True)
                if variant:
                    return variant, why
            return resolved, why
        fam = self._agy_family(chosen)
        if fam:
            target = next((mid for e, mid in fam["efforts"] if e == eff), fam["default"])
            return agy.resolve(target)
        return agy.resolve(chosen)

    def _select_agy_model(self, model_id: str) -> None:
        """Select an Antigravity model (and its effort) in the Model + Effort rows."""
        self._refresh_agy_choices()
        if not model_id or agy.barred(model_id):
            self.rows["agy-model"].pick(newforms.AGY_CHAIN)
            self._sync_agy_efforts(newforms.AGY_CHAIN)
            return
        chain_now = agy.resolve("")[0]
        if model_id == chain_now:
            self.rows["agy-model"].pick(newforms.AGY_CHAIN)
            self._sync_agy_efforts(newforms.AGY_CHAIN)
            return
        base = agy.base_model(model_id)
        eff = agy.effort(model_id)
        if base in self.rows["agy-model"].words_:
            self.rows["agy-model"].pick(base)
            self._sync_agy_efforts(eff or None)
        else:
            words = [*self.rows["agy-model"].words_, model_id]
            labels = {**self.rows["agy-model"].labels, model_id: agy.label(model_id) or agy.name(model_id)}
            self.rows["agy-model"].set_options(words, model_id, labels)
            self._sync_agy_efforts(eff or None)

    def set_codex_model(self, model: str) -> None:
        wanted = model if model and teams.CODEX_MODEL.match(model) else picks.DEFAULT
        choice = self.rows["codex-model"]
        if wanted not in choice.words_:
            choice.set_options([picks.DEFAULT, wanted], wanted, {picks.DEFAULT: "default"})
        else:
            choice.pick(wanted)

    def session_values(self) -> dict[str, str]:
        return {name: self.rows[name].value for name in newforms.ROWS}

    def session_pick(self) -> picks.Pick:
        cli = self.session_form.cli
        if cli == "codex":
            val = self.rows["codex-model"].value
            return picks.Pick("" if val == picks.DEFAULT else val)
        if cli == "agy":
            model, _ = self._resolve_agy_selection()
            return picks.Pick(model)
        return newforms.pick_of(cli, self.session_values())

    def read_accounts(self) -> None:
        """The Claude accounts a session can open in, each a folder. More than one seen and one folder: the one signed
        in now, and the way to where another is added."""
        folders = accounts.claude_folders()
        self.accounts = {str(one.dir): one for one in folders} if len(folders) > 1 else {}
        now = "" if self.accounts else accountwords.without_folder()
        self.account.door = accountwords.OTHER_DOOR if now else ""
        self.card.keys = {"cli": "Ctrl+O"} | ({"account": "Space"} if now else {})
        was = folder_key(self.account.value) if self.account.value else None  # its path may be written otherwise now
        picked = next((key for key in self.accounts if folder_key(key) == was), next(iter(self.accounts), ""))
        self.account.set_options(self.accounts or [""], picked,
                                 {key: accountwords.pick_name(one) for key, one in self.accounts.items()} or {"": now})

    def accounts_changed(self) -> None:
        self.read_accounts()
        self.show_cli_rows()

    def changeEvent(self, event: QEvent) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.ActivationChange and self.isActiveWindow():
            self.accounts_changed()  # signed in to one in a tab meanwhile, the usual one too

    def show_session_pick(self, *_value: str) -> None:
        """A word under each row on what is picked there, and what is left of its CLI's quota."""
        cli, rows = self.session_form.cli, self.rows
        blocked = self._agy_unavailable_reason()
        left, tone = (f"▲ {blocked}", look.AMBER) if blocked else quota_headroom(
            cli, self.accounts[self.account.value].name if cli == "claude" and self.accounts else "")
        self.cli_choice.say_about("", left, tone or look.QUIET)
        if cli == "codex":
            model = rows["codex-model"].value
            rows["codex-model"].say_about("", "Codex's own settings pick it" if model == picks.DEFAULT else f"-m {model}")
        elif cli == "agy":
            chosen = rows["agy-model"].value
            model, why = self._resolve_agy_selection()
            if chosen == newforms.AGY_CHAIN:
                rows["agy-model"].say_about("chain", agy.chain_line())
            else:
                fam = self._agy_family(chosen)
                target = next((mid for e, mid in (fam["efforts"] if fam else []) if e == rows["agy-effort"].value),
                              fam["default"] if fam else chosen)
                rows["agy-model"].say_about(agy.label(target) or agy.name(target), agy.chain_words(target))
            now = agy.label(model) or agy.name(model)
            rows["agy-effort"].say_about(f"Now: {now}" if model else "Now: none", why)
        else:
            values = self.session_values()
            for name, means in (("model", picks.MODEL_WORDS), ("effort", picks.EFFORT_WORDS)):
                rows[name].say_about(rows[name].shown(values[name]), means.get(values[name], "by its full name"))
            cap, advisor = values["cap"], values["advisor"]
            rows["cap"].say_about(CAP_SHORT.get(cap, cap), picks.cap_words(cap))
            model = "" if values["model"] == picks.DEFAULT else values["model"]
            if advisor != picks.NO_ADVISOR and not picks.advisor_ok(model, advisor):
                rows["advisor"].say_about(f"▲ {advisor} cannot advise {model}:",
                                          "only a model as strong or stronger can, so none is given", look.AMBER)
            else:
                rows["advisor"].say_about(ADVISOR_SHORT.get(advisor, advisor), picks.ADVISOR_WORDS[advisor])
        self.show_opens()

    # --- Team fields, clickable presets & runs -----------------------------------------------------------

    def team_fields(self) -> teamforms.Fields:
        return teamforms.Fields(
            self.team_name.text(),
            self.primary_folder(),
            self.prompt.toPlainText(),
            self.members.toPlainText(),
            str(self.most),
            self.team_cap.value,
            self.team_advisor,
        )

    def set_team_advisor(self, advisor: str) -> None:
        self.team_advisor = advisor
        self.refresh_view()

    def set_most(self, most: int) -> None:
        self.most = most
        self.refresh_view()

    def team_name_changed(self) -> None:
        if not self._setting_name:
            self.user_named = bool(self.team_name.text().strip())
        self.refresh_view()

    def set_team_name(self, name: str, auto: bool = True) -> None:
        self._setting_name = True
        try:
            self.team_name.setText(name)
            if not auto:
                self.user_named = bool(name.strip())
        finally:
            self._setting_name = False

    def pick_preset(self, name: str) -> None:
        if self.mode != TEAM_MODE or name not in self.team_form.lineups:
            return
        self.crew.stop_writing(keep=True)
        was, text = self.team_form.picked(), self.members.toPlainText()
        while self.team_form.picked() != name:
            text = self.team_form.next_lineup(text)
        self.put_lineup(text, was)
        self.refresh_view()

    def next_lineup(self) -> None:
        if self.mode != TEAM_MODE:
            return
        self.crew.stop_writing(keep=True)
        was, toward = self.team_form.picked(), self.team_form.toward is not None
        text = self.team_form.next_lineup(self.members.toPlainText())
        if toward:
            self.members.setPlainText(text)  # and no way back to the other team's message
        else:
            self.put_lineup(text, was)
        self.refresh_view()

    def put_lineup(self, text: str, was: str = "") -> None:
        """Another line-up into the box, as one step its Ctrl+Z takes back. was: which one was picked before it."""
        before = self.members.toPlainText()
        if text == before:
            return
        self.stood[before] = was or self.team_form.picked()
        self.stood[text] = self.team_form.picked()
        cursor = QTextCursor(self.members.document())
        cursor.select(QTextCursor.SelectionType.Document)
        cursor.insertText(text)
        self.put_beside = self.prompt.toPlainText()

    def line_up_changed(self) -> None:
        """The box's text is another: after a Ctrl+Z, what was picked with that text is picked again, and a message to
        a team at work is given up with it."""
        form, text = self.team_form, self.members.toPlainText()
        if form.toward is not None and text == form.before_toward:
            form.toward = form.before_toward = None
            self.members.document().clearUndoRedoStacks(QTextDocument.Stacks.RedoStack)  # it would be read as members
        name = self.stood.get(text)
        if name in form.lineups:
            form.template = form.lineups.index(name)
        self.refresh_view()

    def eventFilter(self, watched: Any, event: QEvent) -> bool:
        """Ctrl+Z in the goal, right after a line-up was put in the box: that is what it takes back."""
        if watched is self.prompt and event.type() == QEvent.Type.KeyPress and event.matches(QKeySequence.StandardKey.Undo):
            put, self.put_beside = self.put_beside, None
            if put is not None and self.mode == TEAM_MODE and put == self.prompt.toPlainText():
                self.members.undo()
                return True
        return super().eventFilter(watched, event)

    def set_background(self, wanted: bool) -> None:
        if self.mode != TEAM_MODE or self.team_form.background == wanted:
            return
        self.toggle_background()

    def toggle_background(self) -> None:
        if self.mode != TEAM_MODE:
            return
        note = self.team_form.toggle_background(self.members.toPlainText())
        if note is not None:
            self.say(note)
        self.refresh_view()

    def toggle_worktrees(self) -> None:
        if self.mode != TEAM_MODE:
            return
        self.team_form.toggle_worktrees()
        self.refresh_view()

    def toggle_quiet_workers(self) -> None:
        if self.mode != TEAM_MODE:
            return
        note = self.team_form.toggle_quiet_workers(self.members.toPlainText())
        if note is not None:
            self.say(note)
            return
        self.refresh_view()

    def keep_lineup(self) -> None:
        if self.mode != TEAM_MODE:
            return
        self.crew.stop_writing(keep=True)
        step = self.team_form.keep_step(self.members.toPlainText())
        if step.note is not None:
            self.say(step.note)
        if step.changed:
            self.refresh_view()
        if not step.ask:
            return
        asked = NameDialog(self, teamforms.KEEP_AS, "", teamforms.KEEP_EXAMPLE,
                           (("Enter", "keep"), ("Esc", "cancel")), self.accent)
        asked.named.connect(lambda name: self._finish_keep(name, step))
        asked.open()

    def _finish_keep(self, name: str, step: teamforms.Keep) -> None:
        kept = self.team_form.keep(name, step.members, step.peers)
        if kept.note is not None:
            self.say(kept.note)
        if kept.changed:
            self.refresh_view()

    def toggle_text(self) -> None:
        """Ctrl+P: the line-up as text, a member a line, or as cards. It opens as it was left."""
        if self.mode != TEAM_MODE or self.team_form.toward is not None:
            return
        self.drafts.as_text = not self.drafts.as_text
        self.stage.show_as(self.drafts.as_text)
        (self.members if self.drafts.as_text else self.crew.row()[0]).setFocus()
        self.refresh_view()

    def line_asked(self, name: str = "") -> str:
        """The line-up's line Ctrl+G is about: the member of that name, else the card with the keys, else the cursor's."""
        text = self.members.toPlainText()
        if self.stage.as_text:
            lines, at = text.split("\n"), self.members.textCursor().blockNumber()
            return lines[at] if at < len(lines) else ""
        focused = self.focusWidget()
        if not name:
            card = focused if isinstance(focused, MemberCard) else next(iter(self.crew.cards), None)
            name = card.member.name if card is not None else ""
        part = next((part for part in self.crew.parts if part.member and part.member.name == name), None)
        return text[part.start:part.end] if part is not None else ""

    def show_role(self, name: str = "") -> None:
        if self.mode != TEAM_MODE:
            return
        found = self.team_form.role_of(self.team_fields(), self.line_asked(name))
        if isinstance(found, Note):
            self.say(found)
        elif found is not None:
            RoleDialog(self, *found, self.crew.tint, self.accent).open()

    def show_keys(self) -> None:
        AllKeys(self, self.accent).open()

    def new_team_instead(self) -> None:
        if self.mode == TEAM_MODE and self.team_form.toward is not None:
            self.members.setPlainText(self.team_form.leave_toward(self.members.toPlainText()))
            self.refresh_view()

    # --- everything drawn again --------------------------------------------------------------------------

    def refresh_view(self) -> None:
        folder = self.primary_folder()
        if self.team_form.toward_gone(folder):
            self.members.setPlainText(self.team_form.leave_toward(self.members.toPlainText()))
        self.show_projects()
        self.show_goal(folder)
        if self.mode == SESSION_MODE:
            self.show_opens()
        else:
            self.show_team_view()
        self.lay_out()
        self.show_help()
        self.look_at_note()


    def _agy_unavailable_reason(self) -> str:
        """Non-empty reason why an Antigravity session cannot open right now, else ''."""
        if self.session_form.cli != "agy":
            return ""
        if not agy.installed():
            return f"{agy.NAME} is not installed (agy CLI not on PATH)."
        model, why = self._resolve_agy_selection()
        if not model:
            return why or agy.NO_MODEL
        return ""

    def foot_says(self, does: str, more: str = "", ink: str = look.GREEN) -> None:
        self.tell(look.span(does, f"bold {ink}") + (look.span(f"  {more}", look.MUTED) if more else ""), ink)

    def foot_needs(self, missing: list[str], loud: bool) -> None:
        self.tell(look.span("Still needed: ", f"bold {look.AMBER}" if loud else look.MUTED)
                  + look.span(", ".join(missing), f"bold {look.AMBER}"))

    def show_opens(self) -> None:
        """Session: whom the card makes, and at the foot what opens where."""
        if self.mode != SESSION_MODE:
            return
        cli, chosen = self.session_form.cli, self.active_folders()
        names = [Path(cwd).name or cwd for cwd in chosen]
        prompt = teams.tidy(self.prompt.toPlainText())
        aside = "" if cli == "claude" else ("Effort, context and advisor are Claude Code's; what you picked there waits for it."
                                            if cli == "codex" else "Context and advisor are Claude Code's; what you picked "
                                                                   "there waits for it.")
        self.card.show_what(cli, names, prompt.splitlines()[0] if prompt else "", aside)
        on = ""
        if cli == "claude" and self.account.door:
            self.account.say_about("", accountwords.OTHER_WHY)
        elif cli == "claude" and self.accounts:
            one = self.accounts[self.account.value]
            word, means, beware = accountwords.pick_about(one, chosen)
            self.account.say_about(word, means, look.AMBER if beware else look.QUIET)
            on = "" if accounts.is_usual(one.dir) else f", on {accountwords.pick_name(one)}"
        n, blocked = len(names), self._agy_unavailable_reason()
        self.submit_btn.setText(f"Open {n} session{'s' * (n != 1)}" if n else "Open session")
        self.submit_btn.setEnabled(bool(n))
        if not n:
            self.foot_needs(["a project"], False)
        elif blocked:
            self.foot_says(f"▲ {agy.NAME} is unavailable.", blocked, look.AMBER)
        elif n == 1:
            self.foot_says(f"Opens 1 tab in {names[0]}{on}.", "It starts clean: h on a session carries it on.")
        else:
            more = f" and {n - 4} more" if n > 4 else ""
            self.foot_says(f"Opens {n} tabs{on}, one a project:", ", ".join(names[:4]) + more + ".")

    def show_team_view(self) -> None:
        fields, form, stage = self.team_fields(), self.team_form, self.stage
        view = form.toward_view(fields) if form.toward is not None and not self.routing else None
        adds = form.toward is not None and form.toward.kind == teams.ADD_TO
        stage.toward = view.lineup_title if view is not None else ""
        stage.show_as(self.drafts.as_text if form.toward is None else not adds)
        if stage.ink.on != (view is None or adds):
            stage.ink.on = view is None or adds
            stage.ink.rehighlight()
        self.crew.set_lead_ok(form.toward is None)
        self.name_the_crew()
        self.crew.set_deciding(form.toward is None and form.deciding(fields.members), self.most)
        self.crew.set_advisor(self.team_advisor, form.advisor_help(fields).replace("←/→ ", ""))
        peers = form.peers(fields.members)
        where = form.where(peers)
        stage.runs.off = {"background"} if peers else set()
        stage.runs.set_options(stage.runs.words_, "background" if form.background and not peers else "tabs",
                               stage.runs.labels)
        stage.worktrees.put(where.worktrees)
        stage.quiet.put(where.quiet_workers and not peers, not peers)
        stage.about = self.about_team(fields, peers)
        self.title.setText("New team" if view is None else f"{'Add to' if adds else 'Tell'} {form.toward.team}")
        if view is not None:
            stage.how.tell(view.how[0][0].strip(), look.AMBER, 
                           " ".join(part for part, _ in view.how[1:]).partition(" Ctrl+N: ")[0])
            self.submit_btn.setText("Add them" if adds else "Send it")
            self.submit_btn.setEnabled(not view.missing)
            if view.missing:
                self.foot_needs(view.missing, view.loud)
            elif adds:
                self.foot_says(f"{view.heading[0]}.", "Each opens in its tab, and the team is told.")
            else:
                self.foot_says(f"Sends it to {form.toward.to}.", "Typed into its tab once it waits for you.")
            stage.update()
            return
        names = [*form.lineups, teamforms.OWN]
        current = form.shown_lineup(fields.members)
        stage.presets.off = {teamforms.OWN}
        if stage.presets.words_ != names or stage.presets.value != current:
            stage.presets.set_options(names, current)
        self.submit_btn.setText("Create team")
        shown = form.preview(fields, self.routing)
        self.submit_btn.setEnabled(not shown.asking)  # with something missing a click says it louder
        if shown.asking:
            self.tell(look.span("Asking for a plan…", look.MUTED))
        elif shown.missing:
            self.foot_needs(shown.missing, shown.loud)
        else:
            self.foot_says(shown.head[0][0].rstrip(".") + ".", "".join(part for part, _ in shown.head[1:]).lstrip("., "))
        stage.update()

    def name_the_crew(self) -> None:
        """Whose heads these are, once a name being typed is done: each one's marks come from it (facemarks)."""
        toward = self.team_form.toward
        if toward is not None:
            self.crew.set_team(toward.team, joins=True)
        elif not self.team_name.hasFocus() or self.answered:
            self.crew.set_team(self.team_name.text().strip())

    def about_team(self, fields: teamforms.Fields, peers: bool) -> tuple[str, str]:
        """Beside the team's name: what is wrong with it or what no card shows, else who is in it."""
        form = self.team_form
        name = fields.read()[0]
        wrong = [f"{name} exists already: give it another name"] if form.toward is None and name in form.taken else []
        wrong += [part for part in (self.crew.aside(), *teams.agy_notes(form.drawn(fields))) if part]
        lead = next((m for m in fields.read()[3] if m.lead), None)
        advisor = fields.chosen_advisor()
        if advisor and lead is not None and (lead.cli != "claude" or not picks.advisor_ok(lead.model, advisor)):
            wrong.append(form.advisor_help(fields).replace("←/→ ", "").rstrip("."))
        if wrong:
            return "▲ " + " · ".join(wrong), look.AMBER
        n = len(self.crew.cards)
        if form.toward is not None:
            return "", look.QUIET
        if form.deciding(fields.members):
            return "the lead picks its members", look.QUIET
        return f"{n} member{'s' * (n != 1)}, " + ("nobody leads: you talk to each" if peers else "one leads"), look.QUIET

    # --- under the box: what Bit found -------------------------------------------------------------------

    def show_goal(self, folder: str) -> None:
        names = self.team_form.at_work(folder) if folder else ""
        if names and self.team_form.toward is None:
            self.goal.aside = f"▲ {names} at work here: Route weighs this task against it", look.AMBER
        else:
            self.goal.aside = ("what the team is to do" if self.mode == TEAM_MODE else
                               "leave it empty for a clean session"), look.QUIET
        self.show_told()
        self.goal.update()

    def show_told(self) -> None:
        """What Improve and Route are at, or came to; what Improve asks stands under it."""
        note, plan, things = self.improve_note, self.plan_here(), []
        self.goal.bit.do("read" if self.routing or self.improving is not None else "idea" if self.has_idea else "idle")
        if self.routing and self.route_since is not None:
            things.append(("Bit reads it", look.TEXT, f"and asks {summarize.asker_label(unirouter.MODEL)} who fits: every CLI "
                           f"you use, and what is left of their quotas · {int(self.clock() - self.route_since)}s"
                           + (" · Improve is next" if self.after else ""), look.QUIET))
        elif self.improving is not None and note.since is not None:
            things.append(("Improving it", look.TEXT, f"{note.doing()} · {int(self.clock() - note.since)}s"
                           + (" · Route is next, and reads the new words" if self.after else ""), look.QUIET))
        elif note.outcome is not None and self.prompt.toPlainText() == note.about:
            things.append((*note.outcome, "", look.QUIET))
        things += [("Bit asks:" if not i else "And:", look.TEXT, asked, look.TEXT) for i, asked in enumerate(self.asks)]
        if not self.routing:
            if self.route_error:
                things.append(("▲ No plan came back:", look.AMBER, f"{self.route_error}. Ctrl+R tries again.", look.QUIET))
            elif plan is not None:
                things.append(self.plan_words(plan))
        self.goal.told.tell_all(things)
        shown = plan is not None and not self.routing and not self.route_error
        other = self.other_way() if shown else None
        self.goal.offer(self.other_words(other) if other is not None else "", shown and self.before is not None)

    def plan_here(self) -> unirouter.Plan | None:
        """The plan laid out, unless it was for another project than the one picked now."""
        return self.last_plan if self._plan_where in (None, self.where()) else None

    def other_way(self) -> unirouter.Plan | None:
        """Of the plan and its other way, the one not laid out now."""
        return next((plan for plan in self.ways if plan is not self.last_plan), None) if len(self.ways) > 1 else None

    def other_words(self, plan: unirouter.Plan) -> str:
        what = self.plan_what(plan)
        return f"or a team: {what[0].lower()}{what[1:]}" if plan.kind == unirouter.NEW_TEAM else f"or {what[0].lower()}{what[1:]}"

    def plan_what(self, plan: unirouter.Plan) -> str:
        if plan.kind == unirouter.SINGLE:
            pick = (newforms.pick_parts(plan.pick) if plan.cli == "claude" else
                    [agy.label(plan.pick.model) or agy.name(plan.pick.model)] if plan.cli == "agy" and plan.pick.model else
                    [plan.pick.model or "default"])
            return f"One session: {' · '.join([clis.label(plan.cli), *pick])}"
        if plan.kind == unirouter.NEW_TEAM:
            size = plan_size(plan)
            return f"{size[0].upper()}{size[1:]}"
        return f"For {plan.team}, at work here: " + ("more members" if plan.kind == unirouter.ADD_TO else "it has this")

    def plan_words(self, plan: unirouter.Plan) -> tuple[str, str, str, str]:
        """The router's answer: what, and why."""
        what = f"{self.plan_what(plan)}."
        why = plan.why.strip()
        if why and why[-1] not in ".…!?":  # one cut short ends in its dots
            why += "."
        if plan.guessed:
            return f"▲ A guess, no answer came: {what}", look.AMBER, f"{why} Ctrl+R tries again.".strip(), look.TEXT
        return what, look.GREEN if plan.kind in (unirouter.SINGLE, unirouter.NEW_TEAM) else look.AMBER, why, look.TEXT

    # --- the foot's second line: what the keys do here, or a note ------------------------------------------

    def show_help(self, *_value: str) -> None:
        if self.noted is not None:
            self.quiet_line(self.noted.words, SEVERITY.get(self.noted.severity, look.MUTED))
            return
        focused, crew = self.focusWidget(), self.crew
        if focused is self.prompt:
            said = "Enter is a line more · Tab goes on · ? outside a box: all keys"
        elif focused is self.team_name:
            said = teamforms.HELP["team-name"]
        elif focused is self.members:
            said = self.team_form.help("team-members", self.team_fields())
        elif focused is self.team_cap:
            said = teamforms.cap_help(self.team_cap.value)
        elif focused is crew.later:
            said = "←/→ or a number: how many the lead may take · ? all keys"
        elif focused in crew.row():
            said = ("↑/↓ to a line of the card · ←/→ change it · Enter opens it · Esc back to the cards"
                    if isinstance(focused, MemberCard) and focused.inside else
                    "Arrows go from card to card · Enter goes in · + adds one · Del takes one out · ? all keys")
        elif isinstance(focused, Segments):
            said = "Click or ←/→ picks · Tab goes on · ? all keys"
        elif self.mode == TEAM_MODE:
            said = "Enter picks the team's project · type to find one, or a folder path · ? all keys"
        else:
            said = self.enter_words()
        self.quiet_line(said, look.DIM)

    def quiet_line(self, said: str, ink: str) -> None:
        self.keys.setText(said)
        self.keys.setStyleSheet(f"color:{ink}; background:transparent;")

    def enter_words(self) -> str:
        """What Enter on the list opens: the ticked ones, else the highlighted one."""
        ticked = [Path(cwd).name or cwd for cwd in self._ordered_chosen()]
        if not ticked:
            return "Enter opens the highlighted project at once · Space ticks several · ? all keys"
        if len(ticked) == 1:
            return f"Enter opens the ticked one: {ticked[0]} · Space ticks more, or takes the tick off · ? all keys"
        named = ", ".join(ticked[:3]) + (f" and {len(ticked) - 3} more" if len(ticked) > 3 else "")
        return f"Enter opens the {len(ticked)} ticked: {named} · Space ticks more, or takes a tick off · ? all keys"

    def focus_moved(self, _old: QWidget | None, new: QWidget | None) -> None:
        if new is not None and self.isAncestorOf(new):
            self.show_help()

    def say(self, note: Note, until: Callable[[], bool] | None = None) -> None:
        """A note in the foot's second line, for its seconds. until: whether what it asks for is there now; it goes at
        once then."""
        self.noted = note if note.words else None
        self.note_until = until
        self.note_timer.start(round((note.seconds or NOTE_SECONDS) * 1000))
        self.show_help()

    def hush(self) -> None:
        """The note gone: its seconds are over, or what it asked for is there."""
        self.note_timer.stop()
        self.note_until = self.noted = None
        self.show_help()


    def look_at_note(self) -> None:
        if self.note_until is not None and self.note_until():
            self.hush()

    # --- Ctrl+R (Unified Router) & Ctrl+E (Improve) ------------------------------------------------------

    def prompt_changed(self) -> None:
        if self._rewriting:
            return  # improved() looks at it all once they are in
        current = self.prompt.toPlainText()
        if not current.strip():
            self.asks = ()
        if current != self._routed_prompt:
            if self.routing:
                self._route_seq += 1
                self.routing = False
                self.route_since = None
                self.route_btn.setEnabled(True)
                if self.after == IMPROVE:  # it would take the box from him in the middle of a word
                    self.after = ""
                    self.improve_btn.setEnabled(True)
                    self.say(Note("You changed the text, so Improve did not start: Ctrl+E asks again.", "information", 6))
                if self.improving is None:
                    self.spinner.stop()
            if self.last_plan is not None or self.route_error:
                self.last_plan = None
                self.route_error = ""
        self.refresh_view()

    def next_up(self) -> None:
        """What was pressed while the other was at it."""
        what, self.after = self.after, ""
        if what == ROUTE:
            self.route_btn.setEnabled(True)
            self.route(then=True)
        elif what == IMPROVE:
            self.improve_btn.setEnabled(True)
            self.improve_text()

    def route(self, *, then: bool = False) -> None:
        """Ctrl+R: ask the unified router off the UI thread; while Improve is at it, once that is done."""
        if self.routing:
            return
        if self.improving is not None:
            self.after = ROUTE
            self.route_btn.setEnabled(False)
            self.refresh_view()
            return
        text = self.prompt.toPlainText()
        if not unirouter.worth_routing(text):
            self.say(Note("Ctrl+R needs a prompt or goal (3 words or more) first.", "warning", 5),
                     until=lambda: unirouter.worth_routing(self.prompt.toPlainText()))
            return
        if not then:
            self.asks = ()
        folders = self.active_folders()
        if self.team_form.toward is not None:
            self.members.setPlainText(self.team_form.leave_toward(self.members.toPlainText()))
        primary = folders[0] if folders else ""
        here = self.team_form.teams_here(primary) if primary else []
        self._route_seq += 1
        seq = self._route_seq
        self._routed_prompt, self._routed_where = text, self.where()
        self.routing = True
        self.route_since = self.clock()
        self.route_error = ""
        self.route_btn.setEnabled(False)
        self.spinner.start()
        self.refresh_view()
        self.asker.ask(self, ROUTE, route_plan_now, seq, text, folders, here, set(self.team_form.taken))

    def routed(self, seq: int, sent_text: str, plan: unirouter.Plan | None, error: str) -> None:
        if seq != self._route_seq or self.prompt.toPlainText() != sent_text:
            return  # prompt changed or superseded by a newer route request
        self.routing = False
        self.route_since = None
        self.route_btn.setEnabled(True)
        if self.improving is None:
            self.spinner.stop()
        if plan is None or error:
            self.route_error = error or "no recommendation returned"
            self.say(Note(f"Router failed: {self.route_error}", "warning", 8))
        elif self.where() != self._routed_where:  # it weighed the other project, its quotas and its teams at work
            self.last_plan = None
            self.say(Note("You picked another project meanwhile, so the plan for the first was not used: Ctrl+R asks again.",
                          "warning", 8))
        else:
            other = getattr(plan, "other", None)
            self.ways = (plan,) if other is None else (plan, other)
            self.gone_to, self.left_toward = [], {}
            self.crew.stop_writing(keep=True)  # what is being typed on a card is his, from before the plan
            self.before, self.laid = self.state(), {}
            self.lay_out_way(plan)
        self.refresh_view()
        self.next_up()

    def apply_plan(self, plan: unirouter.Plan) -> None:
        """Apply the unified router's Plan to the dialog (switching Session ↔ Team if recommended)."""
        self.idea()
        self.last_plan = plan
        self.route_error = ""
        if plan.kind == unirouter.SINGLE:
            if self.team_form.toward is not None:
                self.members.setPlainText(self.team_form.leave_toward(self.members.toPlainText()))
            self.set_mode(SESSION_MODE)
            switched = plan.cli in clis.enabled()
            if switched:
                self.session_form.cli = plan.cli
                self.cli_choice.pick(plan.cli)
            self.show_cli_rows()
            if switched:
                if plan.cli == "claude":
                    self.rows["model"].pick(plan.pick.model if plan.pick.model in picks.MODELS else picks.DEFAULT)
                    self.rows["effort"].pick(plan.pick.effort if plan.pick.effort in picks.EFFORTS else picks.DEFAULT)
                    self.rows["cap"].pick(plan.pick.cap or picks.default_cap())
                    self.rows["advisor"].pick(plan.pick.advisor or picks.NO_ADVISOR)
                elif plan.cli == "agy":
                    self._select_agy_model(plan.pick.model)
                elif plan.cli == "codex":
                    self.set_codex_model(plan.pick.model)
            self.show_session_pick()
            if plan.guessed:
                self.say(Note(f"Fallback suggests a single {clis.label(plan.cli)} session (Ctrl+R retries).", "warning", 8))
            self.refresh_view()
            return

        self.set_mode(TEAM_MODE)
        if plan.kind == unirouter.NEW_TEAM:
            if self.team_form.toward is not None:
                restored = self.team_form.leave_toward(self.members.toPlainText())
                if not plan.lines:
                    self.members.setPlainText(restored)
            if plan.team_name and not self.user_named:
                self.set_team_name(plan.team_name, auto=True)
            if plan.lines:
                self.put_lineup(plan.lines)
            if plan.guessed:
                self.say(Note(f"Fallback suggests a team ({plan_size(plan)}) — Ctrl+R retries or edit freely.",
                              "warning", 8))
            self.refresh_view()
            return

        suggestion = teams.Suggestion(
            lines=plan.lines, count=plan.count, lead=False, why=plan.why,
            kind=teams.ADD_TO if plan.kind == unirouter.ADD_TO else teams.HAS_IT,
            team=plan.team, to=plan.to, message=plan.message,
        )
        done = self.team_form.suggested(suggestion, "", self.team_fields())
        if done.box is not None:
            self.put_lineup(done.box)
        if self.team_form.toward is None:  # else the team's own card says it
            self.say(done.note)
        self.refresh_view()

    # --- the other way it could be done, and back to before Route ----------------------------------------

    def state(self) -> dict[str, Any]:
        """All a plan may change, field by field. Never the prompt or goal: its box has its own Ctrl+Z."""
        form = self.team_form
        return {"mode": self.mode, "cli": self.session_form.cli, **{name: row.value for name, row in self.rows.items()},
                "name": (self.team_name.text(), self.user_named), "members": self.members.toPlainText(),
                "lineup": form.picked(), "most": self.most, "toward": form.toward}

    def lay_out_way(self, plan: unirouter.Plan) -> None:
        """A plan into the fields, and what it changed there noted (laid): anything else is his."""
        was = self.state()
        self._plan_where = None  # it may go over to one project itself
        self.apply_plan(plan)
        self._plan_where = self.where()
        self.gone_to.append(plan)
        now = self.state()
        self.laid = {name: value if value != was[name] else self.laid.get(name, value) for name, value in now.items()}
        self.sure = None

    def go_other_way(self) -> None:
        """Ctrl+J: the other way Route found, without asking. Each way stands as he left it when he comes back to it."""
        other, form = self.other_way(), self.team_form
        if other is None or self.routing or self.plan_here() is None:
            return
        self.crew.stop_writing(keep=True)
        left = self.ways.index(self.last_plan)
        if form.toward is not None:
            self.left_toward[left] = form.toward, form.before_toward, self.members.toPlainText()
        single = [plan.kind == unirouter.SINGLE for plan in (self.last_plan, other)]
        kept = self.left_toward.pop(self.ways.index(other), None)
        if kept is None and not (any(plan is other for plan in self.gone_to) and single[0] != single[1]):
            self.lay_out_way(other)
            self.refresh_view()
            return
        if form.toward is not None:
            self.members.setPlainText(form.leave_toward(self.members.toPlainText()))
        self._plan_where, self.last_plan = None, other
        self.set_mode(SESSION_MODE if single[1] else TEAM_MODE, words=False)
        if kept is not None:
            form.toward, form.before_toward = kept[:2]
            self.members.setPlainText(kept[2])
        self._plan_where = self.where()
        self.refresh_view()

    def undo_route(self) -> None:
        """Ctrl+Shift+R: all that Route laid out as it was just before. What he changed since where the plan had laid
        nothing stays; what he changed on the plan itself goes along only at a second press, once it was said."""
        if self.before is None:
            self.say(Note("There is no plan of Route's to take back.", "information", 4))
            return
        self.crew.stop_writing(keep=True)
        before, now = self.before, self.state()
        his = [name for name in CHANGED if before[name] != self.laid[name] and now[name] not in (before[name], self.laid[name])]
        if his and self.sure != now:
            self.sure = now
            named = list(dict.fromkeys(CHANGED[name] for name in his))
            self.say(Note(f"You changed {', '.join(named[:-1])}{' and ' if named[:-1] else ''}{named[-1]} after the plan: "
                          "Ctrl+Shift+R again takes that back too.", "warning", 8))
            return
        back = {name for name in before if before[name] != self.laid[name]}
        form = self.team_form
        if form.toward is not None and "toward" in back:
            self.members.setPlainText(form.leave_toward(self.members.toPlainText()))
        self.last_plan, self.ways, self.gone_to, self.left_toward = None, (), [], {}
        self.before = self.sure = self._plan_where = None
        self.set_mode(before["mode"] if "mode" in back else self.mode, words=False)
        if "cli" in back and before["cli"] in clis.enabled():
            self.session_form.cli = before["cli"]
            self.cli_choice.pick(before["cli"])
        self.put_rows({name: before[name] for name in self.rows if name in back})
        self.show_cli_rows()
        self.show_session_pick()
        if "members" in back:
            self.put_lineup(before["members"])  # a step of its box's own: Ctrl+Z there brings the plan's members back
            self.put_beside = None
        if "lineup" in back and before["lineup"] in form.lineups:
            form.template = form.lineups.index(before["lineup"])
        if "name" in back:
            self.set_team_name(before["name"][0])
            self.user_named = before["name"][1]
        self.refresh_view()
        self.say(Note("All as it was before Route, and your words as they are now.", "done", 5))

    def improve_text(self) -> None:
        """Ctrl+E: the words better said; while Route is at it, once that is done."""
        if self.improving is not None:
            return
        if self.routing:
            self.after = IMPROVE
            self.improve_btn.setEnabled(False)
            self.refresh_view()
            return
        text = self.prompt.toPlainText()
        if not improve.worth_improving(text):
            self.say(Note("Ctrl+E needs a prompt or goal (3 words or more) to improve.", "warning", 5),
                     until=lambda: improve.worth_improving(self.prompt.toPlainText()))
            return
        self.improving, self.asks, self.route_error = text, (), ""
        self.improve_note.since, self.improve_note.outcome = self.clock(), None
        self.prompt.setReadOnly(True)
        self.improve_btn.setEnabled(False)
        self.spinner.start()
        self.refresh_view()
        self.asker.ask(self, IMPROVE, improve_prompt_now, text, self.active_folders(), self.mode == TEAM_MODE)

    def improved(self, sent: str, better: str, why: str, asks: tuple[str, ...] = ()) -> None:
        self.improving = None
        if not self.routing:
            self.spinner.stop()
        self.improve_note.since = None
        self.prompt.setReadOnly(False)
        self.improve_btn.setEnabled(True)
        planned = self.last_plan is not None and self.prompt.toPlainText() == self._routed_prompt
        self._rewriting = True
        try:
            put, words, colour, note, severity = put_improved(self.prompt, sent, better, why)
        finally:
            self._rewriting = False
        now = self.prompt.toPlainText()
        if put and planned:
            self._routed_prompt = now  # the same task, better said: its plan stands
        if put or now == sent:
            self.asks = asks
        self.improve_note.outcome, self.improve_note.about = (words, colour), now
        if asks and not put and not why and now == sent:  # not "clear as it was": it asks
            self.improve_note.outcome, note = None, ""
        self.prompt_changed()
        if put:
            self.say(Note("Prompt improved: Ctrl+Z in the box puts yours back.", "done", 6))
        elif note:
            self.say(Note(note, severity or "information", 8))
        self.next_up()

    def tick_spinner(self) -> None:
        self.show_told()

    def answered_by(self, owner: object, what: str, answer: Any) -> None:
        if owner is not self:
            return
        if what == ROUTE:
            self.routed(*answer)
        elif what == IMPROVE:
            self.improved(*answer)
        elif what == QUOTA and answer:
            self._refresh_agy_choices()
            self.show_session_pick()

    # --- Enter & Ctrl+S submission -----------------------------------------------------------------------

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            focused = self.focusWidget()
            if focused in (self.prompt, self.members):
                super().keyPressEvent(event)
                return
            if event.isAutoRepeat():
                return  # held down: one press
            if focused is self.filter:
                self._enter_filter()
                return
            if self.mode == SESSION_MODE:
                self.submit(force=False)
                return
            if focused is self.folders:
                self.toggle_folder(self.current_key())
                self.prompt.setFocus()
                return
            self.focusNextChild()
            return
        if event.text() == "?":
            self.show_keys()
            return
        super().keyPressEvent(event)

    def _enter_filter(self) -> None:
        typed = self.filter.text()
        step = self.session_form.enter(typed, self.current_key(), self.current_key() is not None)
        if step.kind == newforms.TICK and step.key is not None:
            if step.key not in self.session_form.shown:
                self.show_folders()
            self.toggle_folder(step.key)
            self.filter.clear()
            self.folders.setFocus()
            return
        if self.mode == SESSION_MODE:
            self.submit(force=False)
        elif self.current_key() is not None:
            self.toggle_folder(self.current_key())
            self.folders.setFocus()

    def submit(self, force: bool = False) -> None:
        if self.answered:
            return
        self.crew.stop_writing(keep=True)  # Ctrl+S with the keys in a card: what is typed there is meant too
        if self.mode == SESSION_MODE:
            if self.focusWidget() is self.prompt and not force:
                return
            blocked = self._agy_unavailable_reason()
            if blocked:
                self.say(Note(f"Cannot open {agy.NAME}: {blocked}", "error", 8),
                         until=lambda: not self._agy_unavailable_reason())
                return
            folders = self.active_folders()
            if not folders:
                self.say(Note(newforms.TICK_FIRST, "warning", 5), until=lambda: bool(self.active_folders()))
                return
            self.answered = True
            self.keep_drafts(started=self.mode)
            req = SessionRequest(
                folders=folders,
                cli=self.session_form.cli,
                prompt=self.prompt.toPlainText(),
                pick=self.session_pick(),
                account=self.account.value,
            )
            self.accept()
            self.session_requested.emit(req)
            return

        made: teams.Team | JoinTeam | TellTeam | None = self.team_form.create(self.team_fields())
        if made is None:
            self.refresh_view()
            return
        self.answered = True
        self.name_the_crew()
        self.keep_drafts(started=self.mode)
        self.moves.settle()
        heads = self.crew.heads() if self.crew.isVisible() else []
        self.accept()
        if isinstance(made, teams.Team):
            self.heads_go.emit(heads, self.crew.tint)
        self.team_made.emit(made)