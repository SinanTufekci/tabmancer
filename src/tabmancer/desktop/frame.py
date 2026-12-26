"""What the desktop windows share: one window a name (a door the same command knocks at instead of
opening a second), the layout kept in desktop.json, the keys dialog, the demo's made-up world, and Python's
cycle collector kept on the GUI thread while a window is up (Collector)."""

from __future__ import annotations

import base64
import contextlib
import gc
import hashlib
import math
import os
import shutil
import sys
import tempfile
from collections.abc import Callable, Generator, Mapping
from datetime import date, timedelta
from functools import partial
from pathlib import Path
from typing import Any

from PySide6.QtCore import QByteArray, QEvent, QObject, Qt, QTimer
from PySide6.QtGui import QKeySequence
from PySide6.QtNetwork import QAbstractSocket, QLocalServer, QLocalSocket
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QDockWidget,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QVBoxLayout,
    QWidget,
)

from ..config import config_dir, kept_json, merge_json, read_json
from ..demo import ENVIRON as DEMO_ENV  # what demo.prepare points elsewhere, put back after (made_up_world)
from . import look
from .formparts import keys_html
from .widgets import text_label

KNOCK_MS = 500  # how long a second window waits for the first to answer
LAYOUT_FILE = "desktop.json"
LAYOUT_VERSION = 5  # 2: the Bit panel gone from the layout (a v1 layout would leave an empty strip where it was);
# 3: the Teams panel over Preview, Projects alone on the left (Sinan's pick C): a kept layout takes it once;
# 4: the Team panel gone (the Teams panel's focus and the Preview do its work): no empty tab left where it was;
# 5: the Tokens panel, out of Projects, under it at the bottom-left corner (Sinan, 2026-12-02)
COLLECT_MS = 1000  # how often the GUI thread looks whether Python's cycle collector is due, while a window is up
# Of the youngest generation's collections, every MIDDLE_EVERY-th takes the middle one too and every FULL_EVERY-th
# all of it: gc's own default schedule (thresholds 10 and 10), counted here, since 3.14's incremental collector
# counts no older generation (its get_threshold is (2000, 10, 0) and get_count's last stays 0).
MIDDLE_EVERY = 10
FULL_EVERY = 100


class Collector(QObject):
    """Python's cycle collector, on the GUI thread only while a window is up. Left automatic, it runs on whichever
    thread allocates past its threshold (the store's reader, most often), and a cycle holding a Qt object (a
    window or a dialog gone) is then freed there, off the thread Qt objects belong to: an access violation
    (Windows CI, 2026-11-26). So from the first window to the last automatic collection is off, and a timer
    here collects the youngest generation once it is past its threshold (pyqtgraph's GarbageCollector), the
    older ones as often as gc would (MIDDLE_EVERY, FULL_EVERY); the last window gone (closed, or deleted
    unclosed), all is collected here and it is as it was."""

    def __init__(self, app: QObject) -> None:
        super().__init__(app)
        self.held: set[int] = set()  # the windows up, by the number each was given
        self.made = 0
        self.was_on = True
        self.young = 0  # the youngest generation's collections here
        self.timer = QTimer(self)
        self.timer.setInterval(COLLECT_MS)
        self.timer.timeout.connect(self.check)

    def hold(self, window: QObject) -> Callable[[], None]:
        """A window up: automatic collection off till the last one goes. What lets go of it, which its closing
        calls; deleted unclosed, it lets go by itself."""
        self.made += 1
        if not self.held:
            self.was_on = gc.isenabled()
            gc.disable()
            self.timer.start()
        self.held.add(self.made)
        done = partial(self.let_go, self.made)
        window.destroyed.connect(done)
        return done

    def let_go(self, key: int, *_destroyed: object) -> None:
        if key not in self.held:
            return
        self.held.discard(key)
        if not self.held:
            self.timer.stop()
            gc.collect()
            if self.was_on:
                gc.enable()

    def check(self) -> None:
        """The youngest generation collected once it is past its threshold; with it, every MIDDLE_EVERY-th time
        the middle one (3.14: an increment of the old one), every FULL_EVERY-th time all. Only the youngest
        generation's count and threshold are read: they mean the same on every Python, the others do not."""
        if gc.get_count()[0] <= gc.get_threshold()[0]:
            return
        gc.collect(0)
        self.young += 1
        if self.young % FULL_EVERY == 0:
            gc.collect()
        elif self.young % MIDDLE_EVERY == 0:
            gc.collect(1)


