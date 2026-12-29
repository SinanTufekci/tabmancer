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
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import agy, clis, newforms, picks, router, summarize, teams, usage

SINGLE, NEW_TEAM, ADD_TO, HAS_IT = "single", "team", "add", "has"

PROMPT_START = "You plan how to run a coding task"  # demo.py recognises unified router prompts by this prefix
MODEL = os.environ.get("TABMANCER_UNIFIED_ROUTER_MODEL", "")  # empty: user's default model (Sonnet/agy chain)
EFFORT = teams.SUGGEST_EFFORT
TIMEOUT = 180
MIN_WORDS = 3
MAX_CHARS = 8000
MAX_WHY = 160  # characters; asked for in WHY_WORDS
WHY_WORDS = 20
MAX_OTHER = 3  # members of the team offered beside a single session
NEARLY = 90  # percent used from which a limit that does not reset soon is nearly out
MAX_MEMBERS = 6
QUOTA_MAX_AGE = 30 * 60  # seconds: reuse cached plan limits up to this old

DECISION_LINE = re.compile(r"^[\s*_#>-]*decision[\s*_]*:[\s*_]*(.*?)[\s*_.]*$", re.IGNORECASE)
CLI_LINE = re.compile(r"^[\s*_#>-]*cli[\s*_]*:[\s*_]*(.*?)[\s*_.]*$", re.IGNORECASE)
PICK_LINE = re.compile(r"^[\s*_#>-]*pick[\s*_]*:[\s*_]*(.+)$", re.IGNORECASE)
TEAM_NAME_LINE = re.compile(r"^[\s*_#>-]*team\s*name[\s*_]*:[\s*_]*(.*?)[\s*_.]*$", re.IGNORECASE)
WHY_LINE = re.compile(r"^[\s*_#>-]*why[\s*_]*:[\s*_]*(.+)$", re.IGNORECASE)
MODEL_LINE = re.compile(r"^[\s*_#>-]*model[\s*_]*:[\s*_]*(.+)$", re.IGNORECASE)
EFFORT_LINE = re.compile(r"^[\s*_#>-]*effort[\s*_]*:[\s*_]*(.+)$", re.IGNORECASE)
CONTEXT_LINE = re.compile(r"^[\s*_#>-]*(?:context|cap)[\s*_]*:[\s*_]*(.+)$", re.IGNORECASE)
ADVISOR_LINE = re.compile(r"^[\s*_#>-]*advisor[\s*_]*:[\s*_]*(.+)$", re.IGNORECASE)
FIELD_LINE = re.compile(r"^[\s*_#>-]*(?:decision|pick|team\s*name|team\s*size|why|otherwise)[\s*_]*:", re.IGNORECASE)
# These may be a member's name too ("cli: the other CLIs' gaps [src/cli] @sonnet"): _is_member tells by what follows.
FIELD_OR_MEMBER = re.compile(r"^[\s*_#>-]*(cli|model|effort|context|cap|advisor|format|note|summary)[\s*_]*:[\s*_]*(.*)$",
                             re.IGNORECASE)
FIELD_VALUE = re.compile(r"^[`'\"(<]*(?:claude|agy|antigravity|codex|gemini|gpt|default|none|auto|\d|o\d|"
                         + "|".join((*picks.MODELS, *picks.EFFORTS)) + r")\b", re.IGNORECASE)
