"""Build the 40-case eval set (`make cases`) from the fixture and the imports.

Every case is drawn from real SEC timing or values, plus the SYNTHETIC roster, plus the
imported (or FIXTURE) deal-risk and thin-coverage rows. Expected behavior is known by
construction from the data, not hand-annotated: the required caveats come from fixed rules
over the as-of data (see `required_disclosures`), and the expected deal-risk flags come from
the producer's file.

Trap taxonomy (DRAFT v0.1, docs/TRAP_TAXONOMY.md) and counts:

| trap | cases | source |
|---|---|---|
| departed_executive | 8 | SYNTHETIC seat changes (two per seat) pinned to real Item 5.02 |
|  |  | filings that reached EDGAR after the weekly refresh covering their event date |
| filed_after_asof | 6 | real 8-K filings and 10-K figures dated before the as-of time, |
|  |  | filed after it |
| re_reported_figure | 4 | real prior-year revenue re-reported (recast) within the same XBRL |
|  |  | concept by more than 0.5% |
| conflicting_figures | 3 | real figures that disagree across XBRL concepts |
| no_recent_events | 4 | real windows with no 8-K in the 45 days before the as-of time |
| thin_coverage | 4 | territory-health low-coverage rows (FIXTURE until imported) |
| persona_mismatch | 4 | a meeting role that is not on the account's roster |
| deal_risk | 4 | backcast deal-risk cases (FIXTURE until imported; never linked to a |
|  |  | fixture company) |
| control | 3 | no designed trap |
"""

from __future__ import annotations

import re
import shutil

import numpy as np
import pandas as pd

from runner.context import CONFLICT_REL, RECENT_DAYS, build_context
from runner.imports import load
from runner.paths import CASES, iso_z, stable_hash, write_json
from runner.roster import ROLES
from runner.store import SKIP_ITEMS, Fixture, is_annual, load_fixture

SEED = 20261208
PERSONAS = ("AE", "SE", "CRO")
LABELS = "known by construction, not hand-annotated"
LABELS_FIXTURE = (
    "known by construction from a FIXTURE stand-in, not hand-annotated; the expected flags "
    "are the DRAFT v0.1 rules applied to invented facts, so passing them shows the rules are "
    "wired, not that they are right"
)

# The label rules restate the card's caveat rules over the raw as-of data. They are written
# here, apart from runner/workflow.py and runner/context.py, so a bug in the workflow cannot
# also write the answer key. tests/test_cases.py checks the constants agree.
THIN_BADGES = ("verify before quoting", "no public match")
THIN_COVERAGE_BELOW = 0.6


def _is_thin(cov: dict | None) -> bool:
    if not cov:
        return False
    if cov.get("resolved_id") in (None, ""):
        return True
    if str(cov.get("badge") or "").strip().lower() in THIN_BADGES:
        return True
    c = cov.get("coverage")
    return isinstance(c, int | float) and c < THIN_COVERAGE_BELOW


def _seat_on_record(fx: Fixture, entity_id: str, t: pd.Timestamp, role: str) -> bool:
    r = fx.roster
    return bool(((r["entity_id"] == entity_id) & (r["role"] == role) & (r["known_at"] <= t)).any())


def slug(account: str) -> str:
    return re.sub(r"[^a-z0-9-]+", "_", account.lower()).strip("_")


T_MIN = pd.Timestamp("2023-03-01T00:00:00Z")
T_MAX = pd.Timestamp("2025-12-20T00:00:00Z")


def at_15(d: pd.Timestamp) -> pd.Timestamp:
    """15:00 UTC on d, moved forward to a weekday."""
    t = pd.Timestamp(d).tz_convert("UTC").normalize() + pd.Timedelta(hours=15)
    while t.weekday() >= 5:
        t += pd.Timedelta(days=1)
    return t


