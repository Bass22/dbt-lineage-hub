from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DENYLIST = ROOT / "private" / "denylist.txt"
SKIPPED_DIRS = {
    "private",
    ".git",
    ".venv",
    "__pycache__",
    ".mypy_cache",
    ".ruff_cache",
    ".pytest_cache",
}


def _tracked_files() -> list[Path]:
    return sorted(
        path
        for path in ROOT.rglob("*")
        if path.is_file() and not SKIPPED_DIRS.intersection(path.relative_to(ROOT).parts)
    )


@pytest.mark.skipif(not DENYLIST.exists(), reason="private/denylist.txt is absent")
def test_no_denylisted_term_anywhere_in_the_repository() -> None:
    terms = [t.strip().lower() for t in DENYLIST.read_text("utf-8").splitlines() if t.strip()]
    leaks = []
    for path in _tracked_files():
        try:
            text = path.read_text("utf-8").lower()
        except UnicodeDecodeError:
            continue
        # Report the term number, not the term, so a failing log leaks nothing.
        leaks += [
            f"{path.relative_to(ROOT)}: denylist line {i}"
            for i, t in enumerate(terms, 1)
            if t in text
        ]

    assert leaks == []