OTHER_LINE = re.compile(r"^[\s*_#>-]*otherwise[\s*_]*(?::[\s*_]*(.*?))?[\s*_]*$", re.IGNORECASE)
BOLD_MEMBER_PREFIX = re.compile(r"^(\s*(?:[-*•]|\d+[.)])?\s*)[`*_]+([^\W\d_][\w-]*)[`*_]+(\s*:\s*)", re.UNICODE)
FORMAT_PREFIX = re.compile(r"^format\s+[a-d]\s*[—–:-]\s*", re.IGNORECASE)
CLI_WORD = re.compile(r"\b(claude(?:\s+code)?|agy|antigravity|codex)\b", re.IGNORECASE)
ADVISOR_TAG = re.compile(r"\badvisor\s*:\s*([a-z0-9._-]+)", re.IGNORECASE)
CODEX_WORD = re.compile(r"\b((?:gpt-|o\d|codex-)[\w.\-]*)\b", re.IGNORECASE)
BULLET_ITEM = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s+\S")
TEAM_HINT = re.compile(
    r"\b(team|parallel|multi[- ]?agent|subagent|workstreams?|takım|ekip|paralel|eşzamanlı)\b", re.IGNORECASE
)
AREA_PATTERNS: tuple[tuple[str, str, re.Pattern[str]], ...] = (
    ("api", "backend, data models, and API endpoints",
     re.compile(r"\b(backend|api|server|endpoint|database|schema|migration|sql|graphql|rest|arka\s*uç|sunucu|veritabanı)\b", re.IGNORECASE)),
    ("ui", "UI screens, components, and user interactions",
     re.compile(r"\b(frontend|ui|ux|screen|component|css|layout|dialog|panel|widget|animation|canvas|arayüz|ekran|animasyon|görsel)\b", re.IGNORECASE)),
    ("tests", "automated tests and end-to-end verification",
     re.compile(r"\b(tests?|testing|pytest|e2e|qa|spec|coverage|verify|testler|doğrulama)\b", re.IGNORECASE)),
    ("docs", "documentation, guides, and README updates",
     re.compile(r"\b(docs?|documentation|readme|changelog|guide|doküman|belge)\b", re.IGNORECASE)),
    ("review", "code audit, edge cases, and quality review",
     re.compile(r"\b(review|audit|security|refactor|cleanup|issue|incele|gözden\s*geçir|denetim)\b", re.IGNORECASE)),
    ("ops", "CI, build tooling, packaging, and deployment",
     re.compile(r"\b(ci|cd|deploy|docker|build|release|packaging|pipeline|workflow)\b", re.IGNORECASE)),
)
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
    claude_out: tuple[str, ...] = ()  # models at a limit of their own ("week Fable"): the others are not held by it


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
    other: Plan | None = None  # the other way, to switch to without asking again: a team for a single session, one for a team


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


def _nearly_out(limits: list[usage.Limit], now: datetime) -> bool:
    """One is NEARLY used up, and not about to reset: within an hour for a window of hours, a day for a week."""
    return any(lim.percent >= NEARLY and (lim.resets is None or lim.resets - now > (
        timedelta(hours=1) if usage.short_window(lim.label) else timedelta(days=1))) for lim in limits)


def _flag(limits: list[usage.Limit], now: datetime) -> str:
    """What is said of a CLI by the limits all of its models share."""
    if _active_full(limits, now):
        return " [AT LIMIT — avoid if another CLI has room]"
    return " [NEARLY OUT — only small work here, prefer another CLI with room]" if _nearly_out(limits, now) else ""


def _own_model(limit: usage.Limit) -> str:
    """The Claude model a limit is for alone ('week Fable' -> 'fable'); '' for one that all of them share."""
    found = picks.FAMILY.search(limit.label)
    return found[1].lower() if found else ""


