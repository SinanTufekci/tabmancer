"""The terminal dashboard's part of test_newforms.py: it leaves with the TUI."""

from __future__ import annotations

import pytest

from tabmancer import newforms


@pytest.mark.parametrize("name", ["Project", "projects", "topics", "launches", "linked_team", "Request",
                                  "default_cli", "find", "CAP_SHORT", "AGY_CHAIN"])
def test_newsessions_still_offers_them(name):
    from tabmancer import newsessions
    assert getattr(newsessions, name) is getattr(newforms, name)
