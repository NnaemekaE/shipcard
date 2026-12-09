"""Every relative link in the README, the rendered cards, and the docs points at a file."""

from __future__ import annotations

import re
from pathlib import Path

from runner.paths import REPO

MD_LINK = re.compile(r"\]\(([^)\s]+)\)")
HTML_LINK = re.compile(r'(?:href|src)="([^"]+)"')
PAGES = [
    "README.md",
    "STANDARD_v0.1.md",
    "RESULTS.md",
    "reports/card_v1_v2.md",
    "site/card_v1_v2.html",
    "site/index.html",
    "workflows/exec_prep/CARD.md",
    "docs/VERIFICATION.md",
    "docs/TRAP_TAXONOMY.md",
]


def _targets(page: Path) -> list[str]:
    text = page.read_text("utf-8")
    pattern = HTML_LINK if page.suffix == ".html" else MD_LINK
    return [t for t in pattern.findall(text) if not re.match(r"[a-z]+:", t) and t[0] != "#"]


def test_relative_links_resolve() -> None:
    dead = []
    for rel in PAGES:
        page = REPO / rel
        for target in _targets(page):
            path = (page.parent / target.split("#")[0]).resolve()
            if not path.exists():
                dead.append(f"{rel} -> {target}")
    assert not dead, dead


def test_the_card_links_its_attachments() -> None:
    md = (REPO / "reports" / "card_v1_v2.md").read_text("utf-8")
    html = (REPO / "site" / "card_v1_v2.html").read_text("utf-8")
    for doc in ("STANDARD_v0.1.md", "docs/adr/001-blocking-vs-advisory.md", "RESULTS.md"):
        assert f"../{doc}" in md and f"../{doc}" in html, doc
    assert "(card_v1_v2.json)" in md and 'href="../reports/card_v1_v2.json"' in html
