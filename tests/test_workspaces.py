import json
import time
from dataclasses import asdict
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

from tabmancer import config as C
from tabmancer import workspaces as W
from tabmancer.config import config_dir
from tabmancer.launch import Mode
from tabmancer.sessions import Exit, Session, Status


@pytest.fixture(autouse=True)
def config(tmp_path, monkeypatch):
    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path / "config"))


@pytest.fixture
def folders(tmp_path):
    made = {}
    for name in ("pcb", "web", "empty"):
        made[name] = tmp_path / name
        made[name].mkdir()
    return made


def session(sid, cwd, minutes_ago, status=Status.DONE):
    s = Session(session_id=sid, path=Path(sid), cwd=str(cwd), title=f"title {sid}",
                last_active=datetime.now() - timedelta(minutes=minutes_ago))
    s.status = status
    s.exit = Exit.RUNNING if status is Status.RUNNING else Exit.CLEAN
    return s


def test_round_trip_and_case_insensitive_find(folders):
    ws = W.Workspace("PCB work", [W.Entry(str(folders["pcb"])), W.Entry(str(folders["web"]), W.NEW)])
    W.save({ws.name: ws})
    loaded = W.load()
    assert loaded["PCB work"] == ws
    assert W.find(loaded, "pcb WORK") == ws
    assert W.find(loaded, "missing") is None


def test_keep_and_drop_change_one_workspace_and_keep_the_others(folders):
    pcb = W.Workspace("PCB work", [W.Entry(str(folders["pcb"]))])
    web = W.Workspace("web", [W.Entry(str(folders["web"]), W.NEW)])
    assert W.keep(pcb) and W.keep(web)
    assert W.load() == {"PCB work": pcb, "web": web}
    moved = W.Workspace("PCB work", [W.Entry(str(folders["empty"]))])
    assert W.keep(moved) and W.load() == {"PCB work": moved, "web": web}  # one by its name, replaced
    assert W.drop("web") and W.drop("never saved") and W.load() == {"PCB work": moved}
    assert W.save({web.name: web}) and W.load() == {"web": web}  # these, and no others


@pytest.mark.parametrize("held", ['{"workspaces": [{"name": "PCB work", "entries": [{"cwd": "C:/', "[]"])
def test_a_workspaces_json_that_cannot_be_read_is_left_as_it_is_never_written_over(held, folders):
    """Cut short, or holding no dict: load reads it as none, so written, every workspace in it would be lost."""
    path = config_dir() / W.FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(held, encoding="utf-8")
    web = W.Workspace("web", [W.Entry(str(folders["web"]))])
    assert W.keep(web) is False and W.drop("PCB work") is False and W.save({web.name: web}) is False
    assert path.read_text(encoding="utf-8") == held and W.load() == {}
    path.unlink()  # none yet: made at the first save
    assert W.save({web.name: web}) and W.load() == {"web": web}


def test_a_change_while_another_tabmancer_changes_workspaces_json_is_refused_and_one_meanwhile_kept(
        folders, monkeypatch):
    """One process at a time reads it, changes it and writes it back (config.locked): held by another, a save
    waits tries (UI_TRIES on a UI thread: ~75 ms) and is refused; got, what another wrote meanwhile is kept."""
    path = config_dir() / W.FILE
    pcb = W.Workspace("PCB work", [W.Entry(str(folders["pcb"]))])
    web = W.Workspace("web", [W.Entry(str(folders["web"]))])
    assert W.keep(pcb)
    before = path.read_text(encoding="utf-8")
    waits: list[float] = []
    monkeypatch.setattr(C, "time", SimpleNamespace(time=time.time, sleep=waits.append))  # config's clock only
    with C.locked(W.FILE):
        assert W.keep(web, C.UI_TRIES) is False and W.drop("PCB work", C.UI_TRIES) is False
    assert waits == [C.BUSY_WAIT] * (C.UI_TRIES - 1) * 2 and path.read_text(encoding="utf-8") == before
    waits.clear()
    read_text = Path.read_text

    def held_open(self, *args, **kwargs):  # the file itself held by another process (replaced just now)
        if self.name == W.FILE:
            raise PermissionError("in use")
        return read_text(self, *args, **kwargs)

    with monkeypatch.context() as held:
        held.setattr(Path, "read_text", held_open)
        assert W.keep(web, C.UI_TRIES) is False
        assert waits == [C.BUSY_WAIT] * (C.UI_TRIES - 1)
        assert W.load(C.UI_TRIES) == {} and len(waits) == (C.UI_TRIES - 1) * 2  # read as none, as before
    assert path.read_text(encoding="utf-8") == before and W.load() == {"PCB work": pcb}
    other = W.Workspace("other", [W.Entry(str(folders["empty"]), W.NEW)])
    locked = W.locked

    def another_first(name, tries=None):  # another process's save, written just before the lock is got
        path.write_text(json.dumps({"workspaces": [asdict(other)]}), encoding="utf-8")
        return locked(name, tries)

    monkeypatch.setattr(W, "locked", another_first)
    assert W.keep(web) and W.load() == {"other": other, "web": web}


