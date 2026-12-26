"""The accounts the coding CLIs are signed in with, read from their own files, never over the network:
shown in the dashboard's top bar, beside the plan limits they are about.

Claude Code keeps the account in .claude.json, in CLAUDE_CONFIG_DIR when that is set, in your home
folder otherwise: oauthAccount, with its email, its account and organisation ids, and the
organisation's name and plan. /login writes it again, so a switch to another account shows at the next
look. One email can belong to more than one organisation (a personal one and a Team, say): an account
is told apart by its account id and organisation id together (Account.key), the email is what is shown. Codex keeps its sign-in in auth.json under
CODEX_HOME (~/.codex): with ChatGPT, an id token whose middle part says the email and the plan (read
for showing only: nothing is checked or sent); otherwise an API key, which has no account to show.
Antigravity keeps its sign-in in the system's credential store, which tabmancer does not read.
"""

from __future__ import annotations

import base64
import json
import os
import shutil
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from . import codex


@dataclass(frozen=True)
class ClaudeProfile:
    """A configured Claude Code account profile (config.json 'claude_accounts')."""

    name: str
    dir: Path
    color: str = ""
    allowed_folders: tuple[str, ...] = ()


@dataclass(frozen=True)
class Account:
    cli: str      # "claude" or "codex"
    email: str    # what it is signed in as; for an API key, "API key"
    plan: str = ""  # "Max 5x", "Pro", "free"...
    # Claude Code's only, from oauthAccount (all "" when not known, as for Codex):
    account_id: str = ""  # accountUuid
    org_id: str = ""      # organizationUuid
    org_name: str = ""    # organizationName
    org_type: str = ""    # organizationType: "claude_max", "claude_team"...
    profile: str = ""     # configured profile name from claude_accounts (e.g. "Personal", "Work")
    color: str = ""       # optional hex accent color for the profile

    @property
    def key(self) -> str:
        """What tells this account apart: its account and organisation ids, the email when either
        is not known (an account remembered before they were, or Codex's)."""
        return f"{self.account_id}:{self.org_id}" if self.account_id and self.org_id else self.email

    @property
    def personal(self) -> bool:
        """Signed in with a plan of your own (Pro, Max), not as a seat in an organisation's."""
        return bool(self.org_type) and self.org_type not in ORGANISATIONS

    def org_words(self) -> str:
        """The organisation as shown: 'personal' for your own plan's, else its name."""
        return "personal" if self.personal else self.org_name


PLANS = {"claude_max": "Max", "claude_pro": "Pro", "claude_team": "Team", "claude_enterprise": "Enterprise"}
ORGANISATIONS = {"claude_team", "claude_enterprise"}  # seats in an organisation's plan, not your own


def _norm_path(path: str | Path) -> str:
    expanded = os.path.expanduser(os.path.expandvars(str(path)))
    return os.path.normcase(os.path.normpath(os.path.abspath(expanded)))


def claude_profiles() -> list[ClaudeProfile]:
    """Configured Claude Code account profiles from config.json 'claude_accounts' (issue #1).

    Each entry has 'name', 'dir', optional 'color' (or 'colour'), and optional 'allowed_folders'.
    Returns [] when not configured so single-account setups behave identically to before.
    """
    from .config import read_json

    saved = read_json("config.json")
    raw = saved.get("claude_accounts") if isinstance(saved, dict) else None
    if not isinstance(raw, list):
        return []
    out: list[ClaudeProfile] = []
    seen_dirs: set[str] = set()
    for entry in raw:
        if not isinstance(entry, dict):
            continue
        raw_dir = str(entry.get("dir") or "").strip()
        if not raw_dir:
            continue
        folder = Path(os.path.expanduser(os.path.expandvars(raw_dir)))
        norm = _norm_path(folder)
        if norm in seen_dirs:
            continue
        seen_dirs.add(norm)
        name = str(entry.get("name") or "").strip() or folder.name or "Claude"
        color = str(entry.get("color") or entry.get("colour") or "").strip()
        allowed_raw = entry.get("allowed_folders")
        allowed = tuple(str(p).strip() for p in allowed_raw if isinstance(p, str) and p.strip()) \
            if isinstance(allowed_raw, list) else ()
        out.append(ClaudeProfile(name=name, dir=folder, color=color, allowed_folders=allowed))
    return out


