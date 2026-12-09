"""Export every citable row as one JSONL index for the Rust gate.

One line per row: the stable fact id the brief cites, the entity, when it became public
(`known_at`), what it says, and two keys the gate uses for currency checks:

- `supersede_key`: rows that describe the same thing. A row is stale at time t when another
  row with the same key, a different value, and a later known_at (still at or before t)
  exists. A re-reported figure within the same XBRL concept, or a later seat change for the same
  role, supersedes the earlier row.
- `conflict_key`: figures for the same attribute and period across XBRL concepts. Two concepts
  that disagree are a conflict the brief must disclose, not a re-report.
"""

from __future__ import annotations

import json
import math

import pandas as pd

from runner.paths import FIXTURE, date_str, iso_z
from runner.store import Fixture, load_fixture

INDEX_FILE = "fact_index.jsonl"


def _opt(v: object) -> object:
    """None for pandas' missing values (NaN, None, NaT), else the value."""
    if v is None:
        return None
    try:
        return None if pd.isna(v) else v
    except (TypeError, ValueError):
        return v


def _num(v: float) -> float:
    if v is None or (isinstance(v, float) and math.isnan(v)):
        raise ValueError("missing numeric value")
    return float(v)


def event_rows(fx: Fixture) -> list[dict]:
    out = []
    for r in fx.events.itertuples(index=False):
        out.append(
            {
                "fact_id": r.row_id,
                "entity_id": r.entity_id,
                "kind": "event",
                "attribute": r.event_type,
                "item_code": r.item_code,
                "label": r.item_title,
                "event_time": date_str(r.event_time),
                "known_at": iso_z(r.known_at),
                "accession": r.accession,
                "source_url": r.source_url,
                "supersede_key": f"event|{r.row_id}",
                "conflict_key": None,
                "value_num": None,
                "value_text": r.item_code,
                "unit": None,
                "is_synthetic": bool(r.is_synthetic),
            }
        )
    return out


def figure_rows(fx: Fixture) -> list[dict]:
    out = []
    for r in fx.facts.itertuples(index=False):
        base = f"{r.entity_id}|{r.attribute}|{date_str(r.period_start)}|{date_str(r.period_end)}"
        base += f"|{r.unit}"
        out.append(
            {
                "fact_id": r.row_id,
                "entity_id": r.entity_id,
                "kind": "figure",
                "attribute": r.attribute,
                "label": f"{r.attribute} {date_str(r.period_start)} to {date_str(r.period_end)}",
                "period_start": date_str(r.period_start),
                "event_time": date_str(r.period_end),
                "known_at": iso_z(r.known_at),
                "accession": r.accession,
                "source_url": r.source_url,
                "concept": r.concept,
                "form": r.form,
                "supersede_key": f"figure|{base}|{r.concept}",
                "conflict_key": f"figure|{base}",
                "value_num": _num(r.value),
                "value_text": None,
                "unit": r.unit,
                "is_synthetic": bool(r.is_synthetic),
            }
        )
    return out


def roster_rows(fx: Fixture) -> list[dict]:
    out = []
    for r in fx.roster.itertuples(index=False):
        out.append(
            {
                "fact_id": r.fact_id,
                "entity_id": r.entity_id,
                "kind": "roster",
                "attribute": f"roster:{r.role}",
                "label": f"{r.role} seat ({r.change_type})",
                "role": r.role,
                "person": r.person,
                "predecessor": _opt(r.predecessor),
                "event_time": r.event_time,
                "known_at": iso_z(r.known_at),
                "accession": _opt(r.accession),
                "source_url": _opt(r.source_url),
                "supersede_key": f"roster|{r.entity_id}|{r.role}",
                "conflict_key": None,
                "value_num": None,
                "value_text": r.person,
                "unit": None,
                "is_synthetic": True,
            }
        )
    return out


def build_index(fx: Fixture | None = None) -> list[dict]:
    fx = fx or load_fixture()
    rows = event_rows(fx) + figure_rows(fx) + roster_rows(fx)
    ids = [r["fact_id"] for r in rows]
    if len(ids) != len(set(ids)):
        dup = pd.Series(ids).value_counts()
        raise ValueError(f"duplicate fact ids: {list(dup[dup > 1].index[:5])}")
    return sorted(rows, key=lambda r: r["fact_id"])


def write_index(fx: Fixture | None = None) -> int:
    """Compact JSONL: sorted keys, no spaces, null fields left out, NaN refused."""
    rows = build_index(fx)
    path = FIXTURE / INDEX_FILE
    with path.open("w", encoding="utf-8") as fh:
        for r in rows:
            r = {k: v for k, v in r.items() if v is not None}
            fh.write(json.dumps(r, sort_keys=True, separators=(",", ":"), allow_nan=False))
            fh.write("\n")
    return len(rows)
