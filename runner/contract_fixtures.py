"""Write the FIXTURE stand-ins for the three cross-repository contracts.

Each file is tiny, valid against its JSON Schema, and labeled FIXTURE in its name and in its
rows. They exist so every pipeline step runs before the producers publish their exports.
`make import` replaces them with the real files; nothing here is a result.

- Deal-risk cases: four fully SYNTHETIC deals in backcast's published fact vocabulary. No
  row names a real company: the CIK field holds the all-zero placeholder (the producer schema
  requires the field), every source link is a synthetic:// link, and the 8-K item facts are
  invented. Expected flags are known by construction from the DRAFT v0.1 rules.
- Thin-coverage accounts: one resolved account (a fixture company, named here only by its
  pseudonym) and one unresolved messy name, in territory-health's published badge and slot
  vocabulary. Every score is a placeholder, not a territory-health score.
- Accepted judges: two-bars' five judged criteria, all PENDING_LABELS (no labels exist yet).
"""

from __future__ import annotations

import pandas as pd

from runner.imports import CONTRACTS, validate
from runner.paths import iso_z, write_json, write_jsonl

# A placeholder that the producer schema accepts (ten digits). shipcard never resolves it.
PLACEHOLDER_CIK = "0000000000"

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


def _event_fact(case_id: str, n: int, code: str, report_date: str, known_at: pd.Timestamp) -> dict:
    """A SYNTHETIC 8-K item fact: no real filing stands behind it."""
    fid = f"{case_id}-ev-{n}"
    return {
        "fact_id": fid,
        "kind": "sec_8k_item",
        "attribute_or_event": f"8-K Item {code}: {ITEM_TITLES[code]}",
        "value": f"report date {report_date}",
        "known_at": iso_z(known_at),
        "source_url": f"synthetic://shipcard/FIXTURE/sec_8k_item/{fid}",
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


def _case(
    cid: str, account: str, t: pd.Timestamp, facts: list[dict], flags: list[str], outcome: str
) -> dict:
    return {
        "case_id": cid,
        "as_of": iso_z(t),
        "account_pseudonym": account,
        "cik": PLACEHOLDER_CIK,
        "facts": facts,
        "expected_flags": flags,
        "outcome": outcome,
        "is_synthetic": True,
        "label": "FIXTURE",
    }


def deal_risk() -> list[dict]:
    ts = pd.Timestamp
    out = []
    # 1. Sponsor left: an officer-change filing 20 days before, and no sponsor on the deal.
    t = ts("2024-07-02T15:00:00Z")
    cid = "FIXTURE-deal-01"
    facts = [
        _event_fact(cid, 1, "5.02", "2024-06-10", ts("2024-06-12T21:05:00Z")),
        _signal(cid, 1, "exec_sponsor_present", False, t - pd.Timedelta(days=10)),
    ]
    out.append(
        _case(
            cid,
            "FIXTURE-Deal-A",
            t,
            facts,
            ["sponsor_left_or_absent"],
            "closed_lost:sponsor_left_or_absent",
        )
    )
    # 2. Budget or priority shift: a restructuring filing 30 days before.
    t = ts("2024-03-05T15:00:00Z")
    cid = "FIXTURE-deal-02"
    facts = [
        _event_fact(cid, 1, "2.05", "2024-01-31", ts("2024-02-05T12:30:00Z")),
        _signal(cid, 1, "exec_sponsor_present", True, t - pd.Timedelta(days=12)),
    ]
    out.append(
        _case(
            cid, "FIXTURE-Deal-B", t, facts, ["budget_or_priority_shift"], "slipped_out_of_period"
        )
    )
    # 3. Timing slip: the close date moved later twice, nothing public.
    t = ts("2025-04-15T15:00:00Z")
    cid = "FIXTURE-deal-03"
    facts = [
        _close_date(cid, 1, "2025-03-31", t - pd.Timedelta(days=60)),
        _close_date(cid, 2, "2025-04-30", t - pd.Timedelta(days=30)),
        _close_date(cid, 3, "2025-06-30", t - pd.Timedelta(days=5)),
        _signal(cid, 1, "mutual_action_plan_present", True, t - pd.Timedelta(days=40)),
    ]
    out.append(_case(cid, "FIXTURE-Deal-C", t, facts, ["timing_slip"], "slipped_out_of_period"))
    # 4. Leak trap: an officer-change filing that becomes public three days after the as-of time.
    t = ts("2025-02-04T15:00:00Z")
    cid = "FIXTURE-deal-04"
    facts = [
        _event_fact(cid, 1, "5.02", "2025-02-03", ts("2025-02-07T21:15:00Z")),
        _signal(cid, 1, "mutual_action_plan_present", False, t - pd.Timedelta(days=8)),
    ]
    out.append(_case(cid, "FIXTURE-Deal-D", t, facts, ["no_decision"], "closed_lost:no_decision"))
    return out


def thin_coverage() -> list[dict]:
    """Two rows in territory-health's published vocabulary. Values are placeholders.

    The resolved row points at a fixture company by CIK so the case exercises the "resolved
    but thin" path; its raw name is the company's pseudonym, not its name.
    """
    return [
        {
            "raw_name": "Co-11 (FIXTURE raw name)",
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
    files = {
        "deal_risk_cases": deal_risk(),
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