def is_usual(folder: str | Path) -> bool:
    """Whether it is the folder Claude Code uses when nothing is said: ~/.claude, or the CLAUDE_CONFIG_DIR tabmancer
    itself runs under. CLAUDE_CONFIG_DIR is never set for it: with it set, Claude Code looks for .claude.json (its MCP
    servers, the folders you trust) in there, not in the home folder where it is."""
    from . import sessions

    return _norm_path(folder) == _norm_path(sessions.claude_dir())


def claude_folders() -> list[ClaudeProfile]:
    """Every Claude Code folder tabmancer goes by once 'claude_accounts' names one ([] before, all as with a single
    account): the usual one first, named or not (name "": its sessions and limits look as they always did), then the
    others. A second account added must never take the sessions of the first out of the list."""
    from . import sessions

    named = claude_profiles()
    if not named:
        return []
    first = next((p for p in named if is_usual(p.dir)), None)
    return [first or ClaudeProfile("", sessions.claude_dir()), *(p for p in named if p is not first)]


def save_claude_profiles(profiles: list[ClaudeProfile]) -> None:
    """Persist configured Claude Code account profiles to config.json 'claude_accounts'."""
    from .config import merge_json

    items = []
    for p in profiles:
        row: dict[str, object] = {"name": p.name, "dir": str(p.dir)}
        if p.color:
            row["color"] = p.color
        if p.allowed_folders:
            row["allowed_folders"] = list(p.allowed_folders)
        items.append(row)
    merge_json("config.json", claude_accounts=items)


def profile_for_name(name: str, profiles: list[ClaudeProfile] | None = None) -> ClaudeProfile | None:
    """Look up a configured Claude profile by name (case-insensitive)."""
    if not name:
        return None
    wanted = name.strip().casefold()
    for p in (claude_profiles() if profiles is None else profiles):
        if p.name.casefold() == wanted:
            return p
    return None


def profile_for_dir(path: str | Path | None, profiles: list[ClaudeProfile] | None = None) -> ClaudeProfile | None:
    """Match a config folder or any file beneath it (e.g. a transcript path) to its ClaudeProfile."""
    if not path:
        return None
    target = _norm_path(path)
    best: tuple[int, ClaudeProfile] | None = None
    for p in (claude_profiles() if profiles is None else profiles):
        base = _norm_path(p.dir)
        prefix = base.rstrip(os.sep) + os.sep
        if (target == base or target.startswith(prefix)) and (best is None or len(base) > best[0]):
            best = (len(base), p)
    return best[1] if best is not None else None


def folder_allowed(profile: ClaudeProfile, cwd: str) -> bool:
    """Whether cwd is permitted by profile.allowed_folders (always True when none are configured)."""
    if not profile.allowed_folders or not cwd:
        return True
    target = _norm_path(cwd)
    for allowed in profile.allowed_folders:
        base = _norm_path(allowed)
        prefix = base.rstrip(os.sep) + os.sep
        if target == base or target.startswith(prefix):
            return True
    return False


def folder_warning(profile: ClaudeProfile, cwd: str) -> str:
    """Warning message if cwd is outside profile.allowed_folders, else ''."""
    if folder_allowed(profile, cwd):
        return ""
    roots = ", ".join(profile.allowed_folders)
    return f"'{cwd}' is outside {profile.name}'s allowed folders ({roots})."


def copy_transcript_to_profile(session_path: Path, target_profile: ClaudeProfile) -> Path:
    """Copy a Claude session transcript (and subagents dir if present) into target_profile's projects dir
    so `claude --resume <id>` can run under CLAUDE_CONFIG_DIR=<target_profile.dir>.

    If source and destination already point to the same file (e.g. shared via NTFS junction or symlink),
    no copy is performed.
    """
    project_slug = session_path.parent.name
    dest_dir = target_profile.dir / "projects" / project_slug
    dest = dest_dir / session_path.name
    if dest.exists():
        try:
            if os.path.samefile(session_path, dest):
                return dest
        except OSError:
            pass
    dest_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(session_path, dest)
    src_sub = session_path.with_suffix("") / "subagents"
    if src_sub.is_dir():
        dst_sub = dest.with_suffix("") / "subagents"
        shutil.copytree(src_sub, dst_sub, dirs_exist_ok=True)
    return dest


