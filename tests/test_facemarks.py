"""What each session's face has of its own (facemarks): handed out within a team, the same for ever."""

from types import SimpleNamespace

import pytest

from tabmancer import facemarks as F
from tabmancer.config import config_dir, read_json


@pytest.fixture(autouse=True)
def book(tmp_path, monkeypatch):
    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path))
    monkeypatch.setattr(F, "BOOK", F.Book())


def team(name, *members, made="2026-01-01", ids=()):
    sessions = {who: SimpleNamespace(session_id=sid) for who, sid in ids}
    return SimpleNamespace(team=SimpleNamespace(name=name, created=made, members=[SimpleNamespace(name=who, focus="", lead=False) for who in members]),
                           sessions={who: sessions.get(who) for who in members})


def marks(name, *members):
    return [F.of(f"{name}/{who}") for who in members]


def test_the_first_six_of_a_team_have_six_marks_and_thirty_are_all_different():
    for n in range(200):
        owns = list(F.handed(f"team{n}/m{k}" for k in range(30)).values())
        assert len({own.mark for own in owns[:6]}) == 6 and owns[5].mark == "cheeks", n  # not seen on a small face
        assert len({(own.mark, own.top) for own in owns}) == 30, n


def test_one_who_joins_or_leaves_changes_nobody_elses_face():
    crew = [f"m{k}" for k in range(8)]
    F.meet([team("shop", *crew)])
    was = marks("shop", *crew)
    F.meet([team("shop", *crew[:2], *crew[3:], "late")])
    assert marks("shop", *crew) == was and F.of("shop/late") == F.handed(f"shop/{who}" for who in [*crew, "late"])["shop/late"]
    F.meet([team("shop", "late", *reversed(crew))])  # listed in another order
    assert marks("shop", *crew) == was


def test_the_order_is_remembered_and_a_new_team_of_that_name_starts_afresh():
    F.meet([team("shop", "a", "b", "c"), team("name", "a")])
    F.meet([team("shop", "b", "c", "d"), team("name", "a")])
    was = marks("shop", "b", "c", "d")
    F.load()  # the window opened again
    assert F.BOOK.teams["shop"] == ("2026-01-01", ["a", "b", "c", "d"]) and marks("shop", "b", "c", "d") == was
    F.meet([team("shop", "d", "b", made="2026-02-02")])
    assert F.BOOK.teams["shop"] == ("2026-02-02", ["d", "b"])
    assert read_json(F.FILE)["teams"]["shop"]["joined"] == ["d", "b"]


def test_it_is_written_only_when_someone_is_new_and_never_for_the_demo():
    F.meet([team("shop", "a")], keep=False)
    assert not (config_dir() / F.FILE).exists() and "shop" in F.BOOK.teams
    F.meet([team("shop", "a", "b")])
    path = config_dir() / F.FILE
    path.unlink()
    F.meet([team("shop", "a", "b")])
    assert not path.exists()


@pytest.mark.parametrize("text", ["", "[]", "{", '{"teams": 3}', '{"teams": {"shop": {"joined": 1}, "x": 2}}'])
def test_a_file_that_makes_no_sense_is_as_none(text):
    (config_dir() / F.FILE).write_text(text, encoding="utf-8")
    F.load()
    assert F.BOOK.teams == {}


def test_a_session_has_its_members_face_and_a_lone_one_its_own_by_its_id():
    F.meet([team("shop", "a", "b", ids=[("b", "id-7")])])
    assert F.of("id-7") == F.of("/id-7") == F.of("shop/b")
    assert F.of("id-8") == F.of("/id-8") == F.own_of("id-8") and F.of("") == F.PLAIN


def test_a_folder_that_is_no_utf8_has_a_face_and_a_colour_too():
    """On Linux a folder's name can be any bytes: Python has half a character for each that is no UTF-8."""
    odd = b"caf\xe9".decode("utf-8", "surrogateescape")
    assert F.own_of(odd) == F.own_of(odd)
    pytest.importorskip("PySide6")
    from tabmancer.desktop import crewparts, loading, poses

    assert crewparts.hue(odd) == loading.hue_of(odd)
    assert isinstance(poses.pose("waiting", odd, 1.0), poses.Pose)
