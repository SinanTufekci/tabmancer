"""What you answered the sessions, for the space: a question of theirs answered, a permission given or refused.

A session that asked, or needed your OK, at one reading and does not at a later one had something of you, or was
closed, or its question was sent away with Esc. Its own files tell which: the result of the question, written down
within a moment. So nothing is told of one answered before the window opened (it was never seen asking), of one that
was closed, or of a question turned down; and each is told once.

Claude Code writes the answers beside the question's result, and a refusal's own words; Codex the answers as the
call's output, turn_aborted after an Esc; agy 'A1: ...' lines, 'User Skipped' or 'user denied permission'.
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from ..sessions import Exit
from ..store import DashSnapshot

if TYPE_CHECKING:
    from .graphspace import Member

LATE = 20.0  # seconds a result may take to be in its session's file; after them it is not told of
OURS = 5.0  # seconds a reading from before an answer given here may still have the session asking
EARLY = 5.0  # seconds a result may be older than the reading that first saw the question
PARTS = (256 * 1024, 4 * 1024 * 1024)  # bytes read from the end of a file: the more only when the less holds no answer
REFUSED = "The user doesn't want to proceed"  # Claude Code 2.1.36: is_error, and these words
PLAN_OK = "User has approved your plan"
AGY_ANSWER = re.compile(r"^A\d+: (.*)$", re.MULTILINE)
AGY_DONE = re.compile(r"^Completed At: (\S+)", re.MULTILINE)  # a result's own time is when its call began
AGY_SKIPPED, AGY_DENIED = "User Skipped", "user denied permission"
RECOMMENDED = "(Recommended)"


class Said(NamedTuple):
    key: str  # the dot
    kind: str  # "answer", "given" (a permission), "refused"
    words: str = ""  # an answer's, the first one


class Found(NamedTuple):
    """A result in a session's file."""

    kind: str  # "answer", "refused"
    words: str = ""


@dataclass
class Open:
    """What a session had for you."""

    kind: str  # "asks", "needs"
    what: str  # the question's words
    gone: float = 0.0  # since when it is no longer there (epoch seconds; 0: it still is)
    since: float = 0.0  # when it was seen first
    told: float = 0.0  # answered from this window, and shown already: when
    mark: object = None  # since when it had waited then (Member.since): another permission has another
    then: str = "working"  # what it is from then on


class Answers:
    def __init__(self) -> None:
        self.waits: dict[str, Open] = {}  # by session

    def mine(self, session: str, asks: str, now: float | None = None) -> None:
        """Answered from this window: its tick is on its way already, so nothing more is told of it."""
        now = time.time() if now is None else now
        self.waits.setdefault(session, Open("asks", asks, since=now)).told = now

    def mine_permit(self, session: str, mark: object, stops: bool, now: float | None = None) -> None:
        """A permission given or refused from this window. stops: refused without a word, its turn is over."""
        now = time.time() if now is None else now
        self.waits[session] = Open("needs", "", since=now, told=now, mark=mark, then="idle" if stops else "working")

    def shown(self, members: list[Member], now: float | None = None) -> list[Member]:
        """The members as the space has them: one answered here is at work already, though a reading from before the
        answer still has it asking."""
        now, out = time.time() if now is None else now, []
        for m in members:
            wait = self.waits.get(m.session) if m.state in ("asks", "needs") else None
            if (wait is not None and wait.told and (wait.kind, wait.what) == (m.state, m.asks) and now - wait.told < OURS
                    and (wait.kind == "asks" or wait.mark == m.since)):
                m = replace(m, state=wait.then, asks="", activity="")
            out.append(m)
        return out

    def new(self, snap: DashSnapshot, members: list[Member], now: float | None = None) -> list[Said]:
        """What you answered since the last look."""
        now, out, here = time.time() if now is None else now, [], set()
        for m in members:
            if not m.session or not m.live:
                continue
            here.add(m.session)
            asks, wait = m.state in ("asks", "needs"), self.waits.get(m.session)
            if wait is not None and wait.told and asks and now - wait.told >= OURS:
                wait = None  # it asks the same again
                del self.waits[m.session]
            if wait is not None and wait.told and wait.kind == m.state == "needs" and wait.mark != m.since:
                wait = None  # the next one
                del self.waits[m.session]
            if wait is not None and (not asks or (m.state, m.asks) != (wait.kind, wait.what)):
                wait.gone = wait.gone or now
                said = Said(m.key, "") if wait.told else self.said(snap, m, wait, now)
                if said is None and not asks and now - wait.gone < LATE:
                    continue  # not written yet
                del self.waits[m.session]
                if said is not None and said.kind:
                    out.append(said)
            if asks and m.session not in self.waits:
                self.waits[m.session] = Open(m.state, m.asks, since=now)
        for session in set(self.waits) - here:  # closed
            del self.waits[session]
        return out

    @staticmethod
    def said(snap: DashSnapshot, m: Member, wait: Open, now: float) -> Said | None:
        """What came of it; None: not known yet, a kind of "": nothing to tell."""
        session = snap.sessions.get(m.session)
        if session is None or session.exit is not Exit.RUNNING:
            return Said(m.key, "")
        found = result(m.cli, Path(session.path), m.session, wait.since - EARLY, wait.kind)
        if wait.kind == "asks":
            return None if found is None else Said(m.key, "answer", found.words) if found.kind == "answer" else Said(m.key, "")
        if found is not None and found.kind == "refused":
            return Said(m.key, "refused")
        return Said(m.key, "given") if m.state in ("working", "aside", "asks", "needs") else None  # it goes on