def collector() -> Collector:
    """The application's Collector, made the first time a window asks."""
    app = QApplication.instance()
    found = app.findChild(Collector)
    return found if found is not None else Collector(app)


def door(kind: str, name: str = "") -> str:
    """The name an open window listens on: one per kind of window, name (a team's) and tabmancer
    folder (the demo's is a folder of its own)."""
    key = f"{config_dir()}\0{name}".encode()
    return f"tabmancer-{kind}-{hashlib.sha256(key).hexdigest()[:20]}"


def knock(name: str, said: str = "") -> bool:
    """Whether a window listens on this door; if one does, it comes to the front, told said (a word it knows,
    as the dashboard's view for `tabmancer live`) when there is one."""
    if sys.platform == "win32":  # this process may take the front (started from what you typed in): let that window
        import ctypes

        ctypes.windll.user32.AllowSetForegroundWindow(-1)  # ASFW_ANY
    caller = QLocalSocket()
    caller.connectToServer(name)
    if not caller.waitForConnected(KNOCK_MS):
        return False
    if said:
        caller.write(said.encode("utf-8") + b"\n")
        caller.waitForBytesWritten(KNOCK_MS)
    caller.disconnectFromServer()  # what was written goes first, then it hangs up
    if said and caller.state() != QLocalSocket.LocalSocketState.UnconnectedState:
        caller.waitForDisconnected(KNOCK_MS)  # else the word goes with the socket as this returns, unsent
    return True


def listen(server: QLocalServer, name: str) -> None:
    if not server.listen(name) and server.serverError() == QAbstractSocket.SocketError.AddressInUseError:
        QLocalServer.removeServer(name)  # left by a window that ended without closing (Unix); knock found none
        server.listen(name)


def restore_layout(window: QMainWindow, key: str) -> set[str] | None:
    """The window's size, place and panels as it was last closed (desktop.json, under key). Says
    which panels (by object name) that layout knew, so one new since can go where it starts
    (place_new): Qt squeezes a panel its saved layout does not name in beside the others. A layout
    kept before it named them knew none. None: nothing kept or readable, the panels as they start."""
    saved = read_json(LAYOUT_FILE)
    kept = saved.get(key) if isinstance(saved, dict) else None
    if not isinstance(kept, dict):
        return None
    try:
        if kept.get("geometry"):
            window.restoreGeometry(QByteArray(base64.b64decode(kept["geometry"])))
        if kept.get("state") and not window.restoreState(QByteArray(base64.b64decode(kept["state"])),
                                                         LAYOUT_VERSION):
            return None
    except (TypeError, ValueError):
        return None  # a layout written by hand or cut short: the panels as they start
    named = kept.get("docks")
    return {name for name in named if isinstance(name, str)} if isinstance(named, list) else set()


def save_layout(window: QMainWindow, key: str) -> None:
    merge_json(LAYOUT_FILE, **{key: {
        "geometry": base64.b64encode(bytes(window.saveGeometry().data())).decode("ascii"),
        "state": base64.b64encode(bytes(window.saveState(LAYOUT_VERSION).data())).decode("ascii"),
        "docks": sorted(dock.objectName() for dock in window.findChildren(QDockWidget))}})


_unseen: set[str] = set()  # what of desktop.json could not be read as the window asked for it


def _kept_layout(key: str) -> object:
    """What is kept under a key of what is saved whole (the Space's links, pins and homes); noted where it could not be
    read, so that _with_unseen puts it back before it is saved over."""
    raw = kept_json(LAYOUT_FILE)
    (_unseen.add if raw is None else _unseen.discard)(key)
    return (raw or {}).get(key)


def _with_unseen(key: str, load: Callable[[], Any], both: Callable[[Any], Any], new: Any) -> Any:
    """new, and with it what was kept and this window never saw: it was never yours to take away here."""
    if key not in _unseen:
        return new
    kept = load()
    _unseen.add(key)  # for as long as this window is up: it still shows none of them
    return both(kept)


def save_geometry(window: QMainWindow, key: str) -> None:
    """Save window geometry without clobbering a previously kept Classic dock state."""
    raw = kept_json(LAYOUT_FILE)
    if raw is None:
        return
    kept = dict(raw[key]) if isinstance(raw.get(key), dict) else {}
    kept["geometry"] = base64.b64encode(bytes(window.saveGeometry().data())).decode("ascii")
    merge_json(LAYOUT_FILE, **{key: kept})


