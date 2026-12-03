"""The terminal dashboard's part of test_mixed_teams.py: it needs the terminal extra (skipped without it)."""

from __future__ import annotations

from test_mixed_teams import _mixed_team

from tabmancer import teamview


def test_teamview_card_model_and_lineup_graph_show_agy_badge(tmp_path):
    team = _mixed_team(tmp_path)
    ui = team.members[2]
    label, fell = teamview.card_model(None, ui.pick, ui.cli)
    assert label.startswith("Antigravity") and "high" in label and not fell

    graph = teamview.LineupGraph(team, "#d97757")
    rendered = graph.render().plain
    assert "Antigravity" in rendered and "ui" in rendered and "api" in rendered
