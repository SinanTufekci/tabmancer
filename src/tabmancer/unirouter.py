"""Unified router for the desktop New session / team dialog.

Reads the user's prompt/goal, the project's files and README, any teams already at work in the project,
and the enabled CLIs' live plan limits / quotas (Claude Code, Antigravity, Codex). In one model call it
decides whether the work fits a single session, a new team (potentially mixing CLIs), adding members to
a team at work, or sending the request to a team already covering it — along with the CLI, model, effort,
context cap, advisor, and (for a new team) a short team name and line-up.

Hard invariants enforced after parsing:
- Only enabled CLIs may be picked.
- Antigravity (agy) is never picked when its chain has no quota left; it only ever runs models from
  agy.chain() (never Claude models, never Argon).
- Codex only receives OpenAI models matching teams.CODEX_MODEL (or its default).
"""

from __future__ import annotations

import contextlib
import os
import re
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path

from . import agy, clis, newforms, picks, router, summarize, teams, usage

SINGLE, NEW_TEAM, ADD_TO, HAS_IT = "single", "team", "add", "has"

PROMPT_START = "You plan how to run a coding task"  # demo.py recognises unified router prompts by this prefix
MODEL = os.environ.get("TABMANCER_UNIFIED_ROUTER_MODEL", "")  # empty: user's default model (Sonnet/agy chain)
EFFORT = teams.SUGGEST_EFFORT
TIMEOUT = 180
MIN_WORDS = 3
MAX_CHARS = 8000
MAX_WHY = 160
MAX_MEMBERS = 6
QUOTA_MAX_AGE = 30 * 60  # seconds: reuse cached plan limits up to this old

DECISION_LINE = re.compile(r"^[\s*_#>-]*decision[\s*_]*:[\s*_]*(.*?)[\s*_.]*$", re.IGNORECASE)
CLI_LINE = re.compile(r"^[\s*_#>-]*cli[\s*_]*:[\s*_]*(.*?)[\s*_.]*$", re.IGNORECASE)
PICK_LINE = re.compile(r"^[\s*_#>-]*pick[\s*_]*:[\s*_]*(.+)$", re.IGNORECASE)
TEAM_NAME_LINE = re.compile(r"^[\s*_#>-]*team\s*name[\s*_]*:[\s*_]*(.*?)[\s*_.]*$", re.IGNORECASE)
WHY_LINE = re.compile(r"^[\s*_#>-]*why[\s*_]*:[\s*_]*(.+)$", re.IGNORECASE)
ADVISOR_TAG = re.compile(r"\badvisor\s*:\s*([a-z0-9._-]+)", re.IGNORECASE)
CODEX_WORD = re.compile(r"\b((?:gpt-|o\d|codex-)[\w.\-]*)\b", re.IGNORECASE)
STOP_WORDS = {"a", "an", "the", "to", "for", "of", "in", "on", "with", "and", "or", "add", "fix", "make", "update",
              "create", "build", "implement", "bir", "ve", "ile", "icin", "için", "bu", "su", "şu"}
RETRY = ("\n\nYour last answer could not be read. Start with `Decision: single` or `Decision: new team` "
         "and follow the exact lines requested.")


@dataclass(frozen=True)
class QuotaSnapshot:
    """Enabled CLIs and their live quota status, for prompting and post-validation."""

    enabled: tuple[str, ...]
    lines: tuple[str, ...]
    agy_available: bool = False
    agy_model: str = ""
    agy_why: str = ""
    claude_full: bool = False
    codex_full: bool = False


@dataclass(frozen=True)
class Plan:
    """What the unified router recommended, after enforcing CLI/model/quota safety rules."""

    kind: str = SINGLE
    why: str = ""
    cli: str = "claude"
    pick: picks.Pick = field(default_factory=picks.Pick)
    team_name: str = ""
    lines: str = ""
    count: int = 0
    lead: bool = False
    team: str = ""
    to: str = ""
    message: str = ""
    guessed: bool = False


