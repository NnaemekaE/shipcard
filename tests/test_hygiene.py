"""Repository hygiene: characters, phrases, and paths that must never appear in a text file.

The phrase lists are stored only as salted sha256 hashes of lowercase word n-grams (one to
three words), so this file does not spell out what it looks for. Commit messages get the same
scan.
"""

from __future__ import annotations

import hashlib
import re
import subprocess

from repo_files import REPO, rel, text_files

# Written as escapes so this file passes its own check.
DASHES = ("\u2014", "\u2013")

SALT = "shipcard-hygiene-v1\x1f"

# Lowercase word n-grams (n = 1 to 3), compared case-insensitively.
BANNED = frozenset(
    {
    }
)
# Single words compared with their case kept (a capitalized name that is also an English word).
BANNED_CASED = frozenset()
# Citation-key prefixes ("<prefix>:<digit>" or "<letter><digits>").
BANNED_KEYS = frozenset(
    {
    }
)
# A banned word is allowed only as the first word of this CRM export file-format name.
FORMAT_NAME_TAIL = ("style", "opportunityhistory")
_WORD = re.compile(r"[A-Za-z0-9]+")
_PREFIX_KEY = re.compile(r"\b([a-z]{2,4}):\d")
_LETTER_KEY = re.compile(r"\b([A-Z])\d{1,3}\b")


def _h(s: str) -> str:
    return hashlib.sha256((SALT + s).encode("utf-8")).hexdigest()


def scan(text: str) -> list[str]:
    """Banned n-grams, cased words, and planning keys found in `text` (as matched words)."""
    words = _WORD.findall(text)
    low = [w.lower() for w in words]
    hits = []
    for i in range(len(words)):
        if _h(words[i]) in BANNED_CASED:
            hits.append(words[i])
        for n in (1, 2, 3):
            if i + n > len(words):
                break
            if _h(" ".join(low[i : i + n])) not in BANNED:
                continue
            if n == 1 and tuple(low[i + 1 : i + 3]) == FORMAT_NAME_TAIL:
                continue
            hits.append(" ".join(words[i : i + n]))
    for pat in (_PREFIX_KEY, _LETTER_KEY):
        hits += [m.group(0) for m in pat.finditer(text) if _h("key:" + m.group(1)) in BANNED_KEYS]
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


def test_the_scanner_finds_a_planted_phrase() -> None:
    # The canary phrase is in BANNED; a broken scanner would pass every file silently.
    assert len(scan("x. Hygiene canary\nphrase, y")) == 1
    assert scan("hygiene canary") == []


def test_no_banned_phrases_or_planning_keys() -> None:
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
