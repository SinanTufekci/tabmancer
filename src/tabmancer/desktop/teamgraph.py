"""The team as a picture that moves (the Orbit): the team widget of `tabmancer desktop`.

The lead in the middle, the members around it, a wire for each pair that has talked, thicker the
more it carried. A new message flies along its wire from the sender to the receiver with its first
words riding along, the receiver ripples when it lands, and the wire glows in the sender's colour,
then fades; in the wide picture what it said shows over the receiver for a moment (a bubble). Working members breathe, a member that needs you pulses red, one at rest is quiet, a
closed one dim. A member that joins grows in where it belongs while the others make room; one that
leaves shrinks away. Hover says the words; a click asks for the member's tab and a right-click for
its actions, which the window holding the widget answers (signals).

Motion (config.json "motion", the windows' View menu): full; calm, fewer moves (a message still
travels, as a plain dot; nothing breathes, ripples or grows, a bubble just shows), also whenever Bit
is calm (b); off, nothing moves (a message lights its wire for a moment, no bubble). The same facts in
each.

Nothing runs while nothing moves: one clock ticks 30 times a second while a message flies, a wire
fades or a member comes or goes, and stops after. Breathing, the one lasting move, ticks ten times a
second and draws only the moving rings over a still picture, and not at all while the window is hidden
or minimized. A wire lit, or a bubble shown, in calm or off goes with one more paint.
Which messages fly is the dashboard's rule (viewmodel.new_flights): none on the first look, then each
new one.

On a canvas (canvas=(width, height): the Preview's) it is laid out at that size and drawn scaled whole, its
words too, to the width it is given: never under FLOOR (a narrower panel scrolls sideways), never over
MOST_SCALE (a wider one has it in the middle), and as high as its width asks (heightForWidth).
"""

from __future__ import annotations

import math
import time
from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import QObject, QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QAction,
    QActionGroup,
    QColor,
    QFontMetricsF,
    QPainter,
    QPainterPath,
    QPainterPathStroker,
    QPen,
    QPixmap,
    QPolygonF,
    QWindow,
)
from PySide6.QtWidgets import QMenu, QSizePolicy, QToolTip, QWidget

from .. import teams, teamwords
from .. import viewmodel as VM
from ..config import merge_json, read_json
from . import look
from .widgets import tone_colour

MOTIONS = {"full": "Full motion", "calm": "Calm: fewer moves", "off": "No motion"}
FLY_SECONDS = 1.2  # a message on its way (the terminal's cells take VM.FLIGHT_SECONDS; pixels move faster)
STAGGER = 0.35  # messages read in one poll leave one after another
MOST_FLYING = 6  # a burst read at once (after a sleep): its newest fly, the rest only count on their wires
GLOW_SECONDS = 1.6  # a wire's glow fading after its message lands
LIT_SECONDS = 2.0  # calm and off: a wire lit, then not
RIPPLE_SECONDS = 0.7
BUBBLE_SECONDS = 1.5  # what a message said, over its receiver once it lands (the wide picture)
HINT = "click: its tab · right-click: its actions"  # under a member's words (the monitor's)
MOVE_SECONDS = 0.5  # members making room, growing in, shrinking away
FRAME_MS = 33
BREATH_MS = 100
BREATH_PERIOD = 2.4
NEEDS_PERIOD = 1.3
YOU = "you"  # the node your messages (and tabmancer's prompts) come from
WIRE = "#2e2e2e"
NODE = "#151515"
QUIET = "#0e0e0e"
FLOOR = 0.85  # on a canvas: drawn no smaller than this (a narrower panel scrolls sideways)
MOST_SCALE = 1.5  # and no larger (a wider one has it in the middle)


def saved_motion() -> str:
    """The motion picked in the View menu (config.json), full when none was."""
    saved = read_json("config.json")
    mode = saved.get("motion") if isinstance(saved, dict) else None
    return mode if mode in MOTIONS else "full"


def motion() -> str:
    """How much moves: the picked motion, calm at most while Bit is calm (b in the dashboard)."""
    saved = read_json("config.json")
    mode = saved_motion()
    if mode == "full" and isinstance(saved, dict) and saved.get("mascot") == "calm":
        return "calm"
    return mode


def save_motion(mode: str) -> bool:
    return merge_json("config.json", motion=mode)


class MotionMenu(QObject):
    """View ▸ Reduce motion in a window's menu: full, calm or off, saved for every window; the one picked
    ticked, and what Bit's calm does to full said. changed is sent after a pick (a signal: a kept callback
    would hold its window in a cycle, closed yet alive till the cycle collector came by)."""

    changed = Signal()

    def __init__(self, owner: QWidget, menu: QMenu) -> None:
        super().__init__(owner)
        self.group = QActionGroup(owner)
        for mode, words in MOTIONS.items():
            made = QAction(words, owner)
            made.setCheckable(True)
            made.setData(mode)
            self.group.addAction(made)
            menu.addAction(made)
        self.group.triggered.connect(self.pick)
        menu.aboutToShow.connect(self.show)
        self.show()

    def show(self) -> None:
        saved = saved_motion()
        for action in self.group.actions():
            mode = str(action.data())
            action.setChecked(mode == saved)
            words = MOTIONS[mode]
            if mode == "full" and saved == "full" and motion() == "calm":
                words += " (calm while Bit is calm: b in the dashboard)"
            action.setText(words)

    def pick(self, action: QAction) -> None:
        save_motion(str(action.data()))
        self.changed.emit()
        self.show()


