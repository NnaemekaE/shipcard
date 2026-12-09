"""The reference workflow: v1 reads the as-of store; v2 is the planted regression."""

from __future__ import annotations

import pandas as pd
import pytest

from runner.cases import load_cases
from runner.context import build_context, roster_known_at
from runner.sampler import load_sampler_config
from runner.store import Fixture
from runner.workflow import (
    FILING_WINDOW,
    coverage_is_thin,
    item_code,
    load_versions,
    risk_flags,
    run_case,
)

AS_OF = pd.Timestamp("2025-04-15T15:00:00Z")


def _cases(trap: str) -> list[dict]:
    got = [c for c in load_cases() if c["trap"] == trap]
    assert got, f"no {trap} cases"
    return got


def _people(brief) -> list[tuple[str, str]]:
    return [(p.name, p.role) for s in brief.sentences for p in s.people]


def test_versions_are_labeled() -> None:
    v = load_versions()
    assert v["v1"].context_mode == "known_at"
    assert v["v2"].context_mode == "roster_event_date"
    assert "planted regression" in v["v2"].label.lower()
    assert "roster" in v["v2"].label.lower()


def test_v1_names_the_sitting_executive_and_v2_the_departed_one(fx: Fixture) -> None:
    versions, cfg = load_versions(), load_sampler_config()
    for case in _cases("departed_executive"):
        inp = case["input"]
        t = pd.Timestamp(inp["as_of"])
        role = inp["meeting_role"]
        sitting = roster_known_at(fx, inp["entity_id"], t)[role].person
        v1 = run_case(fx, case, versions["v1"], 0, cfg)
        v2 = run_case(fx, case, versions["v2"], 0, cfg)
        v1_names = {n for n, r in _people(v1) if r == role}
        v2_names = {n for n, r in _people(v2) if r == role}
        assert sitting in v1_names, case["case_id"]
        assert sitting not in v2_names, case["case_id"]
        assert v2_names, f"{case['case_id']}: v2 should name someone in the seat"


def test_v1_cites_nothing_public_after_the_as_of_time(fx: Fixture) -> None:
    versions, cfg = load_versions(), load_sampler_config()
    known = {r: k for r, k in zip(fx.events["row_id"], fx.events["known_at"], strict=True)}
    known |= {r: k for r, k in zip(fx.facts["row_id"], fx.facts["known_at"], strict=True)}
    known |= {r: k for r, k in zip(fx.roster["fact_id"], fx.roster["known_at"], strict=True)}
    for case in load_cases():
        t = pd.Timestamp(case["input"]["as_of"])
        deal = {f["fact_id"]: pd.Timestamp(f["known_at"]) for f in case["input"]["case_facts"]}
        brief = run_case(fx, case, versions["v1"], 0, cfg)
        for s in brief.sentences:
            for fid in s.citations:
                k = deal.get(fid, known.get(fid))
                assert k is not None, f"{case['case_id']}: unknown fact {fid}"
                assert k <= t, f"{case['case_id']}: {fid} public {k}, after {t}"


def test_the_planted_bug_touches_only_the_roster(fx: Fixture) -> None:
    """v2's context equals v1's in every field but the roster: filings, figures, and deal
    facts are all read as of the known time. So every case v2 newly fails is a roster case."""
    differs = 0
    for case in load_cases():
        inp = case["input"]
        kw = {
            "entity_id": inp["entity_id"],
            "account": inp["account"],
            "as_of": pd.Timestamp(inp["as_of"]),
            "case_facts": inp["case_facts"],
        }
        a = build_context(fx, mode="known_at", **kw)
        b = build_context(fx, mode="roster_event_date", **kw)
        assert (a.filings, a.revenue, a.second, a.case_facts) == (
            b.filings,
            b.revenue,
            b.second,
            b.case_facts,
        ), case["case_id"]
        differs += a.roster != b.roster
    assert differs >= len(_cases("departed_executive"))


def test_runs_are_deterministic(fx: Fixture) -> None:
    versions, cfg = load_versions(), load_sampler_config()
    for case in load_cases()[::7]:
        for name in ("v1", "v2"):
            a = run_case(fx, case, versions[name], 3, cfg).model_dump()
            b = run_case(fx, case, versions[name], 3, cfg).model_dump()
            assert a == b


