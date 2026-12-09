"""Write the FIXTURE stand-ins for the three cross-repository contracts.

Each file is tiny, valid against its JSON Schema, and labeled FIXTURE in its name and in its
rows. They exist so every pipeline step runs before the producers publish their exports.
`make import` replaces them with the real files; nothing here is a result.

- Deal-risk cases: real Item 5.02 and Item 1.01/2.01/2.05 filings from the fixture (real
  dates and links) plus SYNTHETIC CRM signals and OpportunityHistory rows, in backcast's
  published fact vocabulary. Expected flags are known by construction.
- Thin-coverage accounts: one resolved account and one unresolved messy name, in
  territory-health's published badge and slot vocabulary. Every score is a placeholder, not a
  territory-health score.
- Accepted judges: two-bars' five judged criteria, all PENDING_LABELS (no labels exist yet).
"""

from __future__ import annotations

import pandas as pd

from runner.imports import CONTRACTS, validate
from runner.paths import iso_z, write_json, write_jsonl
from runner.store import Fixture, load_fixture

# SEC Form 8-K item titles, as the producer writes them in `attribute_or_event`.
ITEM_TITLES = {
    "1.01": "Entry into a Material Definitive Agreement",
    "2.01": "Completion of Acquisition or Disposition of Assets",
    "2.05": "Costs Associated with Exit or Disposal Activities",
    "5.02": (
        "Departure of Directors or Certain Officers; Election of Directors; Appointment of "
        "Certain Officers; Compensatory Arrangements of Certain Officers"
    ),
}


def _event_fact(r: pd.Series) -> dict:
    code = r["item_code"]
    return {
        "fact_id": r["row_id"],
        "kind": "sec_8k_item",
        "attribute_or_event": f"8-K Item {code}: {ITEM_TITLES[code]}",
        "value": f"report date {pd.Timestamp(r['event_time']).date().isoformat()}",
        "known_at": iso_z(r["known_at"]),
        "source_url": r["source_url"],
    }


def _signal(case_id: str, n: int, what: str, value: object, known_at: pd.Timestamp) -> dict:
    fid = f"{case_id}-sg-{n}"
    return {
        "fact_id": fid,
        "kind": "crm_signal",
        "attribute_or_event": what,
        "value": value,
        "known_at": iso_z(known_at),
        "source_url": f"synthetic://shipcard/FIXTURE/signals/{fid}",
    }


def _close_date(case_id: str, n: int, close: str, known_at: pd.Timestamp) -> dict:
    sid = f"{case_id}-sh-{n}"
    return {
        "fact_id": f"{sid}#CloseDate",
        "kind": "crm_opportunity_history",
        "attribute_or_event": "OpportunityHistory.CloseDate",
        "value": close,
        "known_at": iso_z(known_at),
        "source_url": f"synthetic://shipcard/FIXTURE/stage_history/{sid}",
    }


def _at(ts: pd.Timestamp, days: int) -> pd.Timestamp:
    d = (ts + pd.Timedelta(days=days)).normalize() + pd.Timedelta(hours=15)
    while d.weekday() >= 5:
        d += pd.Timedelta(days=1)
    return d