def load_workspace() -> str:
    """Saved desktop workspace mode: 'canvas' (Option B Infinite Space, default) or 'classic' (5 docks)."""
    raw = read_json(LAYOUT_FILE)
    kept = raw.get("workspace") if isinstance(raw, dict) else None
    return kept if kept in ("canvas", "classic") else "canvas"


def save_workspace(mode: str) -> None:
    if mode in ("canvas", "classic"):
        merge_json(LAYOUT_FILE, workspace=mode)


def load_canvas_prefs() -> tuple[bool, bool]:
    """Saved Canvas Mode left HUD collapse & tokens fold flags."""
    raw = read_json(LAYOUT_FILE)
    kept = raw.get("canvas_prefs") if isinstance(raw, dict) else None
    if isinstance(kept, dict):
        return bool(kept.get("left_collapsed", False)), bool(kept.get("tokens_folded", False))
    return False, False


def save_canvas_prefs(left_collapsed: bool, tokens_folded: bool) -> None:
    merge_json(LAYOUT_FILE, canvas_prefs={"left_collapsed": left_collapsed, "tokens_folded": tokens_folded})


def load_canvas_scope() -> bool:
    """Saved Canvas Space node scope: True for 'All nodes' (default), False for 'Live only'."""
    raw = read_json(LAYOUT_FILE)
    kept = raw.get("canvas_show_all") if isinstance(raw, dict) else None
    return kept if isinstance(kept, bool) else True


def save_canvas_scope(show_all: bool) -> None:
    merge_json(LAYOUT_FILE, canvas_show_all=bool(show_all))


def load_canvas_links() -> list[tuple[str, str]]:
    """Saved visual-only relation links between sessions on the Canvas Space (not teams)."""
    kept = _kept_layout("canvas_links")
    out: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    if isinstance(kept, list):
        for item in kept:
            if isinstance(item, list | tuple) and len(item) == 2:
                a, b = str(item[0] or "").strip(), str(item[1] or "").strip()
                if a and b and a != b:
                    pair = (a, b) if a <= b else (b, a)
                    if pair not in seen:
                        seen.add(pair)
                        out.append(pair)
    return out


def save_canvas_links(links: list[tuple[str, str]] | set[tuple[str, str]]) -> None:
    links = _with_unseen("canvas_links", load_canvas_links, lambda kept: [*kept, *links], links)
    clean = sorted({(a, b) if a <= b else (b, a) for a, b in links if a and b and a != b})
    merge_json(LAYOUT_FILE, canvas_links=[[a, b] for a, b in clean])


def load_canvas_pins() -> dict[str, tuple[float, float]]:
    """Saved pinned world coordinates for sessions on the Canvas Space ({session_id: (x, y)})."""
    kept = _kept_layout("canvas_pins")
    out: dict[str, tuple[float, float]] = {}
    if isinstance(kept, dict):
        for sid, pos in kept.items():
            if (isinstance(sid, str) and sid and isinstance(pos, list | tuple) and len(pos) == 2
                    and isinstance(pos[0], int | float) and isinstance(pos[1], int | float)
                    and not isinstance(pos[0], bool) and not isinstance(pos[1], bool)):
                out[sid] = (float(pos[0]), float(pos[1]))
    return out


def save_canvas_pins(pins: dict[str, tuple[float, float]]) -> None:
    pins = _with_unseen("canvas_pins", load_canvas_pins, lambda kept: {**kept, **pins}, pins)
    clean = {sid: [round(float(x), 1), round(float(y), 1)] for sid, (x, y) in pins.items() if sid}
    merge_json(LAYOUT_FILE, canvas_pins=clean)


HOMES_DAYS, HOMES_MOST = 30, 300  # a home nobody came back to in this many days is let go; so many at the most


def load_canvas_homes() -> dict[str, dict]:
    """Where each team, project and lone session lives on the Canvas Space, and the order of its slots
    ({"team:shop": {"x", "y", "order", "made", "tint", "seen"}}); a broken one is left out."""
    kept = _kept_layout("canvas_homes")
    out: dict[str, dict] = {}
    for key, home in (kept.items() if isinstance(kept, dict) else ()):
        if not isinstance(home, dict):
            continue
        x, y, order = home.get("x"), home.get("y"), home.get("order")
        if (isinstance(x, int | float) and isinstance(y, int | float) and not isinstance(x, bool)
                and not isinstance(y, bool) and math.isfinite(x) and math.isfinite(y) and isinstance(order, list)):
            out[key] = {"x": float(x), "y": float(y), "order": list(dict.fromkeys(n for n in order if isinstance(n, str))),
                        "made": str(home.get("made") or ""), "tint": str(home.get("tint") or ""),
                        "seen": str(home.get("seen") or "")}
    return out


