"""W in the window (desktop/wrapped.py): the card shown as an image in its night sky; ← → the slides, 1 2 3 the
period counted again off the window's thread, f the shape, n the names, s and g saved, c copied by the window's
own clipboard, p the share menu; its words wrappedwords.py's. Offscreen, over an empty made-up week; the history,
saving and the share pages faked, every config folder in tmp. Skipped without the desktop extra
(pip install "tabmancer[desktop]")."""

import importlib
import os
from datetime import date, timedelta

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog

from tabmancer import card, history, share, wrapped, wrappedwords
from tabmancer.desktop import wrapped as W
from tabmancer.tokens import Report

ACCENT = "#d97757"
RGB = (217, 119, 87)


def empty(days: int, whole: bool = False) -> Report:
    return Report(date.today() - timedelta(days=days - 1), days, whole=whole)


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-tests"])


@pytest.fixture
def faked(tmp_path, monkeypatch):
    """Every config folder in tmp; the kept days faked. asked: the days history.collect was asked for."""
    for name in ("TABMANCER_CONFIG_DIR", "CLAUDE_CONFIG_DIR", "CODEX_HOME"):
        monkeypatch.setenv(name, str(tmp_path / name.lower()))
    asked: list = []
    monkeypatch.setattr(history, "collect", lambda days=None: asked.append(days) or
                        empty(days or 60, whole=days is None))
    return asked


def opened(qapp) -> W.WrappedDialog:
    dialog = W.WrappedDialog(None, empty(14), {}, ACCENT)
    dialog.resize(1000, 720)
    dialog.show()
    qapp.processEvents()
    return dialog


def settle(qapp, dialog) -> None:
    for _ in range(4):
        dialog.worker.settle(20)
        qapp.processEvents()


def _img_bytes(image) -> bytes:
    """Copy QImage pixel buffer while keeping the QImage instance alive."""
    return bytes(image.constBits())


