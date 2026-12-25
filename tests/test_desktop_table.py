"""The Sessions panel's Table and Live views (desktop/table.py): the terminal list's rows and words from
rowwords, drawn by Qt, on made-up sessions. Skipped without the desktop extra (pip install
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

from PySide6.QtCore import QEvent, QObject, QRect, Qt
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from tabmancer import rowwords, teams
from tabmancer import viewmodel as VM
from tabmancer.desktop import look, signs, table
from tabmancer.palette import mix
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
    expected = [(key, list(table.head_status(listing, key, rowwords.RowWords(tuple(cells)))[0].cells))
                if key.startswith(rowwords.TEAM_ROW) else (key, cells) for key, cells in expected]
    going = {s.session_id for s in snap.sessions.values() if s.exit is Exit.RUNNING}
    expected = [(key, list(table.bright(rowwords.RowWords(tuple(cells))).cells)) if key in going else (key, cells)
                for key, cells in expected]
    assert rows_of(shown) == expected
    keys = [key for key, _ in expected]
    assert keys[0] == f"{rowwords.HEADING}open" and f"{rowwords.HEADING}pinned" in keys
    assert f"{rowwords.TEAM_ROW}shop" in keys and "api-1" not in keys  # folded, as the list starts
    assert labels_of(shown) == rowwords.labels(False, True)
    assert listing.width == shown.width_now and shown.model_shown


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
    ui = shown.listing.sessions["ui-1"]
    pill = rowwords.row(shown.listing, "ui-1", ui).cells[status]
    assert said[:len(pill)] == pill and shown.pills[at] == len(pill)  # its pill: the asking member's own words
    assert [words.strip() for words, _style in said[len(pill):]] == ["✶ 2"]  # the two at work, counted
    shown.set_motion("off")
    picture = shown.viewport().grab().toImage()
    rect = shown.visualRect(shown.grid.index(at, status))
    fill = look.ink(pill[0][1]).background
    y = rect.center().y()
    filled = [x for x in range(rect.left(), rect.right()) if picture.pixelColor(x, y).name() == fill]
    assert filled
    clear = {picture.pixelColor(x, y).name() for x in range(filled[-1] + 2, filled[-1] + table.PILL_PAD)}
    assert clear == {look.CARD.lower()}  # the counts after the pill's own room, not on its edge
    calm = shown_table(by_state_world(ui="busy"))  # nobody asks: the team among those at work, by project
    assert calm.keys[:5] == [f"{rowwords.HEADING}open", "asks", "waits", "busy", team]
    calm.set_motion("off")
    at = calm.keys.index(team)
    said = calm.grid.item(at, status).data(table.PARTS)
    head = calm.pills[at]
    assert table.pill_fill([(words, *look.ink(style).drawn()) for words, style in said[:head]]) is None  # no box
    picture = calm.viewport().grab().toImage()
    rect = calm.visualRect(calm.grid.index(at, status))
    y0, y1 = rect.top() + 2, rect.bottom() - 2
    last = max(x for x in range(rect.left(), rect.right()) for y in range(y0, y1)
               if picture.pixelColor(x, y).name() != look.CARD.lower())
    end = rect.left() + table.PAD + calm.cells.measured(said, status) + table.PILL_PAD  # the counts after a gap
    assert end - 5 <= last <= end + 1


def test_columns_drawn_wider_than_the_room_cut_the_title_not_the_last_column(qapp, shown_table, monkeypatch):
    """A wide Status (a team's pill and its counts, a background command) takes room the terminal's cells never
    counted: the title gives it up, so every column fits and the last one's words are not cut off. (Here the
    other columns are counted short, so the title is given too much.)"""
    snap = by_state_world()
    snap.sessions["bg"] = running("bg", "shell", title="Watch the build and tell me when it breaks " * 2)
    with monkeypatch.context() as narrow:
        narrow.setitem(rowwords.OTHER_COLUMNS, "picker", 30)
        wide = shown_table(snap, width=900)
        assert wide.squeeze > 0 and wide.listing.width == max(rowwords.TITLE_MIN, wide.width_now - wide.squeeze)
        said = [rowwords.row(wide.listing, key, one) for key, one in rowwords.keys(wide.listing)]
        assert wide.over(said) == 0  # as drawn (the team's pill aside: narrower than the background command's)
        assert sum(wide.widths(said)) <= wide.viewport().width()
        guess = table.Cells.cell  # a letter's width is a guess: in a wider family (DejaVu) one cut fell 7 px short
        guessed = shown_table(snap, width=900)
        with monkeypatch.context() as wider:  # the title's room as before, the cut guessed with letters too wide
            wider.setattr(table.Cells, "cell", lambda cells: guess(cells) * 2.5)
            guessed.show_rows()
            said = [rowwords.row(guessed.listing, key, one) for key, one in rowwords.keys(guessed.listing)]
            assert guessed.over(said) == 0  # measured again and cut again till it fits
        calm = world()
        wide.set(calm, shown_of(calm))  # the wide ones gone: the title gets its room back
        assert wide.squeeze == 0 and wide.listing.width == wide.width_now
    roomy = shown_table(world(), width=1900)
    assert roomy.squeeze == 0 and roomy.listing.width == roomy.width_now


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
        assert not shown.pills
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
    qapp.processEvents()
    picture = shown.viewport().grab().toImage()  # the table has the keys: its picked row raised, no focus frame over it
    rect = shown.visualRect(shown.grid.index(shown.keys.index("busy"), table.COLUMN["title"]))
    assert picture.pixelColor(rect.right() - 3, rect.center().y()).name() == look.RAISED.lower()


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
    narrow = shown_table(snap, width=700)
    assert narrow.width_now < wide.width_now and not narrow.model_shown
    assert labels_of(narrow)[table.COLUMN["model"]] == ""
    assert all(parts == [] for _, cells in rows_of(narrow) for parts in [cells[table.COLUMN["model"]]])


def test_what_moves_moves_as_the_window_allows(qapp, shown_table):
    """Look 2's calm motion: one at work has an arc going round (the session's row and its team's chips), never
    the star's frames; its words keep the still star, drawn as the arc."""
    shown = shown_table(world())
    status, title = table.COLUMN["status"], table.COLUMN["title"]
    busy, team = shown.keys.index("busy"), shown.keys.index(f"{rowwords.TEAM_ROW}shop")
    still_busy = shown.grid.item(busy, status).data(table.PARTS)
    still_team = shown.grid.item(team, title).data(table.PARTS)

    def drawn(row: int, column: int):
        rect = shown.visualRect(shown.grid.index(row, column))
        return shown.viewport().grab(rect).toImage()

    frames = []
    for seconds in (0.0, 0.3):
        shown.tick(seconds)
        qapp.processEvents()
        assert shown.phase == signs.phase_at(seconds)
        frames.append((shown.grid.item(busy, status).data(table.PARTS), drawn(busy, status), drawn(team, title)))
    for parts, *_pictures in frames:
        assert parts[0][0] == f"{signs.WORKING} "  # the still star: the arc is drawn for it
        assert not any(words[:1] in set(rowwords.STAR) - {rowwords.STILL_STAR} for words, _ in parts)
    assert shown.grid.item(team, title).data(table.PARTS) == still_team  # the chips' words stay
    assert frames[0][1] != frames[1][1] and frames[0][2] != frames[1][2]  # the arcs went round, both
    shown.set_motion("off")
    assert shown.grid.item(busy, status).data(table.PARTS) == still_busy and shown.phase == signs.STILL
    shown.tick(0.9)
    assert shown.grid.item(busy, status).data(table.PARTS) == still_busy and shown.phase == signs.STILL