def worth_routing(text: str) -> bool:
    return len(text.split()) >= MIN_WORDS


def _fmt_limit(limit: usage.Limit, now: datetime) -> str:
    passed = limit.resets is not None and limit.resets <= now
    if passed:
        return f"{limit.label} reset"
    reset = f" (resets {limit.resets:%a %H:%M})" if limit.resets is not None else ""
    return f"{limit.label} {limit.percent}% used{reset}"


def _active_full(limits: list[usage.Limit], now: datetime) -> bool:
    return any(lim.percent >= 100 and (lim.resets is None or lim.resets > now) for lim in limits)


def read_quotas(enabled_clis: list[str] | tuple[str, ...] | None = None, refresh_agy: bool = False,
                now: datetime | None = None) -> QuotaSnapshot:
    """Read live cached limits for every enabled CLI (optionally refreshing agy's free /usage first)."""
    enabled = tuple(enabled_clis if enabled_clis is not None else clis.enabled())
    now = now or datetime.now()
    cached = usage.latest(max_age=QUOTA_MAX_AGE, now=now) or []
    lines: list[str] = []
    claude_full = False
    codex_full = False
    agy_available = False
    agy_model = ""
    agy_why = ""

    if "claude" in enabled:
        claude_lims = [lim for lim in cached if usage.split_label(lim.label)[0] == "claude"]
        claude_full = _active_full(claude_lims, now)
        if claude_lims:
            parts = ", ".join(_fmt_limit(lim, now) for lim in claude_lims)
            flag = " [AT LIMIT — avoid if another CLI has room]" if claude_full else ""
            lines.append(f"- claude (Claude Code): {parts}{flag}")
        else:
            lines.append("- claude (Claude Code): limits unknown (available)")

    if "agy" in enabled:
        if refresh_agy:
            with contextlib.suppress(Exception):  # fall back to whatever quota was already saved
                agy.refresh_quota(timeout=router.AGY_QUOTA_TIMEOUT)
        agy_now = now.astimezone(timezone.utc) if now.tzinfo is not None else now.astimezone().astimezone(timezone.utc)
        model, why = agy.pick_model(now=agy_now)
        if model and not agy.barred(model):
            agy_available = True
            agy_model = model
            agy_why = why
            view = agy.quota_view(now=agy_now)
            parts = []
            for item in view.get("chain", []):
                if item.get("back") is not None:
                    parts.append(f"{item['name']} out")
                elif item.get("left") is not None:
                    parts.append(f"{item['name']} {item['left']:.0f}% left")
                else:
                    parts.append(f"{item['name']} unknown")
            allowed = ", ".join(agy.chain())
            detail = ", ".join(parts) if parts else agy.name(model)
            lines.append(f"- agy (Antigravity): {detail}; active pick {model} (allowed models ONLY: {allowed}; "
                         "never Claude models, never Argon)")
        else:
            agy_why = (why or "no model usable").removesuffix(agy.PICK_OR_WAIT).rstrip(". ")
            lines.append(f"- agy (Antigravity): UNAVAILABLE ({agy_why}) — DO NOT pick agy or @agy")

    if "codex" in enabled:
        codex_lims = [lim for lim in cached if usage.split_label(lim.label)[0] == "codex"]
        if not codex_lims:
            try:
                codex_lims = usage.read_codex(now=now)
            except Exception:  # noqa: BLE001 - unreadable codex history should never block routing
                codex_lims = []
        codex_full = _active_full(codex_lims, now)
        if codex_lims:
            parts = ", ".join(_fmt_limit(lim, now) for lim in codex_lims)
            flag = " [AT LIMIT — avoid if another CLI has room]" if codex_full else ""
            lines.append(f"- codex (Codex): {parts}{flag}")
        else:
            lines.append("- codex (Codex): limits unknown (available; uses default OpenAI model or -m gpt-*/o*)")

    return QuotaSnapshot(enabled=enabled, lines=tuple(lines), agy_available=agy_available,
                         agy_model=agy_model, agy_why=agy_why, claude_full=claude_full, codex_full=codex_full)


