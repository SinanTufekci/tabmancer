"""`tabmancer --demo`: the dashboard over made-up sessions, to see what it does before you have any.

build_home() writes the sessions into a folder that stands in for ~/.claude, and build_team() adds
a team at work. The README's pictures show them too (scripts/window_shots.py and
scripts/demo_window.py), so your real sessions are never read and nothing private can end up in
docs/. In the demo nothing real is read or touched: no tabs open, no model is asked, nothing is
typed, renamed, stopped or saved outside a folder of its own, which goes when the demo closes.
"""

from __future__ import annotations

import json
import os
import random
import re
import shutil
import sys
import tempfile
import time
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from pathlib import Path

NOW = time.time()
SHUTDOWN = datetime.now() - timedelta(hours=9)
WRITES_EVERY = 2 * 60  # seconds: who works in the demo is never silent for longer (viewmodel.QUIET_SECONDS is 'quiet')
ROOT = "C:\\dev" if sys.platform == "win32" else "/home/dev/code"
# What prepare points at the demo's own home, and what is put back after (desktop.frame.made_up_world): Claude
# Code's folder, tabmancer's, Codex's and the team buses' (else the machine's own, with your teams' messages).
ENVIRON = ("CLAUDE_CONFIG_DIR", "TABMANCER_CONFIG_DIR", "CODEX_HOME", "TABMANCER_BUS_DIR")


def clock(moment):
    """'4pm': the hour a usage limit lifts, as Claude Code words it."""
    hour = datetime.fromtimestamp(moment).hour
    return f"{hour % 12 or 12}{'pm' if hour >= 12 else 'am'}"


def user(text):
    return {"type": "user", "entrypoint": "cli", "message": {"content": text}}


def reply(text):
    return {"type": "assistant", "message": {"content": [{"type": "text", "text": text}],
                                             "stop_reason": "end_turn"}}


def edit(path):
    return {"type": "assistant", "message": {"content": [
        {"type": "tool_use", "id": "t", "name": "Edit", "input": {"file_path": path}}],
        "stop_reason": "tool_use"}}


def tool_result():
    return user([{"type": "tool_result", "tool_use_id": "t", "content": "ok"}])


def cost(added, removed):
    return {"type": "cost-state", "totalLinesAdded": added, "totalLinesRemoved": removed}


def hit_limit():
    """The reply a session limit stops a session with: it lifts in two hours."""
    return {"type": "assistant", "isApiErrorMessage": True, "error": "rate_limit",
            "message": {"content": [{"type": "text", "text": f"You've hit your session limit · resets {clock(NOW + 2 * 3600)}"}],
                        "stop_reason": "stop_sequence"}}


def browse(url):
    return {"type": "assistant", "message": {"content": [
        {"type": "tool_use", "id": "t", "name": "mcp__claude-in-chrome__navigate", "input": {"url": url}}],
        "stop_reason": "tool_use"}}


MODELS = {"nightly": "claude-haiku-5-5", "ml": "claude-sonnet-5-6"}  # the rest: Opus
EFFORTS = {"nightly": "low", "ml": "high", "docs-site": "medium"}  # as Claude Code writes on each reply; the rest: xhigh


TOOLS = ["Bash"] * 6 + ["Read"] * 4 + ["Edit"] * 3 + ["Grep"] * 2 + ["Write", "WebSearch", "Glob"]
FILES = ["src/app.py", "src/routes.ts", "tests/test_app.py", "README.md", "src/config.py", "pyproject.toml"]


def turns(sid: str, project: str, ended: float) -> list[dict]:
    """Made-up replies with usage counts and tool calls, over the few days before the session ended."""
    rng = random.Random(sid)
    out = []
    for back in range(rng.randint(1, 4)):
        start = ended - back * 86400 - rng.randint(0, 3 * 3600)
        context = rng.randint(20_000, 40_000)
        for turn in range(rng.randint(10, 40)):
            context += rng.randint(1_000, 6_000)
            stamp = datetime.fromtimestamp(start - (40 - turn) * 90, tz=timezone.utc)
            content = []
            if rng.random() < 0.7:
                tool = rng.choice(TOOLS + (["mcp__kicad__run_drc"] * 6 if project == "pcb-router" else []))
                content = [{"type": "tool_use", "id": "t", "name": tool,
                            "input": {"file_path": f"ROOT/{project}/{rng.choice(FILES)}"}}]
            out.append({"type": "assistant", "timestamp": stamp.isoformat().replace("+00:00", "Z"),
                        "effort": EFFORTS.get(sid, "xhigh"),
                        "message": {"id": f"msg_{sid}_{back}_{turn}", "model": MODELS.get(sid, "claude-opus-5-6"),
                                    "content": content, "usage": {
                                        "input_tokens": 2, "cache_creation_input_tokens": rng.randint(500, 6_000),
                                        "cache_read_input_tokens": context,
                                        "output_tokens": rng.randint(150, 3_000)}}})
    return out


