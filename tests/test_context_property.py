"""Property tests: the as-of context never shows a row before it was public."""

from __future__ import annotations

import pandas as pd
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from runner.context import build_context, roster_event_date
from runner.store import Fixture

START = pd.Timestamp("2023-03-01T00:00:00Z")
DAYS = 1000

as_of = st.builds(
    lambda d, m: START + pd.Timedelta(days=d, minutes=m),
    st.integers(min_value=0, max_value=DAYS),
    st.integers(min_value=0, max_value=24 * 60 - 1),
)
SETTINGS = settings(
    max_examples=40, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)


def _figures(pick) -> list:
    if pick is None:
        return []
    return [pick.current, *([pick.prior] if pick.prior else []), *pick.conflicts]


@SETTINGS
@given(i=st.integers(min_value=0, max_value=11), t=as_of)
def test_known_at_context_is_public_at_t(fx: Fixture, i: int, t: pd.Timestamp) -> None:
    eid = fx.universe["entity_id"].iloc[i]
    late = {
        "fact_id": "late",
        "kind": "crm_signal",
        "attribute_or_event": "exec_sponsor_present",
        "value": False,
        "known_at": (t + pd.Timedelta(seconds=1)).isoformat(),
    }
    ctx = build_context(fx, mode="known_at", entity_id=eid, account="A", as_of=t, case_facts=[late])
    assert all(e.known_at <= t for e in ctx.roster.values())
    assert all(f.known_at <= t for f in ctx.filings)
    assert all(r.known_at <= t for r in _figures(ctx.revenue) + _figures(ctx.second))
    assert ctx.case_facts == []


@SETTINGS
@given(i=st.integers(min_value=0, max_value=11), t=as_of)
def test_planted_roster_job_misses_rows_but_never_leaks(
    fx: Fixture, i: int, t: pd.Timestamp
) -> None:
    """The weekly event-date job only receives rows already public when it runs."""
    eid = fx.universe["entity_id"].iloc[i]
    assert all(e.known_at <= t for e in roster_event_date(fx, eid, t).values())


@SETTINGS
@given(t=as_of)
def test_event_date_mode_keeps_late_case_facts(fx: Fixture, t: pd.Timestamp) -> None:
    late = {
        "fact_id": "late",
        "kind": "crm_signal",
        "known_at": (t + pd.Timedelta(days=3)).isoformat(),
    }
    ctx = build_context(
        fx, mode="event_date", entity_id=None, account="A", as_of=t, case_facts=[late]
    )
    assert [f["fact_id"] for f in ctx.case_facts] == ["late"]