def test_a_card_becomes_an_image_pixel_for_pixel(qapp):
    canvas = wrapped.draw(wrapped.week(empty(14), {}), RGB, unit=1)
    image = W.image_of(canvas)
    assert (image.width(), image.height()) == (canvas.width, canvas.height) == wrapped.SHAPES["wide"]
    for x, y in ((0, 0), (canvas.width // 2, canvas.height // 2), (canvas.width - 1, canvas.height - 1)):
        r, g, b = canvas.palette[canvas.rows[y][x]]
        assert image.pixel(x, y) == 0xFF000000 | (r << 16) | (g << 8) | b
    assert "● week" in W.pills_html(["week", "month"], "week") and "○ month" in W.pills_html(["week", "month"], "week")


def test_the_keys_turn_the_slides_the_shape_the_names_and_the_period(qapp, faked):
    dialog = opened(qapp)
    assert dialog.slide == wrapped.SLIDES[0] and dialog.shape == "wide" and "Wrapped" in dialog.heading.text()
    assert not dialog.view.grab().isNull() and dialog.view.unit() >= 1
    QTest.keyClick(dialog, Qt.Key.Key_Right)
    assert dialog.slide == wrapped.SLIDES[1]
    QTest.keyClick(dialog, Qt.Key.Key_Left)
    QTest.keyClick(dialog, Qt.Key.Key_Left)
    assert dialog.slide == wrapped.SLIDES[-1]
    QTest.keyClick(dialog, "f")
    assert dialog.shape == "story" and "● story" in dialog.shapes.text()
    assert not dialog.view.grab().isNull()
    QTest.keyClick(dialog, "n")
    assert dialog.names and "n leaves it off" in dialog.about.text()
    QTest.keyClick(dialog, "2")
    assert dialog.counting
    settle(qapp, dialog)
    assert faked == [60] and dialog.period == 30 and not dialog.counting and "● month" in dialog.heading.text()
    QTest.keyClick(dialog, "3")
    settle(qapp, dialog)
    assert faked == [60, None] and dialog.period == 0 and dialog.week.whole
    QTest.keyClick(dialog, "W")
    assert dialog.result() == QDialog.DialogCode.Rejected


def test_saving_copying_and_sharing(qapp, faked, monkeypatch, tmp_path):
    dialog = opened(qapp)
    monkeypatch.setattr(card, "save", lambda canvas, name, folder=None: tmp_path / name)
    QTest.keyClick(dialog, "s")
    assert f"Saved as {tmp_path / wrapped.filename(dialog.week, slide=dialog.slide)}" in dialog.note.text()
    dialog.note.setText("")
    dialog.save_btn.click()
    assert f"Saved as {tmp_path / wrapped.filename(dialog.week, slide=dialog.slide)}" in dialog.note.text()

    monkeypatch.setattr(wrapped, "moving", lambda week, accent, shape, slide, names=False: b"GIF89a")
    monkeypatch.setattr(card, "save_data", lambda data, name, folder=None: tmp_path / name)
    QTest.keyClick(dialog, "g")
    settle(qapp, dialog)
    assert "a GIF, for a post that takes one" in dialog.note.text()
    dialog.note.setText("")
    dialog.gif_btn.click()
    assert dialog._exporting and not dialog.gif_btn.isEnabled() and not dialog.reel_btn.isEnabled()
    dialog.save_moving()  # second call ignored while exporting
    settle(qapp, dialog)
    assert not dialog._exporting and dialog.gif_btn.isEnabled()
    assert "a GIF, for a post that takes one" in dialog.note.text()

    QApplication.clipboard().clear()
    QTest.keyClick(dialog, "c")
    copied = QApplication.clipboard().image()
    assert (copied.width(), copied.height()) == tuple(side * wrapped.UNIT for side in wrapped.SHAPES["wide"])
    assert wrappedwords.COPIED.words.split(":")[0] in dialog.note.text()

    menu = dialog.share_menu()
    keys = [action.data() for action in menu.actions() if action.data()]
    assert keys == [key for key, _, _ in wrappedwords.share_choices()]
    texts = " ".join(action.text() for action in menu.actions())
    assert all(place.label in texts for place in share.PLACES) and wrapped.words(dialog.week) in texts
    menu.deleteLater()

    dialog.share(wrappedwords.WORDS)
    assert QApplication.clipboard().text() == wrapped.words(dialog.week)
    monkeypatch.setattr(share, "share", lambda place, week, accent, slide="summary", names=False:
                        share.Shared(tmp_path / "card.png", True, "page", f"{place.label} is open."))
    dialog.share("x")
    assert "Wrapped for X: X is open." in dialog.note.text()
    dialog.share("nowhere")
    assert "Wrapped for X" in dialog.note.text()  # nothing said for a key with no place
    dialog.close()


def test_option_a_renderer_covers_all_slides_shapes_and_gif(qapp):
    from tabmancer.desktop import wrappedart

    wk = wrapped.week(empty(14), {})
    for shape, expected_size in (("wide", wrappedart.WIDE_SIZE), ("story", wrappedart.STORY_SIZE)):
        for slide in wrapped.SLIDES:
            img = wrappedart.render_image(wk, RGB, shape=shape, slide=slide)
            assert (img.width(), img.height()) == expected_size

    canvas = wrappedart.draw_canvas(wk, RGB, shape="wide", slide="summary")
    assert isinstance(canvas, card.Canvas)
    assert canvas.png()[:8] == b"\x89PNG\r\n\x1a\n"
    assert W.image_of(canvas).size().toTuple() == wrappedart.WIDE_SIZE
    assert len(canvas.rgb(0, 0)) == 3

    gif_bytes = wrappedart.moving(wk, RGB, shape="wide", slide="tokens", frames=4, scale=0.25)
    assert gif_bytes[:6] == b"GIF89a" and len(gif_bytes) > 200

    # Living animation actually updates frames across time t (dancing Bit + drifting ribbons)
    f0 = wrappedart.render_image(wk, RGB, shape="wide", slide="summary", progress=1.0, t=0.0, scale=0.35)
    f1 = wrappedart.render_image(wk, RGB, shape="wide", slide="summary", progress=1.0, t=0.35, scale=0.35)
    assert bytes(f0.constBits()) != bytes(f1.constBits())

    # Live timer inside WrappedDialog runs while shown and stops cleanly on hide
    dlg = opened(qapp)
    assert dlg.view._timer.isActive()
    dlg.hide()
    qapp.processEvents()
    assert not dlg.view._timer.isActive()
    dlg.close()

    assert wrappedart._pretty_line("CLAUDE WROTE 1.1M · ~9 NOVELS") == "Claude wrote 1.1M · ~9 novels"
    assert wrappedart._pretty_line("OVER 7 DAYS · 2H 16M A DAY") == "Over 7 days · 2h 16m a day"
    assert wrappedart._pretty_line("OPUS 87% · SONNET 11% · HAIKU 3%") == "Opus 87% · Sonnet 11% · Haiku 3%"
    assert wrappedart._pretty_line("BUSIEST DAY 2 DEC · 16.5M") == "Busiest day 2 Dec · 16.5M"


def test_a_gifs_dark_ground_keeps_its_own_shades(qapp):
    """A soft light on the dark ground, in the GIF's 256 colours: no rings of other colours round it."""
    from PySide6.QtGui import QColor, QImage

    from tabmancer.desktop import wrappedart

    ground = QImage(120, 90, QImage.Format.Format_RGB32)
    for x in range(120):
        for y in range(90):
            ground.setPixelColor(x, y, QColor(10 + x // 6, 10 + x // 12, 13 + y // 15))
    ground.setPixelColor(5, 5, QColor("#f5f4f0"))
    table = wrappedart._build_palette(ground, pinned=[RGB])
    assert RGB in table and len(table) <= 256
    drawn = wrappedart.to_canvas(ground, color_table=table)
    for x, y in ((0, 0), (40, 30), (80, 60), (119, 89)):
        there = ground.pixelColor(x, y)
        got = drawn.palette[drawn.rows[y][x]]
        assert max(abs(a - b) for a, b in zip(got, (there.red(), there.green(), there.blue()))) <= 1


def test_wrapped_v2_distinct_slides_story_poster_and_story_reel(qapp, faked, monkeypatch, tmp_path):
    from tabmancer.desktop import wrappedart

    wk = wrapped.week(empty(14), {})

    # Every one of the 6 slides renders a visually distinct layout/palette
    rendered = {
        slide: _img_bytes(wrappedart.render_image(wk, RGB, shape="wide", slide=slide, scale=0.25))
        for slide in wrapped.SLIDES
    }
    assert len(set(rendered.values())) == len(wrapped.SLIDES)

    # Story Reel renders all 6 slides with crossfades and exports cleanly via zero-dep GIF fallback
    frames = wrappedart.render_reel_frames(wk, RGB, shape="story", fps=10, per_slide_frames=3, scale=0.15)
    assert len(frames) >= len(wrapped.SLIDES) * 3
    monkeypatch.setattr(wrappedart.shutil, "which", lambda _cmd: None)
    reel_path, fmt = wrappedart.export_story_reel(frames, wk, RGB, shape="story", fps=10, folder=tmp_path)
    assert reel_path.is_file() and reel_path.read_bytes()[:6] == b"GIF89a"
    assert "GIF" in fmt

    # Dialog 'a' shortcut saves & copies the 1080x1920 All-in-One Story Poster and reveals its folder
    revealed: list = []
    monkeypatch.setattr(share, "reveal", lambda p: revealed.append(p))
    monkeypatch.setattr(card, "save", lambda canvas, name, folder=None: tmp_path / name)
    dialog = opened(qapp)
    QApplication.clipboard().clear()
    QTest.keyClick(dialog, "a")
    assert "Story Poster" in dialog.note.text()
    assert QApplication.clipboard().image().size().toTuple() == wrappedart.STORY_SIZE
    assert revealed and revealed[-1].name.endswith(".png")

    # Dialog 'v' shortcut runs whole-story reel export off-thread, copies caption, and reveals file
    monkeypatch.setattr(wrappedart, "render_reel_frames", lambda *a, **kw: frames[:4])
    monkeypatch.setattr(wrappedart, "export_story_reel",
                        lambda *a, **kw: (tmp_path / "story-reel.mp4", "MP4 Story Video"))
    QApplication.clipboard().clear()
    QTest.keyClick(dialog, "v")
    settle(qapp, dialog)
    assert "MP4 Story Video" in dialog.note.text()
    assert QApplication.clipboard().text() == wrapped.words(dialog.week)
    assert revealed[-1].name == "story-reel.mp4"
    assert dialog.reel_btn.isEnabled()

    # Share menu advertises both whole-story options while preserving data keys
    menu = dialog.share_menu()
    texts = " ".join(action.text() for action in menu.actions())
    assert "Story Video" in texts and "Story Poster" in texts
    menu.deleteLater()
    dialog.close()


def test_wrapped_new_slides_full_period_series_and_clickable_controls(qapp, faked):
    from tabmancer import tokens as T
    from tabmancer.desktop import wrappedart

    # Full-period token series never truncates 30-day or 120-day histories to 10 days
    month_wk = wrapped.week(empty(60), {}, days=30)
    title_m, vals_m, _lbls_m = wrappedart._token_series(month_wk)
    assert "30-DAY" in title_m and len(vals_m) == 30

    long_wk = wrapped.week(empty(120, whole=True), {}, days=None)
    title_l, vals_l, _lbls_l = wrappedart._token_series(long_wk)
    assert "MONTHLY" in title_l and 1 <= len(vals_l) <= 16

    # Populated report with multiple projects, extensions, and CLIs renders distinct privacy-toggled cards
    today_ord = date.today().toordinal()
    now_ts = int(W.time.time()) if hasattr(W.time, "time") else 1_796_891_365
    rep = empty(14)
    rep.clis = {"s1": "claude", "s2": "agy"}
    rep.folders = {"s1": "/demo/falcon", "s2": "/demo/nebula"}
    rep.cells = {
        ("s1", today_ord): T.Tokens(input=400, cache_write=1_000, cache_read=80_000, output=120_000),
        ("s2", today_ord): T.Tokens(input=200, cache_write=500, cache_read=10_000, output=15_000),
    }
    rep.events = [
        T.Event("s1", now_ts - 600, "claude-opus-4-6",
                T.Tokens(input=400, cache_write=1_000, cache_read=80_000, output=120_000),
                ["Bash", "Edit"], ["/demo/falcon/core.py"]),
        T.Event("s2", now_ts - 300, "gemini-4-hydrogen-high",
                T.Tokens(input=200, cache_write=500, cache_read=10_000, output=15_000),
                ["run_command"], ["/demo/nebula/view.ts"]),
    ]
    rich_wk = wrapped.week(rep, {}, opened=[])
    for shape in ("wide", "story"):
        imgs = {s: _img_bytes(wrappedart.render_image(rich_wk, RGB, shape=shape, slide=s, scale=0.2))
                for s in wrapped.SLIDES}
        assert len(set(imgs.values())) == len(wrapped.SLIDES)
    anon = _img_bytes(wrappedart.render_image(rich_wk, RGB, "wide", "projects", names=False, scale=0.25))
    named = _img_bytes(wrappedart.render_image(rich_wk, RGB, "wide", "projects", names=True, scale=0.25))
    assert anon != named

    # Dialog slide tabs, names button, save/GIF buttons, dynamic hover styling, and links all work cleanly
    dialog = W.WrappedDialog(None, empty(14), {}, "#3b82f6")
    dialog.resize(1000, 720)
    dialog.show()
    qapp.processEvents()
    assert dialog.windowTitle() == "tabmancer Wrapped"
    assert "#f0906c" not in dialog.styleSheet()
    assert dialog.save_btn.focusPolicy() == Qt.FocusPolicy.NoFocus
    assert dialog.gif_btn.focusPolicy() == Qt.FocusPolicy.NoFocus
    assert dialog.save_btn.isVisibleTo(dialog) and dialog.gif_btn.isVisibleTo(dialog)
    assert dialog.save_btn.geometry().right() < dialog.gif_btn.geometry().left()
    assert dialog.minimumSizeHint().width() <= dialog.width()
    assert set(dialog.slide_btns) == set(wrapped.SLIDES)
    dialog.slide_btns["projects"].click()
    assert dialog.slide == "projects"
    dialog.slide_btns["highlights"].click()
    assert dialog.slide == "highlights"
    dialog.names_btn.click()
    assert dialog.names and "On" in dialog.names_btn.text()

    # Live vertical 1080x1920 Story Poster preview toggle & Cache Shield / Multi-CLI summary badges
    assert dialog.preview_poster_btn.focusPolicy() == Qt.FocusPolicy.NoFocus
    dialog.preview_poster_btn.click()
    assert dialog.poster_preview is True
    assert dialog.active_view() == ("story", "summary")
    assert "1080×1920" in dialog.about.text()
    poster_img = dialog.view.picture()
    assert poster_img.size().toTuple() == wrappedart.STORY_SIZE
    dialog.slide_btns["you"].click()
    assert dialog.poster_preview is False and dialog.slide == "you"

    rich_summary = _img_bytes(wrappedart.render_image(rich_wk, RGB, "wide", "summary", scale=0.3))
    plain_wk = wrapped.week(empty(14), {}, opened=[])
    plain_summary = _img_bytes(wrappedart.render_image(plain_wk, RGB, "wide", "summary", scale=0.3))
    assert rich_summary != plain_summary  # Cache Shield & multi-CLI summary badges render distinctly

    dialog._on_link("shape:story")
    assert dialog.shape == "story"
    dialog._on_link("period:30")
    settle(qapp, dialog)
    assert dialog.period == 30
    dialog.close()