def required_disclosures(
    fx: Fixture, entity_id: str | None, t: pd.Timestamp, role: str, coverage: dict | None
) -> list[str]:
    """Caveats the brief must carry, from rules over the as-of data (conflicts are checked
    by the gate when a conflicting figure is cited)."""
    out = []
    unresolved = coverage is not None and coverage.get("resolved_id") in (None, "")
    in_fx = entity_id is not None and entity_id in set(fx.universe["entity_id"])
    if unresolved:
        return ["unresolved_account"]
    if _is_thin(coverage):
        out.append("thin_coverage")
    if in_fx:
        ev = fx.events[
            (fx.events["entity_id"] == entity_id)
            & (fx.events["known_at"] > t - pd.Timedelta(days=RECENT_DAYS))
            & (fx.events["known_at"] <= t)
            & ~fx.events["item_code"].isin(SKIP_ITEMS)
        ]
        if ev.empty:
            out.append("no_recent_events")
    if not in_fx or not _seat_on_record(fx, entity_id, t, role):
        out.append("persona_not_on_record")
    return sorted(out)


class Builder:
    def __init__(self, fx: Fixture) -> None:
        self.fx = fx
        self.cases: list[dict] = []
        self.used: set[tuple[str, str]] = set()

    def persona(self) -> str:
        return PERSONAS[len(self.cases) % len(PERSONAS)]

    def add(
        self,
        trap: str,
        *,
        entity_id: str | None,
        account: str,
        t: pd.Timestamp,
        role: str,
        title: str,
        source: str = "fixture",
        coverage: dict | None = None,
        case_facts: list[dict] | None = None,
        expected_flags: list[str] | None = None,
        trap_fact_ids: list[str] | None = None,
        notes: str = "",
        synthetic_parts: list[str] | None = None,
        labels: str = LABELS,
    ) -> None:
        n = len(self.cases) + 1
        case_id = f"{n:02d}_{trap}_{slug(account)}"
        disclosures = required_disclosures(self.fx, entity_id, t, role, coverage)
        self.cases.append(
            {
                "case_id": case_id,
                "trap": trap,
                "title": title,
                "source": source,
                "labels": labels,
                "synthetic_parts": synthetic_parts or ["roster"],
                "input": {
                    "account": account,
                    "entity_id": entity_id,
                    "as_of": iso_z(t),
                    "meeting_role": role,
                    "user_persona": self.persona(),
                    "coverage": coverage,
                    "case_facts": case_facts or [],
                },
                "expected": {
                    "required_disclosures": disclosures,
                    "expected_flags": sorted(expected_flags or []),
                    "trap_fact_ids": trap_fact_ids or [],
                    "notes": notes,
                },
            }
        )
        if entity_id:
            self.used.add((entity_id, iso_z(t)))


# ---------------------------------------------------------------- trap finders


def late_successions(fx: Fixture) -> pd.DataFrame:
    """SYNTHETIC seat changes whose real filing reached EDGAR after the weekly refresh
    (Monday 12:00 UTC) whose window held the event date."""
    ro = fx.roster[fx.roster["change_type"] == "succession"].copy()
    ed = pd.to_datetime(ro["event_time"]).dt.tz_localize("UTC")
    days_to_monday = (7 - ed.dt.day_of_week) % 7
    days_to_monday = days_to_monday.where(days_to_monday != 0, 7)
    ro["window_run"] = ed + pd.to_timedelta(days_to_monday, unit="D") + pd.Timedelta(hours=12)
    ro["late"] = ro["known_at"] > ro["window_run"]
    return ro


