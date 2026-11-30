"""A team's cache: kept warm while its members wait in the day (their role says how), and a team
started after its cache has gone says first what going on costs and what a handover saves."""

from __future__ import annotations

from tabmancer import teams


def team() -> teams.Team:
    return teams.new_team("shop", ".", "goal", teams.parse_members("lead\napi: endpoints\nui: screens", lead_ok=True))


def test_a_role_says_to_keep_the_cache_warm_while_waiting_and_not_to_poll():
    shop = team()
    for member in shop.members:
        role = teams.role(shop, member)
        assert "sleep 3300 in the background" in role and "three times in a row at most" in role
        assert "never wait for one with sleep" in role
