"""The stats screen's charts, BY DAY and the hours of the week, in real pixels where the terminal
draws them: tiles and bars in their places, their cells left blank for the picture; elsewhere, and
while a picture cannot be shown (scrolled partly out of sight), the block characters of
`tabmancer stats`."""

from __future__ import annotations

from tabmancer.pixelcharts import draw_bars, draw_week

LOW, HIGH, NONE, ACCENT = (26, 26, 26), (217, 119, 87), (58, 58, 58), (217, 119, 87)
CELL = (10, 20)


def test_the_hours_of_the_week_are_tiles_in_their_hours_places_and_dots_where_none_was():
    slots = [[0.0] * 24 for _ in range(7)]
    slots[0][9] = 1800.0  # Monday at nine
    slots[4][15] = 3600.0  # Friday at three, the most
    palette, rows = draw_week(slots, CELL, 720, 138, LOW, HIGH, NONE)
    assert len(rows) == 138 and len(rows[0]) == 720

    def at(x, y):
        return palette[rows[y][x]]

    side = 16  # two cells across less a gap, as high as a row less a gap
    for day, hour in ((0, 9), (4, 15)):
        left, top = hour * 30 + 2, day * 20 + 2  # over the first two of the hour's three cells
        assert at(left + side // 2, top + side // 2) not in (None, NONE)
        assert at(left, top) is None and at(left + side - 1, top + side - 1) is None  # corners rounded off
        assert at(left + side // 2, top - 1) is None and at(left + side, top + side // 2) is None  # a gap round it
    assert at(15 * 30 + 10, 4 * 20 + 10) == HIGH  # the busiest in the accent
    monday = at(9 * 30 + 10, 10)
    assert monday != HIGH and all(low < c < high for low, c, high in zip(LOW, monday, HIGH))  # half of it: between
    assert at(3 * 30 + 10, 2 * 20 + 10) == NONE and at(3 * 30 + 4, 2 * 20 + 4) is None  # a small dot, no tile
    _, empty = draw_week([[0.0] * 24 for _ in range(7)], CELL, 720, 138, LOW, HIGH, NONE)
    assert sum(1 for row in empty for n in row if n) == 7 * 24 * 4  # nothing worked: a dot an hour


def test_the_bars_are_as_long_as_their_values_a_row_each_with_round_ends():
    palette, rows = draw_bars([10.0, 5.0, 0.0, 2.5], CELL, 240, 78, ACCENT)

    def length(row_of_cells):
        middle = rows[row_of_cells * 20 + 10]
        return max((x + 1 for x, n in enumerate(middle) if n), default=0)

    assert [length(n) for n in range(4)] == [240, 120, 0, 60]
    assert palette[rows[10][5]] == ACCENT
    thick = [y for y in range(20) if rows[y][100]]
    assert len(thick) == 12 and thick[0] == 4  # the middle of its row of cells: rows apart
    assert not rows[thick[0]][239] and rows[10][239]  # its end rounded off
    _, tiny = draw_bars([1000.0, 0.01], CELL, 240, 38, ACCENT)
    assert any(tiny[30])  # any value above nothing shows