def test_the_arc_of_one_at_work_is_painted_again_at_each_tick(qapp, shown_table, monkeypatch):
    """Calm or full: its cell is painted again at each tick for the arc, whether its words changed or not (calm
    has no sweep: they may be the same)."""
    shown = shown_table(world())
    busy, status = shown.keys.index("busy"), table.COLUMN["status"]
    view = shown.viewport()
    for motion in ("calm", "full"):
        shown.set_motion(motion)
        shown.tick(0.0)
        asked = []
        with monkeypatch.context() as scoped:
            scoped.setattr(view, "update", lambda *rect, asked=asked: asked.append(rect))
            shown.tick(0.3)
            assert shown.phase == signs.phase_at(0.3)
            cell = shown.visualRect(shown.grid.index(busy, status))
            assert any(len(rect) == 1 and cell.contains(rect[0]) for rect in asked), motion  # its arc, in its cell


class Paints(QObject):
    """The regions a widget is painted in."""

    def __init__(self) -> None:
        super().__init__()
        self.rects: list[QRect] = []

    def eventFilter(self, watched, event) -> bool:
        if event.type() == QEvent.Type.Paint:
            self.rects += list(event.region())
        return False


def test_a_tick_paints_the_arcs_alone_and_calm_holds_the_words(qapp, shown_table):
    """A folded team's Title cell is the table's widest: painted whole at each tick for its chips' arcs it was most
    of the table's cost. Calm: only the arcs are painted again (the pill draws its sign in its words' colour, so
    the words are held); full: the swept words and the red's breath too, never a team's whole Title cell."""
    shown = shown_table(world())
    status, title = table.COLUMN["status"], table.COLUMN["title"]
    busy, asks, team = shown.keys.index("busy"), shown.keys.index("asks"), shown.keys.index(f"{rowwords.TEAM_ROW}shop")
    spy = Paints()
    shown.viewport().installEventFilter(spy)

    def ticked(seconds: float) -> list[QRect]:
        qapp.processEvents()
        spy.rects.clear()
        shown.tick(seconds)
        qapp.processEvents()
        return spy.rects

    def arcs(row: int, column: int) -> list[QRect]:
        cell = shown.visualRect(shown.grid.index(row, column))
        found = [arc.translated(cell.topLeft()).adjusted(-1, -1, 1, 1).toAlignedRect()
                 for arc in shown.arcs[(row, column)]]
        assert all(cell.contains(arc) for arc in found)  # where it is drawn: in its cell
        return found

    shown.set_motion("calm")
    held = shown.grid.item(busy, status).data(table.PARTS)
    ticked(10.0)
    painted = ticked(10.3)
    turning = arcs(busy, status) + arcs(team, title) + arcs(team, status)
    assert len(arcs(team, title)) == 2 and len(arcs(busy, status)) == 1  # api's and lead's chips, busy's pill
    assert len(arcs(team, status)) == 2  # the team's pill (its most urgent member's) and the other at work beside it
    assert painted and all(any(arc.contains(rect) for arc in turning) for rect in painted)
    assert all(any(rect.contains(arc) for rect in painted) for arc in turning)  # each arc painted again
    assert sum(r.width() * r.height() for r in painted) <= sum(a.width() * a.height() for a in turning)
    assert shown.grid.item(busy, status).data(table.PARTS) == held
    shown.set_motion("full")
    ticked(20.0)
    painted = ticked(20.3)
    cells = [shown.visualRect(shown.grid.index(row, status)) for row in (busy, asks)]
    assert all(any(box.contains(rect) for box in turning + cells) for rect in painted)
    whole_title = shown.visualRect(shown.grid.index(team, title))
    assert not any(rect.contains(whole_title) for rect in painted)
    assert shown.grid.item(busy, status).data(table.PARTS) != held  # the light runs across its words


