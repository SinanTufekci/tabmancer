"""The sidebar's token chart in real pixels: a bar a day, all as wide, apart, in proportion, on a
baseline; its cells blank where the terminal draws pixels, block characters where it does not."""

from __future__ import annotations

from tabmancer.pixelcharts import draw

QUIET, LOUD, BASE = (40, 40, 40), (220, 120, 80), (30, 30, 30)


def bars(rows: list[bytes]) -> list[tuple[int, int, int]]:
    """(left, right, height) of each bar, read off the picture's columns above the baseline."""
    height = len(rows)
    found, start = [], None
    columns = [sum(1 for y in range(height - 1) if rows[y][x]) for x in range(len(rows[0]))]
    for x, tall in enumerate([*columns, 0]):
        if tall and start is None:
            start = x
        elif not tall and start is not None:
            found.append((start, x, max(columns[start:x])))
            start = None
    return found


def test_a_bar_a_day_all_as_wide_apart_and_in_proportion():
    values = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14]
    palette, rows = draw(values, 220, 78, QUIET, LOUD, BASE)
    found = bars(rows)
    assert len(found) == 14  # a gap between every two
    widths = {right - left for left, right, _ in found}
    assert max(widths) - min(widths) <= 1  # as wide as one another (Textual's took one cell or two)
    heights = [tall for _, _, tall in found]
    assert heights == sorted(heights) and heights[-1] == 78 - 3 and abs(heights[6] - heights[-1] / 2) <= 1
    assert all(n == 1 for n in rows[-1]) and palette[1] == BASE  # the baseline, all along
    above = rows[-3]  # a pixel above the baseline: the bars' feet
    assert palette[above[found[-1][0] + 2]] == LOUD and palette[above[found[0][0] + 2]] != LOUD


def test_a_day_with_nothing_has_no_bar_and_any_other_one_shows():
    _, rows = draw([0, 0, 5, 0, 1000], 100, 40, QUIET, LOUD, BASE)
    found = bars(rows)
    assert len(found) == 2 and found[0][2] >= 2  # five tokens beside a thousand still show
    _, empty = draw([0] * 14, 220, 78, QUIET, LOUD, BASE)
    assert bars(empty) == []
