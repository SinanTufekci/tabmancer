"""The menus at a right click, in Space, the List and the Board, in the look of the small windows (house): who it is for
at the top, with its face and how it stands; a thin picture before each thing to do and its key after it; what closes or
takes away last, red under the pointer.

Still a QMenu: its keys, its submenus and where it opens are Qt's own, only what is seen is drawn here."""

from __future__ import annotations

import time
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QAction, QColor, QPainter
from PySide6.QtWidgets import QMenu, QWidget, QWidgetAction

from .. import actions, handover, teamkeys
from .. import viewmodel as VM
from ..sessions import Exit, Session
from ..teams import Member, Team
from . import house, listdraw, listrows, look, poses, signs, spaceacts, teamgraph

HIGH, HEAD_H, LEAST = 27, 44, 236  # a row, the head, the least width
PICTURE, WORDS, END = 16, 34, 9  # from a row's left end: its picture's middle, its words; its key from the right one
FACE = 10.5
SAID = "tab_said"  # an action's own looks, kept on it as properties: its picture's name...
KIND = "tab_kind"  # ...and MAIN (what Enter does) or DANGER (closes or takes away)
WHY = "tab_why"  # ...and why it cannot be done now
NOTE = "tab_note"  # ...or a word of it, where a key would stand
MAIN, DANGER = "main", "danger"
TICKED = "✓ "  # words that begin so are the one of several that holds now
PLAIN, BOLD, SMALL, KEY = (9.4, False, False), (9.4, True, False), (8.6, False, False), (8.4, False, True)
TITLE = (9.8, True, False)
# The pictures of the picked thing's own keys (drawer.BUTTONS, TEAM_BUTTONS); a team's differ in one.
KEYED = {"Enter": "focus", "s": "summary", "p": "reply", "h": "handover", "c": "resume", "f": "pin", "x": "hide",
         "a": "add", "g": "edit", "Del": "bin"}
TEAM_KEYED = {**KEYED, "s": "team", "x": "close"}
LAST = frozenset({"f", "x", "Del"})  # the keys under the line at the menu's end...
ENDS = frozenset({"x", "Del"})  # ...and those of them that close, hide or delete


@dataclass(frozen=True)
class Heading:
    """Who a menu is for: its name, how it stands in words and their colour, its face."""

    words: str
    says: str
    ink: str
    seat: listdraw.Seat
    tint: str


@dataclass(frozen=True)
class Dress:
    """What a thing to do wears that is a choice among a few: a face for its picture, its words' colour ("" as the others),
    whether it is the one that holds now."""

    face: Callable[[QPainter, QPointF], None]
    ink: str = ""
    on: bool = False


def session_heading(session: Session, words: str, tint: str, lead: bool = False) -> Heading:
    state, opened = listrows.state_of(session), session.exit is Exit.RUNNING
    said = VM.state_of(session)[0] if opened else VM.STATUS[session.status][0]
    _mark, says = listrows.status_of(session, state, ((said, ""),))
    head = listrows.Head("", state, session.cli, session.session_id, lead, opened)
    return Heading(words, says, listdraw.HUE.get(state, look.QUIET), _seat(session.session_id, head), tint)


def team_heading(name: str, crew: Sequence[Member], sessions: Mapping[str, Session | None], tint: str) -> Heading:
    """A team's: its lead's face, and what the most urgent of its members do."""
    heads = [listrows.Head(m.name, listrows.state_of(s), s.cli if s is not None else m.cli or "claude",
                           s.session_id if s is not None else "", m.lead, s is not None and s.exit is Exit.RUNNING)
             for m in crew for s in (sessions.get(m.name),)]
    many = Counter(head.state for head in heads if head.opened)
    state = min(many, key=lambda one: listrows.RANK[one], default="closed")
    size = f"{len(heads)} member{'' if len(heads) == 1 else 's'}"
    says = f"{listrows.count_words(state, many[state])} · {size}" if many else f"{size}, none open"
    lead = next((head for head in heads if head.lead), heads[0] if heads else listrows.Head("", "closed"))
    return Heading(name, says, listdraw.HUE.get(state, look.QUIET) if many else look.QUIET,
                   _seat(lead.session or f"{name}/{lead.name}", lead), tint)


