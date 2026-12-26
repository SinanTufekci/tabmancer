"""The stats' Teams tab: the period in the Space's own language. Every member is a head as large as what it used, in
its team's colour there; your own sessions stand together; the days under them are a slider that plays the period, and
everything on the page is as it was at that moment. A click on a team eases onto it, a click on a head or a name puts
its facts on the right; the pointer over anything says its exact numbers. What it counts is statsplay.py's.

By project a group is a project, its heads its sessions, the days whose files are gone one more.

Nothing runs while it stands. In Calm motion, and with motion off, it plays day by day and goes to a team at once."""

from __future__ import annotations

import math
import time
from collections.abc import Callable
from dataclasses import dataclass
from html import escape

from PySide6.QtCore import QEvent, QPoint, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import QSizePolicy, QToolTip, QWidget

from ..tokens import duration, human
from . import faces, look
from .paint import clamp, ease_out, mixed, tinted
from .statslook import DIM, INK, LIGHT, MIDDLE, NORMAL, RIGHT, SEMI, SOFT, cut, hair, say, wide
from .statsplay import (
    DAY,
    FADED,
    MARGIN,
    TITLE,
    WEEKDAYS,
    Facts,
    Group,
    Head,
    Story,
    Tally,
    lay,
)

EDGE, SIDE, GAP = 40.0, 280.0, 30.0  # the page's margins, the right side's width, what is between it and the stage
TOP, FOOT, BARS = 58.0, 132.0, 64.0  # the figures over the stage; the days under it, their bars
NEAREST = 3.4  # the closest it goes to a team
EASE, FRAME, STEP = 0.42, 16, 420  # seconds onto a team; ms a frame; ms a day where it plays day by day
SHORTEST, LONGEST, A_DAY = 6.0, 18.0, 0.75  # seconds a period plays, and a day of it
BACK = 0.28  # how much is seen of what is not picked
ROW = 20.0
SIDES = 8  # where a name may stand (beside)
LISTS = 232.0  # the room the last two lists on the right need


def count(n: int, one: str, many: str = "") -> str:
    return f"{n:,} {one if n == 1 else many or one + 's'}"


def beside(at: QPointF, r: float, w: float, side: int) -> QRectF:
    """Where a name this wide goes by a head: under it, over it, right, left, or at one of its corners."""
    x, y, far = at.x(), at.y(), 0.72 * r + 3
    left, top = ((x - w / 2, y + r + 4), (x - w / 2, y - r - 18), (x + r + 6, y - 7), (x - r - 6 - w, y - 7),
                 (x + far, y + far), (x - far - w, y + far), (x + far, y - far - 14), (x - far - w, y - far - 14))[side]
    return QRectF(left, top, w, 14)


def touches(box: QRectF, at: QPointF, r: float) -> bool:
    """Whether a circle comes into a box."""
    x, y = max(box.left(), min(box.right(), at.x())), max(box.top(), min(box.bottom(), at.y()))
    return (x - at.x()) ** 2 + (y - at.y()) ** 2 < r * r


def crosses(box: QRectF, a: QPointF, b: QPointF) -> bool:
    """Whether a line goes through a box."""
    begin, end = 0.0, 1.0
    for start, way, low, high in ((a.x(), b.x() - a.x(), box.left(), box.right()), (a.y(), b.y() - a.y(), box.top(), box.bottom())):
        if abs(way) < 1e-9:
            if not low <= start <= high:
                return False
            continue
        one, two = sorted(((low - start) / way, (high - start) / way))
        begin, end = max(begin, one), min(end, two)
    return begin <= end


@dataclass
class Spot:
    """A place that answers to the pointer: what a click there picks, and what it says."""

    box: QRectF
    key: str = ""
    tip: Callable[[], str] | None = None

    def holds(self, at: QPointF) -> bool:
        return self.box.contains(at)


