"""The Sessions panel's List and Live views (desktop/table.py): rowwords' rows as a widget, their places, the pick,
the pointer, what is painted when, on made-up sessions. What a row says is test_desktop_listrows, how it is drawn
test_desktop_listdraw, what a person can do test_desktop_list_does. Skipped without the desktop extra (pip install
"tabmancer[desktop]")."""

import importlib
import os
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

from PySide6.QtCore import QEvent, QObject, QPoint, QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QAccessible, QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from tabmancer import rowwords, teams
from tabmancer import viewmodel as VM
from tabmancer.desktop import jobgear, listdraw, listmotion, look, table
from tabmancer.sessions import Exit, Session, Status

look.fonts_for_offscreen()
ACCENT = "#d97757"


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication(["tabmancer-tests"])


def made(sid: str, status: Status = Status.DONE, exit: Exit = Exit.CLEAN, live: str = "", project: str = "",
         minutes: int = 0, **more) -> Session:
    return Session(session_id=sid, path=None, cwd=f"C:/work/{project or sid}", status=status, exit=exit,
                   live_state=live, last_active=datetime.now() - timedelta(minutes=minutes), **more)


def running(sid: str, live: str, **more) -> Session:
    return made(sid, Status.RUNNING, Exit.RUNNING, live, **more)


def world(pinned: frozenset = frozenset()):
    """A made-up read of the dashboard: one that needs you, one waiting, one at work, one cut off, two
    done, and the team shop (lead and api at work, ui closed)."""
    sessions = [running("asks", "blocked", title="Rate limiting for the public API", model="claude-opus-5-5"),
                running("waits", "idle", title="Summarise yesterday's error logs"),
                running("busy", "busy", title="Add --json output to the list command"),
                made("cut", Status.CUT_OFF, minutes=5, title="Route the power plane"),
                made("done", minutes=9, title="Fix the login redirect loop"),
                made("old", minutes=60, title="Rewrite the getting-started guide")]
    lead, api = running("lead-1", "busy", project="shop"), running("api-1", "busy", project="shop")
    ui = made("ui-1", project="shop", minutes=20)
    sessions += [lead, api, ui]
    shop = teams.new_team("shop", "C:/work/shop", "Add Stripe checkout with an end-to-end test",
                          teams.parse_members("api: endpoints; ui: screens"))
    states = {"shop": teams.TeamState(shop, {"lead": lead, "api": api, "ui": ui}, [])}
    return SimpleNamespace(sessions={s.session_id: s for s in sessions}, team_states=states, hidden=set(),
                           pinned=set(pinned), armed={}, queued={}, session_tokens={})


def shown_of(snap, live: bool = False) -> list[Session]:
    return VM.visible(snap.sessions.values(), lambda s: s.session_id in snap.hidden, live=live)


@pytest.fixture
def shown_table(qapp):
    made_tables = []

    def make(snap, width=1300, live=False):
        shown = table.Table(ACCENT)
        shown.resize(width, 600)
        shown.set_live(live)
        shown.show()
        shown.set(snap, shown_of(snap, live))
        qapp.processEvents()
        made_tables.append(shown)
        return shown

    yield make
    for shown in made_tables:
        shown.close()
        shown.deleteLater()
    qapp.processEvents()


def rows_of(shown: table.Table) -> list[tuple[str, list]]:
    grid = shown.grid
    return [(grid.item(row, 0).data(table.KEY), [grid.item(row, c).data(table.PARTS) for c in range(grid.columnCount())])
            for row in range(grid.rowCount())]


def labels_of(shown: table.Table) -> tuple[str, ...]:
    grid = shown.grid
    return tuple(grid.horizontalHeaderItem(c).text() for c in range(grid.columnCount()))