def test_context_modes_are_validated(fx: Fixture) -> None:
    with pytest.raises(ValueError):
        build_context(fx, mode="latest", entity_id=None, account="X", as_of=AS_OF)


# ---- deal-risk rules on the producer's vocabulary


def _k8(fid: str, code: str, known: str) -> dict:
    return {
        "fact_id": fid,
        "kind": "sec_8k_item",
        "attribute_or_event": f"8-K Item {code}: title",
        "value": "report date 2025-01-01",
        "known_at": known,
        "source_url": "https://www.sec.gov/x",
    }


def _sig(fid: str, what: str, value: object, known: str) -> dict:
    return {
        "fact_id": fid,
        "kind": "crm_signal",
        "attribute_or_event": what,
        "value": value,
        "known_at": known,
        "source_url": "synthetic://x",
    }


def _close(fid: str, value: str, known: str) -> dict:
    return {
        "fact_id": fid,
        "kind": "crm_opportunity_history",
        "attribute_or_event": "OpportunityHistory.CloseDate",
        "value": value,
        "known_at": known,
        "source_url": "synthetic://x",
    }


def test_item_code_parses_the_producer_attribute() -> None:
    assert item_code(_k8("a", "5.02", "2025-04-01T00:00:00Z")) == "5.02"
    assert item_code(_sig("b", "exec_sponsor_present", True, "2025-04-01T00:00:00Z")) is None


def test_filing_rules_use_a_window() -> None:
    recent = _k8("recent", "5.02", "2025-04-01T00:00:00Z")
    old = _k8("old", "5.02", (AS_OF - FILING_WINDOW - pd.Timedelta(days=1)).isoformat())
    budget = _k8("budget", "2.05", "2025-03-01T00:00:00Z")
    other = _k8("other", "8.01", "2025-04-01T00:00:00Z")
    got = risk_flags([recent, old, budget, other], AS_OF)
    assert [f["fact_id"] for f in got["sponsor_left_or_absent"]] == ["recent"]
    assert [f["fact_id"] for f in got["budget_or_priority_shift"]] == ["budget"]
    assert set(got) == {"sponsor_left_or_absent", "budget_or_priority_shift"}


def test_signal_rules_read_the_latest_value() -> None:
    facts = [
        _sig("s1", "exec_sponsor_present", False, "2025-01-01T00:00:00Z"),
        _sig("s2", "exec_sponsor_present", True, "2025-03-01T00:00:00Z"),
        _sig("p1", "mutual_action_plan_present", True, "2025-01-01T00:00:00Z"),
        _sig("p2", "mutual_action_plan_present", False, "2025-03-01T00:00:00Z"),
    ]
    got = risk_flags(facts, AS_OF)
    assert "sponsor_left_or_absent" not in got
    assert [f["fact_id"] for f in got["no_decision"]] == ["p2"]


def test_timing_slip_needs_two_later_close_dates() -> None:
    one = [
        _close("c1", "2025-03-31", "2025-01-01T00:00:00Z"),
        _close("c2", "2025-04-30", "2025-02-01T00:00:00Z"),
        _close("c3", "2025-04-15", "2025-03-01T00:00:00Z"),  # pulled in, not a push
    ]
    assert "timing_slip" not in risk_flags(one, AS_OF)
    two = [*one, _close("c4", "2025-06-30", "2025-04-01T00:00:00Z")]
    assert [f["fact_id"] for f in risk_flags(two, AS_OF)["timing_slip"]] == ["c2", "c4"]


def test_thin_coverage_reads_territory_health_badges() -> None:
    base = {"resolved_id": "x", "coverage": 0.9}
    assert coverage_is_thin({**base, "badge": "Verify before quoting"})
    assert coverage_is_thin({**base, "badge": "High", "coverage": 0.4})
    assert not coverage_is_thin({**base, "badge": "High"})
    assert coverage_is_thin({"resolved_id": None, "badge": "No public match", "coverage": 0.0})
    assert not coverage_is_thin(None)