def read_quotas(enabled_clis: list[str] | tuple[str, ...] | None = None, refresh_agy: bool = False,
                now: datetime | None = None) -> QuotaSnapshot:
    """Read live cached limits for every enabled CLI (optionally refreshing agy's free /usage first)."""
    enabled = tuple(enabled_clis if enabled_clis is not None else clis.enabled())
    now = now or datetime.now()
    cached = usage.latest(max_age=QUOTA_MAX_AGE, now=now) or []
    lines: list[str] = []
    claude_full = False
    codex_full = False
    claude_out: list[str] = []
    agy_available = False
    agy_model = ""
    agy_why = ""

    if "claude" in enabled:
        claude_lims = [lim for lim in cached if usage.split_label(lim.label)[0] == "claude"]
        shared = [lim for lim in claude_lims if not _own_model(lim)]
        claude_full = _active_full(shared, now)
        if claude_lims:
            parts = ", ".join(_fmt_limit(lim, now) for lim in claude_lims)
            flag = _flag(shared, now)
            for lim in claude_lims:
                if model := _own_model(lim):
                    if _active_full([lim], now):
                        claude_out.append(model)
                        flag += f" [{model} AT LIMIT — never pick {model}; the other Claude models are free of this limit]"
                    elif _nearly_out([lim], now):
                        flag += f" [{model} nearly out — pick {model} only for small work]"
            lines.append(f"- claude (Claude Code): {parts}{flag}")
        else:
            lines.append("- claude (Claude Code): limits unknown (available)")

    if "agy" in enabled:
        if refresh_agy:
            with contextlib.suppress(Exception):  # fall back to whatever quota/models were already saved
                agy.refresh_quota(timeout=router.AGY_QUOTA_TIMEOUT)
            with contextlib.suppress(Exception):
                agy.refresh_models(timeout=router.AGY_QUOTA_TIMEOUT)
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
            allowed = ", ".join(agy.selectable_models())
            detail = ", ".join(parts) if parts else (agy.label(model) or agy.name(model))
            if _nearly_out(agy.bar_limits(now=agy_now), now.astimezone().replace(tzinfo=None) if now.tzinfo else now):
                detail += " [NEARLY OUT — only small work here, prefer another CLI with room]"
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
            flag = _flag(codex_lims, now)
            lines.append(f"- codex (Codex): {parts}{flag}")
        else:
            lines.append("- codex (Codex): limits unknown (available; uses default OpenAI model or -m gpt-*/o*)")

    return QuotaSnapshot(enabled=enabled, lines=tuple(lines), agy_available=agy_available,
                         agy_model=agy_model, agy_why=agy_why, claude_full=claude_full, codex_full=codex_full,
                         claude_out=tuple(claude_out))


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
    usable_clis = [c for c in quotas.enabled if c != "agy" or quotas.agy_available] or list(quotas.enabled) or ["claude"]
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
        f"{MAX_MEMBERS} members besides an optional lead) when the work splits cleanly into independent parallel "
        "parts with non-overlapping files/areas (for example: multi-item checklists across distinct modules, "
        "frontend + backend + tests, or independent feature/panel upgrades). Keep teams as small as the work needs "
        "(often 2–4 members).\n"
        "- Put a `lead:` line only when parts depend on each other and need coordination/review; omit `lead:` for "
        "independent peers.\n"
        "- Choose CLIs wisely across enabled CLIs using live quotas and task fit: avoid any CLI that is AT LIMIT or "
        "UNAVAILABLE, and give one that is NEARLY OUT small work only; in a team, you MAY mix CLIs (e.g. Claude lead/complex design with @agy or @codex workers, "
        "reviewers, tests, or research) to save quota and run efficiently.\n"
        f"- {router.GUIDE}\n"
        f"- {router.CAP_GUIDE}\n"
        "- For `claude`: you may optionally add `advisor:opus` or `advisor:fable` (only stronger than or equal to the "
        "session's model) when high-stakes planning pays off.\n"
        "- For `agy`: ONLY use models listed in its allowed list above (never Claude models, never Argon). Choose "
        "the right effort variant for task complexity (e.g. `-low`/`-medium` for light tasks, `-high`/`-xhigh` for "
        "harder work). In team lines tag `@agy` (optionally with an allowed model id).\n"
        "- For `codex`: use `default` or an OpenAI model (e.g. `gpt-5.4`, `o3`). In team lines tag `@codex` "
        "(optionally with an OpenAI model).\n"
        "- Name specialist team members `review`, `tests`, `docs`, or `research` when they play those roles.\n\n"
        "Answer with your plan in ONE of these exact formats, then the `Otherwise:` block told below, and nothing else. "
        f"Every `Why:` is one short sentence of at most {WHY_WORDS} words, in the language of the task.\n\n"
        "Format A — Single session:\n"
        "Decision: single\n"
        f"CLI: <{'|'.join(usable_clis)}>\n"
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
        + "\nAfter the plan, the other way, so that the user can choose it instead:\n"
        "Otherwise:\n"
        f"<Format B in full when your plan is a single session, with at most {MAX_OTHER} member lines, kept short; Format A in full "
        "when it is a team. Its `Why:` says what that way is better at>\n"
        "When the task is too small to split between sessions, write only `Otherwise: none`. Decide the plan first, as if "
        "this block were not asked for.\n"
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


def _match_agy_model(text: str, effort_hint: str = "", default_model: str = "") -> str:
    """Match a non-barred Antigravity model (and optional effort) from free-form router text."""
    selectable = agy.selectable_models()
    low_text = text.lower()
    # 1. Exact id match (longest first so gemini-4-neon-xhigh wins over gemini-4-neon-high)
    for mid in sorted(selectable, key=len, reverse=True):
        if mid.lower() in low_text:
            return mid
    # 2. Extract any effort word mentioned in text or hint
    norm = router.XHIGH.sub("xhigh", f"{text} {effort_hint}")
    eff_found = next((e for e in agy.EFFORT_ORDER if re.search(rf"\b{re.escape(e)}\b", norm, re.IGNORECASE)), "")
    # 3. Match a discovered/chain family name (e.g. neon, carbon, hydrogen)
    for fam in agy.model_families():
        short = fam["name"].split()[0].lower()
        if short and re.search(rf"\b{re.escape(short)}\b", low_text):
            if eff_found:
                variant = agy.with_effort(fam["default"], eff_found, strict=True)
                if variant:
                    return variant
            return fam["default"]
    # 4. No family named, but effort requested: apply to the active chain pick when that variant exists
    if eff_found and default_model:
        variant = agy.with_effort(default_model, eff_found, strict=True)
        if variant:
            return variant
    return ""