# (session id, project, title, records after the title, ended at, branch)
SESSIONS = [
    ("cli-tool", "cli-tool", "Add --json output to the list command",
     [user("add a --json flag to `list`"), reply("Added it, with tests.")], NOW - 60, "json-output"),
    ("api-server", "api-server", "Rate limiting for the public API",
     [user("add per-key rate limiting"), reply("Done: a token bucket per API key, 60 requests/minute.")],
     NOW - 240, "main"),
    ("nightly", "nightly-reports", "Summarise yesterday's error logs",
     [user("summarise the error logs every night"), reply("Scheduled; first run tonight.")], NOW - 900, "main"),
    ("pcb-router", "pcb-router", "Route the power plane on the 4-layer board",
     [user("route the 3V3 plane and stitch the ground vias"), edit("ROOT/pcb-router/board.kicad_pcb"),
      tool_result(), edit("ROOT/pcb-router/rules.dru"), tool_result(), cost(412, 38)],
     SHUTDOWN.timestamp() - 30, "power-plane"),
    ("web-app", "web-app", "Fix the login redirect loop",
     [user("users bounce between /login and /home"),
      edit("ROOT/web-app/src/auth/session.ts"), tool_result(),
      reply("Fixed: the session cookie was set on the wrong path. Added a regression test."), cost(57, 12)],
     SHUTDOWN.timestamp() - 12, "fix-login-loop"),
    ("data", "data-pipeline", "Speed up the nightly CSV import",
     [user("the import takes 40 minutes"), reply("Batched the inserts: 6 minutes now."),
      user("can we also skip unchanged rows?"), cost(140, 61)], NOW - 30 * 3600, "main"),
    ("docs", "docs-site", "Rewrite the getting-started guide",
     [user("rewrite the getting started page"), edit("ROOT/docs-site/start.md"),
      user([{"type": "text", "text": "[Request interrupted by user for tool use]"}]), cost(80, 95)],
     NOW - 2 * 86400, "main"),
    ("ml", "ml-experiments", "Compare three tokenizer settings",
     [user("compare the three tokenizer configs on the eval set"), hit_limit(), cost(30, 4)],
     NOW - 2 * 3600, "tokenizers"),
    # Run on the work account's organisation, with the browser: c says where its conversation goes now.
    ("wiki", "release-notes", "Gather the release checklist from the team wiki",
     [user("collect the release checklist from our wiki pages"), browse("https://wiki.example.com/release"),
      tool_result(), hit_limit(), cost(22, 0)],
     NOW - 3 * 3600, "main"),
    ("mobile", "mobile-app", "Ask for notification permission at the right moment",
     [user("when should we ask for push permission?"), reply("After the first saved item. Implemented."),
      cost(96, 20)], NOW - 5 * 86400, "main"),
]
LIVE = [
    {"sessionId": "cli-tool", "kind": "interactive", "status": "busy"},
    {"sessionId": "api-server", "kind": "interactive", "status": "idle"},
    {"sessionId": "nightly", "kind": "background", "state": "blocked"},
]
# The last hour of the open ones, for Live: minutes ago you asked, and what each ran: (from, to, its words, the command, it went well).
ASKED = {"cli-tool": 19, "api-server": 33, "nightly": 21}
RAN = {
    "cli-tool": [(18.6, 18.4, "Find where list prints its rows", "grep -rn 'def list' src", True), (15, 13.5, "Run the tests of list", "pytest tests/test_list.py", False),
                 (8, 6.6, "Run the tests of list", "pytest tests/test_list.py", True), (3, 2.2, "Run every test", "pytest", True)],
    "api-server": [(32.5, 32.2, "Look for the middleware", "grep -rn middleware internal", True), (24, 21, "Run the limiter's tests", "go test ./internal/limit", False),
                   (15, 12, "Run the limiter's tests", "go test ./internal/limit", True), (9, 5, "Send 500 requests with one key", "hey -n 500 http://localhost:8080/v1/items", True)],
    "nightly": [(20.5, 19, "Count yesterday's errors by service", "python count_errors.py --day yesterday", True)],
    "shop-lead-id": [(19.4, 18.8, "Read the plan", "cat docs/checkout.md", True), (18, 15.2, "Look at the shop as it is", "npm run routes", True)],
    "shop-api-id": [(13.2, 12.6, "List the endpoints there are", "npm run routes", True), (11.5, 9.4, "Run the api's tests", "npm test -- api", True)],
    "shop-ui-id": [(12, 11, "See which forms there are", "grep -rn '<form' src", True), (8, 6.4, "Build the pages", "npm run build", True)],
    "shop-tests-id": [(12, 10, "Install the test browser", "npx playwright install chromium", True), (7, 3.4, "Run the end-to-end tests", "npx playwright test", False)],
}


def hour(sid: str) -> list[dict]:
    """What an open session ran in the last hour, as its transcript has it."""
    out = []
    for n, (start, end, words, command, well) in enumerate(RAN.get(sid, ())):
        key = f"{sid}-ran-{n}"
        out.append({"type": "assistant", "timestamp": _ago(start), "message": {"id": f"msg_{key}", "stop_reason": "tool_use", "content": [
            {"type": "tool_use", "id": key, "name": "Bash", "input": {"command": command, "description": words}}]}})
        out.append({"type": "call-started", "timestamp": _ago(start), "toolUseId": key, "name": "Bash"})
        out.append({"type": "user", "timestamp": _ago(end), "message": {"content": [
            {"type": "tool_result", "tool_use_id": key, "content": "ok" if well else "Exit code 1", "is_error": not well}]}})
    return out


DEMO_REPORT = """# Work report · the last 14 days

Two weeks of finishing touches: the public API got its rate limits, the login loop is
gone, and the 4-layer board is routed apart from its design rules.

## pcb-router
- Routed the 3V3 plane on layer 3 and stitched the ground vias around the regulator.
- Open: the design rules were being updated when the PC shut down; DRC has not run yet.

## api-server
- Per-key rate limiting: a token bucket per API key, 60 requests a minute.

## web-app
- Fixed the login redirect loop: the session cookie was set on the wrong path. Added a regression test.

## data-pipeline
- The nightly CSV import went from 40 to 6 minutes by batching the inserts.
- Open: skipping rows that did not change."""
SUMMARY = ("Routed the 3V3 plane on layer 3 and added ground stitching around the regulator. "
           "Claude was updating the design rules when the PC shut down; DRC has not run yet.")


