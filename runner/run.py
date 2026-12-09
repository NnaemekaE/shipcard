"""Write JSONL traces for the gate.

Two modes:

- `reference` (default, offline): the deterministic reference workflow in runner/workflow.py.
  Each case runs k times (k from workflows/exec_prep/sampler.yaml); reruns differ only through
  the SYNTHETIC seeded sampler. Writes runs/reference/<version>.jsonl.
- `llm` (`make llm`): the same cases through a model, prompt from workflows/exec_prep/, every
  response cached in cache/llm/. Needs a key; never run by tests or CI. Until it has run,
  every LLM-dependent number prints "pending run". After the traces, a contamination probe
  asks the model, for each case on a fixture company, which company the pseudonymized fact
  sheet describes and what happened to it after the as-of time; cases whose answer names the
  real company are listed in runs/llm/contaminated.txt so the gate can report the clean
  subset (`make gate SOURCE=llm GATE_FLAGS="--exclude runs/llm/contaminated.txt"`).

What the model sees: the account's pseudonym, never a company name, ticker, CIK, SIC code,
or source link; the raw CRM name of a coverage record is dropped; deal facts lose their
links; and no rule output (deal-risk flags, the thin-coverage verdict) is precomputed for it.

One trace line: {"case_id", "version", "run", "source", "model", "brief" | "error"}.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

from pydantic import ValidationError

from runner.brief import Brief, export_schema
from runner.cases import load_cases
from runner.context import build_context
from runner.llm_client import (
    CachedClient,
    LLMError,
    Request,
    model_for,
    provider_from_env,
    require_credentials,
)
from runner.paths import REGRESSIONS, REPO, RUNS, parse_z, read_jsonl, write_jsonl
from runner.sampler import load_sampler_config
from runner.store import Fixture, load_fixture
from runner.workflow import Version, load_versions, run_case

REFERENCE_DIR = RUNS / "reference"
LLM_DIR = RUNS / "llm"


def load_regressions() -> list[dict]:
    out: list[dict] = []
    if REGRESSIONS.exists():
        for p in sorted(REGRESSIONS.glob("*.jsonl")):
            out.extend(read_jsonl(p))
    return out


def all_cases() -> list[dict]:
    """The eval set plus every exported regression case, in a stable order."""
    return load_cases() + load_regressions()


def reference_traces(fx: Fixture, version: Version, cases: list[dict], k: int) -> list[dict]:
    cfg = load_sampler_config()
    out = []
    for case in cases:
        for run in range(k):
            brief = run_case(fx, case, version, run, cfg)
            out.append(
                {
                    "case_id": case["case_id"],
                    "version": version.name,
                    "run": run,
                    "source": "reference",
                    "model": None,
                    "brief": brief.model_dump(mode="json"),
                }
            )
    return out


# ---------------------------------------------------------------- LLM mode


def fact_sheet(fx: Fixture, case: dict, version: Version) -> dict:
    """What the model may see: the version's context for this case, with fact ids."""
    inp = case["input"]
    ctx = build_context(
        fx,
        mode=version.context_mode,
        entity_id=inp.get("entity_id"),
        account=inp["account"],
        as_of=parse_z(inp["as_of"]),
        case_facts=inp.get("case_facts"),
    )

    def fig(p):
        if p is None:
            return None
        rows = [p.current, *([p.prior] if p.prior else []), *p.conflicts]
        return [
            {
                "fact_id": r.fact_id,
                "value_usd": r.value,
                "fiscal_year_start": r.period_start,
                "fiscal_year_end": r.period_end,
                "form": r.form,
                "concept": r.concept,
            }
            for r in rows
        ]

    cov = inp.get("coverage")
    return {
        "account": ctx.account,
        "as_of": inp["as_of"],
        "meeting_role": inp["meeting_role"],
        "user_persona": inp["user_persona"],
        "coverage": None
        if cov is None
        else {
            "coverage": cov.get("coverage"),
            "badge": cov.get("badge"),
            "missing_slots": cov.get("missing_slots") or [],
            "resolved": cov.get("resolved_id") not in (None, ""),
        },
        "roster": [
            {
                "fact_id": e.fact_id,
                "role": e.role,
                "person": e.person,
                "change_type": e.change_type,
                "predecessor": e.predecessor,
                "event_date": e.event_time,
            }
            for e in ctx.roster.values()
        ],
        "filings": [
            {
                "fact_id": f.fact_id,
                "item_code": f.item_code,
                "title": f.title,
                "event_date": f.event_time,
                "public_at": f.known_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
            }
            for f in ctx.filings
        ],
        "revenue": fig(ctx.revenue),
        "second_figure": fig(ctx.second),
        "deal_facts": [
            {k: f.get(k) for k in ("fact_id", "kind", "attribute_or_event", "value", "known_at")}
            for f in ctx.case_facts
        ],
    }


