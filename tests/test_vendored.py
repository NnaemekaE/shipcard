"""The vendored asofkit copy is byte-identical to the tagged release recorded in VENDORED.md."""

from __future__ import annotations

import hashlib
import re

from repo_files import REPO

VENDOR = REPO / "vendor" / "asofkit"
NOTE = VENDOR / "VENDORED.md"
IGNORED_PARTS = {"__pycache__", ".pytest_cache", ".hypothesis"}
ROW = re.compile(r"^\| `([^`]+)` \| `([0-9a-f]{64})` \|$", re.M)


def _listed() -> dict[str, str]:
    return dict(ROW.findall(NOTE.read_text("utf-8")))


def _on_disk() -> set[str]:
    out = set()
    for p in VENDOR.rglob("*"):
        if not p.is_file() or IGNORED_PARTS & set(p.parts) or p.suffix == ".pyc":
            continue
        rel = p.relative_to(VENDOR).as_posix()
        if rel != "VENDORED.md":
            out.add(rel)
    return out


def test_note_names_source_tag_and_commit() -> None:
    text = NOTE.read_text("utf-8")
    assert "Source repository: backcast" in text
    assert "`asofkit-v0.1.0`" in text
    assert "`ca9af030d4763afa618c1db8c850ea2cb0f08f73`" in text
    assert "unmodified" in text


def test_every_vendored_file_is_listed_and_unchanged() -> None:
    listed = _listed()
    assert len(listed) >= 20
    assert _on_disk() == set(listed), "files were added to or removed from vendor/asofkit"
    changed = [
        rel
        for rel, digest in listed.items()
        if hashlib.sha256((VENDOR / rel).read_bytes()).hexdigest() != digest
    ]
    assert not changed, f"vendored files changed: {changed}"


def test_installed_package_is_the_vendored_source() -> None:
    """uv installs the path dependency; the installed modules equal the vendored files."""
    from pathlib import Path

    import asofkit

    installed = Path(asofkit.__file__).parent
    source = VENDOR / "src" / "asofkit"
    names = sorted(p.name for p in source.glob("*.py"))
    assert names == sorted(p.name for p in installed.glob("*.py"))
    for name in names:
        assert (installed / name).read_bytes() == (source / name).read_bytes(), name