# Who the demo is signed in as (a personal Max plan), and the work account it was signed in with
# this morning: a seat in a Team organisation. All made up, ids too.
ACCOUNT = {"emailAddress": "you@example.com", "displayName": "You", "organizationType": "claude_max",
           "organizationRateLimitTier": "default_claude_max_5x", "accountUuid": "demo-account-you",
           "organizationUuid": "demo-org-personal", "organizationName": "you@example.com's Organization"}
WORK = {"emailAddress": "you@work.example.com", "organizationType": "claude_team", "accountUuid": "demo-account-work",
        "organizationUuid": "demo-org-example-labs", "organizationName": "Example Labs"}
ORGS = {"ml": ACCOUNT, "wiki": WORK}  # the organisation each of these sessions ran on


def _account(saved: dict):
    from .accounts import PLANS, Account

    return Account("claude", saved["emailAddress"], PLANS.get(saved["organizationType"], ""), saved["accountUuid"],
                   saved["organizationUuid"], saved["organizationName"], saved["organizationType"])


def build_home(home: Path) -> None:
    home.mkdir(parents=True, exist_ok=True)
    (home / ".claude.json").write_text(json.dumps({"oauthAccount": ACCOUNT}), encoding="utf-8")
    for sid, project, title, records, ended, branch in SESSIONS:
        cwd = f"{ROOT}{os.sep}{project}"
        folder = home / "projects" / cwd.replace(":", "-").replace(os.sep, "-")
        folder.mkdir(parents=True, exist_ok=True)
        lines = []
        org = ORGS.get(sid)
        owner = [{"type": "session-owner", "accountUuid": org["accountUuid"],  # as Claude Code starts one
                  "organizationUuid": org["organizationUuid"], "sessionId": sid}] if org else []
        # The made-up turns sit before the session's last records, which decide how it ended.
        first, last = records[0], records[1:]
        before = [*owner, first, *turns(sid, project, ended)]
        if sid in ASKED:  # open: what it was asked and did in the last hour, in the order it happened
            opened = {"type": "system", "subtype": "informational", "timestamp": _ago((NOW - ended) / 60 + 60)}  # when it began
            before = [*owner, opened, *turns(sid, project, ended - 3600), first | {"timestamp": _ago(ASKED[sid])}, *hour(sid)]
            last = [record | {"timestamp": _ago((NOW - ended) / 60)} for record in last]
        for record in [*before, {"type": "ai-title", "aiTitle": title}, *last]:
            record = json.loads(json.dumps(record).replace("ROOT", ROOT.replace("\\", "\\\\")))
            if record["type"] in ("user", "assistant"):
                record.update(cwd=cwd, gitBranch=branch)
                record.setdefault("timestamp", datetime.fromtimestamp(ended - 3600, tz=timezone.utc)
                                  .isoformat().replace("+00:00", "Z"))
            lines.append(json.dumps(record, separators=(",", ":")))
        path = folder / f"{sid}.jsonl"
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        os.utime(path, (ended, ended))


LIMITS = (("session", 34, timedelta(hours=2, minutes=10)), ("week", 61, timedelta(days=2, hours=5)))  # as read now: resets in
PEAKS = (60, 74, 52, 81, 45, 92, 97, 58, 70, 39)  # how full each five hours was at its end, back from the one now


def made_up_limits(now: datetime | None = None) -> None:
    """Four days of plan-limit readings, as the dashboard would have taken them: the week
    fills during working hours, the five-hour session limit rises and resets, once nearly full. This morning, from
    nine to five hours ago, it was signed in with the work account: those readings are that one's.
    The last is a few minutes old and says what is read now (LIMITS), whatever the time is; early or late in the day
    the working hours are as if it were 17:00."""
    from . import accounts, usage

    now = (now or datetime.now()).replace(second=0, microsecond=0)
    work, own = _account(WORK), _account(ACCOUNT).key
    accounts.remember(work, (now - timedelta(hours=5)).isoformat(timespec="seconds"))
    (_, _, session_left), (_, week_now, week_left) = LIMITS
    behind = timedelta() if 11 <= now.hour < 20 else timedelta(hours=now.hour - 17, minutes=now.minute)
    five = timedelta(hours=5)
    taken = [now - timedelta(minutes=30 * step) for step in range(4 * 48, 0, -1)]
    taken = [at for at in taken if 8 <= (at - behind).hour < 20 and not five <= now - at <= timedelta(hours=9)]

    def read(moment: datetime, of: datetime, week: float) -> None:
        """A reading taken at this moment, what it says as of then."""
        back, over = divmod(now + session_left - of, five)  # which five hours it is in, and how long before their end
        session = PEAKS[back % len(PEAKS)] * (1 - over / five)
        usage.record([usage.Limit("session", round(session), of + over, ""),
                      usage.Limit("week", round(week), now + week_left, "")], now=moment, account=own)

    for n, moment in enumerate(taken):  # the dashboard was closed at night; on the work account this morning
        read(moment, moment, 18 + (week_now - 18) * n / len(taken))
    for hours in range(9, 4, -1):
        moment = now - timedelta(hours=hours)
        usage.record([usage.Limit("session", 4 + (9 - hours) * 2, now - timedelta(hours=4), ""),
                      usage.Limit("week", 43 + 9 - hours, now + timedelta(days=4), "")], now=moment, account=work.key)
    read(now - timedelta(minutes=3), now, week_now)


