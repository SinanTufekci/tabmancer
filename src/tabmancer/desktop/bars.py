"""The canvas's bars. Above, three small islands: how it is with your sessions (Top.left), the four views (Top), what each CLI
has left (Top.right). Below, Bit's floor: what is ticked and what you can begin (Dock); beside it the zoom (Zoom)."""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtGui import QFontMetricsF
from PySide6.QtWidgets import QLineEdit, QWidget

from . import barstrip as B
from . import limitpart, look
from .barstrip import Part, Strip
from .limitrows import Row
from .panelparts import Face

VIEWS = (("space", "Space", " (v)"), ("table", "Table", ""), ("board", "Board", ""), ("live", "Live", " (l)"))
GREY = "#b8c0d4"  # a head that stands for all of them
NARROWED = 170.0, 110.0  # so much of what the list is narrowed to, in words; where there is little room
TOP, SIDE, BETWEEN = 10, 12, 10  # from the window's edges; the least between two islands


def wide(parts: Sequence[Part]) -> float:
    return sum(part.rest + part.gap for part in parts) + 2 * B.PAD


def comes_out(parts: Sequence[Part]) -> float:
    """How much the widest word under the pointer adds."""
    return max((part.open - part.rest for part in parts if part.open), default=0.0)


class Dock(Strip):
    """The lower bar: pictures that say their word under the pointer."""

    new_session = Signal()
    new_team = Signal()
    search = Signal()
    stats = Signal()
    wrapped = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent, 0, 38, perch=True)
        self.setObjectName("canvas-bottom-hud")

    def acts(self, searching: bool) -> list[Part]:
        size = 34.0
        return [B.icon("new", "add", "New session", self.new_session.emit, tip="New session (n)", gap=0, size=size),
                B.icon("team", "crew", "New team", self.new_team.emit, tip="New team (T)", gap=2, size=size),
                B.field("search", 220.0, 2) if searching
                else B.icon("find", "search", "Search", self.search.emit, tip="Search sessions and conversations (/)", gap=2, size=size),
                B.icon("stats", "stats", "Stats", self.stats.emit, tip="Tokens and usage (u)", gap=2, size=size),
                B.icon("wrapped", "wrapped", "Wrapped", self.wrapped.emit, tip="Your week as a film (W)", gap=2, size=size)]


class Zoom(Strip):
    """Down on the right in Space: how near you are, how all of it is arranged, Physics, and what the heads' looks mean."""

    zoom_in = Signal()
    zoom_out = Signal()
    fit_view = Signal()
    arrange = Signal()
    physics = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        from .spacecanvas import CliLegend

        super().__init__(parent, 1, 36, perch=True)
        self.setObjectName("canvas-zoom-hud")
        self.percent, self.level = 100, 2
        self.legend = CliLegend(self)
        self.fields["legend"] = self.legend
        self.physics_btn = QWidget(self)  # what its panel opens at
        self.physics_btn.hide()
        self.resized.connect(lambda: self.physics_btn.setGeometry(self.rect_of("physics")))

    def set_percent(self, percent: int) -> None:
        if percent != self.percent:
            self.percent = percent
            self.show_parts(self.parts_at(self.level))

    def fit_budget(self, room: int) -> bool:
        """As much of the legend as there is room for; False when not even the zoom fits."""
        for level in (2, 1, 0):
            parts = self.parts_at(level)
            if wide(parts) <= room:
                self.level = level
                self.show_parts(parts)
                return True
        return False

    def parts_at(self, level: int) -> list[Part]:
        """level: 2 with the whole legend, 1 with open and closed alone, 0 without it."""
        parts = [B.icon("less", "less", "", self.zoom_out.emit, words="never", tip="Zoom out", gap=0, size=24),
                 B.number("percent", f"{self.percent}%", self.fit_view.emit, "Fit all (double-click on the ground)"),
                 B.icon("more", "add", "", self.zoom_in.emit, words="never", tip="Zoom in", gap=1, size=24),
                 B.icon("fit", "fit", "", self.fit_view.emit, words="never", tip="Fit all (double-click on the ground)", gap=1, size=26),
                 B.icon("arrange", "whole", "", self.arrange.emit, words="never", tip="Arrange the space: all teams and sessions at once",
                        gap=1, size=26),
                 B.icon("physics", "tune", "", self.physics.emit, words="never", tip="Physics: how the space holds together", gap=1, size=26)]
        if level:
            self.legend.set_show_clis(level == 2)
            parts += [B.bar("bar-legend"), B.field("legend", self.legend.width(), 4.0)]
        return parts


