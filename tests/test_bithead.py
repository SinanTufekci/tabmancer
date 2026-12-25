"""Bit's head without Qt (bithead.py): the pixels the window's icon and the desktop shortcut's .ico share, and the
.ico itself, read back here byte by byte as Windows reads it (the window's own icon is checked in
test_desktop_icon, which also reads this .ico with Qt's reader)."""

import os
import struct
import zlib

from tabmancer import bithead

PNG_SIGN = b"\x89PNG\r\n\x1a\n"


def entries(data: bytes) -> list[tuple[int, bytes]]:
    """The .ico's images: (its size, its bytes), as its directory lists them."""
    reserved, kind, count = struct.unpack_from("<HHH", data)
    assert (reserved, kind) == (0, 1)
    found, ends = [], 6 + 16 * count
    for index in range(count):
        wide, high, colours, zero, planes, bits, length, offset = struct.unpack_from("<BBBBHHII", data, 6 + 16 * index)
        assert wide == high and (colours, zero, planes, bits) == (0, 0, 1, 32)
        assert offset == ends  # one after another, no gap, none overlapping
        ends = offset + length
        found.append((wide or 256, data[offset:offset + length]))
    assert ends == len(data)
    return found


def read_dib(image: bytes, size: int) -> list[bytes]:
    """An icon bitmap's rows, top first, R G B A; its AND mask checked against the colours' alpha."""
    header = struct.unpack_from("<IiiHHIIiiII", image)
    assert header[:6] == (40, size, size * 2, 1, 32, 0)
    colour = image[40:40 + 4 * size * size]
    stride = (size + 31) // 32 * 4
    mask = image[40 + 4 * size * size:]
    assert len(mask) == stride * size
    rows = []
    for up in range(size):  # bottom row first
        row = colour[4 * size * up:4 * size * (up + 1)]
        bits = mask[stride * up:stride * (up + 1)]
        for x in range(size):
            clear = row[4 * x + 3] == 0
            assert bool(bits[x // 8] & (0x80 >> (x % 8))) == clear, (size, x, up)
        rows.append(b"".join(bytes((row[i + 2], row[i + 1], row[i], row[i + 3])) for i in range(0, len(row), 4)))
    return rows[::-1]


def read_png(image: bytes) -> tuple[int, list[bytes]]:
    """A PNG's size and rows (R G B A), each chunk's CRC checked; only what png() writes is read."""
    assert image.startswith(PNG_SIGN)
    at, chunks = len(PNG_SIGN), {}
    while at < len(image):
        (length,) = struct.unpack_from(">I", image, at)
        kind, data = image[at + 4:at + 8], image[at + 8:at + 8 + length]
        assert struct.unpack_from(">I", image, at + 8 + length)[0] == zlib.crc32(kind + data)
        chunks[kind] = chunks.get(kind, b"") + data
        at += 12 + length
    wide, high, depth, colour, *_ = struct.unpack(">IIBBBBB", chunks[b"IHDR"])
    assert wide == high and (depth, colour) == (8, 6) and b"IEND" in chunks
    raw = zlib.decompress(chunks[b"IDAT"])
    rows = [raw[(4 * wide + 1) * y:(4 * wide + 1) * (y + 1)] for y in range(high)]
    assert all(row[0] == 0 for row in rows)  # no filter
    return wide, [row[1:] for row in rows]


def test_the_ico_holds_each_size_drawn_for_itself_bitmaps_and_a_png_at_256():
    found = entries(bithead.ico())
    assert [size for size, _ in found] == list(bithead.ICO_SIZES)
    assert {16, 32, 48, 256} <= set(bithead.ICO_SIZES)  # lists, the desktop, Explorer's largest
    for size, image in found:
        if size >= 256:
            assert read_png(image) == (size, bithead.rgba(size))
        else:
            assert read_dib(image, size) == bithead.rgba(size), size


def test_a_small_heads_pixels_are_its_paints_and_a_large_one_is_a_picture_of_its_own():
    paints = {bytes((*rgb, 255)) for rgb in bithead.PAINTS.values()} | {bytes(4)}
    for size in bithead.ICO_SIZES:
        rows = bithead.rgba(size)
        assert len(rows) == size and all(len(row) == 4 * size for row in rows), size
        found = {row[i:i + 4] for row in rows for i in range(0, len(row), 4)}
        if size in bithead.PLANS:
            assert found <= paints and {"helmet", "mid", "shade", "rim", "visor", "eye", "beacon"} <= set(
                bithead.pixels(size).values()), size
        else:
            assert size in bithead.LARGE and len(found) > 100, size  # soft edges
    assert {*bithead.PLANS, *bithead.LARGE} == set(bithead.ICO_SIZES)


def test_the_head_fills_its_square_at_every_size():
    for size in bithead.ICO_SIZES:
        rows = bithead.rgba(size)
        solid = [(x, y) for y, row in enumerate(rows) for x in range(size) if row[4 * x + 3] > 128]
        (left, right), (top, foot) = ((min(axis), max(axis)) for axis in zip(*solid, strict=True))
        assert left <= size / 14 and right >= size - 1 - size / 14, size
        assert top <= size / 32 and foot >= size - 1 - size / 20, size


def test_when_someone_needs_you_the_beacon_is_red_the_eyes_are_wide_and_a_sign_says_how_many():
    red = {bytes((*bithead.PAINTS[name], 255)) for name in ("alert", "sign")}
    for size in bithead.ICO_SIZES:
        shots = {count: bithead.rgba(size, count) for count in (0, 1, 2, 9, 10, 11)}
        found = {count: {row[i:i + 4] for row in rows for i in range(0, len(row), 4)} for count, rows in shots.items()}
        assert not found[0] & red and all(found[count] & red for count in (1, 2, 9, 10)), size
        assert (shots[1] != shots[2] and shots[9] != shots[10]) == (size >= 20), size  # a number where there is room
        assert shots[10] == shots[11]  # 9+
        bare = bithead.rgba(size, 3, signed=False)
        assert bare not in (shots[0], shots[2]) and bare == bithead.rgba(size, 1, signed=False), size


def test_every_digit_reads_as_itself():
    assert all(len(rows) == 15 for rows in bithead.DIGITS.values()) and len(set(bithead.DIGITS.values())) == 10
    for size in (16, 20, 24, 32):
        shown = [frozenset(bithead.badge(size, count).items()) for count in range(1, 11)]
        assert len(set(shown)) == 10 and all(0 <= x < size and 0 <= y < size for one in shown for (x, y), _ in one), size


def test_a_shortcut_made_with_an_older_icon_gets_the_head_as_it_is_now(tmp_path, monkeypatch):
    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path))
    notified = []
    monkeypatch.setattr(bithead, "_notify_shell", lambda: notified.append(1))
    bithead.refresh_icos()
    assert not list(tmp_path.iterdir()) and not notified  # no shortcut: no icon
    old = tmp_path / "tabmancer-v2.ico"
    old.write_bytes(b"an older head")
    bithead.refresh_icos()
    bithead.refresh_icos()
    assert old.read_bytes() == bithead.ico() and notified == [1] and [p.name for p in tmp_path.iterdir()] == [old.name]


