"""Made-up stories, for the shows' tests and pictures: a week like any other, a poor one, a huge one, a month."""

from __future__ import annotations

from datetime import date, datetime, timedelta

from ...wrapstory import FIRST, MONTH, WEEK, Crew, Face, Past, Step, Story

TEAL, VIOLET, AMBER, BLUE, GREEN, PINK = "#4db6ac", "#a08ce0", "#e8c268", "#4fc3f7", "#5ed6a0", "#d48fbd"
TITLES = ("The Early Bird", "The Builder", "The Night Owl", "The Comeback Kid", "The Quiet One", "The Marathoner",
          "The Conductor", "The Weekend Warrior", "The Night Owl", "The Early Bird", "The Builder")


def _spread(total: int, over: dict[int, int], steps: int) -> tuple[int, ...]:
    whole = sum(over.values())
    return tuple(round(total * over.get(k, 0) / whole) for k in range(steps))


def _week_steps(tokens: tuple[float, ...], last: date, calls: int, parts) -> tuple[Step, ...]:
    whole = sum(tokens)
    return tuple(Step(day := last - timedelta(days=len(tokens) - 1 - k), day, round(t * 1e6), 57_120 * t / whole,
                      round(calls * t / whole), max(1, round(6 * t / max(tokens))) if t else 0, parts[k % len(parts)])
                 for k, t in enumerate(tokens))


PARTS = (((BLUE, 0.7), (AMBER, 0.3)), ((AMBER, 0.6), (BLUE, 0.4)), ((AMBER, 1.0),), ((VIOLET, 0.55), (BLUE, 0.45)),
         ((TEAL, 0.8), (BLUE, 0.2)), ((TEAL, 0.75), (VIOLET, 0.25)), ((VIOLET, 0.5), (TEAL, 0.5)))


def album(last: date = FIRST, weeks: int = 11) -> tuple[Past, ...]:
    tints = (AMBER, BLUE, VIOLET, TEAL, PINK, GREEN)
    return tuple(Past(last - timedelta(days=7 * (weeks - k)), k + 1, TITLES[k % len(TITLES)], "", tints[k % 6],
                      (k * 7 % 11 + 3) * 4_100_000, (k % 5 + 2) * 7300.0, k % 4 + 1, k * 37 % 160, 5000.0 + k * 900,
                      tuple((("claude", "agy", "codex")[j % 3], tints[(k + j) % 6], j == 0) for j in range(k % 5 + 2)))
                 for k in range(weeks))


def week() -> Story:
    """The week the ideas were drawn with: 18 to 24 December 2026."""
    s = 7
    cast = (
        Face("shop/lead", "claude", TEAL, True, 0, "lead", _spread(13_900_000, {4: 4, 5: 6, 6: 3}, s), (0, 0, 0, 0, 40, 52, 18), 10_860, True),
        Face("shop/ui", "agy", TEAL, False, 0, "ui", _spread(9_800_000, {4: 4, 5: 6, 6: 2}, s), (0, 0, 0, 0, 31, 44, 10), 8_200, True),
        Face("shop/api", "claude", TEAL, False, 0, "api", _spread(7_600_000, {4: 3, 5: 5}, s), (0, 0, 0, 0, 24, 38, 0), 6_900, True),
        Face("docs/lead", "claude", VIOLET, True, 1, "lead", _spread(5_900_000, {5: 1, 6: 4}, s), (0, 0, 0, 0, 0, 9, 33), 5_300),
        Face("shop/tests", "codex", TEAL, False, 0, "tests", _spread(4_300_000, {4: 2, 5: 4}, s), (0, 0, 0, 0, 14, 25, 0), 4_100, True),
        Face("s1", "claude", BLUE, False, None, "api-server", _spread(4_100_000, {0: 3, 1: 2}, s), (18, 9, 0, 0, 0, 0, 0), 3_900),
        Face("s2", "codex", AMBER, False, None, "cli-tool", _spread(3_900_000, {0: 1, 1: 4}, s), (6, 21, 0, 0, 0, 0, 0), 3_600),
        Face("s3", "claude", BLUE, False, None, "api-server", _spread(3_600_000, {3: 1}, s), (0, 0, 0, 22, 0, 0, 0), 3_100),
        Face("docs/writer", "agy", VIOLET, False, 1, "writer", _spread(3_300_000, {6: 1}, s), (0, 0, 0, 0, 0, 0, 24), 2_900),
        Face("s4", "agy", VIOLET, False, None, "docs-site", _spread(2_300_000, {3: 1}, s), (0, 0, 0, 14, 0, 0, 0), 2_300),
        Face("s5", "codex", AMBER, False, None, "cli-tool", _spread(1_500_000, {1: 1}, s), (0, 11, 0, 0, 0, 0, 0), 1_700),
        Face("s6", "codex", AMBER, False, None, "cli-tool", _spread(1_000_000, {2: 1}, s), (0, 0, 7, 0, 0, 0, 0), 900),
        Face("s7", "claude", BLUE, False, None, "api-server", _spread(800_000, {3: 1}, s), (0, 0, 0, 6, 0, 0, 0), 600),
        Face("s8", "agy", VIOLET, False, None, "docs-site", _spread(400_000, {2: 1}, s), (0, 0, 9, 0, 0, 0, 0), 300),
    )
    return Story(WEEK, _week_steps((4.6, 6.5, 1.4, 8.8, 12.4, 16.5, 12.2), FIRST, 485, PARTS), cast,
                 (Crew("shop", TEAL, (0, 1, 2, 4)), Crew("docs", VIOLET, (3, 8))), 14, 62_400_000, 57_120.0, 485, 41_000_000,
                 4, datetime(2026, 12, 23, 18, 10), 10_860.0, 0, 214, (0, 1, 38), 41, 1_150, 61_800, 9, 4,
                 datetime(2026, 12, 23, 8, 40), True, "The Comeback Kid", "4 sessions came back after a restart", 12, album())


