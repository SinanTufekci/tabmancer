"""What tabmancer keeps in files that are read, changed and saved whole is never saved over while such a file is there
but cannot be read (held by a backup or a scanner, say): all else in it would be gone."""

from __future__ import annotations

import json
from datetime import date
from types import SimpleNamespace

import pytest

from tabmancer import (
    claudeupdate,
    cli,
    config,
    facemarks,
    picks,
    teambus,
    teamtints,
    updates,
    wrapped,
    wraptell,
)


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path / "config"))
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude"))
    monkeypatch.setattr(facemarks, "BOOK", facemarks.Book())
    monkeypatch.setattr(facemarks, "_unread", False)
    monkeypatch.setattr(picks, "_cache", None)
    (tmp_path / "config").mkdir()


def meets(*members):
    team = SimpleNamespace(name="shop", created="2026-01-01", members=[SimpleNamespace(name=who, focus="", lead=False) for who in members])
    facemarks.meet([SimpleNamespace(team=team, sessions={})])


def faces():
    facemarks.load()
    meets("api", "ui")


KEEPERS = {
    "picks": (picks.FILE, {"picks": {"one": {"model": "opus"}}}, lambda: picks.remember("two", picks.Pick("sonnet"))),
    "opened": (wrapped.OPENED, [{"at": 9e9, "session": "one", "how": "resume"}], lambda: wrapped.note_opened([("two", "auto")])),
    "friday": ("config.json", {"theme": "dusk"}, lambda: wrapped.set_enabled(False)),
    "told": ("config.json", {"theme": "dusk"}, wrapped.told),
    "updates": ("config.json", {"theme": "dusk"}, lambda: updates.set_enabled(False)),
    "claude": ("config.json", {"theme": "dusk"}, lambda: claudeupdate.set_enabled(True)),
    "notes": ("config.json", {"theme": "dusk"}, lambda: cli.manage_notifications("off")),
    "words": ("config.json", {"theme": "dusk"}, lambda: cli.manage_continue_prompt("Go on", False)),
    "faces": (facemarks.FILE, {"teams": {"shop": {"made": "2026-01-01", "joined": ["ui", "api", "docs"]}}}, faces),
    "tints": (teamtints.FILE, {"teams": {"shop": {"tint": teamtints.COLOURS["Mint"], "made": "2026-01-01"}}},
              lambda: teamtints.Tints().choose("docs", "2026-01-01", teamtints.COLOURS["Lemon"])),
    "album": (wraptell.ALBUM, {"format": wraptell.FORMAT, "weeks": [{"title": "The Builder"}]},
              lambda: wraptell.told(date(2026, 3, 1), today=date(2026, 3, 2))),
}


@pytest.mark.parametrize("who", KEEPERS)
def test_what_cannot_be_read_is_not_saved_over(who, monkeypatch):
    name, kept, change = KEEPERS[who]
    config.write_json(name, kept)
    path = config.config_dir() / name
    before = path.read_bytes()
    with monkeypatch.context() as held:
        held.setattr(config, "read_json", lambda *_a, **_k: None)  # as a held file reads
        change()
    assert path.read_bytes() == before


def test_a_file_is_empty_not_there_or_not_to_be_touched(tmp_path):
    path = config.config_dir() / "things.json"
    assert config.kept_json("things.json") == {} and config.kept_json("things.json", kind=list) == []
    for text in ("[1]", "{"):
        path.write_text(text, encoding="utf-8")
        assert config.kept_json("things.json") is None and path.read_text(encoding="utf-8") == text
    assert config.kept_json("things.json", aside=True) == {} and not path.exists()  # no JSON at all: waiting mends nothing
    assert path.with_name("things-broken.json").read_text(encoding="utf-8") == "{"


def test_faces_read_later_are_the_ones_that_were_kept(monkeypatch):
    config.write_json(facemarks.FILE, KEEPERS["faces"][1])
    with monkeypatch.context() as held:
        held.setattr(config, "read_json", lambda *_a, **_k: None)
        faces()
    meets("api", "ui", "tests")
    assert facemarks.BOOK.teams["shop"][1] == ["ui", "api", "docs", "tests"]
    assert config.read_json(facemarks.FILE)["teams"]["shop"]["joined"] == ["ui", "api", "docs", "tests"]


def test_a_pick_is_known_while_the_file_is_held(monkeypatch):
    picks.remember("one", picks.Pick("opus"))
    monkeypatch.setattr(picks, "_stamp", lambda: (str(config.config_dir() / picks.FILE), 0, 0))  # changed since
    with monkeypatch.context() as held:
        held.setattr(config, "read_json", lambda *_a, **_k: None)
        assert picks.recall("one").model == "opus"
    picks.remember("two", picks.Pick("sonnet"))
    assert (picks.recall("one").model, picks.recall("two").model) == ("opus", "sonnet")


def test_whose_conversation_is_whose_is_kept_while_the_file_is_held(monkeypatch):
    teambus.save_binding("shop", "api", "c-1")
    path = teambus._bindings_path("shop")
    before, real = path.read_text(encoding="utf-8"), type(path).read_text
    with monkeypatch.context() as held:
        held.setattr(teambus, "BUSY_TRIES", 1)

        def refused(self, *args, **more):
            if self == path:
                raise PermissionError("held")
            return real(self, *args, **more)

        held.setattr(type(path), "read_text", refused)
        assert teambus.save_binding("shop", "ui", "c-2") is False
    assert path.read_text(encoding="utf-8") == before
    teambus.save_binding("shop", "ui", "c-2")
    assert {who: row["session_id"] for who, row in teambus.read_bindings("shop").items()} == {"api": "c-1", "ui": "c-2"}


def test_what_the_space_could_not_read_as_it_opened_is_there_still(monkeypatch):
    pytest.importorskip("PySide6")
    from tabmancer.desktop import frame

    monkeypatch.setattr(frame, "_unseen", set())
    home = {"x": 1.0, "y": 2.0, "order": [], "made": "", "tint": "", "seen": date.today().isoformat()}
    frame.save_canvas_links({("a", "b")})
    frame.save_canvas_pins({"a": (1, 2)})
    frame.save_canvas_homes({"spot:a": home})
    with monkeypatch.context() as held:
        held.setattr(config, "read_json", lambda *_a, **_k: None)
        assert not frame.load_canvas_links() and not frame.load_canvas_pins() and not frame.load_canvas_homes()
    for _ in range(2):  # the second time, too
        frame.save_canvas_links({("c", "d")})
        frame.save_canvas_pins({"c": (3, 4)})
        frame.save_canvas_homes({"spot:c": home})
    kept = json.loads((config.config_dir() / frame.LAYOUT_FILE).read_text(encoding="utf-8"))
    assert kept["canvas_links"] == [["a", "b"], ["c", "d"]] and set(kept["canvas_pins"]) == {"a", "c"}
    assert set(kept["canvas_homes"]) == {"spot:a", "spot:c"}
    assert frame.load_canvas_links() == [("a", "b"), ("c", "d")]  # read: what is taken away from now on is gone
    frame.save_canvas_links({("c", "d")})
    assert frame.load_canvas_links() == [("c", "d")]