def test_when_it_was_last_opened_is_noted_and_a_deleted_one_stays_deleted(folders):
    one = W.Workspace("One", [W.Entry("C:/work/one")])
    assert W.keep(one) and W.load()["One"].opened == ""
    before = datetime.now().replace(microsecond=0)
    assert W.opened_now("One") and before <= datetime.fromisoformat(W.load()["One"].opened) <= datetime.now()
    assert W.load()["One"].entries == one.entries
    assert W.opened_now("Gone") and set(W.load()) == {"One"}
    path = config_dir() / W.FILE  # as an older version wrote it
    path.write_text(json.dumps({"workspaces": [{"name": "Old", "entries": [{"cwd": "C:/work/a"}]}]}), encoding="utf-8")
    assert W.load()["Old"].opened == ""


def test_clean_name_strips_characters_that_break_shortcuts():
    assert W.clean_name(' a/b:c;d"e ') == "a-b-c-d-e"


def test_from_sessions_keeps_folders_and_new_rows(folders):
    a, b = session("a", folders["pcb"], 1), session("b", folders["web"], 2)
    ws = W.from_sessions("x", [a, b], {"b": Mode.NEW})
    assert [(e.cwd, e.mode) for e in ws.entries] == [(str(folders["pcb"]), W.CONTINUE),
                                                     (str(folders["web"]), W.NEW)]


def test_resolve_continues_latest_sessions_per_folder(folders):
    sessions = [  # newest first
        session("pcb-open", folders["pcb"], 1, Status.RUNNING),
        session("pcb-2", folders["pcb"], 5),
        session("pcb-1", folders["pcb"], 50),
        session("web-1", folders["web"], 10),
    ]
    ws = W.Workspace("w", [W.Entry(str(folders["pcb"])), W.Entry(str(folders["pcb"])),
                           W.Entry(str(folders["web"])), W.Entry(str(folders["web"]), W.NEW)])
    launches, notes = W.resolve(ws, sessions)
    # pcb wants two: one is already open, so only the next newest is resumed.
    assert [(launch.mode, launch.session_id) for launch in launches] == [
        (Mode.RESUME, "pcb-2"), (Mode.RESUME, "web-1"), (Mode.NEW, "")]
    assert notes == []


def test_resolve_skips_open_folders_and_missing_ones(folders, tmp_path):
    sessions = [session("web-open", folders["web"], 1, Status.RUNNING)]
    ws = W.Workspace("w", [W.Entry(str(folders["web"])), W.Entry(str(tmp_path / "gone"))])
    launches, notes = W.resolve(ws, sessions)
    assert launches == []
    assert notes == ["web: already open", f"gone: folder not found ({tmp_path / 'gone'})"]


def test_resolve_falls_back_to_continue_or_new(folders):
    # Nothing recent known for the folder: let claude --continue find an older session.
    launches, _ = W.resolve(W.Workspace("w", [W.Entry(str(folders["empty"]))]), [])
    assert [launch.mode for launch in launches] == [Mode.CONTINUE]
    # A session there is open: --continue could pick it, so start fresh instead.
    open_one = session("e", folders["empty"], 1, Status.RUNNING)
    ws = W.Workspace("w", [W.Entry(str(folders["empty"])), W.Entry(str(folders["empty"]))])
    launches, _ = W.resolve(ws, [open_one])
    assert [launch.mode for launch in launches] == [Mode.NEW]


def test_keep_rejects_empty_cleaned_name_and_resolve_preserves_account_lead_last_and_cap(folders, monkeypatch):
    from dataclasses import replace

    from tabmancer import clis, picks, teams

    assert W.keep(W.Workspace("...", [W.Entry(str(folders["pcb"]))])) is False
    assert W.load() == {}

    # Team lead resumed via workspace goes after worker and preserves CLAUDE_CONFIG_DIR & cap scaling.
    created = (datetime.now() - timedelta(hours=1)).astimezone().isoformat(timespec="seconds")
    team = replace(teams.new_team(
        "pcb", str(folders["pcb"]), "Build board",
        teams.parse_members("lead: steer; api: firmware", lead_ok=True),
    ), created=created)
    teams.save({"pcb": team})
    lead = session("lead-1", folders["pcb"], 2)
    lead.title = "pcb-lead"
    lead.account_dir = str(folders["pcb"] / "claude-work")
    api = session("api-1", folders["pcb"], 4)
    api.title = "pcb-api"
    ws = W.Workspace("pcb-team", [W.Entry(str(folders["pcb"])), W.Entry(str(folders["pcb"]))])
    launches, _ = W.resolve(ws, [lead, api])
    assert [launch.session_id for launch in launches] == ["api-1", "lead-1"]
    assert ("CLAUDE_CONFIG_DIR", lead.account_dir) in launches[1].env

    # Context past cap does not force default cap on resume; fallback new uses main_cli.
    big = session("big-1", folders["web"], 3)
    big.context = 295_000
    launches, _ = W.resolve(W.Workspace("big", [W.Entry(str(folders["web"]))]), [big])
    assert launches[0].cap == ""
    monkeypatch.setattr(clis, "enabled", lambda: ["codex"])
    monkeypatch.setattr(clis, "main_cli", lambda: "claude")
    fallback, _ = W.resolve(W.Workspace("cx", [W.Entry(str(folders["empty"]), W.NEW)]), [])
    assert fallback[0].cli == "codex" and fallback[0].mode is Mode.NEW and picks.default_cap()
