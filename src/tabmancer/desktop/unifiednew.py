"""Unified New session / New team desktop dialog (Qt).

Replaces separate `n` and `T` dialogs in the desktop window:
- `n` opens in Session mode; `T` (twice) and the Teams panel's New team button open the same dialog in Team mode.
- The Prompt / Goal box is a single multi-line text field (`Enter` always inserts a newline).
- Session mode supports ticking multiple projects and quick blank-prompt launches (`Enter` in the project list);
  Team mode focuses a single project and preserves all team features (presets, saved line-ups, lead decides,
  tabs vs background, own git worktrees, context cap, advisor, role preview, active-team join/tell).
- `Ctrl+R` (or the Route button) runs `unirouter.suggest_plan` off the UI thread across enabled CLIs (Claude Code,
  Antigravity, Codex) using live quotas, project files, README, and active teams, recommending either a single
  session, a new (possibly mixed-CLI) team with an auto-suggested name, or joining/telling an active team.
"""

from __future__ import annotations

import os
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from html import escape
from pathlib import Path
from typing import Any

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QIntValidator, QKeyEvent, QKeySequence, QResizeEvent, QShortcut, QShowEvent
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidgetItem,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .. import agy, clis, improve, newforms, picks, summarize, teamforms, teams, unirouter, usage
from ..actions import Note
from ..launch import Launch, Mode
from ..newforms import ADVISOR_SHORT, CAP_SHORT, Project, home_as_tilde
from ..sessions import folder_key
from ..teamforms import JoinTeam, TellTeam
from . import look
from .formparts import Card, Choice, keys_html, screen_room, scroll_area
from .handover import label
from .naming import NameDialog
from .newsession import (
    IMPROVE,
    QUOTA,
    ROUTE,
    SEVERITY,
    SPIN,
    SPIN_MS,
    Asker,
    FilterLine,
    FolderList,
    Improving,
    put_improved,
    quota_now,
)

PROJECT_NAME_WIDTH = 20
PROJECT_HEADING = "  " + "PROJECT".ljust(PROJECT_NAME_WIDTH) + "SESSIONS".rjust(8) + "LAST".rjust(9) + "  CLI"


def project_row(project: Project, ticked: bool) -> str:
    """Compact folder row sized for the unified dialog's left column so CLI names fit without clipping."""
    count = f"{project.sessions}" if project.sessions else "none"
    last = newforms.ago(project.last) if project.last else ""
    used = ", ".join(clis.short(cli) for cli in sorted(project.used - {"claude"}))
    return (f"{'✓' if ticked else '·'} {newforms.fit(project.name, PROJECT_NAME_WIDTH).ljust(PROJECT_NAME_WIDTH)}"
            f"{count.rjust(8)}{last.rjust(9)}" + (f"  {used}" if used else ""))
from .newteam import RoleDialog, row, still_needed, toned

SESSION_MODE, TEAM_MODE = "session", "team"
MODE_LABELS = {SESSION_MODE: "Session", TEAM_MODE: "Team"}

SESSION_KEYS = [
    ("Ctrl+S", "open"),
    ("Space", "tick"),
    ("Ctrl+R", "route"),
    ("Ctrl+E", "improve"),
    ("Ctrl+M", "mode"),
    ("Ctrl+O", "CLI"),
    ("Esc", "cancel"),
]
TEAM_KEYS = [
    ("Ctrl+S", "create"),
    ("Ctrl+R", "route"),
    ("Ctrl+E", "improve"),
    ("Ctrl+M", "mode"),
    ("Ctrl+T", "line-up"),
    ("Ctrl+L", "keep"),
    ("Ctrl+B", "tabs/bg"),
    ("Ctrl+O", "worktrees"),
    ("Ctrl+K", "quiet"),
    ("Ctrl+G", "role"),
    ("Esc", "cancel"),
]


@dataclass(frozen=True)
class SessionRequest:
    """Single-mode launch request from the unified dialog (one prompt kept whole per folder)."""

    folders: list[str]
    cli: str
    prompt: str = ""
    pick: picks.Pick = field(default_factory=picks.Pick)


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
    return out


# --- background workers ----------------------------------------------------------------------------------

def route_plan_now(seq: int, goal: str, folders: list[str], working: list[tuple[teams.Team, set[str]]],
                   taken: set[str]) -> tuple[int, str, unirouter.Plan | None, str]:
    """Run the unified router off the UI thread: (seq, goal, Plan, '') or (seq, goal, None, error)."""
    try:
        return seq, goal, unirouter.suggest_plan(goal, folders, working=working, taken=taken, refresh_agy=True), ""
    except Exception as problem:  # noqa: BLE001 - any failure surfaces on the router banner
        return seq, goal, None, str(problem) or type(problem).__name__


def improve_prompt_now(text: str, folder: str) -> tuple[str, str, str]:
    """Rewrite a single or multi-line prompt/goal while keeping line breaks."""
    try:
        return text, improve.improve_goal(text, folder), ""
    except Exception as problem:  # noqa: BLE001 - no rewrite leaves text intact and says why
        return text, "", str(problem) or type(problem).__name__


# --- drawing helpers -------------------------------------------------------------------------------------

CLI_PILL = {
    "claude": (look.ORANGE, "#2a1b14"),
    "agy": (look.CYAN, "#10242a"),
    "codex": (look.GREEN, "#112419"),
}


def _cli_badge(cli: str, detail: str) -> str:
    fg, bg = CLI_PILL.get(cli, (look.TEXT, look.RAISED))
    label_txt = f"{clis.short(cli)} · {detail}" if detail else clis.short(cli)
    return (f'<span style="background:{bg}; color:{fg}; font-family:\'{look.mono_family()}\';'
            f' font-weight:600;">&nbsp;{escape(label_txt)}&nbsp;</span>')


def _headroom_tone(left_pct: float) -> tuple[str, str]:
    """(foreground, tinted background) for remaining quota percentage."""
    if left_pct <= 15:
        return look.RED, "#2a1215"
    if left_pct < 40:
        return look.AMBER, "#241b10"
    return look.GREEN, "#102218"


def _headroom_pill(text: str, fg: str, bg: str) -> str:
    return (f'<span style="background:{bg}; color:{fg}; font-family:\'{look.mono_family()}\';'
            f' font-weight:600;">&nbsp;{escape(text)}&nbsp;</span>')


def quota_headroom_html(cli: str) -> str:
    """Compact live quota headroom pill from cached local data only (zero blocking I/O)."""
    if cli == "agy":
        try:
            view = agy.quota_view()
        except Exception:  # noqa: BLE001 - never let malformed cache break dialog rendering
            return ""
        chain = view.get("chain") if isinstance(view, dict) else None
        if not isinstance(chain, list) or not chain:
            return ""
        usable = [item for item in chain if item.get("back") is None and item.get("left") is not None]
        if usable:
            best = usable[0]
            left = float(best["left"])
            fg, bg = _headroom_tone(left)
            return _headroom_pill(f"● {best['name']} {left:.0f}% left", fg, bg)
        if all(item.get("back") is not None for item in chain):
            return _headroom_pill("▲ chain out", look.AMBER, "#241b10")
        return ""
    if cli in ("claude", "codex"):
        try:
            cached = usage.latest(max_age=unirouter.QUOTA_MAX_AGE) or []
        except Exception:  # noqa: BLE001 - never let malformed cache break dialog rendering
            return ""
        lims = [lim for lim in cached if usage.split_label(lim.label)[0] == cli]
        if not lims:
            return ""
        parts: list[str] = []
        worst_left = 100.0
        for lim in lims:
            _, kind = usage.split_label(lim.label)
            if kind not in ("session", "week"):
                continue
            left = max(0.0, 100.0 - float(lim.percent))
            worst_left = min(worst_left, left)
            parts.append(f"{kind} {left:.0f}% left")
        if not parts:
            return ""
        fg, bg = _headroom_tone(worst_left)
        dot = "▲" if worst_left <= 15 else "●"
        return _headroom_pill(f"{dot} {' · '.join(parts)}", fg, bg)
    return ""


class _HairlineCard(Card):
    """Look 2 Card with a crisp 1px hairline border (radius <= look.RADIUS)."""

    def __init__(self, title: str, about: str = "") -> None:
        super().__init__(title, about)
        self.setStyleSheet(
            f"QFrame#card {{ background:{look.CARD}; border:1px solid {look.LINE};"
            f" border-radius:{look.RADIUS}px; }}"
        )