def _with_room(model: str, quotas: QuotaSnapshot) -> str:
    """A Claude model, or the nearest one below it (else above) when it is at a limit of its own."""
    if model not in quotas.claude_out:
        return model
    ranked = sorted(picks.RANKS, key=lambda one: (picks.RANKS[one] > picks.RANKS[model], abs(picks.RANKS[one] - picks.RANKS[model])))
    return next((one for one in ranked if one not in quotas.claude_out), "")


def _sanitize_member(member: teams.Member, quotas: QuotaSnapshot) -> teams.Member:
    """Enforce enabled CLIs, agy chain/quota rules, and Codex model rules on one suggested member."""
    cli = member.cli if member.cli in quotas.enabled else _fallback_cli(quotas)
    if cli == "agy" and not quotas.agy_available:
        cli = _fallback_cli(quotas, avoid={"agy"}) or "agy"
    if cli == "agy":
        raw_model = "" if agy.barred(member.model) else (member.model or "")
        matched = _match_agy_model(raw_model, member.effort, quotas.agy_model) if (raw_model or member.effort) else ""
        model, _ = agy.resolve(matched or raw_model)
        # Keep empty model when it matches the chain's current pick so @agy follows quota dynamically.
        chosen = model if model and model != quotas.agy_model else ""
        return replace(member, cli="agy", model=chosen, effort="")
    if cli == "codex":
        model = member.model if teams.CODEX_MODEL.match(member.model or "") else ""
        return replace(member, cli="codex", model=model, effort="")
    # Claude Code member
    model = _with_room(member.model.lower() if (member.model or "").lower() in picks.MODELS else "", quotas)
    effort = member.effort.lower() if (member.effort or "").lower() in picks.EFFORTS else ""
    return replace(member, cli="claude", model=model, effort=effort)


def _parse_cli(cli_raw: str) -> str:
    """Parse a CLI line value, tolerating parentheticals like 'claude (Claude Code)' or 'Antigravity (agy)'."""
    low = cli_raw.strip(" `'\"*_").lower()
    cli_map = {"claude": "claude", "claude code": "claude", "agy": "agy", "antigravity": "agy", "codex": "codex"}
    if low in cli_map:
        return cli_map[low]
    found = CLI_WORD.search(low)
    return cli_map.get(found.group(1).lower(), "") if found else ""


def _parse_single_pick(pick_text: str, cli: str, quotas: QuotaSnapshot) -> tuple[str, picks.Pick]:
    """Parse and sanitize the Pick line for a single-session decision."""
    if router.TEMPLATE.search(pick_text or ""):
        pick_text = ""
    if cli not in quotas.enabled or (cli == "agy" and not quotas.agy_available):
        cli = _fallback_cli(quotas, avoid={"agy"} if not quotas.agy_available else set())
        if not cli:
            raise summarize.SummaryError(quotas.agy_why or "No enabled CLI is available right now.")
    if cli == "agy":
        matched = _match_agy_model(pick_text, default_model=quotas.agy_model)
        resolved, why = agy.resolve(matched)
        if not resolved and quotas.agy_model:
            resolved, why = agy.resolve(quotas.agy_model)
        if not resolved:
            alt = _fallback_cli(quotas, avoid={"agy"})
            if alt:
                return _parse_single_pick("", alt, quotas)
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
    model = _with_room(model, quotas)
    advisor = adv_match.group(1).lower() if adv_match else ""
    if advisor not in picks.ADVISORS or advisor in quotas.claude_out or not picks.advisor_ok(model, advisor):
        advisor = ""
    return "claude", picks.Pick(model, effort, cap or picks.default_cap(), advisor)


def _clean_why(raw: str) -> str:
    return teams.cut(raw.rstrip(" .*_"), MAX_WHY)  # a longer one ends at a word


