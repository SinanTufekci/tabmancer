"""The terminal dashboard's tests are the *_tui.py files: conftest skips those, and only those, without the terminal
extra. So any test file that imports Textual or one of the terminal dashboard's modules (anywhere in it, a
function's own import too) must be named so, or a core install's run would fail it instead of skipping it."""

from __future__ import annotations

import ast
from pathlib import Path

from test_core_headless import TEXTUAL

TESTS = Path(__file__).parent


def needs_textual(tree: ast.AST) -> bool:
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names = [node.module, *(f"{node.module}.{alias.name}" for alias in node.names)]
        else:
            continue
        for name in names:
            parts = name.split(".")
            if parts[0] == "textual" or (parts[0] == "tabmancer" and len(parts) > 1 and parts[1] in TEXTUAL):
                return True
    return False


def test_what_needs_textual_is_named_tui():
    found = sorted(path.name for path in TESTS.glob("test_*.py")  # what pytest collects (not make_*.py scripts)
                   if not path.name.endswith("_tui.py") and needs_textual(ast.parse(path.read_text(encoding="utf-8"))))
    assert found == [], "rename these *_tui.py, or take the terminal dashboard out of them"


def test_the_check_sees_a_functions_own_import():
    assert needs_textual(ast.parse("def f():\n    from tabmancer.app import SessionPicker\n"))
    assert needs_textual(ast.parse("from tabmancer import teamview\n"))
    assert needs_textual(ast.parse("import textual.widgets\n"))
    assert not needs_textual(ast.parse("from tabmancer import teamwords, viewmodel\n"))
