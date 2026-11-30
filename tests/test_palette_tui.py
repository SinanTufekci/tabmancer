"""The terminal dashboard's part of test_palette.py: it needs the terminal extra (skipped without it)."""


import pytest

from tabmancer import config, palette


@pytest.mark.parametrize(("saved", "shown"), [
    (None, palette.DEFAULT_THEME),
    ({"theme": "tabmancer-black-green"}, "tabmancer-black-green"),
    ({"theme": "ccharbor-black-mono"}, "tabmancer-black-mono"),  # saved under an old name
    ({"theme": "antyard-black"}, "tabmancer-black"),
    ({"theme": "textual-dark"}, palette.DEFAULT_THEME),  # an older save named another theme
    ({"theme": 3}, palette.DEFAULT_THEME),
    (["tabmancer-black-green"], palette.DEFAULT_THEME),  # a config.json that is not an object
])
def test_the_saved_theme(saved, shown):
    if saved is not None:
        config.write_json("config.json", saved)
    assert palette.saved_theme() == shown
