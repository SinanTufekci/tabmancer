"""Tests for the unified cross-CLI router (unirouter.py) and standalone Codex -m launch."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from tabmancer import agy, clis, launch, picks, summarize, teams, unirouter, usage

NEON, HYDROGEN = agy.DEFAULT_CHAIN


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    monkeypatch.setenv("TABMANCER_CONFIG_DIR", str(tmp_path / "config"))
    clis.set_enabled(["claude", "agy", "codex"])
    monkeypatch.setattr(agy, "installed", lambda: True)
    return tmp_path


def test_read_quotas_reports_enabled_clis_and_marks_agy_unavailable_when_out(cfg):
    now = datetime(2026, 12, 3, 14, 0)
    usage.record([
        usage.Limit("session", 85, now + timedelta(hours=2), ""),
        usage.Limit("week", 40, now + timedelta(days=3), ""),
        usage.Limit("codex 5h", 12, now + timedelta(hours=4), ""),
    ], now=now - timedelta(minutes=2))
    snap = unirouter.read_quotas(refresh_agy=False, now=now)
    assert set(snap.enabled) == {"claude", "agy", "codex"}
    assert snap.agy_available and snap.agy_model == NEON
    assert not snap.claude_full and not snap.codex_full
    joined = "\n".join(snap.lines)
    assert "session 85% used" in joined and "codex 5h 12% used" in joined and NEON in joined
    assert "gemini-4-argon" not in joined.lower()

    # Out of quota for both Neon and Hydrogen -> agy MUST be unavailable
    later = datetime.now(timezone.utc) + timedelta(hours=3)
    agy.note_out_of_quota(NEON, later)
    agy.note_out_of_quota(HYDROGEN, later)
    snap2 = unirouter.read_quotas(refresh_agy=False, now=now)
    assert not snap2.agy_available and snap2.agy_model == ""
    assert any("UNAVAILABLE" in line and "DO NOT pick agy" in line for line in snap2.lines)


def test_build_prompt_includes_files_readme_quotas_and_active_teams(cfg, tmp_path):
    project = tmp_path / "demo-shop"
    project.mkdir()
    (project / "README.md").write_text("# Demo Shop\nOnline storefront.\n", encoding="utf-8")
    (project / "app.py").write_text("print('hi')\n", encoding="utf-8")
    active = teams.new_team("shop", str(project), "Build catalog", teams.parse_members("lead: lead\napi: api", lead_ok=True))
    quotas = unirouter.read_quotas(refresh_agy=False)
    text = unirouter.build_prompt("Add Stripe checkout with tests", [str(project)], [(active, {"lead", "api"})], quotas)
    assert text.startswith(unirouter.PROMPT_START)
    assert "Demo Shop" in text and "app.py" in text
    assert "Already" in text or "Teams already at work" in text
    assert "Decision: add to <team>" in text and "Decision: single" in text and "Decision: new team" in text


def test_parse_plan_single_session_claude_agy_and_codex(cfg):
    quotas = unirouter.read_quotas(refresh_agy=False)
    # Claude with advisor
    plan = unirouter.parse_plan(
        "Decision: single\nCLI: claude\nPick: sonnet high 400k advisor:opus\nWhy: Tightly coupled auth fix",
        quotas,
    )
    assert plan is not None and plan.kind == unirouter.SINGLE and plan.cli == "claude"
    assert plan.pick == picks.Pick("sonnet", "high", "400k", "opus")
    assert plan.why == "Tightly coupled auth fix"

    # Antigravity (allowed chain model)
    plan_agy = unirouter.parse_plan(
        f"Decision: single\nCLI: antigravity\nPick: {HYDROGEN}\nWhy: Claude quota tight, Hydrogen has room",
        quotas,
    )
    assert plan_agy is not None and plan_agy.cli == "agy" and plan_agy.pick == picks.Pick(HYDROGEN)

    # Codex with OpenAI model
    plan_codex = unirouter.parse_plan(
        "Decision: single\nCLI: codex\nPick: gpt-5.4\nWhy: Fast self-contained refactor on Codex",
        quotas,
    )
    assert plan_codex is not None and plan_codex.cli == "codex" and plan_codex.pick == picks.Pick("gpt-5.4")

    # Codex rejects Claude/Gemini model -> falls back to default ("")
    plan_codex_bad = unirouter.parse_plan(
        "Decision: single\nCLI: codex\nPick: opus\nWhy: test",
        quotas,
    )
    assert plan_codex_bad is not None and plan_codex_bad.cli == "codex" and plan_codex_bad.pick == picks.Pick("")


def test_parse_plan_enforces_disabled_cli_and_zero_agy_quota_invariants(cfg, monkeypatch):
    # Codex disabled -> remapped to enabled CLI
    clis.set_enabled(["claude"])
    q_claude_only = unirouter.read_quotas(refresh_agy=False)
    plan = unirouter.parse_plan("Decision: single\nCLI: codex\nPick: gpt-5.4\nWhy: test", q_claude_only)
    assert plan is not None and plan.cli == "claude"

    # agy out of quota -> NEVER picks agy, falls back to claude
    clis.set_enabled(["claude", "agy"])
    later = datetime.now(timezone.utc) + timedelta(hours=3)
    agy.note_out_of_quota(NEON, later)
    agy.note_out_of_quota(HYDROGEN, later)
    q_no_agy = unirouter.read_quotas(refresh_agy=False)
    plan2 = unirouter.parse_plan("Decision: single\nCLI: agy\nPick: gemini-4-neon-high\nWhy: test", q_no_agy)
    assert plan2 is not None and plan2.cli == "claude"

    # agy with Claude/Argon model -> sanitized to agy chain model
    clis.set_enabled(["claude", "agy"])
    monkeypatch.setattr(agy, "resolve", lambda model="", usage=None, now=None: (NEON, ""))
    q_ok = unirouter.QuotaSnapshot(enabled=("claude", "agy"), lines=(), agy_available=True, agy_model=NEON)
    plan3 = unirouter.parse_plan("Decision: single\nCLI: agy\nPick: claude-opus-5-5\nWhy: test", q_ok)
    assert plan3 is not None and plan3.cli == "agy" and plan3.pick.model == NEON


def test_parse_plan_mixed_team_sanitizes_members_and_deduplicates_name(cfg):
    quotas = unirouter.read_quotas(refresh_agy=False)
    answer = (
        "Decision: new team\n"
        "Team name: checkout\n"
        "Why: Backend, UI and review split cleanly across folders\n"
        "lead: coordinates checkout work @opus @high\n"
        "api: payment endpoints [src/api] @sonnet @medium\n"
        "ui: checkout screens [src/ui] @agy @opus\n"
        "review: diff audit @codex @gpt-5.4\n"
    )
    plan = unirouter.parse_plan(answer, quotas, taken={"checkout"}, goal="Add checkout flow")
    assert plan is not None and plan.kind == unirouter.NEW_TEAM
    assert plan.team_name == "checkout-2"
    assert plan.lead and plan.count == 3
    parsed = teams.parse_members(plan.lines, lead_ok=True)
    by_name = {m.name: m for m in parsed}
    assert by_name["lead"].cli == "claude" and by_name["lead"].model == "opus"
    assert by_name["ui"].cli == "agy" and not agy.is_claude(by_name["ui"].model)
    assert by_name["review"].cli == "codex" and by_name["review"].model == "gpt-5.4"


def test_parse_plan_add_to_and_has_it_for_active_team(cfg, tmp_path):
    quotas = unirouter.read_quotas(refresh_agy=False)
    shop = teams.new_team("shop", str(tmp_path), "Storefront",
                          teams.parse_members("lead: lead\napi: api", lead_ok=True))
    add_plan = unirouter.parse_plan(
        "Decision: add to shop\nWhy: Needs a dedicated QA worker\ntests: e2e tests [tests] @agy\n"
        "To shop-lead: Tests joins to cover checkout.",
        quotas, working=[shop], goal="Add checkout tests",
    )
    assert add_plan is not None and add_plan.kind == unirouter.ADD_TO
    assert add_plan.team == "shop" and add_plan.to == "shop-lead" and "@agy" in add_plan.lines

    has_plan = unirouter.parse_plan(
        "Decision: shop has it\nWhy: Existing team already owns checkout\n"
        "To shop-lead: Handle refund webhooks too.",
        quotas, working=[shop], goal="Handle refund webhooks",
    )
    assert has_plan is not None and has_plan.kind == unirouter.HAS_IT
    assert has_plan.team == "shop" and has_plan.to == "shop-lead" and "refund webhooks" in has_plan.message


def test_suggest_plan_retries_once_on_unreadable_answer(cfg, monkeypatch):
    answers = iter(["Sure, I can help with that!", "Decision: single\nCLI: claude\nPick: haiku low 200k\nWhy: Tiny edit"])
    monkeypatch.setattr(summarize, "ask", lambda prompt, model, timeout=180, effort="": next(answers))
    plan = unirouter.suggest_plan("Fix typo in README", [], refresh_agy=False)
    assert plan.kind == unirouter.SINGLE and plan.cli == "claude" and plan.pick.model == "haiku"


def test_standalone_codex_launch_passes_valid_model_flag():
    good = launch.Launch(title="shop: refactor", cwd="C:/work/shop", mode=launch.Mode.NEW, session_id="",
                         prompt="Refactor parser", cli="codex", model="gpt-5.4")
    assert good.argv == ["codex", "-m", "gpt-5.4", "Refactor parser"]
    bad = launch.Launch(title="shop: refactor", cwd="C:/work/shop", mode=launch.Mode.NEW, session_id="",
                        prompt="Refactor parser", cli="codex", model="opus")
    assert bad.argv == ["codex", "Refactor parser"]


def test_parse_plan_handles_annotated_decisions_separate_fields_and_bold_members(cfg):
    quotas = unirouter.read_quotas(refresh_agy=False)
    # Annotated single decision with separate Model/Effort lines must NEVER fall through into a fake team
    single = unirouter.parse_plan(
        "Decision: Format A — single (focused fix)\n"
        "CLI: claude (Claude Code)\n"
        "Model: sonnet\n"
        "Effort: medium\n"
        "Context: 300k\n"
        "Why: Single-file change does not need a team",
        quotas,
    )
    assert single is not None and single.kind == unirouter.SINGLE and single.cli == "claude"
    assert single.pick == picks.Pick("sonnet", "medium", "300k")

    # Echoed template in Pick line is ignored rather than parsed as 'low' / '200k'
    echoed = unirouter.parse_plan(
        "Decision: single\nCLI: claude\nPick: <model|default> [low|medium|high] [200k|300k]\nWhy: test",
        quotas,
    )
    assert echoed is not None and echoed.kind == unirouter.SINGLE
    assert echoed.pick.model == "" and echoed.pick.effort == ""

    # Markdown bold member names in team responses parse cleanly
    bold_team = unirouter.parse_plan(
        "Decision: new team (3 workers)\n"
        "Team name: demo-upgrade\n"
        "Why: Independent panels and routing work\n"
        "- **lead**: coordinates work @opus @high\n"
        "- **panels**: sidebar panels [src/ui] @sonnet @medium\n"
        "- **router**: routing fixes [src/router] @agy\n",
        quotas,
        goal="Upgrade panels and routing",
    )
    assert bold_team is not None and bold_team.kind == unirouter.NEW_TEAM
    assert bold_team.lead and bold_team.count == 2
    assert "panels:" in bold_team.lines and "router:" in bold_team.lines

    # A lone lead with zero workers is rejected as unreadable
    lone_lead = unirouter.parse_plan("Decision: new team\nTeam name: bad\nlead: only lead @opus", quotas)
    assert lone_lead is None


def test_parse_plan_matches_discovered_agy_models_and_effort_variants(cfg, monkeypatch):
    monkeypatch.setattr(agy, "_last_models_read", None)
    monkeypatch.setattr(agy, "_run_models", lambda timeout: (
        "gemini-4-neon-high\tGemini 4 Neon (High)\n"
        "gemini-4-neon-xhigh\tGemini 4 Neon (XHigh)\n"
        "gemini-4-carbon-medium\tGemini 4 Carbon (Medium)\n"
        "gemini-4-hydrogen-low\tGemini 4 Hydrogen (Low)\n"
    ))
    assert agy.refresh_models()
    quotas = unirouter.read_quotas(refresh_agy=False)
    plan = unirouter.parse_plan(
        "Decision: single\nCLI: antigravity\nPick: carbon medium\nWhy: Routine task fits Carbon Medium",
        quotas,
    )
    assert plan is not None and plan.cli == "agy" and plan.pick == picks.Pick("gemini-4-carbon-medium")

    plan_xhigh = unirouter.parse_plan(
        "Decision: single\nCLI: agy\nPick: neon xhigh\nWhy: Deep debugging on Neon XHigh",
        quotas,
    )
    assert plan_xhigh is not None and plan_xhigh.cli == "agy" and plan_xhigh.pick == picks.Pick("gemini-4-neon-xhigh")


def test_suggest_plan_falls_back_to_guess_plan_for_single_and_team_on_failure(cfg, monkeypatch):
    def broken(prompt, model, timeout=180, effort=""):
        raise summarize.SummaryError("claude timed out")

    monkeypatch.setattr(summarize, "ask", broken)
    single_plan = unirouter.suggest_plan("Fix typo in README header", ["C:/work/demo"], refresh_agy=False)
    assert single_plan.guessed and single_plan.kind == unirouter.SINGLE
    assert single_plan.cli == "claude" and single_plan.pick.model == "haiku"
    assert "Fallback" in single_plan.why

    multi_goal = (
        "- Build new backend API endpoints for orders\n"
        "- Redesign frontend UI screens and animations\n"
        "- Add comprehensive pytest and e2e test suite\n"
        "- Update README documentation and migration guide\n"
    )
    team_plan = unirouter.suggest_plan(multi_goal, ["C:/work/demo"], refresh_agy=False)
    assert team_plan.guessed and team_plan.kind == unirouter.NEW_TEAM
    assert team_plan.count >= 2 and team_plan.team_name

    # Unreadable answers twice also fall back cleanly rather than crashing
    monkeypatch.setattr(summarize, "ask", lambda prompt, model, timeout=180, effort="": "I am not sure.")
    fallback = unirouter.suggest_plan("Refactor the session parser safely", ["C:/work/demo"], refresh_agy=False)
    assert fallback.guessed and fallback.kind == unirouter.SINGLE and fallback.pick.model == "opus"
