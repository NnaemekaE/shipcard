"""RESULTS.md and the README results block: identical, provenance-stamped, current."""

from __future__ import annotations

import re

from runner.paths import REPO
from runner.results import END, START, extract_block


def _read(name: str) -> str:
    return (REPO / name).read_text("utf-8")


def test_readme_block_is_byte_identical_to_results() -> None:
    readme, results = _read("README.md"), _read("RESULTS.md")
    assert readme.count(START) == readme.count(END) == 1
    assert results.count(START) == results.count(END) == 1
    block = extract_block(results)
    assert block is not None and extract_block(readme) == block


def test_results_has_provenance() -> None:
    text = _read("RESULTS.md")
    prov = text[text.index("<!-- provenance:start -->") : text.index("<!-- provenance:end -->")]
    assert "- Command: `make results`" in prov
    assert re.search(r"- Git SHA of the code: [0-9a-f]{40}", prov)
    assert re.search(r"- Seeds: sampler \d+ \(k = 5\); seller-event stream \d+", prov)
    assert re.search(r"- Generated \(UTC\): \d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", prov)
    for tool in ("python 3.12", "uv ", "rustc ", "cargo ", "pandas ", "shipcard-gate "):
        assert tool in prov, tool
    assert text.index("<!-- provenance:end -->") < text.index(START)


def test_block_has_no_estimates() -> None:
    block = extract_block(_read("RESULTS.md")) or ""
    assert "MEASURED" in block and "SYNTHETIC" in block
    assert "pending run" in block
    for word in ("estimate", "approximately", "roughly", "expected to"):
        assert word not in block.lower(), word


def test_readme_opens_with_the_decision_then_the_card() -> None:
    readme = _read("README.md")
    heads = [h for h in readme.splitlines() if h.startswith("## ")]
    assert readme.splitlines()[2].startswith("**The decision this supports")
    assert heads[0].startswith("## The 2-minute artifact")
    assert heads.index("## Results") < heads.index("## Method")
    block = extract_block(readme) or ""
    assert block.lstrip().startswith(START) and "**Verdict: " in block.split("\n")[2]
    assert "reports/card_v1_v2.md" in readme.split("## What is real")[0]


def test_changed_paths_keeps_the_first_path_whole(tmp_path) -> None:
    """A porcelain line starts with a space for a modified file; stripping it would turn
    "RESULTS.md" into "ESULTS.md" and count the file as an unexpected change."""
    import subprocess

    from runner.results import changed_paths, porcelain_paths

    assert porcelain_paths(" M RESULTS.md\n M README.md\n?? x/new.txt\n") == {
        "RESULTS.md",
        "README.md",
        "x/new.txt",
    }
    subprocess.run(["git", "-C", str(tmp_path), "init", "-q"], check=True)
    assert changed_paths(tmp_path) == set()
    (tmp_path / "RESULTS.md").write_text("x\n")
    (tmp_path / "new.txt").write_text("y\n")
    assert changed_paths(tmp_path) == {"RESULTS.md", "new.txt"}