def _folder_context(folders: list[str]) -> str:
    """Files and README start for a single project folder, or the folder names when several are ticked."""
    clean_folders = [f for f in folders if f]
    if not clean_folders:
        return "Project folder: (not chosen yet)\n"
    if len(clean_folders) > 1:
        names = ", ".join(Path(f).name or f for f in clean_folders[:6])
        more = f" and {len(clean_folders) - 6} more" if len(clean_folders) > 6 else ""
        return (f"Project folders ({len(clean_folders)} selected): {names}{more}\n"
                "Note: a team runs in one project (the first selected); a single session can open in all of them.\n")
    path = Path(clean_folders[0])
    try:
        entries = sorted((p for p in path.iterdir() if not p.name.startswith(".")),
                         key=lambda p: (not p.is_dir(), p.name.casefold()))
    except OSError:
        entries = []
    files = teams.project_files(path)
    listing = (f"\n{files}" if files else
               ", ".join(p.name + ("/" if p.is_dir() else "") for p in entries[:60]) or "(nothing listed)")
    readme = next((p for p in (path / name for name in ("README.md", "README.rst", "README.txt", "README"))
                   if p.is_file()), None)
    try:
        start = readme.read_text(encoding="utf-8", errors="replace")[:1500] if readme else ""
    except OSError:
        start = ""
    return (f"Project folder: {path.name or clean_folders[0]}\n"
            f"{'Its files, by folder' if files else 'At its top level'}: {listing}\n"
            + (f"Its README begins:\n{start}\n" if start else ""))


def build_prompt(goal: str, folders: list[str], working: list[tuple[teams.Team, set[str]]] | None = None,
                 quotas: QuotaSnapshot | None = None) -> str:
    """Prompt asking one model to choose single session vs new team vs existing team, plus CLI & models."""
    quotas = quotas or read_quotas(refresh_agy=False)
    text = goal.strip()
    if len(text) > MAX_CHARS:
        text = text[:MAX_CHARS] + " (…)"
    text = re.sub(r"</?\s*task\s*>", "", text, flags=re.IGNORECASE)
    working = working or []
    weigh = ""
    if working:
        weigh = (
            "\nTeams already at work in this project right now:\n"
            + "\n\n".join(teams.at_work(t, names) for t, names in working)
            + "\nIf this task belongs to one of those active teams, you may also choose:\n"
            "  Decision: add to <team>   (adds new specialist members to it + a `To <session>:` message)\n"
            "  Decision: <team> has it   (no new session/members; just a `To <session>:` message for its lead/peer)\n"
            "Only pick an existing team when the task is genuinely part of its active work.\n"
        )
    quota_block = "\n".join(quotas.lines) if quotas.lines else "- claude (Claude Code): available"
    return (
        f"{PROMPT_START} in tabmancer: decide whether the task is best done by ONE coding session or by a TEAM "
        "of parallel sessions, and pick the best CLI and model(s) given the user's enabled CLIs and live quotas.\n\n"
        f"<task>\n{text}\n</task>\n\n"
        f"{_folder_context(folders)}\n"
        f"Enabled CLIs and live quotas:\n{quota_block}\n"
        f"{weigh}\n"
        "How to decide:\n"
        "- Pick `single` when the task is focused, sequential, small/medium, or tightly coupled so coordinating "
        "multiple sessions would waste tokens or cause merge conflicts.\n"
        "- Pick `new team` (2 to "
        f"{MAX_MEMBERS} members besides an optional lead) ONLY when the work splits cleanly into independent parallel "
        "parts with non-overlapping files/areas. Keep teams as small as the work needs (often 2–3 members).\n"
        "- Put a `lead:` line only when parts depend on each other and need coordination/review; omit `lead:` for "
        "independent peers.\n"
        "- Choose CLIs wisely across enabled CLIs using live quotas and task fit: avoid any CLI that is AT LIMIT or "
        "UNAVAILABLE; in a team, you MAY mix CLIs (e.g. Claude lead/complex design with @agy or @codex workers, "
        "reviewers, tests, or research) to save quota and run efficiently.\n"
        f"- {router.GUIDE}\n"
        f"- {router.CAP_GUIDE}\n"
        "- For `claude`: you may optionally add `advisor:opus` or `advisor:fable` (only stronger than or equal to the "
        "session's model) when high-stakes planning pays off.\n"
        "- For `agy`: ONLY use models listed in its allowed chain above (never Claude models, never Argon). In team "
        "lines tag `@agy` (optionally with an allowed chain model).\n"
        "- For `codex`: use `default` or an OpenAI model (e.g. `gpt-5.4`, `o3`). In team lines tag `@codex` "
        "(optionally with an OpenAI model).\n"
        "- Name specialist team members `review`, `tests`, `docs`, or `research` when they play those roles.\n\n"
        "Answer using ONE of these exact formats (nothing outside it; keep `Why:` to one concise sentence in the "
        "language of the task):\n\n"
        "Format A — Single session:\n"
        "Decision: single\n"
        f"CLI: <{'|'.join(quotas.enabled)}>\n"
        f"Pick: <model|default> [{'|'.join(picks.EFFORTS)}] [{'|'.join(picks.CAPS)}] [advisor:opus|advisor:fable]\n"
        "Why: <one short sentence>\n\n"
        "Format B — New team:\n"
        "Decision: new team\n"
        "Team name: <short-lowercase-slug>\n"
        "Why: <one short sentence>\n"
        "name: what it works on [owned folders or files] @cli @model @effort\n"
        + ("\nFormat C — Add to active team:\n"
           "Decision: add to <team>\n"
           "Why: <one short sentence>\n"
           "name: what it works on [owned folders or files] @cli @model @effort\n"
           "To <session-name>: <one-line message for the lead or relevant peer>\n\n"
           "Format D — Active team already covers it:\n"
           "Decision: <team> has it\n"
           "Why: <one short sentence>\n"
           "To <session-name>: <one-line message for the lead or relevant peer>\n" if working else "")
    )


