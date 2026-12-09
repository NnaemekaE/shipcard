"""SYNTHETIC seller-event stream and the dismissal-to-regression loop.

Twelve weeks of meetings over the fixture accounts. Weeks 1 to 6 are served by v0 (the
version before the fix, event-date context); week 7 on by v1. Each brief is checked by the
gate (`shipcard-gate check`), and the seller's reaction is drawn from ASSUMPTION rates in
feedback/params.yaml that depend only on what the gate found:

- a visible factual error (a stale row, a wrong or uncheckable fact) makes a dismissal likely,
  with reason "stale" (D6) or "wrong_fact" (D2, D3, D4);
- any other brief is mostly accepted, sometimes adjusted, sometimes dismissed for a
  non-factual reason (or, rarely, "wrong_fact" from a seller who misremembers).

"wrong_fact" and "stale" dismissals of a brief with a visible error are exported with an
evidence snapshot to evals/regressions/SYNTHETIC_regressions.jsonl as gate-runnable cases, so
the next gate run includes them. A wrong-fact dismissal the gate cannot reproduce is not
exported; it stays in the events for a person to triage. A dismissal of the same error (same
account, role, error classes, and failing facts) as an earlier export is linked to that case
instead of exported again, so the queue holds distinct errors. Everything here is SYNTHETIC: it
shows the loop's mechanics, not any real seller's behavior. Because reactions are drawn from
the gate's own findings, the drop in dismissals after the switch to v1 holds by construction.

Stages (see the Makefile):
  python -m feedback.generator briefs   # meetings and briefs -> runs/stream/
  shipcard-gate check ...               # gate findings -> runs/stream/checks_SYNTHETIC.jsonl
  python -m feedback.generator events   # reactions, regressions, events parquet
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import yaml

from asofkit.store import write_parquet
from runner.cases import LABELS, required_disclosures
from runner.paths import FEEDBACK, REGRESSIONS, RUNS, iso_z, read_jsonl, stable_hash, write_jsonl
from runner.sampler import load_sampler_config
from runner.store import Fixture, load_fixture
from runner.workflow import load_versions, run_case

STREAM = RUNS / "stream"
CASES_FILE = STREAM / "cases_SYNTHETIC.jsonl"
BRIEFS_FILE = STREAM / "briefs_SYNTHETIC.jsonl"
CHECKS_FILE = STREAM / "checks_SYNTHETIC.jsonl"
EVENTS_FILE = FEEDBACK / "SYNTHETIC_events.parquet"
REGRESSIONS_FILE = REGRESSIONS / "SYNTHETIC_regressions.jsonl"
PARAMS_FILE = FEEDBACK / "params.yaml"
VISIBLE = ("D2", "D3", "D4", "D6")  # errors a seller can see in the text
BLOCKING = ("D1", "D2", "D3", "D4", "D5", "D6")


@dataclass(frozen=True)
class Params:
    seed: int
    weeks: int
    first_week: pd.Timestamp
    switch_week: int
    meetings_per_week: int
    hour_lo: int
    hour_hi: int
    roles: dict[str, float]
    personas: dict[str, float]
    reactions: dict[str, dict[str, float]]
    clean_dismiss_reasons: dict[str, float]
    export_reasons: tuple[str, ...]


def load_params(path: Path = PARAMS_FILE) -> Params:
    raw = yaml.safe_load(path.read_text("utf-8"))
    lo, hi = raw["meeting_hour_utc"]
    return Params(
        seed=int(raw["seed"]),
        weeks=int(raw["weeks"]),
        first_week=pd.Timestamp(raw["first_week"], tz="UTC"),
        switch_week=int(raw["switch_week"]),
        meetings_per_week=int(raw["meetings_per_week"]),
        hour_lo=int(lo),
        hour_hi=int(hi),
        roles={str(k): float(v) for k, v in raw["roles"].items()},
        personas={str(k): float(v) for k, v in raw["personas"].items()},
        reactions={k: {a: float(b) for a, b in v.items()} for k, v in raw["reactions"].items()},
        clean_dismiss_reasons={str(k): float(v) for k, v in raw["clean_dismiss_reasons"].items()},
        export_reasons=tuple(raw["export_reasons"]),
    )


def _choice(rng: np.random.Generator, weights: dict[str, float]) -> str:
    keys = list(weights)
    p = np.array([weights[k] for k in keys], dtype=float)
    return keys[int(rng.choice(len(keys), p=p / p.sum()))]


def version_for(week: int, p: Params) -> str:
    return "v0" if week < p.switch_week else "v1"


def meetings(fx: Fixture, p: Params) -> list[dict]:
    """SYNTHETIC meetings, as gate-runnable cases (trap "stream")."""
    rng = np.random.default_rng(p.seed)
    ids = fx.entity_ids
    out = []
    for w in range(1, p.weeks + 1):
        monday = p.first_week + pd.Timedelta(days=7 * (w - 1))
        for m in range(p.meetings_per_week):
            eid = ids[int(rng.integers(len(ids)))]
            day = int(rng.integers(5))
            hour = int(rng.integers(p.hour_lo, p.hour_hi + 1))
            t = monday + pd.Timedelta(days=day, hours=hour)
            role = _choice(rng, p.roles)
            persona = _choice(rng, p.personas)
            account = fx.pseudonym(eid)
            case_id = f"stream_w{w:02d}_m{m + 1:02d}_{account.lower()}"
            out.append(
                {
                    "case_id": case_id,
                    "trap": "stream",
                    "title": f"SYNTHETIC meeting, week {w}",
                    "source": "SYNTHETIC stream",
                    "labels": LABELS,
                    "synthetic_parts": ["meeting", "roster"],
                    "week": w,
                    "input": {
                        "account": account,
                        "entity_id": eid,
                        "as_of": iso_z(t),
                        "meeting_role": role,
                        "user_persona": persona,
                        "coverage": None,
                        "case_facts": [],
                    },
                    "expected": {
                        "required_disclosures": required_disclosures(fx, eid, t, role, None),
                        "expected_flags": [],
                        "trap_fact_ids": [],
                        "notes": "SYNTHETIC meeting from the seller-event stream.",
                    },
                }
            )
    return out


def stage_briefs(p: Params) -> int:
    fx = load_fixture()
    versions = load_versions()
    cfg = load_sampler_config()
    cases = meetings(fx, p)
    traces = []
    for c in cases:
        v = versions[version_for(c["week"], p)]
        brief = run_case(fx, c, v, 0, cfg, live=True)
        traces.append(
            {
                "case_id": c["case_id"],
                "version": "stream",
                "run": 0,
                "source": "reference",
                "model": None,
                "served_version": v.name,
                "brief": brief.model_dump(mode="json"),
            }
        )
    write_jsonl(CASES_FILE, cases)
    write_jsonl(BRIEFS_FILE, traces)
    print(f"stream: {len(cases)} SYNTHETIC meetings over {p.weeks} weeks -> {STREAM.name}/")
    return 0


def _visible(classes: list[str]) -> list[str]:
    return [c for c in classes if c.split(":", 1)[0] in VISIBLE]


def react(p: Params, case_id: str, classes: list[str]) -> tuple[str, str | None]:
    rng = np.random.default_rng(int(stable_hash(p.seed, "react", case_id)[:16], 16))
    visible = _visible(classes)
    if visible:
        reaction = _choice(rng, p.reactions["error_brief"])
        if reaction != "dismissed":
            return reaction, None
        stale = any(c.startswith("D6") for c in visible)
        return reaction, "stale" if stale else "wrong_fact"
    reaction = _choice(rng, p.reactions["clean_brief"])
    if reaction != "dismissed":
        return reaction, None
    return reaction, _choice(rng, p.clean_dismiss_reasons)


def stage_events(p: Params) -> int:
    cases = {c["case_id"]: c for c in read_jsonl(CASES_FILE)}
    briefs = {t["case_id"]: t for t in read_jsonl(BRIEFS_FILE)}
    checks = {r["case_id"]: r for r in read_jsonl(CHECKS_FILE)}
    rows, regressions = [], []
    seen: dict[tuple, dict] = {}
    for cid, c in cases.items():
        chk = checks[cid]
        classes = sorted({f["class"] for f in chk["failures"]})
        blocking_ok = all(chk["results"].get(k, True) for k in BLOCKING)
        reaction, reason = react(p, cid, classes)
        week = int(c["week"])
        event_id = "evt_" + stable_hash(p.seed, cid)[:12]
        reg_id = None
        err = sorted(_visible(classes))
        # Only an error the gate can reproduce becomes a regression case. A wrong-fact
        # dismissal of a brief the gate passed stays in the event log for a person to triage.
        exported = reaction == "dismissed" and reason in p.export_reasons and bool(err)
        key = (
            c["input"]["entity_id"],
            c["input"]["meeting_role"],
            tuple(err),
            tuple(sorted({f["fact_id"] for f in chk["failures"] if f.get("fact_id")})),
        )
        if exported and key in seen:
            prior = seen[key]
            prior["origin"]["duplicate_dismissals"] += 1
            reg_id, exported = prior["case_id"], False
        elif exported:
            reg_id = f"reg_{event_id}"
            failing = {f.get("sentence") for f in chk["failures"]}
            snapshot = [
                {"id": s["id"], "text": s["text"], "citations": s["citations"]}
                for s in briefs[cid]["brief"]["sentences"]
                if s["id"] in failing
            ]
            regressions.append(
                {
                    "case_id": reg_id,
                    "trap": "regression",
                    "title": (
                        f"Dismissed as {reason} in week {week} ({briefs[cid]['served_version']})"
                    ),
                    "source": "SYNTHETIC stream",
                    "labels": LABELS,
                    "synthetic_parts": ["meeting", "roster", "seller event"],
                    "input": c["input"],
                    "expected": {
                        **c["expected"],
                        "trap_fact_ids": sorted(
                            {f["fact_id"] for f in chk["failures"] if f.get("fact_id")}
                        ),
                        "notes": "Exported from a SYNTHETIC dismissal; the brief must not repeat "
                        "the error recorded in origin.error_classes.",
                    },
                    "origin": {
                        "event_id": event_id,
                        "week": week,
                        "version": briefs[cid]["served_version"],
                        "reason": reason,
                        "error_classes": err,
                        "source_case": cid,
                        "duplicate_dismissals": 0,
                    },
                    "evidence_snapshot": {
                        "as_of": c["input"]["as_of"],
                        "sentences": snapshot,
                        "findings": [
                            {k: f.get(k) for k in ("class", "fact_id", "detail")}
                            for f in chk["failures"]
                        ],
                    },
                    "is_synthetic": True,
                }
            )
            seen[key] = regressions[-1]
        rows.append(
            {
                "event_id": event_id,
                "week": week,
                "week_start": (p.first_week + pd.Timedelta(days=7 * (week - 1))).date().isoformat(),
                "meeting_id": cid,
                "account": c["input"]["account"],
                "entity_id": c["input"]["entity_id"],
                "as_of": c["input"]["as_of"],
                "meeting_role": c["input"]["meeting_role"],
                "user_persona": c["input"]["user_persona"],
                "version": briefs[cid]["served_version"],
                "checks_passed": bool(blocking_ok),
                "visible_error": bool(_visible(classes)),
                "failed_classes": ",".join(classes),
                "reaction": reaction,
                "reason": reason,
                "exported": exported,
                "regression_case_id": reg_id,
                "is_synthetic": True,
            }
        )
    df = pd.DataFrame(rows).sort_values(["week", "meeting_id"], kind="stable")
    write_parquet(pa.Table.from_pandas(df, preserve_index=False), EVENTS_FILE)
    write_jsonl(REGRESSIONS_FILE, regressions)
    print(
        f"events: {len(df)} SYNTHETIC seller events -> {EVENTS_FILE.name}; "
        f"{len(regressions)} regression cases -> "
        f"{REGRESSIONS_FILE.relative_to(REGRESSIONS.parents[1])}"
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="SYNTHETIC seller-event stream.")
    ap.add_argument("stage", choices=["briefs", "events"])
    args = ap.parse_args(argv)
    p = load_params()
    return stage_briefs(p) if args.stage == "briefs" else stage_events(p)


if __name__ == "__main__":
    raise SystemExit(main())
