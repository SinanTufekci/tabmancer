"""What a member does, picked in its right-click menu, and worn at once."""

from __future__ import annotations

import importlib
import os

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):  # the CI job with the extra: Qt missing fails it, never skips
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # no window on the screen, on any runner

from PySide6.QtCore import QPoint
from test_desktop_main import qapp, read, window, world  # noqa: F401 (fixtures)

from tabmancer import facemarks, jobs, teamtints
from tabmancer import viewmodel as VM
from tabmancer.desktop import jobmenu


@pytest.fixture
def shown(qapp, window, monkeypatch):  # noqa: F811
    monkeypatch.setattr(facemarks, "BOOK", facemarks.Book())
    monkeypatch.setattr(teamtints, "CHOSEN", teamtints.Tints())
    made = window(1500, view="table", workspace="canvas")
    read(qapp, made)
    return made


def work(shown, team: str, session: str):
    shown.member_menu(team, session, QPoint(60, 60))
    return next((item.menu() for item in shown.popup.actions() if item.text() == "Its work"), None)


def ticked(menu) -> list[str]:
    return [item.text().partition("\t")[0] for item, dress in menu.dress.items() if dress.on]


def test_every_kind_of_work_has_its_words():
    assert tuple(jobmenu.WORDS) == jobs.JOBS and set(jobs.JOBS) == set(facemarks.GEAR)


def test_a_members_work_is_picked_and_worn_and_there_at_the_next_start(shown):
    (state, *_) = shown.snap.team_states.values()
    team, member = state.team, next(m for m in state.team.members if not m.lead and state.sessions[m.name] is not None)
    session = state.sessions[member.name].session_id
    menu = work(shown, team.name, session)
    assert ticked(menu) == [jobmenu.BY_NAME]
    assert [item.text() for item in menu.dress] == [jobmenu.BY_NAME, *jobmenu.WORDS.values(), jobmenu.NONE]

    def pick(words: str) -> str:
        menu = work(shown, team.name, session)
        next(item for item in menu.dress if item.text().partition("\t")[0] == words).trigger()
        assert ticked(work(shown, team.name, session)) == [words]
        return facemarks.of(f"{team.name}/{member.name}").top

    assert pick("Keeps it safe") == facemarks.GEAR["security"]
    facemarks.load()
    assert facemarks.job_of(team.name, member.name) == "security"
    assert pick("Nothing") not in facemarks.GEAR.values()
    assert pick(jobmenu.BY_NAME) == facemarks.GEAR[jobs.of(member.name, member.focus)]
    assert facemarks.job_of(team.name, member.name) == ""


def test_neither_a_lead_nor_a_lone_session_nor_a_team_has_the_row(shown):
    (state, *_) = shown.snap.team_states.values()
    lead = next(m for m in state.team.members if m.lead)
    assert work(shown, state.team.name, state.sessions[lead.name].session_id) is None
    lone = next(n.session for n in shown.teams.space.space.alive() if not n.team and n.session)
    assert work(shown, "", lone) is None
    shown.team_menu(state.team.name, QPoint(60, 60))
    assert shown.picked_now() == VM.TEAM_CARD + state.team.name
    assert "Its work" not in [item.text() for item in shown.popup.actions()]