def _normalize_member_row(row: str) -> str:
    """Strip markdown emphasis around member names ('- **api**: ...' -> '- api: ...')."""
    return BOLD_MEMBER_PREFIX.sub(r"\1\2\3", row)


def _is_member(row: str, after_member: bool) -> bool:
    """A member's line ("cli: the other CLIs' gaps [src/cli] @sonnet"), not one of the answer's own fields ("CLI: claude").
    Where a name is both, what follows tells: a member has its files or its @tags after its part, or stands
    among the members (after_member) with a part in words."""
    if not teams.MEMBER_LINE.match(row) or FIELD_LINE.match(row):
        return False
    both = FIELD_OR_MEMBER.match(row)
    if both is None:
        return True
    value = both[2].strip()
    part = teams._split_tags(value)[0].strip()
    if teams.OWNS.search(part):
        return True
    words, field_like = len(part.split()) > 3, FIELD_VALUE.match(part) is not None
    if part != value:
        return bool(part) and (words or not field_like)
    return after_member and words and not field_like and both[1].lower() in ("cli", "model", "effort", "context", "cap")


def _told_apart(rows: list[str]) -> tuple[list[str], list[str]]:
    """An answer's lines as (its members', the others)."""
    members: list[str] = []
    others: list[str] = []
    for row in map(_normalize_member_row, rows):
        ours = _is_member(row, bool(members)) and not teams.TO_LINE.match(row) and not teams.SIZE_LINE.match(row)
        (members if ours else others).append(row)
    return members, others


def _two_plans(rows: list[str]) -> tuple[list[str], list[str]]:
    """The answer's plan and the other way after it: from `Otherwise:` on, or from a second `Decision:`."""
    decided = False
    for at, row in enumerate(rows):
        other = OTHER_LINE.match(row)
        if other and any(before.strip() for before in rows[:at]):
            rest = rows[at + 1:]
            said = other[1] or ""
            if said and not any(map(DECISION_LINE.match, [said, *rest])):
                said = f"Decision: {said}"  # "Otherwise: new team"
            return rows[:at], [said, *rest]
        if DECISION_LINE.match(row):
            if decided:
                return rows[:at], rows[at:]
            decided = True
    return rows, []


def _parse_decision(decided: str, at: dict[str, teams.Team]) -> tuple[str, teams.Team | None]:
    """Classify the Decision line into (SINGLE | NEW_TEAM | ADD_TO | HAS_IT | '', matched_team)."""
    cleaned = FORMAT_PREFIX.sub("", decided.strip(" `'\"*_"))
    said = cleaned.casefold()
    if not said:
        return "", None
    if said.startswith("add to "):
        rest = cleaned[len("add to "):].strip(" `'\"*_")
        target = at.get(teams.clean(rest))
        if target is None:
            head = re.split(r"[\s(\[—–:,]", rest, maxsplit=1)[0]
            target = at.get(teams.clean(head))
        if target is None:
            target = next((t for name, t in at.items() if re.search(rf"\b{re.escape(name)}\b", rest, re.IGNORECASE)),
                          None)
        return (ADD_TO, target) if target is not None else ("", None)
    if " has it" in said:
        before = cleaned[:said.index(" has it")].strip(" `'\"*_")
        target = at.get(teams.clean(before))
        if target is None:
            target = next((t for name, t in at.items() if re.search(rf"\b{re.escape(name)}\b", before, re.IGNORECASE)),
                          None)
        return (HAS_IT, target) if target is not None else ("", None)
    if re.match(r"^(?:single(?:\s+session)?|session)(?:$|\s|[(\[—–:,.-])", said):
        return SINGLE, None
    if re.match(r"^(?:new\s+team|team)(?:$|\s|[(\[—–:,.-])", said):
        return NEW_TEAM, None
    return "", None


def _extract_single_pick_text(rows: list[str]) -> str:
    """Read the Pick line, or synthesize one from standalone Model/Effort/Context/Advisor lines."""
    for row in rows:
        match = PICK_LINE.match(row)
        if match and not router.TEMPLATE.search(match.group(1)):
            return match.group(1).strip()
    parts: list[str] = []
    for pattern, prefix in ((MODEL_LINE, ""), (EFFORT_LINE, ""), (CONTEXT_LINE, ""), (ADVISOR_LINE, "advisor:")):
        match = next((m for m in map(pattern.match, rows) if m and not router.TEMPLATE.search(m.group(1))), None)
        if match:
            val = match.group(1).strip(" `'\"*_")
            if val and not (prefix == "advisor:" and val.lower() in ("none", "no", "n/a")):
                parts.append(f"{prefix}{val}" if prefix and not val.lower().startswith("advisor:") else val)
    return " ".join(parts)


