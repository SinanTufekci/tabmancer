"""The last hour of the open sessions (lasthour)."""

from hourworld import the_hour

from tabmancer import lasthour as LH


def test_the_made_up_hour_keeps_the_rules_of_the_shape():
    for minutes in (15, 60, 600):
        hour = the_hour(1_000_000.0, minutes)
        for lane in hour.lanes.values():
            assert all(s.state in LH.STATES and (s.end is None or s.start < s.end) for s in lane.stretches)
            assert all(a.end is not None and a.end <= b.start for a, b in zip(lane.stretches, lane.stretches[1:], strict=False))
            assert all(s.end is None or s.end > hour.start for s in lane.stretches)
        assert list(hour.said) == sorted(hour.said, key=lambda s: s.at)
        assert all({s.sender, s.receiver} <= set(hour.lanes) for s in hour.said)
    assert the_hour(5e5) == the_hour(5e5)