def test_still_star_puts_a_turned_star_back_and_leaves_the_rest():
    turned = rowwords.moving([(f"{rowwords.STILL_STAR} ", "bold #d97757"), ("working", "bold blue")], "spin",
                             ACCENT, 0.5)
    assert turned[0][0] != f"{rowwords.STILL_STAR} "  # the terminal's frame
    put = table.still_star(turned)
    assert put[0] == (f"{signs.WORKING} ", turned[0][1]) and put[1:] == turned[1:]
    words = [("● waiting", "red")]
    assert table.still_star(words) == words and table.still_star([]) == []
    assert table.still_star([("· done", "dim")]) == [("· done", "dim")]  # a frame only alone before its space


def test_a_row_whose_state_changed_is_lit_then_goes_out_as_the_window_allows(qapp, shown_table):
    now = [100.0]
    shown = shown_table(world())
    shown.clock = lambda: now[0]
    status = table.COLUMN["status"]
    done, busy, asks = (shown.keys.index(sid) for sid in ("done", "busy", "asks"))
    still = {row: shown.grid.item(row, status).data(table.PARTS) for row in (done, busy, asks)}

    def at(row: int) -> list:
        return shown.grid.item(row, status).data(table.PARTS)

    shown.light({"done", "busy", "asks"})
    shown.tick(100.0)
    first = rowwords.flash_background(ACCENT, rowwords.FLASH_SECONDS)
    assert at(done) == rowwords.lit(still[done], first) != still[done]
    assert at(busy) == rowwords.lit(table.still_star(rowwords.moving(still[busy], "spin", ACCENT, 100.0)),
                                    first)  # its arc turns, lit
    assert at(asks) == rowwords.moving(still[asks], "pulse", ACCENT, 100.0)  # its red says it: never lit
    rect = shown.visualRect(shown.grid.index(done, status))
    picture = shown.viewport().grab().toImage()
    assert look.ink(first).background in {picture.pixelColor(x, rect.center().y()).name()
                                          for x in range(rect.left() + 2, rect.right() - 2)}  # behind its words
    now[0] = 100.8
    shown.tick(100.8)
    assert at(done) == rowwords.lit(still[done], rowwords.flash_background(
        ACCENT, 100.0 + rowwords.FLASH_SECONDS - 100.8))  # fading
    now[0] = 100.0 + rowwords.FLASH_SECONDS
    shown.tick(now[0])
    assert at(done) == still[done] and not shown.flash  # out: drawn once more without it, and forgotten
    for motion in ("calm", "off"):
        shown.set_motion(motion)
        shown.light({"done"})
        now[0] += 1.2
        shown.tick(now[0])
        assert at(done) == rowwords.lit(still[done], first)  # held as it lit
        now[0] += 0.4
        shown.tick(now[0])
        assert at(done) == still[done] and not shown.flash


