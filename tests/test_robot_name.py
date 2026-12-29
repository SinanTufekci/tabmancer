"""The robot is called Tabmancer: nothing a person reads still calls it Bit. Names in the code (alerts.Bit, bitpet,
config keys) and comments are no words a person reads, nor is what was released under the old name."""

from __future__ import annotations

import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OLD = re.compile(r"\bBit\b")
THEN = "called Bit until 0.8.0"  # where the old name is told on purpose
RENAMED = (0, 9, 0)


def old_name(text: str) -> bool:
    return OLD.search(re.sub(r"was called Bit until\s+0\.8\.0|Bit by Sinan(?: Tüfekci)?|" + THEN, "", text)) is not None


def said_in_code(path: Path) -> list[str]:
    """The strings of a module that are no docstrings; a style sheet's comments are left out."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    docs = {id(node.value) for node in ast.walk(tree) if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)}
    return [f"{path.name}:{node.lineno}: {node.value[:80]!r}" for node in ast.walk(tree)
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docs
            and old_name(re.sub(r"/\*.*?\*/", "", node.value, flags=re.DOTALL))]


def test_nothing_the_program_says_calls_the_robot_bit():
    modules = sorted((ROOT / "src" / "tabmancer").rglob("*.py"))
    assert len(modules) > 100
    assert [found for path in modules for found in said_in_code(path)] == []


def test_nothing_new_in_the_window_news_calls_it_bit():
    version, said = (), []
    for line in (ROOT / "src" / "tabmancer" / "whatsnew.md").read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            version = tuple(int(part) for part in line[3:].strip().split("."))
        elif version >= RENAMED and old_name(line):
            said.append(line)
    assert said == []


def test_nor_do_the_documents_the_licences_and_the_installer():
    pages = [ROOT / "README.md", ROOT / "NOTICE", ROOT / "LICENSE-ROBOT", ROOT / "docs" / "banner.svg",
             ROOT / "packaging" / "windows" / "setup.nsi", *sorted((ROOT / "docs").glob("*.md"))]
    assert [f"{path.name}:{n}" for path in pages for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
            if old_name(line)] == []


def test_the_two_looks_have_their_own_licences():
    def words(name):
        return " ".join((ROOT / name).read_text(encoding="utf-8").split())

    first, now, notice = words("LICENSE-BIT"), words("LICENSE-ROBOT"), words("NOTICE")
    assert "first look only" in first and "are not under this licence: see LICENSE-ROBOT" in first
    assert "Attribution 4.0 International" in first
    assert "All rights reserved" in now and "not under the Apache License, and not under CC BY 4.0" in now
    drawn = ["src/tabmancer/desktop/bitfine.py", "src/tabmancer/bithead.py", "src/tabmancer/icons/"]
    for path in drawn:
        assert (ROOT / path).exists() and path in now and path in notice
    for path in drawn[:2]:
        assert "LICENSE-ROBOT" in (ROOT / path).read_text(encoding="utf-8").split('"""')[0]
    project = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert "LicenseRef-Tabmancer-Robot" in project and '"LICENSE-ROBOT"' in project
