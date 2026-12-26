"""Model, effort and context: the --model, --effort and --autocompact a Claude Code session starts with.

Claude Code keeps a resumed session on the model it ran on, but not on its effort: a resume starts
at your default effort again (checked with 2.1.317: a haiku session started at low came back at
medium). So when tabmancer opens a fresh session with an effort of its own, it gives the session
its id (--session-id) and keeps the pick here under that id, and whenever tabmancer resumes or
forks that session it passes the effort again.

The context cap is kept the same way, as a resume forgets it too (checked with 2.1.319: a session
started with --autocompact 300k came back at a 1M window). It is the most conversation a session
keeps before Claude Code compacts it into a summary (it compacts some 33k before the cap). Every
reply reads the whole conversation again, so a long one is where most of a plan's limit goes;
tabmancer starts its sessions with a cap (300k unless you change it) and says where one is set.

An advisor (--advisor) is a stronger model the session consults at the turns that matter: before
it settles on an approach, when an error keeps coming back, before it says it is done. Given as a
flag it holds for that session only (checked with 2.1.322: /advisor would save it for every session
in your settings, the flag does not), so it is kept here too and given again on resume. Each time
it is asked, the advisor reads the whole conversation, uncached: on a long session that is the
costly part.

Nothing is passed for a model or an effort not picked: the session runs on your own settings.
"""

from __future__ import annotations

import os
import re
import threading
import uuid
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import datetime

from .config import Busy, config_dir, kept_json, locked, read_json, write_json
from .launch import Launch, Mode

FILE = "picks.json"
KEEP = 2000  # picks remembered; the oldest go first
DEFAULT = "your default"
EFFORTS = ("low", "medium", "high", "xhigh", "max")
MODELS = ("opus", "sonnet", "haiku", "fable")  # Claude Code's aliases for the latest of each
CAPS = ("200k", "300k", "400k", "600k")  # context caps to pick from (Claude Code takes 100k to 1M)
NO_CAP = "auto"  # no cap: Claude Code's own window (its word for it, as in --autocompact auto)
CAP_KEY = "context_cap"  # in config.json: the cap a new session starts with, or "auto"
DEFAULT_CAP = "300k"
CAP_ROOM = 50_000  # a session resumed under a cap of its own has this much room below it at least
CAP_WORDS = {
    "200k": "compacts sooner: small, contained tasks",
    "300k": "room for most work, at a fraction of a long session's cost",
    "400k": "more of the work kept word for word",
    "600k": "wide work: much of a large codebase in view at once",
    NO_CAP: "Claude Code's own: the model's whole window (1M for most), compacted near its end",
}
OWN_CAP = "a cap of its own, set before (config.json, or the team's): kept as it is"  # one not among CAPS
NOT_A_CAP = "not a cap Claude Code takes (100k to 1M): it starts with none"
# One line each, said where you pick. Prices are the API's per token; a plan's limits weigh
# the models in much the same order.
MODEL_WORDS = {
    DEFAULT: "whatever your Claude Code settings say",
    "opus": "strong all-round: the usual pick for coding and for a team's lead",
    "sonnet": "about half Opus's price: routine coding, tests, docs",
    "haiku": "a fraction of the price: quick look-ups, small edits, summaries",
    "fable": "the most capable, twice Opus's price (the same for re-reading the conversation): the hardest problems",
}
EFFORT_WORDS = {
    DEFAULT: "whatever your Claude Code settings say",
    "low": "short and quick: simple, well-defined tasks",
    "medium": "lighter on your limit: routine work",
    "high": "a good balance for most work",
    "xhigh": "thorough: coding and long, many-step work",
    "max": "as deep as it goes: when being right matters more than the cost",
}
ADVISORS = ("opus", "fable")  # who can advise: a model at least as strong as the session's
NO_ADVISOR = "none"
RANKS = {"haiku": 0, "sonnet": 1, "opus": 2, "fable": 3}
FAMILY = re.compile(r"(haiku|sonnet|opus|fable)", re.IGNORECASE)
ADVISOR_WORDS = {
    NO_ADVISOR: "the session works on its own",
    "opus": "the session asks Opus at the turns that matter; each ask reads the whole conversation again",
    "fable": "the session asks Fable at the turns that matter; each ask reads the whole conversation again "
             "at Fable's price, uncached: for a session that stays small",
}
# "tests: checks it @sonnet @high"; one with a full stop after it is a word of the sentence: "asks @admin."
TAG = re.compile(r"(?:^|\s)@([A-Za-z0-9](?:[\w.\-\[\]]*[\w\-\[\]])?)\s*$")


