"""Bit in real pixels: asking the terminal, the Sixel images themselves, and sending them right
after Textual's updates, never over a dialog."""

import re

import pytest

from tabmancer import bitart, bitmoves, sixel


def decode(data: str) -> tuple[list[list[tuple[int, int, int]]], int, int]:
    """A Sixel image back to its pixels (as percent colours), to check the encoding."""
    body = data[data.index("q") + 1:data.rindex("\x1b\\")]
    width, height = (int(v) for v in re.match(r'"\d+;\d+;(\d+);(\d+)', body).groups())
    body = re.sub(r'^"[\d;]+', "", body)
    colours = {int(n): (int(r), int(g), int(b)) for n, r, g, b in re.findall(r"#(\d+);2;(\d+);(\d+);(\d+)", body)}
    body = re.sub(r"#\d+;2;\d+;\d+;\d+", "", body)
    grid = [[None] * width for _ in range(height)]
    x = top = 0
    colour = None
    for token in re.findall(r"#\d+|!\d+[?-~]|[?-~$-]", body):
        if token.startswith("#"):
            colour = colours[int(token[1:])]
        elif token == "$":
            x = 0
        elif token == "-":
            x, top = 0, top + 6
        else:
            count, char = (int(token[1:-1]), token[-1]) if token.startswith("!") else (1, token)
            bits = ord(char) - 63
            for i in range(count):
                for k in range(6):
                    if bits >> k & 1 and top + k < height:
                        grid[top + k][x + i] = colour
            x += count
    return grid, width, height


def percent(colour):
    return tuple(round(c * 100 / 255) for c in colour)


def test_an_image_decodes_back_to_its_pixels():
    frame = bitmoves.frame("cheer", bitmoves.Context(beat=5, frame=5))
    pixels = bitart.frame_pixels(frame)
    back = (16, 16, 16)
    grid, width, height = decode(sixel.encode(pixels, back))
    assert (width, height) == bitart.size() == (110, 78)
    assert all(grid[y][x] == percent(pixels[y][x] or back) for y in range(height) for x in range(width))


def test_more_colours_than_registers_take_the_nearest():
    rows = [[(i, 255 - i, (i * 7) % 256) for i in range(300)]] * 6
    data = sixel.encode(rows, (0, 0, 0))
    assert len(re.findall(r"#\d+;2;", data)) == sixel.MOST
    grid, _, _ = decode(data)
    assert all(cell is not None for cell in grid[0])


@pytest.mark.parametrize(("answer", "found"), [
    ("\x1b[?61;6;7;22;23;24;28;32;42c", False), ("\x1b[?62;4;9;22c", True), ("garbage", False)])
def test_sixel_is_in_the_device_attributes_or_not(answer, found):
    assert sixel.sixel_in(answer) is found


def test_the_cell_size_comes_from_the_answer():
    assert sixel.cell_in("\x1b[6;20;10t\x1b[?62;4c") == (10, 20)
    assert sixel.cell_in("\x1b[6;2;1t") is None  # nonsense: no
    assert sixel.cell_in("") is None


@pytest.mark.parametrize(("env", "wt", "answer", "window", "cell"), [
    ("0", True, "\x1b[6;20;10t\x1b[?62;4c", None, None),           # turned off
    (None, True, "\x1b[?62;4c", None, (10, 20)),                     # Windows Terminal: its own cell size
    (None, False, "\x1b[?62;4c", None, None),                        # Sixel, but no cell size known: no
    (None, False, "\x1b[?62;4c", (9, 19), (9, 19)),                  # ...known from the window's pixels
    (None, False, "\x1b[6;16;8t\x1b[?62;4c", (9, 19), (8, 16)),      # another terminal, saying its size
    (None, False, "\x1b[6;16;8t\x1b[?62;22c", None, None),           # its size, but no Sixel
    ("1", False, "", None, (10, 20)),                                # turned on by hand
])
def test_the_terminal_is_asked_once(monkeypatch, env, wt, answer, window, cell):
    monkeypatch.setattr(sixel, "window_cell", lambda: window)
    if env is None:
        monkeypatch.delenv("TABMANCER_SIXEL", raising=False)
    else:
        monkeypatch.setenv("TABMANCER_SIXEL", env)
    if wt:
        monkeypatch.setenv("WT_SESSION", "x")
    else:
        monkeypatch.delenv("WT_SESSION", raising=False)
    asked = []
    monkeypatch.setattr(sixel, "_ask", lambda question: asked.append(question) or answer)
    found = sixel.probe()
    assert (found.cell if found else None) == cell
    sixel.probe()
    assert len(asked) <= 1  # once


def test_a_font_made_bigger_or_smaller_measures_the_cell_again(monkeypatch):
    monkeypatch.setattr(sixel, "window_cell", lambda: None)
    monkeypatch.setattr(sixel, "_terminal", None)
    assert not sixel.resized(100, 40, (900, 760))  # no Sixel: nothing to measure
    monkeypatch.setattr(sixel, "_terminal", sixel.Terminal((10, 20), sync=True))
    assert sixel.resized(100, 40, (900, 760)) and sixel.terminal() == sixel.Terminal((9, 19), sync=True)
    assert not sixel.resized(100, 40, (905, 770))  # the same cell
    assert not sixel.resized(100, 40) and sixel.terminal().cell == (9, 19)  # nothing said: it stays
    monkeypatch.setattr(sixel, "window_cell", lambda: (12, 24))  # what the system has
    assert sixel.resized(80, 30) and sixel.terminal().cell == (12, 24)
    assert not sixel.resized(80, 30, (80, 30))  # one pixel a cell: nonsense, not taken


def test_the_feet_stand_inside_bits_place_whatever_the_cell():
    assert bitart.scale(bitart.WT_CELL) == (1.0, 1.0)  # Windows Terminal: as drawn
    for cell in [(width, height) for width in range(5, 17) for height in range(10, 33)]:
        assert bitart.GROUND * bitart.scale(cell)[1] <= bitart.size(cell)[1], cell


def test_synchronized_output_comes_from_the_answer():
    assert sixel.sync_in("\x1b[?2026;2$y\x1b[?62;4c")
    assert not sixel.sync_in("\x1b[?2026;0$y\x1b[?62;4c")
    assert not sixel.sync_in("\x1b[?62;4c")


def test_a_kitty_picture_carries_its_pixels_clear_around_them_and_its_id():
    import base64
    import zlib

    palette = [None, (255, 0, 0), (0, 0, 255)]
    rows = [bytes([0, 1, 2]), bytes([2, 1, 0])]
    data = sixel.encode_kitty(palette, rows, 7301)
    assert data.startswith("\x1b_Ga=T,f=32,s=3,v=2,i=7301,p=1,o=z,q=2,C=1,m=0;") and data.endswith("\x1b\\")
    pixels = zlib.decompress(base64.standard_b64decode(data.split(";", 1)[1][:-2]))
    assert pixels[:12] == bytes([0, 0, 0, 0, 255, 0, 0, 255, 0, 0, 255, 255])  # clear, red, blue
    assert sixel.kitty_delete(7301) == "\x1b_Ga=d,d=I,i=7301,q=2\x1b\\"
    assert sixel.kitty_in("\x1b_Gi=31;OK\x1b\\x1b[?62;22c") and not sixel.kitty_in("\x1b[?62;22c")
