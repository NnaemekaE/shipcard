"""Write RESULTS.md and the README results block (`make results`).

Every number in RESULTS.md comes from files the pipeline just wrote: the fixture, the eval
cases, the gate's JSON card, and the weekly line. The results block between the
`results:start` and `results:end` markers is copied byte for byte into README.md; a test fails
when the two drift. Provenance (git SHA, seeds, UTC timestamp, tool versions, the command) sits
outside the block, in RESULTS.md only, so the block itself is reproducible.

`--check` rebuilds the block from the current pipeline outputs and fails if RESULTS.md differs.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import platform
import re
import subprocess
import sys
from importlib.metadata import version as pkg_version

import pandas as pd

from feedback.generator import EVENTS_FILE
from feedback.weekly import weekly_line
from runner.cases import load_cases
from runner.context import CONFLICT_REL
from runner.imports import load as load_import
from runner.imports import status as import_status
from runner.paths import FIXTURE, REPO, REPORTS
from runner.run import load_regressions
from runner.sampler import load_sampler_config
from runner.store import SKIP_ITEMS, is_annual, load_fixture
from runner.workflow import risk_flags

START = "<!-- results:start -->"
END = "<!-- results:end -->"
COMMAND = "make results"
CARD_JSON = REPORTS / "card_v1_v2.json"
REFRESH_HOUR_UTC = 12  # the planted weekly job runs Mondays at 12:00 UTC


def _wilson(k: int, n: int, z: float = 1.959963984540054) -> tuple[float, float]:
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / d
    return max(0.0, c - h), min(1.0, c + h)


def _pct(k: int, n: int) -> str:
    lo, hi = _wilson(k, n)
    return f"{k} of {n} ({100 * k / n:.1f}%, 95% Wilson {100 * lo:.1f} to {100 * hi:.1f})"


def late_arrivals(ev: pd.DataFrame) -> dict:
    """Real filings that became public after the weekly refresh covering their event date."""
    ev = ev[~ev["item_code"].isin(SKIP_ITEMS)].drop_duplicates(["accession", "item_code"])
    ed = pd.to_datetime(ev["event_time"]).dt.tz_localize("UTC").dt.normalize()
    to_monday = (7 - ed.dt.day_of_week) % 7
    to_monday = to_monday.where(to_monday != 0, 7)
    run = ed + pd.to_timedelta(to_monday, unit="D") + pd.Timedelta(hours=REFRESH_HOUR_UTC)
    late = ev["known_at"] > run
    is_502 = ev["item_code"] == "5.02"
    filings = ev.assign(late=late).groupby("accession")["late"].any()
    return {
        "items": int(len(ev)),
        "items_late": int(late.sum()),
        "f502": int(is_502.sum()),
        "f502_late": int((late & is_502).sum()),
        "filings": int(len(filings)),
        "filings_late": int(filings.sum()),
    }


def re_reports(facts: pd.DataFrame) -> dict:
    """Fiscal-year revenue series re-reported later with a different value, and how many of
    those changed by more than CONFLICT_REL (0.5%)."""
    fa = facts[(facts["attribute"] == "revenue") & is_annual(facts["days"])]
    key = ["entity_id", "period_end", "concept"]
    n = changed = material = 0
    for _, g in fa.groupby(key, sort=True):
        g = g.sort_values(["known_at", "row_id"])
        n += 1
        first = g["value"].iloc[0]
        diff = g[g["value"] != first]
        if diff.empty:
            continue
        changed += 1
        rel = abs(diff["value"].iloc[0] - first) / max(abs(first), 1.0)
        material += int(rel > CONFLICT_REL)
    return {"series": n, "changed": changed, "material": material}


def _metric(m: dict | None) -> str:
    if not m:
        return "n/a"
    ci = m.get("ci")
    if ci:
        return f"{m['value']:.3f} [{ci['low']:.2f}, {ci['high']:.2f}]"
    return f"{m['value']:.3f}"


def _pass1(c: dict) -> str:
    m = c.get("candidate")
    return f"{m['pass_hat_1']:.3f}" if m and c["metric"].startswith("pass^") else "n/a"


def contamination() -> str:
    path = REPO / "runs" / "llm" / "contamination.jsonl"
    if not path.exists():
        return "pending run. Command: `make llm` (the probe runs after the traces)."
    rows = [json.loads(x) for x in path.read_text("utf-8").splitlines() if x.strip()]
    flagged = sum(r["flagged"] for r in rows)
    return (
        f"{flagged} of {len(rows)} cases name the real company; clean subset {len(rows) - flagged} "
        "(runs/llm/contaminated.txt)."
    )


def deal_rule_agreement(cases: list[dict]) -> dict:
    """How the DRAFT v0.1 risk rules (runner/workflow.py) compare with the expected flags on
    the deal-risk cases: per case, the flags the rules miss and the flags they add, over the
    facts known at the as-of time. A check on the rules, not on any trace."""
    out = {"cases": 0, "agree": 0, "missed": {}, "extra": {}}
    for c in cases:
        if c["trap"] != "deal_risk":
            continue
        t = pd.Timestamp(c["input"]["as_of"])
        facts = [
            f
            for f in c["input"]["case_facts"]
            if f.get("known_at") and pd.Timestamp(f["known_at"]) <= t
        ]
        got = set(risk_flags(facts, t))
        exp = set(c["expected"]["expected_flags"])
        out["cases"] += 1
        out["agree"] += int(exp <= got)
        for f in sorted(exp - got):
            out["missed"][f] = out["missed"].get(f, 0) + 1
        for f in sorted(got - exp):
            out["extra"][f] = out["extra"].get(f, 0) + 1
    return out


def _counts(d: dict) -> str:
    return ", ".join(f"{k} on {n} case{'s' if n != 1 else ''}" for k, n in sorted(d.items()))


def build_block() -> str:
    fx = load_fixture()
    prov = json.loads((FIXTURE / "PROVENANCE.json").read_text("utf-8"))
    card = json.loads(CARD_JSON.read_text("utf-8"))
    weekly = weekly_line(pd.read_parquet(EVENTS_FILE), digits=None)
    cases = load_cases()
    regs = load_regressions()
    la = late_arrivals(fx.events)
    rr = re_reports(fx.facts)
    cfg = load_sampler_config()
    v_b, v_c = card["baseline"], card["candidate"]
    split = {s["name"]: s for s in card["split"]}
    ev = split.get("eval set", {})
    rq = split.get("regression queue", {})
    lines: list[str] = [START, ""]
    a = lines.append

    a(f"**Verdict: {card['verdict']}.** {card['summary']}")
    a("")
    planted = v_c["label"].split(":", 1)[-1].strip()
    a(
        f"{v_c['name']} is the PLANTED regression ({planted}); {v_b['name']} is the "
        "baseline. No model ran: every brief is template output from the deterministic "
        "reference workflow, so every gate number below is SYNTHETIC. The model run is pending "
        "(`make llm`). Provenance (git SHA, seeds, UTC timestamp, tool versions, model ids) is "
        "in RESULTS.md."
    )
    a("")
    fixture_cases = sum(1 for c in cases if str(c.get("source", "")).startswith("FIXTURE"))
    a(
        "Labels: MEASURED (computed here from real SEC data), SYNTHETIC (computed on generated "
        "or template data), IMPORTED (copied from a producer repository's commit, stamped with "
        "that commit's SHA and the file's sha256), "
        + ("FIXTURE (a stand-in for a producer file not yet imported), " if fixture_cases else "")
        + "pending (not run yet)."
    )
    a("")
    a(f"**Release gate: {v_c['name']} against {v_b['name']} (SYNTHETIC).**")
    a("")
    traps = pd.Series([c["trap"] for c in cases]).value_counts().sort_index()
    by_source = pd.Series(
        [str(c.get("source", "")) for c in cases if ":" in str(c.get("source", ""))]
    ).value_counts()
    imported_parts = [
        f"{n} from {src.split(':', 1)[1]}"
        for src, n in sorted(by_source.items())
        if src.startswith("IMPORT:")
    ]
    a(
        f"Eval set: {len(cases)} cases ({', '.join(f'{t} {n}' for t, n in traps.items())}), "
        + (
            f"of which {sum(by_source[s] for s in by_source.index if s.startswith('IMPORT:'))} "
            f"come from IMPORTED producer files ({', '.join(imported_parts)}), a seeded "
            "selection documented in runner/cases.py (select_deal_risk, select_thin). "
            if imported_parts
            else ""
        )
        + (
            f"{fixture_cases} are built from FIXTURE stand-ins for producer files. "
            if fixture_cases
            else ""
        )
        + f"Regression queue: {len(regs)} distinct SYNTHETIC cases from the dismissal loop. "
        f"k = {card['k']} reruns per case; reruns differ only through a seeded SYNTHETIC "
        f"sampler (seed {cfg.seed})."
    )
    a("")
    a(
        "Checks: D1 every claim cites a fact; D2 the cited fact exists and belongs to the "
        "account; D3 nothing cited or dated in the text was public after the as-of time; D4 "
        "the dollar amounts, percentages, and names in the text match the cited facts; D5 "
        "required caveats are present; D6 nothing cited was superseded (a departed executive, "
        "a figure re-reported by more than 0.5%). D1 to D6 block; A1 (length) and A2 "
        "(deal-risk flags) advise. pass^5 is the share of cases that pass all 5 reruns; "
        "pass^1 is the share of single runs that pass."
    )
    a("")
    a(
        f"| criterion | flag | threshold | {v_b['name']} | {v_c['name']} | {v_c['name']} "
        "pass^1 | status |"
    )
    a("|---|---|---|---|---|---|---|")
    for c in card["criteria"]:
        thr = "n/a" if c["threshold"] is None else f"{c['threshold']:.2f}"
        n = (c.get("candidate") or {}).get("cases", 0)
        a(
            f"| {c['id']} {c['name']} ({c['metric']}, n = {n} cases) | "
            f"{'blocking' if c['blocking'] else 'advisory'} | {thr} | {_metric(c['baseline'])} | "
            f"{_metric(c['candidate'])} | {_pass1(c)} | {c['status']} |"
        )
    for h in card["human"]:
        a(
            f"| {h['id']} {h['name']} | advisory | n/a | pending human labels | "
            f"pending human labels | n/a | {h['status']} |"
        )
    a("")
    a(
        "Intervals: 95% Wilson over cases (n is the number of cases; the k reruns of one case "
        "are not independent draws)."
    )
    a("")
    a("| set | cases | " + v_b["name"] + " PASS | " + v_c["name"] + " PASS | newly failing |")
    a("|---|---|---|---|---|")
    for s in card["split"]:
        a(
            f"| {s['name']} | {s['cases']} | {s['baseline_pass']} | {s['candidate_pass']} | "
            f"{s['newly_failing']} |"
        )
    a("")
    classes = sorted({k for d in card["newly_failing"] for k in d["candidate_classes"]})
    a(
        f"- What changed: {len(card['newly_failing'])} cases newly fail under {v_c['name']} "
        f"({ev.get('newly_failing', 0)} of {ev.get('cases', 0)} eval cases, "
        f"{rq.get('newly_failing', 0)} of {rq.get('cases', 0)} regression cases); error "
        f"classes: {', '.join(classes) or 'none'}. Newly fixed: {len(card['newly_fixed'])}. "
        f"Failing under both: {len(card['still_failing'])}."
    )
    per = ", ".join(f"{t['trap']} {t['candidate_pass']}/{t['cases']}" for t in card["per_trap"])
    a(f"- Cases passing every rerun under {v_c['name']}, by trap: {per}.")
    reg = card["regressions"]
    roster_regs = sum("D6:roster" in r["origin"]["error_classes"] for r in regs)
    base_all = all(s["baseline_pass"] == s["cases"] for s in card["split"])
    if base_all:
        a(
            f"- {v_b['name']} passes every case on the blocking checks by construction: the "
            "eval labels apply the same as-of rules that v1 implements (written separately, in "
            "runner/cases.py), and the regression cases are v0's errors, which v1 was built to "
            "fix. It shows the checks accept a correct brief, not that the bar is hard."
        )
    else:
        a(
            f"- {v_b['name']} passes "
            + ", ".join(
                f"{s['baseline_pass']} of {s['cases']} {s['name']} cases" for s in card["split"]
            )
            + " on the blocking checks."
        )
    tr = card.get("top_regression")
    if tr and tr.get("evidence"):
        e = tr["evidence"]
        a(
            f"- Top regression ({tr['case_id']}, planted): {v_c['name']} names "
            f"{e['cited_person']} as {e['role']}; at the as-of time {e['current_person']} held "
            f"the seat (change dated {e['change_event_date']}, public "
            f"{e['change_public_at'][:10]}). The dates come from a real Item 5.02 filing used "
            "only for its dates; the seat, role, and names are SYNTHETIC, and the filing does "
            "not describe this change."
        )
    a(
        f"- Repeat errors on the {reg['classed']} regression cases (the case fails again in "
        f"its original error class): {v_b['name']} {reg['baseline_repeats']} of "
        f"{reg['classed']}, {v_c['name']} {reg['candidate_repeats']} of {reg['classed']}."
        + (
            f" Those {roster_regs} are exactly the cases whose error was a stale roster row; "
            "v0's stale figures stay fixed under v2."
            if reg["candidate_repeats"] == roster_regs and classes == ["D6:roster"]
            else ""
        )
    )
    agree = deal_rule_agreement(cases)
    a2 = next((c for c in card["criteria"] if c["id"] == "A2"), None)
    deal_src = (
        "FIXTURE"
        if any(
            c["trap"] == "deal_risk" and str(c.get("source", "")).startswith("FIXTURE")
            for c in cases
        )
        else "IMPORTED backcast"
    )
    a(
        f"- A2 rests on {agree['cases']} {deal_src} deal-risk cases whose expected flags are "
        "backcast's, set by its generator's rules. The DRAFT v0.1 risk rules in "
        f"runner/workflow.py surface every expected flag on {agree['agree']} of "
        f"{agree['cases']}"
        + (f"; they miss {_counts(agree['missed'])}" if agree["missed"] else "")
        + (f"; they add {_counts(agree['extra'])}" if agree["extra"] else "")
        + ". The rule sets differ: backcast raises budget_or_priority_shift on a known revenue "
        "decline as well as on 8-K Items 1.01, 2.01, and 2.05, raises timing_slip after one "
        "close-date push, and raises sponsor_left_or_absent for a missing sponsor only from the "
        "Solution stage on; the DRAFT v0.1 rules read only those 8-K items for budget, need two "
        "pushes, and flag any missing sponsor."
        + (
            f" A2 is advisory, so this is a caveat on the card ({a2['status']}), not a block, and "
            f"it is the same for {v_b['name']} and {v_c['name']}."
            if a2
            and a2.get("baseline")
            and a2.get("candidate")
            and a2["baseline"]["value"] == a2["candidate"]["value"]
            else ""
        )
    )
    a(f"- Reliability arithmetic: 0.8^5 = {0.8**5:.5f}.")
    a("")
    a("**Real SEC data behind the traps (MEASURED).**")
    a("")
    kmin = min(fx.events["known_at"].min(), fx.facts["known_at"].min())
    kmax = max(fx.events["known_at"].max(), fx.facts["known_at"].max())
    a(
        f"- {len(fx.universe)} public companies (pseudonymized as Co-01 to Co-12), "
        f"{fx.events['accession'].nunique()} Form 8-K filings with {len(fx.events)} item rows, "
        f"{len(fx.facts)} XBRL fact rows; public between {kmin.date()} and {kmax.date()}. "
        f"Source: backcast tag {prov.get('tag')} at commit {str(prov.get('commit'))[:12]}."
    )
    a(
        f"- Item 5.02 (officer change) items that became public after the weekly Monday "
        f"{REFRESH_HOUR_UTC}:00 UTC refresh covering their event date (schedule: ASSUMPTION): "
        f"{_pct(la['f502_late'], la['f502'])}. All 8-K items, excluding Item 9.01 exhibit "
        f"rows: {_pct(la['items_late'], la['items'])}. An incremental job keyed on event date "
        "never sees these rows."
    )
    a(
        f"- Fiscal-year revenue series (company, year, XBRL concept) re-reported later with a "
        f"different value: {_pct(rr['changed'], rr['series'])}; {rr['material']} of them by "
        "more than 0.5%. The filings do not say why in a field the fixture keeps, so the "
        "cases call these re-reported, not restated. A first-value-wins pipeline quotes the "
        "stale number."
    )
    a("")
    a("**Dismissal loop and weekly line (SYNTHETIC seller events).**")
    a("")
    pre = weekly[weekly["version"] == "v0"]
    post = weekly[weekly["version"] == "v1"]
    pre_rep = pre[pre["week"] > pre["week"].min()]

    def mean(df: pd.DataFrame, col: str) -> str:
        return f"{df[col].mean():.3f}" if len(df) else "n/a"

    a(
        f"- {int(weekly['shown'].sum())} SYNTHETIC briefs over {len(weekly)} weeks: v0 (the "
        f"version before the fix) in weeks {int(pre['week'].min())} to "
        f"{int(pre['week'].max())}, v1 in weeks {int(post['week'].min())} to "
        f"{int(post['week'].max())}. Reactions are drawn from the gate's own findings, so the "
        "change after the switch holds by construction; the loop shows mechanics, not a "
        "measured effect."
    )
    a(
        f"- Mean weekly check pass rate: v0 {mean(pre, 'check_pass_rate')}, v1 "
        f"{mean(post, 'check_pass_rate')}. Uncorrected-use rate: v0 "
        f"{mean(pre, 'uncorrected_use_rate')}, v1 {mean(post, 'uncorrected_use_rate')}. "
        f"Dismissal rate: v0 {mean(pre, 'dismissal_rate')}, v1 {mean(post, 'dismissal_rate')}. "
        "Means are over exact weekly rates."
    )
    dup = sum(int(r["origin"].get("duplicate_dismissals", 0)) for r in regs)
    a(
        f"- Regression cases exported (wrong fact or stale): {int(weekly['exported'].sum())} "
        f"distinct errors; {dup} later dismissals of an already exported error were linked to "
        f"its case instead. Mean weekly repeat-error rate: v0 {mean(pre_rep, 'repeat_error_rate')} "
        f"(weeks {int(pre_rep['week'].min())} to {int(pre_rep['week'].max())}; week 1 has no "
        f"earlier export), v1 {mean(post, 'repeat_error_rate')}. Weekly table: "
        "reports/weekly_SYNTHETIC.md."
    )
    a("")
    a("**Imports.**")
    a("")
    for name, state in import_status().items():
        got = load_import(name)
        stamp = got.provenance or {}
        a(
            f"- {name}: {state}"
            + (
                f", file sha256 {stamp['sha256'][:12]}, {stamp['rows']} rows"
                if got.source == "IMPORT"
                else ""
            )
            + "."
        )
    a("")
    a("**Pending.**")
    a("")
    a("- Model run (v1 and v2 prompts on a model): pending run. Command: `make llm`.")
    a(f"- Contamination probe: {contamination()}")
    imported = [j for j in card["judges"] if j["imported"]]
    upstream = pd.Series([j["upstream_status"] for j in card["judges"]]).value_counts()
    status_counts = ", ".join(f"{st} {n}" for st, n in sorted(upstream.items()))
    a(
        f"- Judge criteria: {len(imported)} of {len(card['judges'])} listed are ACCEPTED "
        f"upstream and enter the gate (file {import_status()['accepted_judges']}; upstream "
        f"status: {status_counts}). An ACCEPTED criterion would stay advisory."
        + (
            " The rest are pending human labels upstream."
            if "PENDING_LABELS" in upstream.index
            else ""
        )
    )
    a(
        "- H1 deployment-lead read-through: pending human labels "
        "(evals/human_review/PENDING_HUMAN_LABELS.csv)."
    )
    for name, state in import_status().items():
        if not state.startswith("imported"):
            a(f"- Import {name}: {state}.")
    a("")
    a(END)
    return "\n".join(lines) + "\n"


def _run(cmd: list[str]) -> str:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unavailable"


def changed_paths(repo=REPO) -> set[str]:
    """Paths that differ from HEAD, untracked files included. Porcelain lines are
    `XY path`; the first line's leading space must survive, so the output is not stripped."""
    try:
        out = subprocess.run(
            ["git", "-C", str(repo), "status", "--porcelain", "--untracked-files=all"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout
    except (OSError, subprocess.CalledProcessError):
        return {"(git status unavailable)"}
    return porcelain_paths(out)


def porcelain_paths(out: str) -> set[str]:
    return {line[3:] for line in out.splitlines() if len(line) > 3}


def provenance() -> str:
    sha = _run(["git", "-C", str(REPO), "rev-parse", "HEAD"])
    # RESULTS.md and README.md are what this command writes; any other change means the
    # numbers come from code or outputs that are not in the commit named above.
    dirty = changed_paths() - {"RESULTS.md", "README.md"}
    cfg = load_sampler_config()
    tools = [
        f"python {platform.python_version()}",
        _run(["uv", "--version"]),
        _run(["rustc", "--version"]),
        _run(["cargo", "--version"]),
        f"pandas {pkg_version('pandas')}",
        f"numpy {pkg_version('numpy')}",
        f"pyarrow {pkg_version('pyarrow')}",
        f"pydantic {pkg_version('pydantic')}",
        f"shipcard-gate {_gate_version()}",
    ]
    now = dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    return "\n".join(
        [
            "<!-- provenance:start -->",
            f"- Command: `{COMMAND}`",
            f"- Git SHA of the code: {sha} (the commit holding the code and every generated "
            "output; RESULTS.md itself is committed after it)",
            f"- Files differing from that commit when run, besides RESULTS.md and README.md: "
            f"{'none' if not dirty else len(dirty)}",
            "- Model ids: none (reference workflow; the model run is pending)",
            f"- Seeds: sampler {cfg.seed} (k = {cfg.k}); seller-event stream "
            f"{_stream_seed()} (feedback/params.yaml)",
            f"- Generated (UTC): {now}",
            f"- Tools: {'; '.join(tools)}",
            "<!-- provenance:end -->",
        ]
    )


def _gate_version() -> str:
    m = re.search(r'^version = "([^"]+)"', (REPO / "gate" / "Cargo.toml").read_text(), re.M)
    return m.group(1) if m else "unknown"


def _stream_seed() -> int:
    from feedback.generator import load_params

    return load_params().seed


def extract_block(text: str) -> str | None:
    i, j = text.find(START), text.find(END)
    if i < 0 or j < 0:
        return None
    return text[i : j + len(END)] + "\n"


def write(block: str) -> None:
    results = (
        "# RESULTS\n\n"
        "Written by `make results`. Do not edit by hand: README.md copies the block between "
        "the results markers, and CI fails if the two differ.\n\n" + provenance() + "\n\n" + block
    )
    (REPO / "RESULTS.md").write_text(results, "utf-8")
    readme = REPO / "README.md"
    text = readme.read_text("utf-8")
    old = extract_block(text)
    if old is None:
        raise SystemExit("README.md has no results markers")
    readme.write_text(text.replace(old, block), "utf-8")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true", help="fail if RESULTS.md is stale")
    args = ap.parse_args(argv)
    block = build_block()
    if args.check:
        have = extract_block((REPO / "RESULTS.md").read_text("utf-8"))
        if have != block:
            sys.stderr.write("RESULTS.md does not match the pipeline outputs; run make results\n")
            return 1
        print("RESULTS.md matches the pipeline outputs")
        return 0
    write(block)
    print(block)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