class StatsSpace(QWidget):
    """set_story puts a period on it; take_key has its keys (the window's own come after)."""

    picked_session = Signal(str)  # to be shown in the list
    picked_project = Signal(str)  # a folder's key: the period of that one alone

    def __init__(self, parent: QWidget | None = None, now: Callable[[], float] = time.monotonic) -> None:
        super().__init__(parent)
        self.now = now
        self.story: Story | None = None
        self.mode = "full"
        self.t = 0.0  # the moment shown, in hours of the period
        self.playing = False
        self.picked = ""  # a group's or a head's key
        self.near = ""  # the group it is on
        self.hover = ""
        self.dragging = False
        self.box = (0.0, 0.0, 0.0, 0.0)  # all of the stage
        self.laid: tuple | None = None
        self.cam = (0.0, 0.0, 1.0)  # the stage's spot in the middle of its room, and how near it is
        self.way: tuple[tuple, tuple, float] | None = None  # from, to, since
        self.shade = 0.0  # how far what is not picked has stepped back
        self.spots: list[Spot] = []
        self.named: dict[str, tuple] = {}  # a group's names and where they are, and for which look at it
        self.last = 0.0
        self.bars: dict[bool, QPixmap] = {}
        self.ground: QPixmap | None = None
        self.frame = QTimer(self)
        self.frame.setTimerType(Qt.TimerType.PreciseTimer)
        self.frame.timeout.connect(self.on_frame)
        self.setMouseTracking(True)
        self.setMinimumSize(760, 520)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def sizeHint(self) -> QSize:
        return QSize(1160, 720)

    # --- what it shows ----------------------------------------------------------------------------------

    def set_story(self, story: Story) -> None:
        """A period, at its end. What was picked stays picked where it is still there (by its name)."""
        was = self.story.find(self.picked) if self.story and self.picked else None
        self.story, self.playing, self.dragging = story, False, False
        self.t, self.picked, self.near, self.hover = story.end, "", "", ""
        self.laid = None
        self.named.clear()
        self.bars.clear()
        if was is not None:
            group = next((g for g in story.groups if (g.name, g.team, g.place) == (was[0].name, was[0].team, was[0].place)), None)
            if group is not None:
                self.near = self.picked = group.key
                if was[1] is not None:
                    self.picked = next((h.key for h in group.heads if h.name == was[1].name), group.key)
        self.way, self.shade = None, 1.0 if self.near else 0.0
        self.arrange()
        self.cam = self.aim()
        self.run()
        self.update()

    def set_motion(self, mode: str) -> None:
        self.mode = mode
        if not self.lively() and self.way is not None:
            self.cam, self.way, self.shade = self.way[1], None, 1.0 if self.near else 0.0
        self.run()
        self.update()

    def lively(self) -> bool:
        return self.mode == "full"

    def at_end(self) -> bool:
        return self.story is None or self.t >= self.story.end

    def go(self, t: float) -> None:
        """To a moment of the period."""
        if self.story is not None:
            self.t = max(self.story.start * DAY, min(self.story.end, t))
            self.update()

    def step(self, days: int) -> None:
        """To the end of the day before, or of the next."""
        self.stop()
        day = math.ceil(self.t / DAY - 1e-9)
        self.go((day + days) * DAY)

    def play(self) -> None:
        """The period from where the slider is; at its end from the first day anything was done."""
        if self.story is None or not self.story.whole.used(self.story.end):
            return
        if self.at_end():
            self.t = DAY * next((i for i, day in enumerate(self.story.bars) if day), 0)
        self.playing, self.last = True, self.now()
        self.run()
        self.update()

    def stop(self) -> None:
        self.playing = False
        self.run()
        self.update()

    def toggle(self) -> None:
        self.stop() if self.playing else self.play()

    def speed(self) -> float:
        """Hours of the period in a second."""
        if self.story is None:
            return 0.0
        long = self.story.end - self.story.start * DAY
        return long / max(SHORTEST, min(LONGEST, long / DAY * A_DAY))

    def pick(self, key: str) -> None:
        """A team eases onto it, a head shows its facts; '' is everything again."""
        found = self.story.find(key) if self.story and key else None
        self.picked = key if found else ""
        if found is None or found[1] is None:
            self.ease_to(found[0].key if found else "")
        elif self.near and found[0].key != self.near:
            self.ease_to(found[0].key)
        self.update()

    def back(self) -> bool:
        """One step out: from a head to its team if it is on it, from a team to everything. False: nowhere to go."""
        if not self.picked and not self.near:
            return False
        self.pick(self.near if self.picked != self.near else "")
        return True

    # --- the clock: only while it plays or eases -----------------------------------------------------------

    def run(self) -> None:
        want = (self.playing or self.way is not None) and self.isVisible()
        ms = FRAME if self.lively() else STEP
        if not want:
            self.frame.stop()
        elif not self.frame.isActive() or self.frame.interval() != ms:
            self.frame.start(ms)

    def on_frame(self) -> None:
        now = self.now()
        passed, self.last = now - self.last, now
        if self.playing and self.story is not None:
            if self.lively():
                self.t += min(passed, 0.1) * self.speed()
            else:
                self.t = (math.floor(self.t / DAY + 1e-9) + 1) * DAY
            if self.t >= self.story.end:
                self.t, self.playing = self.story.end, False
        if self.way is not None:
            start, to, since = self.way
            done = ease_out((now - since) / EASE)
            self.cam = tuple(a + (b - a) * done for a, b in zip(start, to, strict=True))
            goal = 1.0 if self.near else 0.0
            self.shade += (goal - self.shade) * done
            if done >= 1.0:
                self.cam, self.way, self.shade = to, None, goal
        self.run()
        self.update()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.last = self.now()
        self.run()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        self.playing = False
        self.frame.stop()

    # --- where things are ----------------------------------------------------------------------------------

    def stage(self) -> QRectF:
        return QRectF(EDGE, TOP, max(200.0, self.width() - 2 * EDGE - SIDE - GAP), max(160.0, self.height() - TOP - FOOT))

    def track(self) -> QRectF:
        """The days' bars."""
        return QRectF(EDGE + 56, self.height() - 34 - BARS, max(100.0, self.width() - 2 * EDGE - 56), BARS)

    def button(self) -> QRectF:
        at = self.track()
        return QRectF(EDGE, at.center().y() - 17, 34, 34)

    def arrange(self) -> None:
        stage = self.stage()
        if self.story is not None and self.laid != (stage.width(), stage.height()):
            self.laid = (stage.width(), stage.height())
            self.named.clear()
            self.box = lay(self.story, stage.width(), stage.height(), lambda name: wide(name, 15, SEMI))

    def aim(self) -> tuple[float, float, float]:
        """Where it looks from: at all of it, or at the team picked."""
        stage = self.stage()
        found = self.story.find(self.near) if self.story and self.near else None
        if found is None:
            x0, y0, x1, y1 = self.box
            s = min(1.0, stage.width() / max(1.0, x1 - x0), stage.height() / max(1.0, y1 - y0))
            return (x0 + x1) / 2, (y0 + y1) / 2, s
        group = found[0]
        x0, y0, x1, y1 = group.box
        room = min((stage.width() - 60) / max(1.0, x1 - x0), (stage.height() - TITLE - 50) / max(1.0, y1 - y0))
        s = max(1.0, min(NEAREST, room))
        return group.x + (x0 + x1) / 2, group.y + (y0 + y1) / 2 + TITLE / 2 / s, s

    def ease_to(self, group: str) -> None:
        if group == self.near and self.way is None:
            return
        self.near = group
        if self.lively() and self.isVisible():
            self.way = (self.cam, self.aim(), self.now())
            self.last = self.now()
        else:
            self.cam, self.way, self.shade = self.aim(), None, 1.0 if group else 0.0
        self.run()

    def spot(self, x: float, y: float) -> QPointF:
        """A place of the stage on the screen."""
        middle, (cx, cy, s) = self.stage().center(), self.cam
        return QPointF(middle.x() + (x - cx) * s, middle.y() + (y - cy) * s)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.arrange()
        self.cam, self.way = self.aim(), None
        self.shade = 1.0 if self.near else 0.0
        self.bars.clear()
        self.ground = None
        self.run()

    # --- drawing -------------------------------------------------------------------------------------------

    @faces.framed
    def paintEvent(self, event: QPaintEvent) -> None:
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
        p.fillRect(self.rect(), QColor(look.GROUND))
        self.spots = []
        story = self.story
        if story is None:
            return
        if not story.whole.used(story.end):
            say(p, self.width() / 2, self.height() / 2, "Nothing was counted in this period.", 15, SOFT, side=MIDDLE)
            return
        whole = story.whole.at(self.t)
        self.draw_figures(p, whole)
        p.drawPixmap(self.stage().topLeft(), self.ground_of())
        p.save()
        p.setClipRect(self.stage().adjusted(-EDGE, 0, GAP / 2, 0))
        for group in story.groups:
            self.draw_group(p, group)
        p.restore()
        self.draw_side(p, whole)
        self.draw_days(p)

    def draw_figures(self, p: QPainter, facts: Facts) -> None:
        """The whole period in four numbers, as far as it has played."""
        x = EDGE
        days = max(1, facts.days)
        for value, word, tip in (
                (human(facts.tokens), "tokens", f"{facts.tokens:,} tokens"),
                (f"{facts.seconds / 3600:.0f}h", "at work", f"{duration(facts.seconds)}, {duration(facts.seconds / days)} a day worked"),
                (f"{facts.sessions:,}", "session" if facts.sessions == 1 else "sessions",
                 f"{count(facts.sessions, 'session')}, {human(facts.tokens / max(1, facts.sessions))} tokens each"),
                (f"{len(facts.projects):,}", "project" if len(facts.projects) == 1 else "projects",
                 f"{count(len(facts.projects), 'project')}")):
            end = say(p, x, 38, value, 28, INK, LIGHT)
            end = say(p, end + 7, 38, word, 13, DIM)
            self.spots.append(Spot(QRectF(x, 10, end - x, 36), tip=lambda tip=tip: tip))
            x = end + 26

    def ground_of(self) -> QPixmap:
        """The stage's quiet dots, kept."""
        stage, ratio = self.stage(), self.devicePixelRatioF()
        if self.ground is None or self.ground.devicePixelRatio() != ratio:  # or on a screen of another scale
            self.ground = QPixmap(int(stage.width() * ratio), int(stage.height() * ratio))
            self.ground.setDevicePixelRatio(ratio)
            self.ground.fill(QColor(look.GROUND))
            p = QPainter(self.ground)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#17181c"))
            for x in range(8, int(stage.width()), 32):
                for y in range(12, int(stage.height()), 32):
                    p.drawEllipse(QPointF(x, y), 0.9, 0.9)
            p.end()
        return self.ground

    def inside(self, at: QPointF, r: float) -> float:
        """How much is seen of one at the stage's edge: a head is never cut by it, it goes as it comes near."""
        if not self.shade:
            return 1.0
        box = self.stage().adjusted(-EDGE, 0, GAP / 2, 0)
        return 1.0 - self.shade + self.shade * clamp(min(at.x() - box.left(), box.right() - at.x(), at.y() - box.top(), box.bottom() - at.y()) / r - 1.0)

    def seen(self, group: Group) -> float:
        return 1.0 if not self.near or group.key == self.near else 1.0 - (1.0 - BACK) * self.shade

    def state_of(self, group: Group, head: Head) -> str:
        """How it stood then: at work, waiting for its turn, or asleep once its team was gone."""
        if head.tally.tokens.just(self.t):
            return "working"
        awake = self.t <= group.over if group.team else group.place and head.tally.tokens.just(self.t, DAY)
        return "waiting" if awake else "idle"

    def draw_group(self, p: QPainter, group: Group) -> None:
        s, much = self.cam[2], self.seen(group)
        grown: list[tuple[Head, QPointF, float]] = []
        for head in group.heads:
            used = head.tally.tokens.at(self.t)
            grown.append((head, self.spot(group.x + head.x, group.y + head.y),
                          max(faces.TINY + 0.2, head.r * s * math.sqrt(used / head.total)) if used > 0 else 0.0))
        if not any(r for *_, r in grown):
            return
        x0, y0, x1, y1 = group.box
        a, b = self.spot(group.x + x0, group.y + y0), self.spot(group.x + x1, group.y + y1)
        box = QRectF(a, b)
        if not box.adjusted(-20, -20, 20, TITLE + 10).intersects(self.stage()):
            return
        self.spots.append(Spot(box.adjusted(-8, -8, 8, TITLE), group.key, lambda: self.tip_group(group)))
        p.setOpacity(much)
        if group.team:
            lead = next((g for g in grown if g[0].lead), grown[0])
            p.setPen(QPen(tinted(group.tint, 95), 1.3))
            for head, at, r in grown:
                if head is not lead[0] and r and lead[2]:
                    if group.key != self.near:
                        p.setOpacity(much * min(self.inside(at, r), self.inside(lead[1], lead[2])))
                    p.drawLine(lead[1], at)
        now = self.now() if self.playing and self.lively() else None
        for head, at, r in grown:
            if not r:
                continue
            if group.key != self.near:
                p.setOpacity(much * self.inside(at, r))
            state = self.state_of(group, head)
            faces.head(p, at, r, head.cli, head.tint, state, lead=head.lead, seen=r, key=head.face, kept=True)
            faces.eyes(p, at, r, state, seen=r, key=head.face, now=now if state == "working" else None)
            if head.key in (self.picked, self.hover):
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(tinted("#ffffff", 235 if head.key == self.picked else 110), 1.3))
                p.drawEllipse(at, r + 5, r + 5)
            reach = max(r, 7.0)
            self.spots.append(Spot(QRectF(at.x() - reach, at.y() - reach, 2 * reach, 2 * reach), head.key,
                                   lambda group=group, head=head: self.tip_head(group, head)))
        lowest = self.draw_names(p, group, grown, much)
        used = group.tally.used(self.t)
        x, y = box.center().x(), max(box.bottom() + 24, lowest + 18)
        p.setOpacity(much if group.key == self.near else much * self.inside(QPointF(x, y), 30.0))
        lit = group.key in (self.picked, self.hover)
        say(p, x, y, group.name, 15, INK if group.team or group.place or lit else SOFT,
            SEMI if group.team or group.place else NORMAL, MIDDLE)
        say(p, x, y + 16, human(used), 13, mixed(group.tint, INK, 0.25).name(), side=MIDDLE)
        p.setOpacity(1.0)

    def place_names(self, group: Group) -> tuple[list[tuple[Head, str, int]], float]:
        """Which heads are named, in what words and on which side (beside()), and where the lowest name ends: where
        no head, no line and no other name is; none where there is no clear spot. With every head as large as at the
        end, so a name does not come and go as they grow; kept until it looks from elsewhere."""
        stamp = (self.cam, self.picked, self.near)
        if (kept := self.named.get(group.key)) is not None and kept[0] == stamp:
            return kept[1]
        s, close = self.cam[2], group.key == self.near
        ends = [(head, self.spot(group.x + head.x, group.y + head.y), max(faces.TINY + 0.2, head.r * s)) for head in group.heads]
        lead, at, r = next((e for e in ends if e[0].lead), ends[0])
        lines = [(at, to) for head, to, _ in ends if head is not lead] if group.team else []
        solid = [(q, k) for _, q, k in ends]
        if lead.lead:  # its antenna
            solid.append((QPointF(at.x() - 0.3 * r, at.y() - 1.25 * r), 0.36 * r))
        x0, y0, x1, y1 = group.box
        room = QRectF(self.spot(group.x + x0, group.y + y0), self.spot(group.x + x1, group.y + y1))
        room = room.adjusted(-MARGIN, -MARGIN, MARGIN, TITLE)  # past it another team may stand
        out: list[tuple[Head, str, int]] = []
        taken: list[QRectF] = []
        for head, at, r in sorted(ends, key=lambda e: (e[0].key != self.picked, -e[2])):
            if head.lead or not (group.team or close) or r < 8 and not close and head.key != self.picked:
                continue
            words = cut(head.name if group.team or group.place else head.project or head.name, 110, 12)
            for side in range(SIDES):
                name = beside(at, r + (5.0 if head.key == self.picked else 0.0), wide(words, 12), side)
                if ((close or room.contains(name)) and not any(name.intersects(other) for other in taken)
                        and not any(touches(name, q, k) for q, k in solid)
                        and not any(crosses(name.adjusted(-2, 0, 2, 0), *line) for line in lines)):
                    taken.append(name)
                    out.append((head, words, side))
                    break
        placed = out, max((name.bottom() for name in taken), default=-math.inf)
        self.named[group.key] = stamp, placed
        return placed

    def draw_names(self, p: QPainter, group: Group, grown: list[tuple[Head, QPointF, float]], much: float) -> float:
        """The heads' names, each beside its head as large as it is now; returns where the lowest ends."""
        names, lowest = self.place_names(group)
        now = {head.key: (at, r) for head, at, r in grown}
        for head, words, side in names:
            at, r = now[head.key]
            if not r:
                continue
            picked = head.key == self.picked
            name = beside(at, r + (5.0 if picked else 0.0), wide(words, 12), side)
            if group.key != self.near:
                p.setOpacity(much * self.inside(at, r))
            say(p, name.left(), name.bottom() - 3, words, 12, INK if picked else SOFT)
        return lowest

    # --- the right side ------------------------------------------------------------------------------------

    def draw_side(self, p: QPainter, whole: Facts) -> None:
        """The facts of what is picked, else of everything, as they stood then."""
        x, right = self.width() - EDGE - SIDE, self.width() - EDGE
        bottom = self.height() - FOOT + 6
        found = self.story.find(self.picked) if self.picked else None
        y = 24.0
        if found is None:
            facts, tally = whole, self.story.whole
            y = self.draw_teams(p, x, right, y, bottom - LISTS - 90)
        else:
            group, head = found
            tally = head.tally if head else group.tally
            facts = tally.at(self.t)
            shown = head or next((h for h in group.heads if h.lead), group.heads[0])
            state = self.state_of(group, shown)
            at = QPointF(x + 13, y + 1)
            faces.head(p, at, 13, shown.cli, shown.tint, state, lead=shown.lead, seen=13, key=shown.face)
            faces.eyes(p, at, 13, state, seen=13, key=shown.face)
            name, more = (head.name, group.name if group.team or group.place else head.project) if head else (group.name, "")
            more = more if more != name else ""
            room = SIDE - 40 - (wide(more, 14) + 10 if more else 0)
            end = say(p, x + 36, y + 6, name, 18, INK, SEMI, room=max(90.0, room))
            if more:
                say(p, end + 8, y + 6, more, 14, DIM, room=right - end - 8)
            inside = "the team" if group.team else "the project" if group.place and group.key != "more" else ""
            of = group.tally.used(self.t) if head and inside else whole.tokens
            say(p, x - 2, y + 56, human(facts.tokens), 36, INK, LIGHT)
            share = 100 * facts.tokens / of if of else 0
            part = f"{share:.0f}%" if share >= 1 or not share else "under 1%"
            say(p, x, y + 76, f"tokens, {part} of {inside if head and inside else 'all'}", 13, DIM)
            self.spots.append(Spot(QRectF(x, y + 22, SIDE, 58), tip=lambda n=facts.tokens: f"{n:,} tokens"))
            y += 102
            link = (("show in the list", "list", "Close the stats and show it (Enter)") if head is not None and head.session else
                    ("this project alone", "project/" + group.key.removeprefix("at/"), "Every page counts this project alone")
                    if head is None and group.place and group.key.startswith("at/") else
                    ("this project alone", "project/" + head.key.removeprefix("at/"), "Every page counts this project alone")
                    if head is not None and head.key.startswith("at/") else None)
            if link is not None:
                words, key, tip = link
                w = wide(words, 13)
                lit = self.hover == key
                say(p, right, y - 26, words, 13, INK if lit else SOFT, side=RIGHT)
                hair(p, right - w, y - 22.5, right, y - 22.5, SOFT if lit else "#4b4e56")
                self.spots.append(Spot(QRectF(right - w - 6, y - 40, w + 12, 22), key, lambda tip=tip: tip))
            rows = [("at work", duration(facts.seconds)), ("sessions", f"{facts.sessions:,}"), ("days", f"{facts.days:,}")]
            if head is None and group.team:
                rows.insert(0, ("members", f"{sum(h.tally.tokens.at(self.t) > 0 for h in group.heads)}"))
            for a, b in rows:
                say(p, x, y, a, 13, DIM)
                say(p, right, y, b, 13, SOFT, side=RIGHT)
                y += ROW
            y += 14
            if head is None:
                y = self.draw_heads(p, group, x, right, y, bottom - LISTS)
        self.draw_lists(p, facts, tally is self.story.whole, x, right, y, bottom)

    def block(self, p: QPainter, x: float, right: float, y: float, bottom: float, title: str,
              rows: list[tuple[str, str, str, Callable[[], str] | None]], tints: list[str] | None = None) -> float:
        """A titled list, as many of its rows as there is room for: (words, amount, what a click picks, its tip)."""
        room = int((bottom - y - 22) // ROW)
        if not rows or room < min(2, len(rows)):  # a title over "and 4 more" says nothing
            return y
        say(p, x, y, title, 13, DIM)
        y += 22
        cut_off = len(rows) - room + 1 if len(rows) > room else 0
        for i, (a, b, key, tip) in enumerate(rows[: len(rows) - cut_off]):
            inset = 0.0
            if tints:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(tints[i]))
                p.drawEllipse(QPointF(x + 4, y - 4.5), 4, 4)
                inset = 16.0
            lit = bool(key) and key in (self.hover, self.picked)
            say(p, x + inset, y, a, 13, INK if lit else SOFT, room=SIDE - inset - wide(b, 13) - 14)
            say(p, right, y, b, 13, INK, side=RIGHT)
            if key or tip:
                self.spots.append(Spot(QRectF(x - 6, y - 14, SIDE + 12, ROW), key, tip))
            y += ROW
        if cut_off:
            say(p, x, y, f"and {cut_off} more", 13, DIM)
            y += ROW
        return y + 14

    def draw_teams(self, p: QPainter, x: float, right: float, y: float, bottom: float) -> float:
        rows = sorted(((g, g.tally.used(self.t)) for g in self.story.groups), key=lambda row: (not (row[0].team or row[0].place), row[0].key == "more", -row[1]))
        rows = [row for row in rows if row[1]]
        lines = [(g.name, human(n), g.key, lambda g=g: self.tip_group(g)) for g, n in rows]
        tints = [g.tint for g, _ in rows]
        rest = self.story.whole.used(self.t) - sum(n for _, n in rows) if self.story.nameless else 0
        if rest > len(rows):  # less is what rounding each of them left
            lines.append((self.story.rest, human(rest), "", lambda: "\n".join(filter(None, (f"{rest:,} tokens", self.story.note)))))
            tints.append(FADED)
        places = any(g.place for g, _ in rows)
        return self.block(p, x, right, y, bottom, "Projects" if places else "Teams" if any(g.team for g, _ in rows) else "Sessions", lines, tints)

    def draw_heads(self, p: QPainter, group: Group, x: float, right: float, y: float, bottom: float) -> float:
        rows = sorted(((h, h.tally.used(self.t)) for h in group.heads), key=lambda row: -row[1])
        return self.block(p, x, right, y, bottom, "Members" if group.team else "Projects" if group.key == "more" else "Sessions",
                          [(h.name, human(n), h.key, lambda h=h: self.tip_head(group, h)) for h, n in rows if n])

    def draw_lists(self, p: QPainter, facts: Facts, whole: bool, x: float, right: float, y: float, bottom: float) -> None:
        if (whole or len(facts.projects) > 1) and not any(group.place for group in self.story.groups):
            y = self.block(p, x, right, y, max(y + 22 + 3 * ROW, bottom - LISTS) if whole else bottom - LISTS, "Projects", [
                (name, human(n), f"project/{key}", lambda n=n: f"{n:,} tokens\nA click counts this project alone")
                for key, name, n in facts.projects])
        models = [(name, f"{100 * share:.0f}%", "", None) for name, share in facts.models[:2] if share >= 0.005]
        tools = [(name, f"{n:,}", "", lambda n=n: count(n, "call")) for name, n in facts.tools[: 4 - len(models)]]
        y = self.block(p, x, right, y, bottom, "Models and tools", models + tools)
        high = []
        if facts.longest is not None:
            index, seconds = facts.longest
            high.append(("longest day", f"{self.story.day(index):%a %d %b}, {duration(seconds)}", "", None))
        if facts.streak > 1:
            high.append(("days in a row", f"{facts.streak}", "", None))
        if facts.busiest is not None:
            high.append(("busiest hour", f"{WEEKDAYS[facts.busiest[0]]} {facts.busiest[1]:02d}:00", "", None))
        if facts.cache and facts.tokens:
            high.append(("read from the cache", f"{100 * facts.cache / facts.tokens:.0f}%", "",
                         lambda: f"{facts.cache:,} tokens"))
        self.block(p, x, right, y, bottom, "Worth remembering", high)

    # --- the days --------------------------------------------------------------------------------------------

    def day_x(self, t: float) -> float:
        at = self.track()
        return at.left() + at.width() * (t - self.story.start * DAY) / ((self.story.days - self.story.start) * DAY)

    def bars_of(self, lit: bool) -> QPixmap:
        """Every day's bars, kept: full, or stepped back for the days to come."""
        at, ratio = self.track(), self.devicePixelRatioF()
        if lit not in self.bars or self.bars[lit].devicePixelRatio() != ratio:
            out = QPixmap(int(at.width() * ratio) + 1, int(at.height() * ratio) + 1)
            out.setDevicePixelRatio(ratio)
            out.fill(Qt.GlobalColor.transparent)
            each = at.width() / (self.story.days - self.story.start)
            gap = 2.0 if each > 14 else 1.0 if each > 4 else 0.0
            peak = max((sum(n for *_, n in day) for day in self.story.bars), default=0) or 1
            p = QPainter(out)
            for i, day in enumerate(self.story.bars[self.story.start:]):
                y = at.height()
                for _, tint, n in day:
                    tall = n / peak * at.height()
                    ink = QColor(tint) if lit else mixed(tint, look.GROUND, 0.72)
                    p.fillRect(QRectF(i * each + gap / 2, y - tall, max(1.0, each - gap), max(1.0, tall - (tall > 3))), ink)
                    y -= tall
            p.end()
            self.bars[lit] = out
        return self.bars[lit]

    def draw_days(self, p: QPainter) -> None:
        story, at = self.story, self.track()
        each = at.width() / (story.days - story.start)
        px = at.right() if self.at_end() else self.day_x(self.t)
        p.drawPixmap(at.topLeft(), self.bars_of(False))
        p.save()
        p.setClipRect(QRectF(at.left(), at.top() - 2, px - at.left(), at.height() + 4))
        p.drawPixmap(at.topLeft(), self.bars_of(True))
        p.restore()
        p.setPen(QPen(QColor("#2c2f36"), 1))
        p.drawLine(QPointF(at.left(), at.bottom() + 0.5), QPointF(at.right(), at.bottom() + 0.5))
        today = min(story.days - 1, max(story.start, math.ceil(self.t / DAY - 1e-9) - 1))
        shape = "%a %d" if story.days - story.start <= 31 and each > 44 else "%d %b"
        every = max(1, math.ceil((wide(f"{story.first:{shape}}", 12) + 14) / each))
        last = story.days - 1
        own = at.left() + (today - story.start + 0.5) * each
        words = f"{story.day(today):{shape}}"
        half = wide(words, 12, SEMI) / 2
        own = max(at.left() + half, min(at.right() - half, own))
        for i in range(last, story.start - 1, -every):
            x = at.left() + (i - story.start + 0.5) * each
            other = f"{story.day(i):{shape}}"
            if i != today and abs(x - own) > half + wide(other, 12) / 2 + 6:
                x = min(x, at.right() - wide(other, 12) / 2)
                say(p, x, at.bottom() + 18, other, 12, DIM, side=MIDDLE)
        say(p, own, at.bottom() + 18, words, 12, INK, SEMI, MIDDLE)
        p.setPen(QPen(QColor("#ffffff"), 1))
        p.drawLine(QPointF(px, at.top() - 8), QPointF(px, at.bottom() + 4))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#ffffff"))
        p.drawEllipse(QPointF(px, at.top() - 10), 4.5, 4.5)
        if not self.at_end():
            hour = int(self.t % DAY)
            words = f"{story.day(int(self.t // DAY)):%a %d %b}, {hour:02d}:00"
            w = wide(words, 12)
            say(p, max(at.left(), min(at.right() - w, px - w / 2)), at.top() - 19, words, 12, SOFT)
        elif story.note:
            say(p, at.left(), at.top() - 19, story.note, 12, DIM, room=at.width())
        button = self.button()
        p.setPen(QPen(QColor("#8a8f99" if self.hover == "play" else "#4b4e56"), 1.2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(button)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(INK))
        x, y = button.center().x(), button.center().y()
        if self.playing:
            p.drawRect(QRectF(x - 6, y - 7, 4, 14))
            p.drawRect(QRectF(x + 2, y - 7, 4, 14))
        else:
            arrow = QPainterPath(QPointF(x - 5, y - 8))
            arrow.lineTo(x + 8, y)
            arrow.lineTo(x - 5, y + 8)
            arrow.closeSubpath()
            p.drawPath(arrow)
        self.spots.append(Spot(button, "play", lambda: ("Pause" if self.playing else "Play the period") + " (Space)"))

    # --- the exact numbers ------------------------------------------------------------------------------------

    def tip_of(self, name: str, tally: Tally) -> str:
        facts = tally.at(self.t)
        return (f"{name}\n{facts.tokens:,} tokens\n{duration(facts.seconds)} at work\n"
                f"{count(facts.sessions, 'session')}, {count(facts.days, 'day')}")

    def tip_head(self, group: Group, head: Head) -> str:
        more = f" · {group.name}" if group.team else f" · {head.project}" if head.project not in ("", head.name) else ""
        return self.tip_of(head.name + more, head.tally)

    def tip_group(self, group: Group) -> str:
        return self.tip_of(group.name, group.tally)

    def tip_day(self, index: int) -> str:
        story = self.story
        day = story.bars[index]
        seconds = story.whole.day_seconds(story.end)[index] if index * DAY < story.end else 0
        lines = [f"{story.day(index):%a %d %b %Y}", f"{sum(n for *_, n in day):,} tokens", f"{duration(seconds)} at work"]
        most = sorted(day, key=lambda row: -row[2])
        lines += [f"{name}: {human(n)}" for name, _, n in most[:6]]
        return "\n".join(lines + ([f"and {len(most) - 6} more"] if len(most) > 6 else []))

    # --- the pointer and the keys -------------------------------------------------------------------------------

    def spot_at(self, at: QPointF) -> Spot | None:
        return next((spot for spot in reversed(self.spots) if spot.holds(at)), None)

    def on_track(self, at: QPointF) -> bool:
        box = self.track()
        return self.story is not None and box.adjusted(-6, -18, 6, 26).contains(at)

    def scrub(self, x: float) -> None:
        at = self.track()
        start = self.story.start
        self.go((start + clamp((x - at.left()) / at.width()) * (self.story.days - start)) * DAY)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton or self.story is None:
            return super().mousePressEvent(event)
        at = event.position()
        if self.on_track(at):
            self.stop()
            self.dragging = True
            self.scrub(at.x())
            return None
        spot = self.spot_at(at)
        if spot is not None and spot.key == "play":
            self.toggle()
        elif spot is not None and spot.key == "list":
            self.show_session()
        elif spot is not None and spot.key.startswith("project/"):
            self.picked_project.emit(spot.key.removeprefix("project/"))
        elif spot is not None and spot.key:
            self.pick("" if spot.key == self.picked else spot.key)
        elif self.stage().contains(at):
            self.pick("")
        return None

    def show_session(self) -> bool:
        found = self.story.find(self.picked) if self.story and self.picked else None
        if found is None or found[1] is None or not found[1].session:
            return False
        self.picked_session.emit(found[1].session)
        return True

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        """On a head: its session in the list (the first click has picked it)."""
        spot = self.spot_at(event.position())
        if event.button() == Qt.MouseButton.LeftButton and spot is not None and self.story is not None \
                and (found := self.story.find(spot.key)) is not None and found[1] is not None:
            self.picked = spot.key
            self.show_session()
        else:
            self.mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        at = event.position()
        if self.dragging:
            self.scrub(at.x())
            return
        tip, key = "", ""
        if self.on_track(at):
            box = self.track()
            start, days = self.story.start, self.story.days
            tip = self.tip_day(min(days - 1, max(start, start + int((at.x() - box.left()) / box.width() * (days - start)))))
            key = "days"
        elif (spot := self.spot_at(at)) is not None:
            key, tip = spot.key, spot.tip() if spot.tip else ""
        self.setCursor(Qt.CursorShape.PointingHandCursor if key else Qt.CursorShape.ArrowCursor)
        if key != self.hover:
            self.hover = key
            self.update()
        self.tell(event.globalPosition().toPoint(), tip)

    def tell(self, at: QPoint, tip: str) -> None:
        if tip:
            first, *rest = escape(tip).split("\n")
            QToolTip.showText(at, "<br>".join([f"<b>{first}</b>" if rest else first, *rest]), self)
        else:
            QToolTip.hideText()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        self.dragging = False

    def leaveEvent(self, event: QEvent) -> None:
        if self.hover:
            self.hover = ""
            self.update()

    def take_key(self, event: QKeyEvent) -> bool:
        """Its own keys: Space plays and pauses, the arrows step a day, Home and End, Enter shows the one
        picked in the list, Esc is one step out."""
        key = event.key()
        if self.story is None or event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier:
            return False
        if key == Qt.Key.Key_Space:
            if not event.isAutoRepeat():
                self.toggle()
        elif key in (Qt.Key.Key_Left, Qt.Key.Key_Right):
            self.step(1 if key == Qt.Key.Key_Right else -1)
        elif key in (Qt.Key.Key_Home, Qt.Key.Key_End):
            self.stop()
            self.go(0.0 if key == Qt.Key.Key_Home else math.inf)
        elif key == Qt.Key.Key_Escape:
            return self.back()
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            return self.show_session()
        else:
            return False
        return True

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if not self.take_key(event):
            super().keyPressEvent(event)
