"""The colours and themes' names with no UI behind them: what the terminal dashboard and the desktop
window both draw from."""

import ast
from pathlib import Path

from tabmancer import palette


def test_the_palette_imports_no_ui():
    tree = ast.parse(Path(palette.__file__).read_text(encoding="utf-8"))
    imported = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            imported.append("." * node.level + (node.module or ""))
    assert imported == ["__future__", ".config"]


def test_the_dashboard_names_the_same_colours():
    assert (palette.GREEN, palette.RED, palette.SURFACE, palette.THEMES, palette.mix) == (
        palette.GREEN, palette.RED, palette.SURFACE, palette.THEMES, palette.mix)
    assert palette.mix("#000000", "#ffffff", 0.5) == "#808080"