TEAM = [  # (member, focus, live state, context tokens)
    ("lead", "plans the work, hands it out and checks it", "busy", 182_000),
    ("api", "Stripe endpoints and webhooks", "busy", 154_000),
    ("ui", "the checkout screens", "idle", 96_000),
    ("tests", "end-to-end tests of the flow", "blocked", 238_000),  # near its 300k cap: amber
]
TALK = [  # (minutes ago, sender, receiver, summary)
    (14, "lead", "api", "Add POST /checkout and the Stripe webhook; tell me the payload shape"),
    (13, "lead", "ui", "Build the checkout form; take the payload shape from api"),
    (13, "lead", "tests", "Write the e2e test for a successful payment"),
    (9, "api", "ui", "Payload: {cart_id, email, return_url}; errors come back as 422 with field names"),
    (6, "ui", "lead", "Form done in src/checkout/Form.tsx, wired to POST /checkout"),
    (3, "tests", "lead", "The webhook test needs a Stripe test key: can the user add one?"),
]


def build_team(home: Path):
    """A made-up team at work, "shop": each member's transcript with the messages between them,
    saved as tabmancer's team. Returns the team and its members' live states."""
    from . import teams

    folder = f"{ROOT}{os.sep}shop"  # only named: nothing is read from it
    team = teams.new_team("shop", folder, "Add Stripe checkout with an end-to-end test",
                          [teams.Member(m, f) for m, f, _, _ in TEAM[1:]])
    # Made before its members' sessions began (20 minutes ago): a session older than its team is
    # not its member (teams.since_made), and the demo showed no team at all.
    team.created = (datetime.now().astimezone() - timedelta(minutes=30)).isoformat(timespec="seconds")
    teams.save({"shop": team})
    project = home / "projects" / "shop"
    project.mkdir(parents=True, exist_ok=True)
    live = []
    for name, _, state, used in TEAM:
        sid = f"shop-{name}-id"
        records = [{"type": "user", "cwd": folder, "entrypoint": "cli", "timestamp": _ago(20),
                    "message": {"content": "Add Stripe checkout" if name == "lead" else f"work on {name}"}},
                   {"type": "custom-title", "customTitle": f"shop-{name}"},
                   {"type": "assistant", "cwd": folder, "timestamp": _ago(19.8), "effort": "xhigh" if name == "lead" else "high",
                    "message": {"model": "claude-opus-5-6" if name == "lead" else "claude-sonnet-5-6",
                                "content": [{"type": "text", "text": "On it."}],
                                "usage": {"input_tokens": 2, "cache_creation_input_tokens": 1000,
                                          "cache_read_input_tokens": used - 1002, "output_tokens": 300}}}]
        said = []
        for n, (minutes, sender, receiver, summary) in enumerate(TALK):
            if sender == name:
                said.append({"type": "assistant", "cwd": folder, "timestamp": _ago(minutes), "message": {
                    "id": f"msg_{sid}_{minutes}", "content": [{"type": "tool_use", "id": f"{sid}-said-{n}", "name": "SendMessage", "input": {
                        "to": f"shop-{receiver}", "message": summary, "summary": summary}}]}})
            if receiver == name:
                said.append({"type": "user", "isMeta": True, "timestamp": _ago(minutes - 0.5),
                                "origin": {"kind": "peer", "name": f"shop-{sender}", "body": summary},
                                "message": {"content": summary}})
        records += sorted([*said, *hour(sid)], key=lambda r: r["timestamp"])
        (project / f"{sid}.jsonl").write_text("".join(json.dumps(r, separators=(",", ":")) + "\n" for r in records),
                                              encoding="utf-8")
        live.append({"sessionId": sid, "kind": "interactive", "status": state})
    return team, live


INBOX = [  # what they left you: (minutes ago, session, needs or tells, words, what you did with it: "", read or away)
    (4.5, "api-server", "needs", "Should paid keys get more than 60 requests a minute? For now the limit is the same for all.", ""),
    (6, "shop-tests-id", "needs", ("The webhook test needs a Stripe test key, and I may not make one. Could you add it to the test "
     "settings as STRIPE_TEST_KEY? The other tests go on without it."), ""),
    (7.5, "shop-ui-id", "needs", "Which logo goes on the receipt, the wide one or the round one? The wide one is in until you say.", ""),
    (8, "shop-api-id", "needs", "May I delete the old orders table? Nothing reads it any more, but it cannot be brought back.", ""),
    (9, "shop-lead-id", "needs", ("Three things in the checkout are yours to decide. First, may a guest pay without an account? The form can "
     "do both, and a guest gets the receipt by mail. Second, what happens to a cart when a payment fails: keep it for a day, or empty "
     "it at once? I would keep it. Third, the old order page still has links from the newsletter: shall it stay, or lead to the new "
     "one? Until you say otherwise I build it with guests allowed, the cart kept and the old page left as it is."), ""),
    (12, "cli-tool", "tells", ("list printed the size and the date in the wrong columns. I put them right along the way; a script that reads "
     "them by position may notice."), ""),
    (16, "nightly", "tells", "Yesterday had 412 errors, 380 of them from billing between two and three at night.", "read"),
    (26 * 60, "web-app", "tells", "The login cookie is now set for the whole site, so everyone has to sign in once more.", "away"),
]


