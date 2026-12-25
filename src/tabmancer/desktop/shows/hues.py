"""The colours a week is told in (wraptell.tell's hues): the teams as Space has them now, the projects as on the stats'
pages, and a small one as its lone sessions have it in Space."""

from __future__ import annotations

import zlib
from collections.abc import Mapping

from ...teamstats import PeriodUse
from ...wraptell import Hues
from ..graphspace import LONE_TINTS
from ..statshues import project_tints
from ..statslook import team_tints


def of_space(space: Mapping[str, str], known: Mapping[str, str] | None = None) -> Hues:
    """space: a team's name -> its colour in Space (GraphSpace.tints); known: the colours projects have already in this
    window (TokenPanel.had). Both are copied: the story is told on another thread."""
    now, had = dict(space), dict(known or {})

    def hues(use: PeriodUse) -> tuple[dict[str, str], dict[str, str]]:
        crews = team_tints((team.name for team in use.teams), now)
        tints = {lane.key: LONE_TINTS[zlib.crc32(lane.name.encode("utf-8", "replace")) % len(LONE_TINTS)] for lane in use.project_lanes}
        return crews, tints | project_tints(use, crews, dict(had))

    return hues