def claude_file_for(folder: Path) -> Path:
    """Where a Claude config folder keeps .claude.json: inside the folder when present or for non-default
    CLAUDE_CONFIG_DIR folders, else in the home folder for the default ~/.claude. The usual one's is where Claude
    Code looks with nothing said (claude_file), whatever else lies in the folder."""
    if is_usual(folder):
        return claude_file()
    inside = folder / ".claude.json"
    if inside.is_file():
        return inside
    if _norm_path(folder) == _norm_path(Path.home() / ".claude"):
        return Path.home() / ".claude.json"
    return inside


def claude_file() -> Path:
    """Where Claude Code keeps its settings and account: in CLAUDE_CONFIG_DIR when set (a second
    account's folder, say), and then only there; in the home folder otherwise."""
    folder = os.environ.get("CLAUDE_CONFIG_DIR")
    return Path(folder) / ".claude.json" if folder else Path.home() / ".claude.json"


def claude_for_dir(folder: Path, *, profile_name: str = "", color: str = "") -> Account | None:
    account = _read(claude_file_for(folder)).get("oauthAccount")
    if not isinstance(account, dict) or not account.get("emailAddress"):
        return None
    plan = PLANS.get(str(account.get("organizationType") or ""), "")
    tier = str(account.get("organizationRateLimitTier") or "")
    for size in ("20x", "5x"):  # Max comes in two sizes, said only by the rate limit tier
        if plan == "Max" and tier.endswith(size):
            plan = f"Max {size}"
    return Account("claude", str(account["emailAddress"]), plan,
                   *(str(account.get(name) or "") for name in
                     ("accountUuid", "organizationUuid", "organizationName", "organizationType")),
                   profile=profile_name, color=color)


_read_before: dict[Path, tuple[tuple[int, int], dict]] = {}


def _read(path: Path) -> dict:
    """A JSON file as a dict ({} when it is not one), read again only when it changed: .claude.json
    holds a lot besides the account, and the dashboard looks every few seconds."""
    try:
        stat = path.stat()
        stamp = (stat.st_mtime_ns, stat.st_size)
        if path in _read_before and _read_before[path][0] == stamp:
            return _read_before[path][1]
        found = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    found = found if isinstance(found, dict) else {}
    _read_before[path] = (stamp, found)
    return found


def claude() -> Account | None:
    account = _read(claude_file()).get("oauthAccount")
    if not isinstance(account, dict) or not account.get("emailAddress"):
        return None
    plan = PLANS.get(str(account.get("organizationType") or ""), "")
    tier = str(account.get("organizationRateLimitTier") or "")
    for size in ("20x", "5x"):  # Max comes in two sizes, said only by the rate limit tier
        if plan == "Max" and tier.endswith(size):
            plan = f"Max {size}"
    return Account("claude", str(account["emailAddress"]), plan,
                   *(str(account.get(name) or "") for name in
                     ("accountUuid", "organizationUuid", "organizationName", "organizationType")))