def result(cli: str, path: Path, session: str, since: float, kind: str = "asks") -> Found | None:
    """The last result of a question (asks), or a refusal, in a session's file written since then."""
    if cli == "agy":
        from ..agy import transcript_path

        path = transcript_path(session)
    read = {"claude": of_claude, "codex": of_codex, "agy": of_agy}.get(cli)
    if read is None:
        return None
    for much in PARTS:
        records, whole = tail(path, much)
        found = read(records, since)
        if kind == "needs" and found is not None and found.kind != "refused":
            found = None
        if found is not None or whole or (records and (stamp(records[0]) or since) < since):
            return found
    return None


def tail(path: Path, much: int) -> tuple[list[dict], bool]:
    """The records at the end of a .jsonl file, and whether they are all of them."""
    try:
        with path.open("rb") as file:
            size = file.seek(0, 2)
            file.seek(max(0, size - much))
            lines = file.read().split(b"\n")
    except OSError:
        return [], True
    out = []
    for line in lines if size <= much else lines[1:]:
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if isinstance(record, dict):
            out.append(record)
    return out, size <= much


def stamp(record: dict) -> float | None:
    """When a record was written (epoch seconds)."""
    done = AGY_DONE.search(str(record.get("content") or "")[:400]) if "created_at" in record else None
    for said in (done and done.group(1), record.get("timestamp"), record.get("created_at")):
        if isinstance(said, str) and said:
            try:
                return datetime.fromisoformat(re.sub(r"(\.\d{1,6})\d*", r"\1", said).replace("Z", "+00:00")).timestamp()
            except ValueError:
                return None
    return None


def after(records: list[dict], since: float) -> list[dict]:
    """The newest first."""
    return [r for r in reversed(records) if (stamp(r) or 0.0) >= since]


def clean(words: object) -> str:
    return " ".join(str(words or "").replace(RECOMMENDED, "").split())


def of_claude(records: list[dict], since: float) -> Found | None:
    for record in after(records, since):
        if record.get("type") != "user" or record.get("isSidechain"):
            continue
        content = (record.get("message") or {}).get("content")
        for block in content if isinstance(content, list) else []:
            if not isinstance(block, dict) or block.get("type") != "tool_result":
                continue
            said = block.get("content")
            text = said if isinstance(said, str) else " ".join(
                str(part.get("text") or "") for part in said if isinstance(part, dict)) if isinstance(said, list) else ""
            told = record.get("toolUseResult")
            if block.get("is_error"):
                if text.startswith(REFUSED):
                    return Found("refused")
            elif isinstance(told, dict) and "questions" in told and isinstance(told.get("answers"), dict):
                words = next((clean(", ".join(map(str, a)) if isinstance(a, list) else a) for a in told["answers"].values() if a), "")
                return Found("answer", words)
            elif text.startswith(PLAN_OK):
                return Found("answer", "OK")
    return None


def of_codex(records: list[dict], since: float) -> Found | None:
    calls = {str(p.get("call_id")) for r in records if isinstance(p := r.get("payload"), dict)
             and p.get("type") == "function_call" and p.get("name") == "request_user_input"}
    for record in after(records, since):
        payload = record.get("payload")
        if not isinstance(payload, dict):
            continue
        if payload.get("type") == "turn_aborted":
            return Found("refused")
        if payload.get("type") == "function_call_output" and str(payload.get("call_id")) in calls:
            try:
                answers = json.loads(payload.get("output") or "")["answers"]
                given = [clean(", ".join(map(str, one.get("answers") or []))) for one in answers.values()]
            except (TypeError, ValueError, KeyError, AttributeError):
                return Found("refused")  # words that say it was turned down
            return Found("answer", next(filter(None, given), "")) if any(given) else Found("refused")
    return None


def of_agy(records: list[dict], since: float) -> Found | None:
    for record in after(records, since):
        text = str(record.get("content") or "")
        if record.get("type") in ("USER_INPUT", "PLANNER_RESPONSE"):
            continue
        if AGY_DENIED in text[:2000]:
            return Found("refused")
        if given := AGY_ANSWER.findall(text):
            words = [clean(one) for one in given if one.strip() != AGY_SKIPPED]
            return Found("answer", next(filter(None, words), "")) if words else Found("refused")
    return None