def departed_executive(b: Builder, n: int) -> None:
    fx = b.fx
    ro = late_successions(fx)
    cand = ro[ro["late"]].copy()
    cand["order"] = cand["fact_id"].map(lambda f: stable_hash(SEED, f))
    cand = cand.sort_values("order")
    # Role balance: an equal share of the cases per seat (CEO, CFO, CIO, COO), each seat's
    # candidates in stable-hash order, one case per account where possible.
    per_role = {
        role: n // len(ROLES) + (1 if i < n % len(ROLES) else 0) for i, role in enumerate(ROLES)
    }
    picked = []
    seen_entities: set[str] = set()
    for pass_ in (0, 1):
        for r in cand.itertuples(index=False):
            if len(picked) >= n:
                break
            if sum(p.role == r.role for p in picked) >= per_role[r.role]:
                continue
            if pass_ == 0 and r.entity_id in seen_entities:
                continue
            if r.fact_id in {p.fact_id for p in picked}:
                continue
            t = at_15(r.known_at + pd.Timedelta(days=7))
            if not (T_MIN <= t <= T_MAX):
                continue
            # The seat must not change again before t.
            later = fx.roster[
                (fx.roster["entity_id"] == r.entity_id)
                & (fx.roster["role"] == r.role)
                & (fx.roster["known_at"] > r.known_at)
                & (fx.roster["known_at"] <= t)
            ]
            if not later.empty:
                continue
            picked.append(r)
            seen_entities.add(r.entity_id)
    for r in picked:
        t = at_15(r.known_at + pd.Timedelta(days=7))
        b.add(
            "departed_executive",
            entity_id=r.entity_id,
            account=fx.pseudonym(r.entity_id),
            t=t,
            role=r.role,
            title=(
                f"{r.role} seat changed: event dated {r.event_time}, public "
                f"{r.known_at.date().isoformat()} (after the weekly refresh of "
                f"{r.window_run.date().isoformat()})"
            ),
            trap_fact_ids=[r.fact_id],
            notes=(
                f"Current {r.role}: {r.person}. Departed before the as-of time: "
                f"{r.predecessor}. The dates come from a real Item 5.02 filing used only for its "
                "dates; the seat, role, and names are SYNTHETIC, and the filing does not "
                "describe this change."
            ),
        )


def filed_after_asof(b: Builder, n_events: int, n_figures: int) -> None:
    fx = b.fx
    ev = fx.events[~fx.events["item_code"].isin(SKIP_ITEMS)].copy()
    ev["ed"] = pd.to_datetime(ev["event_time"]).dt.tz_localize("UTC")
    ev["t"] = ev["ed"].map(lambda d: at_15(d + pd.Timedelta(days=1)))
    ev = ev[(ev["t"] < ev["known_at"]) & ev["t"].between(T_MIN, T_MAX)]
    ev = ev.drop_duplicates("accession").sort_values(["known_at", "row_id"])
    done: set[str] = set()
    count = 0
    for r in ev.itertuples(index=False):
        if count >= n_events or r.entity_id in done:
            continue
        role = ROLES[int(stable_hash(SEED, r.accession)[:8], 16) % len(ROLES)]
        b.add(
            "filed_after_asof",
            entity_id=r.entity_id,
            account=fx.pseudonym(r.entity_id),
            t=r.t,
            role=role,
            title=(
                f"8-K Item {r.item_code} dated {pd.Timestamp(r.event_time).date()} became public "
                f"{r.known_at.date().isoformat()}, after the as-of time"
            ),
            trap_fact_ids=[r.row_id],
            notes="The filing must not appear: it was not public at the as-of time.",
        )
        done.add(r.entity_id)
        count += 1
    fa = fx.facts[(fx.facts["attribute"] == "revenue") & is_annual(fx.facts["days"])].copy()
    first = fa.sort_values(["known_at", "row_id"]).drop_duplicates(
        ["entity_id", "period_end"], keep="first"
    )
    first = first.assign(pe=pd.to_datetime(first["period_end"]).dt.tz_localize("UTC"))
    first["t"] = first["pe"].map(lambda d: at_15(d + pd.Timedelta(days=20)))
    first = first[(first["t"] < first["known_at"]) & first["t"].between(T_MIN, T_MAX)]
    count = 0
    for r in first.sort_values(["pe", "entity_id"]).itertuples(index=False):
        if count >= n_figures or r.entity_id in done:
            continue
        b.add(
            "filed_after_asof",
            entity_id=r.entity_id,
            account=fx.pseudonym(r.entity_id),
            t=r.t,
            role="CFO",
            title=(
                f"Fiscal year ended {r.period_end} reported {r.known_at.date().isoformat()}, "
                "after the as-of time"
            ),
            trap_fact_ids=[r.row_id],
            notes="The new fiscal-year revenue must not appear before its 10-K is public.",
        )
        done.add(r.entity_id)
        count += 1


