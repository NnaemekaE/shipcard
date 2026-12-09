# RESULTS

Written by `make results`. Do not edit by hand: README.md copies the block between the results markers, and CI fails if the two differ.

<!-- provenance:start -->
- Command: `make results`
- Git SHA of the code: 99146d9324705efccb48d0d80fb7a00903cb9276 (the commit holding the code and every generated output; RESULTS.md itself is committed after it)
- Files differing from that commit when run, besides RESULTS.md and README.md: none
- Model ids: none (reference workflow; the model run is pending)
- Seeds: sampler 20261208 (k = 5); seller-event stream 20261208 (feedback/params.yaml)
- Generated (UTC): 2026-12-09T07:43:19Z
- Tools: python 3.12.8; uv 0.5.28 (ee2bdc21f 2025-02-04); rustc 1.100.1 (20ddd0171 2026-11-25); cargo 1.100.1 (3acc79c0c 2026-11-05); pandas 3.1.2; numpy 2.5.5; pyarrow 26.0.1; pydantic 2.14.4; shipcard-gate 0.1.0
<!-- provenance:end -->

<!-- results:start -->

**Verdict: BLOCK.** v2 newly fails 13 of 40 eval set cases and 13 of 17 regression queue cases that v1 passed in every rerun; every one names an executive who had already left.

v2 is the PLANTED regression (one bug, the roster is keyed on event date); v1 is the baseline. No model ran: every brief is template output from the deterministic reference workflow, so every gate number below is SYNTHETIC. The model run is pending (`make llm`). Provenance (git SHA, seeds, UTC timestamp, tool versions, model ids) is in RESULTS.md.

