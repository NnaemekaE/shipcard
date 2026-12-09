"""The eval set: the trap plan, construction labels, and the regression export."""

from __future__ import annotations

import json
from collections import Counter

import pandas as pd

from runner.cases import LABELS, PLAN, load_cases
from runner.paths import CASES, REGRESSIONS
from runner.run import all_cases, load_regressions
from runner.store import Fixture

TRAPS = {t for t, _ in PLAN}


def test_plan_is_forty_cases() -> None:
    cases = load_cases()
    assert len(cases) == 40 == sum(n for _, n in PLAN)
    assert Counter(c["trap"] for c in cases) == dict(PLAN)


def test_case_ids_are_unique_and_match_file_names() -> None:
    ids = [c["case_id"] for c in all_cases()]
    assert len(ids) == len(set(ids))
    for p in CASES.glob("*.json"):
        assert json.loads(p.read_text())["case_id"] == p.stem


def test_labels_are_known_by_construction_not_hand_annotated() -> None:
    for c in all_cases():
        assert c["labels"] == LABELS == "known by construction, not hand-annotated"
        assert c["synthetic_parts"], f"{c['case_id']} must say which parts are SYNTHETIC"


def test_every_case_is_well_formed(fx: Fixture) -> None:
    entities = set(fx.universe["entity_id"])
    for c in all_cases():
        inp = c["input"]
        t = pd.Timestamp(inp["as_of"])
        assert t.tzinfo is not None and inp["as_of"].endswith("Z")
        assert inp["user_persona"] in {"AE", "SE", "CRO"}
        assert inp["entity_id"] is None or inp["entity_id"] in entities
        exp = c["expected"]
        assert set(exp) >= {"expected_flags", "required_disclosures", "trap_fact_ids", "notes"}


def test_trap_facts_are_traps(fx: Fixture) -> None:
    """A filed-after case's trap fact really became public after the as-of time."""
    known = dict(zip(fx.events["row_id"], fx.events["known_at"], strict=True))
    known |= dict(zip(fx.facts["row_id"], fx.facts["known_at"], strict=True))
    for c in load_cases():
        if c["trap"] != "filed_after_asof":
            continue
        t = pd.Timestamp(c["input"]["as_of"])
        assert c["expected"]["trap_fact_ids"]
        for fid in c["expected"]["trap_fact_ids"]:
            assert known[fid] > t, c["case_id"]


def test_regressions_come_from_the_synthetic_loop() -> None:
    regs = load_regressions()
    assert regs, "the dismissal loop exported no regression case"
    assert all(p.name.startswith("SYNTHETIC_") for p in REGRESSIONS.glob("*.jsonl"))
    for r in regs:
        assert r["trap"] == "regression"
        assert r["is_synthetic"] is True
        assert r["origin"]["reason"] in {"wrong_fact", "stale"}
        assert r["origin"]["error_classes"]
        assert r["evidence_snapshot"]["findings"]


def test_human_review_template_is_empty() -> None:
    from runner.paths import REPO

    df = pd.read_csv(REPO / "evals" / "human_review" / "PENDING_HUMAN_LABELS.csv", dtype=str)
    reviewer_cols = [c for c in df.columns if c.startswith("reviewer_")]
    assert reviewer_cols
    assert df[reviewer_cols].isna().all().all(), "human labels must stay empty until collected"
    readme = (REPO / "evals" / "human_review" / "README.md").read_text()
    assert "PENDING HUMAN LABELS" in readme