class _PillChoice(Choice):
    """Choice pills with crisp 1px borders and hover/selected feedback cohesive with Look 2."""

    def draw(self) -> None:
        for index, word in enumerate(self.words):
            pill = self.group.button(index)
            pill.setText(self.shown(word))
            if word == self.value:
                edge = self.accent if self.hasFocus() else look.MUTED
                pill.setStyleSheet(
                    f"QPushButton {{ color:{look.TEXT}; background:{look.LIFTED}; border:1px solid {edge};"
                    f" border-radius:{look.RADIUS_SMALL}px; padding:3px 10px; font-weight:600; }}"
                    f"QPushButton:hover {{ border-color:{self.accent}; }}"
                )
            else:
                pill.setStyleSheet(
                    f"QPushButton {{ color:{look.MUTED}; background:{look.RAISED}; border:1px solid {look.LINE};"
                    f" border-radius:{look.RADIUS_SMALL}px; padding:3px 10px; }}"
                    f"QPushButton:hover {{ color:{look.TEXT}; background:{look.HOVER}; border-color:{look.MUTED}; }}"
                )


def member_words(member: teams.Member, mixed: bool = False) -> str:
    """Format a team member's resolved CLI + model (including effort) for the preview card."""
    if member.cli == "agy":
        model, why = agy.resolve(member.model)
        shown = agy.label(model) or agy.name(model)
        return f"{agy.NAME} · {shown}" if model else f"{agy.NAME} · no model now: {why}"
    if member.cli == "codex":
        model = member.model if teams.CODEX_MODEL.match(member.model or "") else "default"
        return f"{clis.short('codex')} · {model}"
    words = member.pick.words() or "default"
    return f"{clis.short('claude')} · {words}" if mixed else words


def draw_team(team: teams.Team) -> str:
    """Render the team preview with crisp CLI + model badges (Claude / Antigravity / Codex)."""
    mixed = len({m.cli for m in team.members}) > 1
    rows_html = []
    for member in sorted(team.members, key=lambda m: not m.lead):
        mark = "◆" if member.lead else "●"
        colour = look.AMBER if member.lead else look.CYAN
        if member.cli == "agy":
            model, why = agy.resolve(member.model)
            detail = (agy.label(model) or agy.name(model)) if model else f"no model now: {why}"
            badge = _cli_badge("agy", detail)
        elif member.cli == "codex":
            model = member.model if teams.CODEX_MODEL.match(member.model or "") else "default"
            badge = _cli_badge("codex", model)
        else:
            words = member.pick.words() or "default"
            badge = _cli_badge("claude", words) if mixed else look.span(words, look.MUTED, mono=True)
        focus = (look.span(f"  {member.focus}", look.MUTED)
                 if member.focus and not member.lead else "")
        rows_html.append(
            '<div style="margin-bottom:4px;">'
            + look.span(f"{mark} ", colour)
            + look.span(team.session_name(member), f"bold {look.TEXT}", mono=True)
            + look.span("  ") + badge + focus + "</div>"
        )
    for note in teams.agy_notes(team):
        rows_html.append(f'<div style="margin-top:4px;">{look.span(note, look.AMBER)}</div>')
    return "".join(rows_html)


def _row(name: str, widget: QWidget, aside: str = "") -> QWidget:
    """A labelled form row with transparent backing so it sits flush on Card."""
    holder = row(name, widget, aside)
    holder.setStyleSheet("background:transparent;")
    return holder


def _button(text: str, accent: str, kind: str = "subtle") -> QPushButton:
    btn = QPushButton(text)
    btn.setFont(look.ui_font(9.5, bold=(kind in ("primary", "accent"))))
    btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    btn.setCursor(Qt.CursorShape.PointingHandCursor)
    if kind == "primary":
        btn.setStyleSheet(
            f"QPushButton {{ color:{look.GROUND}; background:{accent}; border:1px solid {accent};"
            f" border-radius:{look.RADIUS_SMALL}px; padding:5px 14px; font-weight:600; }}"
            f"QPushButton:hover {{ background:{look.TEXT}; border-color:{look.TEXT}; }}"
            f"QPushButton:disabled {{ color:{look.MUTED}; background:{look.RAISED}; border-color:{look.LINE}; }}"
        )
    elif kind == "accent":
        btn.setStyleSheet(
            f"QPushButton {{ color:{look.TEXT}; background:{look.RAISED}; border:1px solid {accent};"
            f" border-radius:{look.RADIUS_SMALL}px; padding:4px 12px; }}"
            f"QPushButton:hover {{ background:{look.LIFTED}; border-color:{look.TEXT}; }}"
            f"QPushButton:disabled {{ color:{look.MUTED}; border-color:{look.LINE}; }}"
        )
    else:
        btn.setStyleSheet(
            f"QPushButton {{ color:{look.TEXT}; background:{look.RAISED}; border:1px solid {look.LINE};"
            f" border-radius:{look.RADIUS_SMALL}px; padding:4px 11px; }}"
            f"QPushButton:hover {{ background:{look.LIFTED}; border-color:{look.MUTED}; }}"
            f"QPushButton:disabled {{ color:{look.MUTED}; }}"
        )
    return btn


class ModeSwitch(QFrame):
    """Sleek segmented Session / Team switcher in the dialog header."""

    changed = Signal(str)

    def __init__(self, value: str, accent: str) -> None:
        super().__init__()
        self.value = value
        self.accent = accent
        self.setObjectName("modeSwitch")
        self.setStyleSheet(f"QFrame#modeSwitch {{ background:{look.CARD}; border:1px solid {look.LINE};"
                           f" border-radius:{look.RADIUS}px; }}")
        box = QHBoxLayout(self)
        box.setContentsMargins(3, 3, 3, 3)
        box.setSpacing(3)
        self.group = QButtonGroup(self)
        self.buttons: dict[str, QPushButton] = {}
        for index, (key, title) in enumerate(((SESSION_MODE, "Session"), (TEAM_MODE, "Team"))):
            btn = QPushButton(title)
            btn.setFont(look.ui_font(9.5, bold=True))
            btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            self.group.addButton(btn, index)
            self.buttons[key] = btn
            box.addWidget(btn)
        self.group.idClicked.connect(lambda i: self.pick(SESSION_MODE if i == 0 else TEAM_MODE))
        self._draw()

    def pick(self, value: str) -> None:
        if value in self.buttons and value != self.value:
            self.value = value
            self._draw()
            self.changed.emit(value)

    def _draw(self) -> None:
        for key, btn in self.buttons.items():
            if key == self.value:
                btn.setStyleSheet(
                    f"QPushButton {{ color:{look.TEXT}; background:{look.LIFTED};"
                    f" border:1px solid {self.accent};"
                    f" border-radius:{look.RADIUS_SMALL}px; padding:4px 14px; font-weight:600; }}"
                )
            else:
                btn.setStyleSheet(
                    f"QPushButton {{ color:{look.MUTED}; background:transparent; border:1px solid transparent;"
                    f" border-radius:{look.RADIUS_SMALL}px; padding:4px 14px; }}"
                    f"QPushButton:hover {{ color:{look.TEXT}; background:{look.HOVER}; }}"
                )


class WrapLabel(QLabel):
    """Word-wrapping RichText QLabel whose minimumSizeHint tracks its real width instead of inflating
    height to single-word width (which otherwise forces parent QVBoxLayouts into panic-shrink overlaps)."""

    def __init__(self, html: str = "", size: float = 9.5) -> None:
        super().__init__(html)
        self.setTextFormat(Qt.TextFormat.RichText)
        self.setFont(look.ui_font(size))
        self.setWordWrap(True)
        self.setStyleSheet("background:transparent;")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self._last_width = 0

    def _effective_width(self) -> int:
        return self.width() if self.width() > 60 else 480

    def sizeHint(self) -> QSize:
        w = self._effective_width()
        h = self.heightForWidth(w)
        return QSize(w, max(h, self.fontMetrics().height() + 2))

    def minimumSizeHint(self) -> QSize:
        if self.width() > 60:
            h = self.heightForWidth(self.width())
            return QSize(0, max(h, self.fontMetrics().height() + 2))
        return QSize(0, self.fontMetrics().height() + 2)

    def setText(self, text: str) -> None:
        super().setText(text)
        self.updateGeometry()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        if event.size().width() != self._last_width:
            self._last_width = event.size().width()
            self.updateGeometry()


