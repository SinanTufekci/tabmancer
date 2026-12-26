"""The limits' island: each CLI by its name, each window by its word ('5-hour', 'weekly'), drawn from limitrows.Row. Where there is
little room the blocks go first, then a model's own limit that is not near its end; the names and the words never."""

from __future__ import annotations

from collections.abc import Callable, Sequence

from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QPainter

from . import barstrip as B
from . import look
from .barstrip import Live, Part, say, wide
from .limitrows import ORDER, Line, Row
from .panelparts import Face

TINTS = {"claude": "#d98a63", "codex": "#8fb3c9", "agy": "#7f9ae0"}
BLOCKS = 46.0
LEVELS = 3  # 0 everything, 1 without blocks, 2 without a model's own limit too
HEAD, ROW = 12.0, 14.0  # the table's heights


def ink(line: Line) -> str:
    return look.GREEN if line.percent < 60 else look.AMBER if line.percent < 85 else look.RED


def when(line: Line, short: bool) -> str:
    left = line.left()
    return "" if not left else f"in {left}" if short else f"resets in {left}"


def kept(row: Row, level: int) -> list[Line]:
    return [line for line in row.lines if level < 2 or not line.model or line.near]


def name(p: QPainter | None, row: Row, x: float, box: QRectF, r: float = 7.0) -> float:
    if p is not None:
        B.head(p, Face(cli=row.cli, tint=TINTS.get(row.cli, "#b8c0d4")), QPointF(x + r + 1, box.center().y()), r, ringed=False)
        say(p, row.name, "strong", x + 2 * r + 7, box, look.TEXT)
    return x + 2 * r + 7 + wide(row.name, "strong")


def in_lines(p: QPainter | None, row: Row, box: QRectF, level: int, times: float) -> float:
    """The name, and its windows over each other: word, blocks, share."""
    x = name(p, row, box.left() + 5, box) + 9
    if not row.lines:
        if p is not None:
            say(p, row.said, "small", x, box, look.MUTED)
        return x + wide(row.said, "small") + 6
    lines = kept(row, level)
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
            much = 1.0 if line.near else times
            if much > 0 and (said := when(line, level > 0)):
                if p is not None:
                    say(p, said, "small", to + 6, band, look.MUTED, much)
                to += (6 + wide(said, "small")) * much
            end = max(end, to)
        x = end + 10
    return x - 4


def in_columns(p: QPainter | None, row: Row, box: QRectF, level: int, times: float) -> float:
    """The name, and its windows beside each other: word and share, the blocks under them."""
    x = name(p, row, box.left() + 5, box) + 10
    if not row.lines:
        if p is not None:
            say(p, row.said, "small", x, box, look.MUTED)
        return x + wide(row.said, "small") + 6
    for line in kept(row, level):
        band = box.translated(0, -5) if level == 0 else box
        share, to = f"{line.percent}%", x
        if p is not None:
            say(p, line.word, "small", x, band, B.WORD)
        to += wide(line.word, "small") + 5
        if p is not None:
            say(p, share, "number", to, band, ink(line))
        to += wide(share, "number")
        much = 1.0 if line.near else times
        if much > 0 and (said := when(line, level > 0)):
            if p is not None:
                say(p, said, "small", to + 5, band, look.MUTED, much)
            to += (5 + wide(said, "small")) * much
        to = max(to, x + BLOCKS) if level == 0 else to
        if p is not None and level == 0:
            B.cells(p, x, box.center().y() + 8, line.percent, ink(line), to - x, 4.0)
        x = to + 12
    return x - 6


def part(row: Row, draw: Callable, level: int, act: Callable[[], None], *, open_: bool, gap: float, account: str = "") -> Part:
    rest, full = draw(None, row, QRectF(), level, 0.0), draw(None, row, QRectF(), level, 1.0)

    def paint(p: QPainter, box: QRectF, one: Live, _now: float) -> None:
        B.ground(p, box, one)
        draw(p, row, box, level, max(0.0, min(1.0, (box.width() - rest) / (full - rest))) if full > rest else 0.0)

    tip = row.tip() + (f"\n{account}" if account else "")
    return Part(f"use-{row.name}", rest, paint, tip, act, full if open_ and full > rest else 0.0, gap, (row, level))


def in_table(rows: Sequence[Row], level: int, act: Callable[[], None], account: str = "") -> tuple[Part, int]:
    """One small table: a column a window with its word over it, a line a CLI; and how tall its bar is."""
    lines = {row.name: kept(row, level) for row in rows}
    words = sorted({line.word for found in lines.values() for line in found}, key=lambda word: (word not in ORDER, ORDER.index(word) if word in ORDER else 0, word))
    names = max(name(None, row, 5, QRectF(), 5.0) for row in rows)
    share = wide("100%", "small")
    blocks = BLOCKS + 6 if level == 0 else 0.0
    columns, x = {}, names + 14
    for word in words:
        said = max((wide(when(line, level > 0), "small") + 6 for found in lines.values() for line in found if line.word == word and line.near and when(line, True)), default=0.0)
        columns[word] = x
        x += max(blocks + share + said, wide(word, "small")) + 14
    full = x - 8
    full = max(full, max((names + 14 + wide(row.said, "small") + 6 for row in rows if not lines[row.name]), default=0.0))

    def paint(p: QPainter, box: QRectF, one: Live, _now: float) -> None:
        B.ground(p, box, one)
        top = box.top() + (box.height() - HEAD - ROW * len(rows)) / 2
        head = QRectF(box.left(), top, box.width(), HEAD)
        for word, at in columns.items():
            say(p, word, "small", box.left() + at, head, B.WORD)
        for k, row in enumerate(rows):
            band = QRectF(box.left(), top + HEAD + ROW * k, box.width(), ROW)
            name(p, row, box.left() + 5, band, 5.0)
            if not lines[row.name]:
                say(p, row.said, "small", box.left() + names + 14, band, look.MUTED)
            for line in lines[row.name]:
                at = box.left() + columns[line.word]
                if level == 0:
                    at = B.cells(p, at, band.center().y(), line.percent, ink(line)) + 6
                words_ = f"{line.percent}%"
                at = say(p, words_, "small", at + share - wide(words_, "small"), band, ink(line)) if level == 0 else say(p, words_, "small", at, band, ink(line))
                if line.near:
                    say(p, when(line, level > 0), "small", at + 6, band, look.MUTED)

    tip = "\n\n".join(row.tip() for row in rows) + (f"\n{account}" if account else "")
    return Part("uses", full, paint, tip, act, gap=0, says=(tuple(rows), level)), max(36, round(8 + 4 + HEAD + ROW * len(rows)))