def fill_inbox() -> None:
    """The made-up notes, into the inbox of the folder that stands in for tabmancer's."""
    from . import inbox

    titles = {sid: (title, f"{ROOT}{os.sep}{project}") for sid, project, title, *_ in SESSIONS}
    for minutes, sid, kind, words, done in INBOX:
        who, cwd = titles.get(sid) or (sid.split("-")[1], f"{ROOT}{os.sep}shop")
        note = inbox.leave(words, kind, session_id=sid, who=who, team="" if sid in titles else "shop", cwd=cwd,
                           key=f"demo-{sid}", at=time.time() - 60 * minutes)
        if done:
            (inbox.mark_read if done == "read" else inbox.put_away)([note.id])


def _ago(minutes: float) -> str:
    return (datetime.now(timezone.utc) - timedelta(minutes=minutes)).isoformat().replace("+00:00", "Z")


# --- tabmancer --demo ---------------------------------------------------------------------------

NOTE = ("These sessions are made up. Try any key: in the demo nothing opens, no model is asked, and "
        "nothing of yours is read or changed. q quits.")
HELLO = "These sessions are made up: try anything. Press j, or click a face."  # Bit's first words in the window
IMPROVED = ("\nLeave the rest as it is, add a test for it, and run the tests.\n"
            "At the end say what you changed and what is still open.")  # what Improve adds to what was typed
DEMO_ASK = "Ask: Should it be behind a switch at first?"  # what it asks back
NO_MODEL = "No model is asked in the demo: a ready answer stands in for it."
SUMMARY_ANSWER = ("Made up for the demo. For real, Claude Code reads the session and says in a few "
                  "sentences what it was about and where it stopped, on your own plan.")
HANDOVER_ANSWER = ("A made-up handover. For real it holds the goal, the decisions and why, what is done, "
                   "what is open or broken, and the next steps.")
SUGGEST_START = "You set up a team of Claude Code sessions"  # teams.suggestion_prompt's first words
DEMO_LINEUP = ("Team size: 3, because the endpoints, the pages and the tests can each go on at once.\n"
               "api: the endpoints and the data behind them [src/api] @opus @high\n"
               "web: the pages that use them [src/web] @sonnet @high\n"
               "tests: tests for both, end to end [tests] @sonnet @medium")
DEMO_ROUTE = "Pick: sonnet medium 300k\nWhy: a routine change, well defined"  # the router's answer
DEMO_UNIFIED_SINGLE = ("Decision: single\nCLI: claude\nPick: sonnet medium 300k\n"
                       "Why: focused task, faster in one session\n"
                       "Otherwise:\nDecision: new team\nTeam name: pair\nWhy: one builds while the other tests it\n"
                       "build: the change itself @sonnet @medium\ntests: tests for it [tests] @sonnet @medium")
DEMO_UNIFIED_TEAM = ("Decision: new team\nTeam name: checkout-flow\n"
                     "Why: API, UI and tests can proceed in parallel across separate files\n"
                     "lead: plans the work, hands it out and checks it @opus @high\n"
                     "api: checkout endpoints [src/api] @sonnet @medium\n"
                     "ui: payment screens [src/ui] @agy\n"
                     "tests: end-to-end checkout tests [tests] @sonnet @medium\n"
                     "Otherwise:\nDecision: single\nCLI: claude\nPick: opus high 400k\n"
                     "Why: one session keeps the whole checkout in view, slower but simpler to follow")
GIT = {  # project -> (changed, to push): what the sidebar's ± and ↑ show
    "pcb-router": (3, 0), "web-app": (0, 2), "docs-site": (1, 0),
}


def prepare(home: Path) -> list[dict]:
    """Write the made-up sessions, a team, plan limits and a summary under home, which stands in for
    ~/.claude and tabmancer's own folder from now on. Returns what `claude agents --json` would say."""
    from . import summarize
    from .config import write_json

    os.environ["CLAUDE_CONFIG_DIR"] = str(home / "claude")
    os.environ["TABMANCER_CONFIG_DIR"] = str(home / "config")
    os.environ["CODEX_HOME"] = str(home / "codex")  # should Codex be turned on (,): no sessions
    os.environ["TABMANCER_BUS_DIR"] = str(home / "bus")  # its team's messages: never the real buses'
    build_home(home / "claude")
    _, team_live = build_team(home / "claude")
    made_up_limits()
    fill_inbox()
    pcb = next((home / "claude").glob("projects/*/pcb-router.jsonl"))
    summarize._store("pcb-router", {"summary": SUMMARY, "size": pcb.stat().st_size, "model": "haiku"})
    left = time.time() - 18 * 60  # you wrote to them, then you were away till now: Live tells what you missed
    evening = left - 11 * 3600  # and a night before that: what the summary of it tells, by its key. Not by itself: shown
    write_json("hours.json", {"format": 1, "looked": [[left - 3600, left]], "front": [[evening - 3600, evening], [left - 3600, left]], "waits": {}})
    write_json("away.json", {"shown": time.time()})
    live = LIVE + team_live
    for entry in live:  # as the pid files say it: it has stood so since its last word
        said = next((home / "claude").glob(f"projects/*/{entry['sessionId']}.jsonl"), None)
        if said is not None:
            entry["statusUpdatedAt"] = int(said.stat().st_mtime * 1000)
    return live


