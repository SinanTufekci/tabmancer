"""`tabmancer cleanup` in the window: the sessions on disk, biggest first, the ones ticked moved to the Recycle Bin (Trash
elsewhere), as the terminal's clean-up screen does it, in the small windows' frame (CleanupDialog). Measuring them and
moving them run off the window's thread (Disk: diskclean.collect walks every transcript; the Recycle Bin can take a
while). What its keys tick is cleanupwords.py's, one copy with the terminal's; an open session is never ticked, and
which are open is asked again as they move (diskclean.trash)."""

from __future__ import annotations

import threading
from collections.abc import Callable
from datetime import datetime

from PySide6.QtCore import QObject, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QKeyEvent, QPainter, QShowEvent
from PySide6.QtWidgets import QWidget

from .. import cleanupwords, diskclean, errorlog
from ..diskclean import BIN, Item, human
from . import look
from .house import TICKED, Act, Card, Cell, Col, House, Line, Rows, Twice, face_of, words

LOSES = f"They leave Claude Code's /resume until you restore them from the {BIN}."
KEYS = "↑↓ pick · Space ticks"
FOLDED = 3  # as many of its files are named in sight; all of them on hover


def many(items: list[Item]) -> str:
    """'3 sessions, 1.2 GB'."""
    return f"{len(items)} session{'s' * (len(items) != 1)}, {human(sum(item.size for item in items))}"


def ago(when: datetime, now: datetime | None = None) -> str:
    days = ((now or datetime.now()).date() - when.date()).days
    return ("today" if days < 1 else "yesterday" if days < 2 else f"{days} days ago" if days < 60 else
            f"{days // 30} months ago")


class Disk(QObject):
    """The sessions on disk measured, and the picked ones moved, on threads of their own; back on the window's
    thread by a Signal. read: the items (diskclean.Item, biggest first); moved: the ones moved and the
    problems, as diskclean.trash gives them."""

    read = Signal(object)
    moved = Signal(object, object)
    failed = Signal(str)  # measuring or moving went wrong: what to say (logged in errors.log)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.workers: list[threading.Thread] = []

    def collect(self) -> None:
        self.start("collect", lambda: self.send("read", diskclean.collect()))  # looked up when called: tests stand in

    def trash(self, items: list[Item]) -> None:
        self.start("trash", lambda: self.send("moved", *diskclean.trash(items)))

    def start(self, name: str, work: Callable[[], None]) -> None:
        """work on a thread of its own; what it raises is logged and said (failed), never left measuring."""
        self.workers = [thread for thread in self.workers if thread.is_alive()]
        thread = threading.Thread(target=errorlog.guarded, args=(f"desktop.cleanup.{name}", work), daemon=True,
                                  kwargs={"failed": lambda error, path: self.send(
                                      "failed", errorlog.failed_words(name, error, path))},
                                  name="tabmancer-cleanup")
        self.workers.append(thread)
        thread.start()

    def send(self, signal: str, *args: object) -> None:
        try:
            getattr(self, signal).emit(*args)
        except RuntimeError:
            pass  # the window has gone meanwhile

    def settle(self, seconds: float = 10) -> None:
        for thread in list(self.workers):
            thread.join(seconds)


