"""What the desktop windows share: one window a name (a door the same command knocks at instead of
opening a second), the layout kept in desktop.json, the demo's made-up world, and Python's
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
import time
from collections.abc import Callable, Generator
from datetime import date, timedelta
from functools import partial
from pathlib import Path
from typing import Any

from PySide6.QtCore import QByteArray, QObject, Qt, QTimer
from PySide6.QtGui import QKeySequence
from PySide6.QtNetwork import QAbstractSocket, QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QDockWidget, QMainWindow

from ..config import config_dir, kept_json, merge_json, read_json
from ..demo import ENVIRON as DEMO_ENV  # what demo.prepare points elsewhere, put back after (made_up_world)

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
# Seconds from what was loaded set aside (Collector.loaded) to what was read since (the days kept back and the rest) being
# set aside too, and from then to all of it being looked through again, once an hour: each in a quiet moment (Collector.quiet).
LOOK_SOON, LOOK_AGAIN = 60.0, 3600.0
# Seconds it waits for a moment in which nothing moves; past the first any in which nobody is at the window will do, past the
# second any at all.
LATE, TOO_LATE = 1800.0, 7200.0
BUSY, ALONE, QUIET = 0, 1, 2  # somebody is at the window; nobody is, but something in it moves; nobody would see it stop


class Collector(QObject):
    """Python's cycle collector, on the GUI thread only while a window is up. Left automatic, it runs on whichever
    thread allocates past its threshold (the store's reader, most often), and a cycle holding a Qt object (a
    window or a dialog gone) is then freed there, off the thread Qt objects belong to: an access violation
    (Windows CI, 2026-11-26). So from the first window to the last automatic collection is off, and a timer
    here collects the youngest generation once it is past its threshold (pyqtgraph's GarbageCollector), the
    older ones as often as gc would (MIDDLE_EVERY, FULL_EVERY); the last window gone (closed, or deleted
    unclosed), all is collected here and it is as it was.

    What the first reading loaded is set aside (gc.freeze, as app.settle_memory): a million objects of sessions and token
    counts, which the first middle collection and every full one walked, 150 to 380 ms without a frame. A cycle among them
    let go of later is found when they are looked through again, in a moment nobody sees it (quiet)."""

    def __init__(self, app: QObject) -> None:
        super().__init__(app)
        self.held: set[int] = set()  # the windows up, by the number each was given
        self.made = 0
        self.was_on = True
        self.young = 0  # the youngest generation's collections here
        self.look_at: float | None = None  # when what is set aside may be looked through again; None: nothing is
        self.whole = False  # all of it then, not only what came since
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
            if self.look_at is not None:
                self.look_at, self.whole = None, False
                gc.unfreeze()
            gc.collect()
            if self.was_on:
                gc.enable()

    def loaded(self) -> None:
        """All is read: what is there now stays, and is set aside. Once, while a window is up."""
        if self.held and self.look_at is None:
            self._set_aside(LOOK_SOON)

    def quiet(self, moment: int = QUIET) -> None:
        """Whether this is a moment for it (BUSY, ALONE or QUIET), told now and then: what is set aside is looked through
        if that is due, a third of a second and more without a frame. The longer it waits, the less it asks for."""
        if self.look_at is None or (late := time.monotonic() - self.look_at) < 0:
            return
        if moment >= (QUIET if late < LATE else ALONE if late < TOO_LATE else BUSY):
            self._set_aside(LOOK_AGAIN)

    def _set_aside(self, again: float) -> None:
        if self.whole:
            gc.unfreeze()
        gc.collect()  # first, so that no garbage is kept
        gc.freeze()
        self.whole = again == LOOK_AGAIN  # the time after the first: only what was read since
        self.look_at = time.monotonic() + again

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
        for entry in live:
            if entry.get("kind") == "background":
                entry["id"] = entry["sessionId"]  # its job, to attach to: without one Enter found it open already
        told: list[str] = []
        for module, name, value in made_up.made_up(home, live, tell or told.append, window=True):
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
