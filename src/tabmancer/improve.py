"""A first message or a team's goal made clearer before it goes: Ctrl+E in the new-session dialog
and the new-team form.

One call on your plan (Sonnet at a low effort, no tools, no transcript left, see summarize.ask)
rewrites what you wrote so a session can act on it: what is to be done, where, what must hold and
when it is done, as far as your words say so. Nothing is made up, and it stays in your language.
The rewrite replaces the text in its box as an edit of its own, so Ctrl+Z there puts yours back.

In the new-session dialog every line is a session of its own, so a rewrite keeps one line for each
of yours; one that does not is not used.

The desktop's New window asks better() instead: one text, for a session or a team, rewritten by someone who
sees the project's files and its README's start, and at most two questions back on what the text leaves open.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass

from . import summarize, teams

MODEL = os.environ.get("TABMANCER_IMPROVE_MODEL", "sonnet")
EFFORT = "low"
TIMEOUT = 120
MIN_WORDS = 3  # shorter than this says too little to improve on
MAX_CHARS = 12000  # a plan pasted in longer than this is left as it is: cut, its end would be gone from the rewrite
MAX_ASKS = 2
MAX_ASK = 200  # characters of one

RULES = (
    "Rewrite it so that a coding agent can act on it at once: say plainly what is to be done, where (files, "
    "parts, commands named in it), what must hold or stay as it is, and how to tell it is done, but only as far "
    "as the text says or plainly means. Never add requirements, features, tools or steps of your own, and never "
    "guess names that are not there. Keep every detail, path, name, number and quoted text as written. Keep the "
    "language it is written in. Keep it about as short as the work allows: no headings, no preamble, no sign-off. "
    "If it is already clear, change little.")
BETTER_START = "You improve prompts written for a coding agent"  # the demo knows better()'s question by it
BETTER_RULES = (
    "You also see the project's files and the start of its README. Where the text plainly speaks of a part that one of "
    "these files or folders is, name it in the rewrite; when you are not sure which it is, leave the user's word as it "
    "is. Never write the project folder's path: the work starts in it. Never write remarks about the text itself, such "
    "as what it does not say. Loose, spoken or misspelt wording is not clear yet: put it in order, in plain correct "
    "sentences, each matter on its own line where there are several, with what must stay as it is and what is to be "
    "reported said apart. Lists, code and quotes that are there already stay as they are.")
ASK_LINE = re.compile(r"^[\s*_#>-]*ask[\s*_]*:[\s*_]*(.*?)[\s*_]*$", re.IGNORECASE)
NO_ASK = re.compile(r"^\W*(?:none|nothing|no questions?|n/a|yok)?\W*$", re.IGNORECASE)
FENCE = re.compile(r"^```[a-z]*\n(.*)\n```$", re.DOTALL)


class NotImproved(Exception):
    """Why there is no rewrite to use."""


def worth_improving(text: str) -> bool:
    return len(text.split()) >= MIN_WORDS


@dataclass(frozen=True)
class Better:
    """A text rewritten, and what whoever wrote it may want to add: short questions, in the text's language."""

    text: str
    asks: tuple[str, ...] = ()


def _whole(text: str) -> str:
    """The text as it is sent: all of it. The rewrite takes its place, so one sent cut would lose its end."""
    text = text.strip()
    if len(text) > MAX_CHARS:
        raise NotImproved(f"it is longer than {MAX_CHARS:,} characters, more than one rewrite takes: yours stays as it is")
    return text


def session_prompt(message: str, folders: list[str]) -> str:
    """What is asked for the new-session dialog's first message: each line a session's."""
    lines = [line for line in message.splitlines() if line.strip()]
    where = ", ".join(folders) if folders else "(not chosen yet)"
    if len(lines) > 1:
        about = (f"Below are the first messages of {len(lines)} new Claude Code sessions, one line each: each line "
                 "is a session of its own. Rewrite each line on its own. Answer with exactly "
                 f"{len(lines)} lines, in the same order, each one a whole message on a single line (no line "
                 "breaks inside it, no numbering, no blank lines), and nothing else.")
    else:
        about = ("Below is the first message of a new Claude Code session. Answer with the rewritten message on a "
                 "single line (no line breaks), and nothing else.")
    return (f"You improve prompts written for Claude Code, a coding agent, before they are sent. {about}\n\n"
            f"{RULES}\n\nProject folder: {where}\n<message>\n{_whole(message)}\n</message>")


