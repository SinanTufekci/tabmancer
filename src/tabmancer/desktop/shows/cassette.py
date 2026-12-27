"""The cassette: the week is a mixtape. Bit writes its label by hand and rides it into the player; the sessions sing out
of the two speakers, side A and side B; those who were at work at once are a choir behind it; the days rise out of it as
an equaliser. A restart eats the tape, and Bit winds it back with a pencil. What is left at the end, and shared, is the
card of its case: every track with how long it plays.

A scene is there only if what it tells happened. `at` is where the film is, `now` the clock that never stands: the beat,
the reels and whoever sings go by that one, so the music plays on while you look."""

from __future__ import annotations

import functools
import math
from bisect import bisect_left, bisect_right
from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtGui import QPainter

from ... import card as pixels
from ...tokens import human
from ...wrapstory import DAYS, MONTH, MONTHS, Face, Story, clock, dates, varied
from . import POST, STAGE, TALL
from . import tapekit as kit
from .cardkit import (
    Who,
    arc,
    bit,
    blend,
    box,
    cheer,
    dangling,
    ease,
    face,
    fall,
    held,
    leap,
    mix,
    out,
    over,
    part,
    pix,
    puffs,
    said_wide,
    say,
    slid,
    stand,
    stepped,
    tone,
    toward,
    walk,
)
from .tapekit import (
    BLUE,
    CREAM,
    INK,
    MINT,
    PINK,
    PLUM,
    RED,
    SPEAKERS,
    TABLE,
    TOP,
    VIOLET,
    YELLOW,
    Label,
    Shown,
    beat,
)

W, H = STAGE
TRACKS = 4  # to a side
NEAR = (640.0, 352.0, 830.0)  # the tape while Bit writes on it
DOWN, PRESSED = 0.75, 1.15  # of side A: the tape is in, Bit has jumped on the key
OUT, IN = 0.15, 1.15  # of side B: the tape leaves the deck and is back in it
STARTS, WINDS, WOUND = 0.4, 1.4, 2.85  # of the scene with the pencil: the tape is eaten, Bit turns the reel, it is done
RISE = 372.0  # how far the eye goes up to the days
PIECE, HIGH = 21.0, 19  # of a day's column: how high one is, and how many at most
SIDE = (1190.0, 640.0)  # Bit's place beside the player
CASE = (620.0, 560.0)  # the card of the case


@dataclass(frozen=True)
class Song:
    """From when on who is in the speakers, and what the display says. Nobody new: those before sing on."""

    start: float
    words: str
    right: str = ""
    tint: str = MINT
    who: tuple[Who, ...] | None = None
    together: bool = False  # they look at each other
    count: Callable[[float], str] | None = None  # the right half, by the seconds since


@dataclass(frozen=True)
class Scene:
    name: str
    start: float
    stop: float


def length(seconds: float) -> str:
    """3H 01M, or 52 MIN."""
    text = clock(seconds).upper()
    return text if "H" in text else text.replace("M", " MIN")


def shown(name: str) -> str:
    """A name in the display's letters, or nothing: it has them for Latin alone."""
    name = name.upper()
    return name if name and all(c in pixels.FONT for c in name) else ""


