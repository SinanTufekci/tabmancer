"""Space's left panel: Projects with the small faces of its open sessions, Tokens in Stats' colours, and the minimap's
places beside it (rail.py, spacecanvas.LeftHud, statshues.week_of)."""

from __future__ import annotations

import importlib
import os
import time
from datetime import date, timedelta

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QFontMetricsF
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from tabmancer import demo, shutdowns, tokens
from tabmancer import viewmodel as VM
from tabmancer.desktop import frame, look, main, rail, statshues
from tabmancer.desktop.graphspace import TINTS
from tabmancer.sessions import folder_key

look.fonts_for_offscreen()


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-leftpanel-tests"])


@pytest.fixture
def window(qapp, tmp_path, monkeypatch):
    for name in frame.DEMO_ENV:
        monkeypatch.setenv(name, os.environ.get(name, ""))
    live = demo.prepare(tmp_path)
    for module, name, value in demo.stand_ins(tmp_path, live, lambda words: None):
        monkeypatch.setattr(module, name, value)
    monkeypatch.setattr(shutdowns, "open_at_shutdown", lambda listed, times: set())
    win = main.MainWindow(start=False, demo=True, workspace="canvas")
    win.resize(1660, 920)
    win.show()
    win.poll()
    deadline = time.monotonic() + 20.0
    while win.waiting and time.monotonic() < deadline:
        qapp.processEvents()
        time.sleep(0.02)
    qapp.processEvents()
    yield win
    win.settle()
    win.close()
    win.deleteLater()
    qapp.processEvents()


def line(projects: rail.ProjectList, name: str) -> int:
    return next(k for k, row in enumerate(projects.rows) if row.name == name)


# --- faces ------------------------------------------------------------------------------------------------


def test_an_open_projects_line_has_the_faces_space_gives_its_sessions(qapp, window) -> None:
    projects, space = window.rail.projects, window.teams.space
    shown, more, _ = projects.places(line(projects, "shop"))
    assert [one.name for _, one in shown] == ["lead", "api", "ui", "tests"] and not more
    heads = {n.session: n for n in space.space.alive()}
    for _, one in shown:
        assert (one.state, one.cli, one.tint) == (heads[one.session].state, heads[one.session].cli, space.colour_of(heads[one.session]))
    assert {one.state for _, one in shown} >= {"working", "idle", "needs"}
    assert projects.places(line(projects, "web-app"))[0] == []  # none open: its number
    needs = shown[3][1]
    window.teams.answered_here(needs.session, "Yes")  # it stands otherwise in Space: here too, without a new read
    assert next(n.state for n in space.space.alive() if n.session == needs.session) == projects.places(line(projects, "shop"))[0][3][1].state


def test_a_click_on_a_face_picks_its_session_and_beside_it_the_project(qapp, window) -> None:
    projects = window.rail.projects
    at = line(projects, "shop")
    (_, _), (spot, api), *_ = projects.places(at)[0]
    assert "api of team shop" in projects.face_tip(api) and "at work" in projects.face_tip(api)
    QTest.mouseClick(projects, Qt.MouseButton.LeftButton, pos=spot.toPoint())
    assert window.project == VM.ALL_PROJECTS and window.canvas.preview_open and window.drawer.key == api.session
    assert window.teams.space.chosen == "shop/api"
    QTest.mouseClick(projects, Qt.MouseButton.LeftButton, pos=QPointF(60, spot.y()).toPoint())
    assert window.project == projects.rows[at].key


@pytest.mark.parametrize("width", [194, 232, 420])
@pytest.mark.parametrize("name", ["shop", "a-project-with-quite-a-long-name-of-its-own"])
def test_as_many_faces_as_fit_and_then_a_number(qapp, width, name) -> None:
    projects = rail.ProjectList(look.ACCENT)
    projects.resize(width, 100)
    projects.set([VM.ProjectRow(VM.ALL_PROJECTS, "All projects", 30), VM.ProjectRow("p", name, 30, "open", "±↑")], VM.ALL_PROJECTS)
    crew = [rail.Face(f"s{k}", "shop", f"m{k}", "claude", "needs" if k == 28 else "idle", TINTS[0]) for k in range(29)]
    projects.set_faces({"p": crew}, {"p": 30})  # one of them has no head in Space
    shown, more, end = projects.places(1)
    assert len(shown) >= 1 and len(shown) + more == 30
    assert "m28" in [one.name for _, one in shown]  # the one that needs you is among them
    assert [one.name for _, one in shown] == [one.name for one in crew if one in [f for _, f in shown]]  # in their order
    xs = [spot.x() for spot, _ in shown]
    assert xs == sorted(xs) and xs[-1] + rail.FACE < width - 10
    wide = QFontMetricsF(look.ui_font(9, True)).horizontalAdvance(name)
    assert end - 30 >= min(wide, 50) and xs[0] - rail.FACE > end  # the name is there, then git's signs, then the faces
    assert not projects.grab().isNull()
    projects.deleteLater()


# --- tokens -----------------------------------------------------------------------------------------------


def week_report() -> tokens.Report:
    last = date.today()
    first = last - timedelta(days=6)
    cells, folders = {}, {}
    for k in range(9):  # nine projects: six have a colour
        folders[f"s{k}"] = f"C:/dev/p{k}"
        for day in range(7):
            cells[f"s{k}", (first + timedelta(days=day)).toordinal()] = tokens.Tokens(input=(9 - k) * 1000 * (day + 1))
    return tokens.Report(first=first, days=7, cells=cells, folders=folders)


