"""The terminal dashboard's part of test_flights.py: it needs the terminal extra (skipped without it)."""

from __future__ import annotations

from tabmancer import teamtree, teamview
from tabmancer import viewmodel as VM


def test_one_copy_named_where_it_was():
    assert teamtree.lanes_of is VM.lanes_of and teamtree.OTHER == VM.OTHER
    assert teamtree.FLIGHT_SECONDS == teamview.FLIGHT_SECONDS == VM.FLIGHT_SECONDS