def test_the_ico_is_written_in_the_config_folder_and_only_again_when_it_differs(tmp_path, monkeypatch):
    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path / "config"))
    notified = []
    monkeypatch.setattr(bithead, "_notify_shell", lambda: notified.append(1))
    path = bithead.write_ico()
    assert path == tmp_path / "config" / bithead.ICO_NAME and path.read_bytes() == bithead.ico()
    assert len(notified) == 1
    os.utime(path, ns=(10**9, 10**9))
    assert bithead.write_ico() == path and path.stat().st_mtime_ns == 10**9  # the same: left as it is
    assert len(notified) == 1
    path.write_bytes(b"an older head")
    bithead.write_ico()
    assert path.read_bytes() == bithead.ico()
    assert len(notified) == 2


def test_a_large_head_has_a_dark_edge_all_round_so_it_holds_on_a_light_ground():
    """The small ones' rim is guarded in test_desktop_icon; these are pictures with soft edges."""
    for size, count in ((size, count) for size in bithead.LARGE for count in (0, 3)):
        rows = bithead.rgba(size, count)
        solid = {(x, y): tuple(row[4 * x:4 * x + 3]) for y, row in enumerate(rows) for x in range(size) if row[4 * x + 3] > 200}
        seen = {(x, y) for y, row in enumerate(rows) for x in range(size) if row[4 * x + 3] >= 40}
        edge = [at for at in solid if any((at[0] + dx, at[1] + dy) not in seen for dx, dy in bithead.SIDES)]
        assert len(edge) > size // 2 and not [at for at in edge if min(solid[at]) > 150], (size, count)