def goal_prompt(goal: str, folder: str) -> str:
    """What is asked for a team's goal: every member gets all of it."""
    return ("You improve prompts written for Claude Code, a coding agent, before they are sent. Below is the goal "
            "of a team of Claude Code sessions working together in one project: each member is given all of it, "
            "with its own part. Answer with the rewritten goal and nothing else; it may take several lines, as "
            "plain text (a short list is fine where the goal has several parts).\n\n"
            f"{RULES}\n\nProject folder: {folder or '(not chosen yet)'}\n<goal>\n{_whole(goal)}\n</goal>")


def better_prompt(text: str, folders: list[str], team: bool = False) -> str:
    """What is asked for the New window's text: one session's first message, or a team's goal."""
    from .unirouter import _folder_context  # here: it imports the forms, which import this

    what, tag = ((("the goal of a team of coding sessions working together in one project: each is given all of it, "
                  "with its own part"), "goal") if team else ("the first message of one new coding session", "message"))
    return (f"{BETTER_START}, before they are sent. Below is {what}.\n\n{RULES} {BETTER_RULES}\n\n"
            f"{_folder_context(folders)}\n<{tag}>\n{_whole(text)}\n</{tag}>\n\n"
            f"Answer in this form and nothing else:\n<better>\nthe rewritten {tag}\n</better>\n"
            "Ask: <only when the work cannot start well without the answer, and neither the text nor the files give it: "
            "one question to the user, in the text's language, at most 15 words; at most two such lines; no such line "
            "when the text is clear enough to begin>")


def read_better(answer: str) -> Better:
    """The answer to better_prompt. NotImproved when it is empty or was cut off before its end."""
    opened, closed = answer.find("<better>"), answer.rfind("</better>")  # the last: the text may name the tag itself
    if opened >= 0 and closed > opened:
        text, rest = answer[opened + len("<better>"):closed].strip(), answer[closed:].splitlines()[1:]
    elif opened >= 0 or closed >= 0:
        raise NotImproved("the answer broke off before its end")
    else:  # no tags: the text itself, its questions on the last lines
        lines, rest = answer.strip().splitlines(), []
        while lines and (not lines[-1].strip() or ASK_LINE.match(lines[-1])):
            rest.insert(0, lines.pop())
        text = tidy("\n".join(lines))
    if not text:
        raise NotImproved("the answer was empty")
    asks = [" ".join(found[1].split()) for found in map(ASK_LINE.match, rest) if found]
    asks = [ask for ask in asks if not NO_ASK.match(ask) and not ask.startswith("<")]
    return Better(text, tuple(teams.cut(ask, MAX_ASK) for ask in dict.fromkeys(asks))[:MAX_ASKS])


def better(text: str, folders: list[str], team: bool = False) -> Better:
    """The text rewritten with the project in view, and what it leaves open. Raises NotImproved (or
    summarize.SummaryError). Blocks for some seconds: never on a UI thread."""
    return read_better(summarize.ask(better_prompt(text, folders, team), MODEL, timeout=TIMEOUT, effort=EFFORT))


def tidy(answer: str) -> str:
    """The answer without a code fence or quotes around it, or a 'Rewritten:' before it."""
    text = answer.strip()
    fenced = FENCE.match(text)
    if fenced:
        text = fenced[1].strip()
    text = re.sub(r"^(?:\*\*)?(?:rewritten|improved)(?: (?:prompt|message|goal))?(?:\*\*)?\s*:(?:\*\*)?\s*", "",
                  text, flags=re.IGNORECASE)
    if len(text) > 1 and text[0] == text[-1] and text[0] in "\"'“”" and text.count(text[0]) == 2:
        text = text[1:-1].strip()
    return text


def improve_message(message: str, folders: list[str]) -> str:
    """The first message rewritten, line for line. Raises NotImproved (or summarize.SummaryError)."""
    lines = [line.strip() for line in message.splitlines() if line.strip()]
    answer = tidy(summarize.ask(session_prompt(message, folders), MODEL, timeout=TIMEOUT, effort=EFFORT))
    got = [line.strip() for line in answer.splitlines() if line.strip()]
    if len(lines) == 1 and got:
        got = [" ".join(got)]  # one session: a rewrite on several lines is still its one message
    if len(got) != len(lines):
        raise NotImproved(f"the rewrite had {len(got)} line{'s' * (len(got) != 1)} for your {len(lines)}: "
                          "each line is a session, so it is not used")
    return "\n".join(got)


def improve_goal(goal: str, folder: str) -> str:
    """The team's goal rewritten. Raises NotImproved (or summarize.SummaryError)."""
    answer = tidy(summarize.ask(goal_prompt(goal, folder), MODEL, timeout=TIMEOUT, effort=EFFORT))
    if not answer:
        raise NotImproved("the answer was empty")
    return answer