def stand_ins(home: Path, live: list[dict], tell: Callable[[str], None]) -> list[tuple[object, str, object]]:
    """What the demo puts in place of everything that reaches outside it, as (module, name, value):
    tabs, background sessions, tab focus and closing, toasts, typing into consoles, renames, models,
    plan limits, git, the shutdown log, and saves to your Downloads. tell() says what would have
    happened."""
    from . import (
        actions,
        agy,
        bgjobs,
        browsers,
        card,
        claudeupdate,
        focus,
        gitstate,
        handover,
        improve,
        launch,
        rename,
        report,
        router,
        sessions,
        share,
        shutdowns,
        stats,
        store,
        summarize,
        teams,
        toast,
        typein,
        updates,
        usage,
    )
    try:
        from . import app as app_module  # the terminal dashboard's own copies, where it is installed
        from . import teamview
    except ImportError as error:  # no Textual, or the dashboard's modules gone (`from . import` names the package)
        if not ((error.name or "").startswith("textual")
                or error.name in (__package__, f"{__package__}.app", f"{__package__}.teamview")):
            raise
        app_module = teamview = None  # a core install (the desktop window's demo): no dashboard copies
    from .launch import shell_line

    def opened(launches: list, *_window) -> list[str]:
        first = launches[0]
        if first.options[:2] == ("auth", "login"):  # A: its command is long, and says nothing to who reads it
            tell("Nothing opens in the demo. For real, a new tab opens with Claude Code's own sign-in, and its page in the browser you picked.")
            return []
        line = re.sub(r""" --[\w-]+[ =]('[^']*'|"[^"]*"|\S+)""",  # a file in the demo's own folder says nothing, nor does an id
                      lambda option: "" if home.name in option[0] or "--session-id" in option[0] else option[0], shell_line(first))
        if first.directory != first.cwd:  # its made-up folder is on no machine: the line went to your home
            line = line.replace(first.directory, first.cwd or "~", 1)  # where it would be, never your own
        line = line if len(line) <= 160 else line[:159] + "…"
        more = f" (and {len(launches) - 1} more)" if len(launches) > 1 else ""
        tell(f"Nothing opens in the demo. For real, a new tab would run: {line}{more}")
        return []

    def would_close(members: dict) -> tuple[str, str]:
        """x twice on a team, as close_tabs says what it did: which tabs would have closed (none does)."""
        names = list(members)
        tabs = names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"
        said = (f"Nothing closes in the demo. For real, the tab{'s' if len(names) != 1 else ''} of {tabs} would "
                "close, as on /exit; the sessions stay.")
        return said, "information"

    def refused(what: str) -> Callable:
        def refuse(*args, **kwargs):
            raise OSError(f"Nothing {what} in the demo.")
        return refuse

    def no_handover(session):
        raise handover.HandoverError("In the demo no session is resumed to write its handover.")

    def answer(prompt: str, model: str, timeout: float = 180, effort: str = "") -> str:
        if prompt.startswith(report.INSTRUCTIONS):
            return DEMO_REPORT
        if prompt.startswith(SUGGEST_START):  # the new-team dialog's Ctrl+R
            tell(NO_MODEL)
            return DEMO_LINEUP
        if prompt.startswith(improve.BETTER_START):  # the New window's Improve (improve.better)
            tell(NO_MODEL)
            text = re.findall(r"<(goal|message)>\n(.*)\n</\1>", prompt, re.DOTALL)[-1][1]
            return f"<better>\n{text}\n</better>" if IMPROVED in text else f"<better>\n{text}{IMPROVED}\n</better>\n{DEMO_ASK}"
        if typed := re.search(r"<(goal|message)>\n(.*)\n</\1>\Z", prompt, re.DOTALL):
            tell(NO_MODEL)  # Improve (improve.goal_prompt, session_prompt: there each line stays one)
            more = IMPROVED if typed[1] == "goal" else IMPROVED.replace("\n", " ")
            return "\n".join(line + more for line in ([typed[2]] if typed[1] == "goal" else typed[2].splitlines()) if line.strip())
        if prompt.startswith(router.PROMPT_START):  # the new-session dialog's router
            tell(NO_MODEL)
            return DEMO_ROUTE
        from . import unirouter
        if prompt.startswith(unirouter.PROMPT_START):  # the unified desktop dialog's Ctrl+R
            tell(NO_MODEL)
            task = prompt.split("<task>", 1)[-1].split("</task>", 1)[0].replace(IMPROVED, "")
            return DEMO_UNIFIED_TEAM if "checkout" in task.lower() or len(task.split()) >= 20 else DEMO_UNIFIED_SINGLE
        return HANDOVER_ANSWER if prompt.startswith(handover.INSTRUCTIONS) else SUMMARY_ANSWER

    def git(folder: str):
        changed, ahead = GIT.get(Path(folder).name, (0, 0))
        return gitstate.GitState(branch="main", changed=changed, ahead=ahead, upstream=True)

    def pid_files() -> list[dict]:
        """Claude Code's pid files, as the quick polls read them: the open sessions `claude agents` lists, but
        the background ones (they have none). Without it a quick poll found every made-up session closed and a
        full one found it open, so what a reader said hung on which it saw first (the team reader on CI)."""
        return [entry for entry in live if entry.get("kind") != "background"]

    # Made-up browser profiles for A: never the viewer's own (their names and Google accounts).
    places = [browsers.Place(browsers.DEFAULT, "default browser"),
              browsers.Place("chrome:Default", "Chrome · Personal", ("chrome",), "you@example.com"),
              browsers.Place("chrome:Profile 1", "Chrome · Work", ("chrome",), "you@work.example.com"),
              browsers.Place("chrome:private", "Chrome · private window", ("chrome", "--incognito"))]
    mine = home / "the demo's own folder"  # so that what is saved says where it went; it goes with the demo
    mine.mkdir(parents=True, exist_ok=True)
    now = datetime.now()
    limits = [usage.Limit(label, percent, now + left, "") for label, percent, left in LIMITS]
    save_report, save_stats = report.save, stats.write_files
    dashboard = [] if app_module is None else [
        (app_module, "recent_shutdowns", lambda: [SHUTDOWN]),
        (app_module, "_registry_sessions", pid_files),
        (app_module, "open_tabs", opened),
        (app_module, "run_in_background", refused("starts in the background")),
        (app_module, "close_tabs", would_close),  # the dashboard's x twice and the team's handover
        (teamview, "close_tabs", would_close),  # the team monitor's x twice
    ]
    return [
        (sessions, "_agents_json", lambda include_finished=False: live),
        # The pid files, wherever they are read by name (handover's and typein's are left: nothing is handed over
        # or typed in the demo, and an open session's handover waits for its pid file to go).
        (sessions, "_registry_sessions", pid_files),
        (store, "_registry_sessions", pid_files),
        (teams, "_registry_sessions", pid_files),
        # The demo has agy members and agy's quota on any machine, agy on its PATH or not.
        (agy, "installed", lambda: True),
        *dashboard,
        (launch, "open_tabs", opened),  # the desktop window's, which looks them up when it opens
        (launch, "run_in_background", refused("starts in the background")),
        (bgjobs, "_run", refused("is stopped or removed")),
        (shutdowns, "recent_shutdowns", lambda limit=30: [SHUTDOWN]),  # the desktop window's, which looks it up
        (focus, "focus_tab", lambda title: False),
        (focus, "close_tab", lambda title: False),
        (teams, "project_files", lambda folder, *_most: ""),  # should there be a folder of that name here: it is not read
        (teams, "repository_root", lambda folder: False),
        (claudeupdate, "installed", lambda: ""),  # a team's settings ask for its version
        (agy, "_captured", lambda argv, timeout, env=None: None),  # no real agy is started for its quota or its models
        (updates, "check_now", lambda *args, **kwargs: (None, None, False)),
        (card, "downloads", lambda: mine),
        (share, "film_refusal", lambda: "No film is made in the demo. For real, it is in your Downloads a minute later."),
        (actions, "close_tabs", would_close),  # the desktop window's x twice, which looks it up when it closes
        (toast, "show", lambda title, body, dashboard: toast.FAILED),
        (typein, "write_keys", lambda pid, text: False),
        (rename, "rename", refused("is renamed")),
        (handover, "write_itself", no_handover),
        (summarize, "ask", answer),
        (usage, "read_usage", lambda: list(limits)),
        (usage, "read_codex", lambda now=None: []),
        (updates, "news", lambda now=None, ask=None: None),  # PyPI is not asked for a newer tabmancer
        (agy, "home", lambda: home / "gemini"),
        (browsers, "places", lambda: list(places)),
        (gitstate, "read", git),
        (report, "save", lambda entry, folder=None: save_report(entry, home)),
        (stats, "write_files", lambda numbers, listed, folder=None: save_stats(numbers, listed, home)),
        # The made-up week is not posted anywhere: the page that would open is only named.
        (share, "open_page", lambda address: tell(f"Nothing opens in the demo. For real, this would: {address[:120]}")),
        (share, "reveal", lambda path: None),
    ]