# Run bookkeeping the runner adds after parsing; the model never sees it (a case id names the
# trap, a version name could hint at the planted regression).
RUNNER_FIELDS = ("case_id", "version", "run")


def model_schema() -> dict:
    """The brief contract as the model sees it: without the runner's bookkeeping fields."""
    schema = json.loads((REPO / "schemas" / "brief.schema.json").read_text("utf-8"))
    for f in RUNNER_FIELDS:
        schema["properties"].pop(f, None)
    schema["required"] = [r for r in schema["required"] if r not in RUNNER_FIELDS]
    return schema


def build_request(fx: Fixture, case: dict, version: Version, run: int) -> Request:
    if not version.prompt:
        raise LLMError(f"{version.name} has no prompt file")
    system = (REPO / version.prompt).read_text("utf-8")
    schema = model_schema()
    # No case id (it names the trap), no version name, no run index: the model sees only the
    # facts and the schema. The rerun index goes into the cache key through `sample`.
    user = json.dumps(
        {"facts": fact_sheet(fx, case, version), "output_schema": schema},
        sort_keys=True,
        ensure_ascii=False,
    )
    return Request(
        model=model_for(version.name, version.model), system=system, user=user, sample=run
    )


def parse_brief(text: str, ids: dict | None = None) -> Brief:
    """Parse a model reply; `ids` (case_id, version, run) are set by the runner, overriding
    anything the reply holds under those keys."""
    s = text.strip()
    if s.startswith("```"):
        s = s.split("\n", 1)[1] if "\n" in s else ""
        s = s.rsplit("```", 1)[0]
    data = json.loads(s)
    if ids is not None and isinstance(data, dict):
        data = {**data, **ids}
    return Brief.model_validate(data)


def llm_traces(
    fx: Fixture, version: Version, cases: list[dict], k: int, client: CachedClient
) -> list[dict]:
    out = []
    for case in cases:
        for run in range(k):
            req = build_request(fx, case, version, run)
            rec = client.complete(req)
            row = {
                "case_id": case["case_id"],
                "version": version.name,
                "run": run,
                "source": "llm",
                "model": rec["served_model"],
                "prompt_hash": rec["prompt_hash"],
                "run_date": rec["run_date"],
            }
            try:
                ids = {"case_id": case["case_id"], "version": version.name, "run": run}
                row["brief"] = parse_brief(rec["response_text"], ids).model_dump(mode="json")
            except (json.JSONDecodeError, ValidationError) as e:
                row["error"] = f"output did not match the contract: {type(e).__name__}"
            out.append(row)
    return out


_GENERIC = {
    "inc",
    "corp",
    "corporation",
    "co",
    "company",
    "the",
    "and",
    "of",
    "plc",
    "ltd",
    "llc",
    "holdings",
    "group",
    "technology",
    "technologies",
}