class Blocks(QWidget):
    """All the room the sessions take as a row of small blocks: the ticked ones' lit, an open one's darker."""

    STEP, INSET = 9, 9

    def __init__(self) -> None:
        super().__init__()
        self.parts: list[tuple[int, bool, bool]] = []  # each one's size, ticked, open
        self.setFixedHeight(20)

    def set(self, parts: list[tuple[int, bool, bool]]) -> None:
        self.parts = parts
        self.update()

    def cells(self) -> list[tuple[bool, bool]]:
        """Each block's session: ticked, open."""
        total = sum(size for size, _, _ in self.parts)
        count = max(0, (self.width() - 2 * self.INSET) // self.STEP) if total else 0
        out: list[tuple[bool, bool]] = []
        upto = 0
        for size, on, is_open in self.parts:
            upto += size
            out += [(on, is_open)] * (round(upto / total * count) - len(out)) if total else []
        return out

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        for i, (on, is_open) in enumerate(self.cells()):
            ink = TICKED if on else look.LINE if is_open else look.EDGE_STRONG
            p.fillRect(QRectF(self.INSET + i * self.STEP, 4, self.STEP - 2, 11), QColor(ink))
        p.end()


class Stepping(Rows):
    """Space ticks a row and goes on to the next, as in the terminal; a click on a tick stays."""

    def keyPressEvent(self, event: QKeyEvent) -> None:
        line = self.line() if not event.isAutoRepeat() else None
        super().keyPressEvent(event)
        if event.key() == Qt.Key.Key_Space and line is not None and not line.off:
            below = self.model().index(self.currentIndex().row() + 1, 0)
            if below.isValid():
                self.setCurrentIndex(below)


class CleanupDialog(House):
    """Space (or a click on a tick) ticks a row, O those older than cleanupwords.OLDER_DAYS, A all or none; Enter asks,
    and again moves them (Esc, another tick or a few seconds take the question back); Esc closes it.
    changed: sessions moved, so the window reads its sessions again. Window-modal, never waited on."""

    changed = Signal()

    def __init__(self, parent: QWidget | None, accent: str, disk: Disk | None = None) -> None:
        super().__init__(parent, "Free disk space", f"old sessions to the {BIN}", bit="think", wide=860, accent=accent)
        self.disk = disk or Disk(self)
        self.items: dict[str, Item] = {}
        self.selected: set[str] = set()
        self.busy = True  # measuring or moving: no key ticks or moves
        held = self.add(Card("Sessions", " "))
        self.sum = held.about
        self.older = Act(f"Older than {cleanupwords.OLDER_DAYS} days", "O", accent=accent)
        self.every = Act("All", "A", accent=accent)
        self.older.clicked.connect(lambda: self.tick(cleanupwords.with_older(self.items, self.selected)))
        self.every.clicked.connect(lambda: self.tick(cleanupwords.all_or_none(self.items, self.selected)))
        held.top.addWidget(self.older)
        held.top.addWidget(self.every)
        self.blocks = held.add(Blocks())
        self.rows = held.rows(Stepping((Col("project", 130), Col("what it was about"), Col("last active", 100),
                                        Col("size", 120)), accent), 57)
        self.detail = self.add(Card()).add(words("", look.QUIET, 9.4))
        self.detail.setContentsMargins(9, 4, 9, 4)
        self.detail.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.detail.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.detail.setMinimumHeight(4 * self.detail.fontMetrics().lineSpacing() + 10)  # the list stays where it is
        self.act("Close", "Esc", do=self.reject)
        self.go = self.act("Move to the bin", "Enter", "start")
        self.asks = Twice(self, self.go, self.question, lambda: LOSES, self.move_them, self.rest)
        self.rows.ticked.connect(lambda sid: self.tick(cleanupwords.toggled(self.items, self.selected, sid)))
        self.rows.chosen.connect(lambda _sid: self.go.click())
        self.rows.picked.connect(lambda _sid: self.show_detail())
        self.disk.read.connect(self.show_items)
        self.disk.moved.connect(self.came)
        self.disk.failed.connect(self.went_wrong)
        self.finished.connect(self.deleteLater)
        self.tell(cleanupwords.MEASURING, look.QUIET, "")
        self.may()
        self.disk.collect()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self.rows.setFocus()  # ↑↓ and the keys go to the list at once

    # --- the list -----------------------------------------------------------------------------------

    def show_items(self, items: list[Item]) -> None:
        """The sessions as rows, biggest first; the picked row kept where it still is."""
        self.items = {item.session.session_id: item for item in items}
        self.selected &= set(self.items)
        self.busy = False
        self.draw()
        self.rest()
        self.fit()
        self.rows.setFocus()

    def draw(self) -> None:
        biggest = max((item.size for item in self.items.values()), default=0) or 1
        self.rows.fill([self.line(sid, item, biggest) for sid, item in self.items.items()])
        self.blocks.set([(item.size, sid in self.selected, item.is_open) for sid, item in self.items.items()])
        self.sum.setText(f"{len(self.items)} use {human(sum(item.size for item in self.items.values()))} · Claude Code deletes "
                         f"those older than {diskclean.claude_cleanup_days()} days by itself")
        self.show_detail()

    def line(self, sid: str, item: Item, biggest: int) -> Line:
        s, on = item.session, sid in self.selected
        when = Cell("open now", look.GREEN) if item.is_open else Cell(ago(s.last_active), look.QUIET)
        size = Cell(human(item.size), look.TEXT if on else look.QUIET, mono=True, share=item.size / biggest)
        return Line(sid, (Cell(s.project, bold=True), s.title, when, size), on=on, off=item.is_open, face=face_of(s))

    def current(self) -> Item | None:
        line = self.rows.line()
        return self.items.get(line.key) if line is not None else None

    def show_detail(self) -> None:
        """The picked one: its folder and when it was last active, its first prompt, what it keeps on disk (cleanupwords.
        detail_parts has the same for the terminal); an open one says that it stays."""
        item = self.current()
        if item is None:
            self.detail.setText("")
            self.detail.setToolTip("")
            return
        s = item.session
        files = [f"{human(diskclean.disk_size(path))}  {path}" for path in item.files]
        kept = "  ·  ".join(f"{path.name} {human(diskclean.disk_size(path))}" for path in item.files[:FOLDED])
        more = f"  ·  {len(files) - FOLDED} more" if len(files) > FOLDED else ""
        said = [cleanupwords.OPEN_NOW] if item.is_open else []
        said += [f"{s.cwd}  ·  last active {s.last_active:%d %b %Y, %H:%M}"]
        said += [f"Began with: {' '.join(s.first_prompt.split())[:200]}"] if s.first_prompt else []
        self.detail.setText("\n".join([*said, *([f"On disk: {kept}{more}"] if files else [])]))
        self.detail.setToolTip("\n".join(files))

    # --- the foot -----------------------------------------------------------------------------------

    def may(self) -> None:
        """The buttons as they can be pressed now."""
        for made in (self.older, self.every):
            made.setEnabled(not self.busy and any(not item.is_open for item in self.items.values()))
        self.go.setEnabled(not self.busy and bool(self.selected))

    def rest(self) -> None:
        """What Enter would do now."""
        chosen = self.chosen()
        self.go.setText(f"Move {len(chosen)} to the bin" if chosen else "Move to the bin")
        self.may()
        self.tell(f"Moves {many(chosen)}, to the {BIN}." if chosen else
                  "Nothing ticked yet." if self.items else cleanupwords.NONE_ON_DISK,
                  look.GREEN if chosen else look.QUIET, KEYS if self.items else "")

    def chosen(self) -> list[Item]:
        return [item for sid, item in self.items.items() if sid in self.selected]

    def tick(self, selected: set[str]) -> None:
        if self.busy:
            return
        self.asks.disarm()
        self.selected = selected
        self.draw()
        self.rest()

    def question(self) -> str:
        return f"Really move {len(self.selected)}?" if self.selected and not self.busy else ""

    def move_them(self) -> None:
        """The ticked ones to the Recycle Bin, on a thread (came: what it came to)."""
        chosen = self.chosen()
        self.busy = True
        self.go.setText("Move to the bin")
        self.may()
        self.tell(cleanupwords.moving_words(chosen), look.QUIET, "")
        self.bit.do("carry")
        self.disk.trash(chosen)

    def came(self, moved: list[Item], problems: list[str]) -> None:
        """Moved: what it came to said, the rest listed, and the window told to read its sessions again."""
        rest, self.selected = cleanupwords.after_move(self.items, self.selected, moved)
        self.show_items(rest)
        done = f"Moved {many(moved)}, to the {BIN}: restore them there."
        self.tell("\n".join([*([done] if moved or not problems else ["Nothing was moved."]), *problems[:5]]),
                  look.RED if problems else look.GREEN)
        self.bit.do("worried" if problems else "cheer")
        self.fit()
        if moved:
            self.changed.emit()

    def went_wrong(self, said: str) -> None:
        """Measuring or moving failed: said, and the keys work again on the list as it stands (never left at "Measuring…",
        nor "No sessions on disk", not known)."""
        self.busy = False
        self.may()
        if self.items:
            self.draw()
        self.tell(said, look.RED, "")
        self.bit.do("worried")
        self.fit()

    # --- the keys -----------------------------------------------------------------------------------

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key = event.key()
        if key in (Qt.Key.Key_Escape, Qt.Key.Key_N) and self.asks.armed:
            self.asks.back()  # not moved, and the list stays
        elif event.isAutoRepeat():
            return  # a key held down is one press
        elif key == Qt.Key.Key_Y and self.asks.armed:
            self.asks.by_key(event)  # y and n answer it as in the terminal
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.go.click()
        elif key == Qt.Key.Key_O:
            self.older.click()
        elif key == Qt.Key.Key_A:
            self.every.click()
        else:
            super().keyPressEvent(event)
