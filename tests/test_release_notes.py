"""The notes a release shows on GitHub (scripts/release_notes.py)."""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).parents[1]
spec = importlib.util.spec_from_file_location("release_notes", ROOT / "scripts" / "release_notes.py")
release_notes = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release_notes)

LOG = """# Changelog

## 0.4.0

**First.** One
paragraph.

- **A point.** It goes
  on here.
- Another

### Space

```
kept
  as it is
```

## 0.3.5

- Old
"""


def test_a_paragraph_and_a_point_are_one_line_each_and_code_stays_as_it_is():
    assert release_notes.notes(LOG, "0.4.0") == (
        "**First.** One paragraph.\n\n- **A point.** It goes on here.\n- Another\n\n### Space\n\n```\nkept\n  as it is\n```")
    assert release_notes.notes(LOG, "0.3.5") == "- Old"
    assert release_notes.notes(LOG, "0.3") == ""


def test_no_word_of_the_changelog_is_lost():
    log = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    for version in ("0.3.5", "0.3.0"):
        part = log.split(f"\n## {version}\n", 1)[1].split("\n## ", 1)[0]
        assert release_notes.notes(log, version).split() == part.split()