def made_up(home: Path, live: list[dict], tell: Callable[[str], None], window: bool = False) -> list[tuple[object, str, object]]:
    """All the demo puts in place: what keeps it off the world (stand_ins), and what makes it whole (as_found). In the
    window (window) h only says what it would do; the terminal shows a whole handover, with a ready answer."""
    from . import handoverwords

    there = stand_ins(home, live, tell)
    return [*there, *as_found(home, live, there), *([(handoverwords, "started_note", no_handover)] if window else [])]


def no_handover(session, how: str):
    """Said in place of "Closing it; ...": nothing comes after it (front.hand_over)."""
    from . import actions
    from .sessions import Exit

    closes = "closes this one and " if session.exit is Exit.RUNNING else ""
    return actions.Told(f"Nothing is handed over in the demo. For real, this {closes}opens a fresh session that starts from "
                        f"the handover of {session.project}.", seconds=10)


def as_found(home: Path, live: list[dict], there: list[tuple[object, str, object]]) -> list[tuple[object, str, object]]:
    """What else the demo itself puts in place, over stand_ins (there), which the tests of the real window use too: its tabs
    are found, its projects are there to start in, a team started comes up, nothing opened is waited for, and who works goes
    on working."""
    from . import actions, alerts, launch, openings, teambus, teams, workspaces
    from .sessions import folder_key

    folders = {folder_key(f"{ROOT}{os.sep}{name}") for name in ("shop", *(project for _, project, *_ in SESSIONS))}

    def to_the_front(session) -> actions.Note:
        """Enter, j or a click on an open one, as if its tab was found."""
        who = session.title if session.title.startswith(f"{session.project}-") else session.project  # a member by its own name
        return actions.Note(f"Nothing opens in the demo. For real, this brings the tab of {who} to the front.", seconds=8)

    def tell_lead(team, members, note: str, done: str) -> actions.Told:
        """A team changed: what its lead would hear, and nothing on the viewer's clipboard."""
        return actions.Told(f"{done} For real, {'the team' if team.lead is None else 'its lead'} is told so.", seconds=8)

    said_to_open, read_presence = next(value for _, name, value in there if name == "open_tabs"), teambus.read_presence
    up: dict[str, dict[str, dict]] = {}  # the members of other CLIs that came up, by team: their runner says they are there

    def comes_up(launches: list, *window) -> list[str]:
        """A team's fresh members show open and idle at the next reading: else they stood at "opening" for good. So does a
        closed session taken up again, and is brought back in Space (desktop.raisedesk)."""
        left, saved = said_to_open(launches, *window), teams.load()
        for one in launches:
            if actions.resumes(one) and one.cli == "claude" and all(entry["sessionId"] != one.session_id for entry in live):
                live.append({"sessionId": one.session_id, "kind": "interactive", "status": "idle",
                             "statusUpdatedAt": int(time.time() * 1000)})  # one taken up again is there too
                continue
            of, _, name = one.title.partition(": ")
            team = saved.get(of) if one.mode is launch.Mode.NEW else None
            member = next((m for m in team.members if m.name == name), None) if team is not None else None
            if team is None or member is None:
                continue
            if member.cli != "claude":
                up.setdefault(of, {})[name] = {"member": name, "runner_alive": True, "listening": False}
                continue
            sid, when = f"{team.session_name(member)}-{len(live)}", _ago(0)
            records = [user("Your part is in your role.") | {"cwd": one.cwd, "timestamp": when},
                       {"type": "custom-title", "customTitle": team.session_name(member)},
                       reply("Ready. In the demo nobody works here.") | {"cwd": one.cwd, "timestamp": when}]
            folder = home / "claude" / "projects" / of
            folder.mkdir(parents=True, exist_ok=True)
            (folder / f"{sid}.jsonl").write_text("".join(json.dumps(record) + "\n" for record in records), encoding="utf-8")
            live.append({"sessionId": sid, "kind": "interactive", "status": "idle", "statusUpdatedAt": int(time.time() * 1000)})
        return left

    def at_work(read: Callable[..., list[dict]]) -> Callable[..., list[dict]]:
        """The open sessions as read gives them, and those at work have just written something (an empty line: a transcript
        is read again once it grows): nobody writes in the demo, and left open for five minutes one stood there as 'working ·
        quiet', as if stuck."""
        def reads(*args, **kwargs) -> list[dict]:
            entries, now = read(*args, **kwargs), time.time()
            for sid in [entry["sessionId"] for entry in entries if entry.get("status") == "busy"]:
                for path in (home / "claude").glob(f"projects/*/{sid}.jsonl"):
                    try:
                        if now - path.stat().st_mtime > WRITES_EVERY:
                            with path.open("a", encoding="utf-8", newline="\n") as transcript:
                                transcript.write("\n")
                    except OSError:
                        pass  # the demo is closing, or another reader has it: the next reading does it
            return entries
        return reads

    return [
        *((module, name, comes_up) for module, name, _ in there if name == "open_tabs"),
        *((module, name, at_work(read)) for module, name, read in there if name in ("_agents_json", "_registry_sessions")),
        (teambus, "read_presence", lambda team: read_presence(team) | up.get(team, {})),
        (actions, "go_to_tab", to_the_front),
        (actions, "tell_lead", tell_lead),
        # Nothing opened, so nothing is opening, nor did it fail to come up.
        (actions, "came_up_missing", lambda ids, came_up, sessions: None),
        (alerts, "came_up_missing", lambda ids, came_up, sessions: None),
        (openings, "still_opening", lambda opening, now: set()),
        (workspaces, "is_folder", lambda path: folder_key(str(path)) in folders),  # its own projects, and none of yours
    ]