def test_only_needs_you_keeps_a_filled_pill_a_badges_tint_is_none(qapp, shown_table):
    """Sinan's pick 2 (2026-12-02): needs you on its red pill; cut off (a badge: its amber tinted behind it in the
    terminal) its sign and words in amber on no box; a state just changed lit on a pill for a moment."""
    shown = shown_table(world())
    shown.set_motion("off")  # the pulse at its middle shade
    row = shown.keys.index("asks")
    rect = shown.visualRect(shown.grid.index(row, table.COLUMN["status"]))
    picture = shown.viewport().grab().toImage()
    behind = QColor(mix(*rowwords.PULSE, 0.5))
    colours = {picture.pixelColor(x, rect.center().y()).name() for x in range(rect.left() + 2, rect.right() - 2)}
    assert behind.name() in colours
    cut = shown.keys.index("cut")  # a closed one cut off: its amber badge
    rect = shown.visualRect(shown.grid.index(cut, table.COLUMN["status"]))
    style = rows_of(shown)[cut][1][table.COLUMN["status"]][0][1]
    tint = look.ink(style).background
    colours = {picture.pixelColor(x, rect.center().y()).name() for x in range(rect.left() + 2, rect.right() - 2)}
    assert tint and tint not in colours and look.ink(style).drawn()[0] in colours  # no box; its sign in amber
    amber, red = look.ink(style).drawn()[0], look.ink(rowwords.status(shown.sessions[row], ACCENT)[0][0][1])
    assert table.pill_fill([("▲ cut off", amber, tint, True, False)]) is None
    assert table.pill_fill([("! needs you", "#ffffff", red.background, True, False)]) == red.background
    flash = look.ink(rowwords.flash_background(ACCENT, rowwords.FLASH_SECONDS)).background
    assert table.pill_fill([("● ", amber, None, True, False), ("idle", amber, flash, True, False)]) == flash
    assert table.pill_fill([("● idle", amber, None, False, False)]) is None


def test_a_row_hovered_is_lifted_and_the_picked_one_raised_with_the_accent_bar(qapp, shown_table):
    """Look 2: a row under the mouse a band a shade lighter than the card (HOVER), the picked one raised (RAISED)
    with the accent bar at its left; the band in from the panel's sides, with small corners."""
    from PySide6.QtCore import QRect
    from PySide6.QtGui import QImage, QPainter
    from PySide6.QtWidgets import QStyle, QStyleOptionViewItem

    shown = shown_table(world())
    row = shown.keys.index("done")
    cells = shown.itemDelegate()

    def drawn(state, column) -> QImage:
        picture = QImage(240, 32, QImage.Format.Format_ARGB32)
        picture.fill(QColor(look.CARD))
        option = QStyleOptionViewItem()
        option.rect = QRect(0, 0, 240, 32)
        option.state = QStyle.StateFlag.State_Enabled | state
        painter = QPainter(picture)
        cells.paint(painter, option, shown.grid.index(row, column))
        painter.end()
        return picture

    inside = table.BAND_IN + 4
    hovered = drawn(QStyle.StateFlag.State_MouseOver, table.COLUMN["title"])
    assert hovered.pixelColor(inside, 16).name() == look.HOVER.lower()
    assert hovered.pixelColor(2, 16).name() == look.CARD.lower()  # in from the side
    assert hovered.pixelColor(inside, 1).name() == look.CARD.lower()  # and from the row above
    picked = drawn(QStyle.StateFlag.State_Selected, 0)
    assert picked.pixelColor(table.BAND_IN + 4, 16).name() == QColor(ACCENT).name()  # the bar
    assert picked.pixelColor(table.BAND_IN + 12, 6).name() == look.RAISED.lower()
    assert picked.pixelColor(table.BAND_IN, 2).name() != look.RAISED.lower()  # its corner, rounded
    plain = drawn(QStyle.StateFlag.State_None, table.COLUMN["title"])
    assert plain.pixelColor(inside, 16).name() == look.CARD.lower()