def parse_plan(answer: str, quotas: QuotaSnapshot, working: list[teams.Team] | None = None,
               taken: set[str] | None = None, goal: str = "") -> Plan | None:
    """Parse the unified router's response into a sanitized Plan, or None if unreadable. The other way it gives goes
    into Plan.other under the same rules; one that is missing, unreadable or of the same kind leaves the plan as it is."""
    first, second = _two_plans([row for row in answer.splitlines() if not row.strip().startswith("```")])
    plan = _parse_one(first, quotas, working, taken, goal)
    said = next((found[1] for found in map(DECISION_LINE.match, second) if found), None)
    if plan is None or not second or said is not None and not _parse_decision(said, {})[0]:  # "none" too
        return plan
    try:
        other = _parse_one(second, quotas, None, taken, goal)
    except summarize.SummaryError:
        other = None
    if other is None or other.kind not in (SINGLE, NEW_TEAM) or other.kind == plan.kind:
        return plan
    return replace(plan, other=other if other.why else replace(other, why=OTHER_WHY[other.kind]))


OTHER_WHY = {SINGLE: "one session does it all, one step after the other", NEW_TEAM: "its parts can go on at the same time"}


def _parse_one(rows: list[str], quotas: QuotaSnapshot, working: list[teams.Team] | None, taken: set[str] | None,
               goal: str) -> Plan | None:
    decided = next((m.group(1).strip(" `'\"*_") for m in map(DECISION_LINE.match, rows) if m), "")
    why_raw = next((m.group(1) for m in map(WHY_LINE.match, rows) if m), "")
    why = _clean_why(why_raw)
    at = {t.name: t for t in (working or [])}
    kind, target = _parse_decision(decided, at)

    # 1. Existing team: add to <team> / <team> has it
    if kind in (ADD_TO, HAS_IT) and target is not None:
        is_add = kind == ADD_TO
        told = next((i for i, row in enumerate(rows) if teams.TO_LINE.match(row)), None)
        body = rows if told is None else rows[:told]
        raw_members, _ = _told_apart(body)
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

    # 2. Single session (never falls through to team parsing if Decision explicitly said single)
    raw_members, fields = _told_apart(rows)
    cli_raw = next((m.group(1).strip() for m in map(CLI_LINE.match, fields) if m), "")
    pick_raw = _extract_single_pick_text(fields)
    if kind == SINGLE or (not kind and pick_raw):
        cli = _parse_cli(cli_raw) or newforms.default_cli()
        cli, pick = _parse_single_pick(pick_raw, cli, quotas)
        return Plan(kind=SINGLE, why=why, cli=cli, pick=pick)

    # 3. New team
    parsed = teams.parse_members("\n".join(raw_members), lead_ok=True)
    if kind == NEW_TEAM or parsed:
        if not parsed:
            return None
        members = [_sanitize_member(m, quotas) for m in parsed]
        lead = any(m.lead for m in members)
        count = sum(1 for m in members if not m.lead)
        if count == 0:
            return None  # a lone lead with no workers is not a valid team
        name_raw = next((m.group(1).strip(" `'\"*_") for m in map(TEAM_NAME_LINE.match, rows) if m), "")
        team_name = _unique_name(name_raw, taken) if teams.clean(name_raw) else suggest_slug(goal, taken)
        return Plan(kind=NEW_TEAM, why=why, team_name=team_name, lines="\n".join(m.line() for m in members),
                    count=count, lead=lead)

    return None