class Top(Strip):
    """The views' island in the middle, and all that the bars are told."""

    needs_you_clicked = Signal()
    open_clicked = Signal()
    limit_clicked = Signal()
    menu_clicked = Signal()
    filter_clear_clicked = Signal()
    untick_clicked = Signal()
    ticked_clicked = Signal()
    usage_clicked = Signal()
    mode_picked = Signal(str)
    list_view_picked = Signal(str)
    scope_toggled = Signal(bool)
    search_changed = Signal(str)
    search_closed = Signal()
    layout_changed = Signal()

    def __init__(self, accent: str, dock: Dock, parent: QWidget | None = None) -> None:
        super().__init__(parent, 0, 36)
        self.accent, self.dock = accent, dock
        self.mode, self.list_view, self.show_all_space = "space", "table", True
        self.counts, self.was = (0, 0, 0, 0), (0, 0, 0, 0)
        self.waiting: list[Face] = []
        self.came = -1  # which of them came last
        self.rows: list[Row] = []
        self.reading = self.narrowed = self.ticks_tip = ""
        self.ticked, self.searching, self.room = 0, False, 1200  # till the canvas says how much there is
        self.stands = (0, 0, 0, 0)
        self.setObjectName("canvas-top-hud")
        self.hangs = "closed"
        self.left, self.right = Strip(parent, -1, 36), Strip(parent, 1, 36)
        self.left.setObjectName("canvas-top-left")
        self.right.setObjectName("canvas-top-right")
        self.search_input = QLineEdit(dock)
        self.search_input.setObjectName("canvas-top-search")
        self.search_input.setFont(look.ui_font(9.0))
        self.search_input.setPlaceholderText("Projects, titles, messages…")
        self.search_input.setStyleSheet(f"QLineEdit {{ background: {look.GROUND}; color: {look.TEXT}; border: 1px solid {look.EDGE_STRONG};"
                                        f" border-radius: {look.RADIUS_SMALL}px; padding: 2px 8px; selection-background-color: #3a3a46; }}")
        self.search_input.textChanged.connect(self.search_changed)
        self.search_input.returnPressed.connect(self.entered)
        self.search_input.installEventFilter(self)
        self.search_input.hide()
        dock.fields["search"] = self.search_input
        self.menu_btn = QWidget(self.left)  # what the menu opens at
        self.menu_btn.setGeometry(5, 4, 28, 28)
        self.menu_btn.hide()

    # --- what they are told ---------------------------------------------------------------------------

    def set_counts(self, waiting: int, open_now: int, limited: int, total: int, crew: Sequence[Face] = ()) -> None:
        """crew: those that need you, the first first."""
        if (waiting, open_now, limited, total) != self.counts:
            self.was, self.counts = self.counts, (waiting, open_now, limited, total)
            before = {face.key for face in self.waiting}
            self.came = next((i for i, face in enumerate(crew) if face.key not in before), -1)
        self.waiting = list(crew)
        self.redo()

    def set_limits(self, rows: Sequence[Row]) -> None:
        if list(rows) != self.rows:
            self.rows = list(rows)
            self.redo()

    def set_chosen(self, narrowed: str, ticked: int, tip: str = "") -> None:
        """What the list is narrowed to, in words, and how many are ticked (tip: what a click opens)."""
        if (narrowed, ticked, tip) != (self.narrowed, self.ticked, self.ticks_tip):
            self.narrowed, self.ticked, self.ticks_tip = narrowed, ticked, tip
            self.redo()

    def set_reading(self, words: str) -> None:
        """While the list is read: that, in place of the counts."""
        if words != self.reading:
            self.reading = words
            self.redo()

    def set_mode(self, mode: str) -> None:
        self.mode = mode
        self.redo()

    def set_list_view(self, view: str) -> None:
        if view in ("table", "board", "live"):
            self.list_view = view
            self.redo()

    def set_scope(self, show_all: bool) -> None:
        self.show_all_space = show_all
        self.redo()

    def _toggle_scope(self) -> None:
        self.set_scope(not self.show_all_space)
        self.scope_toggled.emit(self.show_all_space)

    def pick(self, view: str) -> None:
        if view == "space":
            self.mode_picked.emit("space")
            return
        if view != self.list_view:
            self.set_list_view(view)
            self.list_view_picked.emit(view)
        if self.mode != "list":
            self.mode_picked.emit("list")

    def open_search(self, initial: str = "") -> None:
        self.searching = True
        if initial and self.search_input.text() != initial:
            self.search_input.setText(initial)
        self.redo()
        self.search_input.show()
        self.search_input.setFocus()
        self.search_input.selectAll()

    def entered(self) -> None:
        """Enter in the search: back to what was found; with nothing typed it folds."""
        if not self.search_input.text():
            self.close_search()
        self.search_closed.emit()

    def eventFilter(self, watched, event) -> bool:
        if (watched is self.search_input and event.type() == QEvent.Type.FocusOut and self.searching and not self.search_input.text()
                and event.reason() not in (Qt.FocusReason.ActiveWindowFocusReason, Qt.FocusReason.PopupFocusReason)):
            self.close_search()  # nothing typed, and the keys are elsewhere now
        return super().eventFilter(watched, event)

    def close_search(self, clear: bool = False) -> None:
        if clear:
            self.search_input.clear()
        self.searching = False
        self.search_input.hide()  # at once: its place folds behind it
        self.redo()

    # --- what stands in them --------------------------------------------------------------------------

    def fit_budget(self, room: int) -> None:
        if room != self.room:
            self.room = room
            self.redo()

    def views(self, words: str, whole: bool = False) -> list[Part]:
        """words: 'always', 'hover' (the one you are in says its word all the same), 'least' (that one too only so), 'never'.
        whole: with the closed ones' switch, which only Space has, wherever you are."""
        now = "space" if self.mode == "space" else self.list_view
        parts = [B.icon(key, key, word, lambda key=key: self.pick(key), chosen=key == now, words="hover" if words in ("least", "never") else "always" if key == now else words, gap=2, tip=word + hint,
                        steady=True)
                 for key, word, hint in VIEWS]
        if self.mode == "space" or whole:
            parts.append(B.shut(self.show_all_space, self._toggle_scope, "Closed sessions in Space: shown, or only the open ones"))
        return parts

    def state(self, words: str, own: int) -> list[Part]:
        """The menu, what it is narrowed to, and how many need you, are open, are at a limit. own: so many of those that need
        you with their own faces."""
        parts = [B.icon("menu", "menu", "", self.menu_clicked.emit, words="never", tip="Menu (Views, Session, Team, Settings, Help)", gap=0)]
        if self.reading:
            said = self.reading
            return [*parts, Part("reading", B.wide(said) + 12, lambda p, box, _o, _n: B.say(p, said, "word", box.left() + 6, box, look.MUTED), says=said)]
        waiting, open_now, limited, _ = self.counts
        if self.narrowed:
            short = QFontMetricsF(B.ui("word")).elidedText(self.narrowed, Qt.TextElideMode.ElideRight, NARROWED[words != "always"])
            tip = "Show all again (Esc)" if short == self.narrowed else f"{self.narrowed}\nShow all again (Esc)"
            parts.append(B.icon("narrowed", "close", short, self.filter_clear_clicked.emit, words="always", plain=True, tip=tip))
        if waiting:
            crew = self.waiting[:own] or [Face(state="needs", tint=GREY)]
            parts.append(B.count("needs", crew, waiting, self.was[0], "needs you" if waiting == 1 else "need you", self.needs_you_clicked.emit,
                                 tip="The next one that needs you (j)", colour=look.RED, words=words, came=self.came))
        parts.append(B.count("open", [Face(state="working", tint=GREY)], open_now, self.was[1], "open", self.open_clicked.emit, tip="Only the open ones (1)", words=words))
        if limited:
            parts.append(B.count("limit", [Face(state="stopped", mark="limit", tint=GREY)], limited, self.was[2], "at a limit", self.limit_clicked.emit,
                                 tip="Continue those stopped at a limit (c)", colour=look.AMBER, words=words))
        return parts

    def redo(self) -> None:
        """What fits, from everything to the least: first the limits' blocks go, then the counts' words, the views' words, how
        many of those that need you show their own face, a model's own limit that is not near its end, the word of the view you
        are in; then the CLIs stand under each other, and last goes when a window starts anew. A CLI's name, and which window a
        share is of, never go."""
        parent = self.parentWidget()
        if parent is None:
            return
        room = self.room - 2 * BETWEEN
        steps = [("always", 5, "always", 0), ("always", 5, "always", 1), ("hover", 5, "always", 1), ("hover", 3, "hover", 1), ("hover", 1, "hover", 1),
                 ("hover", 1, "hover", 2), ("hover", 1, "least", 2)]
        steps = [(*step, False) for step in steps] + [("hover", 3, "always", 0, True), ("hover", 3, "hover", 0, True), ("hover", 1, "hover", 1, True),
                                                      ("hover", 1, "least", 2, True), ("never", 1, "never", 2, True), ("never", 1, "never", 3, True)]
        for words, own, tabs, level, piled in steps:
            left, views = self.state(words, own), self.views(tabs)
            if tabs == "never":  # no word comes out any more: the tips say them
                for part in (*left, *views):
                    part.open = 0.0
            right = (limitpart.under if piled else limitpart.beside)(self.rows, level, self.usage_clicked.emit) if self.rows else []
            spare = room - wide(left) - wide(views) - (wide(right) if right else 0)
            if spare >= comes_out(left) + comes_out(views):
                break
        tall = limitpart.tall(self.rows) if right and piled else limitpart.TALL
        if comes_out(right) > spare - comes_out(left) - comes_out(views):
            for part in right:
                part.open = 0.0
        self.right.tall = tall
        self.left.show_parts(left)
        self.show_parts(views)
        self.right.show_parts(right)
        self.right.setVisible(bool(right))
        self.left.stand(SIDE, TOP)
        self.right.stand(SIDE + self.room, TOP)
        # The four have the middle and Space's switch hangs right of them, in every view where it has the room: they stand
        # still under a pointer that goes through them.
        whole = self.views(tabs, True)
        if tabs == "never" or spare - wide(whole) + wide(views) < comes_out(left) + comes_out(whole):
            whole = views
        switch = sum(part.rest + part.gap for part in whole if part.key == "closed")
        half, middle = (wide(whole) + comes_out(whole)) / 2, SIDE + (self.room + switch) / 2
        least = SIDE + wide(left) + comes_out(left) + BETWEEN + half
        most = SIDE + self.room - (wide(right) + comes_out(right) + BETWEEN if right else 0) - half
        at = max(least, min(middle, most)) if most >= least else (least + most) / 2
        self.stand(round(at - switch / 2), TOP)
        ticks = []
        if self.ticked:
            ticks = [B.chip(self.ticked, "Open them", self.ticked_clicked.emit, self.accent, gap=0, tip=self.ticks_tip or "Open the ticked ones (Enter)"),
                     B.icon("untick", "close", "", self.untick_clicked.emit, words="never", tip="Untick them", gap=1, size=22), B.bar("bar-ticks")]
        below = [*ticks, *self.dock.acts(self.searching)]
        self.dock.show_parts(below)
        stands = (round(wide(left)), round(wide(right)) if right else 0, tall, round(wide(below)))
        if stands != self.stands:  # what is beside and under them moves too
            self.stands = stands
            self.layout_changed.emit()