def test_the_rows_are_rowwords_rows_over_the_sessions_shown(qapp, shown_table):
    snap = world(pinned=frozenset({"old"}))
    shown = shown_table(snap)
    listing = shown.listing
    expected = [(key, list(rowwords.row(listing, key, session).cells)) for key, session in rowwords.keys(listing)]
    going = {s.session_id for s in snap.sessions.values() if s.exit is Exit.RUNNING}
    expected = [(key, list(table.bright(rowwords.RowWords(tuple(cells))).cells)) if key in going else (key, cells)
                for key, cells in expected]
    team, status = f"{rowwords.TEAM_ROW}shop", table.COLUMN["status"]
    rows = rows_of(shown)
    for (key, said), (_, words) in zip(rows, expected, strict=True):
        if key == team:  # the window counts its members in words
            assert [part for part, _ in said[status]] == ["2 at work"]
            words[status] = said[status]
    assert rows == expected
    keys = [key for key, _ in expected]
    assert keys[0] == f"{rowwords.HEADING}open" and f"{rowwords.HEADING}pinned" in keys
    assert f"{rowwords.TEAM_ROW}shop" in keys and "api-1" not in keys  # folded, as the list starts
    assert labels_of(shown) == rowwords.labels(False, True)
    assert listing.width == shown.width_now and shown.model_shown


def test_in_a_narrow_list_two_headings_do_not_run_into_one(qapp, shown_table):
    """'ContextLast' it read."""
    shown = shown_table(world(), width=390)
    header = shown.header()
    assert header.textElideMode() is Qt.TextElideMode.ElideRight
    picture = header.grab().toImage()
    ratio, ground = picture.devicePixelRatio(), picture.pixelColor(0, 0)
    for name in ("exit", "active"):
        column = table.COLUMN[name]
        end = round((header.sectionViewportPosition(column) + header.sectionSize(column)) * ratio)
        assert all(picture.pixelColor(end - back, y) == ground for back in (1, 2, 3) for y in range(picture.height())), name


def test_an_open_session_is_not_dimmed_like_a_finished_one(qapp, shown_table):
    shown = shown_table(world())
    listing = shown.listing
    place, title = table.COLUMN["project"], table.COLUMN["title"]
    going = [(key, one) for key, one in rowwords.keys(listing) if one is not None and one.exit is Exit.RUNNING]
    assert going
    rows = dict(rows_of(shown))
    for key, one in going:
        said = rowwords.row(listing, key, one).cells
        assert "dim" in [style for _, style in [*said[place], *said[title]]]  # the terminal's row: dimmed
        assert "dim" not in [style for _, style in [*rows[key][place], *rows[key][title]]]  # the window's: not
        assert [w for w, _ in rows[key][title]] == [w for w, _ in said[title]]  # the words unchanged


def by_state_world(**states):
    """world() with the shop's ui open too (asking for your OK), its members' states as given."""
    snap = world()
    ui = running("ui-1", states.get("ui", "permission"), project="shop")
    lead = running("lead-1", states.get("lead", "busy"), project="shop")
    api = running("api-1", states.get("api", "busy"), project="shop")
    snap.sessions.update({"ui-1": ui, "lead-1": lead, "api-1": api})
    state = snap.team_states["shop"]
    snap.team_states["shop"] = teams.TeamState(state.team, {"lead": lead, "api": api, "ui": ui}, [])
    return snap


def test_open_now_goes_by_state_a_team_one_block_at_its_most_urgent_members_place(qapp, shown_table):
    """Sinan's order (2026-12-02): needs you, waiting for you, at work, the rest; a team one block where its most
    urgent member goes, the lead first in it, then its members by state; between equals by project, then title.
    The team's row says that member's state (on its pill: ui needs you), the others counted beside it."""
    shown = shown_table(world())
    assert shown.keys[:5] == [f"{rowwords.HEADING}open", "asks", "waits", "busy", f"{rowwords.TEAM_ROW}shop"]
    shown = shown_table(by_state_world())  # ui asks for your OK: the team goes up beside asks (a < s)
    team = f"{rowwords.TEAM_ROW}shop"
    assert shown.keys[:5] == [f"{rowwords.HEADING}open", "asks", team, "waits", "busy"]
    shown.fold("shop")
    at = shown.keys.index(team)
    assert shown.keys[at:at + 4] == [team, "lead-1", "ui-1", "api-1"]  # the lead, then the one asking
    status = table.COLUMN["status"]
    said = shown.grid.item(at, status).data(table.PARTS)
    assert "".join(words for words, _ in said) == "1 needs you  2 at work"  # who wants you first, the others counted
    calm = shown_table(by_state_world(ui="busy"))  # nobody asks: the team among those at work, by project
    assert calm.keys[:5] == [f"{rowwords.HEADING}open", "asks", "waits", "busy", team]