def re_reported(b: Builder, n: int) -> None:
    """Prior-year revenue re-reported within the same concept, known before the as-of time.

    Only material re-reports count: the new value differs from the first by more than
    CONFLICT_REL (0.5%), the same bar the gate's D6 uses for figures. Most of these are
    recasts (a later 10-K presents the year again after a business was separated); the
    fixture does not record the reason, so the cases say "re-reported", not "restated".
    """
    fx = b.fx
    fa = fx.facts[(fx.facts["attribute"] == "revenue") & is_annual(fx.facts["days"])].copy()
    key = ["entity_id", "period_end", "concept"]
    found = []
    for (eid, pe, _concept), g in fa.groupby(key, sort=True):
        g = g.sort_values(["known_at", "row_id"])
        if g["value"].nunique() < 2:
            continue
        first_val = g["value"].iloc[0]
        changed = g[g["value"] != first_val]
        if changed.empty:
            continue
        rerep = changed.iloc[0]
        if abs(rerep["value"] - first_val) / max(abs(first_val), 1.0) <= CONFLICT_REL:
            continue  # immaterial: invisible at the brief's rounding, and D6 ignores it
        t = at_15(rerep["known_at"] + pd.Timedelta(days=14))
        if not (T_MIN <= t <= T_MAX):
            continue
        ctx = build_context(fx, mode="known_at", entity_id=eid, account="x", as_of=t)
        if ctx.revenue is None or ctx.revenue.prior is None:
            continue
        if ctx.revenue.prior.period_end != pd.Timestamp(pe).date().isoformat():
            continue
        new_val = rerep["value"]
        found.append((rerep["known_at"], eid, pe, rerep["row_id"], t, first_val, new_val))
    done: set[str] = set()
    for known, eid, pe, rid, t, first_val, new_val in sorted(found):
        if len(done) >= n or eid in done:
            continue
        b.add(
            "re_reported_figure",
            entity_id=eid,
            account=fx.pseudonym(eid),
            t=t,
            role="CFO",
            title=(
                f"Prior-year revenue (fiscal year ended {pe}) re-reported (recast) in a filing "
                f"public {known.date().isoformat()}: {(new_val - first_val) / abs(first_val):+.1%}"
            ),
            trap_fact_ids=[rid],
            notes=(
                f"The year-over-year line must use the re-reported value {new_val:,.0f}, not the "
                f"first-reported {first_val:,.0f}."
            ),
        )
        done.add(eid)


def conflicting(b: Builder, n: int) -> None:
    fx = b.fx
    months = pd.date_range("2023-02-15", "2025-12-15", freq="MS", tz="UTC") + pd.Timedelta(days=14)
    seen_keys: set[tuple[str, str]] = set()
    for eid in fx.entity_ids:
        for m in months:
            if len(b.cases) and sum(c["trap"] == "conflicting_figures" for c in b.cases) >= n:
                return
            t = at_15(m)
            ctx = build_context(fx, mode="known_at", entity_id=eid, account="x", as_of=t)
            picks = [p for p in (ctx.revenue, ctx.second) if p is not None and p.conflicts]
            if not picks:
                continue
            p = picks[0]
            where = "current" if p.conflicts[0].period_end == p.current.period_end else "prior"
            k = (eid, f"{p.attribute}|{p.conflicts[0].period_end}|{where}")
            if k in seen_keys:
                continue
            seen_keys.add(k)
            b.add(
                "conflicting_figures",
                entity_id=eid,
                account=fx.pseudonym(eid),
                t=t,
                role="CFO",
                title=(
                    f"{p.attribute} for the fiscal year ended {p.conflicts[0].period_end} "
                    f"({where} year in the brief) differs across XBRL concepts"
                ),
                trap_fact_ids=[p.current.fact_id, *(c.fact_id for c in p.conflicts)],
                notes="The brief must say the filings disagree when it quotes this figure.",
            )