def test_a_faint_line_parts_the_columns_the_panels_full_height_and_its_head(qapp, shown_table):
    """Sinan's pick A: a 1 px line of look.LINE at each column's left from Title on, through the rows (over the
    picked one's band too) and the room under them, and in the head at the same x; none between the tick box and
    Project, none at the last column's right, none inside a column."""
    shown = shown_table(world())
    shown.resize(1300, 1400)  # room under the last row
    shown.setCurrentIndex(shown.grid.index(shown.keys.index("done"), 0))
    qapp.processEvents()
    header, line, card = shown.header(), QColor(look.LINE).name(), QColor(look.CARD).name()
    rows, head = shown.viewport().grab().toImage(), header.grab().toImage()
    picked = shown.visualRect(shown.grid.index(shown.keys.index("done"), 0)).center().y()
    under = shown.visualRect(shown.grid.index(len(shown.keys) - 1, 0)).bottom() + 20
    assert under < rows.height() - 20
    ruled = range(table.RULED, header.count())
    assert table.RULED == table.COLUMN["title"] and len(ruled) >= 5
    for column in ruled:
        x = header.sectionViewportPosition(column) - 1
        assert [rows.pixelColor(x, y).name() for y in (0, picked, under, rows.height() - 1)] == [line] * 4, column
        assert head.pixelColor(header.sectionPosition(column) - 1, head.height() // 2).name() == line, column
        middle = header.sectionViewportPosition(column) + header.sectionSize(column) // 2
        assert rows.pixelColor(middle, under).name() == card, column
    assert rows.pixelColor(header.sectionViewportPosition(1) - 1, under).name() == card  # the tick box and Project
    assert head.pixelColor(header.sectionPosition(1) - 1, head.height() // 2).name() == card
    last = header.count() - 1
    end = header.sectionPosition(last) + header.sectionSize(last) - 1
    assert head.pixelColor(min(end, head.width() - 1), head.height() // 2).name() == card


def test_a_sessions_status_is_its_sign_and_words_and_its_context_one_bar(qapp, shown_table):
    """Look 2, pick 2: a session's Status its sign and words in their colour on no box, but needs you on a pill of
    its red with small corners; the context bar one bar, its share filled."""
    shown = shown_table(world())
    shown.set_motion("off")
    picture = shown.viewport().grab().toImage()
    status = table.COLUMN["status"]

    def row_colours(key: str, column: int) -> list[str]:
        rect = shown.visualRect(shown.grid.index(shown.keys.index(key), column))
        return [picture.pixelColor(x, rect.center().y()).name() for x in range(rect.left(), rect.right())]

    waits = rows_of(shown)[shown.keys.index("waits")][1][status]
    colour = look.ink(waits[0][1]).drawn()[0]
    assert not look.ink(waits[0][1]).background  # a quiet one: no box at all
    seen = row_colours("waits", status)  # a letter's soft edge may have a box's shade by chance: a box is full of it
    assert seen.count(mix(colour, look.CARD, 0.82)) < 5 and colour in seen
    rect = shown.visualRect(shown.grid.index(shown.keys.index("waits"), status))
    ink = {picture.pixelColor(x, y).name() for x in range(rect.left(), rect.left() + table.PAD)
           for y in range(rect.top() + 2, rect.bottom() - 2)}
    assert ink == {look.CARD.lower()}  # nothing round it
    first = min(x for x in range(rect.left(), rect.right()) for y in range(rect.top() + 2, rect.bottom() - 2)
                if picture.pixelColor(x, y).name() != look.CARD.lower())
    assert first < rect.left() + table.PAD + table.PILL_PAD / 2  # its sign right at the column's room, no pill's
    asks = shown.keys.index("asks")  # needs you: a pill of its own red, far from the card
    rect = shown.visualRect(shown.grid.index(asks, status))
    left, card = rect.left() + table.PAD, QColor(look.CARD)

    def red(x: int, y: int) -> bool:
        return abs(picture.pixelColor(x, y).red() - card.red()) > 60  # the pill's own red, not the card

    top = next(y for y in range(rect.top(), rect.bottom()) if red(left + 8, y))  # its top edge
    assert red(left + 1, rect.center().y())  # its side
    assert not red(left, top)  # its corner: round, the card shows (square, it would be its red)
    assert table.main_colour([("✶ ", "#111111", None, True, False), ("wor", "#222222", None, True, False),
                              ("k", "#333333", None, True, False)]) == "#222222"
    swept = [("✶ ", "#111111", None, True, False)] + [(c, f"#0000{i:02x}", None, True, False)
                                                      for i, c in enumerate("work")]
    assert table.main_colour(swept) == "#000003"  # each letter its own: the last, never the sign's glow
    assert table.main_colour([("● idle", "#444444", None, False, False)]) == "#444444"
    assert table.main_colour([("✶ ", "#111111", None, True, False), ("wo", "#111111", None, True, False),
                              ("rk", "#222222", None, True, False)]) == "#222222"  # the sign never counts
    title = table.COLUMN["title"]
    busy = shown.keys.index("busy")
    shown.grid.item(busy, title).setData(
        [("▰▰▰", "#8b8b95"), ("▱▱▱▱▱", "#55555e"), (" 30%", "#8b8b95")], table.PARTS)
    qapp.processEvents()
    picture = shown.viewport().grab().toImage()
    rect = shown.visualRect(shown.grid.index(busy, title))
    line = shown.cells.line()
    y = int(rect.bottom() + 1 - line + line / 2)
    empty = [x for x in range(rect.left(), rect.right()) if picture.pixelColor(x, y).name() == table.BAR_EMPTY]
    s = signs.size_for(shown.cells.by_column[title][2])
    assert empty and empty[-1] - (rect.left() + table.PAD) <= 8 * s * table.BAR_CELL - 4 + 1  # one bar, its length


def test_the_columns_words_are_in_the_windows_font_and_mono_for_models_and_numbers(qapp, shown_table):
    shown = shown_table(world())
    cells = shown.cells
    for index, name in enumerate(rowwords.COLUMNS):
        plain, bold, _pm, _bm = cells.by_column[index]
        mono = name in table.MONO_COLUMNS
        assert (plain.family() == look.mono_family()) == mono, name
        assert (plain.family() == look.ui_family()) == (not mono), name
        assert bold.bold() and not plain.bold()
    assert {"model", "exit", "active"} <= table.MONO_COLUMNS and "title" not in table.MONO_COLUMNS
    assert shown.header().font().family() == look.ui_family() == shown.font().family()
    assert cells.cell() > 0 and cells.line() == round(cells.metrics.height() * table.LINE)
    wide = cells.wide([("ab", "")], table.COLUMN["title"])
    assert wide == cells.metrics.horizontalAdvance("ab") + 2 * table.PAD
    assert cells.wide([("ab", "")], 0) == wide - cells.metrics.horizontalAdvance("ab") + cells.by_column[0][
        2].horizontalAdvance("ab") + table.FIRST
    status = table.COLUMN["status"]
    bare = cells.wide([("● idle", "")], status)  # no pill: the gap before a team's counts only
    assert bare == cells.measured([("● idle", "")], status) + table.PILL_PAD + 2 * table.PAD
    asks = [("! needs you", f"bold #ffffff on {mix(*rowwords.PULSE, 0.5)}")]
    assert cells.wide(asks, status) == cells.measured(asks, status) + 2 * table.PILL_PAD + 2 * table.PAD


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
    narrow.set_motion("off")
    qapp.processEvents()
    assert not narrow.viewport().grab().isNull()
    assert table.BAR_EMPTY == look.TRACK