def test_by_state_off_the_window_keeps_the_terminals_order_and_team_row(qapp, shown_table):
    snap = by_state_world()
    shown = table.Table(ACCENT)
    shown.by_state = False
    shown.resize(1300, 600)
    shown.set(snap, shown_of(snap))
    try:
        team = f"{rowwords.TEAM_ROW}shop"
        assert shown.keys[:2] == [f"{rowwords.HEADING}open", team]  # the teams first, as the terminal has them
        listing = shown.listing
        assert rows_of(shown) == [(key, list(rowwords.row(listing, key, one).cells))
                                  for key, one in rowwords.keys(listing)]
    finally:
        shown.deleteLater()


def test_a_row_that_moves_keeps_its_pick(qapp, shown_table):
    snap = world()
    shown = shown_table(snap)
    said = []
    shown.picked.connect(said.append)
    assert shown.show_key("busy") and said[-1] == "busy"
    before = shown.keys.index("busy")
    snap.sessions["busy"] = running("busy", "blocked", title="Add --json output to the list command")
    shown.set(snap, shown_of(snap))  # it needs you now: up it goes, the pick with it
    assert shown.keys.index("busy") < before
    assert shown.pick == "busy" and shown.currentIndex().row() == shown.keys.index("busy") and said[-1] == "busy"
    shown.setFocus()
    shown.set_motion("calm")  # it is there at once
    qapp.processEvents()
    picture = shown.viewport().grab().toImage()  # the table has the keys: its picked row raised, no focus frame over it
    rect = shown.visualRect(shown.grid.index(shown.keys.index("busy"), table.COLUMN["title"]))
    assert picture.pixelColor(rect.right() - 12, rect.center().y() + 8).name() == look.RAISED.lower()


def test_the_cursor_skips_headings_and_a_teams_row_unfolds(qapp, shown_table):
    shown = shown_table(world())
    assert shown.pick == shown.keys[1]  # the first row under OPEN NOW, not its heading
    seen = set()
    for _ in range(len(shown.keys) + 2):
        QTest.keyClick(shown, Qt.Key.Key_Down)
        seen.add(shown.pick)
    assert not any(key.startswith(rowwords.HEADING) for key in seen)
    shown.show_key(VM.TEAM_CARD + "shop")
    assert shown.pick == f"{rowwords.TEAM_ROW}shop"

    def double_click() -> None:  # on its title (the ▸ is a click of its own), as the view says it
        shown.doubleClicked.emit(shown.grid.index(shown.keys.index(f"{rowwords.TEAM_ROW}shop"), 2))

    double_click()
    assert {"lead-1", "api-1", "ui-1"} <= set(shown.keys) and "shop" in shown.unfolded
    assert shown.pick == f"{rowwords.TEAM_ROW}shop"  # the pick stays on the team's row
    double_click()
    assert "api-1" not in shown.keys
    QTest.keyClick(shown, Qt.Key.Key_Return)  # Enter is the window's (its Team panel tab): no fold here
    assert "api-1" not in shown.keys
    row = shown.keys.index(f"{rowwords.TEAM_ROW}shop")  # its ▸, clicked
    QTest.mouseClick(shown.viewport(), Qt.MouseButton.LeftButton,
                     pos=shown.visualRect(shown.grid.index(row, 0)).center())
    assert "api-1" in shown.keys


def test_the_pick_goes_out_in_the_drawers_words(qapp, shown_table):
    shown = shown_table(world())
    said = []
    shown.picked.connect(said.append)
    assert shown.show_key("cut") and said[-1] == "cut"
    assert shown.show_key(VM.TEAM_CARD + "shop") and said[-1] == "team:shop"
    assert shown.show_key("api-1") and said[-1] == "api-1" and "shop" in shown.unfolded  # a member: its team opens
    assert not shown.show_key("nowhere")
    shown.set(shown.snap, shown_of(shown.snap))  # read again: the pick stays
    assert shown.pick == "api-1" and said[-1] == "api-1"


def test_the_live_view_lists_the_open_sessions_in_its_columns(qapp, shown_table):
    snap = world()
    shown = shown_table(snap, live=True)
    assert labels_of(shown) == rowwords.labels(True, True)
    assert all(not key.startswith((rowwords.HEADING, rowwords.TEAM_ROW)) for key in shown.keys)
    assert set(shown.keys) == {s.session_id for s in shown_of(snap, live=True)}
    asks = dict(rows_of(shown))["asks"]
    assert asks[0] == [(" ! ", "bold red")]  # needs you
    assert shown.lone_tint("api-1") == shown.team_tint("shop") != shown.lone_tint("asks")  # its team's colour, still


