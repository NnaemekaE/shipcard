"""The Rust gate as a black box: the committed card, a SHIP case, exit codes, kappa."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import yaml

from runner.imports import load
from runner.paths import GATE, REPO, REPORTS, SITE

BIN = GATE / "target" / "release" / "shipcard-gate"
CARD = REPO / "workflows" / "exec_prep" / "card.yaml"
INDEX = REPO / "data" / "fixture" / "fact_index.jsonl"


def _bin() -> Path:
    assert BIN.exists(), "build the gate first: make gate-build (make pipeline does it)"
    return BIN


def _gate(tmp: Path, baseline: str, candidate: str, *extra: str) -> subprocess.CompletedProcess:
    judges = REPO / load("accepted_judges").path
    args = [
        str(_bin()), "gate", "--card", str(CARD), "--index", str(INDEX),
        "--cases", str(REPO / "evals" / "cases"),
        "--regressions", str(REPO / "evals" / "regressions"),
        "--judges", str(judges),
        "--baseline", str(REPO / "runs" / "reference" / f"{baseline}.jsonl"),
        "--candidate", str(REPO / "runs" / "reference" / f"{candidate}.jsonl"),
        "--out-json", str(tmp / "card.json"), "--out-md", str(tmp / "card.md"),
        "--out-html", str(tmp / "card.html"), *extra,
    ]  # fmt: skip
    return subprocess.run(args, capture_output=True, text=True, cwd=REPO)


def test_committed_card_blocks_the_planted_regression() -> None:
    card = json.loads((REPORTS / "card_v1_v2.json").read_text())
    assert card["verdict"] == "BLOCK"
    assert "planted regression" in card["candidate"]["label"].lower()
    blocking = {c["id"] for c in card["criteria"] if c["blocking"]}
    assert blocking == {"D1", "D2", "D3", "D4", "D5", "D6"}
    for c in card["criteria"]:
        if c["blocking"]:
            assert c["baseline"]["value"] == 1.0, f"v1 must pass {c['id']}"
    top = card["top_regression"]
    assert top["trap"] == "departed_executive"
    assert top["evidence"]["source_url"].startswith("https://www.sec.gov/Archives/edgar/data/")
    assert card["newly_failing"] and not card["newly_fixed"]


def test_committed_card_says_how_many_cases_changed_and_why() -> None:
    """The planted bug is one roster bug: the BLOCK comes only from D6:roster cases, and the
    summary states the counts per set and the reason in plain words."""
    card = json.loads((REPORTS / "card_v1_v2.json").read_text())
    classes = {k for d in card["newly_failing"] for k in d["candidate_classes"]}
    assert classes == {"D6:roster"}
    split = {s["name"]: s for s in card["split"]}
    assert set(split) == {"eval set", "regression queue"}
    assert sum(s["newly_failing"] for s in split.values()) == len(card["newly_failing"])
    for name, s in split.items():
        assert f"{s['newly_failing']} of {s['cases']} {name} cases" in card["summary"]
    assert "names an executive who had already left" in card["summary"]
    blocking_miss = [c["id"] for c in card["criteria"] if c["blocking"] and c["status"] == "MISS"]
    assert blocking_miss == ["D6"]
    # The only advisory miss is A2, the same under both versions: the imported backcast labels
    # and the DRAFT v0.1 rules disagree. It is a caveat, never a block reason.
    advisory_miss = [c for c in card["criteria"] if not c["blocking"] and c["status"] == "MISS"]
    assert [c["id"] for c in advisory_miss] == ["A2"]
    a2 = advisory_miss[0]
    assert a2["baseline"]["value"] == a2["candidate"]["value"]
    assert not any("A2" in r for r in card["block_reasons"])
    assert any(c.startswith("A2") for c in card["caveats"])
    n_cases = split["eval set"]["cases"] + split["regression queue"]["cases"]
    d6 = next(c for c in card["criteria"] if c["id"] == "D6")
    assert d6["candidate"]["cases"] == n_cases and d6["candidate"]["traces"] == 5 * n_cases
    assert card["labels"]["gate_numbers"].startswith("SYNTHETIC")
    assert "no model ran" in card["labels"]["briefs"]
    top = card["top_regression"]
    assert all("(SYNTHETIC)" in top["evidence"][k] for k in ("cited_person", "current_person"))


def test_card_page_is_self_contained_and_says_block() -> None:
    html = (SITE / "card_v1_v2.html").read_text()
    assert "BLOCK" in html and "planted regression" in html
    assert "https://www.sec.gov/Archives/edgar/data/" in html
    assert not re.search(r"<script[^>]+src=|<link[^>]+href=\"http", html)
    md = (REPORTS / "card_v1_v2.md").read_text()
    assert "### Verdict: **BLOCK**" in md
    assert "0.8^5 = 0.32768" in md


def test_same_version_ships_with_caveats(tmp_path: Path) -> None:
    r = _gate(tmp_path, "v1", "v1")
    assert r.returncode == 0, r.stderr
    card = json.loads((tmp_path / "card.json").read_text())
    assert card["verdict"] == "SHIP WITH CAVEATS"
    assert not card["block_reasons"]
    assert any("pending" in c for c in card["caveats"])
    assert not card["newly_failing"]


def test_fail_on_block_exit_code(tmp_path: Path) -> None:
    r = _gate(tmp_path, "v1", "v2", "--fail-on-block")
    assert r.returncode == 1
    r = _gate(tmp_path, "v1", "v1", "--fail-on-block")
    assert r.returncode == 0


def test_card_markdown_is_current() -> None:
    r = subprocess.run(
        [str(_bin()), "card", "--card", str(CARD), "--out",
         str(REPO / "workflows" / "exec_prep" / "CARD.md"), "--check"],
        capture_output=True, text=True,
    )  # fmt: skip
    assert r.returncode == 0, r.stderr


def test_workflow_card_has_every_field() -> None:
    card = yaml.safe_load(CARD.read_text())
    for key in (
        "job", "user", "trigger", "inputs", "output_contract", "acceptance_criteria",
        "reliability", "eval_set", "known_limits", "owner", "rollback", "monitoring",
        "generalization", "signoff", "judges", "versions",
    ):  # fmt: skip
        assert card.get(key), key
    assert card["reliability"]["k"] == 5
    for c in card["acceptance_criteria"]:
        assert c["check"] in {"deterministic", "judge", "human"}
        assert isinstance(c["blocking"], bool)


def test_kappa_subcommand(tmp_path: Path) -> None:
    csv = tmp_path / "labels.csv"
    csv.write_text("a,b\n1,1\n0,0\n1,1\n0,1\n")
    r = subprocess.run(
        [str(_bin()), "kappa", "--csv", str(csv), "--a", "a", "--b", "b"],
        capture_output=True, text=True,
    )  # fmt: skip
    assert r.returncode == 0, r.stderr
    assert "0.5" in r.stdout
    assert "95% bootstrap interval" in r.stdout