@dataclass(frozen=True)
class Pick:
    model: str = ""   # an alias such as sonnet, or a full name; empty: your default
    effort: str = ""  # one of EFFORTS; empty: your default
    cap: str = ""     # the context cap, such as 300k, or NO_CAP; empty: not decided (default_cap())
    advisor: str = ""  # --advisor: one of ADVISORS; empty: none

    def __bool__(self) -> bool:
        return bool(self.model or self.effort or self.cap or self.advisor)

    def flags(self) -> tuple[str, ...]:
        return (*(("--model", self.model) if self.model else ()), *(("--effort", self.effort) if self.effort else ()),
                *cap_flags(self.cap), *(("--advisor", self.advisor) if self.advisor else ()))

    def words(self) -> str:
        """'sonnet · high', 'sonnet', 'high effort', or '' when nothing was picked."""
        if self.model and self.effort:
            return f"{self.model} · {self.effort}"
        return self.model or (f"{self.effort} effort" if self.effort else "")

    def short(self) -> str:
        """For a narrow place such as a team card: 'sonnet/high'."""
        return f"{self.model}/{self.effort}" if self.model and self.effort else self.words()


def split(text: str) -> tuple[str, Pick]:
    """The @words at the end of a line taken off it: an effort level is the effort, any other word
    the model. "api: endpoints @sonnet @high" -> ("api: endpoints", Pick("sonnet", "high"))."""
    model = effort = ""
    while found := TAG.search(text):
        word = found[1]
        if word.lower() in EFFORTS:
            effort = effort or word.lower()
        else:
            model = model or word
        text = text[:found.start()]
    return text, Pick(model, effort)


def tags(pick: Pick) -> str:
    """The pick as it is written at the end of a line: ' @sonnet @high'."""
    return "".join(f" @{word}" for word in (pick.model, pick.effort) if word)


# --- the advisor ---------------------------------------------------------------------------------

def family(model: str) -> str:
    """opus, sonnet, haiku or fable, from an alias or a full name; empty for anything else."""
    found = FAMILY.search(model or "")
    return found[1].lower() if found else ""


def advisor_ok(model: str, advisor: str) -> bool:
    """Whether Claude Code takes this advisor for a session on this model: one at least as strong
    (a Fable session takes only Fable). With the model left to your settings, it is not known here."""
    if not advisor:
        return True
    have, want = family(model), family(advisor)
    return bool(want) and (not have or RANKS[want] >= RANKS[have])


# --- the context cap -----------------------------------------------------------------------------

CAP_WORD = re.compile(r"^(\d+(?:\.\d+)?)\s*([km]?)$", re.IGNORECASE)


def cap_tokens(cap: str) -> int:
    """'300k' -> 300000, '1m' -> 1000000, '200' -> 200000 (Claude Code's shorthand); 0 for no cap
    or a word that is none, or one outside the 100k to 1M Claude Code takes."""
    found = CAP_WORD.match(cap.strip()) if cap else None
    if not found:
        return 0
    number, unit = float(found[1]), found[2].lower()
    tokens = int(number * (1_000_000 if unit == "m" else 1000 if unit == "k" or number < 1000 else 1))
    return tokens if 100_000 <= tokens <= 1_000_000 else 0


def cap_flags(cap: str) -> tuple[str, ...]:
    """--autocompact for a cap; nothing for NO_CAP or none decided."""
    return ("--autocompact", cap) if cap_tokens(cap) else ()


def cap_words(cap: str) -> str:
    """What a cap does, said where it is picked: its CAP_WORDS line; for one not among CAPS (a 500k from
    config.json, or a team's), that it is its own and kept."""
    if cap in CAP_WORDS:
        return CAP_WORDS[cap]
    return OWN_CAP if cap_tokens(cap) else NOT_A_CAP


