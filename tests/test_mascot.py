from tabmancer import blocks
from tabmancer.blocks import OCTANTS


def test_octant_cells_pick_two_colours_and_the_right_pattern():
    white, dark = "#ffffff", "#123456"
    char, fg, bg = blocks.octant_cell([white, white] + [blocks.BACKGROUND] * 6)  # the top row only
    assert (fg, bg) == (white, blocks.BACKGROUND) and char == OCTANTS[0b11]
    char, fg, bg = blocks.octant_cell([white] * 4 + [dark] * 4)  # two colours, no background
    assert char == "▀" and {fg, bg} == {white, dark}
    char, fg, bg = blocks.octant_cell([white] + [blocks.BACKGROUND] * 7)  # one pixel: its own character
    assert char == "\U0001CEA8" and (fg, bg) == (white, blocks.BACKGROUND)
    assert len(set(OCTANTS)) == 256
