"""Helpers shared by the tests: the repository's text files, as git sees them."""

from __future__ import annotations

import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
BINARY_SUFFIXES = {".parquet", ".png", ".jpg", ".jpeg", ".gif", ".ico", ".pdf", ".zip"}


def repo_files() -> list[Path]:
    """Tracked files plus untracked files that are not ignored (so the check also runs
    before a file is first committed)."""
    out = subprocess.run(
        ["git", "-C", str(REPO), "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
        capture_output=True,
        check=True,
    ).stdout.decode("utf-8")
    paths = sorted({p for p in out.split("\0") if p})
    return [REPO / p for p in paths if (REPO / p).is_file()]


def text_files() -> list[tuple[Path, str]]:
    """Every repository file that decodes as UTF-8 text and is not a known binary format."""
    out = []
    for p in repo_files():
        if p.suffix.lower() in BINARY_SUFFIXES:
            continue
        data = p.read_bytes()
        if b"\0" in data:
            continue
        try:
            out.append((p, data.decode("utf-8")))
        except UnicodeDecodeError:
            continue
    return out


def rel(p: Path) -> str:
    return p.relative_to(REPO).as_posix()
