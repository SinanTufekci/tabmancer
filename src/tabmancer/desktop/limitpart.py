"""The limits' island: the CLIs beside each other, each by its name with its windows over one another, each window by its word
('5-hour', 'weekly'); drawn from limitrows.Row. Where there is little room the blocks go first, then a model's own limit that is
not near its end; in a narrower window the CLIs stand under each other, and last goes when one starts anew (the tip says it).
The names and the words never go, nor who Claude Code is signed in as, under its name."""

from __future__ import annotations

from collections.abc import Callable, Sequence

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QFontMetricsF, QPainter

from . import barstrip as B
from . import look
from .barstrip import Live, Part, say, wide
from .limitrows import Line, Row
from .panelparts import Face

TINTS = {"claude": "#d98a63", "codex": "#8fb3c9", "agy": "#7f9ae0"}
BLOCKS = 46.0
TALL, BAND = 36, 30.0  # the island with one row; each row of several under each other
ACCOUNT = (128.0, 92.0)  # so much of the account under its CLI's name: with room for the blocks, and in a narrower window


def ink(line: Line) -> str:
    return look.GREEN if line.percent < 60 else look.AMBER if line.percent < 85 else look.RED


def when(line: Line, short: bool) -> str:
    left = line.left()
    return "" if not left else f"in {left}" if short else f"resets in {left}"


def kept(row: Row, level: int) -> list[Line]:
    return [line for line in row.lines if level < 2 or not line.model or line.near]


def named(row: Row, level: int = 0) -> tuple[str, str]:
    """'Claude' and, under it, the account it is signed in as, cut where it is long (the tip has it whole)."""
    cli, _, account = row.name.partition(" ")
    cut = QFontMetricsF(B.ui("small")).elidedText(account or row.who, Qt.TextElideMode.ElideRight, ACCOUNT[level > 0])
    return cli, cut


def name_wide(row: Row, level: int) -> float:
    cli, who = named(row, level)
    return max(wide(cli, "strong"), wide(who, "small"))


def draw(p: QPainter | None, row: Row, box: QRectF, level: int, times: float, room: float = 0.0) -> float:
    """The name, and its windows over each other: word, blocks, share, and when it starts anew: near its end always, else as much
    as times says. Where it ends (p None: measured only). level: 0 everything, 1 without blocks, 2 without a model's own limit too, 3 without
    the times. room: what the name takes at least, so that rows under each other line up."""
    x, mid = box.left() + 5, box.center().y()
    if p is not None:
        B.head(p, Face(cli=row.cli, tint=TINTS.get(row.cli, "#b8c0d4")), QPointF(x + 8, mid), 7.0, ringed=False)
        cli, who = named(row, level)
        say(p, cli, "strong", x + 21, box.translated(0, -7) if who else box, look.TEXT)
        if who:
            say(p, who, "small", x + 21, box.translated(0, 7), look.MUTED)
    x += 30 + max(room, name_wide(row, level))
    lines = kept(row, level)
    if not lines:
        if p is not None:
            say(p, row.said, "small", x, box, look.MUTED)
        return x + wide(row.said, "small") + 6
    for at in range(0, len(lines), 2):
        pair = lines[at:at + 2]
        words, share = max(wide(line.word, "small") for line in pair), max(wide(f"{line.percent}%", "small") for line in pair)
        end = x
        for k, line in enumerate(pair):
            band = box.translated(0, 0 if len(pair) == 1 else -7 if k == 0 else 7)
            to = x + words + 6
            if p is not None:
                say(p, line.word, "small", x, band, B.WORD)
            if level == 0:
                to = (B.cells(p, to, band.center().y(), line.percent, ink(line)) if p is not None else to + BLOCKS) + 6
            if p is not None:
                say(p, f"{line.percent}%", "small", to + share - wide(f"{line.percent}%", "small"), band, ink(line))
            to += share
            much = 0.0 if level > 2 else 1.0 if line.near else times
            if much > 0 and (said := when(line, level > 0)):
                if p is not None:
                    say(p, said, "small", to + 6, band, look.MUTED, much)
                to += (6 + wide(said, "small")) * much
            end = max(end, to)
        x = end + 10
    return x - 4


CLICK = "\nA click: your accounts (A)"


def told(row: Row) -> str:
    return row.tip() + (f"\nSigned in as {row.who}" if row.who else "")


def beside(rows: Sequence[Row], level: int, act: Callable[[], None]) -> list[Part]:
    """A part a CLI: under the pointer it says when its windows start anew."""
    parts: list[Part] = []
    for row in rows:
        rest, full = draw(None, row, QRectF(), level, 0.0), draw(None, row, QRectF(), level, 1.0)

        def paint(p: QPainter, box: QRectF, one: Live, _now: float, row: Row = row, rest: float = rest, full: float = full) -> None:
            B.ground(p, box, one)
            draw(p, row, box, level, max(0.0, min(1.0, (box.width() - rest) / (full - rest))) if full > rest else 0.0)

        if parts:
            parts.append(B.bar(f"bar-{row.name}", 5.0))
        parts.append(Part(f"use-{row.name}", rest, paint, told(row) + CLICK, act, full if full > rest else 0.0, 5.0 if parts else 0, (row, level)))
    return parts


def under(rows: Sequence[Row], level: int, act: Callable[[], None]) -> list[Part]:
    """The same rows under each other, as one part; how tall its island is then: tall()."""
    room = max(name_wide(row, level) for row in rows)

    def paint(p: QPainter, box: QRectF, one: Live, _now: float) -> None:
        B.ground(p, box, one)
        top = box.center().y() - BAND * len(rows) / 2
        for k, row in enumerate(rows):
            draw(p, row, QRectF(box.left(), top + BAND * k, box.width(), BAND), level, 0.0, room)

    rest = max(draw(None, row, QRectF(), level, 0.0, room) for row in rows)
    return [Part("uses", rest, paint, "\n\n".join(told(row) for row in rows) + CLICK, act, gap=0, says=(tuple(rows), level))]


def tall(rows: Sequence[Row]) -> int:
    return round(TALL + BAND * (len(rows) - 1))