def _seat(key: str, head: listrows.Head) -> listdraw.Seat:
    return listdraw.Seat(key, head, QPointF(20, 20), FACE, 0)


class Top(QWidget):
    """The heading, its face as alive as in Space while the menu is open."""

    def __init__(self, heading: Heading) -> None:
        super().__init__()
        self.heading, self.began = heading, time.monotonic()
        self.clock = QTimer(self)
        self.clock.setInterval(house.FRAME_MS)
        self.clock.timeout.connect(lambda: self.update(0, 0, WORDS + 6, HEAD_H))

    def sizeHint(self) -> QSize:
        return QSize(LEAST - 8, HEAD_H)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if teamgraph.motion() != "off":
            self.clock.start()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        self.clock.stop()

    def paintEvent(self, _event) -> None:
        p, says = QPainter(self), self.heading
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        now = time.monotonic() - self.began if self.clock.isActive() else None
        moves = now is not None and says.seat.head.opened
        listdraw.draw_round(p, says.seat)
        listdraw.draw_face(p, says.seat, says.tint, now,
                           q=poses.pose(says.seat.head.state, says.seat.key, now, seen=FACE) if moves else None)
        room = self.width() - 40 - END
        listdraw.say(p, 40, 12.5, says.words, look.TEXT, TITLE, room)
        listdraw.say(p, 40, 28.5, says.says, says.ink, SMALL, room)
        p.fillRect(QRectF(-4, HEAD_H - 4, self.width() + 8, 1), QColor(look.LINE))
        p.end()