def save_canvas_homes(homes: dict[str, dict]) -> None:
    """The homes, the ones long empty left out: desktop.json does not grow with every session ever opened."""
    homes = _with_unseen("canvas_homes", load_canvas_homes, lambda kept: {**kept, **homes}, homes)
    since = (date.today() - timedelta(days=HOMES_DAYS)).isoformat()
    lived = sorted(((key, home) for key, home in homes.items() if home["seen"] >= since),
                   key=lambda item: item[1]["seen"], reverse=True)[:HOMES_MOST]
    merge_json(LAYOUT_FILE, canvas_homes=dict(sorted(lived)))


def load_tutorial_seen() -> bool:
    """Whether the user has already completed or dismissed the first-run Quick Tour."""
    raw = read_json(LAYOUT_FILE)
    return bool(isinstance(raw, dict) and raw.get("tutorial_seen") is True)


def save_tutorial_seen(seen: bool = True) -> None:
    merge_json(LAYOUT_FILE, tutorial_seen=bool(seen))


def sequences(key: str) -> list[QKeySequence]:
    """The shortcuts of a key as keys.KEYS writes it: 'j', 'T' (Shift+T), 'Enter', 'Esc', '?'."""
    named = {"Enter": ["Return", "Enter"], "Esc": ["Escape"], "?": ["?", "Shift+?"], "← →": [], "Space": ["Space"],
             "Tab": ["Tab"], "Del": ["Delete"]}
    if key in named:
        return [QKeySequence(k) for k in named[key]]
    if len(key) == 1 and key.isalpha() and key.isupper():
        return [QKeySequence(f"Shift+{key}")]
    return [QKeySequence(key.upper())]


def place_new(window: QMainWindow, known: set[str] | None, dock: QDockWidget, beside: list[QDockWidget],
              area: Qt.DockWidgetArea, over: QDockWidget | None = None) -> None:
    """A panel the kept layout did not know: over the panel named by over when that one is docked (the
    Teams panel over Preview; closed too, so it is there when that one comes back), else a tab behind the
    first of beside that is docked and shown, which stays in front, else in area; shown either way. One it knew
    stays as it was kept, closed too."""
    if known is None or dock.objectName() in known:
        return
    if over is not None and not over.isFloating():
        window.splitDockWidget(over, dock, Qt.Orientation.Vertical)  # under it first, in its place
        window.splitDockWidget(dock, over, Qt.Orientation.Vertical)  # then that one moved under it
        dock.show()
        return
    for other in beside:
        if not other.isHidden() and not other.isFloating():
            window.tabifyDockWidget(other, dock)
            other.raise_()
            break
    else:
        window.addDockWidget(area, dock)
    dock.show()


KEY_ROLE = Qt.ItemDataRole.UserRole  # a line's key; none on a group's heading or a gap
KEYS_NOTE = "Enter runs the picked key, as if it had been pressed in the window."
KEYS_SELF = "? opens this list."