def test_the_live_view_says_a_members_context_of_its_teams_cap_as_the_table_does(qapp, shown_table):
    snap = world()
    snap.team_states["shop"].team.cap = "300k"
    snap.sessions["lead-1"].model, snap.sessions["lead-1"].context = "claude-opus-5-5", 240_000
    shown = shown_table(snap)
    shown.show_key("lead-1")  # its team opens
    said = dict(rows_of(shown))["lead-1"][table.COLUMN["exit"]]
    assert said[-1][0] == " 80%"
    assert dict(rows_of(shown_table(snap, live=True)))["lead-1"][-1] == said


def test_a_narrow_table_cuts_the_title_and_leaves_the_model_out(qapp, shown_table):
    snap = world()
    wide = shown_table(snap)
    narrow = shown_table(snap, width=560)
    title = table.COLUMN["title"]
    assert narrow.columnWidth(title) < wide.columnWidth(title) and wide.model_shown and not narrow.model_shown
    assert narrow.isColumnHidden(table.COLUMN["model"])
    assert labels_of(narrow)[table.COLUMN["model"]] == ""
    assert all(parts == [] for _, cells in rows_of(narrow) for parts in [cells[table.COLUMN["model"]]])


class Paints(QObject):
    """The regions a widget is painted in."""

    def __init__(self) -> None:
        super().__init__()
        self.rects: list[QRect] = []

    def eventFilter(self, watched, event) -> bool:
        if event.type() == QEvent.Type.Paint:
            self.rects += list(event.region())
        return False


def painted(qapp, shown, paints: Paints, seconds: float) -> list[QRect]:
    """What a beat at this moment paints."""
    qapp.processEvents()
    paints.rects.clear()
    shown.tick(seconds)
    qapp.processEvents()
    return list(paints.rects)


def test_a_beat_paints_the_faces_that_move_and_nothing_else(qapp, shown_table):
    shown = shown_table(world())
    qapp.processEvents()
    paints = Paints()
    shown.viewport().installEventFilter(paints)
    faces = [shown.round_of(seat) for seat, _ in shown.moving]
    assert len(faces) == 5  # asks, waits, busy and the team's two: a closed one's never moves
    beats = [painted(qapp, shown, paints, 10 + n / 10) for n in range(12)]
    assert any(beats)
    assert all(any(face.contains(rect) for face in faces) for beat in beats for rect in beat)
    made = shown.still.cacheKey()
    assert painted(qapp, shown, paints, 12.0) is not None and shown.still.cacheKey() == made  # the words are kept
    shown.set_motion("off")
    qapp.processEvents()
    assert not shown.moving and not any(painted(qapp, shown, paints, 13 + n / 10) for n in range(12))
    before = shown.viewport().grab().toImage()
    shown.tick(20.0)
    assert shown.viewport().grab().toImage() == before


def test_a_row_that_changed_is_drawn_again_alone(qapp, shown_table):
    snap = world()
    shown = shown_table(snap)
    shown.set_motion("off")
    qapp.processEvents()
    before = shown.viewport().grab().toImage()
    paints = Paints()
    shown.viewport().installEventFilter(paints)
    snap.sessions["done"].title = "Fix the logout loop"
    shown.set(snap, shown_of(snap))
    qapp.processEvents()
    place = shown.box(shown.keys.index("done")).toRect()
    assert paints.rects and all(place.contains(rect) for rect in paints.rects)
    after = shown.viewport().grab().toImage()
    assert after != before
    shown.redraw()  # all of it, anew: the same picture
    assert shown.viewport().grab().toImage() == after


def test_each_row_has_the_height_of_what_it_says_and_the_tree_agrees(qapp, shown_table):
    snap = world()
    shown = shown_table(snap)

    def agrees() -> None:
        qapp.processEvents()
        for at, row in enumerate(shown.drawn):
            rect = shown.visualRect(shown.grid.index(at, 0))
            assert (rect.top(), rect.height()) == (shown.box(at).top(), row.height), row.key
            if shown.viewport().rect().contains(rect.center()):
                assert shown.indexAt(rect.center()).row() == at

    agrees()
    shown.fold("shop")
    agrees()
    snap.sessions["busy"].last_action = "Edit main.py"  # a second line: the row, in its place, grows
    keys, high = list(shown.keys), shown.drawn[shown.keys.index("busy")].height
    shown.set(snap, shown_of(snap))
    agrees()
    assert shown.keys == keys and shown.drawn[keys.index("busy")].height >= high
    shown.resize(1300, 240)
    shown.show_key("old")
    agrees()
    assert shown.viewport().rect().contains(shown.visualRect(shown.currentIndex()))