class Menu(QMenu):
    """`act` puts a thing to do in it; what is added later still stands over the last ones (LAST)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowFlags(self.windowFlags() | Qt.WindowType.FramelessWindowHint | Qt.WindowType.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)  # for its round corners
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setToolTipsVisible(True)
        self.setMinimumWidth(LEAST)
        self.setFont(listdraw.font(PLAIN)[0])
        air = max(0, HIGH - self.fontMetrics().height())
        self.setStyleSheet(
            "QMenu { background: transparent; border: none; padding: 4px; }"
            f"QMenu::item {{ padding: {air // 2}px {END + 9}px {air - air // 2}px {WORDS}px; margin: 0; border: none; }}"
            "QMenu::separator { height: 1px; margin: 4px 0; }")
        self.end: QAction | None = None  # the line over the last ones
        self.dress: dict[QAction, Dress] = {}
        self.top: Top | None = None

    def head(self, heading: Heading, said: str = "") -> QAction:
        """said: its name for whoever reads the menu's actions (a screen reader, a test)."""
        top = QWidgetAction(self)
        top.setText((said or heading.words).replace("&", "&&"))
        self.top = Top(heading)
        top.setDefaultWidget(self.top)
        top.setEnabled(False)
        self.addAction(top)
        return top

    def act(self, words: str, run: Callable[..., object] | None = None, *, key: str = "", lines: str = "", kind: str = "",
            why: str | None = None, full: str = "", tip: str = "", note: str = "", last: bool = False) -> QAction:
        """why: it cannot be done now, and the reason in a few words (they stand where its key does); full: all of the
        reason, for the tooltip. note: a few words there of one that can. last: under the line at the menu's end."""
        end = why or note or key
        item = QAction(words.replace("&", "&&") + (f"\t{end.replace('&', '&&')}" if end else ""), self)
        item.setProperty(SAID, lines)
        item.setProperty(KIND, kind)
        item.setProperty(WHY, why or "")
        item.setProperty(NOTE, note)
        item.setEnabled(why is None)
        item.setToolTip((full or why or "") if why is not None else tip)
        if run is not None:
            item.triggered.connect(lambda *_checked: run())
        if last and self.end is None:
            self.end = self.addSeparator()
        self.insertAction(None if last else self.end, item)
        return item

    def line(self) -> None:
        """A thin line before what comes next."""
        self.insertSeparator(self.end)

    def sub(self, words: str, lines: str = "", menu: Menu | None = None) -> Menu:
        """menu: one made for it, else an empty one."""
        menu = Menu(self) if menu is None else menu
        menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, False)  # opened again and again; it goes with this one
        menu.setTitle(words.replace("&", "&&"))
        menu.menuAction().setProperty(SAID, lines)
        self.insertMenu(self.end, menu)
        return menu

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
        p.setClipRegion(event.region())
        listdraw.plate(p, QRectF(self.rect()), look.GROUND, look.EDGE_STRONG)
        for item in self.actions():
            box = QRectF(self.actionGeometry(item))
            if not box.intersects(QRectF(event.rect())) or isinstance(item, QWidgetAction):
                continue
            if item.isSeparator():
                p.fillRect(QRectF(1, round(box.center().y()), self.width() - 2, 1), QColor(look.LINE))
            else:
                self.draw(p, item, box)
        p.end()

    def draw(self, p: QPainter, item: QAction, box: QRectF) -> None:
        able, kind = item.isEnabled(), item.property(KIND)
        on, mid = able and item is self.activeAction(), box.center().y()
        if on:
            listdraw.plate(p, box, look.LIFTED)
        ink = (look.DIM if not able else look.RED if on and kind == DANGER
               else look.TEXT if on or kind == MAIN else listdraw.READ)
        words, _, end = item.text().replace("&&", "&").partition("\t")
        at, dress = QPointF(box.left() + PICTURE, mid), self.dress.get(item)
        if dress is not None:
            dress.face(p, at)
            ink = dress.ink or ink
        elif words.startswith(TICKED):
            words = words.removeprefix(TICKED)
            signs.draw(p, "✓", at.x(), at.y(), 13, ink)
        elif item.isCheckable():
            house.tick(p, at, item.isChecked(), off=not able)
        elif not item.icon().isNull():
            item.icon().paint(p, round(at.x()) - 8, round(at.y()) - 8, 16, 16)
        elif item.property(SAID):
            spaceacts.draw_lines(p, item.property(SAID), at, ink if on or not able else look.QUIET)
        listdraw.say(p, box.left() + WORDS, mid, words, ink, BOLD if kind == MAIN else PLAIN, box.width() - WORDS - END)
        right = box.right() - END
        if item.menu() is not None:
            signs.draw(p, "▸", right - 4, mid, 11, look.QUIET)
            return
        if dress is not None and dress.on:
            signs.draw(p, "✓", right - 5, mid, 13, look.TEXT)
        elif end:  # the menu is as wide as its words and what stands here ask for
            kind = SMALL if item.property(WHY) or item.property(NOTE) else KEY
            listdraw.say(p, right - listdraw.wide(end, kind), mid, end, look.QUIET if on else look.DIM, kind)


def team_why(key: str, team: Team, members: Mapping[str, Session | None], coming: set[str] | None = None) -> tuple[str, str] | None:
    """Why a team's key would do nothing now: in a few words, and in full. None: it does what it says. coming: its
    sessions opened from here a moment ago."""
    opened = actions.open_members(team, members)
    if key == "s" and not (start := actions.start_team(team, members, coming)).launches:
        return "all open" if len(opened) == len(team.members) else "opening already", start.words
    if key == "h" and (problem := actions.team_handover_problem(team, members)) is not None:
        if team.lead is None:
            return "it has no lead", problem
        lead, busy = members.get(team.lead.name), sum(one.live_state not in handover.IDLE for one in opened.values())
        return "its lead has not begun" if lead is None or lead.path is None else f"{busy} still busy", problem
    if key == "x" and not opened:
        return "nobody is open", teamkeys.NOBODY_OPEN
    return None


def keyed(menu: Menu, offered: Sequence[tuple[str, str]], why_not: Callable[[str], tuple[str, str] | None], team: bool) -> None:
    """The picked thing's own keys (drawer.offered); each action's data is its key."""
    pictures = TEAM_KEYED if team else KEYED
    for key, words in offered:
        why, full = why_not(key) or (None, "")
        item = menu.act(words, key=key, lines=pictures.get(key, ""), why=why, full=full, last=key in LAST,
                        kind=DANGER if key in ENDS else MAIN if key == "Enter" else "")
        item.setData(key)
