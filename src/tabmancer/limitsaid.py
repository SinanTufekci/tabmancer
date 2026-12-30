"""What was said of each plan limit, so that one limit is told once and not once per session or reading.

A limit is an account's (its key; "" while it is not known) and the time it lifts, give or take SAME: each session reads
that time from its own reply, and a reading of the plan is rounded. A plan reading names its limit too (label). It is kept
in limits-said.json, so a dashboard opened again does not begin anew. No clock of its own and no UI: the engine asks."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from .config import change_json, read_json

FILE = "limits-said.json"
SAME = timedelta(minutes=15)  # two times this near are one limit's: the next one of its kind lifts hours later
KEPT = timedelta(days=30)  # how long after it lifted it is remembered: a session stopped at it may stay in the list
CLIS = {"codex": "codex", "agy": "agy", "antigravity": "agy"}  # a reading of another CLI's plan, by its label's first word
NEAR = (85, 95)  # percent: a limit filling up is told at each of these once

FULL = "full"        # Bit said that it is full
SEEN = "seen"        # Bit went to look, or a desktop note told of it
LIFTED = "lifted"    # Bit said that it lifted


@dataclass
class Limit:
    """One limit and what was said of it (FULL, SEEN, LIFTED, or the percents of NEAR as words)."""

    account: str
    lifts: datetime | None
    label: str = ""  # a plan reading's ("session", "week"); "" for the one sessions stopped at
    said: set[str] = field(default_factory=set)

    def same(self, account: str, lifts: datetime | None, label: str = "") -> bool:
        if self.label != label or (self.account and account and self.account != account):
            return False
        return self.lifts is None or lifts is None or abs(self.lifts - lifts) <= SAME


@dataclass
class LimitsSaid:
    limits: list[Limit] = field(default_factory=list)
    read: bool = False  # the saved ones are in
    changed: bool = False  # something here is not saved yet

    def load(self) -> None:
        """What was said before this dashboard opened, once."""
        if not self.read:
            self.read = True
            self.take(read_json(FILE))

    def take(self, saved: object) -> None:
        """Those of the file added to these."""
        kept = saved.get("limits") if isinstance(saved, dict) else None
        for entry in kept if isinstance(kept, list) else ():
            try:
                lifts = datetime.fromisoformat(entry["lifts"])
                one = Limit(str(entry["account"]), lifts, str(entry["label"]), {str(word) for word in entry["said"]})
                self.find(one.account, one.lifts, one.label, make=True).said |= one.said
            except (KeyError, TypeError, ValueError):
                continue

    def find(self, account: str, lifts: datetime | None, label: str = "", make: bool = False) -> Limit | None:
        """This limit as kept, the nearest in time; made when there is none."""
        found = [one for one in self.limits if one.same(account, lifts, label)]
        if found:
            one = min(found, key=lambda one: abs(one.lifts - lifts) if one.lifts and lifts else SAME)
            if make:
                one.account, one.lifts = one.account or account, one.lifts or lifts
            return one
        if not make:
            return None
        self.limits.append(Limit(account, lifts, label))
        return self.limits[-1]

    def said(self, account: str, lifts: datetime | None, *words: str, label: str = "") -> bool:
        """Whether any of these was said of it."""
        one = self.find(account, lifts, label)
        return one is not None and not one.said.isdisjoint(words)

    def note(self, account: str, lifts: datetime | None, *words: str, label: str = "") -> None:
        one = self.find(account, lifts, label, make=True)
        if not one.said.issuperset(words):
            one.said.update(words)
            self.changed = True

    def near(self, readings: Iterable, account: str, now: datetime) -> list:
        """The limits of a plan reading (usage.Limit) to warn of now: past the next of NEAR, not full (the sessions it
        stops tell that), not over, nor told full already. They count as told from here."""
        out = []
        for one in readings:
            passed = {str(step) for step in NEAR if one.percent >= step}
            whose = CLIS.get(one.label.split()[0].lower(), account)
            if not passed:
                gone = self.find(whose, one.resets, one.label)
                if gone is not None and gone.lifts is None:  # it never said when it lifts: it did
                    self.limits.remove(gone)
                continue
            if one.percent >= 100 or (one.resets is not None and one.resets <= now):
                continue
            told = one.resets is not None and self.said(whose, one.resets, FULL)
            before = self.find(whose, one.resets, one.label)
            if not told and (before is None or not before.said >= passed):
                out.append(one)
            self.note(whose, one.resets, *passed, label=one.label)
        return out

    def save(self, now: datetime) -> None:
        """Kept for the next dashboard, with what another one saved meanwhile. Not saved now: with the next change."""
        if not self.changed:
            return

        def change(saved: dict) -> None:
            self.take(saved)
            self.limits = [one for one in self.limits if one.lifts is None or one.lifts > now - KEPT]
            saved["limits"] = [{"account": one.account, "label": one.label, "said": sorted(one.said),
                                "lifts": one.lifts.isoformat()} for one in self.limits if one.lifts is not None]
        self.changed = not change_json(FILE, change)