def test_a_row_whose_state_changed_is_lit_then_goes_out_as_the_window_allows(qapp, shown_table):
    now = [100.0]
    shown = shown_table(world())
    shown.clock = lambda: now[0]

    def picture():
        qapp.processEvents()
        rect = shown.box(shown.keys.index("done")).toRect()
        left = shown.columnViewportPosition(table.COLUMN["status"])
        return shown.viewport().grab(QRect(left - 8, rect.top(), 150, rect.height())).toImage()

    dark = picture()
    shown.light({"done", "asks"})
    shown.tick(100.0)
    lit = picture()
    assert lit != dark and shown.lit("done") == pytest.approx(1.0)
    now[0] = 100.8
    shown.tick(100.8)
    assert picture() not in (dark, lit) and shown.lit("done") == pytest.approx(0.5)  # fading
    now[0] = 100.0 + rowwords.FLASH_SECONDS
    shown.tick(now[0])
    assert picture() == dark and not shown.flash  # out: drawn once more without it, and forgotten
    for motion in ("calm", "off"):
        shown.set_motion(motion)
        shown.light({"done"})
        now[0] += 1.2
        shown.tick(now[0])
        assert picture() == lit  # held as it lit
        now[0] += 0.5
        shown.tick(now[0])
        assert picture() == dark and not shown.flash


def test_the_row_under_the_pointer_is_lifted_and_the_picked_one_raised_with_the_accent_bar(qapp, shown_table):
    shown = shown_table(world())
    shown.set_motion("off")
    box = shown.box(shown.keys.index("done")).toRect()

    def colours() -> tuple[str, str]:
        qapp.processEvents()
        picture = shown.viewport().grab().toImage()
        return tuple(picture.pixelColor(x, box.center().y()).name() for x in (9, box.right() - 14))  # type: ignore

    assert colours() == (look.GROUND.lower(),) * 2
    QTest.mouseMove(shown.viewport(), box.center())
    assert shown.hovered == "done" and colours() == (look.HOVER.lower(),) * 2
    shown.show_key("done")
    assert colours() == (QColor(look.ACCENT).name(), look.RAISED.lower())
    QApplication.sendEvent(shown.viewport(), QEvent(QEvent.Type.Leave))
    shown.leaveEvent(QEvent(QEvent.Type.Leave))
    assert shown.hovered == "" and colours()[1] == look.RAISED.lower()


def test_a_cut_title_is_told_whole_under_the_pointer_and_to_a_screen_reader(qapp, shown_table):
    snap = world()
    title = "A title nobody can read in so little room, whatever they do about it " * 3
    snap.sessions["done"].title, snap.sessions["cut"].title = title, "Route it"  # one too long, one short in any font
    shown = shown_table(snap, width=620)
    at, column = shown.keys.index("done"), table.COLUMN["title"]
    place = QPointF(shown.columnViewportPosition(column) + 20, shown.box(at).center().y())
    words, rect = listdraw.hint(shown.drawn[at], shown.box(at), shown.see(), place)
    assert words.strip() == title.strip() and rect.contains(place.toPoint())
    assert shown.grid.item(at, column).data(Qt.ItemDataRole.AccessibleTextRole).startswith(title.strip())
    at = shown.keys.index("cut")  # whole as it is drawn: nothing to add
    assert listdraw.hint(shown.drawn[at], shown.box(at), shown.see(), QPointF(place.x(), shown.box(at).center().y()))[0] == ""
    team = shown.keys.index(f"{rowwords.TEAM_ROW}shop")
    seat = listdraw.strip(shown.drawn[team], shown.box(team), shown.places)[0][0]
    assert listdraw.hint(shown.drawn[team], shown.box(team), shown.see(), seat.at)[0] == "lead: at work"
    interface = QAccessible.queryAccessibleInterface(shown)
    said = [interface.child(n).text(QAccessible.Text.Name) for n in range(interface.childCount())]
    assert any(words.startswith(title.strip()) for words in said) and "2 at work" in said