class Cassette:
    stops: tuple[float, ...]

    def __init__(self, story: Story) -> None:
        self.story = story
        self.month = story.period == MONTH
        self.who = tuple(Who(f.cli, f.tint, f.lead, f.key or f"{k}") for k, f in enumerate(story.cast))
        self.sides, self.told = self._sides()
        self.label = Label(story.title.upper(), self._dates(), "MIXTAPE", "4 weeks" if self.month else f"No. {story.number}")
        if not kit.writable(self.label.title):
            raise ValueError(f"no letters for the title {story.title!r}")
        self.songs: list[Song] = []
        self.plays: list[tuple[float, float]] = []
        self.scenes = self._scenes()
        self.stops = tuple(scene.stop for scene in self.scenes)
        self._starts = [scene.start for scene in self.scenes]

    # -- what is on it ----------------------------------------------------------------------------------------------

    def _dates(self) -> str:
        a, b = self.story.first, self.story.last
        return (f"{a.day}{'' if a.month == b.month else f' {MONTHS[a.month - 1]}'} - {b.day} {MONTHS[b.month - 1]}").upper()

    def _sides(self) -> tuple[tuple[tuple[int, ...], ...], tuple[str, ...]]:
        """The tracks of side A and of side B, in the cast, and which days each side is: the first half of the period and
        the second. Where all of it was in one half, the tracks are only dealt out, and no days are said. Of too many
        the longest are taken, so that the longest on the card is the longest there was."""
        def longest(of, many: int) -> tuple[int, ...]:
            return tuple(sorted(sorted(of, key=lambda k: -story.cast[k].seconds)[:many]))

        story, half = self.story, (len(self.story.steps) + 1) // 2
        early = [k for k, one in enumerate(story.cast) if sum(one.steps[:half]) >= sum(one.steps[half:]) and one.tokens]
        late = [k for k, one in enumerate(story.cast) if k not in early]
        if early and late or not story.cast:
            names = [DAYS[step.first.weekday()][:3] for step in story.steps]
            told = ("Weeks 1, 2", "Weeks 3, 4") if self.month else (f"{names[0]} to {names[half - 1]}", f"{names[half]} to {names[-1]}")
            return (longest(early, TRACKS), longest(late, TRACKS)), told
        whole = sorted(longest(range(len(story.cast)), 2 * TRACKS), key=lambda k: story.cast[k].first)
        cut = max(1, (len(whole) + 1) // 2)
        return (tuple(whole[:cut]), tuple(whole[cut:])), ("", "")

    def _named(self, ones: tuple[int, ...]) -> str:
        """The names of these for the display, or nothing."""
        names = [shown(self.story.called(self.story.cast[k])) for k in ones]
        return " + ".join(names) if names and all(names) and sum(map(len, names)) <= 40 else ""

    def _tracks(self, side: int, first: int, start: float) -> Song:
        """Two tracks of a side, one to a speaker, and how long they are together."""
        ones = self.sides[side][first:first + 2]
        name, long = ", ".join(f"{'AB'[side]}{first + 1 + k}" for k in range(len(ones))), sum(self.story.cast[k].seconds for k in ones)
        words = f"{name} {names}" if (names := self._named(ones)) else f"TRACK{'S' * (len(ones) > 1)} {name}"
        return Song(start, words, length(long) if long >= 60 else "", (MINT, PINK)[side], self._in(ones))

    def _in(self, ones: tuple[int, ...]) -> tuple[Who, ...]:
        """In the speakers: one alone sings in stereo."""
        return tuple(self.who[k] for k in (ones if len(ones) != 1 else ones * 2)[:2])

    # -- the film ------------------------------------------------------------------------------------------------------

    def _scenes(self) -> tuple[Scene, ...]:
        story, songs, scenes = self.story, self.songs, []
        songs.append(Song(-1.0, "PRESS PLAY", tint="#57507a", who=()))

        def scene(name: str, long: float) -> float:
            start = scenes[-1].stop if scenes else 0.0
            scenes.append(Scene(name, start, start + long))
            return start

        scene("label", 3.5)
        t = scene("side a", 3.9 if len(self.sides[0]) > 2 else 2.9)
        if self.who:
            songs.append(self._tracks(0, 0, t + PRESSED + 0.1))
            if len(self.sides[0]) > 2:
                songs.append(self._tracks(0, 2, t + PRESSED + 1.35))
        else:  # their files are gone, the days are kept
            many = f"{story.sessions:,} SESSION{'S' * (story.sessions != 1)}" if story.sessions else "NOTHING ON IT"
            songs.append(Song(t + PRESSED + 0.1, many, length(story.seconds) if story.seconds >= 60 else "", who=()))
        self.plays.append((t + PRESSED, math.inf))
        hits = self._hits()
        if hits:
            t = scene("side b", 2.75 + 1.5 * (len(hits) - 1))
            self.plays[-1] = (self.plays[-1][0], t + OUT)
            self.plays.append((t + IN, math.inf))
            songs.append(Song(t + OUT, "TURN", "OVER", PINK))
            songs += [Song(t + IN + 1.5 * k, one.words, one.right, one.tint, one.who, one.together) for k, one in enumerate(hits)]
        self.choir: tuple[Who, ...] = ()
        if story.at_once > 2 and len(self.who) > 2:
            self.choir = tuple(self.who[story.cast.index(one)] for one in varied(story.cast, min(story.at_once, 21)))
            t, when = scene("choir", 2.7), story.at_once_at
            day = "" if when is None else f"{when.day} {MONTHS[when.month - 1]}" if self.month else DAYS[when.weekday()][:3]
            songs.append(Song(t + 0.3, f"CHOIR OF {story.at_once}", f"{day} {when:%H:%M}".upper() if when else ""))
        self.most = max((step.tokens for step in story.steps), default=0)
        if self.most:
            t, best = scene("days", 3.5), story.steps[story.best]
            songs.append(Song(t + 0.3, "ALL FOUR WEEKS" if self.month else "ALL THE WEEK", count=lambda u: human(round(story.tokens * out(u / 1.5)))))
            songs.append(Song(t + 2.35, "LOUDEST: " + (best.short.upper() if self.month else DAYS[best.first.weekday()].upper()), human(best.tokens), RED))
        self.eaten = story.back > 0
        self.dark = tuple(self.who[k] for k, one in enumerate(story.cast) if one.back)[:4] if self.eaten else ()
        self.wind = math.inf
        if self.eaten or story.yours:
            t = self.wind = scene("pencil", 4.1)
            self.plays[-1] = (self.plays[-1][0], t + STARTS)
            self.plays.append((t + WOUND, math.inf))
            if self.eaten:
                songs.append(Song(t + 0.3, "TAPE EATEN", "RESTART" if story.restart else "", RED, self.dark[:2] or None))
                when, all_ = story.back_at, "ALL " if story.back == story.sessions else ""
                songs.append(Song(t + WOUND, f"{all_}{story.back} {'IS' if story.back == 1 else 'ARE'} BACK",
                                  "" if when is None else f"{when.day} {MONTHS[when.month - 1]}".upper() if self.month else f"{when:%H:%M}"))
            else:
                songs.append(Song(t + STARTS, "REWIND", tint=YELLOW))
                songs.append(Song(t + WOUND, f"{story.yours:,} REQUEST{'S' * (story.yours != 1)}", "FROM YOU"))
        scene("case", 3.4)
        return tuple(scenes)

    def _hits(self) -> list[Song]:
        """What side B plays: the two who talked most, or its own first two; then who went on longest without a pause. One
        track alone that never paused was all of side A already."""
        story, hits = self.story, []
        if story.pair and story.pair[2] > 1:
            a, b, many = story.pair
            hits.append(Song(0, self._named((a, b)) or "A DUET", f"{many:,} MESSAGES", PINK, (self.who[a], self.who[b]), True))
        elif self.sides[1]:
            hits.append(self._tracks(1, 0, 0))
        whole = len(story.cast) == 1 and not hits and length(story.longest) == length(story.cast[0].seconds)
        if story.longest >= 60 and not whole:
            who = None if story.longest_by is None else self._in((story.longest_by,))
            hits.append(Song(0, "NON-STOP", length(story.longest), YELLOW, who))
        return hits

    def _scene(self, at: float) -> Scene:
        """The one the film is in; at its stop it still is in it."""
        return self.scenes[max(0, bisect_left(self._starts, at) - 1)]

    def _start(self, name: str) -> float:
        return next((scene.start for scene in self.scenes if scene.name == name), math.inf)

    def _loud(self, at: float) -> float:
        return max(min(ease((at - a) / 0.2), 1 - ease((at - b) / 0.2) if b < math.inf else 1.0) for a, b in self.plays)

    def _song(self, at: float) -> tuple[Song, tuple[Who, ...], float]:
        """What plays, who is in the speakers, and for how long they have been."""
        k = bisect_right([song.start for song in self.songs], at) - 1
        n = next(n for n in range(k, -1, -1) if self.songs[n].who is not None)
        return self.songs[k], self.songs[n].who or (), at - self.songs[n].start

    # -- painting ----------------------------------------------------------------------------------------------------------

    def paint(self, p: QPainter, at: float, now: float) -> None:
        at = max(0.0, min(at, self.stops[-1]))
        scene = self._scene(at)
        kit.wall(p, W, H)
        if scene.name == "label":
            self._writes(p, at, now)
        elif scene.name == "case":
            gone = at - scene.start
            if gone < 0.7:
                self._plays(p, scene.start, at, now, ease(gone / 0.6))
            else:
                kit.shelf(p, W, TABLE, 200)
            self._case(p, gone, now)
        else:
            self._plays(p, at, at, now)
        if self._start("side a") < at < self._start("side a") + DOWN + 0.4:
            self._goes_in(p, at - self._start("side a"), now)

    # .. its label

    def _writes(self, p: QPainter, t: float, now: float) -> None:
        """Bit runs along the lines with the marker, then sits down on the edge."""
        wrote, dated, sits = part(t, 0.5, 2.05), part(t, 2.15, 2.6), part(t, 2.65, 3.1)
        x, y, w = NEAR
        k = w / 760
        with held(p):
            p.translate(x, y)
            p.rotate(-3)
            p.translate(-x, -y - 620 * (fall(t - 0.02, 0.3) if t < 1.1 else 0.0))
            pen = kit.cassette(p, x, y, w, self.label, wrote=wrote, dated=dated, wound=0.1)
            if t > 0.4:
                goes = 0 < wrote < 1 or 0 < dated < 1
                foot = y + (mix(142, 196, ease((t - 2.05) / 0.1)) - 240) * k
                a, b = pen[0] + 62, foot
                if sits > 0:
                    a, b = mix(a, x + 200 * k, ease(sits)), mix(b, y - 240 * k + 2, ease(sits)) - 60 * arc(sits)
                pose = toward(walk(t * 1.2, 1) if goes else stand(now, turn=-24), self._rides(now), sits)
                bit(p, a, b, 2.05, pose, jet=(0.9 * arc(sits), round(t * 30), 1) if 0 < sits < 1 else None)
                if sits < 1:  # the marker falls out of the picture
                    kit.marker(p, pen[0] + 90 * sits, pen[1] + 620 * sits * sits, 0.95, 38 + 5 * math.sin(t * 30) * goes + 260 * sits)
        if t > 2.7:
            self._why(p, t - 2.7)

    def _why(self, p: QPainter, u: float, gone: float = 0.0) -> None:
        """The fact that earned the title."""
        if self.story.why:
            with slid(p, u, gone):
                say(p, W / 2, 692, self.story.why, 32, INK, "c", most=1160)

    @staticmethod
    def _rides(now: float):
        return dangling(now, turn=-16, tilt=-4)

    def _goes_in(self, p: QPainter, u: float, now: float) -> None:
        """The tape goes down into the player with Bit on it, who jumps off onto its key PLAY."""
        go, (x, y, w) = ease(u / DOWN), NEAR
        a, b, c = mix(x, kit.INSIDE[0], go), mix(y, kit.INSIDE[1], go) - 110 * arc(go), mix(w, kit.INSIDE[2], go)
        k = c / 760
        self._why(p, 1.0, u)
        if u <= DOWN:
            with held(p):
                p.translate(a, b)
                p.rotate(-3 * (1 - go) + 7 * arc(go))
                p.translate(-a, -b)
                kit.cassette(p, a, b, c, self.label, wound=0.1)
                bit(p, a + 200 * k, b - 240 * k + 2, 2.05 + 0.45 * go, self._rides(now))
            return
        v = part(u, DOWN, PRESSED)
        if v < 1:
            a, b = kit.INSIDE[0] + 200 * k, kit.INSIDE[1] - 240 * k + 2
            bit(p, mix(a, 638, v), mix(b, 602, v * v) - 70 * arc(v), 2.5, toward(self._rides(now), cheer(now), v * 2))

    # .. the player

    def _plays(self, p: QPainter, at: float, real: float, now: float, sunk: float = 0.0) -> None:
        """at: where its scene is; real: where the film is, once the player goes (sunk: how far it has)."""
        a, b = self._start("side a"), self._start("side b")
        days, days_end = next(((one.start, one.stop) for one in self.scenes if one.name == "days"), (math.inf, math.inf))
        up = ease((real - days) / 0.55) * (1 - ease((real - days_end) / 0.4))
        loud, wind = self._loud(at), at - self.wind
        song, who, since = self._song(at)
        first = 1 - ease((at - a) / DOWN)  # it comes up from below
        jolt = max(0.0, 1 - (wind - STARTS) / 0.5) if self.eaten and wind > STARTS else 0.0
        eaten = self.eaten and STARTS + 0.12 < wind < WOUND
        light = 0.45 + 0.55 * (math.sin(at * 22) > -0.2) if eaten and wind < STARTS + 0.6 else 1.0
        with held(p):
            p.translate(9 * math.sin(at * 70) * jolt, RISE * up + 760 * first + 5 * math.sin(at * 53) * jolt)
            with held(p):
                p.translate(0, 860 * sunk)
                self._sings(p, at, now)
                if up > 0:
                    self._days(p, at - days - 0.25, now)
                outside = OUT <= at - b < IN
                kit.player(p, now, loud, Shown(song.words, song.count(at - song.start) if song.count else song.right, song.tint, light),
                           None if at - a < DOWN or outside else lambda: self._inside(p, at, now), self._door(at), self._pressed(at),
                           max(up, self._behind(at)))
                if up > 0.02:
                    for k, step in enumerate(self.story.steps):
                        if at - days > 0.3 + 0.1 * k:
                            x, across = self._column(k)
                            say(p, x + across / 2, TOP + 28, step.short if self.month else DAYS[step.first.weekday()][:3], 24, CREAM, "c")
                if len(who) == 2 and up < 1:
                    hangs = ease((wind - STARTS - 0.12) / 0.3) if eaten else 0.0
                    for (one, spot), way in zip(zip(who, SPEAKERS, strict=True), (1, -1), strict=True):
                        if not outside:
                            kit.singer(p, spot, one, since, now, loud, dark=hangs, gaze=(0.8 * way, 0) if song.together else (0, 0), way=way)
                if up < 1:
                    for x, way in ((128, -1), (1152, 1)):
                        kit.notes(p, x, 400, now + 0.15 * way, way, loud * (1 - up))
                if self.eaten and wind > WOUND:
                    self._others(p, wind - WOUND, now)
            kit.shelf(p, W, TABLE, 560)
            if sunk <= 0:
                self._bit(p, at, now)
            if outside:
                self._turns(p, (at - b - OUT) / (IN - OUT))

    def _inside(self, p: QPainter, at: float, now: float) -> None:
        b, wind = self._start("side b"), at - self.wind
        second = at >= b + IN
        turn = now * 3.2 * (self._loud(at) > 0)
        if STARTS < wind < WOUND:
            turn = 9 * max(0.0, wind - WINDS)
        a = self._start("side a") + PRESSED
        wound = 0.2 + 0.5 * part(at, b + IN, self.stops[-2]) if second else 0.25 + 0.5 * part(at, a, min(b, self.stops[-2]))
        if WINDS < wind:
            wound = mix(wound, 0.2, ease((wind - WINDS) / (WOUND - WINDS)))
        kit.cassette(p, *kit.INSIDE, self.label, "B" if second else "A", turn=turn, wound=wound)

    def _turns(self, p: QPainter, u: float) -> None:
        """Out, over, and in again."""
        a, up = math.cos(math.pi * ease((u - 0.25) / 0.5)), arc(u)
        x, y, w = kit.INSIDE
        kit.cassette(p, x, y - 330 * up, w + 150 * up, self.label, "A" if a > 0 else "B", wound=0.75 if a > 0 else 0.2, flat=max(0.03, abs(a)))

    def _door(self, at: float) -> float:
        a, b = at - self._start("side a"), at - self._start("side b")
        return ease((a - DOWN - 0.05) / 0.18) if b <= 0 else 1 - ease(b / OUT) + ease((b - IN + 0.15) / 0.15)

    def _pressed(self, at: float) -> float:
        return max(min(part(at, a - 0.03, a + 0.03), 1 - part(at, b, b + 0.1) if b < math.inf else 1.0) for a, b in self.plays)

    def _column(self, k: int) -> tuple[float, float]:
        """Where a day's column stands, and how wide it is."""
        apart = 938 / len(self.story.steps)
        across = min(170.0, apart - 14)
        return 171 + k * apart + (apart - across) / 2, across

    def _level(self, k: int, u: float, now: float) -> float:
        """How high it is, in pieces: it grows once, and goes with the beat."""
        u -= 0.1 * k
        if u <= 0 or not self.story.steps[k].tokens:
            return 0.0
        full = 2.5 + (HIGH - 2.5) * self.story.steps[k].tokens / self.most
        lets = 0.10 * (1 - math.exp(-4 * ((now * kit.BEATS + 0.13 * k) % 1))) * (0.6 + 0.4 * math.sin(k * 2.1 + now))
        return full * over(min(1.0, u / 0.45), 1.2) * (1 - lets)

    @functools.cached_property
    def _loudest(self) -> tuple[Who | None, ...]:
        """Who did most on each day."""
        most = [max(self.story.cast, key=lambda one: _of(one, k), default=None) for k in range(len(self.story.steps))]
        return tuple(self.who[self.story.cast.index(one)] if one is not None and _of(one, k) else None for k, one in enumerate(most))

    def _days(self, p: QPainter, u: float, now: float) -> None:
        for k, step in enumerate(self.story.steps):
            (x, across), n = self._column(k), self._level(k, u, now)
            tints, best = [tint for tint, _ in step.parts] or [MINT], k == self.story.best
            for j in range(int(n)):
                c = RED if j >= 16 else blend(tints[min(len(tints) - 1, int(j / max(1.0, n) * len(tints)))], CREAM, 0.10 + 0.012 * j)
                box(p, x, TOP - (j + 1) * PIECE, across, PIECE - 5, c)
                box(p, x, TOP - (j + 1) * PIECE, across, 4, blend(c, "#ffffff", 0.35))
            who = self._loudest[k]
            if n <= 0.5 or who is None:
                continue
            high = max(self._level(k, u - s / 30, now - s / 30) - 0.18 * s for s in range(8))  # it falls slower than the column
            r = 38 * min(1.0, n / 2)
            glad = 1.0 if best or beat(now + 0.13 * k) > 0.5 else 0.0
            face(p, x + across / 2, TOP - max(n, high) * PIECE - r - 6 * beat(now), r, who, now + k, glad=glad, turn=7 * math.sin(now * 5 + k))

    def _behind(self, at: float) -> float:
        """How far the choir has come up."""
        a = self._start("choir")
        end = next((one.stop for one in self.scenes if one.name == "choir"), math.inf)
        return ease((at - a) / 0.3) * (1 - ease((at - end) / 0.3)) if self.choir else 0.0

    def _sings(self, p: QPainter, at: float, now: float) -> None:
        """The choir: rows of them behind the player, the back ones higher."""
        there, start = self._behind(at), self._start("choir")
        if there <= 0:
            return
        n = len(self.choir)
        across = n if n <= 7 else math.ceil(n / 2) if n <= 14 else math.ceil(n / 3)
        rows = (n - 1) // across + 1
        r = min(62.0, 940 / across / 2.35, 204 / (2.1 + 1.35 * (rows - 1)))
        for row in range(rows - 1, -1, -1):
            many = min(across, n - row * across)
            for i in range(many):
                k = row * across + i
                v = over(part(at - start, 0.25 + 0.03 * k, 0.6 + 0.03 * k)) * there
                x = 640 + (i - (many - 1) / 2) * r * 2.35 + (r * 0.6 if row % 2 else 0)
                y = TOP - 0.55 * r - row * r * 1.35 + 260 * (1 - v)
                sway = math.sin(math.pi * kit.BEATS / 2 * now)
                face(p, x + 8 * sway, y - 7 * beat(now + 0.05 * k), r, self.choir[k], now, glad=1.0 if (k + int(now * 1.3)) % 3 else 0.0, turn=6 * sway)

    def _others(self, p: QPainter, u: float, now: float) -> None:
        """All are back: a few squares of paper, and those who are not in the speakers come up on the player."""
        for k in range(26 if u < 1.3 else 0):
            v = u - 0.006 * k
            if 0 < v < 1:
                a, s = k * 2.4, 12 * (1 - v)
                box(p, 640 + math.cos(a) * 520 * out(v), 440 + math.sin(a) * 230 * out(v) + 200 * v * v, s, s, (YELLOW, CREAM, MINT, RED)[k % 4])
        for k, who in enumerate(self.dark[2:4]):
            v = part(u, 0.12 + 0.1 * k, 0.45 + 0.1 * k)
            if v > 0:
                hop = 16 * arc(now * kit.BEATS % 1) * ease((u - 0.5) / 0.3)
                face(p, (230, 1050)[k], TOP - 42 * v - hop, 42 * over(v), who, now, glad=1.0, turn=8 * math.sin(now * 6 + k))

    # .. Bit before it

    def _bit(self, p: QPainter, at: float, now: float) -> None:
        a, b, wind = at - self._start("side a"), at - self._start("side b"), at - self.wind
        x, y = SIDE
        if a < PRESSED:
            return  # on the tape still
        if a < PRESSED + 0.8:
            v = part(a, PRESSED + 0.25, PRESSED + 0.8)
            kit_, land = mix(607, y, min(1.0, v * 2)), part(a, PRESSED, PRESSED + 0.35)
            bit(p, mix(638, x, v), kit_ - 50 * arc(v), 2.5, walk(a, 1) if 0 < v < 1 else cheer(now))
            puffs(p, 638, 607, 60, land, CREAM)
        elif wind <= 0:
            looks = min(ease(b / 0.15), 1 - ease((b - IN) / 0.2)) if b > 0 else 0.0
            pose = leap(cheer(now), stand(now, turn=-30), looks) if b < IN else leap(stand(now, turn=-30), cheer(now), 1 - looks)
            bit(p, x, y - 14 * arc(now * kit.BEATS % 1) * (1 - looks), 2.5, pose)
        else:
            self._mends(p, wind, now)

    def _mends(self, p: QPainter, u: float, now: float) -> None:
        """What was eaten lies on the shelf; Bit sits down on a pencil in the reel and rocks it all back in."""
        x, y = SIDE
        if self.eaten:
            kit.spilt(p, over(part(u, STARTS + 0.05, STARTS + 0.6), 1.1) * (1 - ease((u - WINDS) / (WOUND - WINDS - 0.05))), now)
        goes, turns = part(u, 0.45, 0.95), u - WINDS
        if turns < -0.35:
            hop = 14 * arc(now * kit.BEATS % 1) * (1 - ease(u / 0.2))
            pose = leap(cheer(now), stand(now, turn=-30), u / 0.3) if goes <= 0 else walk(u * 1.3, -1) if goes < 1 else stand(now, turn=-30)
            bit(p, mix(x, 830, ease(goes)), y + 12 * ease(goes * 3) - hop, 2.5, pose)
            return
        if u < WOUND + 0.1:
            to = 1 - ease((turns + 0.35) / 0.3)
            lean = 72 + 15 * math.sin(max(0.0, turns) * 15)
            a, b = kit.INSIDE[0] + 132 * kit.INSIDE[2] / 760 + 90 * to, kit.INSIDE[1] + 28 * kit.INSIDE[2] / 760 - 50 * to
            kit.pencil(p, a, b, lean, 1.25)
            if u < WOUND:
                end = a + 118 * math.sin(math.radians(lean)), b - 118 * math.cos(math.radians(lean))
                bit(p, mix(end[0] + 6, 830, to), mix(end[1] + 34, y + 12, to * to) - 60 * arc(to) * (to < 1), 2.4, toward(dangling(now), cheer(now), to))
                return
        v = part(u, WOUND, WOUND + 0.25)
        bit(p, mix(812, 800, v), mix(560, 656, v * v) - 26 * arc(now * 1.6 % 1) * ease((u - WOUND - 0.3) / 0.2), 2.5, cheer(now))

    # .. the card of its case

    def _case(self, p: QPainter, u: float, now: float) -> None:
        with held(p):
            v = out((u - 0.3) / 0.5)
            p.translate(56, 74 + 700 * (1 - v))
            p.rotate(-2.2 * v)
            if v > 0:
                self._inlay(p, u - 0.55, now)
        drop = fall(u - 0.75, 0.3) if u > 0.75 else 1.0
        if drop < 1:
            with held(p):
                p.translate(990, 420 - 640 * drop)
                p.rotate(3.5)
                kit.cassette(p, 0, 0, 440, self.label, "B" if self.sides[1] else "A", turn=now * 1.6, wound=0.6)
        for k, line in enumerate(("PLAY IT", "AGAIN")):
            z = u - 1.4 - 0.16 * k
            if z > 0:
                pix(p, 990, 62 + 78 * k - 40 * max(0.0, 1 - z / 0.12) ** 2, line, 9, INK, "c")
        self._listeners(p, 830, 108, 602, 40, u - 1.3, now)
        x, y = SIDE if self.wind == math.inf else (800.0, 656.0)
        go = part(u, 0.05, 0.6)
        pose = walk(u, 1) if 0 < go < 1 and self.wind < math.inf else cheer(now)
        hop = (26 * arc(now * 1.6 % 1) if self.wind < math.inf else 14 * arc(now * kit.BEATS % 1)) * (1 - ease(u / 0.15))
        bit(p, mix(x, 1176, ease(go)), mix(y, TABLE, ease(go)) - hop, 2.5, pose)
        kit.notes(p, 1176, 520, now, 1, ease((u - 1.2) / 0.5))

    def _listeners(self, p: QPainter, x: float, apart: float, y: float, r: float, u: float, now: float) -> None:
        """Three who sang, before the tape."""
        some = varied(self.story.cast, 3)
        for k, one in enumerate(some):
            v = over(part(u, 0.1 * k, 0.1 * k + 0.3))
            if v > 0:
                hop = 0.85 * r * arc((now * kit.BEATS / 2 - 0.17 * k) % 1)
                face(p, x + apart * k, y - hop, r * v, self.who[self.story.cast.index(one)], now + k, glad=1.0, turn=8 * math.sin(now * 6 + k))

    def _facts(self) -> list[tuple[str, str]]:
        """At most three numbers, the largest first."""
        story = self.story
        facts = [(human(story.tokens), "tokens")]
        if story.seconds >= 60:
            facts.append((length(story.seconds), "played"))  # 55M beside 1.1M would be tokens
        if story.between:
            facts.append((f"{story.between:,}", "message" if story.between == 1 else "messages"))
        else:
            facts.append((f"{story.sessions:,}", "track" if story.sessions == 1 else "tracks"))
        return facts

    def _inlay(self, p: QPainter, u: float, now: float) -> None:
        """CASE large, its corner at (0, 0); u: seconds since the pen is on it. A track has its face, a line as long as it
        plays (its name, where names are shown) and its time."""
        story, (w, h) = self.story, CASE
        p.fillPath(stepped(10, 14, w, h, 8), tone("#000000", 45))
        p.fillPath(stepped(0, 0, w, h, 8), tone(CREAM))
        for j, c in enumerate((RED, YELLOW, MINT, BLUE)):
            box(p, 0, 20 + 8 * j, w, 8, c)
        kit.hand(p, w / 2, 66, self.label.title, 7.6, INK, u / 0.7, align="c", most=560)
        if u > 0.5 and story.why:
            with held(p):
                p.setOpacity(p.opacity() * ease((u - 0.5) / 0.3))
                say(p, w / 2, 141, story.why, 22, VIOLET, "c", most=570)
        best = max((k for side in self.sides for k in side), key=lambda k: story.cast[k].seconds, default=-1)  # one, of equal ones too
        longest, half = story.cast[best].seconds or 1.0 if story.cast else 1.0, (len(story.steps) + 1) // 2
        for n, (side, days) in enumerate(zip(self.sides, self.told, strict=True)):
            x, first = (28.0, 0.4) if n == 0 else (326.0, 0.75)
            box(p, x, 156, 266, 42, PLUM if n else RED)
            pix(p, x + 14, 166, f"SIDE {'AB'[n]}", 3.2, CREAM)
            say(p, x + 254, 184, days, 19, CREAM, "r", most=130)
            for row in range(TRACKS):
                y, day = 211 + 53 * row, row + n * half
                if not story.cast and day >= (len(story.steps) if n else half):
                    break
                box(p, x + 56, y + 43, 210, 2, "#d9cbab")
                v = u - first - 0.13 * row
                if not story.cast:  # their files are gone: then the days are the tracks
                    self._day(p, x, y, day, v)
                    continue
                if v <= 0 or row >= len(side):
                    continue
                one = story.cast[side[row]]
                glad = 1.0 if beat(now + 0.2 * row) > 0.45 else 0.0
                face(p, x + 25, y + 22, 20 * over(part(v, 0, 0.25)), self.who[side[row]], now + row, glad=glad, turn=6 * math.sin(now * 6 + row))
                time = length(one.seconds) if one.seconds >= 60 else ""
                if name := story.called(one):
                    kit.noted(p, x + 56, y + 13, name, 3.6, INK, v / 0.35, most=112, least=2.1)
                else:
                    far = 112 * math.sqrt(one.seconds / longest) * ease(v / 0.35)
                    for k in range(int(far / 8)):  # by hand: no two of its strokes as high
                        high = 7 + 5 * abs(math.sin(k * 1.9 + side[row]))
                        box(p, x + 58 + k * 8, y + 26 - high, 5, 2 * high, blend(one.tint, INK, 0.12))
                kit.hand(p, x + 266, y + 15, time, 3.0, RED if side[row] == best else VIOLET, v / 0.35, "r")
        more = story.sessions - sum(map(len, self.sides))
        if more > 0 and u > 1.0 and story.cast:
            say(p, w - 28, 437, f"and {more:,} more", 19, VIOLET, "r")
        box(p, 28, 446, w - 56, 3, INK)
        facts = self._facts()
        for k, (big, small) in enumerate(facts):
            align = "lcr"[k] if len(facts) == 3 else "lr"[k]
            x = {"l": 28.0, "c": w / 2, "r": w - 28}[align]
            pix(p, x, 463, big, 5.4, INK, align, most=162 if align == "c" else 150)
            say(p, x, 530, small, 24, VIOLET, align)

    def _day(self, p: QPainter, x: float, y: float, k: int, v: float) -> None:
        """A day (of a month: a week) as a track: its name, a line, its tokens."""
        if v <= 0 or not self.most:
            return
        step = self.story.steps[k]
        kit.hand(p, x + 2, y + 15, (step.short if self.month else DAYS[step.first.weekday()][:3]).upper(), 3.0, INK, v / 0.35, most=62)
        tint = step.parts[0][0] if step.parts else MINT
        for j in range(int(90 * math.sqrt(step.tokens / self.most) * ease(v / 0.35) / 8)):
            high = 7 + 5 * abs(math.sin(j * 1.9 + k))
            box(p, x + 82 + j * 8, y + 26 - high, 5, 2 * high, blend(tint, INK, 0.12))
        time = human(step.tokens) if step.tokens else "-"
        pix(p, x + 266, y + 15, time, 3.0, RED if k == self.story.best else VIOLET, "r", most=88)

    # -- to share --------------------------------------------------------------------------------------------------------------

    def _said(self, p: QPainter, x: float, y: float, k: float, w: float) -> None:
        """Whose it is, along the foot of a picture."""
        say(p, x, y, "tabmancer", 30 * k, CREAM)
        say(p, x + said_wide("tabmancer", 30 * k) + 16 * k, y, dates(self.story), 26 * k, PINK, most=w)

    def _still(self) -> float:
        """A moment on the beat at which nobody blinks."""
        from .card import awake

        return awake(self.who[:2 * TRACKS])

    def post(self, p: QPainter) -> None:
        w, h = POST
        now = self._still()
        kit.wall(p, w, h)
        kit.shelf(p, w, 776, 200)
        with held(p):
            p.translate(76, 70)
            p.rotate(-2)
            p.scale(1.2, 1.2)
            self._inlay(p, 9.0, now)
        pix(p, 1200, 78, "MY MONTH" if self.month else "MY WEEK", 11, INK, "c")
        pix(p, 1200, 172, "AS A MIXTAPE", 7, INK, "c")
        with held(p):
            p.translate(1200, 446)
            p.rotate(3.5)
            kit.cassette(p, 0, 0, 580, self.label, "B" if self.sides[1] else "A", turn=0.3, wound=0.6)
        self._listeners(p, 1000, 128, 728, 50, 9.0, now)
        bit(p, 1440, 776, 3.1, cheer(0.05), shadow=True)
        kit.notes(p, 1450, 640, 1.2, 1)
        self._said(p, 84, 850, 1.0, 700)

    def tall(self, p: QPainter) -> None:
        w, h = TALL
        now = self._still()
        kit.wall(p, w, h)
        kit.shelf(p, w, 1690, 400)
        pix(p, w / 2, 96, "MY MONTH AS A MIXTAPE" if self.month else "MY WEEK AS A MIXTAPE", 7.4, INK, "c")
        with held(p):
            p.translate(w / 2, 432)
            p.rotate(3)
            kit.cassette(p, 0, 0, 700, self.label, "B" if self.sides[1] else "A", turn=0.3, wound=0.6)
        with held(p):
            p.translate(118, 696)
            p.rotate(-1.6)
            p.scale(1.36, 1.36)
            self._inlay(p, 9.0, now)
        self._listeners(p, 170, 170, 1622, 66, 9.0, now)
        bit(p, 850, 1690, 4.4, cheer(0.05), shadow=True)
        kit.notes(p, 880, 1500, 1.2, 1)
        self._said(p, 72, 1820, 1.3, 620)


def _of(one: Face, k: int) -> int:
    return one.steps[k] if k < len(one.steps) else 0