def test_a_days_bar_is_all_of_it_by_project_in_one_order() -> None:
    report, known = week_report(), {}
    week = statshues.week_of(report, {}, [("crew", "C:/dev/p2", 5)], {"crew": TINTS[4]}, known)
    assert [sum(much for *_, much in parts) for parts in week.days] == [use.total for use in report.daily()]
    assert [name for _, name, _ in week.days[0]] == [f"p{k}" for k in range(statshues.SHOWN)] + [statshues.OTHERS_WORDS]
    assert week.days[0][-1][0] == statshues.OTHERS and len({hue for hue, *_ in week.days[3]}) == statshues.SHOWN + 1
    assert week.hues[folder_key("C:/dev/p2")] == statshues.FILLS[TINTS[4]]  # its team's in Space
    again = statshues.week_of(report, {}, [("crew", "C:/dev/p2", 5)], {"crew": TINTS[0]}, known)
    assert again.hues == week.hues  # a colour once given stays


def test_the_bars_wear_the_colours_of_stats(qapp, window) -> None:
    from PySide6.QtWidgets import QDialog

    from tabmancer.desktop.stats import StatsDialog

    panel = window.token_panel
    mine = panel._hues[2].hues
    assert mine and [sum(much for *_, much in parts) for parts in panel.week.parts] == [entry.total for entry in panel.week.days]
    window.stats_key()
    dialog = window.findChild(StatsDialog)
    try:
        assert dialog.projects_had is panel.had
        deadline = time.monotonic() + 20.0
        while dialog.drawn is None and time.monotonic() < deadline:
            qapp.processEvents()
            time.sleep(0.02)
        colours = dialog.drawn.colours
        both = [key for key in colours.tints if key in mine]
        assert both and all(colours.hue(key) == mine[key] for key in both)
    finally:
        for one in window.findChildren(QDialog):
            one.close()
    row = next(row for row in window.rail.projects.rows if row.key in mine)
    window.set_project(row.key)
    assert {hue for parts in panel.week.parts for hue, *_ in parts} == {mine[row.key]}


def test_the_pointer_on_a_part_says_its_project_and_the_tip_the_average_and_the_peak(qapp, window) -> None:
    panel = window.token_panel
    week = panel.week
    day = max(range(7), key=lambda k: len(week.parts[k]))
    box, _, name, much = week.boxes(day)[0]
    plain = panel.summary_lbl.text()
    assert "7d " in plain and panel.usual_lbl.text().endswith("% to usual")
    QTest.mouseMove(week, box.center().toPoint())
    assert name in panel.summary_lbl.text() and tokens.human(much) in panel.summary_lbl.text() and panel.usual_lbl.isHidden()
    tip = week.tip_at(box.center())
    assert tip.startswith(f"{name}: ") and "average " in tip and "peak " in tip
    week.leaveEvent(QEvent(QEvent.Type.Leave))
    assert panel.summary_lbl.text() == plain and panel.usual_lbl.isVisible()


# --- the panel --------------------------------------------------------------------------------------------


@pytest.mark.parametrize("size", [(1660, 920), (1180, 720)])
def test_nothing_of_it_is_cut(qapp, window, size) -> None:
    window.resize(*size)
    for _ in range(3):
        qapp.processEvents()
    rail = window.rail
    over = rail.widget().height() - rail.viewport().height()
    assert rail.verticalScrollBar().maximum() == over  # whole, or with letters taller than here scrolled to its end
    assert over == 0 or size[1] == 720
    assert window.token_panel.summary_lbl.isVisible() and window.token_panel.week.height() >= 64
    left = window.canvas.left_hud
    assert left.expanded.sizeHint().height() <= left.height()


@pytest.mark.parametrize("letters", [7.4, 8.2, 8.9, 9.6])
def test_projects_whole_again_after_its_scroll_bar_was_in_sight(qapp, window, monkeypatch, letters) -> None:
    """The bar takes room from the key, which then may need a line more: that line must not keep the bar there."""
    monkeypatch.setattr(rail.Legend, "SIZE", letters)
    shown = window.rail
    shown.setParent(None)
    shown.show()
    for width in range(200, 250):
        whole = shown.height_in(10_000, width)
        for height in (whole - 60, whole):
            shown.resize(width, height)
            for _ in range(3):
                qapp.processEvents()
            assert shown.verticalScrollBar().isVisible() == (height < whole), (width, height)
        inside = shown.widget()
        assert shown.viewport().height() == inside.height() == inside.sizeHint().height() == whole, width


def test_folded_it_counts_the_projects_of_each_mark(qapp, window) -> None:
    left, projects = window.canvas.left_hud, window.rail.projects
    left.set_collapsed(True)
    qapp.processEvents()
    assert left.pill.marks == projects.counted() == [("●", look.RED, 2), ("●", look.GREEN, 1), ("●", look.BLUE, 1), ("▲", look.AMBER, 4)]
    assert left.pill.width() >= left.pill.sizeHint().width() and "today" in left.pill.toolTip()


@pytest.mark.parametrize("size", [(1000, 640), (1180, 720), (1400, 860), (1900, 1000)])
@pytest.mark.parametrize("preview", [False, True])
def test_the_minimap_never_stands_over_a_panel(qapp, window, size, preview) -> None:
    canvas = window.canvas
    window.resize(*size)
    if preview:
        canvas.open_preview("Preview")
    for _ in range(3):
        qapp.processEvents()
    canvas._minimap_wanted = canvas.minimap_hud._dragging = True
    canvas.layout_huds()
    mini = canvas.minimap_hud
    if mini.isVisible():
        others = (canvas.left_hud, canvas.activity_hud, canvas.right_hud, canvas.bottom_hud, canvas.zoom_hud, canvas.top_hud)
        assert not [hud for hud in others if hud.isVisible() and hud.geometry().intersects(mini.geometry())]
        assert mini.x() < size[0] * 0.3 or mini.geometry().right() > size[0] * 0.5
    else:
        assert size[0] < 1400