def poor() -> Story:
    """Two sessions on two days, no team, nothing said between them, the first week there is."""
    cast = (Face("a", "codex", AMBER, False, None, "cli-tool", (0, 800_000, 0, 0, 0, 0, 0), (0, 21, 0, 0, 0, 0, 0), 2_400),
            Face("b", "claude", BLUE, False, None, "api-server", (0, 0, 0, 0, 300_000, 0, 0), (0, 0, 0, 0, 12, 0, 0), 900))
    steps = _week_steps((0, 0.8, 0, 0, 0.3, 0, 0), FIRST, 33, (((AMBER, 1.0),), ((AMBER, 1.0),), (), (), ((BLUE, 1.0),), (), ()))
    return Story(WEEK, steps, cast, (), 2, 1_100_000, 3_300.0, 33, None, 1, None, 2_400.0, 0, 0, None, 6, 80, 2_100, 0,
                 title="The Quiet One", why="2 sessions, and room for more")


def huge() -> Story:
    """Ninety sessions in nine teams, twenty at once."""
    tints = (TEAL, VIOLET, AMBER, BLUE, GREEN, PINK)
    cast, crews = [], []
    for c in range(9):
        crews.append(Crew(f"team-{c + 1}", tints[c % 6], tuple(range(c * 4, c * 4 + 4))))
        for m in range(4):
            much = (40 - c * 4 - m) * 900_000
            cast.append(Face(f"t{c}m{m}", ("claude", "agy", "codex")[(c + m) % 3], tints[c % 6], m == 0, c,
                             ("lead", "ui", "api", "tests")[m], _spread(much, {(c + k) % 7: k + 1 for k in range(3)}, 7),
                             _spread(1700 - c * 100, {(c + k) % 7: k + 1 for k in range(3)}, 7), 9000.0 + 700 * m, c < 5))
    return Story(WEEK, _week_steps((90, 110, 60, 140, 170, 190, 140), FIRST, 61_400, PARTS), tuple(cast), tuple(crews), 90,
                 900_000_000, 302_000.0, 61_400, 610_000_000, 20, datetime(2026, 12, 22, 16, 5), 97_200.0, 2, 7_550, (4, 5, 313),
                 310, 8_700, 476_600, 299, 37, datetime(2026, 12, 22, 9, 2), True, "The Conductor", "20 sessions at work at once",
                 38, album(weeks=37))


def month() -> Story:
    """Four weeks, the last of them week()."""
    one = week()
    starts = [FIRST - timedelta(days=27 - 7 * k) for k in range(4)]
    steps = tuple(Step(a, a + timedelta(days=6), t, 40_000.0 + 9_000 * k, 300 + 90 * k, 8 + 2 * k, PARTS[k + 2])
                  for k, (a, t) in enumerate(zip(starts, (22_000_000, 35_100_000, 41_000_000, 62_400_000))))
    cast = tuple(Face(f.key, f.cli, f.tint, f.lead, f.crew, f.name,
                      tuple(round(f.tokens * w) for w in ((0, 0, 0.3, 0.7) if f.crew is not None else (0.5, 0.3, 0.2, 0))),
                      tuple(round(sum(f.calls) * w) for w in ((0, 0, 0.3, 0.7) if f.crew is not None else (0.5, 0.3, 0.2, 0))),
                      f.seconds * 2, f.back) for f in one.cast)
    return Story(MONTH, steps, cast, one.crews, 41, 160_500_000, 214_000.0, 1_740, 120_000_000, 6, datetime(2026, 12, 15, 17, 30),
                 14_500.0, 3, 611, (0, 1, 97), 160, 4_700, 201_000, 31, 9, one.back_at, True, "The Marathoner",
                 "One session at work for 4h 02m without a long pause", 3)


STORIES = {"week": week, "poor": poor, "huge": huge, "month": month}