class Callout(QFrame):
    """Subtle tinted strip with a 3px left accent bar for active-team alerts and router verdicts."""

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("callout")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        box = QVBoxLayout(self)
        box.setContentsMargins(10, 5, 10, 5)
        box.setSpacing(0)
        self.label = WrapLabel("", size=9)
        box.addWidget(self.label)
        self.hide()

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        inner = max(80, width - 24)
        return max(self.label.heightForWidth(inner), self.label.fontMetrics().height() + 2) + 10

    def sizeHint(self) -> QSize:
        w = self.width() if self.width() > 80 else 500
        return QSize(w, self.heightForWidth(w))

    def minimumSizeHint(self) -> QSize:
        return QSize(0, self.heightForWidth(self.width() if self.width() > 80 else 500))

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self.updateGeometry()

    def show_tone(self, html: str, accent: str, bg: str) -> None:
        self.setStyleSheet(f"QFrame#callout {{ background:{bg}; border:none;"
                           f" border-left:3px solid {accent}; border-radius:{look.RADIUS_SMALL}px; }}")
        self.label.setText(html)
        self.show()
        self.updateGeometry()

    def text(self) -> str:
        return self.label.text()


def _divider() -> QFrame:
    line = QFrame()
    line.setFixedHeight(1)
    line.setStyleSheet(f"background:{look.LINE}; border:none;")
    return line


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

    def __bool__(self) -> bool:
        return bool(self.words or self.fields)