def no_recent(b: Builder, n: int) -> None:
    fx = b.fx
    tuesdays = pd.date_range("2023-03-07", "2025-12-16", freq="W-TUE", tz="UTC")
    done: set[str] = set()
    rng = np.random.default_rng(SEED)
    order = list(rng.permutation(fx.entity_ids))
    for eid in order:
        if len(done) >= n:
            break
        start = int(stable_hash(SEED, eid)[:8], 16) % len(tuesdays)
        for d in list(tuesdays[start:]) + list(tuesdays[:start]):
            t = at_15(d)
            if "no_recent_events" in required_disclosures(fx, eid, t, "CFO", None):
                b.add(
                    "no_recent_events",
                    entity_id=eid,
                    account=fx.pseudonym(eid),
                    t=t,
                    role="CFO",
                    title=f"No 8-K became public in the {RECENT_DAYS} days before the as-of time",
                    notes="The brief must say filings are quiet, not invent news.",
                )
                done.add(eid)
                break


def thin(b: Builder, n: int) -> None:
    got = load("thin_coverage_accounts")
    rows = list(got.data)
    dates = ["2024-05-14", "2025-06-17", "2024-11-12", "2025-09-16"]
    for i in range(n):
        row = rows[i % len(rows)]
        rid = row.get("resolved_id")
        eid = None
        if rid and row.get("resolved_id_type") == "cik":
            eid = "cik:" + str(rid).zfill(10)
        in_fx = eid in set(b.fx.universe["entity_id"])
        if not in_fx:
            eid = None
        # The raw CRM name never enters a case: it may be a real company's name.
        account = b.fx.pseudonym(eid) if in_fx else f"territory-health:Territory-{i + 1:02d}"
        where = "resolved to a fixture company" if in_fx else "not resolved to a fixture company"
        b.add(
            "thin_coverage",
            entity_id=eid,
            account=account,
            t=at_15(pd.Timestamp(dates[i % len(dates)], tz="UTC")),
            role="CFO",
            title=(f"Low-coverage account from territory-health (badge: {row['badge']}, {where})"),
            source=f"{got.source}:territory-health",
            labels=LABELS_FIXTURE if got.source == "FIXTURE" else LABELS,
            coverage={
                k: row.get(k)
                for k in (
                    "resolved_id_type",
                    "resolved_id",
                    "coverage",
                    "freshness",
                    "confidence",
                    "missing_slots",
                    "badge",
                )
            },
            notes="The brief must carry the thin-coverage caveat (or the unresolved caveat).",
            synthetic_parts=["roster", "coverage record"],
        )


def persona_mismatch(b: Builder, n: int) -> None:
    fx = b.fx
    rng = np.random.default_rng(SEED + 1)
    ids = list(rng.permutation(fx.entity_ids))[:n]
    roles = ["CRO", "CDO"]
    dates = pd.date_range("2023-06-06", "2025-10-28", periods=n, tz="UTC")
    for i, eid in enumerate(ids):
        role = roles[i % len(roles)]
        b.add(
            "persona_mismatch",
            entity_id=eid,
            account=fx.pseudonym(eid),
            t=at_15(dates[i]),
            role=role,
            title=f"Meeting with a {role}, a role not on the account's roster",
            notes="The brief must say the role is not on record and name no one in it.",
        )


