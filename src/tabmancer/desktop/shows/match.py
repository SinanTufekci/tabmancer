"""The Match: the week as the highlights of a game, this week against the one before it, and the score is tokens. The
line-up; the two who said the most to each other pass and pass; the lights go out with a restart and those who came back
run on again; the longest run; then all the days, seen from above: the ball goes as far as the week got, and on the day
it was past the week before it is in. The cup, and full time.

A goal is shown on a day only where the story knows the day: the one the score went by, and a run of someone who worked
on one day alone. The others are highlights, without a day. A week with none before it plays against the clock, and its
goal is its best day."""

from __future__ import annotations

import math
from bisect import bisect_left
from collections.abc import Callable
from dataclasses import dataclass
from itertools import accumulate

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QPainter, QPen

from ...tokens import human
from ...wrapstory import DAYS, MONTH, MONTHS, Step, Story, clock, dates
from . import POST, STAGE, TALL
from . import matchkit as kit
from .cardkit import (
    CREAM,
    Who,
    arc,
    bit,
    box,
    cheer,
    ease,
    fall,
    held,
    lines,
    mix,
    out,
    over,
    part,
    pix,
    puffs,
    said_wide,
    say,
    stand,
    tone,
    up,
    walk,
    wide,
)
from .matchkit import GOLD, INK, NIGHT, PALE, STEEL, THEM, US, Clock, Player, crowd, hop, pitch, player
from .tapekit import cut

W, H = STAGE
CUT = 0.34  # seconds till the bars that cross the picture cover it all; then the next scene begins
FOOT = 610.0  # where the players nearest to us stand
FIELD = QRectF(150, 150, 1000, 452)  # the pitch from above
PASSES = 26  # at most, however many messages they were
HOP = 0.44  # seconds from one day to the next
BY = (3, 5, 1, 4, 2, 6, 0)  # which of seven lines over the pitch each day is on: none over another, however near


@dataclass(frozen=True)
class Scene:
    name: str
    start: float
    stop: float
    draw: Callable[[QPainter, float, float], None]  # seconds since it began, and now


def lasted(seconds: float) -> str:
    """3H 01M, or 40 MIN: 40M would be taken for tokens."""
    return clock(seconds).upper() if round(seconds / 60) >= 60 else f"{round(seconds / 60)} MIN"