def _fallback_cli(quotas: QuotaSnapshot, avoid: set[str] | None = None) -> str:
    """Pick the best usable enabled CLI, avoiding unavailable/disallowed ones."""
    avoid = avoid or set()
    candidates = [c for c in quotas.enabled if c not in avoid and (c != "agy" or quotas.agy_available)]
    if not candidates:
        return ""
    preferred = [c for c in candidates if not (c == "claude" and quotas.claude_full)
                 and not (c == "codex" and quotas.codex_full)]
    pool = preferred or candidates
    main = clis.main_cli()
    return main if main in pool else ("claude" if "claude" in pool else pool[0])


def suggest_slug(goal: str, taken: set[str] | None = None) -> str:
    """Derive a clean, unused short team name from the goal when the router omits one."""
    taken = taken or set()
    words = [teams.clean(w) for w in re.findall(r"[A-Za-z0-9\u00c0-\u024f]+", goal)]
    picked = [w for w in words if len(w) >= 2 and w not in STOP_WORDS][:2]
    base = teams.clean("-".join(picked))[:18].strip("-") or "team"
    return _unique_name(base, taken)


def _unique_name(name: str, taken: set[str] | None) -> str:
    taken = taken or set()
    base = teams.clean(name)[:18].strip("-") or "team"
    if base not in taken:
        return base
    return next(cand for cand in (teams.clean(f"{base}-{n}") for n in range(2, 100)) if cand not in taken)