class UnifiedNewDialog(QDialog):
    """Unified New session / New team dialog.

    Emits `session_requested` (SessionRequest) in Session mode, or `team_made` (Team | JoinTeam | TellTeam)
    in Team mode. Window-modal, never waited on.
    """

    session_requested = Signal(object)  # SessionRequest
    team_made = Signal(object)          # teams.Team | teamforms.JoinTeam | teamforms.TellTeam
    said = Signal(object)               # a Note for the dashboard to say, as the window closes

    def __init__(self, parent: QWidget, found: list[Project], ticked: set[str], taken: set[str],
                 working: list[tuple[teams.Team, set[str]]], asker: Asker, accent: str,
                 initial_mode: str = SESSION_MODE, initial_folder: str = "",
                 clock: Callable[[], float] = time.monotonic, drafts: Drafts | None = None) -> None:
        super().__init__(parent)
        self.drafts = drafts if drafts is not None else Drafts()
        self.asker = asker
        self.accent = accent
        self.clock = clock
        self.mode = TEAM_MODE if initial_mode == TEAM_MODE else SESSION_MODE
        self.answered = False
        self.routing = False
        self.route_since: float | None = None
        self.last_plan: unirouter.Plan | None = None
        self.route_error = ""
        self._route_seq = 0
        self._routed_prompt = ""
        self.improving: str | None = None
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
        self.improve_note = Improving(
            "Ctrl+E improves · Enter adds a line",
            lambda: f"improving with {summarize.asker_label(improve.MODEL)}",
            clock,
        )

        self.setWindowTitle("New session or team")
        self.setWindowModality(Qt.WindowModality.WindowModal)
        room = screen_room(parent)  # on a smaller screen the two columns scroll: the title and the foot always stand
        self.setMinimumSize(min(1140, room.width()), min(760, room.height()))
        self.resize(min(1200, room.width()), min(860, room.height()))  # a team of four and what it opens as
        self.narrow = room.width() < 1040  # no room for both columns whole: they scroll sideways too

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 14, 20, 14)
        root.setSpacing(10)

        # --- Top header: title + sleek segmented Session/Team toggle + ready indicator ---
        top = QHBoxLayout()
        top.setSpacing(14)
        self.title = label("")
        self.title.setFont(look.ui_font(12))
        self.mode_choice = ModeSwitch(self.mode, accent)
        self.mode_choice.changed.connect(self.set_mode)
        self.ready = label("")
        top.addWidget(self.title)
        top.addWidget(self.mode_choice)
        top.addStretch(1)
        top.addWidget(self.ready)
        root.addLayout(top)

        # --- Two-column body ---
        body = QHBoxLayout()
        body.setSpacing(12)
        root.addLayout(body, 1)

        # Left column: Projects + (in Team mode) Runs
        self.left_pane = QWidget()
        self.left_pane.setStyleSheet("background:transparent;")
        left = QVBoxLayout(self.left_pane)
        left.setContentsMargins(0, 0, 0, 0)
        left.setSpacing(10)
        self.left_scroll = scroll_area(self.left_pane, min_height=200)
        self.left_scroll.setMinimumWidth(360 if self.narrow else 420)
        body.addWidget(self.left_scroll, 5)

        self.folders_card = _HairlineCard("Projects")
        self.filter = FilterLine()
        self.filter.setPlaceholderText(newforms.FILTER_PLACEHOLDER)
        self.filter.setFont(look.ui_font(10))
        self.folders_card.add(self.filter)
        heading = label(look.span(PROJECT_HEADING, f"bold {look.DIM}", mono=True))
        heading.setFont(look.font(9))
        self.folders_card.add(heading)
        self.folders_card.add(_divider())
        self.folders = FolderList()
        self.folders.setFont(look.font(9))
        self.folders.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.folders.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.folders.setMinimumHeight(130)  # four or five projects at the least: the column scrolls instead
        self.folders_card.add(self.folders, 1)
        self.folders_card.add(_divider())
        self.where_path = label("")
        self.where_path.setFont(look.font(8.5))
        self.folders_card.add(self.where_path)
        left.addWidget(self.folders_card, 1)

        self.runs_card = _HairlineCard("Runs")
        runs_btns = QHBoxLayout()
        runs_btns.setContentsMargins(0, 0, 0, 0)
        runs_btns.setSpacing(6)
        self.tabs_btn = _button("● Each in a tab", accent)
        self.bg_btn = _button("○ Members in background", accent)
        self.wt_btn = _button("[ ] Own git worktrees", accent)
        self.quiet_btn = _button("[x] Quiet workers", accent)
        self.quiet_btn.setToolTip(
            "Workers report details to the lead and keep their own chat to one short line "
            "unless you message them directly (Ctrl+K)."
        )
        self.tabs_btn.clicked.connect(lambda: self.set_background(False))
        self.bg_btn.clicked.connect(lambda: self.set_background(True))
        self.wt_btn.clicked.connect(self.toggle_worktrees)
        self.quiet_btn.clicked.connect(self.toggle_quiet_workers)
        runs_btns.addWidget(self.tabs_btn)
        runs_btns.addWidget(self.bg_btn)
        runs_btns.addStretch(1)
        self.runs_card.box.addLayout(runs_btns)
        wt_row = QHBoxLayout()
        wt_row.setContentsMargins(0, 0, 0, 0)
        wt_row.setSpacing(6)
        wt_row.addWidget(self.wt_btn)
        wt_row.addWidget(self.quiet_btn)
        wt_row.addStretch(1)
        self.runs_card.box.addLayout(wt_row)
        self.where_runs = label("", wrap=True)
        self.runs_card.add(self.where_runs)
        self.runs_card.add(_divider())
        self.team_cap = _PillChoice(teamforms.CAPS, picks.default_cap(), accent, CAP_SHORT)
        self.team_advisor = _PillChoice(teamforms.ADVISOR_CHOICES, picks.NO_ADVISOR, accent, ADVISOR_SHORT)
        self.runs_card.add(_row("Context", self.team_cap))
        self.runs_card.add(_row("Advisor", self.team_advisor))
        left.addWidget(self.runs_card)

        # Right column: Prompt/Goal + Callouts + Mode-specific cards inside a frameless vertical scroll
        # area so cards always keep their full unclipped height without overlapping even at smaller sizes.
        self.right_pane = QWidget()
        self.right_pane.setStyleSheet("background:transparent;")
        right = QVBoxLayout(self.right_pane)
        right.setContentsMargins(0, 0, 2, 0)
        right.setSpacing(10)
        self.right_scroll = scroll_area(self.right_pane, min_height=200)
        self.right_scroll.setMinimumWidth(440 if self.narrow else 560)
        if self.narrow:
            for area in (self.left_scroll, self.right_scroll):
                area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        body.addWidget(self.right_scroll, 7)

        self.prompt_card = _HairlineCard("Prompt")
        self.prompt_card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        self.prompt = QPlainTextEdit()
        self.prompt.setPlaceholderText("Describe what you want done (multi-line OK; leave empty for a clean session)")
        self.prompt.setFont(look.ui_font(10))
        self.prompt.setTabChangesFocus(True)
        self.prompt.setFixedHeight(84)
        self.prompt.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.prompt_card.add(self.prompt)
        self.prompt_bar_holder = QWidget()
        self.prompt_bar_holder.setStyleSheet("background:transparent;")
        self.prompt_bar_holder.setFixedHeight(32)
        self.prompt_bar_holder.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        prompt_bar = QHBoxLayout(self.prompt_bar_holder)
        prompt_bar.setContentsMargins(0, 2, 0, 0)
        prompt_bar.setSpacing(8)
        self.improve_line = label("")
        self.improve_line.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.improve_btn = _button("Improve  Ctrl+E", accent, kind="subtle")
        self.route_btn = _button("✦ Route  Ctrl+R", accent, kind="accent")
        self.improve_btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.route_btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        prompt_bar.addWidget(self.improve_line, 1, Qt.AlignmentFlag.AlignVCenter)
        prompt_bar.addWidget(self.improve_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        prompt_bar.addWidget(self.route_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        self.prompt_card.add(self.prompt_bar_holder)
        self.at_work = Callout()
        self.prompt_card.add(self.at_work)
        self.route_banner = Callout()
        self.prompt_card.add(self.route_banner)
        right.addWidget(self.prompt_card)

        # Session-mode cards
        self.session_card = _HairlineCard("Session settings")
        self.quota_headroom = label("")
        self.quota_headroom.setFont(look.font(8.5))
        head_item = self.session_card.box.takeAt(0)
        head_row = QHBoxLayout()
        head_row.setContentsMargins(0, 0, 0, 0)
        head_row.setSpacing(8)
        if head_item is not None and head_item.widget() is not None:
            head_row.addWidget(head_item.widget())
        head_row.addStretch(1)
        head_row.addWidget(self.quota_headroom)
        self.session_card.box.insertLayout(0, head_row)
        enabled = clis.enabled()
        self.cli_choice = _PillChoice(enabled, self.session_form.cli, accent, {c: clis.label(c) for c in enabled})
        self.cli_choice.changed.connect(self.cli_picked)
        self.cli_row = _row("CLI", self.cli_choice)
        self.session_card.add(self.cli_row)
        self.rows: dict[str, Choice] = {}
        self.row_widgets: dict[str, QWidget] = {}
        row_labels = {"model": "Model", "agy-model": "Model", "agy-effort": "Effort", "codex-model": "Model",
                      "effort": "Effort", "cap": "Context", "advisor": "Advisor"}
        for spec in newforms.choices():
            if spec.name == "agy-model":
                choice = _PillChoice([newforms.AGY_CHAIN], newforms.AGY_CHAIN, accent, {newforms.AGY_CHAIN: "chain"})
                choice.changed.connect(self._agy_model_changed)
                self.rows["agy-model"] = choice
                holder = _row("Model", choice)
                self.row_widgets["agy-model"] = holder
                self.session_card.add(holder)
                agy_effort = _PillChoice([newforms.AGY_CHAIN], newforms.AGY_CHAIN, accent, {newforms.AGY_CHAIN: "auto"})
                agy_effort.changed.connect(self.show_session_pick)
                self.rows["agy-effort"] = agy_effort
                eff_holder = _row("Effort", agy_effort)
                self.row_widgets["agy-effort"] = eff_holder
                self.session_card.add(eff_holder)
                continue
            choice = _PillChoice(spec.values, spec.value, accent, spec.labels)
            choice.changed.connect(self.show_session_pick)
            self.rows[spec.name] = choice
            holder = _row(row_labels[spec.name], choice)
            self.row_widgets[spec.name] = holder
            self.session_card.add(holder)
        codex_choice = _PillChoice([picks.DEFAULT], picks.DEFAULT, accent, {picks.DEFAULT: "default"})
        codex_choice.changed.connect(self.show_session_pick)
        self.rows["codex-model"] = codex_choice
        codex_holder = _row("Model", codex_choice)
        self.row_widgets["codex-model"] = codex_holder
        self.session_card.add(codex_holder)
        self._refresh_agy_choices()
        self.pick_words = label("", wrap=True)
        self.session_card.add(self.pick_words)
        right.addWidget(self.session_card)

        self.opens_card = _HairlineCard("Opens")
        self.opens = label("", wrap=True)
        self.opens.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.opens_scroll = scroll_area(self.opens, min_height=88)
        self.opens_card.add(self.opens_scroll, 1)
        self.opens_card.add(label(look.span(newforms.CLEAN, look.DIM), wrap=True))
        right.addWidget(self.opens_card, 1)

        # Team-mode cards
        self.team_card = _HairlineCard("Team & Line-up")
        self.team_name = QLineEdit()
        self.team_name.setPlaceholderText("e.g. checkout (auto-suggested by Ctrl+R)")
        self.team_name.setFont(look.ui_font(10))
        self.name_row = _row("Name", self.team_name)
        self.team_card.add(self.name_row)
        self.preset_bar = QHBoxLayout()
        self.preset_bar.setContentsMargins(0, 2, 0, 2)
        self.preset_bar.setSpacing(4)
        self.preset_holder = QWidget()
        self.preset_holder.setStyleSheet("background:transparent;")
        self.preset_holder.setLayout(self.preset_bar)
        self.preset_holder.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.preset_buttons: dict[str, QPushButton] = {}
        self.team_card.add(self.preset_holder)
        self.members = QPlainTextEdit(teamforms.first_lineup())
        self.members.setFont(look.font(9.5))
        self.members.setTabChangesFocus(True)
        self.members.setMinimumHeight(72)
        self.team_card.add(self.members, 1)
        self.most = QLineEdit(str(teams.DECIDE_MOST))
        self.most.setValidator(QIntValidator(0, 9, self.most))
        self.most.setMaxLength(1)
        self.most.setFixedWidth(40)
        self.most_row = _row("At most", self.most, teamforms.DECIDE_ASIDE)
        self.team_card.add(self.most_row)
        right.addWidget(self.team_card, 1)

        self.team_preview_card = _HairlineCard("Team preview")
        self.team_preview_head = WrapLabel("")
        self.team_preview_card.add(self.team_preview_head)
        self.team_drawn = label("", wrap=True)
        self.team_drawn.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.team_drawn_scroll = scroll_area(self.team_drawn, min_height=88)
        self.team_preview_card.add(self.team_drawn_scroll, 1)
        right.addWidget(self.team_preview_card, 1)

        # --- Bottom footer: help/note/keys on the left, Cancel + Primary CTA on the right ---
        root.addWidget(_divider())
        foot = QHBoxLayout()
        foot.setSpacing(12)
        foot_left = QVBoxLayout()
        foot_left.setSpacing(2)
        self.help = WrapLabel("", size=8.5)
        self.note = WrapLabel("", size=8.5)
        self.note.hide()
        self.keys = WrapLabel("", size=8.5)
        foot_left.addWidget(self.help)
        foot_left.addWidget(self.note)
        foot_left.addWidget(self.keys)
        foot.addLayout(foot_left, 1)
        foot_btns = QHBoxLayout()
        foot_btns.setSpacing(8)
        self.cancel_btn = _button("Cancel", accent, kind="subtle")
        self.submit_btn = _button("Open session  Ctrl+S", accent, kind="primary")
        self.cancel_btn.clicked.connect(self.reject)
        self.submit_btn.clicked.connect(lambda: self.submit(force=True))
        foot_btns.addWidget(self.cancel_btn)
        foot_btns.addWidget(self.submit_btn)
        foot.addLayout(foot_btns)
        root.addLayout(foot)

        self.setStyleSheet(
            f"QDialog {{ background:{look.GROUND}; }}"
            f"QLineEdit, QPlainTextEdit {{ color:{look.TEXT}; background:{look.GROUND};"
            f" border:1px solid {look.LINE}; border-radius:{look.RADIUS}px; padding:6px 8px; }}"
            f"QLineEdit:focus, QPlainTextEdit:focus {{ border-color:{accent}; }}"
            f"QListWidget {{ background:transparent; color:{look.TEXT}; border:none; outline:none; }}"
            f"QListWidget::item {{ padding:5px 8px; border-radius:{look.RADIUS_SMALL}px; }}"
            f"QListWidget::item:hover {{ background:{look.HOVER}; }}"
            f"QListWidget::item:selected {{ background:{look.RAISED}; border-left:2px solid {accent}; }}"
        )

        # --- Shortcuts & signals ---
        self.shortcuts: list[QShortcut] = []
        for key, act in (
            ("Ctrl+S", lambda: self.submit(force=True)),
            ("Ctrl+R", self.route),
            ("Ctrl+E", self.improve_text),
            ("Ctrl+M", self.toggle_mode),
            ("Ctrl+O", self.ctrl_o),
            ("Ctrl+T", self.next_lineup),
            ("Ctrl+L", self.keep_lineup),
            ("Ctrl+B", self.toggle_background),
            ("Ctrl+K", self.toggle_quiet_workers),
            ("Ctrl+G", self.show_role),
            ("Ctrl+N", self.new_team_instead),
        ):
            made = QShortcut(QKeySequence(key), self)
            made.activated.connect(act)
            self.shortcuts.append(made)

        self.spinner = QTimer(self)
        self.spinner.setInterval(SPIN_MS)
        self.spinner.timeout.connect(self.tick_spinner)

        self.note_until: Callable[[], bool] | None = None
        self.note_timer = QTimer(self)
        self.note_timer.setSingleShot(True)
        self.note_timer.timeout.connect(self.hush)

        self.improve_btn.clicked.connect(self.improve_text)
        self.route_btn.clicked.connect(self.route)
        self.filter.textChanged.connect(self.show_folders)
        self.filter.down.connect(self.folders.setFocus)
        self.folders.tick.connect(lambda: self.toggle_folder(self.current_key()))
        self.folders.typed.connect(self.typed_in_list)
        self.folders.itemDoubleClicked.connect(lambda item: self.toggle_folder(item.data(Qt.ItemDataRole.UserRole)))
        self.folders.currentRowChanged.connect(self.folder_cursor_changed)
        self.prompt.textChanged.connect(self.prompt_changed)
        self.team_name.textChanged.connect(self.team_name_changed)
        self.members.textChanged.connect(self.refresh_view)
        self.most.textChanged.connect(self.refresh_view)
        self.team_cap.changed.connect(self.show_help)
        self.team_advisor.changed.connect(self.show_help)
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
        self.fresh = {mode: self.fields_of(mode) for mode in (SESSION_MODE, TEAM_MODE)}
        self.words_of = {self.mode}  # the modes whose words the box holds
        self.take_drafts()
        self.refresh_view()

    # --- What was typed, kept over a closing -------------------------------------------------------------

    def fields_of(self, mode: str) -> dict[str, Any]:
        """A mode's fields as they stand, but for the prompt or goal (the box is one for both)."""
        if mode == SESSION_MODE:
            ticks = self.session_form.ticked if self.mode == SESSION_MODE else self.session_ticks
            return {"cli": self.session_form.cli, "rows": {name: row.value for name, row in self.rows.items()},
                    "ticks": (self.start_key, frozenset(ticks))}
        form = self.team_form
        return {"name": (self.team_name.text(), self.user_named), "members": self.members.toPlainText(),
                "lineup": form.picked(), "most": self.most.text(), "cap": self.team_cap.value,
                "advisor": self.team_advisor.value,
                "runs": (form.background, form.worktrees, form.quiet_workers)}

    def take_drafts(self) -> None:
        """The words and fields left the last time put back, over the ones it opened with."""
        self.prompt.setPlainText(self.drafts.words.get(self.mode, ""))
        kept = self.drafts.fields.get(SESSION_MODE)
        if kept is not None:
            if kept["cli"] in clis.enabled():
                self.session_form.cli = kept["cli"]
            for name, value in kept["rows"].items():
                if name == "codex-model":
                    self.set_codex_model(value)
                elif value in self.rows[name].words:
                    self.rows[name].pick(value)
                if name == "agy-model":
                    self._sync_agy_efforts()  # the efforts are the model's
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
            self.most.setText(kept["most"])
            self.team_cap.pick(kept["cap"])
            self.team_advisor.pick(kept["advisor"])
            name, by_hand = kept["name"]
            self.set_team_name(name)
            self.user_named = by_hand

    def keep_drafts(self, started: str = "") -> None:
        """What was typed kept for the next opening; the mode started and its words taken away."""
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
            self.answered = True
            self.keep_drafts()
            if self.drafts and not self.drafts.told:
                self.drafts.told = True
                self.said.emit(KEPT)
        super().reject()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        if self.mode == TEAM_MODE and self.primary_folder():
            self.prompt.setFocus()
        else:
            self.folders.setFocus()

    # --- Mode switching ----------------------------------------------------------------------------------

    def toggle_mode(self) -> None:
        self.set_mode(TEAM_MODE if self.mode == SESSION_MODE else SESSION_MODE)

    def set_mode(self, mode: str) -> None:
        if mode not in (SESSION_MODE, TEAM_MODE) or mode == self.mode:
            return
        self.mode = mode
        if self.mode_choice.value != mode:
            self.mode_choice.pick(mode)
        if mode == TEAM_MODE:
            self.enforce_single_folder()
        else:
            self.ticks_back()
        self.words_through(mode)
        self.apply_mode_visibility()
        self.show_folders()
        self.refresh_view()

    def apply_mode_visibility(self) -> None:
        is_team = self.mode == TEAM_MODE
        self.runs_card.setVisible(is_team)
        self.session_card.setVisible(not is_team)
        self.opens_card.setVisible(not is_team)
        self.team_card.setVisible(is_team)
        self.team_preview_card.setVisible(is_team)
        if not self.narrow:  # Runs' pills are wider than the projects alone
            self.left_scroll.setMinimumWidth(max(420, self.left_pane.minimumSizeHint().width() + 8))
        self.prompt_card.set_title("Goal" if is_team else "Prompt")
        self.keys.setText(keys_html(TEAM_KEYS if is_team else SESSION_KEYS))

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

    def show_folders(self) -> None:
        was = self.current_key() or ""
        typed = self.filter.text()
        if typed.strip() and typed != self.listed_for:
            was = ""  # other words: the best match first
        self.listed_for = typed
        self.session_form.listed(typed)
        self.folders.clear()
        for key, project in self.session_form.shown.items():
            item = QListWidgetItem(project_row(project, key in self.session_form.ticked))
            item.setData(Qt.ItemDataRole.UserRole, key)
            item.setToolTip(home_as_tilde(project.cwd))
            self._paint_folder(item, key)
            self.folders.addItem(item)
        if self.session_form.shown:
            self.folders.setCurrentRow(0)
            self.highlight(was)
        else:
            words = (f"Nothing matches “{typed.strip()}”. A folder path works too." if typed.strip() else
                     "No recent projects. Type a folder path in the box above.")
            item = QListWidgetItem(words)
            item.setFlags(Qt.ItemFlag.NoItemFlags)
            item.setForeground(look.qcolor(look.MUTED))
            self.folders.addItem(item)
        everything = len(self.session_form.everything())
        about = (f"{len(self.session_form.shown)} of {everything}" if typed.strip()
                 else f"{everything} project{'s' * (everything != 1)}")
        self.folders_card.set_title("Project" if self.mode == TEAM_MODE else "Projects", about)
        self.show_where_path()
        self.refresh_view()

    def _paint_folder(self, item: QListWidgetItem, key: str) -> None:
        ticked = key in self.session_form.ticked
        item.setForeground(look.qcolor(look.CYAN if ticked else look.TEXT))
        item.setFont(look.font(9, bold=ticked))

    def show_where_path(self) -> None:
        project = self.session_form.shown.get(self.current_key() or "")
        self.where_path.setText(look.span("▸ " + home_as_tilde(project.cwd), look.DIM, mono=True) if project else "")

    def folder_cursor_changed(self, *_row: int) -> None:
        self.show_where_path()
        self.refresh_view()

    def typed_in_list(self, text: str) -> None:
        self.filter.setFocus()
        self.filter.insert(text)

    def toggle_folder(self, key: str | None) -> None:
        if key is None or key not in self.session_form.shown:
            return
        if self.mode == TEAM_MODE:
            self.session_form.ticked = {key}
            if key not in {folder_key(p.cwd) for p in self.session_form.everything()}:
                self.session_form.extra.insert(0, self.session_form.shown[key])
            for at in range(self.folders.count()):
                item = self.folders.item(at)
                k = item.data(Qt.ItemDataRole.UserRole)
                if k in self.session_form.shown:
                    item.setText(project_row(self.session_form.shown[k], k in self.session_form.ticked))
                    self._paint_folder(item, k)
        else:
            if not self.session_form.toggle(key):
                return
            for at in range(self.folders.count()):
                item = self.folders.item(at)
                if item.data(Qt.ItemDataRole.UserRole) == key:
                    item.setText(project_row(self.session_form.shown[key], key in self.session_form.ticked))
                    self._paint_folder(item, key)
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
        if self.cli_choice.value != cli and cli in self.cli_choice.words:
            self.cli_choice.pick(cli)
        self.row_widgets["model"].setVisible(cli == "claude")
        self.row_widgets["agy-model"].setVisible(cli == "agy")
        self.row_widgets["agy-effort"].setVisible(cli == "agy")
        self.row_widgets["codex-model"].setVisible(cli == "codex")
        for name in ("effort", "cap", "advisor"):
            self.row_widgets[name].setVisible(cli == "claude")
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
        if base in self.rows["agy-model"].words:
            self.rows["agy-model"].pick(base)
            self._sync_agy_efforts(eff or None)
        else:
            words = [*self.rows["agy-model"].words, model_id]
            labels = {**self.rows["agy-model"].labels, model_id: agy.label(model_id) or agy.name(model_id)}
            self.rows["agy-model"].set_options(words, model_id, labels)
            self._sync_agy_efforts(eff or None)

    def set_codex_model(self, model: str) -> None:
        wanted = model if model and teams.CODEX_MODEL.match(model) else picks.DEFAULT
        choice = self.rows["codex-model"]
        if wanted not in choice.words:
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

    def focused_row(self) -> str | None:
        return next((name for name, choice in self.rows.items() if self.focusWidget() is choice), None)

    def show_session_pick(self, *_value: str) -> None:
        cli = self.session_form.cli
        if cli == "codex":
            model = self.rows["codex-model"].value
            words = (f"Codex runs {model} (-m {model})." if model != picks.DEFAULT
                     else "default: Codex uses its own configured model.")
        elif cli == "agy":
            chosen = self.rows["agy-model"].value
            model, why = self._resolve_agy_selection()
            resolved_shown = agy.label(model) or agy.name(model)
            if chosen == newforms.AGY_CHAIN:
                about = agy.chain_line()
            else:
                fam = self._agy_family(chosen)
                target = next((mid for e, mid in (fam["efforts"] if fam else []) if e == self.rows["agy-effort"].value),
                              fam["default"] if fam else chosen)
                target_shown = agy.label(target) or agy.name(target)
                about = f"{target_shown}, {agy.chain_words(target)}"
            now = f"Now: {resolved_shown}" + (f" ({why})" if why else "") if model else f"Now: none, {why}"
            words = f"{about}. {now}."
        else:
            words = newforms.pick_words(cli, self.session_values(), self.focused_row())
        self.pick_words.setText(look.span(words, look.MUTED))
        headroom = quota_headroom_html(cli)
        self.quota_headroom.setText(headroom)
        self.quota_headroom.setVisible(bool(headroom))
        self.show_opens()

    # --- Team fields, clickable presets & runs -----------------------------------------------------------

    def team_fields(self) -> teamforms.Fields:
        return teamforms.Fields(
            self.team_name.text(),
            self.primary_folder(),
            self.prompt.toPlainText(),
            self.members.toPlainText(),
            self.most.text(),
            self.team_cap.value,
            self.team_advisor.value,
        )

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
        while self.team_form.picked() != name:
            self.members.setPlainText(self.team_form.next_lineup(self.members.toPlainText()))
        self.refresh_view()

    def next_lineup(self) -> None:
        if self.mode != TEAM_MODE:
            return
        self.members.setPlainText(self.team_form.next_lineup(self.members.toPlainText()))
        self.refresh_view()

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
            return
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

    def show_role(self) -> None:
        if self.mode != TEAM_MODE:
            return
        lines = self.members.toPlainText().split("\n")
        at = self.members.textCursor().blockNumber()
        found = self.team_form.role_of(self.team_fields(), lines[at] if at < len(lines) else "")
        if isinstance(found, Note):
            self.say(found)
        elif found is not None:
            RoleDialog(self, *found).open()

    def new_team_instead(self) -> None:
        if self.mode == TEAM_MODE and self.team_form.toward is not None:
            self.members.setPlainText(self.team_form.leave_toward(self.members.toPlainText()))
            self.refresh_view()

    def _sync_presets(self, current: str) -> None:
        names = [*self.team_form.lineups, teamforms.OWN]
        if list(self.preset_buttons) != names:
            while self.preset_bar.count():
                item = self.preset_bar.takeAt(0)
                if item.widget() is not None:
                    item.widget().deleteLater()
            self.preset_buttons.clear()
            for name in names:
                btn = QPushButton(name)
                btn.setFont(look.ui_font(8.5))
                btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                if name != teamforms.OWN:
                    btn.setCursor(Qt.CursorShape.PointingHandCursor)
                    btn.clicked.connect(lambda _checked=False, n=name: self.pick_preset(n))
                else:
                    btn.setEnabled(False)
                self.preset_buttons[name] = btn
                self.preset_bar.addWidget(btn)
            self.preset_bar.addStretch(1)
        for name, btn in self.preset_buttons.items():
            picked = name == current
            btn.setMinimumWidth(0)
            btn.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
            if picked:
                btn.setStyleSheet(
                    f"QPushButton {{ color:{look.TEXT}; background:{look.LIFTED}; border:none;"
                    f" border-radius:{look.RADIUS_SMALL}px; padding:2px 7px; font-weight:600; }}"
                )
            else:
                btn.setStyleSheet(
                    f"QPushButton {{ color:{look.MUTED}; background:{look.RAISED}; border:none;"
                    f" border-radius:{look.RADIUS_SMALL}px; padding:2px 7px; }}"
                    f"QPushButton:hover {{ color:{look.TEXT}; background:{look.LIFTED}; }}"
                )

    def _sync_runs_buttons(self) -> None:
        peers = self.team_form.peers(self.members.toPlainText())
        where = self.team_form.where(peers)
        bg = self.team_form.background and not peers
        for btn, on, label_txt in (
            (self.tabs_btn, not bg, "● Each in a tab" if not bg else "○ Each in a tab"),
            (self.bg_btn, bg, "● Background" if bg else "○ Background"),
        ):
            btn.setText(label_txt)
            if on:
                btn.setStyleSheet(f"QPushButton {{ color:{look.TEXT}; background:{look.LIFTED}; border:none;"
                                  f" border-radius:{look.RADIUS_SMALL}px; padding:3px 10px; font-weight:600; }}")
            else:
                btn.setStyleSheet(f"QPushButton {{ color:{look.MUTED}; background:{look.RAISED}; border:none;"
                                  f" border-radius:{look.RADIUS_SMALL}px; padding:3px 10px; }}"
                                  f"QPushButton:hover {{ color:{look.TEXT}; }}")
        self.bg_btn.setEnabled(not peers)
        wt = where.worktrees
        self.wt_btn.setText("[x] Own git worktrees" if wt else "[ ] Own git worktrees")
        if wt:
            self.wt_btn.setStyleSheet(f"QPushButton {{ color:{look.CYAN}; background:{look.LIFTED}; border:none;"
                                      f" border-radius:{look.RADIUS_SMALL}px; padding:3px 10px; font-weight:600; }}")
        else:
            self.wt_btn.setStyleSheet(f"QPushButton {{ color:{look.MUTED}; background:{look.RAISED}; border:none;"
                                      f" border-radius:{look.RADIUS_SMALL}px; padding:3px 10px; }}"
                                      f"QPushButton:hover {{ color:{look.TEXT}; }}")
        quiet = where.quiet_workers and not peers
        self.quiet_btn.setEnabled(not peers)
        self.quiet_btn.setText("[x] Quiet workers" if quiet else "[ ] Quiet workers")
        if quiet:
            self.quiet_btn.setStyleSheet(f"QPushButton {{ color:{look.CYAN}; background:{look.LIFTED}; border:none;"
                                         f" border-radius:{look.RADIUS_SMALL}px; padding:3px 10px; font-weight:600; }}")
        else:
            self.quiet_btn.setStyleSheet(f"QPushButton {{ color:{look.MUTED}; background:{look.RAISED}; border:none;"
                                         f" border-radius:{look.RADIUS_SMALL}px; padding:3px 10px; }}"
                                         f"QPushButton:hover {{ color:{look.TEXT}; }}")
        note = where.note.strip()
        self.where_runs.setText(look.span(note, look.DIM) if note
                                else look.span("Ctrl+B · Ctrl+O · Ctrl+K", look.DIM, mono=True))

    # --- Refreshing all views ----------------------------------------------------------------------------

    def refresh_view(self) -> None:
        folder = self.primary_folder()
        if self.team_form.toward_gone(folder):
            self.members.setPlainText(self.team_form.leave_toward(self.members.toPlainText()))
        self.show_title()
        self.show_at_work(folder)
        self.show_route_banner()
        self.show_improving()
        if self.mode == SESSION_MODE:
            self.show_opens()
        else:
            self.show_team_view()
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

    def show_title(self) -> None:
        if self.mode == SESSION_MODE:
            count = len(self.session_form.ticked)
            words = newforms.ticked_words(count)
            self.title.setText(look.span("New session", f"bold {look.TEXT}")
                               + "".join(look.span(f"  {w}", look.MUTED) for w in words))
            folders = self.active_folders()
            n = len(folders)
            blocked = self._agy_unavailable_reason()
            if blocked:
                self.ready.setText(look.span("▲ ", look.AMBER) + look.span("unavailable", f"bold {look.AMBER}"))
            else:
                self.ready.setText(self._ready_html("ready") if n else "")
            self.submit_btn.setText(f"Open {n} session{'s' * (n != 1)}  Ctrl+S" if n else "Open session  Ctrl+S")
            self.submit_btn.setEnabled(bool(n))
            return
        if self.team_form.toward is not None:
            view = self.team_form.toward_view(self.team_fields())
            if view is not None:
                self.title.setText(look.span(view.title[0], f"bold {look.TEXT}")
                                   + look.span(f"  {view.title[1]}", look.MUTED))
                self.ready.setText("" if view.missing else self._ready_html("ready"))
                cta = "Add & notify  Ctrl+S" if self.team_form.toward.kind == teams.ADD_TO else "Send to team  Ctrl+S"
                self.submit_btn.setText(cta)
                self.submit_btn.setEnabled(not view.missing)
                return
        self.title.setText(look.span("New team", f"bold {look.TEXT}"))
        self.submit_btn.setText("Create team  Ctrl+S")

    def _ready_html(self, does: str) -> str:
        return look.span("● ", look.GREEN) + look.span(does, f"bold {look.GREEN}")

    def show_at_work(self, folder: str) -> None:
        names = self.team_form.at_work(folder) if folder else ""
        if names and self.team_form.toward is None:
            html = (look.span("▲ ", look.AMBER) + look.span(names, f"bold {look.AMBER}")
                    + look.span(" at work in this project — Ctrl+R weighs this task against it.", look.MUTED))
            self.at_work.show_tone(html, look.AMBER, "#1f1910")
        else:
            self.at_work.hide()

    def show_opens(self) -> None:
        chosen = self.active_folders()
        if not chosen:
            self.opens_card.set_title("Opens nothing yet")
            self.opens.setText(look.span(newforms.NO_FOLDERS, look.MUTED))
            return
        prompt_text = teams.tidy(self.prompt.toPlainText())
        first_line = prompt_text.splitlines()[0] if prompt_text else ""
        if len(first_line) > 58:
            first_line = first_line[:57].rstrip() + "…"
        count = len(chosen)
        pick = self.session_pick()
        if self.session_form.cli == "claude":
            parts = newforms.pick_parts(pick)
        elif self.session_form.cli == "agy":
            parts = [agy.label(pick.model) or agy.name(pick.model)] if pick.model else ["no model now"]
        else:
            parts = [pick.model] if pick.model else ["default"]
        badge = _cli_badge(self.session_form.cli, " · ".join(parts))
        self.opens_card.title.setText(look.span(f"Opens {count} tab{'s' * (count != 1)}", f"bold {look.GREEN}")
                                      + look.span("  ") + badge)
        self.opens.setText("".join(
            '<div style="margin-bottom:4px;">'
            + look.span("● ", look.GREEN)
            + look.span(Path(cwd).name or cwd, f"bold {look.CYAN}", mono=True)
            + look.span(f"  {first_line}" if first_line else "  clean session",
                        look.TEXT if first_line else look.MUTED)
            + "</div>"
            for cwd in chosen
        ))

    def show_team_view(self) -> None:
        fields = self.team_fields()
        self._sync_runs_buttons()
        if self.team_form.toward is not None and not self.routing:
            view = self.team_form.toward_view(fields)
            if view is not None:
                self.name_row.setVisible(False)
                self.preset_holder.setVisible(False)
                self.most_row.setVisible(False)
                self.team_card.set_title(view.lineup_title, "Ctrl+N for a new team instead")
                self.team_drawn.setText(draw_team(view.team))
                self.team_preview_card.title.setText(look.span(view.heading[0],
                                                               {"strong": f"bold {look.TEXT}", "muted": look.MUTED,
                                                                "amber": f"bold {look.AMBER}",
                                                                "green": f"bold {look.GREEN}"}[view.heading[1]]))
                if view.missing:
                    self.ready.setText("")
                    self.team_preview_head.setText(still_needed(view.missing, view.loud))
                else:
                    self.ready.setText(self._ready_html("ready"))
                    self.team_preview_head.setText(toned(view.how))
                return
        self.name_row.setVisible(True)
        self.team_card.set_title("Team & Line-up")
        self.preset_holder.setVisible(True)
        self._sync_presets(self.team_form.shown_lineup(fields.members))
        self.most_row.setVisible(self.team_form.deciding(fields.members))
        self.team_drawn.setText(draw_team(self.team_form.drawn(fields)))
        shown = self.team_form.preview(fields, self.routing)
        if shown.asking:
            self.team_preview_card.set_title("Team preview")
            self.ready.setText("")
            self.submit_btn.setEnabled(False)
            self.team_preview_head.setText(look.span("Asking the router for a plan…", f"italic {look.MUTED}"))
            return
        if shown.missing:
            self.team_preview_card.set_title("Team preview")
            self.ready.setText("")
            self.submit_btn.setEnabled(True)  # clicking still surfaces what is missing louder
            self.team_preview_head.setText(still_needed(shown.missing, shown.loud))
            return
        self.team_preview_card.title.setText(look.span(shown.tabs, f"bold {look.GREEN}"))
        self.ready.setText(self._ready_html("ready"))
        self.submit_btn.setEnabled(True)
        self.team_preview_head.setText(toned(shown.head, len(shown.tabs) + 2))

    def show_route_banner(self) -> None:
        if self.routing and self.route_since is not None:
            now = self.clock()
            frame = SPIN[int(now * 8) % len(SPIN)]
            asker = summarize.asker_label(unirouter.MODEL)
            html = look.span(f"{frame} Routing with {asker} across enabled CLIs and live quotas · "
                             f"{int(now - self.route_since)}s…", f"bold {look.AMBER}")
            self.route_banner.show_tone(html, look.AMBER, "#1f1910")
            return
        if self.route_error:
            html = (look.span("Router: ", look.MUTED)
                    + look.span(self.route_error[:110], look.AMBER)
                    + look.span("  Ctrl+R tries again.", look.MUTED))
            self.route_banner.show_tone(html, look.AMBER, "#1f1910")
            return
        if self.last_plan is not None:
            plan = self.last_plan
            why = f" — {plan.why}" if plan.why else ""
            retry = look.span("  Ctrl+R retries.", look.MUTED) if plan.guessed else ""
            tone_accent = look.AMBER if plan.guessed else look.GREEN
            tone_bg = "#1f1910" if plan.guessed else "#101e18"
            prefix = "⚠ Fallback → " if plan.guessed else "✓ Router → "
            if plan.kind == unirouter.SINGLE:
                pick_str = (newforms.pick_parts(plan.pick) if plan.cli == "claude"
                            else ([agy.label(plan.pick.model) or agy.name(plan.pick.model)]
                                  if plan.cli == "agy" and plan.pick.model
                                  else [plan.pick.model or "default"]))
                summary = " · ".join([clis.label(plan.cli), *pick_str])
                html = (look.span(f"{prefix}Session ", f"bold {tone_accent}")
                        + look.span(f"({summary})", f"bold {look.CYAN}", mono=True)
                        + look.span(why, look.TEXT) + retry)
                self.route_banner.show_tone(html, tone_accent, tone_bg)
                return
            if plan.kind == unirouter.NEW_TEAM:
                html = (look.span(f"{prefix}New team ", f"bold {tone_accent}")
                        + look.span(f"({plan.team_name} · {plan_size(plan)})", f"bold {look.CYAN}", mono=True)
                        + look.span(why, look.TEXT) + retry)
                self.route_banner.show_tone(html, tone_accent, tone_bg)
                return
            if plan.kind in (unirouter.ADD_TO, unirouter.HAS_IT):
                verb = f"Add to {plan.team}" if plan.kind == unirouter.ADD_TO else f"Send to {plan.team}"
                html = look.span(f"✓ Router → {verb}", f"bold {look.AMBER}") + look.span(why, look.TEXT)
                self.route_banner.show_tone(html, look.AMBER, "#1f1910")
                return
        self.route_banner.hide()

    def show_help(self, *_value: str) -> None:
        focused = self.focusWidget()
        if focused is self.prompt:
            words = ("Enter adds a new line. Ctrl+E improves it; Ctrl+R asks the router to pick Session or Team, "
                     "CLI and models.")
        elif focused is self.team_name:
            words = teamforms.HELP["team-name"]
        elif focused is self.members:
            words = teamforms.MEMBERS_HELP
        elif focused is self.most:
            words = teamforms.HELP["team-most"]
        elif isinstance(focused, Choice):
            words = "←/→ or click picks. Ctrl+R routes automatically across enabled CLIs and quotas."
        elif self.mode == TEAM_MODE:
            words = "Space or double-click picks the team's project. Type to filter or enter a folder path."
        else:
            words = self.enter_words()
        self.help.setText(look.span(words, look.MUTED))

    def enter_words(self) -> str:
        """What Enter on the list opens: the ticked ones, else the highlighted one."""
        ticked = [Path(cwd).name or cwd for cwd in self._ordered_chosen()]
        if not ticked:
            return ("Enter opens the highlighted project right away; Space ticks projects to open several. "
                    "Ctrl+M switches to Team.")
        if len(ticked) == 1:
            return f"Enter opens the ticked one: {ticked[0]}. Space ticks more, or takes the tick off."
        names = ", ".join(ticked[:3]) + (f" and {len(ticked) - 3} more" if len(ticked) > 3 else "")
        return f"Enter opens the {len(ticked)} ticked: {names}. Space ticks more, or takes a tick off."

    def focus_moved(self, _old: QWidget | None, new: QWidget | None) -> None:
        if new is not None and self.isAncestorOf(new):
            self.show_help()

    def say(self, note: Note, until: Callable[[], bool] | None = None) -> None:
        """A note at the foot, for its seconds. until: whether what it asks for is there now; it goes at once then."""
        self.note.setText(look.span(note.words, SEVERITY.get(note.severity, look.MUTED)))
        self.note.setVisible(bool(note.words))
        self.note_until = until
        self.note_timer.start(round((note.seconds or NOTE_SECONDS) * 1000))

    def hush(self) -> None:
        """The note gone: its seconds are over, or what it asked for is there."""
        self.note_timer.stop()
        self.note_until = None
        self.note.setText("")
        self.note.hide()

    def look_at_note(self) -> None:
        if self.note_until is not None and self.note_until():
            self.hush()

    # --- Ctrl+R (Unified Router) & Ctrl+E (Improve) ------------------------------------------------------

    def prompt_changed(self) -> None:
        current = self.prompt.toPlainText()
        if current != self._routed_prompt:
            if self.routing:
                self._route_seq += 1
                self.routing = False
                self.route_since = None
                self.route_btn.setEnabled(True)
                if self.improving is None:
                    self.spinner.stop()
            if self.last_plan is not None or self.route_error:
                self.last_plan = None
                self.route_error = ""
        self.show_improving()
        self.refresh_view()

    def route(self) -> None:
        """Ctrl+R: ask the unified router off the UI thread."""
        if self.routing:
            return
        text = self.prompt.toPlainText()
        if not unirouter.worth_routing(text):
            self.say(Note("Ctrl+R needs a prompt or goal (3 words or more) first.", "warning", 5),
                     until=lambda: unirouter.worth_routing(self.prompt.toPlainText()))
            return
        folders = self.active_folders()
        if self.team_form.toward is not None:
            self.members.setPlainText(self.team_form.leave_toward(self.members.toPlainText()))
        primary = folders[0] if folders else ""
        here = self.team_form.teams_here(primary) if primary else []
        self._route_seq += 1
        seq = self._route_seq
        self._routed_prompt = text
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
            self.refresh_view()
            return
        self.apply_plan(plan)

    def apply_plan(self, plan: unirouter.Plan) -> None:
        """Apply the unified router's Plan to the dialog (switching Session ↔ Team if recommended)."""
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
            else:
                self.say(Note(f"Router recommends a single {clis.label(plan.cli)} session.", "done", 6))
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
                self.members.setPlainText(plan.lines)
            if plan.guessed:
                self.say(Note(f"Fallback suggests a team ({plan_size(plan)}) — Ctrl+R retries or edit freely.",
                              "warning", 8))
            else:
                self.say(Note(f"Router recommends a team ({plan_size(plan)}) — edit anything or Ctrl+S to start.",
                              "done", 8))
            self.refresh_view()
            return

        suggestion = teams.Suggestion(
            lines=plan.lines, count=plan.count, lead=False, why=plan.why,
            kind=teams.ADD_TO if plan.kind == unirouter.ADD_TO else teams.HAS_IT,
            team=plan.team, to=plan.to, message=plan.message,
        )
        done = self.team_form.suggested(suggestion, "", self.team_fields())
        if done.box is not None:
            self.members.setPlainText(done.box)
        self.say(done.note)
        self.refresh_view()

    def improve_text(self) -> None:
        if self.improving is not None:
            return
        text = self.prompt.toPlainText()
        if not improve.worth_improving(text):
            self.say(Note("Ctrl+E needs a prompt or goal (3 words or more) to improve.", "warning", 5),
                     until=lambda: improve.worth_improving(self.prompt.toPlainText()))
            return
        self.improving = text
        self.improve_note.since, self.improve_note.outcome = self.clock(), None
        self.prompt.setReadOnly(True)
        self.improve_btn.setEnabled(False)
        self.spinner.start()
        self.show_improving()
        self.asker.ask(self, IMPROVE, improve_prompt_now, text, self.primary_folder())

    def improved(self, sent: str, better: str, why: str) -> None:
        self.improving = None
        if not self.routing:
            self.spinner.stop()
        self.improve_note.since = None
        self.prompt.setReadOnly(False)
        self.improve_btn.setEnabled(True)
        put, words, colour, note, severity = put_improved(self.prompt, sent, better, why)
        self.improve_note.outcome, self.improve_note.about = (words, colour), self.prompt.toPlainText()
        self.show_improving()
        if put:
            self.say(Note("Prompt improved: Ctrl+Z in the box puts yours back.", "done", 6))
        elif note:
            self.say(Note(note, severity or "information", 8))

    def show_improving(self) -> None:
        self.improve_line.setText(self.improve_note.html(self.prompt.toPlainText()))

    def tick_spinner(self) -> None:
        if self.improving is not None:
            self.show_improving()
        if self.routing:
            self.show_route_banner()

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
            self.show_title()

    # --- Enter & Ctrl+S submission -----------------------------------------------------------------------

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            focused = self.focusWidget()
            if focused in (self.prompt, self.members):
                super().keyPressEvent(event)
                return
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
            )
            self.accept()
            self.session_requested.emit(req)
            return

        made: teams.Team | JoinTeam | TellTeam | None = self.team_form.create(self.team_fields())
        if made is None:
            self.refresh_view()
            return
        self.answered = True
        self.keep_drafts(started=self.mode)
        self.accept()
        self.team_made.emit(made)
