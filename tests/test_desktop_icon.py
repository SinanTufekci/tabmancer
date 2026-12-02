"""tabmancer's icon (desktop/icon.py; Sinan's pick, 2026-11-30): Bit's head drawn pixel by pixel for each size it is
shown at, never scaled: the white helmet with a dark rim all round (it holds on a light tray as on a dark one), the
orange beacon on top in the middle on a grey antenna, the dark visor with two eyes, the helmet shaded at its foot.
One QIcon holds every size; the tray and every window (run sets it as the application's) show it: that half is
checked in test_desktop_tray.
Skipped without the desktop extra (pip install "tabmancer[desktop]")."""

import importlib
import os

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication

from tabmancer.desktop import icon

INK = {name: QColor(*rgb).rgba() for name, rgb in icon.PAINTS.items()}
CLEAR = 0


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-tests"])


def pixels(image: QImage) -> dict[tuple[int, int], int]:
    image = image.convertToFormat(QImage.Format.Format_ARGB32)
    return {(x, y): image.pixel(x, y) for y in range(image.height()) for x in range(image.width())}


def named(size: int) -> dict[tuple[int, int], str]:
    """Each pixel of the head at this size by its paint's name ('' clear)."""
    names = {value: name for name, value in INK.items()}
    return {at: names.get(value, "") for at, value in pixels(icon.head(size)).items()}


def test_every_size_the_tray_and_windows_ask_for_is_drawn_for_itself(qapp):
    made = icon.app_icon()
    assert made is icon.app_icon()  # made once
    assert {16, 20, 24, 32, 48} <= set(icon.SIZES)  # the tray at 100 to 200 %, title bars, Alt+Tab
    assert sorted((s.width(), s.height()) for s in made.availableSizes()) == [(s, s) for s in sorted(icon.SIZES)]
    for size in icon.SIZES:
        drawn = made.pixmap(size, size).toImage()
        assert (drawn.width(), drawn.height()) == (size, size)
        assert pixels(drawn) == pixels(icon.head(size)), size  # the head drawn for that size, not another scaled


def test_only_its_own_paints_hard_edges_no_blend(qapp):
    for size in icon.SIZES:
        assert set(pixels(icon.head(size)).values()) <= {CLEAR, *INK.values()}, size


def test_the_white_helmet_never_meets_the_clear_round_it(qapp):
    """The dark rim all round: on a light tray the white head keeps its edge."""
    for size in icon.SIZES:
        paint = named(size)
        for (x, y), name in paint.items():
            if name in ("helmet", "shade"):
                for dx, dy in icon.SIDES:
                    assert paint.get((x + dx, y + dy), "") not in ("",), (size, x, y)
        assert "rim" in paint.values()


def test_the_beacon_is_on_top_in_the_middle_on_its_antenna(qapp):
    for size in icon.SIZES:
        paint = named(size)
        top = min(y for (x, y), name in paint.items() if name)
        row = [x for (x, y), name in paint.items() if y == top and name]
        assert top == 0 and all(paint[(x, top)] == "beacon" for x in row), size
        assert abs((min(row) + max(row) + 1) / 2 - size / 2) <= 1, size  # centred
        helmet_top = min(y for (x, y), name in paint.items() if name == "rim")
        beacon_foot = max(y for (x, y), name in paint.items() if name == "beacon")
        stalk = [y for y in range(beacon_foot + 1, helmet_top)]
        assert stalk, size  # a stalk between them
        for y in stalk:
            wide = [x for x in range(size) if paint[(x, y)] == "antenna"]
            assert len(wide) == (2 if size >= 24 else 1), (size, y)
            assert all(paint[(x, y)] in ("", "antenna") for x in range(size)), (size, y)


def test_two_eyes_alike_either_side_of_the_middle_in_the_visor(qapp):
    for size in icon.SIZES:
        paint = named(size)
        eyes = sorted(at for at, name in paint.items() if name == "eye")
        columns = sorted({x for x, _ in eyes})
        runs = [[columns[0]]]
        for x in columns[1:]:
            if x == runs[-1][-1] + 1:
                runs[-1].append(x)
            else:
                runs.append([x])
        assert len(runs) == 2, size  # two eyes, a gap between
        left, right = runs
        assert len(left) == len(right), size
        assert abs((left[0] + right[-1] + 1) / 2 - size / 2) <= 1, size  # either side of the middle
        assert {y for x, y in eyes if x in left} == {y for x, y in eyes if x in right}, size  # level
        for x, y in eyes:
            for dx, dy in icon.SIDES:
                assert paint[(x + dx, y + dy)] in ("eye", "visor"), (size, x, y)  # inside the visor


def test_the_helmet_is_lit_above_and_shaded_at_its_foot(qapp):
    for size in icon.SIZES:
        paint = named(size)
        middle = size // 2
        column = [paint[(middle, y)] for y in range(size)]
        inside = [name for name in column if name in ("helmet", "shade")]
        assert inside[0] == "helmet" and inside[-1] == "shade", size
        assert column[-1] == "rim", size  # and the rim under it


def test_the_shade_is_only_a_band_at_the_foot(qapp):
    for size in icon.SIZES:
        paint = named(size)
        helmet = [y for (x, y), name in paint.items() if name in ("helmet", "shade", "rim", "visor", "eye")]
        top, foot = min(helmet), max(helmet) + 1
        shade = [y for (x, y), name in paint.items() if name == "shade"]
        assert shade and min(shade) >= top + (foot - top) * 0.7, size  # the lower third at most, the rest lit


def test_the_visors_corners_are_rounded_from_20_and_square_below(qapp):
    for size in icon.SIZES:
        paint = named(size)
        visor = [at for at, name in paint.items() if name in ("visor", "eye")]
        left, right = min(x for x, _ in visor), max(x for x, _ in visor)
        top, foot = min(y for _, y in visor), max(y for _, y in visor)
        corner = paint[(left, top)]
        assert (corner == "visor") == (size < 20), (size, corner)  # a rounded corner shows the helmet there
        assert paint[(right, foot)] == corner, size  # and alike at the far corner