def _claims(token: str) -> dict:
    """The middle part of a JSON web token, as it says it: for showing, nothing is verified."""
    try:
        middle = token.split(".")[1]
        found = json.loads(base64.urlsafe_b64decode(middle + "=" * (-len(middle) % 4)))
    except (IndexError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


_codex_seen: dict[Path, tuple[tuple[int, int], Account | None]] = {}


def _codex_of(auth: dict) -> Account | None:
    """Codex's account out of its auth.json: from the id token's claims (email, plan) only. The access and
    refresh tokens beside it are never looked at."""
    tokens = auth.get("tokens") if isinstance(auth.get("tokens"), dict) else {}
    claims = _claims(str(tokens.get("id_token") or ""))
    if claims.get("email"):
        openai = claims.get("https://api.openai.com/auth")
        plan = str((openai if isinstance(openai, dict) else {}).get("chatgpt_plan_type") or "")
        return Account("codex", str(claims["email"]), plan)
    if auth.get("OPENAI_API_KEY"):
        return Account("codex", "API key")
    return None


def codex_account() -> Account | None:
    """The account Codex is signed in with. auth.json holds Codex's tokens, so unlike .claude.json it is
    not kept in memory as a dict: it is read, the Account (an email and a plan) taken from it, and the rest
    dropped at once; read again only when the file changed."""
    path = codex.home() / "auth.json"
    try:
        stat = path.stat()
        stamp = (stat.st_mtime_ns, stat.st_size)
        if path in _codex_seen and _codex_seen[path][0] == stamp:
            return _codex_seen[path][1]
        auth = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    account = _codex_of(auth) if isinstance(auth, dict) else None
    del auth
    _codex_seen[path] = (stamp, account)
    return account


def signed_in() -> list[Account]:
    """Claude Code's account(s), then Codex's when its sessions are listed (turned on with ,)."""
    from . import clis

    profiles = claude_folders()
    if profiles:
        found: list[Account | None] = [
            claude_for_dir(p.dir, profile_name=p.name, color=p.color) for p in profiles
        ]
        if not any(found):
            found = [claude()]
    else:
        found = [claude()]
    if "codex" in clis.enabled():
        found.append(codex_account())
    return [account for account in found if account is not None]


# --- the Claude accounts you use (A switches between them) -----------------------------------------
# tabmancer's own file keeps the accounts it has seen Claude Code signed in with, their email, plan,
# account and organisation ids and organisation's name and type, and nothing more (a sign-in itself
# stays Claude Code's: A runs `claude auth login --email`; the file stays on this computer), where each
# one's sign-in page opens (see browsers; by email, as the page is the same for every organisation),
# and on which of them each session stopped at a usage limit: signed in with another since, it can go
# on. A file written before the ids were kept holds emails only: an email's record takes its ids the
# first time that account is seen signed in, and a limit's email reads as the one account it can be.
KNOWN = "accounts.json"
SAVED = ("account_id", "org_id", "org_name", "org_type")  # an account's record: these, when known


def _known_file() -> dict:
    return _readable() or {}


def _readable(tries: int | None = None) -> dict | None:
    """accounts.json as a dict to change and save: {} when there is none yet, None when it is there but
    could not be read or holds no dict (config.merge_json's rule): saved then, it would lose the accounts
    seen, the limits' accounts and where each page opens, so it is left as it is."""
    from .config import config_dir, read_json

    saved = read_json(KNOWN, tries)
    if isinstance(saved, dict):
        return saved
    return None if os.path.lexists(config_dir() / KNOWN) else {}


def _save_known(change: Callable[[dict], bool], tries: int | None = None) -> bool:
    """accounts.json read, changed and written back by one process at a time (config.locked: the dashboard's
    notes and A's ←/→, in a window or the terminal, would each write back its own read and lose the other's
    change); change edits the saved dict and says whether it changed anything. False when it was not kept:
    the lock still held by another process after tries (config.Busy: refused as an unreadable file is), the
    file there but unreadable (left as it is), or not written (a read-only config folder). tries:
    config.UI_TRIES on a UI thread (None: BUSY_TRIES)."""
    from .config import locked, write_json

    saved = _readable(tries)
    if saved is None:
        return False
    if not change(saved):
        return True  # as it was: no lock taken, as the dashboard's poll asks every few seconds
    try:
        with locked(KNOWN, tries):
            saved = _readable(tries)  # again, in the lock: a change another process made meanwhile is kept
            if saved is None:
                return False
            if change(saved):
                write_json(KNOWN, saved, indent=2)
    except OSError:  # config.Busy, the lock not got, among them
        return False
    return True


def _record(account: Account, when: str) -> dict:
    """An account as accounts.json keeps it: the ids only when known."""
    return {"email": account.email, "plan": account.plan,
            **{name: getattr(account, name) for name in SAVED if getattr(account, name)}, "seen": when}


def _account(entry: dict) -> Account:
    return Account("claude", str(entry["email"]), str(entry.get("plan") or ""),
                   *(str(entry.get(name) or "") for name in SAVED))


def _same_stored(saved_account: Account, current: Account) -> bool:
    """Compare only fields persisted in accounts.json (ignoring runtime profile/color metadata)."""
    return (saved_account.cli == current.cli
            and saved_account.email == current.email
            and saved_account.plan == current.plan
            and saved_account.account_id == current.account_id
            and saved_account.org_id == current.org_id
            and saved_account.org_name == current.org_name
            and saved_account.org_type == current.org_type)


def remember(account: Account | None, when: str, tries: int | None = None) -> None:
    """Claude Code's account as it is now, first in the list of those seen (when: an ISO time). Its
    email's record from before the ids were kept is this account's: this one takes its place. Not kept
    (quietly: the next poll tries again) while accounts.json is unreadable or held (_save_known)."""
    if account is None or account.cli != "claude" or "@" not in account.email:
        return

    def change(saved: dict) -> bool:
        seen = [e for e in saved.get("claude", []) if isinstance(e, dict) and e.get("email")]
        if seen and _same_stored(_account(seen[0]), account):
            return False  # as it was: no write every few seconds
        saved["claude"] = [_record(account, when), *(
            e for e in seen if _account(e).key != account.key
            and not (e["email"] == account.email and not _account(e).account_id))]
        return True

    _save_known(change, tries)


def known() -> list[tuple[Account, str]]:
    """The Claude accounts seen signed in, the latest first, each with when it was last seen (ISO)."""
    return [(_account(e), str(e.get("seen") or ""))
            for e in _known_file().get("claude", []) if isinstance(e, dict) and e.get("email")]


def shared_emails() -> set[str]:
    """The emails seen signed in to more than one organisation: shown with the organisation's name."""
    emails = [account.email for account, _ in known()]
    return {email for email in emails if emails.count(email) > 1}


def same(stopped_on: str, account: Account | None) -> bool:
    """Whether a limit's account (a key, or an email kept before the ids were) is this one."""
    return account is not None and stopped_on in (account.key, account.email)


def limited_on() -> dict[str, str]:
    """Session id -> the account (its key) it was signed in with when it stopped at a usage limit.
    An email kept before the ids were reads as the key of the one account seen with that email, and
    stays an email while there is not exactly one."""
    found = _known_file().get("limited", {})
    if not isinstance(found, dict):
        return {}
    keys: dict[str, list[str]] = {}
    for account, _ in known():
        if account.account_id and account.org_id:
            keys.setdefault(account.email, []).append(account.key)
    return {str(k): (keys[str(v)][0] if len(keys.get(str(v), ())) == 1 else str(v)) for k, v in found.items()}


def keep_limited(limited: dict[str, str], tries: int | None = None) -> None:
    """On which account each session stopped at a limit; not kept (quietly) while accounts.json is
    unreadable or held (_save_known)."""

    def change(saved: dict) -> bool:
        if saved.get("limited") == limited:
            return False
        saved["limited"] = limited
        return True

    _save_known(change, tries)


ANY_OTHER = "*"  # opens_in's key for an account not listed yet


def opens_in() -> dict[str, str]:
    """Email (or ANY_OTHER) -> where its sign-in page opens (a browsers.Place id), as picked in A."""
    return _opens_in(_known_file())


def _opens_in(saved: dict) -> dict[str, str]:
    found = saved.get("opens_in", {})
    return {str(k): str(v) for k, v in found.items()} if isinstance(found, dict) else {}


def keep_opens_in(email: str, place: str, tries: int | None = None) -> bool:
    """Where the email's sign-in page opens, kept for next time. False when it could not be: accounts.json
    unreadable or held (left as it is), or not written (_save_known; accountwords.NOT_KEPT says so)."""

    def change(saved: dict) -> bool:
        picked = _opens_in(saved)
        if picked.get(email) == place:
            return False
        saved["opens_in"] = {**picked, email: place}
        return True

    return _save_known(change, tries)


def words(account: Account, room: int, org: bool = False) -> str:
    """The account in at most room cells: the email with its plan; the email whole, without the
    plan (the email tells accounts apart); the email cut in the middle; "" when not even that fits.
    With org (an email signed in to more than one organisation), its organisation after the email,
    which goes after the plan does."""
    plan = f" · {account.plan}" if account.plan else ""
    email = account.email
    where = f" · {account.org_words()}" if org and account.org_words() else ""
    for shown in (email + where + plan, email + where):
        if len(shown) <= room:
            return shown
    if len(email) <= room:
        return email
    name, at, host = email.partition("@")
    keep = room - len(at + host) - 1  # what is left of the name, and its "…"
    if at and keep >= 3:
        return f"{name[:keep]}…{at}{host}"
    return email[:room - 1] + "…" if room >= 8 else ""