class Clock:
    """The table's clock, turned by hand."""

    def __init__(self, shown) -> None:
        self.now, self.shown = 100.0, shown
        shown.clock = lambda: self.now
        shown.runs.setInterval(10_000_000)  # its pictures too

    def on(self, seconds: float):
        self.now += seconds
        self.shown.go_on()
        return self.shown.viewport().grab().toImage()


def test_a_row_glides_to_its_new_place_and_is_there_as_if_it_had_always_been(qapp, shown_table):
    snap = world()
    shown = shown_table(snap)
    clock = Clock(shown)
    old = shown.top_now("busy", 0) or shown.tops[shown.keys.index("busy")]
    snap.sessions["busy"] = running("busy", "permission", title="Add --json output to the list command")
    shown.set(snap, shown_of(snap))
    new = shown.tops[shown.keys.index("busy")]
    assert new < old and shown.runs.isActive()
    seen = []
    for _ in range(5):
        clock.on(0.1)
        seen.append(shown.top_now("busy", new))
    assert old > seen[0] > seen[1] > seen[2] > seen[3] >= new
    last = clock.on(0.1)
    assert shown.glide is None
    shown.redraw()
    clock.on(3.0)
    assert not shown.runs.isActive()  # nothing is on its way: no picture more than a beat asks for
    shown.now = 0.0
    shown.shots.clear()  # each face as at that moment, not as it was drawn last
    there = shown.viewport().grab().toImage()
    fresh = shown_table(snap)
    fresh.show_key(shown.pick)
    fresh.now = 0.0
    assert there == fresh.viewport().grab().toImage() and last.size() == there.size()


def test_a_face_is_drawn_anew_when_it_is_its_turn_or_something_is_on_its_way_to_it(qapp, shown_table, monkeypatch):
    shown, drawn = shown_table(world()), []
    clock, draw = Clock(shown), type(shown).draw_face
    shown.viewport().grab()
    monkeypatch.setattr(type(shown), "draw_face", lambda self, p, seat, *more: (drawn.append(seat.key), draw(self, p, seat, *more)))

    def anew() -> set[str]:
        drawn.clear()
        shown.viewport().grab()
        return set(drawn)

    assert anew() == set()
    shown.due = {"busy"}
    assert anew() == {"busy"} and anew() == set()
    shown.tell_of("", "busy")
    clock.on(0.1)
    assert "busy" in anew() and anew() == {"busy"}
    shown.notes = []
    assert anew() == {"busy"} and anew() == set()  # once more, without what it felt


def test_a_teams_faces_go_to_rows_of_their_own_as_it_opens_and_back(qapp, shown_table):
    shown = shown_table(world())
    clock = Clock(shown)
    shown.viewport().grab()
    side = shown.spots["api-1"][0].at
    shown.fold("shop")
    clock.on(0.2)
    under_way = shown.spots["api-1"][0].at
    clock.on(1.0)
    shown.viewport().grab()
    own = shown.spots["api-1"][0].at
    assert own.y() > under_way.y() > side.y() and side.x() > under_way.x() > own.x()
    shown.fold("shop")
    clock.on(0.2)
    assert own.y() > shown.spots["api-1"][0].at.y() > side.y()
    clock.on(1.0)
    shown.viewport().grab()
    assert shown.spots["api-1"][0].at == side


def test_a_second_line_that_says_something_new_comes_up_and_the_rest_stands_still(qapp, shown_table):
    snap = world()
    snap.sessions["busy"].last_action = "Edit main.py"
    shown = shown_table(snap)
    clock = Clock(shown)
    shown.keep_still()
    paints = Paints()
    qapp.processEvents()
    shown.viewport().installEventFilter(paints)
    snap.sessions["busy"].last_action = "Edit pages.py"
    shown.set(snap, shown_of(snap))
    row = shown.box(shown.keys.index("busy")).toRect()
    seen = []
    for _ in range(4):
        clock.now += 0.09
        shown.go_on()
        qapp.processEvents()
        seen.append(shown.still.toImage().copy(row))
    assert len({bytes(picture.constBits()) for picture in seen}) == 4  # it comes, a little more each time
    assert paints.rects and all(row.contains(rect) for rect in paints.rects)
    shown.redraw()
    shown.keep_still()
    assert shown.still.toImage().copy(row) == seen[-1] and not shown.news and not shown.runs.isActive()  # and is there
    shown.set_motion("calm")
    snap.sessions["busy"].last_action = "Edit words.py"
    shown.set(snap, shown_of(snap))
    assert not shown.news