class KeysDialog(QDialog):
    """?: every key, what it does, and where the ones this window does not do are done (elsewhere; own: a key's
    own words for that). With run, as the terminal's ? menu: ↑↓ picks a line, Enter (or a double click) runs its
    key as if pressed, this list gone first; a greyed one only says why, under the list. q, ? and Esc close it."""

    def __init__(self, parent: QWidget, title: str, groups: list, here: set[str], elsewhere: str,
                 own: Mapping[str, str] | None = None, run: Callable[[str], None] | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(760, 560)
        self.run = run
        self.where = {key: (own or {}).get(key, elsewhere) for _, keys in groups for key, _, _ in keys
                      if key not in here}
        box = QVBoxLayout(self)
        top = text_label("", look.TEXT, 9.5)
        top.setText(look.span("Every key", f"bold {look.TEXT}") + look.span(
            "   the menus and the footer show the common ones" + ("; Enter runs any of these" if run else ""),
            look.MUTED))
        box.addWidget(top)
        self.rows = QListWidget()
        self.rows.setFont(look.font(9.5))
        self.rows.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.rows.setWordWrap(True)
        for n, (group, keys) in enumerate(groups):
            if n:
                self.add_line("")
            self.add_line(group.upper(), look.MUTED, bold=True)
            wide = max(6, *(len(key) + 2 for key, _, _ in keys))
            for key, _action, words in keys:
                where = f"   ({self.where[key]})" if key in self.where else ""
                self.add_line(f"{key:<{wide}}{words}{where}", look.DIM if where else look.TEXT, key=key)
        box.addWidget(self.rows, 1)
        self.note = text_label("", look.MUTED, 9, wrap=True)
        box.addWidget(self.note)
        hint = text_label("", look.DIM, 8.5)
        hint.setText(keys_html([("↑ ↓", "pick"), ("Enter", "run it"), ("Esc", "close")] if run else
                               [("Esc", "close")]))
        box.addWidget(hint)
        self.setStyleSheet(f"QDialog {{ background:{look.SURFACE}; }}"
                           f"QListWidget {{ background:{look.SURFACE}; border:none; outline:none; }}"
                           f"QListWidget::item:selected {{ background:{look.FAINT}; }}")
        self.rows.currentItemChanged.connect(lambda *_: self.show_note())
        self.rows.itemActivated.connect(self.run_picked)
        self.rows.installEventFilter(self)
        lines = (self.rows.item(n) for n in range(self.rows.count()))
        first = next((item for item in lines if item.data(KEY_ROLE)), None)
        if first is not None:
            self.rows.setCurrentItem(first)
        self.rows.setFocus()

    def add_line(self, words: str, colour: str = look.TEXT, *, bold: bool = False, key: str | None = None) -> None:
        item = QListWidgetItem(words)
        item.setForeground(look.qcolor(colour))
        if bold:
            item.setFont(look.font(9.5, True))
        if key is None:
            item.setFlags(Qt.ItemFlag.NoItemFlags)  # a heading or a gap: never picked
        else:
            item.setData(KEY_ROLE, key)
            item.setToolTip(self.where.get(key, ""))
        self.rows.addItem(item)

    def picked(self) -> str | None:
        item = self.rows.currentItem()
        return item.data(KEY_ROLE) if item is not None else None

    def show_note(self, loud: bool = False) -> None:
        """Under the list: why the picked key is greyed (amber when Enter asked for it), else what Enter does."""
        key = self.picked()
        if key in self.where:
            words, colour = self.where[key], look.AMBER if loud else look.MUTED
        elif key is None or self.run is None:
            words, colour = "", look.DIM
        else:
            words, colour = (KEYS_SELF if key == "?" else KEYS_NOTE), look.DIM
        self.note.setText(words)
        self.note.setStyleSheet(f"color:{colour}; background:transparent;")

    def run_picked(self, *_) -> None:
        """Enter or a double click: the picked key runs once this list has gone (the event loop's next turn, so
        it acts on its window, not in here); a greyed one says why; ? is this list itself."""
        key = self.picked()
        if key is None or self.run is None:
            return
        if key in self.where:
            self.show_note(loud=True)
            return
        self.close()
        if key != "?":
            QTimer.singleShot(0, partial(self.run, key))

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        """q and ? close the list, as the terminal's (typed, never looked for among the lines)."""
        if watched is self.rows and event.type() == QEvent.Type.KeyPress and event.text() in ("q", "?"):
            self.close()
            return True
        return super().eventFilter(watched, event)

    def plain(self) -> str:
        """The list as plain text, a line each."""
        return "\n".join(self.rows.item(n).text() for n in range(self.rows.count()))


@contextlib.contextmanager
def made_up_world(demo: bool, tell: Callable[[str], None] | None = None) -> Generator[None]:
    """With demo, the made-up sessions and team of `tabmancer --demo`, in a folder of its own that
    goes afterwards: nothing real is read, and what the demo put in place of the world is put back.
    tell: what the stand-ins say would have happened (a tab opening), from any thread."""
    if not demo:
        yield
        return
    from .. import demo as made_up

    environ = {name: os.environ.get(name) for name in DEMO_ENV}
    home = Path(tempfile.mkdtemp(prefix="tabmancer-demo-"))
    kept = []
    try:
        live = made_up.prepare(home)
        told: list[str] = []
        for module, name, value in made_up.stand_ins(home, live, tell or told.append):
            kept.append((module, name, getattr(module, name)))
            setattr(module, name, value)
        yield
    finally:
        for module, name, value in reversed(kept):
            setattr(module, name, value)
        for name, value in environ.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
        shutil.rmtree(home, ignore_errors=True)