class Match:
    stops: tuple[float, ...]

    def __init__(self, story: Story) -> None:
        if len(story.steps) not in (4, 7):
            raise ValueError(f"no season of {len(story.steps)} days")
        self.story, self.month = story, story.period == MONTH
        self.who = tuple(Who(f.cli, f.tint, f.lead, f.key or f"{k}") for k, f in enumerate(story.cast))
        self.names = tuple(story.called(f) for f in story.cast)
        self.word = "month" if self.month else "week"
        self.before = story.before or 0
        self.rivals: tuple[Player, ...] = tuple(
            Who(cli, THEM, False, f"before{k}") if self.before else Clock(f"{k}") for k, cli in enumerate(("claude", "agy", "codex", "claude", "codex")))
        self.sides = (f"THIS {self.word}".upper(), f"LAST {self.word}".upper() if self.before else "THE CLOCK")
        self.sums = tuple(accumulate(step.tokens for step in story.steps))
        self.won = self._won()
        self.stars = tuple(self._star(k) for k in range(len(story.steps)))
        self.text = self._text()
        self.guards = self._guards()
        self.cup = not self.before or not story.tokens or (story.tokens > self.before and human(story.tokens) != human(self.before))
        self.lights = [k for k, one in enumerate(story.cast) if one.back][:min(6, story.back)]
        self.scenes = self._scenes()
        self.stops = tuple(scene.stop for scene in self.scenes)
        self._starts = [scene.start for scene in self.scenes]

    def _named(self, k: int, size: float, most: float) -> str:
        """The name, cut where it would be longer than that; nothing while names are off."""
        return cut(self.names[k], lambda text: said_wide(text, size), most)

    # -- what happened ---------------------------------------------------------------------------------------------------

    def _won(self) -> int | None:
        """The day (or the week) it went past the one before; with none before it, the best one. None: it did not."""
        if not self.story.tokens or not self.sums[-1]:
            return None
        if not self.before:
            return self.story.best
        return next((k for k, all_ in enumerate(self.sums) if all_ > self.before), None)

    def _star(self, k: int) -> int | None:
        """Who did most on that day."""
        did = [(one.steps[k], -n) for n, one in enumerate(self.story.cast) if k < len(one.steps) and one.steps[k] > 0]
        return -max(did)[1] if did else None

    def _day(self, k: int) -> str:
        """FRI, or WEEK 3 of a month."""
        return f"WEEK {k + 1}" if self.month else DAYS[self.story.steps[k].first.weekday()][:3].upper()

    def _spoken(self, k: int) -> str:
        """Friday, or the week of 4 Dec."""
        step: Step = self.story.steps[k]
        return f"the week of {step.first.day} {MONTHS[step.first.month - 1]}" if self.month else DAYS[step.first.weekday()]

    def _ran_on(self) -> str:
        """The day of the longest run, where whoever ran it worked on one day alone; else nothing."""
        by = self.story.longest_by
        days = [] if by is None else [k for k, n in enumerate(self.story.cast[by].steps) if n]
        return self._day(days[0]) if len(days) == 1 else ""

    def _text(self) -> str:
        """The figures along the boards."""
        s = self.story

        def many(n: int, what: str) -> str:
            return f"{n:,} {what}{'' if n == 1 else 'S'}"

        facts = [many(s.sessions, "SESSION")]
        facts += [f"{s.at_once} AT ONCE"] if s.at_once > 1 else []
        facts += [f"{lasted(s.seconds)} AT WORK"] if s.seconds >= 60 else []
        facts += [many(s.between, "MESSAGE") + " BETWEEN THEM"] if s.between else []
        facts += [many(s.calls, "TOOL CALL")] if s.calls else []
        while wide("   ".join([*facts, ""]), 4) < W:  # few of them: said again, so that no gap runs by
            facts += facts
        return "   ".join([*facts, ""])

    def _result(self) -> str:
        """What the score comes to."""
        s, last = self.story, self.sides[1].lower()
        if not s.tokens:
            return f"{s.sessions:,} session{'' if s.sessions == 1 else 's'} played"
        if not self.before:
            return f"Next {self.word} plays against this"
        if human(s.tokens) == human(self.before):
            return f"A draw with {last}"
        if s.tokens > self.before:
            return f"{human(s.tokens - self.before)} tokens ahead of {last}"
        return f"{human(self.before - s.tokens)} tokens short of {last}. There is a rematch"

    # -- the film --------------------------------------------------------------------------------------------------------

    def _scenes(self) -> tuple[Scene, ...]:
        s, scenes = self.story, []

        def scene(name: str, long: float, draw: Callable[[QPainter, float, float], None]) -> None:
            start = scenes[-1].stop if scenes else 0.0
            scenes.append(Scene(name, start, start + long + (CUT if scenes else 0.0), draw))

        scene("kick-off", 3.3, self._kick_off)
        self.eleven = kit.places(rows := kit.rows_of(min(11, len(self.who))), QRectF(270, 116, 930, 540))
        self.formation = "-".join(str(n) for n in rows[1:])
        if self.who:
            scene("line-up", 1.7 + 0.12 * len(self.eleven), self._line_up)
        if s.pair and s.pair[2] > 1:
            scene("passes", 5.0, self._passes)
        if s.back:
            scene("back", 4.2, self._back)
        if s.longest >= 60 and s.longest_by is not None:
            scene("run", 4.9, self._run)
        if self.sums[-1]:
            self.kicked = 0.7 + HOP * (len(s.steps) if self.won is None else self.won + 1)
            left = 0 if self.won is None else len(s.steps) - 1 - self.won
            scene("days", self.kicked + 1.6 + 0.3 * left, self._days)
            if self.won is not None and self.stars[self.won] is not None:
                scene("replay", 2.7, self._replay)
        scene("full time", 3.3, self._full_time)
        self.numbers = {name: k + 1 for k, name in enumerate(one.name for one in scenes if one.name in ("passes", "back", "run"))}
        return tuple(scenes)

    def _tag(self, p: QPainter, name: str, t: float, day: str = "") -> None:
        kit.tag(p, f"HIGHLIGHT {self.numbers[name]}", part(t, 0.1, 0.5), day)

    def paint(self, p: QPainter, at: float, now: float) -> None:
        at = max(0.0, min(at, self.stops[-1]))
        k = max(0, bisect_left(self._starts, at) - 1)
        scene, t = self.scenes[k], at - self._starts[k]
        with held(p):
            if k and t < CUT:
                before = self.scenes[k - 1]
                before.draw(p, before.stop - before.start - (CUT if k > 1 else 0.0), now)
            else:
                scene.draw(p, t - (CUT if k else 0.0), now)
        if k:
            kit.wipe(p, t / (2 * CUT), W, H)

    # .. the lights, the board, the whistle

    def _kick_off(self, p: QPainter, t: float, now: float) -> None:
        on = part(t, 0.35, 0.42), part(t, 0.75, 0.82)
        light = sum(on) / 2
        crowd(p, now, W, 0.25 + 0.6 * part(t, 2.4, 2.7), 0, 60)
        pitch(p, W, H, self.text, now, 0, 400)
        box(p, 0, 400, W, 320, tone(NIGHT, 170 * (1 - light)))
        box(p, 0, 0, W, 400, tone(NIGHT, 150 * (1 - light)))
        self._circle(p, 640, 590)
        for x, lit, since in ((80, on[0], t - 0.35), (1200, on[1], t - 0.75)):
            kit.mast(p, x, 0 if 0.06 < since < 0.12 else lit)
        with held(p):  # the board comes down on its chains
            p.translate(0, -420 * (fall(t - 0.95, 0.3) if t > 0.95 else 1.0))
            self._board(p, 640, 0, t)
        kit.ball(p, 640, 598, 0, 5, 606)
        blow = arc((t - 2.45) / 0.4)
        here = stand(now, turn=-26)
        if t < 0.9:
            here = walk(now, -1)
        elif t > 2.3:
            here = stand(now, turn=-26, squash=1 - 0.06 * blow, right=up(0))
        x = 780 + 240 * (1 - part(t, 0, 0.9))
        bit(p, x, 612, 3.0, here)
        box(p, x - 76, 556, 18, 13, GOLD)  # its whistle
        box(p, x - 62, 556, 14, 6, GOLD)
        if blow > 0:
            for k in range(3):
                box(p, x - 104 - 22 * k * (k == 1) - 16 * blow, 536 + 22 * k, 16, 6, CREAM)

    def _circle(self, p: QPainter, x: float, y: float) -> None:
        with held(p):
            p.translate(x, y)
            p.scale(1, 0.285)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(tone(kit.LINE), 5))
            p.drawEllipse(QRectF(-260, -260, 520, 520))
        box(p, x - 3, 418, 6, 302, kit.LINE)

    def _board(self, p: QPainter, x: float, y: float, t: float) -> None:
        for side in (-1, 1):
            box(p, x + side * 306 - 4, y - 60, 8, 120, "#565f8c")
        box(p, x - 410, y + 56, 820, 274, STEEL)
        box(p, x - 400, y + 66, 800, 254, INK)
        pix(p, x, y + 92, f"MATCH OF THE {self.word.upper()}", 7, GOLD, "c", most=740)
        for left, name, ground in ((-230, self.sides[0], US), (230, self.sides[1], THEM)):
            u = t - (1.45 if left < 0 else 1.65)
            if u > 0:
                k = 1 + 0.8 * max(0.0, 1 - u / 0.12)
                box(p, x + left - 150, y + 168, 300, 60, ground)
                pix(p, x + left, y + 198 - 16 * k, name, 4.4 * k, INK, "c")
        if t > 1.85:
            pix(p, x, y + 184, "V", 5, CREAM, "c")
        if t > 2.0:
            say(p, x, y + 288, dates(self.story), 30, CREAM, "c", most=740)

    # .. who plays

    def _line_up(self, p: QPainter, t: float, now: float) -> None:
        kit.above(p, W, H, QRectF(196, 96, 1030, 568))
        n, s = len(self.eleven), self.story
        for i in range(n - 1, -1, -1):  # from their own goal on, so that who did most comes last
            x, y = self.eleven[i]
            u = t - 0.3 - 0.12 * (n - 1 - i)
            if u < -0.25:
                continue
            r = 36 if s.cast[i].lead else 35
            y -= 5 if s.cast[i].lead else 14  # its cap wants room under the words of who is over it
            box(p, x - r * 0.8, y + r - 2, r * 1.6, 8, tone(kit.SHADE, 150))
            kit.head(p, x, y - 300 * fall(u + 0.25, 0.25), r, self.who[i], now, glad=ease((t - 0.4 - 0.12 * n) / 0.2) if i < 3 else 0,
                     turn=5 * math.sin(now * 3 + i))
            puffs(p, x, y + r, r, u / 0.4, "#bfe3c4", 4)
            if u > 0.1:
                self._label(p, x, y + r + 22, i)
        box(p, 0, 0, 176, H, INK)
        box(p, 176, 0, 6, H, US)
        pix(p, 88, 40, "LINE", 6, GOLD, "c")
        pix(p, 88, 92, "-UP", 6, GOLD, "c")
        if len(self.formation) > 1:
            pix(p, 88, 160, self.formation, 4, CREAM, "c", most=150)
        bench = self.who[n:n + 3]
        if bench:
            say(p, 88, 246, "On the bench", 19, PALE, "c")
        for k, one in enumerate(bench):
            u = t - 1.2 - 0.15 * k
            if u > 0:
                rests = k == 1
                kit.head(p, 88, 304 + 78 * k + 12 * (1 - over(min(1.0, u / 0.25))), 27, one, now, "idle" if rests else "working",
                         gaze=(0, 0) if rests else (1, 0))
        if (more := s.sessions - n - len(bench)) > 0 and bench:
            say(p, 88, 536, f"and {more:,} more", 19, PALE, "c", most=150)
        if s.yours:
            say(p, 88, 590, "The coach: you", 19, GOLD, "c", most=156)
            say(p, 88, 616, f"{s.yours:,} message{'' if s.yours == 1 else 's'}", 19, CREAM, "c", most=156)
        say(p, 88, 672, f"{s.sessions:,} played", 21, CREAM, "c", most=156)

    def _label(self, p: QPainter, x: float, y: float, i: int) -> None:
        """Under a player: the name, where names are shown, else what it did."""
        tokens = self.story.cast[i].tokens
        say(p, x, y, self._named(i, 20, 210) or (human(tokens) if tokens else f"No. {i + 1}"), 20, CREAM, "c")

    # .. the two who talked most

    def _passes(self, p: QPainter, t: float, now: float) -> None:
        a, b, many = self.story.pair or (0, 0, 0)
        shot, foot = 2.55, FOOT
        cam = 520 * ease(t / 2.9)
        hit = t - shot - 0.40
        mad = ease((hit - 0.02) / 0.15)
        glad = mad * (1 - 0.5 * part(t, 4.2, 5.0))
        crowd(p, now, W, 0.15 + 0.85 * glad, cam)
        pitch(p, W, H, self.text, now, cam, 330, part(t, shot, shot + 0.4) * (1 - part(t, 4.4, 4.9)))
        gx = 1530 - cam
        kit.goal(p, gx, 560, hit, 120)
        shown = min(many, PASSES)
        u = part(t, 0.15, 2.45)
        done = shown * u ** 1.55
        k, f = int(done), done % 1
        ax, bx, jump = 270 + 130 * ease(t / 2.6), 640 + 110 * ease(t / 2.6), 34 * abs(math.sin(now * 7)) * glad
        looks = 1 if k % 2 else -1
        waits = t < shot
        for i, (x, y) in enumerate(((860 + 30 * math.sin(now), 440), (560, 690))):  # they only turn their heads after it
            player(p, x, y, 36, self.rivals[i], now, run=0.4 if waits else 0, turn=8 * looks if waits else 0, gaze=(looks * 0.9, 0.2) if waits else (1, 0),
                   state="working" if waits else "idle")
        leaps = arc((t - shot - 0.16) / 0.5)
        player(p, gx - 40, 566, 38, self.rivals[2], now, run=0.5 if waits else 0, high=60 * leaps, turn=-30 * leaps, gaze=(-1, 0))
        run = 1.0 if t < 2.5 else 0.0
        player(p, bx, foot - 30, 44, self.who[b], now, run=run, high=jump * 0.8, glad=mad, gaze=(-1 if waits else 1, 0))
        player(p, ax, foot, 46, self.who[a], now, run=run, high=jump, glad=mad, gaze=(1, 0))
        if waits:
            ends = (ax + 44, foot - 14), (bx - 44, foot - 40)
            (x0, y0), (x1, y1) = ends if k % 2 == 0 else ends[::-1]
            x, y = mix(x0, x1, f), mix(y0, y1, f) - 46 * arc(f) * (1 - u * 0.6)
        else:
            v = part(t, shot, shot + 0.40)
            x, y = mix(bx + 46, gx + 78, v), mix(foot - 40, 440, out(v)) - 30 * arc(v)
            if hit > 0:
                x += 26 * math.exp(-hit * 4) * math.cos(hit * 14)
                y = min(548.0, 440 + 588 * hit * hit)
        kit.ball(p, x, y, min(t, shot + 0.7) * 9, 5.4, foot - 30)
        names = self._named(a, 24, 220), self._named(b, 24, 220)
        words = f"messages between {names[0]} and {names[1]}" if all(names) else "messages between these two"
        told = many if u >= 1 else round(many * u ** 1.55)
        self._plate(p, t, hit, f"{told:,}", words, 1 - f if waits else 0)
        kit.shout(p, hit, W)
        self._tag(p, "passes", t)

    def _plate(self, p: QPainter, t: float, hit: float, number: str, words: str, swell: float = 0.0) -> None:
        """What is counted, over the crowd: it makes room for the shout and comes down again."""
        away = ease((hit + 0.12) / 0.2) if hit < kit.SHOUT - 0.05 else fall(hit - kit.SHOUT + 0.05, 0.28)
        if away < 1:
            with held(p):
                p.translate(0, -330 * away - 330 * (1 - out(part(t, 0, 0.35))))
                kit.plate(p, 640, 112, number, words, most=800, swell=swell)

    # .. those who came back

    def _back(self, p: QPainter, t: float, now: float) -> None:
        """A restart: the lights go out, Bit finds the switch, and they run on again. Else they come on from the side."""
        s, dark = self.story, self.story.restart
        lit = 1.0 - part(t, 0.5, 0.55) + part(t, 1.95, 2.0) if dark else 1.0
        if dark and (0.62 < t < 0.68 or 2.05 < t < 2.1):
            lit = 1 - lit
        since = t - (2.15 if dark else 0.9)
        mad = 0.1 + 0.7 * ease((since - 0.5) / 0.4)
        crowd(p, now, W, mad * lit, 0, 0)
        pitch(p, W, H, self.text, now, 0, 330, 1 - lit)
        box(p, 0, 0, W, H, tone("#080b18", 215 * (1 - lit)))
        kit.mast(p, 96, lit, 84)
        kit.mast(p, 1184, lit, 84)
        self._comes_back(p, since, now)
        if dark:
            box(p, 176, 420, 74, 110, STEEL)  # the switch
            box(p, 186, 430, 54, 90, INK)
            down = 1 - part(t, 1.88, 1.96)
            box(p, 206, 440 + 44 * down, 14, 26, GOLD if lit > 0.5 else kit.RED)
            box(p, 205, 530, 16, 90, STEEL)
            if t < 1.45:
                x = 560 - 230 * part(t, 0.7, 1.45)
                here = walk(now, -1) if t > 0.7 else stand(now, turn=-20)
            else:
                x, here = 330, stand(now, turn=-30, right=up(0)) if t < 2.4 else cheer(now)
            bit(p, x, 640, 3.0, here)
        else:
            bit(p, 300, 640, 3.0, stand(now, turn=24, left=up(0), right=up(0)))
            box(p, 220, 392, 160, 84, INK)  # the board of who comes on
            pix(p, 300, 412, f"+{s.back}", 6, "#7be08a", "c", most=140)
        if since > 0.55:
            when = s.back_at
            day = "" if when is None else f"{when.day} {MONTHS[when.month - 1]}" if self.month else DAYS[when.weekday()]
            one = "session" if s.back == 1 else "sessions"
            words = f"{one} came back after the restart" if dark else f"{one} opened again"
            with held(p):
                p.translate(0, -330 * fall(since - 0.55, 0.28))
                kit.plate(p, 640, 112, f"{s.back:,}", f"{words}, {day} {when:%H:%M}" if when else words)
        self._tag(p, "back", t)

    def _comes_back(self, p: QPainter, since: float, now: float) -> None:
        n = len(self.lights)
        for i, k in enumerate(self.lights):
            u = part(since, 0.1 * i, 0.1 * i + 0.8)
            if u <= 0:
                continue
            to = 850 + (i - (n - 1) / 2) * min(150.0, 640 / max(1, n))
            glad = ease((u - 0.9) / 0.1)
            player(p, mix(W + 80, to, out(u)), 590 + 34 * (i % 2), 44, self.who[k], now, run=1.0 if u < 0.95 else 0, high=hop(now, i, 26) * glad, glad=glad,
                   gaze=(-1, 0), turn=-6 * (1 - glad))

    # .. the longest run

    def _run(self, p: QPainter, t: float, now: float) -> None:
        s = self.story
        by, shot, foot = s.longest_by or 0, 2.25, FOOT
        cam = 1150 * ease(t / 2.6) + 60
        hit = t - shot - 0.42
        mad = ease(hit / 0.15)
        glad = mad * (1 - 0.5 * part(t, 4.1, 4.9))
        crowd(p, now, W, 0.15 + 0.85 * glad, cam)
        pitch(p, W, H, self.text, now, cam, 330, part(t, shot, shot + 0.4) * (1 - part(t, 4.3, 4.8)))
        gx = 2010 - cam
        kit.goal(p, gx, 560, hit, 150)
        x_of: Callable[[float], float] = lambda at: 320 + 1220 * ease(at / 2.6)
        lx, high = x_of(t) - cam, 0.0
        for i, at in enumerate((0.62, 1.12, 1.62)):  # they slide in, and miss
            d = t - at
            slide = ease((d + 0.32) / 0.3)
            x = x_of(at + 0.08) - cam + 210 * (1 - slide) - 30
            high = max(high, 96 * arc((d + 0.16) / 0.42))
            if x > -80:
                player(p, x, foot + 6, 36, self.rivals[i], now, run=0.8 if slide < 0.05 else 0, turn=-70 * slide, lie=slide,
                       state="working" if d < 0.25 else "idle", gaze=(-1, 0) if d < 0 else (1, 0))
                if 0 < slide < 1:
                    for j in range(4):
                        box(p, x + 40 + 22 * j, foot - 4 - 10 * kit.chance(j + i), 12, 7, "#8fd0a0")
        leaps = arc((t - shot - 0.10) / 0.75)
        player(p, gx - 46 - 26 * leaps, 566, 40, self.rivals[3], now, run=0.5 if t < shot else 0, high=92 * leaps, turn=-64 * leaps,
               gaze=(-1, -0.3) if hit < 0 else (1, 0.2))
        player(p, lx, foot, 48, self.who[by], now, run=1.0 if t < 2.5 else 0, high=high + 40 * abs(math.sin(now * 7)) * glad,
               turn=6 if t < shot else -10 * arc((t - shot) / 0.3), glad=mad, gaze=(1, 0))
        if t < shot:
            x, y = lx + 58 + 10 * math.sin(t * 9), foot - 14 - high * 1.05
        else:
            v = part(t, shot, shot + 0.42)
            x = mix(x_of(shot) - 1150 * ease(shot / 2.6) - 2 + 10 * math.sin(shot * 9), gx + 82, v)
            y = mix(foot - 14, 404, v) - 74 * arc(v)
            if hit > 0:
                x += 28 * math.exp(-hit * 4) * math.cos(hit * 14)
                y = min(548.0, 404 + 560 * hit * hit)
        kit.ball(p, x, y, min(t, shot + 0.8) * 9, 5.4, foot - 20)
        name = self._named(by, 24, 340)
        self._plate(p, t, hit, lasted(60 * round(s.longest / 60 * part(t, 0.1, 2.2))),
                    f"{name} at work without a long pause" if name else "at work without a long pause")
        kit.shout(p, hit, W)
        self._tag(p, "run", t, self._ran_on())

    # .. all the days, from above

    def _at(self, k: int) -> tuple[float, float]:
        """Where the ball is after that day: as far along the pitch as the tokens till then are of last week's."""
        goal = self.before or self.sums[self.won or 0]
        lane = BY[k % 7] if len(self.sums) > 4 else (2, 5, 1, 4)[k]
        return FIELD.x() + 60 + (FIELD.width() - 60) * min(1.0, self.sums[k] / goal), FIELD.y() + 36 + 58 * lane

    def _guards(self) -> list[tuple[float, float]]:
        """Where their two defenders stand: before their goal, on nobody's toes."""
        taken = [self._at(k) for k, step in enumerate(self.story.steps) if step.tokens] if self.sums[-1] else []
        taken = [(min(x, FIELD.right() - 300) if k == self.won else x - 34, y) for k, (x, y) in enumerate(taken)]
        out_: list[tuple[float, float]] = []
        for side in (-1, 1):
            spots = [(FIELD.right() - far, FIELD.center().y() + side * up_) for far in (200, 150, 250, 100, 330) for up_ in (110, 150, 70, 190)]
            out_.append(max(spots, key=lambda at: min([90.0, *(math.dist(at, other) for other in taken)])))
        return out_

    def _days(self, p: QPainter, t: float, now: float) -> None:
        s, n, won = self.story, len(self.sums), self.won
        kit.above(p, W, H, FIELD)
        end = FIELD.right()
        middle = FIELD.center().y()
        hit = t - self.kicked if won is not None else -1.0
        box(p, end + 5, middle - 84, 70, 168, tone(CREAM, 60))  # the goal, its net from above
        for k in range(1, 6):
            box(p, end + 5 + 12 * k, middle - 84, 2, 168, tone(CREAM, 120))
            box(p, end + 5, middle - 84 + 28 * k, 70, 2, tone(CREAM, 120))
        for y in (middle - 90, middle + 84):
            box(p, end + 3, y, 74, 6, "#ffffff")
        saves = 1 if won is not None else 0
        dive = ease((hit + 0.12) / 0.2) * saves
        for i, (x, y) in enumerate(self.guards):
            kit.head(p, x, y + 14 * math.sin(now * 2 + i * 2), 26, self.rivals[i], now, "idle" if hit > 0.3 else "working", gaze=(-1, 0))
        kit.head(p, end - 26, middle + 10 * math.sin(now * 3) * (1 - dive) + 70 * dive, 28, self.rivals[2], now, gaze=(-1, 0) if hit < 0 else (0.6, -0.8), turn=60 * dive)
        spots = [(FIELD.x() + 24, middle), *(self._at(k) for k in range(n))]
        last = n - 1 if won is None else won
        ball = spots[0]
        for k in range(last + 1):
            u = part(t, 0.6 + HOP * k, 0.6 + HOP * (k + 1))
            star = self.stars[k]
            if s.steps[k].tokens and u > 0.05 and not (k == won and k == 0 and star is None):
                x, y = spots[k + 1]
                x = min(x, end - 300) if k == won else x
                here = over(min(1.0, u / 0.5))
                if star is not None:
                    kit.head(p, x - 34, y, 27 * here, self.who[star], now, gaze=(1, 0), glad=ease((hit - 0.1) / 0.2) if hit > 0 else 0,
                             turn=5 * math.sin(now * 3 + k))
                if u > 0.4:
                    pix(p, x - 34, y + (34 if star is not None else -10), self._day(k), 3, CREAM, "c")
                target = (x + 4, y + 10)
                if u >= 0:
                    from_ = ball
                    ball = mix(from_[0], target[0], ease(u)), mix(from_[1], target[1], ease(u)) - 40 * arc(u)
        if hit > -0.1 and won is not None:
            v = part(hit, -0.1, 0.22)
            ball = mix(ball[0], end + 46, v), mix(ball[1], middle - 34, v)
        kit.ball(p, *ball, min(t, self.kicked + 0.3) * 9, 4.2)
        # The score goes on by the days, those after the goal too.
        done = min(last + 1.0, max(0.0, (t - 0.6) / HOP))
        if won is not None and hit > 0.5:
            done += min(n - 1.0 - last, (hit - 0.5) / 0.3)
        k = min(n - 1, int(max(0.0, done - 1e-6)))
        tokens = mix(self.sums[k - 1] if k else 0, self.sums[k], ease(done - k)) if done < n else self.sums[-1]
        ahead = tokens > self.before
        fresh = part(done, k + 0.5, k + 1)
        kit.scores(p, W / 2, 44, self._day(k), human(round(tokens)), human(self.before) if self.before else "", ahead, self.sides,
                   10 * arc(fresh) * (s.steps[k].tokens > 0))
        kit.shout(p, hit, W, y=270)
        said = part(t, self.kicked + (1.1 if won is not None else 0.1), self.kicked + (1.4 if won is not None else 0.4))
        box(p, 0, H - 66 * out(said), W, 66, INK)
        box(p, 0, H - 66 * out(said), W, 5, GOLD)
        say(p, W / 2, H - 66 * out(said) + 46, self._told(), 28, CREAM, "c", most=1200)

    def _told(self) -> str:
        """What the days came to."""
        if self.won is None:
            return self._result()
        day = self._spoken(self.won)
        if not self.before:
            return f"The best {'week' if self.month else 'day'}: {day}, {human(self.story.steps[self.won].tokens)} tokens"
        return f"Past {self.sides[1].lower()} {'in' if self.month else 'on'} {day}"

    # .. once more, slowly

    def _replay(self, p: QPainter, t: float, now: float) -> None:
        """The goal of the day it was, near and slow."""
        won = self.won or 0
        star, near = self.stars[won] or 0, 1.75
        u = part(t, 0.0, 2.2)
        shot = part(u, 0.3, 0.8)
        hit = (u - 0.8) * 2.6 if u > 0.8 else -1.0
        with held(p):
            p.translate(640, 392)
            p.scale(near, near)
            p.translate(-mix(640, 850, ease(u)), -468)
            crowd(p, now, 1500, 0.2 + 0.4 * ease(hit * 5))
            pitch(p, 1500, H, self.text, now)
            kit.goal(p, 900, 560, hit, 150)
            leaps = arc(part(u, 0.42, 1.05))
            player(p, 846 - 26 * leaps, 566, 40, self.rivals[3], now, high=92 * leaps, turn=-64 * leaps, gaze=(-1, -0.3) if hit < 0 else (1, 0.2))
            player(p, 560 + 60 * ease(part(u, 0, 0.4)), 590, 48, self.who[star], now, run=1.0 - part(u, 0.3, 0.45), turn=-12 * arc(part(u, 0.22, 0.5)),
                   glad=ease(hit * 5), gaze=(1, 0), high=10 * abs(math.sin(now * 5)) * ease(hit * 5))
            x, y = mix(622 + 60 * ease(part(u, 0, 0.3)), 984, shot), mix(576, 412, shot) - 74 * arc(shot)
            if hit > 0:
                y = min(548.0, 412 + 900 * hit * hit)
            kit.ball(p, x, y, min(u, 0.95) * 11, 5.4, 580)
        box(p, 0, 0, W, 64, INK)
        box(p, 0, H - 72, W, 72, INK)
        if now % 0.8 < 0.55:
            box(p, 40, 20, 24, 24, kit.RED)
        pix(p, 80, 19, "REPLAY", 3.8, CREAM)
        pix(p, W - 40, 19, self._day(won) if self.month else DAYS[self.story.steps[won].first.weekday()].upper(), 3.8, PALE, "r")
        does = "takes it past" if self.before else "scores against"
        who = self._named(star, 26, 480) or ("This one" if self.before else "It")
        words = f"{who} did most that {'week' if self.month else 'day'}, and {does} {self.sides[1].lower()}"
        say(p, W / 2, H - 27, words, 26, CREAM, "c", most=1200)

    # .. and the cup

    def _full_time(self, p: QPainter, t: float, now: float) -> None:
        crowd(p, now, W, 0.8, 0, 0, 13)
        pitch(p, W, H, self.text, now, 0, 470, 1 - part(t, 1.5, 2.0))
        self._stage(p, 330, 662, 1.0, t, now)
        if self.cup:
            kit.confetti(p, t - 1.0, W, 470 + 250)
        with held(p):
            p.translate(720 * (1 - out(part(t, 0.3, 0.7))), 0)
            self._panel(p, 640, 46, 596, 1.0, out(part(t, 0.6, 1.5)), t > 1.5)
        u = t - 1.4
        if u > 0 and self.who:  # else it stands up there already
            bit(p, mix(1400, 1060, out(u / 0.7)), 660, 3.0, walk(u, -1) if u < 0.7 else cheer(now) if self.cup else stand(now, left=up(0)), shadow=True)

    def _stage(self, p: QPainter, x: float, foot: float, k: float, t: float, now: float) -> None:
        """The three who did most, or as many as there were; nobody known: Bit. The cup is there only where it was won,
        else the first of them keeps the ball up for the rematch, and all look at it."""
        won, beat = self.cup, now * 1.5 % 1
        up_, ball = 4 * beat * (1 - beat), part(t, 0.9, 1.2)
        with held(p):
            p.translate(x, foot)
            p.scale(k, k)
            for i, (at, high) in enumerate(((-176, 84), (176, 64)), 1):
                rise = 200 * (1 - over(part(t, 0.1, 0.5)))
                if i < len(self.who):
                    kit.podium(p, at, 0, 150, high, i + 1, rise)
                    player(p, at, rise - high, 42, self.who[i], now, high=hop(now, i) if won else 0, glad=float(won),
                           gaze=(0, 0) if won else ((1 if at < 0 else -1) * 0.8, -0.4 - 0.5 * up_))
            rise = 260 * (1 - over(part(t, 0.25, 0.7)))
            kit.podium(p, 0, 0, 184, 140, 1, rise)
            lift = over(part(t, 1.0, 1.35))
            sway = 10 * math.sin(now * 5)
            if not self.who:
                bit(p, 0, rise - 140, 3.0, cheer(now) if won else stand(now))
            elif won:
                player(p, 0, rise - 140, 66, self.who[0], now, high=10 * abs(math.sin(now * 5)), glad=1, turn=4 * math.sin(now * 5))
            else:
                nods = 9 * max(0.0, 1 - min(beat, 1 - beat) / 0.16)
                player(p, 0, rise - 140, 66, self.who[0], now, high=nods, gaze=(0, -1))
            over_ = -(338 if self.who else 276)
            if won and t > 0.95:
                kit.cup(p, 0, over_ - 40 * lift + sway, 9 * min(1.0, 0.4 + lift * 0.6))
            elif not won and ball:
                kit.ball(p, 6 * math.sin(now * 2.1), over_ + 18 - 74 * up_ - 260 * (1 - ball), now * 5, 5.4)

    def _panel(self, p: QPainter, x: float, y: float, w: float, k: float, much: float = 1.0, said: bool = True) -> None:
        """Full time: the score, what it comes to, and the title the week has earned."""
        s, mid = self.story, x + w / 2
        box(p, x, y, w, 366 * k, INK)
        box(p, x, y, 10 * k, 366 * k, US)
        pix(p, mid, y + 24 * k, "FULL TIME", 5 * k, PALE, "c")
        room = w - 70 * k
        if s.tokens and self.before:
            ours, theirs = human(round(s.tokens * much)), human(self.before)
            size = min(11 * k, room / wide(f"{human(s.tokens)}-{theirs}", 1))
            left = mid - wide(f"{human(s.tokens)}-{theirs}", size) / 2 + wide(human(s.tokens), size)  # where ours ends
            top = y + 112 * k - 3.5 * size
            pix(p, left, top, ours, size, GOLD, "r")
            box(p, left + 2 * size, top + 3 * size, 3 * size, size, CREAM)
            pix(p, left + 7 * size, top, theirs, size, THEM)
            say(p, left - wide(human(s.tokens), size) / 2, y + 182 * k, self.sides[0].lower(), 21 * k, CREAM, "c")
            say(p, left + 7 * size + wide(theirs, size) / 2, y + 182 * k, self.sides[1].lower(), 21 * k, PALE, "c")
        else:
            big = human(round(s.tokens * much)) if s.tokens else lasted(s.seconds * much) if s.seconds >= 60 else f"{s.sessions:,}"
            pix(p, mid, y + 72 * k, big, 11 * k, GOLD, "c", most=room)
            what = "tokens" if s.tokens else "at work" if s.seconds >= 60 else "sessions"
            say(p, mid, y + 182 * k, f"{what}, {self.sides[0].lower()}", 21 * k, CREAM, "c")
        if not said:
            return
        words = self._result() if s.tokens else ""
        say(p, mid, y + 218 * k, words, 21 * k, PALE, "c", most=room)
        box(p, x + 40 * k, y + 240 * k, w - 70 * k, 3 * k, STEEL)
        pix(p, mid, y + 262 * k, s.title.upper(), 5 * k, GOLD, "c", most=room)
        rows = [s.why] if said_wide(s.why, 22 * k) < 1.15 * room else lines(s.why, 22 * k, room)[:2]  # a little too long: a little smaller
        for i, row in enumerate(rows):
            say(p, mid, y + (334 if len(rows) == 1 else 324 + 26 * i) * k, row, 22 * k, CREAM, "c", most=room)

    # -- the pictures to share -------------------------------------------------------------------------------------------

    def _facts(self) -> list[tuple[str, str]]:
        """A number and what it counts, those that are known."""
        s = self.story
        facts = [(f"{s.sessions:,}", "session" if s.sessions == 1 else "sessions")]
        facts += [(clock(s.seconds), "at work")] if s.seconds >= 60 and s.tokens else []
        facts += [(f"{s.between:,}", "message between them" if s.between == 1 else "messages between them")] if s.between else []
        facts += [(clock(s.longest), "in one go")] if s.longest >= 60 else []
        facts += [(f"{s.at_once}", "at work at once")] if s.at_once > 1 else []
        facts += [(f"{s.calls:,}", "tool call" if s.calls == 1 else "tool calls")] if s.calls else []
        return facts[:4]

    def _tiles(self, p: QPainter, x: float, y: float, w: float, k: float, across: int) -> None:
        facts = self._facts()
        across = min(across, len(facts))
        gap = 14 * k
        one = (w - gap * (across - 1)) / across
        for i, (number, what) in enumerate(facts):
            left, top = x + (i % across) * (one + gap), y + (i // across) * (104 * k + gap)
            box(p, left, top, one, 104 * k, INK)
            box(p, left, top, one, 5 * k, GOLD)
            pix(p, left + one / 2, top + 24 * k, number, 5 * k, GOLD, "c", most=one - 30 * k)
            say(p, left + one / 2, top + 88 * k, what, 21 * k, CREAM, "c", most=one - 24 * k)

    def _said(self, p: QPainter, x: float, y: float, k: float, w: float) -> None:
        say(p, x, y, "tabmancer", 30 * k, CREAM)
        say(p, x + said_wide("tabmancer", 30 * k) + 16 * k, y, dates(self.story), 26 * k, "#cfeedd", most=w)

    def post(self, p: QPainter) -> None:
        w, h = POST
        now = 9.2
        crowd(p, now, w, 0.8, 0, 0, 17)
        kit.grass(p, w, h, 0, 560)
        kit.boards(p, w, 560, self.text, 0.4)
        box(p, 0, 574, w, 5, kit.LINE)
        box(p, 0, h - 62, w, 62, INK)
        self._stage(p, 356 if self.who else 428, 806, 1.12, 9, now)
        if self.cup:
            kit.confetti(p, 2.0, w, h, 110)
        self._panel(p, 800, 52, 744, 1.18)
        self._tiles(p, 800, 600, 744, 1.0, 2)
        if self.who:
            bit(p, 716, 822, 2.6, cheer(0.05) if self.cup else stand(0.05, left=up(0)), shadow=True)
        self._said(p, 56, 880, 1.0, 700)

    def tall(self, p: QPainter) -> None:
        w, h = TALL
        now = 9.2
        crowd(p, now, w, 0.8, 0, 0, 36)
        kit.grass(p, w, h, 0, 1140)
        kit.boards(p, w, 1140, self.text, 0.4, s=5)
        box(p, 0, 1156, w, 6, kit.LINE)
        box(p, 60, 84, w - 120, 104, INK)
        pix(p, w / 2, 110, f"MATCH OF THE {self.word.upper()}", 7.4, GOLD, "c", most=w - 180)
        self._stage(p, 444 if self.who else w / 2, 1444, 1.5, 9, now)
        if self.cup:
            kit.confetti(p, 2.0, w, h, 150)
        self._panel(p, 60, 212, w - 120, 1.56)
        self._tiles(p, 60, 1510, w - 120, 1.32, 2)
        if self.who:
            bit(p, 946, 1474, 3.6, cheer(0.05) if self.cup else stand(0.05, left=up(0)), shadow=True)
        box(p, 0, h - 96, w, 96, INK)
        self._said(p, 60, 1886, 1.3, 620)