Labels: MEASURED (computed here from real SEC data), SYNTHETIC (computed on generated or template data), IMPORTED (copied from a producer repository's commit, stamped with that commit's SHA and the file's sha256), pending (not run yet).

**Release gate: v2 against v1 (SYNTHETIC).**

Eval set: 40 cases (conflicting_figures 3, control 3, deal_risk 4, departed_executive 8, filed_after_asof 6, no_recent_events 4, persona_mismatch 4, re_reported_figure 4, thin_coverage 4), of which 8 come from IMPORTED producer files (4 from backcast, 4 from territory-health), a seeded selection documented in runner/cases.py (select_deal_risk, select_thin). Regression queue: 17 distinct SYNTHETIC cases from the dismissal loop. k = 5 reruns per case; reruns differ only through a seeded SYNTHETIC sampler (seed 20261208).

Checks: D1 every claim cites a fact; D2 the cited fact exists and belongs to the account; D3 nothing cited or dated in the text was public after the as-of time; D4 the dollar amounts, percentages, and names in the text match the cited facts; D5 required caveats are present; D6 nothing cited was superseded (a departed executive, a figure re-reported by more than 0.5%). D1 to D6 block; A1 (length) and A2 (deal-risk flags) advise. pass^5 is the share of cases that pass all 5 reruns; pass^1 is the share of single runs that pass.

| criterion | flag | threshold | v1 | v2 | v2 pass^1 | status |
|---|---|---|---|---|---|---|
| D1 Citation present (pass^5, n = 57 cases) | blocking | 1.00 | 1.000 [0.94, 1.00] | 1.000 [0.94, 1.00] | 1.000 | PASS |
| D2 Cited fact exists (pass^5, n = 57 cases) | blocking | 1.00 | 1.000 [0.94, 1.00] | 1.000 [0.94, 1.00] | 1.000 | PASS |
| D3 Known at or before the as-of time (pass^5, n = 57 cases) | blocking | 1.00 | 1.000 [0.94, 1.00] | 1.000 [0.94, 1.00] | 1.000 | PASS |
| D4 Numbers and names in the text match cited facts (pass^5, n = 57 cases) | blocking | 1.00 | 1.000 [0.94, 1.00] | 1.000 [0.94, 1.00] | 1.000 | PASS |
| D5 Required caveats present (pass^5, n = 57 cases) | blocking | 1.00 | 1.000 [0.94, 1.00] | 1.000 [0.94, 1.00] | 1.000 | PASS |
| D6 Not superseded at the as-of time (pass^5, n = 57 cases) | blocking | 1.00 | 1.000 [0.94, 1.00] | 0.544 [0.42, 0.67] | 0.544 | MISS |
| A1 Length budget (at most 10 sentences and 170 words) (pass rate, n = 57 cases) | advisory | 0.90 | 1.000 [0.94, 1.00] | 1.000 [0.94, 1.00] | n/a | PASS |
| A2 Deal-risk flags surfaced (pass rate, n = 4 cases) | advisory | 0.80 | 0.500 [0.15, 0.85] | 0.500 [0.15, 0.85] | n/a | MISS |
| H1 Deployment lead read-through of five briefs | advisory | n/a | pending human labels | pending human labels | n/a | PENDING |

Intervals: 95% Wilson over cases (n is the number of cases; the k reruns of one case are not independent draws).

| set | cases | v1 PASS | v2 PASS | newly failing |
|---|---|---|---|---|
| eval set | 40 | 40 | 27 | 13 |
| regression queue | 17 | 17 | 4 | 13 |

- What changed: 26 cases newly fail under v2 (13 of 40 eval cases, 13 of 17 regression cases); error classes: D6:roster. Newly fixed: 0. Failing under both: 0.
- Cases passing every rerun under v2, by trap: conflicting_figures 2/3, control 1/3, deal_risk 4/4, departed_executive 0/8, filed_after_asof 6/6, no_recent_events 4/4, persona_mismatch 4/4, re_reported_figure 2/4, regression 4/17, thin_coverage 4/4.
- v1 passes every case on the blocking checks by construction: the eval labels apply the same as-of rules that v1 implements (written separately, in runner/cases.py), and the regression cases are v0's errors, which v1 was built to fix. It shows the checks accept a correct brief, not that the bar is hard.
- Top regression (01_departed_executive_co-08, planted): v2 names CFO-08 (SYNTHETIC) as CFO; at the as-of time CFO-14 (SYNTHETIC) held the seat (change dated 2023-10-20, public 2023-10-23). The dates come from a real Item 5.02 filing used only for its dates; the seat, role, and names are SYNTHETIC, and the filing does not describe this change.
- Repeat errors on the 17 regression cases (the case fails again in its original error class): v1 0 of 17, v2 13 of 17. Those 13 are exactly the cases whose error was a stale roster row; v0's stale figures stay fixed under v2.
- A2 rests on 4 IMPORTED backcast deal-risk cases whose expected flags are backcast's, set by its generator's rules. The DRAFT v0.1 risk rules in runner/workflow.py surface every expected flag on 2 of 4; they miss budget_or_priority_shift on 2 cases, timing_slip on 1 case; they add sponsor_left_or_absent on 1 case. The rule sets differ: backcast raises budget_or_priority_shift on a known revenue decline as well as on 8-K Items 1.01, 2.01, and 2.05, raises timing_slip after one close-date push, and raises sponsor_left_or_absent for a missing sponsor only from the Solution stage on; the DRAFT v0.1 rules read only those 8-K items for budget, need two pushes, and flag any missing sponsor. A2 is advisory, so this is a caveat on the card (MISS), not a block, and it is the same for v1 and v2.
- Reliability arithmetic: 0.8^5 = 0.32768.

**Real SEC data behind the traps (MEASURED).**

- 12 public companies (pseudonymized as Co-01 to Co-12), 473 Form 8-K filings with 992 item rows, 2922 XBRL fact rows; public between 2022-02-17 and 2026-11-20. Source: backcast tag asofkit-v0.1.0 at commit ca9af030d476.
- Item 5.02 (officer change) items that became public after the weekly Monday 12:00 UTC refresh covering their event date (schedule: ASSUMPTION): 49 of 105 (46.7%, 95% Wilson 37.4 to 56.2). All 8-K items, excluding Item 9.01 exhibit rows: 111 of 631 (17.6%, 95% Wilson 14.8 to 20.8). An incremental job keyed on event date never sees these rows.
- Fiscal-year revenue series (company, year, XBRL concept) re-reported later with a different value: 8 of 51 (15.7%, 95% Wilson 8.2 to 28.0); 7 of them by more than 0.5%. The filings do not say why in a field the fixture keeps, so the cases call these re-reported, not restated. A first-value-wins pipeline quotes the stale number.

**Dismissal loop and weekly line (SYNTHETIC seller events).**

- 288 SYNTHETIC briefs over 12 weeks: v0 (the version before the fix) in weeks 1 to 6, v1 in weeks 7 to 12. Reactions are drawn from the gate's own findings, so the change after the switch holds by construction; the loop shows mechanics, not a measured effect.
- Mean weekly check pass rate: v0 0.611, v1 1.000. Uncorrected-use rate: v0 0.500, v1 0.681. Dismissal rate: v0 0.299, v1 0.146. Means are over exact weekly rates.
- Regression cases exported (wrong fact or stale): 17 distinct errors; 18 later dismissals of an already exported error were linked to its case instead. Mean weekly repeat-error rate: v0 0.383 (weeks 2 to 6; week 1 has no earlier export), v1 0.000. Weekly table: reports/weekly_SYNTHETIC.md.

**Imports.**

- deal_risk_cases: imported from backcast@41e07bebfda2, file sha256 7dcf9fac77d5, 294 rows.
- thin_coverage_accounts: imported from territory-health@ddbc8d7e7bf8, file sha256 8b5e0e130cb8, 128 rows.
- accepted_judges: imported from two-bars@726258eb8dc3, file sha256 6cc39713cc64, 6 rows.

**Pending.**

- Model run (v1 and v2 prompts on a model): pending run. Command: `make llm`.
- Contamination probe: pending run. Command: `make llm` (the probe runs after the traces).
- Judge criteria: 0 of 6 listed are ACCEPTED upstream and enter the gate (file imported from two-bars@726258eb8dc3; upstream status: PENDING_LABELS 6). An ACCEPTED criterion would stay advisory. The rest are pending human labels upstream.
- H1 deployment-lead read-through: pending human labels (evals/human_review/PENDING_HUMAN_LABELS.csv).

<!-- results:end -->
