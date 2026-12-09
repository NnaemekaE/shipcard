"""What the workflow can see about an account at time t.

Three context modes share one output shape:

- `known_at` (v1): a row is visible only if it was public at t. Uses asofkit `asof()` and
  `diff()`, so the rule is the store's rule, held by its property test.
- `roster_event_date` (v2, the PLANTED regression): exactly `known_at`, except that the
  leadership roster comes from an incremental weekly job keyed on event date. The job asks
  for "officer changes dated last week". A filing that reaches EDGAR after the job ran, about
  a change dated before it, is never picked up, so a departed executive stays on the roster.
  Filings, figures, and deal facts are handled correctly. This is the one planted bug.
- `event_date` (v0, the SYNTHETIC history before the fix, used only by the seller-event
  stream): every row is selected by the date the event happened or the period ended. On top
  of the roster bug, a re-reported figure is shadowed by the first value reported for its
  period. In live use (`live=True`) nothing filed after the meeting exists yet.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace

import pandas as pd

from runner.store import SKIP_ITEMS, Fixture, enrich_events, enrich_facts, is_annual

RECENT_DAYS = 45  # ASSUMPTION: the brief's "recent filings" window
MAX_FILINGS = 3
CONFLICT_REL = 0.005  # figures that differ by more than 0.5% across concepts conflict
REFRESH_ANCHOR = pd.Timestamp("2023-01-02T12:00:00Z")  # a Monday; v0/v2 roster job runs weekly
MODES = ("known_at", "roster_event_date", "event_date")
SECOND_FIGURES = ("operating_income", "rnd")


@dataclass(frozen=True)
class RosterEntry:
    role: str
    person: str
    fact_id: str
    change_type: str
    predecessor: str | None
    event_time: str
    known_at: pd.Timestamp


@dataclass(frozen=True)
class FilingEntry:
    fact_id: str
    item_code: str
    title: str
    event_time: str
    known_at: pd.Timestamp
    source_url: str


@dataclass(frozen=True)
class FigureRow:
    fact_id: str
    value: float
    known_at: pd.Timestamp
    concept: str
    form: str
    period_start: str
    period_end: str


@dataclass(frozen=True)
class FigurePick:
    attribute: str
    current: FigureRow
    prior: FigureRow | None
    conflicts: tuple[FigureRow, ...] = ()  # rows of another concept that disagree with current


@dataclass
class Context:
    mode: str
    entity_id: str | None
    account: str
    sic: str | None
    as_of: pd.Timestamp
    roster: dict[str, RosterEntry] = field(default_factory=dict)
    filings: list[FilingEntry] = field(default_factory=list)
    revenue: FigurePick | None = None
    second: FigurePick | None = None
    case_facts: list[dict] = field(default_factory=list)


# ---------------------------------------------------------------- roster


def roster_known_at(fx: Fixture, entity_id: str, t: pd.Timestamp) -> dict[str, RosterEntry]:
    df = fx.roster[(fx.roster["entity_id"] == entity_id) & (fx.roster["known_at"] <= t)]
    df = df.sort_values(["known_at", "fact_id"], kind="stable")
    return {role: _entry(g.iloc[-1]) for role, g in df.groupby("role", sort=True)}


def refresh_times(t: pd.Timestamp) -> list[pd.Timestamp]:
    """Every weekly roster job run at or before t (Mondays, 12:00 UTC)."""
    out = []
    r = REFRESH_ANCHOR
    while r <= t:
        out.append(r)
        r = r + pd.Timedelta(days=7)
    return out


def roster_event_date(fx: Fixture, entity_id: str, t: pd.Timestamp) -> dict[str, RosterEntry]:
    """The PLANTED bug: an incremental weekly job keyed on event date.

    The run at Monday D asks for rows dated D-7 to D-1 and can only receive rows already
    public at D. Rows that become public later are never requested again.
    """
    df = fx.roster[fx.roster["entity_id"] == entity_id].copy()
    df["ed"] = pd.to_datetime(df["event_time"]).dt.date
    seen: list[pd.Series] = []
    for run in refresh_times(t):
        d = run.date()
        lo = (run - pd.Timedelta(days=7)).date()
        hit = df[(df["ed"] >= lo) & (df["ed"] < d) & (df["known_at"] <= run)]
        seen.extend(r for _, r in hit.iterrows())
    if not seen:
        return {}
    got = pd.DataFrame(seen).sort_values(["ed", "fact_id"], kind="stable")
    return {role: _entry(g.iloc[-1]) for role, g in got.groupby("role", sort=True)}


def _entry(r: pd.Series) -> RosterEntry:
    return RosterEntry(
        role=r["role"],
        person=r["person"],
        fact_id=r["fact_id"],
        change_type=r["change_type"],
        predecessor=None if pd.isna(r["predecessor"]) else r["predecessor"],
        event_time=r["event_time"],
        known_at=r["known_at"],
    )


# ---------------------------------------------------------------- filings


def _filings_from(ev: pd.DataFrame, order_col: str) -> list[FilingEntry]:
    if ev.empty:
        return []
    ev = ev[~ev["item_code"].isin(SKIP_ITEMS)]
    out = []
    for _, g in ev.groupby("accession", sort=False):
        r = g.sort_values("item_code", kind="stable").iloc[0]
        out.append(
            FilingEntry(
                fact_id=r["row_id"],
                item_code=r["item_code"],
                title=r["item_title"],
                event_time=pd.Timestamp(r["event_time"]).date().isoformat(),
                known_at=r["known_at"],
                source_url=r["source_url"],
            )
        )
    if order_col == "known_at":
        out.sort(key=lambda f: (f.known_at, f.fact_id), reverse=True)
    else:
        out.sort(key=lambda f: (f.event_time, f.fact_id), reverse=True)
    return out[:MAX_FILINGS]


def filings_known_at(fx: Fixture, entity_id: str, t: pd.Timestamp) -> list[FilingEntry]:
    view = fx.store.diff(entity_id, t - pd.Timedelta(days=RECENT_DAYS), t)
    return _filings_from(enrich_events(view.events), "known_at")


def filings_event_date(fx: Fixture, entity_id: str, t: pd.Timestamp) -> list[FilingEntry]:
    d = t.date()
    lo = (t - pd.Timedelta(days=RECENT_DAYS)).date()
    ev = fx.events[fx.events["entity_id"] == entity_id]
    ed = pd.to_datetime(ev["event_time"]).dt.date
    return _filings_from(ev[(ed > lo) & (ed <= d)], "event_time")


# ---------------------------------------------------------------- figures


def _row(r: pd.Series) -> FigureRow:
    return FigureRow(
        fact_id=r["row_id"],
        value=float(r["value"]),
        known_at=r["known_at"],
        concept=r["concept"],
        form=r["form"],
        period_start=pd.Timestamp(r["period_start"]).date().isoformat(),
        period_end=pd.Timestamp(r["period_end"]).date().isoformat(),
    )


def pick_known_at(rows: pd.DataFrame) -> tuple[FigureRow, tuple[FigureRow, ...]]:
    """rows: one attribute and period, all known at t. Returns (current, conflicts).

    The anchor concept is the concept of the newest 10-K row (the annual report), or of the
    newest row when no 10-K row exists. The current value is the newest row of that concept,
    so a re-reported value within the concept always wins. Other concepts whose newest value
    differs by more than CONFLICT_REL are conflicts the brief must disclose.
    """
    rows = rows.sort_values(["known_at", "row_id"], kind="stable")
    tenk = rows[rows["form"] == "10-K"]
    anchor = (tenk if not tenk.empty else rows).iloc[-1]["concept"]
    current = _row(rows[rows["concept"] == anchor].iloc[-1])
    conflicts = []
    for concept, g in rows.groupby("concept", sort=True):
        if concept == anchor:
            continue
        other = _row(g.iloc[-1])
        scale = max(abs(current.value), 1.0)
        if abs(other.value - current.value) / scale > CONFLICT_REL:
            conflicts.append(other)
    return current, tuple(conflicts)


def _prior_period(periods: pd.DataFrame, pe: pd.Timestamp) -> pd.Timestamp | None:
    target = pe - pd.Timedelta(days=365)
    cand = periods[(periods["pe"] - target).abs() <= pd.Timedelta(days=10)]
    return None if cand.empty else cand["pe"].iloc[0]


_ASOF_CACHE: dict[tuple[int, str, str], pd.DataFrame] = {}


def _asof_facts(fx: Fixture, entity_id: str, t: pd.Timestamp) -> pd.DataFrame:
    key = (id(fx), entity_id, t.isoformat())
    if key not in _ASOF_CACHE:
        facts = fx.store.asof(entity_id, t).facts
        _ASOF_CACHE[key] = facts if facts.empty else enrich_facts(facts)
    return _ASOF_CACHE[key]


def figure_known_at(fx: Fixture, entity_id: str, t: pd.Timestamp, attr: str) -> FigurePick | None:
    df = _asof_facts(fx, entity_id, t)
    if df.empty:
        return None
    df = df[(df["attribute"] == attr) & is_annual(df["days"]) & (df["unit"] == "USD")]
    if df.empty:
        return None
    df = df.assign(pe=pd.to_datetime(df["period_end"]))
    periods = df[["pe"]].drop_duplicates().sort_values("pe")
    pe = periods["pe"].iloc[-1]
    cur, conflicts = pick_known_at(df[df["pe"] == pe])
    ppe = _prior_period(periods, pe)
    prior = None
    if ppe is not None:
        prior, pconf = pick_known_at(df[df["pe"] == ppe])
        conflicts = conflicts + pconf
    return FigurePick(attr, cur, prior, conflicts)


def figure_event_date(fx: Fixture, entity_id: str, t: pd.Timestamp, attr: str) -> FigurePick | None:
    """v0 only (the SYNTHETIC history before the fix): filters on period end, not known_at,
    and keeps the first row per period."""
    df = fx.facts[(fx.facts["entity_id"] == entity_id) & (fx.facts["attribute"] == attr)]
    df = df[is_annual(df["days"]) & (df["unit"] == "USD")]
    df = df.assign(pe=pd.to_datetime(df["period_end"]))
    df = df[df["pe"].dt.date <= t.date()]
    if df.empty:
        return None
    first = df.sort_values("pe", kind="stable").drop_duplicates("pe", keep="first")
    pe = first["pe"].iloc[-1]
    cur = _row(first[first["pe"] == pe].iloc[0])
    ppe = _prior_period(first[["pe"]], pe)
    prior = None if ppe is None else _row(first[first["pe"] == ppe].iloc[0])
    return FigurePick(attr, cur, prior, ())


# ---------------------------------------------------------------- assembly


def live_view(fx: Fixture, t: pd.Timestamp) -> Fixture:
    """The store as a live system would hold it at t: no row that became public later.

    A backtest over the full fixture lets an event-date filter leak later filings; in live use
    nothing filed after the meeting exists yet. The SYNTHETIC seller-event stream uses this view
    so its errors are the ones a deployed version could make (stale rows, missed changes).
    """
    return replace(
        fx,
        events=fx.events[fx.events["known_at"] <= t],
        facts=fx.facts[fx.facts["known_at"] <= t],
        roster=fx.roster[fx.roster["known_at"] <= t],
    )


def build_context(
    fx: Fixture,
    *,
    mode: str,
    entity_id: str | None,
    account: str,
    as_of: pd.Timestamp,
    case_facts: list[dict] | None = None,
    live: bool = False,
) -> Context:
    if mode not in MODES:
        raise ValueError(f"unknown context mode {mode!r}")
    if live and mode == "event_date":
        fx = live_view(fx, as_of)
    in_fixture = entity_id is not None and entity_id in set(fx.universe["entity_id"])
    ctx = Context(
        mode=mode,
        entity_id=entity_id,
        account=account,
        sic=fx.sic(entity_id) if in_fixture else None,
        as_of=as_of,
    )
    facts = list(case_facts or [])
    if mode != "event_date":
        facts = [f for f in facts if f.get("known_at") and pd.Timestamp(f["known_at"]) <= as_of]
    ctx.case_facts = facts
    if not in_fixture:
        return ctx
    if mode != "event_date":
        if mode == "known_at":
            ctx.roster = roster_known_at(fx, entity_id, as_of)
        else:
            ctx.roster = roster_event_date(fx, entity_id, as_of)
        ctx.filings = filings_known_at(fx, entity_id, as_of)
        ctx.revenue = figure_known_at(fx, entity_id, as_of, "revenue")
        for attr in SECOND_FIGURES:
            ctx.second = figure_known_at(fx, entity_id, as_of, attr)
            if ctx.second:
                break
    else:
        ctx.roster = roster_event_date(fx, entity_id, as_of)
        ctx.filings = filings_event_date(fx, entity_id, as_of)
        ctx.revenue = figure_event_date(fx, entity_id, as_of, "revenue")
        for attr in SECOND_FIGURES:
            ctx.second = figure_event_date(fx, entity_id, as_of, attr)
            if ctx.second:
                break
    return ctx