def _sanitize_member(member: teams.Member, quotas: QuotaSnapshot) -> teams.Member:
    """Enforce enabled CLIs, agy chain/quota rules, and Codex model rules on one suggested member."""
    cli = member.cli if member.cli in quotas.enabled else _fallback_cli(quotas)
    if cli == "agy" and not quotas.agy_available:
        cli = _fallback_cli(quotas, avoid={"agy"}) or "agy"
    if cli == "agy":
        model, _ = agy.resolve(member.model)
        # Keep empty model when it matches the chain's current pick so @agy follows quota dynamically.
        chosen = model if model and model != quotas.agy_model else ""
        return replace(member, cli="agy", model=chosen, effort="")
    if cli == "codex":
        model = member.model if teams.CODEX_MODEL.match(member.model or "") else ""
        return replace(member, cli="codex", model=model, effort="")
    # Claude Code member
    model = member.model.lower() if (member.model or "").lower() in picks.MODELS else ""
    effort = member.effort.lower() if (member.effort or "").lower() in picks.EFFORTS else ""
    return replace(member, cli="claude", model=model, effort=effort)


def _parse_single_pick(pick_text: str, cli: str, quotas: QuotaSnapshot) -> tuple[str, picks.Pick]:
    """Parse and sanitize the Pick line for a single-session decision."""
    if cli not in quotas.enabled or (cli == "agy" and not quotas.agy_available):
        cli = _fallback_cli(quotas, avoid={"agy"} if not quotas.agy_available else set())
        if not cli:
            raise summarize.SummaryError(quotas.agy_why or "No enabled CLI is available right now.")
    if cli == "agy":
        chain_match = next((m for m in agy.chain() if m.lower() in pick_text.lower()), "")
        if not chain_match:
            for m in agy.chain():
                short = agy.name(m).split()[0].lower()
                if re.search(rf"\b{re.escape(short)}\b", pick_text, re.IGNORECASE):
                    chain_match = m
                    break
        resolved, why = agy.resolve(chain_match)
        if not resolved:
            raise summarize.SummaryError(str(agy.no_model(why)))
        return "agy", picks.Pick(resolved)
    if cli == "codex":
        found = CODEX_WORD.search(pick_text)
        model = found.group(1) if found and teams.CODEX_MODEL.match(found.group(1)) else ""
        return "codex", picks.Pick(model)
    # Claude Code
    adv_match = ADVISOR_TAG.search(pick_text)
    cleaned = ADVISOR_TAG.sub("", pick_text)
    model, effort, cap = router._named(cleaned)
    advisor = adv_match.group(1).lower() if adv_match else ""
    if advisor not in picks.ADVISORS or not picks.advisor_ok(model, advisor):
        advisor = ""
    return "claude", picks.Pick(model, effort, cap or picks.default_cap(), advisor)


def _clean_why(raw: str) -> str:
    said = " ".join(raw.split()).rstrip(" .*_")
    return said if len(said) <= MAX_WHY else said[:MAX_WHY - 1].rstrip() + "…"