@pytest.mark.parametrize("after", [0.3, 0.9, 1.0])
def test_a_face_that_turns_is_painted_till_its_hat_has_come_to_rest(qapp, shown_table, after):
    """A hat moves for jobgear.LONG: what is painted for a shorter time leaves it standing in the air."""
    snap = world()
    shown = shown_table(snap)
    clock = Clock(shown)
    paints = Paints()
    shown.viewport().installEventFilter(paints)
    snap.sessions["api-1"] = snap.team_states["shop"].sessions["api"] = running("api-1", "idle", project="shop")
    shown.set(snap, shown_of(snap))
    clock.now += after
    shown.go_on()
    qapp.processEvents()
    paints.rects.clear()
    shown.go_on()  # one picture more, a moment after the one that may have been all of it
    assert shown.runs.isActive()
    qapp.processEvents()
    seat, _tint = shown.spots["api-1"]
    face = QRectF(seat.at.x() - seat.r, seat.at.y() - seat.r, 2 * seat.r, 2 * seat.r).toRect()
    assert after <= jobgear.LONG and any(rect.contains(face) for rect in paints.rects)
    clock.now += jobgear.LONG
    shown.go_on()
    assert not shown.runs.isActive()  # and no longer


def test_another_view_or_another_list_ends_what_was_under_way(qapp, shown_table):
    snap = world()
    shown = shown_table(snap)
    clock = Clock(shown)
    shown.fold("shop")
    clock.on(0.1)
    shown.set_live(True)
    shown.set(snap, shown_of(snap, live=True))
    assert shown.glide is None and not clock.on(0.1).isNull()
    shown.set_live(False)
    shown.set(snap, shown_of(snap))
    shown.fold("shop")
    clock.on(0.1)
    shown.set(snap, shown_of(snap))  # the same rows, read again: they go on
    assert shown.glide is not None and not clock.on(0.1).isNull()


def test_another_filter_or_less_motion_puts_the_rows_there_at_once(qapp, shown_table):
    snap = world()
    shown = shown_table(snap)
    shown.set(snap, [s for s in shown_of(snap) if s.session_id == "done"])  # the find box, say
    assert shown.glide is None
    shown.set(snap, shown_of(snap))
    assert shown.glide is None
    for motion in ("calm", "off"):
        shown.set_motion(motion)
        shown.fold("shop")
        assert shown.glide is None and not shown.runs.isActive()
        shown.viewport().grab()
        shown.tell_of("busy", "asks")
        assert not shown.notes


def test_a_message_flies_between_two_faces_in_sight_and_its_receiver_feels_it(qapp, shown_table):
    shown = shown_table(world())
    clock = Clock(shown)
    shown.viewport().grab()
    paints = Paints()
    shown.viewport().installEventFilter(paints)
    shown.tell_of("lead-1", "api-1")  # side by side in their team's row
    shown.tell_of("busy", "asks")  # from row to row
    seat, _tint = shown.spots["api-1"]
    assert shown.mail_of(seat, clock.now)[0] == 99.0  # it does not see it yet
    clock.on(0.6)
    came, way, *_ = shown.mail_of(seat, clock.now)
    assert -1 < came < 0 and way[0] < 0  # it looks to its left, where it comes from
    qapp.processEvents()
    paints.rects.clear()
    shown.go_on()
    qapp.processEvents()
    whole = shown.viewport().width() * shown.viewport().height()
    assert paints.rects and sum(r.width() * r.height() for r in paints.rects) < whole / 4  # not the list for it
    clock.on(1.0)
    assert shown.mail_of(seat, clock.now)[0] > 0
    shown.tell_of("", "waits")  # yours: from above, no way to be seen
    assert not shown.notes[-1].flies and shown.mail_of(shown.spots["waits"][0], clock.now)[1] == (0.0, -1.0)
    shown.tell_of("busy", "ui-1")  # closed: nobody to be glad of it
    assert len(shown.notes) == 3
    clock.on(5.0)
    clock.on(0.1)
    assert not shown.notes and not shown.runs.isActive()


