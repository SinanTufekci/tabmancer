"""B in the window: the background sessions (`claude --bg`) as the terminal dashboard's B screen lists them, in the small
windows' frame (BackgroundDialog), read off the window's thread (Jobs: `claude agents --json` takes half a second or
more) when B is pressed and every few seconds while the list is shown. X, D and C ask first, then run on a thread too;
Enter attaches (the window opens the tab). What the commands do and came to is backgroundwords.py's: one copy with the
terminal's.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QKeyEvent, QShowEvent
from PySide6.QtWidgets import QWidget

from .. import backgroundwords, bgjobs, errorlog
from ..bgjobs import Job
from . import look
from .faces import STATES
from .house import Act, Card, Cell, Col, Face, House, Line, Rows, Twice, hue_of

OPEN, REFRESH = "open", "refresh"  # why the list was read: B pressed, or the list shown read again
SAYS = {"needs": ("needs you", "needs"), "working": ("working", "working"), "idle": ("idle", "idle"),
        "stopped": ("stopped", "idle")}  # a kind (bgjobs.kind) in words, and its face


def together(names: list[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


class Jobs(QObject):
    """The background sessions read, and the commands run, on threads of their own; back on the window's
    thread by a Signal. read: why (OPEN or REFRESH) and the jobs, or None when the CLI did not answer;
    ran: what the commands came to (backgroundwords.Ran)."""

    read = Signal(str, object)
    ran = Signal(object)

    def __init__(self, parent: QObject) -> None:
        super().__init__(parent)
        self.workers: list[threading.Thread] = []

    def fetch(self, why: str) -> None:
        self.start(self.fetch_now, why, failed=lambda error, path: self.send("read", why, None))  # as no answer

    def fetch_now(self, why: str) -> None:
        self.send("read", why, bgjobs.jobs())  # looked up when called: the demo and the tests stand in for it

    def run(self, commands: list[tuple[str, Job]]) -> None:
        self.start(self.run_now, commands, failed=lambda error, path: self.send(
            "ran", backgroundwords.Ran(commands, 0, [errorlog.failed_words("run", error, path)], None)))

    def run_now(self, commands: list[tuple[str, Job]]) -> None:
        self.send("ran", backgroundwords.run(commands))

    def start(self, work: Callable[..., None], *args: object,
              failed: Callable[[BaseException, Path], object] | None = None) -> None:
        """work(*args) on a thread of its own; what it raises is logged and failed answers in its place."""
        self.workers = [thread for thread in self.workers if thread.is_alive()]
        thread = threading.Thread(target=errorlog.guarded, args=(f"desktop.backgrounds.{work.__name__}", work, *args),
                                  kwargs={"failed": failed}, daemon=True, name="tabmancer-background")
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


class BackgroundDialog(House):
    """The list: Enter (or a double click) attaches to the picked one (attach, once, and it closes); X stops it (an idle
    one at once), D removes it, C clears away the idle and stopped ones, each asked first and done when pressed again;
    another row, or a few seconds, take the question back. Esc closes it.
    changed: commands ran, so the window reads its sessions again. Window-modal, never waited on."""

    attach = Signal(object)  # the job to attach to (bgjobs.Job)
    changed = Signal()

    def __init__(self, parent: QWidget, found: list[Job], jobs: Jobs, accent: str) -> None:
        super().__init__(parent, backgroundwords.TITLE, "they run without a tab", bit="work", wide=860, accent=accent)
        self.found: list[Job] = []
        self.jobs = jobs
        self.busy = False  # commands running: no key acts, the list is not read again
        self.reading = False
        self.answered = False
        held = self.add(Card("Sessions", " "))
        self.count = held.about
        self.halt, self.gone, self.tidy = (Act("Stop", "X", accent=accent), Act("Remove", "D", "danger", accent),
                                           Act("Clean up", "C", "danger", accent))
        for made in (self.halt, self.gone, self.tidy):
            held.top.addWidget(made)
        self.rows = held.rows(Rows((Col("project", 130), Col("name"), Col("state", 100), Col("started", 90),
                                    Col("id", 76)), accent), 32)
        self.act("Close", "Esc", do=self.reject)
        self.go = self.act("Attach", "Enter", "start", do=self.attach_now)
        self.asks = [
            Twice(self, self.halt, lambda: self.really("stop"), self.stop_words, lambda: self.run("stop", self.current()),
                  self.rest, lambda: (job := self.current()) is not None and bgjobs.kind(job) == "idle"),
            Twice(self, self.gone, lambda: self.really("remove"), self.remove_words, lambda: self.run("remove", self.current()),
                  self.rest),
            Twice(self, self.tidy, self.really_tidy, self.tidy_words,
                  lambda: self.run("remove", *self.loose()), self.rest)]
        self.rows.picked.connect(self.another)
        self.rows.chosen.connect(lambda _id: self.attach_now())
        self.ticker = QTimer(self)
        self.ticker.timeout.connect(self.refresh)
        self.ticker.start(int(backgroundwords.REFRESH_SECONDS * 1000))
        jobs.read.connect(self.read)
        jobs.ran.connect(self.finished_running)
        self.finished.connect(self.deleteLater)
        self.show_jobs(found)

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self.rows.setFocus()  # ↑↓, Enter and the keys go to the list at once

    # --- the list -----------------------------------------------------------------------------------

    def show_jobs(self, found: list[Job]) -> None:
        """The jobs as rows, the picked one kept picked where it still is."""
        many = len(found) != len(self.found)
        self.found = found
        self.rows.fill([self.line(job) for job in found])
        waits = sum(bgjobs.kind(job) == "needs" for job in found)
        self.count.setText(" · ".join([str(len(found)), *([f"{waits} need{'s' * (waits == 1)} you"] if waits else []),
                                       *([f"{len(self.loose())} idle or stopped"] if self.loose() else [])]))
        self.rest()
        if many and self.isVisible():
            self.fit()

    def line(self, job: Job) -> Line:
        said, state = SAYS[bgjobs.kind(job)]
        return Line(job.id, (Cell(job.project, bold=True), job.name or job.session_id[:8],
                             Cell(said, STATES.get(state, look.QUIET), bold=state == "needs"),
                             Cell(bgjobs.ago(job.started), look.QUIET), Cell(job.id, look.QUIET, mono=True)),
                    face=Face("claude", hue_of(job.project), state, key=job.session_id))

    def current(self) -> Job | None:
        line = self.rows.line()
        return next((job for job in self.found if line is not None and job.id == line.key), None)

    def loose(self) -> list[Job]:
        """The idle and the stopped ones: nothing of theirs is at work or waits for an answer."""
        return [job for job in self.found if job.tidy]

    def rest(self) -> None:
        """The buttons as they are with none of them asking, and what Enter would do now."""
        job, loose = self.current(), self.loose()
        self.halt.setText("Stop")
        self.gone.setText("Remove")
        self.tidy.setText(f"Clean up {len(loose)}" if loose else "Clean up")
        self.halt.setEnabled(not self.busy and job is not None and job.running)
        self.tidy.setEnabled(not self.busy and bool(loose))
        for made in (self.gone, self.go):
            made.setEnabled(not self.busy and job is not None)
        self.tell(f"Opens a tab in {job.project}, attached to it." if job is not None else backgroundwords.EMPTY,
                  look.GREEN if job is not None else look.QUIET, "↑↓ pick" if job is not None else "")

    def another(self, _id: str) -> None:
        """Another row picked: a question waiting for its second press is forgotten."""
        self.disarm()
        if not self.busy:
            self.rest()

    def disarm(self) -> None:
        for asking in self.asks:
            if asking.armed:
                asking.disarm()

    def refresh(self) -> None:
        """Every few seconds: the list read again, never under a question or commands running."""
        if self.busy or self.reading or any(asking.armed for asking in self.asks):
            return
        self.reading = True
        self.jobs.fetch(REFRESH)

    def read(self, why: str, found: list[Job] | None) -> None:
        if why != REFRESH:
            return
        self.reading = False
        if found is not None and found != self.found and not self.busy and not any(asking.armed for asking in self.asks):
            self.show_jobs(found)

    # --- the keys ------------------------------------------------------------------------------------

    def really(self, verb: str) -> str:
        """The question a first press asks; the one another key asked is taken back."""
        self.disarm()
        self.rest()
        job = self.current()
        return f"Really {verb} {job.project[:18]}?" if job is not None else ""

    def really_tidy(self) -> str:
        self.disarm()
        self.rest()
        return f"Really remove {len(self.loose())}?" if self.loose() else ""

    def stop_words(self) -> str:
        job = self.current()
        how = "waits for you" if job is not None and bgjobs.kind(job) == "needs" else "is at work"
        return f"{job.project} {how}. Its conversation is kept." if job is not None else ""

    def remove_words(self) -> str:
        job = self.current()
        first = "It is stopped first. " if job is not None and job.running else ""
        return f"{first}Its conversation stays: open it from the list again."

    def tidy_words(self) -> str:
        return f"{together([job.project for job in self.loose()])}: idle or stopped. Their conversations stay."

    def run(self, action: str, *jobs: Job | None) -> None:
        self.disarm()
        self.busy = True
        self.rest()
        self.tell(backgroundwords.WORKING, look.QUIET, "")
        self.jobs.run([(action, job) for job in jobs if job is not None])

    def finished_running(self, ran: backgroundwords.Ran) -> None:
        self.busy = False
        if ran.found is not None:
            self.show_jobs(ran.found)
        else:
            self.rest()
        self.tell(ran.words, look.RED if ran.failures else look.GREEN)
        self.changed.emit()

    def attach_now(self) -> None:
        job = self.current()
        if job is None or self.answered or self.busy:
            return
        self.answered = True
        self.accept()
        self.attach.emit(job)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        made = {Qt.Key.Key_X: self.halt, Qt.Key.Key_D: self.gone, Qt.Key.Key_Delete: self.gone,
                Qt.Key.Key_C: self.tidy, Qt.Key.Key_Return: self.go, Qt.Key.Key_Enter: self.go}.get(event.key())
        if event.key() == Qt.Key.Key_Escape and any(asking.armed for asking in self.asks):
            self.disarm()
            self.rest()
        elif made is None or event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            super().keyPressEvent(event)
        elif not event.isAutoRepeat():  # a key held down is one press
            made.click()
