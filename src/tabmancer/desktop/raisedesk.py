"""Sessions opened from here, brought back with a little ceremony: Tabmancer goes up to them in Space with its staff
(bitpet.Pet.raise_up) and their faces come together again (spaceraise). It begins only once their tabs were asked for, and
nothing waits for it.

For a few seconds the open sessions are looked at more often than a reading does, on a thread of its own: only Claude
Code's own small files, and only until those opened are there."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Iterable
from functools import partial
from typing import TYPE_CHECKING

from PySide6.QtCore import QObject, QTimer, Signal

from .. import sessions
from ..sessions import Status
from .bitpet import weakly

if TYPE_CHECKING:
    from ..store import DashSnapshot
    from .bitpet import Pet
    from .graphspace import GraphSpace

LOOK_S, LOOKS_S = 0.25, 10.0  # how often, and for how long
AGAIN_MS = 150  # a reading is under way: the next one this soon
WITHOUT = 0.12  # nobody comes with a staff: they begin after so many seconds


class RaiseDesk(QObject):
    came = Signal(object)  # from the thread: these are open now

    def __init__(self, parent: QObject, space: GraphSpace, pet: Pet, in_space: Callable[[], bool], read: Callable[[], bool]) -> None:
        """read: the sessions read again; whether that began (not while a reading is under way)."""
        super().__init__(parent)
        self.space, self.pet, self.in_space, self.read = space, pet, weakly(in_space), weakly(read)
        self.looks: list[tuple[threading.Thread, threading.Event]] = []
        self.again = QTimer(self)
        self.again.setSingleShot(True)
        self.again.setInterval(AGAIN_MS)
        self.again.timeout.connect(self.read_soon)
        self.came.connect(self.have_come)

    def begin(self, opened: Iterable[str], snap: DashSnapshot | None, more: float = 0.0) -> None:
        """Their tabs were asked for just now. more: so many seconds longer than usual till they are up."""
        known = {} if snap is None else snap.sessions
        ids = [sid for sid in opened if sid in known and known[sid].status not in (Status.RUNNING, Status.BACKGROUND)]
        if not ids:
            return
        self.look_for(frozenset(sid for sid in ids if known[sid].cli == "claude"), LOOKS_S + more)
        if not self.pet.may_raise():
            return
        raising = self.space.raising
        here = raising.can(ids) if (in_space := self.in_space()) is not None and in_space() else []
        if not here:
            self.pet.conjure()
            return
        going = raising.busy()
        after = None if going else self.pet.raise_up(raising.by_middle(here))
        if going:
            raising.begin(here, 0.0, more=more)
        else:
            raising.over = self.pet.raised
            raising.begin(here, WITHOUT if after is None else after, None if after is None else partial(self.pet.stands_at, self.space), more)
        self.space.wake(physics=False)

    # --- are they open yet ------------------------------------------------------------------------------------

    def look_for(self, ids: frozenset[str], long: float) -> None:
        if not ids:
            return
        self.looks = [(thread, stop) for thread, stop in self.looks if thread.is_alive()]
        stop = threading.Event()
        thread = threading.Thread(target=self.look, args=(ids, stop, long), daemon=True, name="tabmancer-opened")
        self.looks.append((thread, stop))
        thread.start()

    def look(self, ids: frozenset[str], stop: threading.Event, long: float) -> None:
        """On a thread of its own."""
        till, left = time.monotonic() + long, set(ids)
        while left and time.monotonic() < till and not stop.wait(LOOK_S):
            there = {str(info["sessionId"]) for info in sessions._registry_sessions()} & left
            if there:
                left -= there
                try:
                    self.came.emit(there)
                except RuntimeError:
                    return  # the window has gone meanwhile

    def have_come(self, ids: set[str]) -> None:
        self.space.raising.came(ids)
        self.read_soon()

    def read_soon(self) -> None:
        read = self.read()
        if read is not None and not read():
            self.again.start()

    def settle(self, seconds: float) -> None:
        """No more looking; wait for the threads (on closing)."""
        self.again.stop()
        for _, stop in self.looks:
            stop.set()
        for thread, _ in self.looks:
            thread.join(seconds)


__all__ = ["RaiseDesk"]
