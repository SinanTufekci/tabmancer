"""The banner's Space (scripts/banner_svg.py): the heads and messages of the app, as an SVG's paths."""

import importlib
import os
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

if os.environ.get("TABMANCER_NEEDS_QT"):
    importlib.import_module("PySide6")
else:
    pytest.importorskip("PySide6", reason="the desktop extra is not installed")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
if not (SCRIPTS / "banner_svg.py").exists():
    pytest.skip("the scripts are not here", allow_module_level=True)
sys.path.insert(0, str(SCRIPTS))

import banner_svg as B
from PySide6.QtGui import QColor

from tabmancer.desktop import bitfine as F
from tabmancer.desktop import jobgear
from tabmancer.desktop.pixelpictures import Square

sys.path.remove(str(SCRIPTS))


def test_side_by_side_squares_are_one_and_each_colour_a_path():
    one, two = QColor("#112233"), QColor("#445566")
    made = [Square(1.5, 1.5, 3, one), Square(4.5, 1.5, 3, one), Square(10.5, 1.5, 3, one), Square(1.5, 4.5, 3, two)]
    assert B.squares_of(made) == {"#112233": "M0 0h6v3h-6zm9 0h3v3h-3z", "#445566": "M0 3h3v3h-3z"}


@pytest.mark.parametrize("gear", sorted(jobgear.WEAR))
def test_its_pen_can_draw_what_a_head_wears(gear):
    head = B.replace(B.Head("api", "claude", 0, 0, "working"), lead=False)
    bare = B.pictured(lambda p: B.faces.head(p, B.QPointF(0, 0), 15, "claude", head.tint, "working", own=B.facemarks.Own()))
    worn = B.pictured(lambda p: B.faces.head(p, B.QPointF(0, 0), 15, "claude", head.tint, "working", own=B.facemarks.Own(top=gear)))
    assert len(worn) > len(bare)


@pytest.mark.parametrize(("scene", "drawn"), [(B.SMALL, lambda: B.team(0, 0, 408, 166)), (B.WIDE, lambda: B.two_teams(0, 0, 590, 284))])
def test_every_message_is_through_before_it_begins_anew(scene, drawn):
    whole = ET.fromstring(f"<svg>{drawn()}</svg>")
    ways = [one for one in whole.iter("animate") if one.get("attributeName") == "d"]
    assert len(ways) >= 4 * len(scene.sent)
    for one in ways:
        said, times = one.get("values").split(";"), [float(t) for t in one.get("keyTimes").split(";")]
        assert len(said) == len(times) and times == sorted(times) and times[0] == 0 and said[0] == said[-1] == "M0 0"


@pytest.fixture(scope="module")
def whole(tmp_path_factory):
    """The banner as its script makes it."""
    out = tmp_path_factory.mktemp("banner") / "banner.svg"
    B.main(out)
    return out.read_text(encoding="utf-8")


def test_the_script_makes_the_whole_banner_with_the_robot_of_now(whole):
    drawn = {tone for tone in re.findall(r'(?:fill|stroke)="(#[0-9a-f]{6})"', whole)}
    ET.fromstring(whole)
    assert len(whole) < 1_500_000
    for part, tone in (("cape", F.CAPE), ("its hem", F.HEM), ("staff", F.BONE)):
        assert QColor(*tone).name() in drawn, part
    assert whole.count(f'dur="{B.bit_vectors.FLARES}s"') >= 4  # its staff's flame, flickering


def test_the_banner_in_the_docs_is_the_robot_of_now():
    assert QColor(*F.CAPE).name() in (SCRIPTS.parent / "docs" / "banner.svg").read_text(encoding="utf-8")


def test_drawing_it_as_vectors_leaves_the_windows_own_as_it_was():
    names = [*B.bit_vectors.KEPT, "_stroked"]
    was = [getattr(F, name) for name in names]
    B.bit_vectors.film([B.Seen(F.Fine(), jet=1.0), B.Seen(F.Fine(turn=40.0, ghost=1.0))], 30)
    assert [getattr(F, name) for name in names] == was