def clamp(x: float) -> float:
    return max(0.0, min(1.0, x))


def ease(x: float) -> float:
    x = clamp(x)
    return x * x * (3 - 2 * x)


def ease_out(x: float) -> float:
    return 1 - (1 - clamp(x)) ** 3


def tinted(colour: str, alpha: float) -> QColor:
    out = QColor(colour)
    out.setAlpha(max(0, min(255, int(alpha))))
    return out


def one_line(text: str) -> str:
    return " ".join(text.split())


def node_of(name: str, members: set[str]) -> str | None:
    if name in members:
        return name
    return YOU if name in (teams.YOU, teams.TABMANCER) else None


RESTING = ("idle", "open", "shell")  # open, waiting for its lead or a command (VM.state_id)


def standing(member: VM.MemberView) -> str:
    """How a member is drawn: needs (red, pulsing), working (blue, breathing), stopped (amber: at a limit,
    to continue), resting (open, done for now) or closed (its session ended, or never started: dim)."""
    if member.needs_you or member.tone.startswith("your-turn"):
        return "needs"
    if member.tone == "working":
        return "working"
    if member.tone.startswith("to-continue"):
        return "stopped"
    return "resting" if member.state in RESTING or member.tone in ("open", "aside") else "closed"


def facts_line(member: VM.MemberView) -> str:
    """'sonnet 5.5 · 51%': its model as the team view says it, and how full its context is."""
    context = f"{round(member.context * 100)}%" if member.context is not None else ""
    return " · ".join(part for part in (VM.model_words(member), context) if part)


@dataclass
class Flight:
    sender: str  # nodes: member names or YOU
    receiver: str
    words: str
    colour: str
    start: float

    @property
    def lands(self) -> float:
        return self.start + FLY_SECONDS


def wire_path(a: QPointF, b: QPointF, centre: QPointF) -> QPainterPath:
    """A gentle curve from a to b: nearly straight to and from the middle, bowed away from it between
    two members."""
    mid = (a + b) * 0.5
    length = math.hypot((b - a).x(), (b - a).y()) or 1.0
    d = QPointF((b - a).x() / length, (b - a).y() / length)
    side = QPointF(-d.y(), d.x())
    if centre in (a, b):
        ctrl = mid + side * (length * 0.06)
    else:
        away = mid - centre
        if side.x() * away.x() + side.y() * away.y() < 0 or (abs(away.x()) + abs(away.y()) < 1 and side.y() > 0):
            side = side * -1
        ctrl = mid + side * (length * 0.42)
    path = QPainterPath(a)
    path.quadTo(ctrl, b)
    return path