def choices(words: Iterable[str], value: str) -> list[str]:
    """The words a choice offers while it holds value: a value given that is not among them (a 500k cap
    from config.json, a team's cap of its own) is offered too, first, so it shows and stays picked. A
    choice that took its first word instead would save that one, unasked. No value: the words as they are."""
    listed = list(words)
    return [value, *listed] if value and value not in listed else listed


def default_cap() -> str:
    """The cap a new session starts with: TABMANCER_CONTEXT_CAP, else the one in config.json, else
    300k. "auto" (or "off") there leaves Claude Code's own window."""
    saved = read_json("config.json")
    chosen = os.environ.get("TABMANCER_CONTEXT_CAP") or (saved.get(CAP_KEY) if isinstance(saved, dict) else None)
    word = str(chosen or DEFAULT_CAP).strip().lower()
    if word in (NO_CAP, "off", "none", "0"):
        return NO_CAP
    return word if cap_tokens(word) else DEFAULT_CAP


def decided(pick: Pick) -> Pick:
    """The pick with its cap decided: the default where none was picked."""
    return pick if pick.cap else replace(pick, cap=default_cap())


def model_name(model: str) -> str:
    """A model's full name as people say it: claude-opus-5-5 -> Opus 5.5; an alias stays as it is."""
    if not model or model.startswith("<"):  # <synthetic>: Claude Code's own records, no model
        return ""
    parts = model.removeprefix("claude-").split("[")[0].split("-")
    if len(parts) < 2 or not parts[0].isalpha():
        return model
    numbers = [p for p in parts[1:] if p.isdigit() and len(p) < 4]  # a date suffix is left out
    return f"{parts[0].capitalize()} {'.'.join(numbers)}".strip()


# --- what was picked, by session id ------------------------------------------------------------

_cache: tuple[tuple, dict[str, dict]] | None = None  # (the file, its time and size), what it held


def _stamp() -> tuple | None:
    path = config_dir() / FILE
    try:
        found = path.stat()
    except OSError:
        return None
    return str(path), found.st_mtime_ns, found.st_size


def _load() -> dict[str, dict]:
    """The picks, read again only when the file changed: the dashboard asks on every cursor move.
    Writes in quick succession can leave the time as it was (seen on Windows), so remember() keeps
    the cache itself and the size is in the stamp too."""
    global _cache
    stamp = _stamp()
    if stamp is None:
        return {}
    if _cache is not None and _cache[0] == stamp:
        return _cache[1]
    found = _kept()
    if found is None:  # held, say: what was known, and read again the next time
        return _cache[1] if _cache is not None and _cache[0][0] == stamp[0] else {}
    _cache = (stamp, found)
    return found


def _kept() -> dict[str, dict] | None:
    """The picks in the file; None when it is there but could not be read: not to be written over."""
    data = kept_json(FILE, aside=True)
    if data is None:
        return None
    picks = data.get("picks")
    return {str(k): v for k, v in picks.items() if isinstance(v, dict)} if isinstance(picks, dict) else {}


_this_thread = threading.local()  # .found: the picks as read_once found them


@contextmanager
def read_once() -> Iterator[None]:
    """The file looked at once for all that is asked in here, by this thread: for a list with a row a session."""
    before = getattr(_this_thread, "found", None)
    _this_thread.found = _load()
    try:
        yield
    finally:
        _this_thread.found = before


def remember(session_id: str, pick: Pick) -> None:
    """Kept for when it is opened again; not, where the file cannot be read or had now: the others' picks are in it."""
    try:
        with locked(FILE):
            _remember(session_id, pick)
    except Busy:
        pass