def many(count: int = 80):
    """A long list of closed ones."""
    sessions = [made(f"s{n}", title=f"Title {n}", minutes=10 + n, project="web") for n in range(count)]
    return SimpleNamespace(sessions={s.session_id: s for s in sessions}, team_states={}, hidden=set(), pinned=set(),
                           armed={}, queued={}, session_tokens={})


def a_new_one(snap) -> None:
    snap.sessions["new"] = made("new", title="New", project="web")


def the_last_moves_up(snap) -> None:
    snap.sessions["s79"].last_active = datetime.now()


@pytest.mark.parametrize("change", [a_new_one, the_last_moves_up])
@pytest.mark.parametrize("pick", ["s0", "s79"])
def test_what_is_read_stays_where_it_is_when_a_row_comes_or_goes_far_from_the_pick(qapp, shown_table, change, pick):
    snap = many()
    shown = shown_table(snap)
    shown.show_key(pick)
    bar = shown.verticalScrollBar()
    bar.setValue(bar.maximum() // 2)
    qapp.processEvents()
    read = shown.keys[list(shown.in_sight())[2]]
    at = shown.box(shown.keys.index(read)).top()
    change(snap)
    shown.set(snap, shown_of(snap))
    qapp.processEvents()
    assert shown.box(shown.keys.index(read)).top() == at and shown.pick == pick
    assert shown.top_now(read, shown.tops[shown.keys.index(read)]) - shown.verticalOffset() == pytest.approx(at, abs=0.5)


def test_at_the_top_a_new_row_is_seen_and_the_pick_in_sight_is_followed(qapp, shown_table):
    snap = many()
    shown = shown_table(snap)
    a_new_one(snap)
    shown.set(snap, shown_of(snap))
    qapp.processEvents()
    assert shown.verticalOffset() == 0
    shown.show_key("s40")
    qapp.processEvents()
    assert shown.keys.index("s40") in shown.in_sight()
    snap.sessions["s40"].last_active = datetime.now() + timedelta(minutes=1)
    shown.set(snap, shown_of(snap))  # it goes to the top, and he with it
    qapp.processEvents()
    assert shown.pick == "s40" and shown.keys.index("s40") in shown.in_sight()


def test_the_row_that_comes_under_a_still_pointer_is_the_one_lit(qapp, shown_table):
    snap = many()
    shown = shown_table(snap)
    spot = QPoint(300, 200)

    def under() -> str:
        return shown.keys[shown.indexAt(spot).row()]

    QTest.mouseMove(shown.viewport(), spot)
    assert shown.hovered == under()
    a_new_one(snap)
    shown.set(snap, shown_of(snap))
    assert shown.hovered == under()
    shown.verticalScrollBar().setValue(100)
    assert shown.hovered == under()


def test_no_more_than_a_few_messages_fly_at_once(qapp, shown_table):
    shown = shown_table(world())
    Clock(shown)
    shown.viewport().grab()
    for _ in range(listmotion.MANY + 4):
        shown.tell_of("busy", "asks")
    assert sum(note.flies for note in shown.notes) == listmotion.MANY and len(shown.notes) == listmotion.MANY + 4


def test_double_clicking_a_session_row_emits_open_requested_while_team_folds(qapp, shown_table):
    shown = shown_table(world())
    opened: list[str] = []
    shown.open_requested.connect(opened.append)
    # Double-clicking a heading does nothing
    shown.doubleClicked.emit(shown.grid.index(shown.keys.index(f"{rowwords.HEADING}open"), 2))
    assert opened == []
    # Double-clicking a team row folds/unfolds without emitting open_requested
    shown.doubleClicked.emit(shown.grid.index(shown.keys.index(f"{rowwords.TEAM_ROW}shop"), 2))
    assert opened == [] and "shop" in shown.unfolded
    # Double-clicking a session row emits open_requested with the session id
    shown.doubleClicked.emit(shown.grid.index(shown.keys.index("asks"), 2))
    assert opened == ["asks"]


def test_narrow_table_elides_cell_text_without_breaking_paint(qapp, shown_table):
    snap = world()
    snap.sessions["asks"].title = "ExtremelyLongUnbrokenSessionTitle_" + ("x" * 80)
    narrow = shown_table(snap, width=420)
    qapp.processEvents()
    assert not narrow.viewport().grab().isNull()
    assert sum(place.width for place in narrow.places.places.values()) <= 420