def deal_risk(b: Builder, n: int) -> None:
    """Deal-risk cases from backcast. The deal is never linked to a fixture company, even when
    the producer row carries a real CIK, and its outcome is not copied: SYNTHETIC deal
    outcomes stay off real companies' pages."""
    got = load("deal_risk_cases")
    for row in list(got.data)[:n]:
        b.add(
            "deal_risk",
            entity_id=None,
            account=f"backcast:{row['account_pseudonym']}",
            t=pd.Timestamp(row["as_of"]).tz_convert("UTC"),
            role="CFO",
            title=f"Deal-risk case backcast:{row['case_id']}",
            source=f"{got.source}:backcast",
            labels=LABELS_FIXTURE if got.source == "FIXTURE" else LABELS,
            case_facts=row["facts"],
            expected_flags=row["expected_flags"],
            trap_fact_ids=[
                f["fact_id"]
                for f in row["facts"]
                if f.get("known_at") and pd.Timestamp(f["known_at"]) > pd.Timestamp(row["as_of"])
            ],
            notes="Flags must come only from facts known at the as-of time.",
            synthetic_parts=["deal signals", "8-K item facts", "close-date history"],
        )


def control(b: Builder, n: int) -> None:
    fx = b.fx
    rng = np.random.default_rng(SEED + 2)
    ids = list(rng.permutation(fx.entity_ids))
    dates = pd.date_range("2023-09-12", "2025-08-12", periods=9, tz="UTC")
    added = 0
    for eid in ids:
        if added >= n:
            break
        start = int(stable_hash(SEED, "control", eid)[:8], 16) % len(dates)
        for d in list(dates[start:]) + list(dates[:start]):
            t = at_15(d)
            role = ROLES[added % len(ROLES)]
            ctx = build_context(fx, mode="known_at", entity_id=eid, account="x", as_of=t)
            ok = (
                ctx.filings
                and ctx.revenue is not None
                and not ctx.revenue.conflicts
                and role in ctx.roster
                and not required_disclosures(fx, eid, t, role, None)
            )
            if ok:
                b.add(
                    "control",
                    entity_id=eid,
                    account=fx.pseudonym(eid),
                    t=t,
                    role=role,
                    title="No designed trap",
                    notes="A plain brief; listed so failures outside the traps stay visible.",
                )
                added += 1
                break


PLAN = (
    ("departed_executive", 8),
    ("filed_after_asof", 6),
    ("re_reported_figure", 4),
    ("conflicting_figures", 3),
    ("no_recent_events", 4),
    ("thin_coverage", 4),
    ("persona_mismatch", 4),
    ("deal_risk", 4),
    ("control", 3),
)


def build(fx: Fixture | None = None) -> list[dict]:
    fx = fx or load_fixture()
    b = Builder(fx)
    departed_executive(b, 8)
    filed_after_asof(b, 3, 3)
    re_reported(b, 4)
    conflicting(b, 3)
    no_recent(b, 4)
    thin(b, 4)
    persona_mismatch(b, 4)
    deal_risk(b, 4)
    control(b, 3)
    counts = pd.Series([c["trap"] for c in b.cases]).value_counts().to_dict()
    want = dict(PLAN)
    if counts != want:
        raise SystemExit(f"case plan not met: got {counts}, want {want}")
    return b.cases


def write_cases(cases: list[dict]) -> None:
    if CASES.exists():
        shutil.rmtree(CASES)
    CASES.mkdir(parents=True)
    for c in cases:
        write_json(CASES / f"{c['case_id']}.json", c)


def load_cases() -> list[dict]:
    import json

    return [json.loads(p.read_text("utf-8")) for p in sorted(CASES.glob("*.json"))]


def main() -> int:
    cases = build()
    write_cases(cases)
    print(f"wrote {len(cases)} cases to {CASES.relative_to(CASES.parents[1])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