def _remember(session_id: str, pick: Pick) -> None:
    picks = _kept()
    if picks is None:
        return
    picks[session_id] = {"model": pick.model, "effort": pick.effort, "cap": pick.cap,
                         **({"advisor": pick.advisor} if pick.advisor else {}),
                         "at": datetime.now().isoformat(timespec="seconds")}
    if len(picks) > KEEP:
        picks = dict(sorted(picks.items(), key=lambda item: str(item[1].get("at", "")))[-KEEP:])
    write_json(FILE, {"picks": picks}, indent=1)
    global _cache
    stamp = _stamp()
    _cache = (stamp, picks) if stamp is not None else None


def recall(session_id: str, picks: dict[str, dict] | None = None) -> Pick:
    """What a session was opened with by tabmancer; an empty Pick for any other session."""
    if picks is None:
        picks = getattr(_this_thread, "found", None)
    found = (_load() if picks is None else picks).get(session_id) or {}
    effort, cap = str(found.get("effort") or ""), str(found.get("cap") or "")
    advisor = str(found.get("advisor") or "")
    return Pick(str(found.get("model") or ""), effort if effort in EFFORTS else "",
                cap if cap == NO_CAP or cap_tokens(cap) else "", advisor if family(advisor) else "")


def cap_of(session_id: str, picks: dict[str, dict] | None = None) -> int:
    """The cap a session was last opened with by tabmancer, in tokens; 0 for none."""
    return cap_tokens(recall(session_id, picks).cap)


# --- launches ------------------------------------------------------------------------------------

def fresh(launch: Launch, pick: Pick) -> Launch:
    """A new Claude Code session with this pick, its cap decided (default_cap() where none was
    picked): it gets its id from tabmancer, so the pick can be given back when it is resumed.
    A new agy session gets the model agy.resolve() gives for the pick's: the chain's by quota,
    never a Claude one, and no effort (the chain's ids carry theirs). Other CLIs go as they are."""
    if launch.cli == "agy" and launch.mode is Mode.NEW:
        from . import agy

        return replace(launch, model=agy.resolve(pick.model)[0], effort="")
    if launch.cli != "claude" or launch.mode is not Mode.NEW:
        return launch
    pick = decided(pick)
    if not (pick.model or pick.effort or pick.advisor) and pick.cap == NO_CAP == default_cap():
        return launch  # nothing of its own: a resume gives it nothing either
    new_id = str(uuid.uuid4())
    remember(new_id, pick)
    return replace(launch, model=pick.model, effort=pick.effort, cap=pick.cap, advisor=pick.advisor, new_id=new_id)


def resumed(launch: Launch, picks: dict[str, dict] | None = None, context: int = 0) -> Launch:
    """A resume or fork of a session tabmancer opened with an effort or a cap: those again (Claude
    Code keeps the model by itself). A team member's own flags already say theirs. A session never
    opened with a cap (one from before caps, or opened elsewhere) gets the default one only while
    its context (tokens) is well under it, so that nothing is compacted the moment it opens; one
    past it goes on as it was, and the dashboard suggests handing it over instead."""
    if launch.cli != "claude" or launch.mode not in (Mode.RESUME, Mode.AUTO, Mode.FORK):
        return launch
    known = recall(launch.session_id, picks)
    effort = launch.effort or ("" if "--effort" in launch.options else known.effort)
    advisor = launch.advisor or ("" if "--advisor" in launch.options else known.advisor)
    cap = launch.cap or ("" if "--autocompact" in launch.options else known.cap)
    if not cap and "--autocompact" not in launch.options:
        default = default_cap()
        cap = default if cap_tokens(default) and context < cap_tokens(default) - CAP_ROOM else ""
    if (effort, cap, advisor) == (launch.effort, launch.cap, launch.advisor):
        return launch
    return replace(launch, effort=effort, cap=cap, advisor=advisor)


def note_opened(launches: list[Launch]) -> None:
    """Called as launches open: a resumed session's cap kept under its id, so it gets the same cap
    when it is resumed again (it may have grown past the point where a new one is given)."""
    found = _load()
    for launch in launches:
        if launch.cli != "claude" or launch.mode not in (Mode.RESUME, Mode.AUTO) or not launch.cap:
            continue
        known = recall(launch.session_id, found)
        if known.cap != launch.cap:
            remember(launch.session_id, replace(known, effort=known.effort or launch.effort, cap=launch.cap))
            found = _load()
