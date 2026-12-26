"""What Bit speaks of, as you ticked it in its own menu ("bit_speech" in config.json: what is off; all of it is on unless
turned off). No drawing here. What is off is not said, in the window or by the clock; the marks elsewhere (heads, Up next,
the tray) go on. What answers something you just did, a limit reached and what went wrong are always said."""

from __future__ import annotations

from .. import alerts
from ..config import change_json, read_json

SETTING = "bit_speech"
NEEDS, DONE, TIPS, TALK, CLOCK = "needs", "done", "tips", "talk", "taskbar"
WORDS = {NEEDS: "Sessions that need you", DONE: "Sessions that are done", TIPS: "Tips", TALK: "Small talk",
         CLOCK: "Speaks at the taskbar too"}  # its menu, in this order
KINDS = {alerts.NEEDS_YOU: NEEDS, alerts.DONE: DONE, alerts.CROWDED: TIPS, alerts.IDLE: TIPS, alerts.WRAPPED: TIPS,
         alerts.NEWER: TIPS}  # the events that can be off; the others are always said

QUIET, NEWS, LONG = 3.0, 7.0, 14.0  # seconds: the least anything stands, the least news does, the most
STARTS, A_LETTER = 2.2, 0.05  # seconds to look up at it, and to read a letter


def offs() -> frozenset[str]:
    """What is off."""
    saved = read_json("config.json")
    held = saved.get(SETTING) if isinstance(saved, dict) else None
    return frozenset(kind for kind in WORDS if isinstance(held, dict) and held.get(kind) is False)


def says(kind: str) -> bool:
    """Whether this may be said; "": always."""
    return not kind or kind not in offs()


def set_says(kind: str, on: bool) -> bool:
    """False: it could not be saved, and is as it was."""
    def change(saved: dict) -> None:
        held = saved.get(SETTING)
        kept = {k: v for k, v in held.items() if k in WORDS and v is False} if isinstance(held, dict) else {}
        kept.pop(kind, None)
        if not on:
            kept[kind] = False
        if kept:
            saved[SETTING] = kept
        else:
            saved.pop(SETTING, None)

    return change_json("config.json", change)


def lasts(words: str, news: bool = False, least: float = 0.0) -> float:
    """How long words stand: as long as they take to read. news: of somebody, or a warning; least: not less than this."""
    return max(NEWS if news else QUIET, least, min(LONG, STARTS + A_LETTER * len(words)))
