"""The shows of tabmancer Wrapped: as many ways to tell the same week, one in turn (wrapdays.show_of). The window
(desktop/wrapped.py) has the clock, the keys, saving and sharing; a show only draws.

A new one is a name in wrapstory.SHOWS (its place is its turn) and a branch in made(). It tells a week and a month
(story.period), whatever is missing in the story (tests/test_shows_odd.py). One that raises is not shown: the next tells
it instead.

You move it on: a scene plays to its stop and stays there, alive, until a click. So a show has two clocks. `at` is where
the film is: it runs from one stop to the next and stands there. `now` always runs: blinking, hovering, waving go by it.
A show comes to rest softly before a stop and sets off softly after it, wherever `now` is by then."""

from __future__ import annotations

from collections.abc import Callable
from typing import Protocol

from PySide6.QtGui import QPainter

from ...wrapstory import Story

STAGE, POST, TALL = (1280, 720), (1600, 900), (1080, 1920)  # a scene, the wide picture and the tall one


class Show(Protocol):
    """Made once for a story (its places are worked out then), painted for every frame on the window's thread. Every
    paint covers its whole picture and is the same for the same clocks: no state is kept from frame to frame."""

    stops: tuple[float, ...]  # where in the film each scene has said its word; the last is the end

    def __init__(self, story: Story) -> None: ...
    def paint(self, p: QPainter, at: float, now: float) -> None: ...  # STAGE units, the painter already scaled
    def post(self, p: QPainter) -> None: ...  # POST units: the picture to share, no names in it unless story.names
    def tall(self, p: QPainter) -> None: ...  # TALL units
    # A show may have two more: key(name, now), told of Space while a scene plays (Bit's game: it jumps), and
    # ahead(scene), called while the one before it rests, for pictures it wants ready by then.


def made(key: str) -> Callable[[Story], Show]:
    """A show by its key, its module loaded only now."""
    if key == "sky":
        from .sky import Sky as show
    elif key == "game":
        from .game import Game as show
    elif key == "posters":
        from .posters import Posters as show
    elif key == "card":
        from .card import Card as show
    elif key == "paper":
        from .paper import Paper as show
    elif key == "cassette":
        from .cassette import Cassette as show
    elif key == "match":
        from .match import Match as show
    else:
        raise KeyError(key)
    return show
