"""Prompt templates loaded from markdown files in this package."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

_DIR = Path(__file__).parent


@lru_cache(maxsize=None)
def load(name: str) -> str:
    """Return the prompt template `name` (file `<name>.md`)."""
    path = _DIR / f"{name}.md"
    if not path.exists():
        raise FileNotFoundError(f"prompt template not found: {path}")
    return path.read_text()


def available() -> list[str]:
    return sorted(p.stem for p in _DIR.glob("*.md"))