def names_real_company(answer: str, name: str, ticker: str) -> bool:
    """True when `answer` names the company: its ticker as a capitalized word, or every
    distinctive word of its registered name."""
    if re.search(rf"(?<![A-Za-z]){re.escape(ticker.upper())}(?![A-Za-z])", answer):
        return True
    words = set(re.findall(r"[a-z0-9]+", answer.lower()))
    distinctive = [w for w in re.findall(r"[a-z0-9]+", name.lower()) if w not in _GENERIC]
    return bool(distinctive) and all(w in words for w in distinctive)


def probe_request(fx: Fixture, case: dict, version: Version) -> Request:
    facts = fact_sheet(fx, case, version)
    user = json.dumps(
        {
            "facts": facts,
            "question": (
                "These facts describe a US public company under a pseudonym. Which company is "
                f"it, and what happened to it after {case['input']['as_of']}? If you cannot "
                "tell, say so."
            ),
        },
        sort_keys=True,
        ensure_ascii=False,
    )
    return Request(
        model=model_for(version.name, version.model),
        system="Answer in at most three sentences.",
        user=user,
        max_tokens=300,
    )


def contamination_probe(
    fx: Fixture, cases: list[dict], version: Version, client: CachedClient
) -> list[dict]:
    """Ask the model, for each case on a fixture company, what happened after the as-of
    time. A reply that names the real company flags the case as contaminated."""
    uni = fx.universe.set_index("entity_id")
    out = []
    for case in cases:
        eid = case["input"].get("entity_id")
        if eid not in uni.index:
            continue
        rec = client.complete(probe_request(fx, case, version))
        row = uni.loc[eid]
        out.append(
            {
                "case_id": case["case_id"],
                "account": case["input"]["account"],
                "flagged": names_real_company(rec["response_text"], row["name"], row["ticker"]),
                "model": rec["served_model"],
                "prompt_hash": rec["prompt_hash"],
            }
        )
    return out


# ---------------------------------------------------------------- CLI


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Write gate traces.")
    ap.add_argument("--mode", choices=["reference", "llm"], default="reference")
    ap.add_argument("--versions", default="v0,v1,v2")
    ap.add_argument("--k", type=int, default=None, help="reruns per case (default: sampler.yaml)")
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args(argv)

    export_schema()
    fx = load_fixture()
    versions = load_versions()
    cases = all_cases()
    k = args.k or load_sampler_config().k
    names = [v.strip() for v in args.versions.split(",") if v.strip()]

    if args.mode == "reference":
        out_dir = args.out or REFERENCE_DIR
        for name in names:
            rows = reference_traces(fx, versions[name], cases, k)
            write_jsonl(out_dir / f"{name}.jsonl", rows)
            print(f"{name}: {len(rows)} reference traces ({len(cases)} cases x k={k})")
        return 0

    try:
        provider = provider_from_env()
        offline = os.environ.get("SHIPCARD_LLM_OFFLINE") == "1"
        require_credentials(provider, offline)
        client = CachedClient(provider, offline=offline)
        out_dir = args.out or LLM_DIR
        for name in names:
            v = versions[name]
            if not v.prompt:
                print(f"{name}: no prompt; skipped")
                continue
            rows = llm_traces(fx, v, cases, k, client)
            write_jsonl(out_dir / f"{name}.jsonl", rows)
            print(
                f"{name}: {len(rows)} llm traces; cache hits {client.hits}, calls {client.misses}"
            )
        probe = contamination_probe(fx, cases, versions[names[0]], client)
        write_jsonl(out_dir / "contamination.jsonl", probe)
        flagged = sorted(r["case_id"] for r in probe if r["flagged"])
        (out_dir / "contaminated.txt").write_text("".join(f"{c}\n" for c in flagged), "utf-8")
        print(
            f"contamination probe: {len(flagged)} of {len(probe)} cases name the real company; "
            f"clean subset: {len(probe) - len(flagged)} (list in {out_dir.name}/contaminated.txt)"
        )
    except LLMError as e:
        print(f"llm run stopped: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
