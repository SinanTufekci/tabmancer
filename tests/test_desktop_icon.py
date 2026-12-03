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

from PySide6.QtGui import QColor, QIcon, QImage
from PySide6.QtWidgets import QApplication
from qt_later import later  # noqa: F401  (a fixture)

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
    """The dark rim all round: on a light tray the white head and ears keep their edge."""
    shell = ("crown", "helmet", "mid", "shade", "ear", "ear_shade")
    for size in icon.SIZES:
        paint = named(size)
        for (x, y), name in paint.items():
            if name in shell:
                for dx, dy in icon.SIDES:
                    assert paint.get((x + dx, y + dy), "") not in ("",), (size, x, y)
        assert "rim" in paint.values()


def test_the_beacon_is_on_top_in_the_middle_on_its_antenna(qapp):
    beacon_paints = ("beacon", "beacon_hi", "beacon_shine", "beacon_rim")
    antenna_paints = ("antenna", "antenna_hi")
    for size in icon.SIZES:
        paint = named(size)
        beacon_pts = [at for at, name in paint.items() if name in beacon_paints]
        assert beacon_pts, size
        bx = [x for x, _ in beacon_pts]
        assert abs((min(bx) + max(bx) + 1) / 2 - size / 2) <= 1, size  # centred
        beacon_foot = max(y for _, y in beacon_pts)
        stalk_pts = [at for at, name in paint.items() if name in antenna_paints]
        assert stalk_pts, size
        sx = [x for x, _ in stalk_pts]
        assert abs((min(sx) + max(sx) + 1) / 2 - size / 2) <= 1, size
        visor_top = min(y for (_, y), name in paint.items() if name in ("visor", "visor_edge"))
        assert beacon_foot < min(y for _, y in stalk_pts) <= max(y for _, y in stalk_pts) < visor_top, size


def test_two_eyes_alike_either_side_of_the_middle_in_the_visor(qapp):
    eye_paints = ("eye", "eye_shine")
    visor_paints = ("visor", "visor_edge", "glint", "eye", "eye_shine")
    for size in icon.SIZES:
        paint = named(size)
        eyes = sorted(at for at, name in paint.items() if name in eye_paints)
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
                assert paint[(x + dx, y + dy)] in visor_paints, (size, x, y)  # inside the visor


def test_the_helmet_is_lit_above_and_shaded_at_its_foot(qapp):
    for size in icon.SIZES:
        paint = named(size)
        middle = size // 2
        column = [paint[(middle, y)] for y in range(size)]
        inside = [name for name in column if name in ("crown", "helmet", "mid", "shade")]
        assert inside[0] in ("crown", "helmet") and inside[-1] == "shade", size
        bottom = max(y for y, name in enumerate(column) if name)
        assert column[bottom] == "rim", size  # dark rim under the chin


def test_the_shade_is_only_a_band_at_the_foot(qapp):
    for size in icon.SIZES:
        paint = named(size)
        helmet = [y for (x, y), name in paint.items() if name in ("crown", "helmet", "mid", "shade", "rim", "visor", "eye")]
        top, foot = min(helmet), max(helmet) + 1
        shade = [y for (x, y), name in paint.items() if name == "shade"]
        assert shade and min(shade) >= top + (foot - top) * 0.65, size


def test_the_visors_corners_are_rounded(qapp):
    visor_paints = ("visor", "visor_edge", "glint", "eye", "eye_shine")
    for size in icon.SIZES:
        paint = named(size)
        visor = [at for at, name in paint.items() if name in visor_paints]
        left, right = min(x for x, _ in visor), max(x for x, _ in visor)
        top, foot = min(y for _, y in visor), max(y for _, y in visor)
        if size >= 30:
            assert paint[(left, top)] not in visor_paints, size
            assert paint[(right, foot)] not in visor_paints, size


