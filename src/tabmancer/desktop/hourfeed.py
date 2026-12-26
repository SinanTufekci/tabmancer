"""What Live shows of the last hour (livehour), read again and again (lasthour.Reader) on a thread of its own.

After each reading of the store it looks at how the open sessions stand, whichever view is shown: a wait for you is
written down nowhere else, and is known later only if it was seen. The transcripts themselves are read while Live is in
sight, no more. It also tells the reader when tabmancer is in front: from that comes "While you were away"."""

from __future__ import annotations

import threading
import time

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QGuiApplication

from .. import errorlog
from ..lasthour import Reader
from ..store import DashSnapshot
from . import livelanes
from .livehour import LiveHour

PARTS = 1.0  # seconds from one part of a long first reading (Today) to the next that is shown: each is drawn anew
BUDGET = 0.4  # seconds a first reading may take before what it has is shown, the rest at the next one


class Relay(QObject):
    """Brings what the thread read back to the window's thread."""

    done = Signal(object)  # the Hour, or None: only looked, or it failed


def read(reader: Reader, snap: DashSnapshot, start: float | None, relay: Relay) -> None:
    """One reading, from start on (None: how they stand now, no more). It holds the relay, never the window."""
    hour = None
    try:
        if start is None:
            reader.look(snap)
        else:
            hour = reader.read(snap, start, BUDGET)
    except Exception as caught:  # noqa: BLE001 - Live stays as it was; tried again at the next reading
        errorlog.log_error("desktop.hourfeed", caught)
    try:
        relay.done.emit(hour)
    except RuntimeError:
        pass  # the window has gone meanwhile


class HourFeed(QObject):
    """view: the Live it reads for, its parent the window."""

    def __init__(self, view: LiveHour, parent: QObject, reader: Reader | None = None) -> None:
        super().__init__(parent)
        self.view = view
        self.reader = reader or Reader(acts=False)
        self.snap: DashSnapshot | None = None
        self.thread_: threading.Thread | None = None
        self.under_way = self.again = self.closed = False
        self.shown_at = 0.0
        self.relay = Relay(self)
        self.relay.done.connect(self.take)
        view.opened.connect(self.go)
        view.spanned.connect(self.go)
        app = QGuiApplication.instance()
        if isinstance(app, QGuiApplication):
            app.applicationStateChanged.connect(self.front)
            self.front(app.applicationState())

    def front(self, state: Qt.ApplicationState) -> None:
        """tabmancer in front (any window of it), or not any more."""
        if not self.closed:
            self.reader.front(state == Qt.ApplicationState.ApplicationActive)

    def refresh(self, snap: DashSnapshot, acts: bool) -> None:
        """The store was read. acts: this window holds the actor lock, so it writes down what it saw."""
        self.snap, self.reader.acts = snap, acts
        self.go()

    def go(self, *_) -> None:
        """Read now, or once more after the reading under way."""
        if self.snap is None or self.closed:
            return
        if self.under_way:
            self.again = True
            return
        self.under_way, self.again = True, False
        self.thread_ = threading.Thread(target=read, args=(self.reader, self.snap, self.start() if self.view.isVisible() else None,
                                                           self.relay), daemon=True, name="tabmancer-hour")
        self.thread_.start()

    def start(self) -> float:
        """From when on: an hour ago at the latest (15 minutes are a part of it), for Today its first minute."""
        spans = livelanes.SPANS
        return livelanes.begins(max(self.view.span, spans[1], key=spans.index), time.time())

    def take(self, hour) -> None:
        self.under_way = False
        if hour is not None and (hour.whole or time.monotonic() - self.shown_at >= PARTS):
            self.view.set_hour(hour)
            self.shown_at = time.monotonic()
        if self.again or (hour is not None and not hour.whole):
            self.go()

    def settle(self, seconds: float) -> None:
        if self.thread_ is not None:
            self.thread_.join(seconds)

    def close(self) -> None:
        """The window goes: what was seen is kept."""
        if not self.closed:
            self.closed = True
            self.settle(1.0)
            self.reader.close()