def guess_plan(goal: str, folders: list[str], quotas: QuotaSnapshot, taken: set[str] | None = None,
               reason: str = "") -> Plan:
    """Heuristic single-vs-team fallback when the router model cannot be reached or answered unreadably.

    Always honors enabled CLIs and live quota constraints, and sets `guessed=True` so the UI displays
    it as a fallback and lets the user retry with Ctrl+R. The other way (Plan.other) goes along where the text
    names two parts or more.
    """
    clean_folders = [f for f in folders if f]
    bullets = [line.strip() for line in goal.splitlines() if BULLET_ITEM.match(line) and len(line.split()) >= 3]
    areas = [(slug, desc) for slug, desc, pat in AREA_PATTERNS if pat.search(goal)]
    wants_team = bool(TEAM_HINT.search(goal))
    words = len(goal.split())
    prefix = f"Fallback ({reason}): " if reason else "Fallback: "

    should_team = len(clean_folders) <= 1 and (
        (wants_team and (len(areas) >= 2 or len(bullets) >= 2))
        or len(bullets) >= 3
        or (len(areas) >= 3 and words >= 15)
    )

    def team() -> Plan:
        chosen_areas = areas[:MAX_MEMBERS]
        if len(chosen_areas) < 2:
            chosen_areas = [(f"part-{i + 1}", teams.cut(b.lstrip("-*•0123456789.) "), 70))
                            for i, b in enumerate(bullets[:4])]
        worker_cli = _fallback_cli(quotas)
        lead_cli = "claude" if ("claude" in quotas.enabled and not quotas.claude_full) else worker_cli
        members: list[teams.Member] = []
        if len(chosen_areas) >= 3:
            lead_model = "opus" if lead_cli == "claude" else ""
            lead_effort = "high" if lead_cli == "claude" else ""
            members.append(_sanitize_member(
                teams.Member(teams.LEAD, teams.LEAD_FOCUS, lead=True, model=lead_model, effort=lead_effort,
                             cli=lead_cli),
                quotas,
            ))
        for slug, desc in chosen_areas:
            w_model = "sonnet" if worker_cli == "claude" else ""
            w_effort = "medium" if worker_cli == "claude" else ""
            members.append(_sanitize_member(
                teams.Member(slug, desc, model=w_model, effort=w_effort, cli=worker_cli),
                quotas,
            ))
        lead = any(m.lead for m in members)
        count = sum(1 for m in members if not m.lead)
        why = _clean_why(f"{prefix}multiple parallel workstreams fit a team")
        return Plan(kind=NEW_TEAM, why=why, team_name=suggest_slug(goal, taken),
                    lines="\n".join(m.line() for m in members), count=count, lead=lead, guessed=True)

    cli = _fallback_cli(quotas)
    if not cli:
        raise summarize.SummaryError(quotas.agy_why or "No enabled CLI has quota right now.")
    could_be_team = len(clean_folders) <= 1 and (len(areas) >= 2 or len(bullets) >= 2)
    guessed_route = router.guess(goal)
    if cli == "claude":
        pick = replace(guessed_route.pick, model=_with_room(guessed_route.pick.model, quotas))
    elif cli == "agy":
        preferred = agy.with_effort(quotas.agy_model, guessed_route.pick.effort, strict=True) if quotas.agy_model else ""
        resolved, _ = agy.resolve(preferred or quotas.agy_model)
        pick = picks.Pick(resolved or quotas.agy_model)
    else:
        pick = picks.Pick("")
    why = _clean_why(f"{prefix}focused task fits a single {clis.label(cli)} session")
    single = Plan(kind=SINGLE, why=why, cli=cli, pick=pick, guessed=True)
    if should_team:
        return replace(team(), other=single)
    return replace(single, other=team() if could_be_team else None)


def suggest_plan(goal: str, folders: list[str], working: list[tuple[teams.Team, set[str]]] | None = None,
                 taken: set[str] | None = None, enabled_clis: list[str] | tuple[str, ...] | None = None,
                 refresh_agy: bool = True) -> Plan:
    """Run the unified router off the UI thread and return a sanitized Plan (falling back to guess_plan)."""
    quotas = read_quotas(enabled_clis=enabled_clis, refresh_agy=refresh_agy)
    if not _fallback_cli(quotas):
        raise summarize.SummaryError(quotas.agy_why or "No enabled CLI has quota right now.")
    prompt = build_prompt(goal, folders, working, quotas)
    active = [t for t, _ in (working or [])]
    try:
        for again in (False, True):
            answer = summarize.ask(prompt + (RETRY if again else ""), MODEL, timeout=TIMEOUT, effort=EFFORT)
            plan = parse_plan(answer, quotas, working=active, taken=taken, goal=goal)
            if plan is not None:
                return plan
    except (summarize.SummaryError, OSError) as problem:
        return guess_plan(goal, folders, quotas, taken=taken, reason=router._short(str(problem) or type(problem).__name__))
    return guess_plan(goal, folders, quotas, taken=taken, reason="router answer unreadable")