class Windows:
    """ctypes.windll as Windows has it, for the application ID asked of the taskbar."""

    def __init__(self, answer: int = 0, error: type[Exception] | None = None) -> None:
        self.asked: list[str] = []
        self.answer, self.error = answer, error
        self.shell32 = self

    def SetCurrentProcessExplicitAppUserModelID(self, name: str) -> int:
        self.asked.append(name)
        if self.error is not None:
            raise self.error("no taskbar")
        return self.answer


def test_on_windows_the_process_is_given_tabmancers_own_taskbar_id(monkeypatch):
    """Python's own group on the taskbar (and its plain icon) takes every window run by python(w).exe, Bit's icon
    or not (measured on a real taskbar): the process says it is tabmancer, so its windows are a group of their own."""
    monkeypatch.setattr(icon.sys, "platform", "win32")
    windows = Windows()
    monkeypatch.setattr(icon.ctypes, "windll", windows, raising=False)
    assert icon.set_app_id() is True and windows.asked == [icon.APP_ID] and icon.APP_ID == "Tabmancer.Desktop"
    monkeypatch.setattr(icon.ctypes, "windll", Windows(answer=1), raising=False)
    assert icon.set_app_id() is False  # not S_OK: said so, nothing else breaks
    monkeypatch.setattr(icon.ctypes, "windll", Windows(error=OSError), raising=False)
    assert icon.set_app_id() is False
    monkeypatch.delattr(icon.ctypes, "windll", raising=False)  # no windll at all
    assert icon.set_app_id() is False


def test_elsewhere_there_is_no_taskbar_id_to_give(monkeypatch):
    windows = Windows()
    monkeypatch.setattr(icon.ctypes, "windll", windows, raising=False)
    monkeypatch.setattr(icon.sys, "platform", "linux")
    assert icon.set_app_id() is False and windows.asked == []


def test_use_sets_the_id_and_the_icon_on_the_application(qapp, monkeypatch):
    told = []
    monkeypatch.setattr(icon, "set_app_id", lambda: told.append(1) or True)
    qapp.setWindowIcon(QIcon())
    icon.use(qapp)
    assert told == [1] and qapp.windowIcon().cacheKey() == icon.app_icon().cacheKey()


class Stop(Exception):
    pass


@pytest.mark.parametrize("which", ["dashboard", "monitor"])
def test_both_windows_runs_call_it_once_the_application_is_made(qapp, later, monkeypatch, which):  # noqa: F811
    """The dashboard's run and the monitor's (a process of its own with `desktop --monitor`) each give the
    application its icon and id before any window: stopped there, no window is made."""
    from tabmancer.desktop import main, monitor

    seen = []

    def spy(app):
        seen.append(app)
        raise Stop

    monkeypatch.setattr(icon, "use", spy)
    later(4000, qapp.quit)  # a run that went on without calling it ends here, never hangs the suite
    with pytest.raises(Stop):
        main.run(demo=True) if which == "dashboard" else monitor.run("", demo=True)
    assert seen == [QApplication.instance()]


def test_the_desktop_shortcuts_ico_is_the_windows_icon_read_back_by_qt(qapp):
    """The .ico the shortcut points at (bithead), read with Qt's own .ico reader as a program reads it: each size
    the window draws for itself is there, pixel for pixel, and the larger ones keep its paints."""
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice
    from PySide6.QtGui import QImageReader

    from tabmancer import bithead

    data = QByteArray(bithead.ico())
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.ReadOnly)
    reader = QImageReader(buffer, b"ico")
    read = {}
    for index in range(reader.imageCount()):
        assert reader.jumpToImage(index)
        image = reader.read()
        assert not image.isNull(), (index, reader.errorString())
        read[image.width()] = image
    assert sorted(read) == sorted(bithead.ICO_SIZES)
    for size in set(icon.SIZES) & set(bithead.ICO_SIZES):
        assert pixels(read[size]) == pixels(icon.head(size)), size
    for size in (128, 256):
        assert pixels(read[size]) == pixels(icon.head(size)), size  # the same pixels at sizes the tray never asks
        assert set(pixels(read[size]).values()) <= {CLEAR, *INK.values()}, size
