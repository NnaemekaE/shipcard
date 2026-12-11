"""Repository hygiene: characters, phrases, and paths that must never appear in a text file.

The phrase lists are salted sha256 hashes of lowercase word n-grams (one to three words),
kept in a local file that is never committed (see `load_hashes`). Commit messages get the
same scan.
"""

from __future__ import annotations

import hashlib
import os
import re
import subprocess
from pathlib import Path

import pytest

from repo_files import REPO, rel, text_files

# Written as escapes so this file passes its own check.
DASHES = ("\u2014", "\u2013")

SALT = "shipcard-hygiene-v1\x1f"

# The hash lists are not committed. They are read from a local file, one hash per line under
# a [banned], [banned_cased], or [banned_keys] header, named by the SHIPCARD_HYGIENE_HASHES
# environment variable or kept at .private/hygiene_hashes.txt (gitignored). Without the file
# the phrase scan has nothing to look for and its test is skipped; the dash, address, and
# path checks always run.
HASHES_ENV = "SHIPCARD_HYGIENE_HASHES"
DEFAULT_HASHES = REPO / ".private" / "hygiene_hashes.txt"
_HEX64 = re.compile(r"[0-9a-f]{64}")


def load_hashes(path: Path | None = None) -> dict[str, frozenset[str]]:
    """The banned, banned_cased, and banned_keys hash sets from the local file, or empty sets."""
    sections: dict[str, set[str]] = {"banned": set(), "banned_cased": set(), "banned_keys": set()}
    if path is None:
        env = os.environ.get(HASHES_ENV)
        path = Path(env) if env else DEFAULT_HASHES
    if path.is_file():
        current: set[str] | None = None
        for raw in path.read_text("utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("[") and line.endswith("]"):
                current = sections.get(line[1:-1].strip().lower())
            elif current is not None and _HEX64.fullmatch(line):
                current.add(line)
    return {name: frozenset(hashes) for name, hashes in sections.items()}


_LISTS = load_hashes()
# Lowercase word n-grams (n = 1 to 3), compared case-insensitively.
BANNED = _LISTS["banned"]
# Single words compared with their case kept (a capitalized name that is also an English word).
BANNED_CASED = _LISTS["banned_cased"]
# Citation-key prefixes ("<prefix>:<digit>" or "<letter><digits>").
BANNED_KEYS = _LISTS["banned_keys"]
# A banned word is allowed only as the first word of this CRM export file-format name.
FORMAT_NAME_TAIL = ("style", "opportunityhistory")
_WORD = re.compile(r"[A-Za-z0-9]+")
_PREFIX_KEY = re.compile(r"\b([a-z]{2,4}):\d")
_LETTER_KEY = re.compile(r"\b([A-Z])\d{1,3}\b")


def _h(s: str) -> str:
    return hashlib.sha256((SALT + s).encode("utf-8")).hexdigest()


def scan(
    text: str,
    banned: frozenset[str] | None = None,
    cased: frozenset[str] | None = None,
    keys: frozenset[str] | None = None,
) -> list[str]:
    """Banned n-grams, cased words, and planning keys found in `text` (as matched words)."""
    banned = BANNED if banned is None else banned
    cased = BANNED_CASED if cased is None else cased
    keys = BANNED_KEYS if keys is None else keys
    words = _WORD.findall(text)
    low = [w.lower() for w in words]
    hits = []
    for i in range(len(words)):
        if _h(words[i]) in cased:
            hits.append(words[i])
        for n in (1, 2, 3):
            if i + n > len(words):
                break
            if _h(" ".join(low[i : i + n])) not in banned:
                continue
            if n == 1 and tuple(low[i + 1 : i + 3]) == FORMAT_NAME_TAIL:
                continue
            hits.append(" ".join(words[i : i + n]))
    for pat in (_PREFIX_KEY, _LETTER_KEY):
        hits += [m.group(0) for m in pat.finditer(text) if _h("key:" + m.group(1)) in keys]
    return hits


def test_files_are_found() -> None:
    names = {rel(p) for p, _ in text_files()}
    assert "README.md" in names
    assert "tests/test_hygiene.py" in names


def test_no_em_or_en_dash() -> None:
    bad = []
    for path, text in text_files():
        for ch in DASHES:
            if ch in text:
                line = text[: text.index(ch)].count("\n") + 1
                bad.append(f"{rel(path)}:{line}: U+{ord(ch):04X}")
    assert not bad, "dash characters found:\n" + "\n".join(bad)


def test_the_scanner_finds_planted_hashes() -> None:
    # Planted hashes of harmless strings; a broken scanner would pass every file silently.
    banned = frozenset({_h("zorblat test phrase")})
    assert len(scan("x. Zorblat test\nphrase, y", banned=banned)) == 1
    assert scan("zorblat test", banned=banned) == []
    assert scan("Canary bird", cased=frozenset({_h("Canary")})) == ["Canary"]
    assert scan("canary bird", cased=frozenset({_h("Canary")})) == []
    assert scan("see zz:3 and Q12", keys=frozenset({_h("key:zz"), _h("key:Q")})) == ["zz:3", "Q12"]


def test_hash_lists_load_from_a_local_file(tmp_path, monkeypatch) -> None:
    canary = _h("zorblat test phrase")
    f = tmp_path / "hashes.txt"
    f.write_text(f"# local, never committed\n[banned]\n{canary}\nnot a hash\n[other]\n", "utf-8")
    assert load_hashes(f) == {
        "banned": {canary},
        "banned_cased": frozenset(),
        "banned_keys": frozenset(),
    }
    assert not any(load_hashes(tmp_path / "missing.txt").values())
    monkeypatch.setenv(HASHES_ENV, str(f))
    assert load_hashes()["banned"] == {canary}


def test_no_hash_list_is_committed() -> None:
    assert not _HEX64.search(Path(__file__).read_text("utf-8"))


def test_no_banned_phrases_or_planning_keys() -> None:
    if not BANNED:
        pytest.skip(f"no local hash lists ({HASHES_ENV} or .private/hygiene_hashes.txt)")
    bad = []
    for path, text in text_files():
        bad += [f"{rel(path)}: {h!r}" for h in scan(text)]
    assert not bad, "banned phrases or planning keys:\n" + "\n".join(bad)


def test_no_personal_addresses() -> None:
    """Only reserved example domains (RFC 2606) may follow an at sign."""
    pattern = re.compile(r"[A-Za-z0-9._%+-]+" + "@" + r"([A-Za-z0-9-]+\.)+[A-Za-z]{2,}")
    reserved = re.compile("@" + r"example\.(?:org|com|net|invalid)\b")
    hits = []
    for path, text in text_files():
        for m in pattern.finditer(text):
            if not reserved.search(m.group(0)):
                hits.append(f"{rel(path)}: {m.group(0)!r}")
    assert not hits, "addresses:\n" + "\n".join(hits)


def test_no_local_absolute_paths() -> None:
    pattern = re.compile(r"(?<![A-Za-z0-9_.])/(?:Users|home|private/var|private/tmp)/[A-Za-z0-9]")
    hits = [f"{rel(p)}: {m.group(0)!r}" for p, t in text_files() for m in pattern.finditer(t)]
    assert not hits, "local paths:\n" + "\n".join(hits)


def test_commit_messages_are_clean() -> None:
    r = subprocess.run(
        ["git", "-C", str(REPO), "log", "--format=%B"], capture_output=True, text=True
    )
    if r.returncode != 0:  # no commits yet
        return
    assert not scan(r.stdout)
    assert not any(ch in r.stdout for ch in DASHES)
