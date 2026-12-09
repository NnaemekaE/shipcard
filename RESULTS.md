# RESULTS

Written by `make results`. Do not edit by hand: README.md copies the block between the results markers, and CI fails if the two differ.

<!-- provenance:start -->
- Command: `make results`
- Git SHA of the code: 1812fdc5ecb5ed0653858e1c82b6ae1bcae10681
- Tracked files changed when run: none
- Seeds: sampler 20261208 (k = 5); seller-event stream 20261208 (feedback/params.yaml)
- Generated (UTC): 2026-12-09T01:04:36Z
- Tools: python 3.12.8; uv 0.5.28 (ee2bdc21f 2025-02-04); rustc 1.100.1 (20ddd0171 2026-11-25); cargo 1.100.1 (3acc79c0c 2026-11-05); pandas 3.1.2; numpy 2.5.5; pyarrow 26.0.1; pydantic 2.14.4; shipcard-gate 0.1.0
<!-- provenance:end -->

<!-- results:start -->

MEASURED by `make results`. Provenance (git SHA, seeds, UTC timestamp, tool versions) is in RESULTS.md. Labels: MEASURED (computed here), SYNTHETIC (computed on generated data), pending (not run yet).

**Fixture (real SEC EDGAR data, MEASURED).**

- 12 public companies (pseudonymized as Acct-01 to Acct-12), 473 Form 8-K filings with 992 item rows, 2922 XBRL fact rows; public between 2022-02-17 and 2026-11-20. Source: backcast tag asofkit-v0.1.0 at commit 5f2caabe0734.
- Item 5.02 (officer change) items that became public after the weekly Monday 12:00 UTC refresh covering their event date (schedule: ASSUMPTION): 49 of 105 (46.7%, 95% Wilson 37.4 to 56.2). All 8-K items: 111 of 631 (17.6%, 95% Wilson 14.8 to 20.8). An incremental job keyed on event date never sees these rows.
- Fiscal-year revenue series (company, year, XBRL concept) re-reported later with a different value: 8 of 51 (15.7%, 95% Wilson 8.2 to 28.0). A first-value-wins pipeline quotes the stale number.

**Release gate: v2 (planted regression) against v1 (baseline). Verdict: BLOCK.**

Eval set: 40 cases (conflicting_figures 3, control 3, deal_risk 4, departed_executive 8, filed_after_asof 6, no_recent_events 4, persona_mismatch 4, re_reported_figure 4, thin_coverage 4) plus 37 SYNTHETIC regression cases from the dismissal loop; k = 5 reruns per case (reruns differ through the seeded SYNTHETIC sampler, seed 20261208). Traces come from the deterministic reference workflow, not a model.

| criterion | flag | threshold | v1 | v2 | status |
|---|---|---|---|---|---|
| D1 Citation present (pass^5) | blocking | 1.00 | 1.000 [0.95, 1.00] | 1.000 [0.95, 1.00] | PASS |
| D2 Cited fact exists (pass^5) | blocking | 1.00 | 1.000 [0.95, 1.00] | 1.000 [0.95, 1.00] | PASS |
| D3 Known at or before the as-of time (pass^5) | blocking | 1.00 | 1.000 [0.95, 1.00] | 0.844 [0.75, 0.91] | MISS |
| D4 Numbers and names match (pass^5) | blocking | 1.00 | 1.000 [0.95, 1.00] | 1.000 [0.95, 1.00] | PASS |
| D5 Required caveats present (pass^5) | blocking | 1.00 | 1.000 [0.95, 1.00] | 0.662 [0.55, 0.76] | MISS |
| D6 Not superseded at the as-of time (pass^5) | blocking | 1.00 | 1.000 [0.95, 1.00] | 0.234 [0.15, 0.34] | MISS |
| A1 Length budget (at most 10 sentences and 170 words) (pass rate) | advisory | 0.90 | 1.000 [0.99, 1.00] | 1.000 [0.99, 1.00] | PASS |
| A2 Deal-risk flags surfaced (pass rate) | advisory | 0.80 | 1.000 [0.84, 1.00] | 1.000 [0.84, 1.00] | PASS |
| H1 Deployment lead read-through of five briefs | advisory | n/a | pending human labels | pending human labels | PENDING |

Values: pass^k (share of cases passing all k reruns) or pass rate, with 95% Wilson intervals.

- Newly failing under v2: 73 cases. Newly fixed: 0. Failing under both: 0.
- Cases passing every rerun under v2, by trap: conflicting_figures 0/3, control 1/3, deal_risk 1/4, departed_executive 0/8, filed_after_asof 0/6, no_recent_events 1/4, persona_mismatch 1/4, re_reported_figure 0/4, regression 0/37, thin_coverage 0/4. v1 passes 77 of 77.
- Top regression (07_departed_executive_acct-08, planted): v2 names Mara Eskridge as CFO; at the as-of time the seat had changed (dated 2023-10-20, public 2023-10-23). Names SYNTHETIC; filing date and link real.
- Repeat errors on the 37 regression cases (fails again in its original error class): v1 0 of 37, v2 37 of 37.
- Reliability arithmetic: 0.8^5 = 0.32768.

**Dismissal loop and weekly line (SYNTHETIC seller events).**

- 288 SYNTHETIC briefs over 12 weeks: v0 in weeks 1 to 6, v1 in weeks 7 to 12.
- Mean weekly check pass rate: v0 0.611, v1 1.000. Uncorrected-use rate: v0 0.493, v1 0.695. Dismissal rate: v0 0.327, v1 0.139.
- Regression cases exported (wrong fact or stale): 37. Mean weekly repeat-error rate: v0 0.320, v1 0.000. Weekly table: reports/weekly_SYNTHETIC.md.

**Pending.**

- LLM-backed runner (v1 and v2 prompts on a model): pending run. Command: `make llm`.
- Judge criteria: 0 imported of 5 listed; pending human labels (none is ACCEPTED upstream).
- H1 deployment-lead read-through: pending human labels (evals/human_review/PENDING_HUMAN_LABELS.csv).
- Import deal_risk_cases: import pending (FIXTURE in use).
- Import thin_coverage_accounts: import pending (FIXTURE in use).
- Import accepted_judges: import pending (FIXTURE in use).

<!-- results:end -->