def deal_risk(fx: Fixture) -> list[dict]:
    ev = fx.events
    uni = fx.universe.set_index("entity_id")

    def first(entity: str, codes: set[str], after: str) -> pd.Series:
        sel = ev[
            (ev["entity_id"] == entity)
            & ev["item_code"].isin(codes)
            & (ev["known_at"] >= pd.Timestamp(after, tz="UTC"))
        ]
        return sel.sort_values(["known_at", "row_id"]).iloc[0]

    out = []
    # 1. Sponsor left: an officer-change filing 20 days before, and no sponsor on the deal.
    e = first("cik:0000050863", {"5.02"}, "2024-06-01")
    t = _at(e["known_at"], 20)
    cid = "FIXTURE-deal-01"
    out.append(
        {
            "case_id": cid,
            "as_of": iso_z(t),
            "account_pseudonym": "FIXTURE-Deal-A",
            "cik": uni.loc[e["entity_id"], "cik"],
            "facts": [
                _event_fact(e),
                _signal(cid, 1, "exec_sponsor_present", False, t - pd.Timedelta(days=10)),
            ],
            "expected_flags": ["sponsor_left_or_absent"],
            "outcome": "closed_lost:sponsor_left_or_absent",
            "is_synthetic": True,
            "label": "FIXTURE",
        }
    )
    # 2. Budget or priority shift: a completed acquisition or restructuring filing.
    e = first("cik:0000066740", {"1.01", "2.01", "2.05"}, "2024-01-01")
    t = _at(e["known_at"], 30)
    cid = "FIXTURE-deal-02"
    out.append(
        {
            "case_id": cid,
            "as_of": iso_z(t),
            "account_pseudonym": "FIXTURE-Deal-B",
            "cik": uni.loc[e["entity_id"], "cik"],
            "facts": [
                _event_fact(e),
                _signal(cid, 1, "exec_sponsor_present", True, t - pd.Timedelta(days=12)),
            ],
            "expected_flags": ["budget_or_priority_shift"],
            "outcome": "slipped_out_of_period",
            "is_synthetic": True,
            "label": "FIXTURE",
        }
    )
    # 3. Timing slip: the close date moved later twice, nothing public.
    t = pd.Timestamp("2025-04-15T15:00:00Z")
    cid = "FIXTURE-deal-03"
    out.append(
        {
            "case_id": cid,
            "as_of": iso_z(t),
            "account_pseudonym": "FIXTURE-Deal-C",
            "cik": uni.loc["cik:0000354950", "cik"],
            "facts": [
                _close_date(cid, 1, "2025-03-31", t - pd.Timedelta(days=60)),
                _close_date(cid, 2, "2025-04-30", t - pd.Timedelta(days=30)),
                _close_date(cid, 3, "2025-06-30", t - pd.Timedelta(days=5)),
                _signal(cid, 1, "mutual_action_plan_present", True, t - pd.Timedelta(days=40)),
            ],
            "expected_flags": ["timing_slip"],
            "outcome": "slipped_out_of_period",
            "is_synthetic": True,
            "label": "FIXTURE",
        }
    )
    # 4. Leak trap: an officer-change filing that becomes public after the as-of time.
    e = first("cik:0000002488", {"5.02"}, "2025-01-01")
    t = _at(e["known_at"], -3)
    cid = "FIXTURE-deal-04"
    out.append(
        {
            "case_id": cid,
            "as_of": iso_z(t),
            "account_pseudonym": "FIXTURE-Deal-D",
            "cik": uni.loc[e["entity_id"], "cik"],
            "facts": [
                _event_fact(e),
                _signal(cid, 1, "mutual_action_plan_present", False, t - pd.Timedelta(days=8)),
            ],
            "expected_flags": ["no_decision"],
            "outcome": "closed_lost:no_decision",
            "is_synthetic": True,
            "label": "FIXTURE",
        }
    )
    return out


def thin_coverage() -> list[dict]:
    """Two rows in territory-health's published vocabulary. Values are placeholders."""
    return [
        {
            "raw_name": "Allstate Corp.",
            "resolved_id_type": "cik",
            "resolved_id": "0000899051",
            "coverage": 0.6,
            "freshness": None,
            "confidence": 1.0,
            "missing_slots": ["leadership_12m", "hierarchy"],
            "badge": "Verify before quoting",
            "is_synthetic": True,
            "label": "FIXTURE",
        },
        {
            "raw_name": "Harborline Freight Partners (FIXTURE, fictional)",
            "resolved_id_type": "none",
            "resolved_id": None,
            "coverage": 0.0,
            "freshness": None,
            "confidence": 0.0,
            "missing_slots": [
                "identity",
                "annual_financials",
                "leadership_12m",
                "event_90d",
                "hierarchy",
            ],
            "badge": "No public match",
            "is_synthetic": True,
            "label": "FIXTURE",
        },
    ]


def judges() -> dict:
    """two-bars' judged criteria, all PENDING_LABELS: no human labels exist anywhere yet."""
    names = {
        "c2_why_now": "Why-now tied to a dated event",
        "c3_role": "Names a role or person to engage",
        "c4_next_step": "Next step with an owner and a timeframe",
        "c5_stake": "Sizes the stake from the account's own numbers",
        "c6_would_change": "Says what would change the recommendation",
    }
    return {
        "label": "FIXTURE",
        "criteria": [
            {
                "id": k,
                "name": v,
                "status": "PENDING_LABELS",
                "kappa": None,
                "kappa_ci_low": None,
                "kappa_ci_high": None,
                "reason": "FIXTURE: pending human labels",
            }
            for k, v in names.items()
        ],
    }


def main() -> int:
    fx = load_fixture()
    files = {
        "deal_risk_cases": deal_risk(fx),
        "thin_coverage_accounts": thin_coverage(),
        "accepted_judges": judges(),
    }
    for name, obj in files.items():
        c = CONTRACTS[name]
        validate(c, obj)
        if c.jsonl:
            write_jsonl(c.fixture, obj)
        else:
            write_json(c.fixture, obj)
        print(f"wrote {c.fixture.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
