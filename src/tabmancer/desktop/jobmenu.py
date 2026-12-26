"""What a member does in its team, as a menu: each kind of work on its own face, wearing what goes with it (facemarks.GEAR),
for where its name says the wrong one or none."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace

from PySide6.QtCore import QPointF
from PySide6.QtGui import QPainter

from .. import facemarks, jobs, teams
from ..facemarks import GEAR, NOTHING, Own
from .actmenu import Dress, Menu
from .crewparts import face

WORDS = {"build": "Builds", "test": "Tests", "review": "Reviews", "design": "Designs", "docs": "Writes", "research": "Researches",
         "speed": "Speeds up", "ops": "Runs and ships", "data": "Works with data", "security": "Keeps it safe"}
BY_NAME, NONE = "As its name says", "Nothing"
SIZE = 8.5


def fill(menu: Menu, team: str, member: teams.Member, cli: str, tint: str, pick: Callable[[str], object]) -> None:
    """pick: told the one chosen, one of jobs.JOBS, facemarks.NOTHING, or "" for what its name and its task say."""
    key, picked, said = f"{team}/{member.name}", facemarks.job_of(team, member.name), jobs.of(member.name, member.focus)
    bare = facemarks.BOOK.owns.get(key) or facemarks.own_of(key)

    def row(words: str, job: str, worn: str, note: str = "") -> None:
        own = replace(bare, top=GEAR[worn]) if worn else bare
        item = menu.act(words, lambda: pick(job), note=note)
        menu.dress[item] = Dress(lambda p, at: wear(p, at, own), on=job == picked)

    def wear(p: QPainter, at: QPointF, own: Own) -> None:
        face(p, at, SIZE, cli, tint, key, own=own)

    row(BY_NAME, "", said, "" if not picked else WORDS.get(said, "nothing").lower())
    menu.line()
    for job, words in WORDS.items():
        row(words, job, job)
    menu.line()
    row(NONE, NOTHING, "")