def parse_plan(answer: str, quotas: QuotaSnapshot, working: list[teams.Team] | None = None,
               taken: set[str] | None = None, goal: str = "") -> Plan | None:
    """Parse the unified router's response into a sanitized Plan, or None if unreadable."""
    rows = [row for row in answer.splitlines() if not row.strip().startswith("```")]
    decided = next((m.group(1).strip(" `'\"*_") for m in map(DECISION_LINE.match, rows) if m), "")
    said = decided.casefold()
    why_raw = next((m.group(1) for m in map(WHY_LINE.match, rows) if m), "")
    why = _clean_why(why_raw)
    at = {t.name: t for t in (working or [])}

    # 1. Existing team: add to <team> / <team> has it
    if said.startswith("add to ") or said.endswith(" has it"):
        is_add = said.startswith("add to ")
        raw_name = decided[len("add to "):] if is_add else decided[:-len(" has it")]
        target = at.get(teams.clean(raw_name.strip(" `'\"*_")))
        if target is not None:
            told = next((i for i, row in enumerate(rows) if teams.TO_LINE.match(row)), None)
            body = rows if told is None else rows[:told]
            raw_members = [row for row in body if teams.MEMBER_LINE.match(row)
                           and not any(p.match(row) for p in (DECISION_LINE, CLI_LINE, PICK_LINE, TEAM_NAME_LINE,
                                                              WHY_LINE))]
            members = [_sanitize_member(m, quotas) for m in teams.parse_members("\n".join(raw_members))]
            to, message = "", ""
            if told is not None:
                match = teams.TO_LINE.match(rows[told])
                assert match is not None
                to = match.group(1)
                message = match.group(2).strip()
            member = next((m for m in target.members
                           if to.casefold() in (target.session_name(m).casefold(), m.name.casefold())), None)
            member = member or target.lead or (target.members[0] if target.members else None)
            to_name = target.session_name(member) if member is not None else ""
            if is_add and members:
                lines = "\n".join(m.line() for m in members)
                if not message:
                    joined = ", ".join(m.name for m in members)
                    message = f"Adding to the team's work: {teams.sentence(goal)} Joining: {joined}."
                return Plan(kind=ADD_TO, why=why, lines=lines, count=len(members), team=target.name,
                            to=to_name, message=message)
            if not message:
                message = f"A request from the user for the team: {goal}"
            return Plan(kind=HAS_IT, why=why, team=target.name, to=to_name, message=message)

    # 2. Single session
    cli_raw = next((m.group(1).strip(" `'\"*_").lower() for m in map(CLI_LINE.match, rows) if m), "")
    pick_raw = next((m.group(1).strip() for m in map(PICK_LINE.match, rows) if m), "")
    if said in ("single", "single session", "session") or (not said and pick_raw):
        cli_map = {"claude": "claude", "claude code": "claude", "agy": "agy", "antigravity": "agy", "codex": "codex"}
        cli = cli_map.get(cli_raw, "") or newforms.default_cli()
        cli, pick = _parse_single_pick(pick_raw, cli, quotas)
        return Plan(kind=SINGLE, why=why, cli=cli, pick=pick)

    # 3. New team
    raw_members = [row for row in rows if teams.MEMBER_LINE.match(row)
                   and not any(p.match(row) for p in (DECISION_LINE, CLI_LINE, PICK_LINE, TEAM_NAME_LINE, WHY_LINE,
                                                      teams.TO_LINE, teams.SIZE_LINE))]
    parsed = teams.parse_members("\n".join(raw_members), lead_ok=True)
    if said in ("new team", "team") or parsed:
        if not parsed:
            return None
        members = [_sanitize_member(m, quotas) for m in parsed]
        name_raw = next((m.group(1).strip(" `'\"*_") for m in map(TEAM_NAME_LINE.match, rows) if m), "")
        team_name = _unique_name(name_raw, taken) if teams.clean(name_raw) else suggest_slug(goal, taken)
        lead = any(m.lead for m in members)
        count = sum(1 for m in members if not m.lead)
        return Plan(kind=NEW_TEAM, why=why, team_name=team_name, lines="\n".join(m.line() for m in members),
                    count=count, lead=lead)

    return None


def suggest_plan(goal: str, folders: list[str], working: list[tuple[teams.Team, set[str]]] | None = None,
                 taken: set[str] | None = None, enabled_clis: list[str] | tuple[str, ...] | None = None,
                 refresh_agy: bool = True) -> Plan:
    """Run the unified router off the UI thread and return a sanitized Plan."""
    quotas = read_quotas(enabled_clis=enabled_clis, refresh_agy=refresh_agy)
    if not _fallback_cli(quotas):
        raise summarize.SummaryError(quotas.agy_why or "No enabled CLI has quota right now.")
    prompt = build_prompt(goal, folders, working, quotas)
    active = [t for t, _ in (working or [])]
    for again in (False, True):
        answer = summarize.ask(prompt + (RETRY if again else ""), MODEL, timeout=TIMEOUT, effort=EFFORT)
        plan = parse_plan(answer, quotas, working=active, taken=taken, goal=goal)
        if plan is not None:
            return plan
    raise summarize.SummaryError("The router's answer could not be read. Try Ctrl+R again.")