class TeamGraph(QWidget):
    """The Orbit. set() gives it the team (a TeamView, what was said, the members' colours, the pick)
    each poll; compact draws it for a narrow panel (dots and names)."""

    member_clicked = Signal(str)
    member_menu = Signal(str, QPoint)

    def __init__(self, compact: bool = False, now: Callable[[], float] = time.monotonic,
                 canvas: tuple[int, int] | None = None) -> None:
        super().__init__()
        self.compact, self.now = compact, now
        self.canvas = canvas  # laid out at this size, drawn scaled whole to the width given (None: the widget's)
        self.hint = HINT  # what a click does, as the window that holds it says
        self.view: VM.TeamView | None = None
        self.colours: dict[str, str] = {}
        self.picked: str | None = None
        self.mode = motion()
        self.seen: set | None = None
        self.flights: list[Flight] = []
        self.you = False  # you said something to the team: your corner is drawn
        self.names: list[str] = []
        self.moved_at = -math.inf  # when members last came or went
        self.came: set[str] = set()
        self.went: dict[str, QPointF] = {}  # leaving: where each was
        self.was: dict[str, QPointF] = {}  # where each stood before the last change
        self.drawn: dict[str, QPointF] = {}  # where each was drawn last
        self.radius: dict[str, float] = {}
        self.watched: QWindow | None = None  # the window whose minimizing and showing it follows
        self.version = 0  # each set() and motion change: the still picture is drawn again
        self.still: QPixmap | None = None  # everything but the breathing members, while only they move
        self.still_key: tuple = ()
        self.frames = QTimer(self)
        self.frames.setInterval(FRAME_MS)
        self.frames.timeout.connect(self.on_frame)
        self.breaths = QTimer(self)
        self.breaths.setInterval(BREATH_MS)
        self.breaths.timeout.connect(self.on_breath)
        self.lights = QTimer(self)  # calm and off: the paint that puts a lit wire out
        self.lights.setSingleShot(True)
        self.lights.timeout.connect(self.lights_out)
        self.waker = QTimer(self)  # the window minimized or back: looked at once its state has settled
        self.waker.setSingleShot(True)
        self.waker.setInterval(0)
        self.waker.timeout.connect(self.wake)
        self.setMouseTracking(True)
        if canvas is not None:  # as high as its width asks, never narrower than its floor
            policy = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
            policy.setHeightForWidth(True)
            self.setSizePolicy(policy)
            self.setMinimumWidth(math.ceil(canvas[0] * FLOOR))
        else:
            self.setMinimumSize(180, 140) if compact else self.setMinimumSize(360, 260)

    # --- what it is given ---------------------------------------------------------------------------

    def set(self, view: VM.TeamView, said: list[teams.Message], colours: dict[str, str],
            picked: str | None = None) -> None:
        now = self.now()
        members = {m.name for m in view.members}
        self.seen, new = VM.new_flights(self.seen, said, members, you=True)
        names = [m.name for m in view.members]
        if names != self.names:
            self.members_changed(names, now)
        self.view, self.colours, self.picked = view, colours, picked
        self.version += 1
        self.you = any(YOU in (node_of(m.sender, members), node_of(m.receiver, members)) for m in said)
        for i, message in enumerate(new[-MOST_FLYING:]):
            a, b = node_of(message.sender, members), node_of(message.receiver, members)
            if a is None or b is None or a == b:
                continue
            start = now + (i * STAGGER if self.mode == "full" else 0.0)
            colour = str(colours.get(message.sender) or look.TEXT) if a != YOU else look.TEXT
            self.flights.append(Flight(a, b, one_line(message.summary or message.text), colour, start))
        self.wake()
        self.update()

    def clear(self) -> None:
        """Another team: nothing seen yet (its messages so far stay put), nothing flying, nobody drawn."""
        self.view, self.seen, self.flights, self.names = None, None, [], []
        self.came, self.went, self.was, self.drawn = set(), {}, {}, {}
        self.moved_at = -math.inf
        self.version += 1
        self.wake()
        self.update()

    def set_motion(self, mode: str) -> None:
        if mode != self.mode:
            self.mode = mode
            self.version += 1
            self.wake()
            self.update()

    def members_changed(self, names: list[str], now: float) -> None:
        """Called before the new view is taken: where each stands at this moment is still the old view's."""
        if self.names and self.mode == "full":
            where = self.placed(now)[0]
            self.was = where
            self.came = set(names) - set(self.names)
            self.went = {name: where[name] for name in self.names if name not in names and name in where}
            self.moved_at = now
        self.names = names

    # --- the clock: running only while something moves ------------------------------------------

    def busy(self, now: float) -> bool:
        if self.mode == "off":
            return False
        tail = GLOW_SECONDS if self.mode == "full" else 0.0
        if any(f.lands + tail > now for f in self.flights):
            return True
        return self.mode == "full" and now - self.moved_at < MOVE_SECONDS

    def breathing(self) -> bool:
        if self.mode != "full" or self.view is None:
            return False
        return any(standing(m) in ("working", "needs") for m in self.view.members)

    def can_move(self) -> bool:
        """Shown, its window not minimized, and not behind another tab (a panel tabbed away stays
        'visible', moved out of sight)."""
        return self.isVisible() and not self.window().isMinimized() and not self.visibleRegion().isEmpty()

    def wake(self) -> None:
        """Run the frames while something moves, the breaths while only members breathe, nothing else."""
        now = self.now()
        self.flights = [f for f in self.flights if f.lands + max(GLOW_SECONDS, LIT_SECONDS) > now]
        if not self.can_move():
            self.frames.stop()
            self.breaths.stop()
            return
        if self.busy(now):
            self.breaths.stop()
            if not self.frames.isActive():
                self.frames.start()
        else:
            self.frames.stop()
            if self.breathing():
                if not self.breaths.isActive():
                    self.breaths.start()
            else:
                self.breaths.stop()
        ends = [f.lands + LIT_SECONDS for f in self.flights]
        if self.mode == "calm" and not self.compact:
            ends += [f.lands + BUBBLE_SECONDS for f in self.flights]
        left = [end - now for end in ends if end > now]
        if self.mode != "full" and left and not self.frames.isActive():
            self.lights.start(int(min(left) * 1000) + 30)

    def lights_out(self) -> None:
        self.update()
        self.wake()

    def on_frame(self) -> None:
        self.update()
        if not self.busy(self.now()):
            self.wake()

    def on_breath(self) -> None:
        if self.view is None or not self.can_move():
            self.wake()
            return
        for member in self.view.members:
            if standing(member) in ("working", "needs") and member.name in self.drawn:
                spot, reach = self.drawn[member.name], self.radius.get(member.name, 20) + 34
                self.update(self.on_widget(QRectF(spot.x() - reach, spot.y() - reach, reach * 2, reach * 2)))

    def showEvent(self, event) -> None:
        window = self.window()
        handle = window.windowHandle() if window is not self else None
        if handle is not None and handle is not self.watched:
            # Its signals, not an event filter on the window: a connection goes with the graph, while
            # a filter left on a window being torn down crashed a later run of the app.
            handle.windowStateChanged.connect(self.waker.start)
            handle.visibilityChanged.connect(self.waker.start)
            self.watched = handle
        self.wake()
        super().showEvent(event)

    def hideEvent(self, event) -> None:
        self.frames.stop()
        self.breaths.stop()
        self.lights.stop()
        super().hideEvent(event)

    # --- where things are -------------------------------------------------------------------------

    def scale_for(self, width: float) -> float:
        """How large its canvas is drawn in this width: as wide as it, between FLOOR and MOST_SCALE."""
        assert self.canvas is not None
        return max(FLOOR, min(MOST_SCALE, width / self.canvas[0]))

    def heightForWidth(self, width: int) -> int:
        if self.canvas is None:
            return super().heightForWidth(width)
        return math.ceil(self.canvas[1] * self.scale_for(width))

    def sizeHint(self) -> QSize:
        return QSize(*self.canvas) if self.canvas is not None else super().sizeHint()

    def area(self) -> QRectF:
        """Where the picture is laid out: on its canvas, else over the whole widget."""
        return QRectF(0, 0, *self.canvas) if self.canvas is not None else QRectF(self.rect())

    def placing(self) -> tuple[float, float]:
        """The canvas's left edge on the widget, and its scale (0 and 1 without a canvas)."""
        if self.canvas is None:
            return 0.0, 1.0
        scale = self.scale_for(self.width())
        return (self.width() - self.canvas[0] * scale) / 2, scale

    def fit(self, p: QPainter) -> None:
        """The painter put on the canvas."""
        if self.canvas is not None:
            left, scale = self.placing()
            p.translate(left, 0)
            p.scale(scale, scale)

    def on_canvas(self, point: QPointF) -> QPointF:
        """A point on the widget, where it is on the canvas."""
        left, scale = self.placing()
        return QPointF((point.x() - left) / scale, point.y() / scale)

    def on_widget(self, rect: QRectF) -> QRect:
        """A rect on the canvas, where it is on the widget."""
        left, scale = self.placing()
        return QRectF(left + rect.x() * scale, rect.y() * scale, rect.width() * scale,
                      rect.height() * scale).toAlignedRect()

    def stands(self) -> tuple[dict[str, QPointF], QPointF]:
        """Where each member stands now (and you, when you wrote), and the middle."""
        view = self.view
        rect = self.area()
        if view is None:
            return {}, rect.center()
        others = [m.name for m in view.members if not (m.lead and view.lead == m.name)]
        lead = view.lead if view.lead in {m.name for m in view.members} else None
        n = len(others)
        r = 12.0 if self.compact else max(18.0, min(32.0, min(rect.width(), rect.height()) * 0.07))
        if n > 6:
            r = max(10.0 if self.compact else 14.0, r * 6 / n)
        under = 26 if self.compact else 42  # the words under a member
        centre = QPointF(rect.center().x(), rect.top() + (rect.height() - under) / 2 + 6)
        rx = max(20.0, min(rect.width() * 0.36, rect.width() / 2 - r - (34 if self.compact else 70)))
        ry = max(16.0, min(rect.height() * 0.36, (rect.height() - under) / 2 - r - 8))
        out = {lead: centre} if lead else {}
        angles = [0.0] if n == 1 else [180.0, 0.0] if n == 2 else [90 + 360 * (i + 1) / n for i in range(n)]
        for name, angle in zip(others, angles):
            a = math.radians(angle)
            out[name] = QPointF(centre.x() + rx * math.cos(a), centre.y() + ry * math.sin(a))
        self.radius = {name: r * (1.22 if name == lead else 1.0) for name in out}
        if self.you:
            corner = 22 if self.compact else 34
            out[YOU] = QPointF(rect.left() + corner, rect.top() + corner)
            self.radius[YOU] = 9 if self.compact else 15
        return out, centre

    def placed(self, now: float) -> tuple[dict[str, QPointF], QPointF, dict[str, float]]:
        """Where each is drawn at this moment: making room, growing in (scale), as the last change goes."""
        spots, centre = self.stands()
        grow = {name: 1.0 for name in spots}
        moving = self.mode == "full" and now - self.moved_at < MOVE_SECONDS
        if moving:
            share = ease((now - self.moved_at) / MOVE_SECONDS)
            for name, spot in spots.items():
                if name in self.came:
                    grow[name] = ease_out((now - self.moved_at) / MOVE_SECONDS)
                elif name in self.was:
                    start = self.was[name]
                    spots[name] = start + (spot - start) * share
        return spots, centre, grow

    def pairs(self) -> dict[tuple[str, str], int]:
        out: dict[tuple[str, str], int] = {}
        for wire in self.view.wires if self.view is not None else []:
            key = tuple(sorted((wire["from"], wire["to"])))
            out[key] = out.get(key, 0) + int(wire.get("count", 0))
        return out

    # --- drawing ----------------------------------------------------------------------------------

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        if self.view is None or not self.view.members:
            p.fillRect(event.rect(), QColor(look.SUNKEN))
            p.setPen(QColor(look.DIM))
            p.setFont(look.font(9))
            p.drawText(QRectF(self.rect()), Qt.AlignmentFlag.AlignCenter,
                       "Reading the team…" if self.view is None else "No members yet.")
            return
        now = self.now()
        spots, centre, grow = self.placed(now)
        self.drawn = dict(spots)
        if self.mode == "full" and not self.busy(now):  # only breathing: a still picture, the rings over it
            p.drawPixmap(0, 0, self.still_picture(spots, centre, now))
            self.fit(p)
        else:
            p.fillRect(event.rect(), QColor(look.SUNKEN))
            self.fit(p)
            self.draw_scene(p, spots, centre, grow, now)
        for member in self.view.members:
            if member.name in spots:
                self.draw_aura(p, member, spots[member.name], grow.get(member.name, 1.0), now)
        self.draw_riders(p, spots, centre, now)
        self.draw_bubbles(p, spots, now)

    def still_picture(self, spots: dict[str, QPointF], centre: QPointF, now: float) -> QPixmap:
        """The picture while only members breathe: drawn once for each set(), size and motion."""
        ratio = self.devicePixelRatioF()
        key = (self.version, self.width(), self.height(), ratio)
        if self.still is None or self.still_key != key:
            picture = QPixmap(round(self.width() * ratio), round(self.height() * ratio))
            picture.setDevicePixelRatio(ratio)
            picture.fill(QColor(look.SUNKEN))
            q = QPainter(picture)
            q.setRenderHint(QPainter.RenderHint.Antialiasing)
            q.setRenderHint(QPainter.RenderHint.TextAntialiasing)
            self.fit(q)
            self.draw_scene(q, spots, centre, {name: 1.0 for name in spots}, now)
            q.end()
            self.still, self.still_key = picture, key
        return self.still

    def draw_scene(self, p: QPainter, spots: dict[str, QPointF], centre: QPointF, grow: dict[str, float],
                   now: float) -> None:
        """Everything but what moves round the members (their auras) and the riders."""
        assert self.view is not None
        if self.view.lead is None and not self.compact:
            p.setPen(QColor(look.DIM))
            p.setFont(look.font(8))
            p.drawText(QRectF(centre.x() - 60, centre.y() - 8, 120, 16), Qt.AlignmentFlag.AlignCenter, "peers")
        self.draw_wires(p, spots, centre, now)
        self.draw_flights(p, spots, centre, now)
        for name, spot in self.went.items():
            share = (now - self.moved_at) / MOVE_SECONDS
            if share < 1 and self.mode == "full":
                p.setOpacity(1 - ease(share))
                p.setPen(QPen(QColor("#3a3a3a"), 1.6))
                p.setBrush(QColor(QUIET))
                r = self.radius.get(name, 18) * (1 - ease(share))
                p.drawEllipse(spot, r, r)
                p.setOpacity(1.0)
        for member in self.view.members:
            if member.name in spots:
                self.draw_member(p, member, spots[member.name], grow.get(member.name, 1.0), self.view.peers)
        if YOU in spots:
            self.draw_you(p, spots[YOU])

    def flight_path(self, flight: Flight, spots: dict[str, QPointF], centre: QPointF) -> tuple[QPainterPath, bool] | None:
        a, b = spots.get(flight.sender), spots.get(flight.receiver)
        if a is None or b is None:
            return None
        if YOU in (flight.sender, flight.receiver):
            path = QPainterPath(a)
            path.quadTo(QPointF(a.x(), b.y()) if flight.sender == YOU else QPointF(b.x(), a.y()), b)
            return path, False
        first, second = sorted((flight.sender, flight.receiver))
        return wire_path(spots[first], spots[second], centre), flight.sender != first

    def lit(self, flight: Flight, now: float) -> float:
        if self.mode != "full":
            return 1.0 if flight.start <= now < flight.lands + LIT_SECONDS else 0.0
        if now < flight.start:
            return 0.0
        if now < flight.lands:
            return 0.35 + 0.65 * ease((now - flight.start) / FLY_SECONDS)
        return max(0.0, 1 - (now - flight.lands) / GLOW_SECONDS)

    def draw_wires(self, p: QPainter, spots: dict[str, QPointF], centre: QPointF, now: float) -> None:
        p.setBrush(Qt.BrushStyle.NoBrush)
        for (a, b), count in self.pairs().items():
            if a in spots and b in spots:
                width = (0.8 + 0.4 * min(count, 6)) if self.compact else (1.0 + 0.8 * min(count, 6))
                p.setPen(QPen(QColor(WIRE), width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.drawPath(wire_path(spots[a], spots[b], centre))
        for flight in self.flights:
            glow = self.lit(flight, now)
            found = self.flight_path(flight, spots, centre) if glow > 0 else None
            if found is not None:
                width = (1.5 if self.compact else 2.4) + 2.4 * glow
                p.setPen(QPen(tinted(flight.colour, 150 * glow), width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.drawPath(found[0])

    def draw_flights(self, p: QPainter, spots: dict[str, QPointF], centre: QPointF, now: float) -> None:
        if self.mode == "off":
            return
        for flight in self.flights:
            if not flight.start <= now < flight.lands:
                continue
            found = self.flight_path(flight, spots, centre)
            if found is None:
                continue
            path, backwards = found
            at = ease((now - flight.start) / FLY_SECONDS)
            size = 3.6 if self.compact else 6.0
            tail = 12 if self.mode == "full" else 0
            p.setPen(Qt.PenStyle.NoPen)
            for k in range(tail, -1, -1):
                u = at - k * 0.022
                if u < 0:
                    continue
                spot = path.pointAtPercent(clamp(1 - u if backwards else u))
                p.setBrush(tinted(flight.colour, 230 * (1 - k / (tail + 1)) ** 1.6))
                r = size * (1 - k / 15)
                p.drawEllipse(spot, r, r)
            head = path.pointAtPercent(clamp(1 - at if backwards else at))
            p.setBrush(tinted("#ffffff", 220))
            p.drawEllipse(head, size * 0.42, size * 0.42)

    def draw_riders(self, p: QPainter, spots: dict[str, QPointF], centre: QPointF, now: float) -> None:
        """The first words of each message in flight, riding over its head (full motion, wide only)."""
        if self.mode != "full" or self.compact:
            return
        font = look.font(8.2)
        metrics = QFontMetricsF(font)
        for flight in self.flights:
            if not flight.start <= now < flight.lands:
                continue
            found = self.flight_path(flight, spots, centre)
            if found is None:
                continue
            path, backwards = found
            share = (now - flight.start) / FLY_SECONDS
            head = path.pointAtPercent(clamp(1 - ease(share) if backwards else ease(share)))
            fade = min(ease(share / 0.15), ease((1 - share) / 0.2))
            text = metrics.elidedText(flight.words, Qt.TextElideMode.ElideRight, 250)
            box = QRectF(head.x() - 60, head.y() - 34, metrics.horizontalAdvance(text) + 16, 20)
            box.moveLeft(max(4.0, min(box.left(), self.area().width() - box.width() - 4)))
            box.moveTop(max(4.0, box.top()))
            p.setPen(QPen(tinted(flight.colour, 150 * fade), 1))
            p.setBrush(tinted("#161616", 235 * fade))
            p.drawRoundedRect(box, 10, 10)
            p.setFont(font)
            p.setPen(tinted(look.TEXT, 255 * fade))
            p.drawText(box, Qt.AlignmentFlag.AlignCenter, text)

    def bubbles(self, now: float) -> list[tuple[Flight, float]]:
        """The messages landed a moment ago, the newest for each receiver, with how long ago: what the
        wide picture shows over them (not in the narrow one, not with motion off)."""
        if self.compact or self.mode == "off":
            return []
        newest: dict[str, tuple[Flight, float]] = {}
        for flight in self.flights:
            since = now - flight.lands
            # flights come oldest first: on a tie (calm starts them together) the later one is the newer
            if 0 <= since < BUBBLE_SECONDS and (flight.receiver not in newest or since <= newest[flight.receiver][1]):
                newest[flight.receiver] = (flight, since)
        return list(newest.values())

    def draw_bubbles(self, p: QPainter, spots: dict[str, QPointF], now: float) -> None:
        """Each bubble pops up over its receiver, its tail at it, and fades as it goes (calm: it just shows)."""
        font = look.font(8.8)
        metrics = QFontMetricsF(font)
        for flight, since in self.bubbles(now):
            spot = spots.get(flight.receiver)
            if spot is None:
                continue
            full = self.mode == "full"
            pop = ease_out(since / 0.25) if full else 1.0
            fade = 1 - ease((since - (BUBBLE_SECONDS - 0.3)) / 0.3) if full else 1.0
            words = metrics.elidedText(flight.words, Qt.TextElideMode.ElideRight, 540)
            width = min(300.0, metrics.horizontalAdvance(words) + 22)
            lines = 1 if metrics.horizontalAdvance(words) + 22 <= 300 else 2
            height = 12 + 16 * lines
            r = self.radius.get(flight.receiver, 20)
            box = QRectF(spot.x() - width / 2, spot.y() - r - 12 - height, width, height)
            tail = QPointF(spot.x(), spot.y() - r - 3)
            if box.top() < 4:  # no room over it: under its words instead
                box.moveTop(spot.y() + r + 44)
                tail = QPointF(spot.x(), spot.y() + r + 40)
            box.moveLeft(max(4.0, min(box.left(), self.area().width() - width - 4)))
            p.save()
            p.setOpacity(clamp(fade) * min(1.0, pop * 1.4))
            middle = box.center()
            scale = 0.6 + 0.4 * pop
            p.translate(middle)
            p.scale(scale, scale)
            p.translate(-middle)
            outline = QPainterPath()
            outline.addRoundedRect(box, 8, 8)
            below = tail.y() > box.bottom()
            edge = box.bottom() if below else box.top()
            base = min(max(tail.x(), box.left() + 16), box.right() - 16)
            point = QPainterPath()
            point.addPolygon(QPolygonF([QPointF(base - 7, edge), tail, QPointF(base + 7, edge)]))
            outline = outline.united(point)
            p.setPen(QPen(tinted(flight.colour, 200), 1.2))
            p.setBrush(QColor("#191919"))
            p.drawPath(outline)
            p.setFont(font)
            p.setPen(QColor(look.TEXT))
            p.drawText(box.adjusted(10, 6, -10, -6), Qt.TextFlag.TextWordWrap, words)
            p.restore()

    def draw_you(self, p: QPainter, spot: QPointF) -> None:
        r = self.radius.get(YOU, 12)
        p.setPen(QPen(QColor("#3a3a3a"), 1.2, Qt.PenStyle.DashLine))
        p.setBrush(QColor("#0d0d0d"))
        p.drawEllipse(spot, r, r)
        p.setFont(look.font(7 if self.compact else 8.5, True))
        p.setPen(QColor(look.TEXT))
        p.drawText(QRectF(spot.x() - 30, spot.y() - 10, 60, 20), Qt.AlignmentFlag.AlignCenter, "you")

    def draw_aura(self, p: QPainter, member: VM.MemberView, spot: QPointF, grow: float, now: float) -> None:
        """What moves round a member, over it and outside its ring: the red halo of one that needs you, the
        breath of one at work, the ripple of a message landing (full motion; calm: the halo stands still)."""
        name, way = member.name, standing(member)
        r = self.radius.get(name, 18) * grow
        if r <= 0.5:
            return
        full = self.mode == "full"
        p.setBrush(Qt.BrushStyle.NoBrush)
        if way == "needs":
            for k in (0.0, 0.5) if full else (0.0,):
                share = ((now / NEEDS_PERIOD) + k) % 1 if full else 0.35
                reach = r + 4 + share * (12 if self.compact else 24)
                p.setPen(QPen(tinted(look.RED, 170 * (1 - share)), 2.2))
                p.drawEllipse(spot, reach, reach)
        elif way == "working" and full:
            b = self.breath(name, now)
            width = 4 + 4 * b
            p.setPen(QPen(tinted(look.BLUE, 40 + 80 * b), width))
            p.drawEllipse(spot, r + 2.4 + width / 2, r + 2.4 + width / 2)
        if full:
            for flight in self.flights:  # a message arriving: a ripple
                since = now - flight.lands
                if flight.receiver == name and 0 <= since < RIPPLE_SECONDS:
                    e = ease_out(since / RIPPLE_SECONDS)
                    reach = r + 4 + e * (16 if self.compact else 30)
                    p.setPen(QPen(tinted(flight.colour, 200 * (1 - e)), 2))
                    p.drawEllipse(spot, reach, reach)

    def draw_member(self, p: QPainter, member: VM.MemberView, spot: QPointF, grow: float, peers: bool) -> None:
        """A member as it stands: its ring and name, its state and model under it (nothing here moves)."""
        name, way = member.name, standing(member)
        r = self.radius.get(name, 18) * grow
        if r <= 0.5:
            return
        p.setBrush(Qt.BrushStyle.NoBrush)
        if name == self.picked:
            p.setPen(QPen(QColor(self.colours.get(name, look.TEXT)), 1.4, Qt.PenStyle.DotLine))
            p.drawEllipse(spot, r + 7, r + 7)
        ring = {"working": QColor(look.BLUE), "needs": QColor(look.RED), "stopped": QColor(look.AMBER),
                "resting": tinted(tone_colour(member.tone), 150), "closed": QColor("#3a3a3a")}[way]
        p.setPen(QPen(ring, 1.8 if self.compact else 2.2, Qt.PenStyle.DashLine if way == "closed" else Qt.PenStyle.SolidLine))
        p.setBrush(QColor(QUIET if way in ("resting", "closed") else NODE))
        p.drawEllipse(spot, r, r)
        own = self.colours.get(name, look.TEXT) if way != "closed" else look.DIM
        if not self.compact:  # its name inside; in a narrow panel under it, whole
            font = look.font(9.6, True)
            text = QFontMetricsF(font).elidedText(name, Qt.TextElideMode.ElideRight, r * 2 - 4)
            p.setFont(font)
            p.setPen(QColor(own))
            p.drawText(QRectF(spot.x() - r, spot.y() - r, r * 2, r * 2), Qt.AlignmentFlag.AlignCenter, text)
        if member.lead and not peers:
            p.setFont(look.font(7 if self.compact else 9))
            p.setPen(QColor(own))
            p.drawText(QRectF(spot.x() - 10, spot.y() - r - (14 if self.compact else 20), 20, 14),
                       Qt.AlignmentFlag.AlignCenter, "★")
        if member.unread:
            badge = QPointF(spot.x() + r * 0.75, spot.y() - r * 0.75)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(look.ORANGE))
            p.drawEllipse(badge, 7, 7)
            p.setFont(look.font(6.8, True))
            p.setPen(QColor(look.BLACK))
            p.drawText(QRectF(badge.x() - 7, badge.y() - 7, 14, 14), Qt.AlignmentFlag.AlignCenter, str(member.unread))
        if grow < 1:
            return
        tone = tone_colour(member.tone) if way != "closed" else look.DIM
        if self.compact:
            p.setFont(look.font(7.4, True))
            p.setPen(QColor(own))
            p.drawText(QRectF(spot.x() - 50, spot.y() + r + 1, 100, 12), Qt.AlignmentFlag.AlignCenter, name)
            p.setFont(look.font(6.8))
            p.setPen(QColor(tone))
            p.drawText(QRectF(spot.x() - 50, spot.y() + r + 12, 100, 12), Qt.AlignmentFlag.AlignCenter, member.label)
            return
        p.setFont(look.font(8.4, True))
        p.setPen(QColor(tone))
        p.drawText(QRectF(spot.x() - 90, spot.y() + r + 6, 180, 16), Qt.AlignmentFlag.AlignCenter,
                   teamwords.member_status_words(member))  # the compact one: its label (no room; hover says)
        facts = facts_line(member)
        if facts:
            p.setFont(look.font(8))
            p.setPen(QColor(look.MUTED if way not in ("closed", "resting") else look.DIM))
            p.drawText(QRectF(spot.x() - 90, spot.y() + r + 22, 180, 16), Qt.AlignmentFlag.AlignCenter, facts)

    def breath(self, name: str, now: float) -> float:
        phase = (sum(map(ord, name)) % 10) / 10
        return 0.5 + 0.5 * math.sin(2 * math.pi * (now / BREATH_PERIOD + phase))

    # --- the mouse ----------------------------------------------------------------------------------

    def member_at(self, point: QPointF) -> str | None:
        for name, spot in self.drawn.items():
            if name != YOU and math.hypot((point - spot).x(), (point - spot).y()) <= self.radius.get(name, 18) + 4:
                return name
        return None

    def words_at(self, point: QPointF) -> str:
        """What the pointer is over, in the words a tooltip says: a member, a message flying, a wire."""
        view = self.view
        if view is None:
            return ""
        name = self.member_at(point)
        if name is not None:
            member = next(m for m in view.members if m.name == name)
            colour = self.colours.get(name, look.TEXT)
            facts = facts_line(member)
            lines = [look.span(name, f"bold {colour}")
                     + look.span("  " + teamwords.member_status_words(member), tone_colour(member.tone))]
            if facts:
                lines.append(look.span(facts, look.MUTED))
            if member.last is not None:
                mine = member.last.sender == name
                other = member.last.receiver if mine else member.last.sender
                lines.append(look.span(("→ " if mine else "← ") + other + "  ", f"bold {self.colours.get(other, look.TEXT)}")
                             + look.span(member.last.text[:200], look.TEXT))
            if self.hint:
                lines.append(look.span(self.hint, look.DIM))
            return "<br>".join(lines)
        now = self.now()
        spots, centre, _ = self.placed(now)
        for flight in self.flights:
            found = self.flight_path(flight, spots, centre) if flight.start <= now < flight.lands else None
            if found is not None:
                share = ease((now - flight.start) / FLY_SECONDS)
                head = found[0].pointAtPercent(clamp(1 - share if found[1] else share))
                if math.hypot((point - head).x(), (point - head).y()) < 14:
                    return (look.span(f"{flight.sender} → {flight.receiver}  ", f"bold {flight.colour}")
                            + look.span(flight.words[:240], look.TEXT))
        stroker = QPainterPathStroker()
        stroker.setWidth(10)
        for (a, b), count in self.pairs().items():
            if a in spots and b in spots and stroker.createStroke(wire_path(spots[a], spots[b], centre)).contains(point):
                return look.span(f"{a} ↔ {b}", f"bold {look.TEXT}") + look.span(
                    f"  {count} message{'s' * (count != 1)}", look.MUTED)
        return ""

    def mouseMoveEvent(self, event) -> None:
        point = self.on_canvas(event.position())
        words = self.words_at(point)
        if words:
            QToolTip.showText(event.globalPosition().toPoint(), words, self)
        else:
            QToolTip.hideText()
        self.setCursor(Qt.CursorShape.PointingHandCursor if self.member_at(point)
                       else Qt.CursorShape.ArrowCursor)
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:
        QToolTip.hideText()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        name = self.member_at(self.on_canvas(event.position()))
        if name is not None and event.button() == Qt.MouseButton.LeftButton:
            self.member_clicked.emit(name)
        super().mouseReleaseEvent(event)

    def contextMenuEvent(self, event) -> None:
        name = self.member_at(self.on_canvas(QPointF(event.pos())))
        if name is not None:
            self.member_menu.emit(name, event.globalPos())