def picker(days: float = 14):
    """The dashboard, saying all along that it is the demo; its told() is for stand_ins(). Not tell(),
    which is the dashboard's own: the engine tells it an alerts.Event, said as outside the demo."""
    from . import app as app_module
    from .app import SessionPicker
    from .widgets import TopBar

    class Demo(SessionPicker):
        def on_mount(self) -> None:
            self.query_one(TopBar).put("brand", "◆ tabmancer demo")  # its width counted, for the accounts
            self.notify(NOTE, title="Demo", timeout=12)

        def open_sessions(self, launches: list) -> None:
            app_module.open_tabs(launches)  # the stand-in, which says what would have opened

        def notify(self, message, *args, **kwargs) -> None:
            if not str(message).startswith("Opened "):  # nothing did: told() said what would have
                super().notify(message, *args, **kwargs)

        def told(self, text: str) -> None:
            try:
                self.call_from_thread(self.notify, text, title="Demo", timeout=10)
            except RuntimeError:  # already on the app's own thread
                self.notify(text, title="Demo", timeout=10)

    return Demo(days=days)


def run(days: float = 14) -> None:
    """The dashboard over the made-up sessions, in a folder of its own that goes when it closes."""
    from . import sixel

    sixel.probe()  # Bit in real pixels where the terminal draws them, as in the dashboard
    home = Path(tempfile.mkdtemp(prefix="tabmancer-demo-"))
    try:
        live = prepare(home)
        demo = picker(days)
        for module, name, value in made_up(home, live, demo.told):
            setattr(module, name, value)
        demo.run()
    finally:
        shutil.rmtree(home, ignore_errors=True)
