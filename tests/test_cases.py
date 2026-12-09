"""The eval set: the trap plan, construction labels, and the regression export."""

from __future__ import annotations

import json
from collections import Counter

import pandas as pd
import pytest

from runner import cases as cases_mod
from runner.cases import (
    BACKCAST_NS,
    DEAL_FLAG_ORDER,
    LABELS,
    LABELS_BACKCAST,
    PLAN,
    TERRITORY_NS,
    THIN_BADGES,
    THIN_COVERAGE_BELOW,
    _is_thin,
    load_cases,
    select_deal_risk,
    select_thin,
)
from runner.imports import Loaded, load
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
    """Every case says its labels hold by construction; imported deal-risk cases say the
    expected flags are backcast's. No case is built from a FIXTURE stand-in."""
    assert LABELS == "known by construction, not hand-annotated"
    assert LABELS_BACKCAST.startswith(LABELS)
    for c in all_cases():
        deal = c.get("source") == f"IMPORT:{BACKCAST_NS}"
        assert c["labels"] == (LABELS_BACKCAST if deal else LABELS), c["case_id"]
        assert c["synthetic_parts"], f"{c['case_id']} must say which parts are SYNTHETIC"
    assert not any(str(c.get("source", "")).startswith("FIXTURE") for c in all_cases())


def test_imported_cases_are_namespaced_and_never_on_a_fixture_company(fx: Fixture) -> None:
    pseudonyms = set(fx.universe["pseudonym"])
    fixture_ciks = {str(c).zfill(10) for c in fx.universe["cik"]}
    by_source = Counter(c.get("source") for c in load_cases())
    assert by_source[f"IMPORT:{BACKCAST_NS}"] == dict(PLAN)["deal_risk"]
    assert by_source[f"IMPORT:{TERRITORY_NS}"] == dict(PLAN)["thin_coverage"]
    deals = {r["case_id"]: r for r in load("deal_risk_cases").data}
    for c in load_cases():
        src = str(c.get("source", ""))
        if not src.startswith("IMPORT:"):
            continue
        ns = src.split(":", 1)[1]
        acct = c["input"]["account"]
        assert acct.startswith(f"{ns}:") and acct not in pseudonyms, c["case_id"]
        assert ns.replace(":", "_") in c["case_id"], c["case_id"]
        if c["trap"] == "deal_risk":
            assert c["input"]["entity_id"] is None
            producer_id = c["title"].removeprefix(f"Deal-risk case {BACKCAST_NS}:")
            row = deals[producer_id]
            assert str(row["cik"]).zfill(10) not in fixture_ciks
            assert acct == f"{BACKCAST_NS}:{row['account_pseudonym']}"
            assert c["expected"]["expected_flags"] == sorted(row["expected_flags"])
            assert "outcome" not in json.dumps(c["input"]), "the SYNTHETIC outcome is not copied"


def test_imported_selection_is_seeded_and_stratified(fx: Fixture) -> None:
    fixture_ciks = {str(c).zfill(10) for c in fx.universe["cik"]}
    deals = select_deal_risk(list(load("deal_risk_cases").data), fixture_ciks, 4)
    assert len({r["account_pseudonym"] for r in deals}) == 4
    for code, r in zip(DEAL_FLAG_ORDER, deals, strict=True):
        assert code in r["expected_flags"]
    titles = [c["title"] for c in load_cases() if c["trap"] == "deal_risk"]
    assert titles == [f"Deal-risk case {BACKCAST_NS}:{r['case_id']}" for r in deals]
    rows = list(load("thin_coverage_accounts").data)
    thin = select_thin(rows, 4)
    assert all(_is_thin(r) for _, r in thin)
    strata = {(r["resolved_id_type"], r["badge"].lower()) for _, r in thin}
    assert len(strata) == 4, strata
    accounts = [c["input"]["account"] for c in load_cases() if c["trap"] == "thin_coverage"]
    assert accounts == [f"{TERRITORY_NS}:TH-{line:03d}" for line, _ in thin]
    # The raw CRM name may be a real company's name, so it never enters a case.
    by_account = {c["input"]["account"]: c for c in load_cases() if c["trap"] == "thin_coverage"}
    for line, r in thin:
        assert r["raw_name"] not in json.dumps(by_account[f"{TERRITORY_NS}:TH-{line:03d}"])


def test_fixture_stand_ins_no_longer_build_cases(monkeypatch: pytest.MonkeyPatch) -> None:
    def fixture_only(name: str) -> Loaded:
        return Loaded(name, "FIXTURE", [], None, "data/imports/fixtures/x")

    monkeypatch.setattr(cases_mod, "load", fixture_only)
    with pytest.raises(SystemExit, match="make import"):
        cases_mod._imported("deal_risk_cases")


def test_label_rules_are_written_apart_from_the_workflow() -> None:
    """The answer key does not call the workflow's own caveat rule, so a workflow bug cannot
    also write the expected labels; the two copies of the constants must still agree."""
    import ast
    import inspect

    import runner.cases as cases_mod
    from runner import workflow

    tree = ast.parse(inspect.getsource(cases_mod))
    imported = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module}
    assert "runner.workflow" not in imported
    assert set(workflow.THIN_BADGES) == set(THIN_BADGES)
    assert workflow.THIN_COVERAGE_BELOW == THIN_COVERAGE_BELOW
    for cov in (
        None,
        {"resolved_id": None},
        {"resolved_id": "x", "badge": "Verify before quoting", "coverage": 0.9},
        {"resolved_id": "x", "coverage": 0.5},
        {"resolved_id": "x", "coverage": 0.6},
    ):
        assert _is_thin(cov) == workflow.coverage_is_thin(cov), cov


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


def test_regression_queue_holds_distinct_errors() -> None:
    """A repeated dismissal of the same error is linked to the first export, not re-exported."""
    keys = []
    for r in load_regressions():
        facts = sorted(
            {f["fact_id"] for f in r["evidence_snapshot"]["findings"] if f.get("fact_id")}
        )
        keys.append(
            (
                r["input"]["entity_id"],
                r["input"]["meeting_role"],
                tuple(r["origin"]["error_classes"]),
                tuple(facts),
            )
        )
        assert r["origin"]["duplicate_dismissals"] >= 0
    assert len(keys) == len(set(keys))


def test_human_review_template_is_empty() -> None:
    from runner.paths import REPO

    df = pd.read_csv(REPO / "evals" / "human_review" / "PENDING_HUMAN_LABELS.csv", dtype=str)
    reviewer_cols = [c for c in df.columns if c.startswith("reviewer_")]
    assert reviewer_cols
    assert df[reviewer_cols].isna().all().all(), "human labels must stay empty until collected"
    # The five briefs are the first case of each named trap, and every id still exists.
    by_trap: dict[str, str] = {}
    for c in sorted(load_cases(), key=lambda c: c["case_id"]):
        by_trap.setdefault(c["trap"], c["case_id"])
    traps = ("control", "departed_executive", "thin_coverage", "conflicting_figures", "deal_risk")
    assert list(df["case_id"]) == [by_trap[t] for t in traps]
    readme = (REPO / "evals" / "human_review" / "README.md").read_text()
    assert "PENDING HUMAN LABELS" in readme
