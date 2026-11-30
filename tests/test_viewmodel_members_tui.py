"""The terminal dashboard's part of test_viewmodel_members.py: it needs the terminal extra (skipped without it)."""

from __future__ import annotations

from test_viewmodel_members import session

from tabmancer import app as app_module
from tabmancer import viewmodel as VM
from tabmancer.sessions import Exit, Session, Status


def test_the_dashboard_draws_the_view_models_member_words_and_team_keys():
    assert app_module.TEAM_GLYPHS == {state: (glyph, app_module.TONE[tone])
                                      for state, (glyph, tone) in VM.TEAM_GLYPHS.items()}
    assert VM.member_words(None) == ("not started", "done")
    busy = session("x", "busy")
    assert VM.member_words(busy) == ("✶ working", "working")
    assert VM.member_words(session("y", "blocked"))[0].startswith("! ")
    done = Session(session_id="z", path=None, cwd="C:/w", status=Status.DONE, exit=Exit.CLEAN)
    assert VM.member_words(done) == VM.STATUS[Status.DONE]
    assert ("s", "start the team") in VM.team_key_pairs(False, False)
    assert ("e", "fold") in VM.team_key_pairs(True, True) and ("e", "unfold") in VM.team_key_pairs(True, False)
