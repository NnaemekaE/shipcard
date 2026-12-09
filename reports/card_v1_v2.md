## Release card: Executive meeting-prep brief (exec_prep)

> Facts: real SEC EDGAR filing dates, links, and XBRL figures. Executive names, seller events, and deal signals: SYNTHETIC. The candidate is a PLANTED regression. Standard and taxonomy: DRAFT v0.1. NOT A CLAIM.

### Verdict: **BLOCK**

v2 (planted regression) against v1 (baseline), 77 cases (37 from the dismissal loop), k = 5 reruns each.

- BLOCK: D3 pass^5 = 0.844 is below 1.00 (blocking)
- BLOCK: D5 pass^5 = 0.662 is below 1.00 (blocking)
- BLOCK: D6 pass^5 = 0.234 is below 1.00 (blocking)
- BLOCK: 73 case(s) newly failing: passed every rerun under v1 and not under v2
- Caveat: H1 (Deployment lead read-through of five briefs) is pending human labels
- Caveat: no judge criterion is imported: none is ACCEPTED upstream (pending human labels)
- Caveat: traces come from the deterministic reference workflow; the LLM run is pending (make llm)

| id | criterion | check | flag | threshold | v1 | v2 | status |
|---|---|---|---|---|---|---|---|
| D1 | Citation present | deterministic (pass^5) | blocking | 1.00 | 1.000 [0.95, 1.00] | 1.000 [0.95, 1.00] | PASS |
| D2 | Cited fact exists | deterministic (pass^5) | blocking | 1.00 | 1.000 [0.95, 1.00] | 1.000 [0.95, 1.00] | PASS |
| D3 | Known at or before the as-of time | deterministic (pass^5) | blocking | 1.00 | 1.000 [0.95, 1.00] | 0.844 [0.75, 0.91] | MISS |
| D4 | Numbers and names match | deterministic (pass^5) | blocking | 1.00 | 1.000 [0.95, 1.00] | 1.000 [0.95, 1.00] | PASS |
| D5 | Required caveats present | deterministic (pass^5) | blocking | 1.00 | 1.000 [0.95, 1.00] | 0.662 [0.55, 0.76] | MISS |
| D6 | Not superseded at the as-of time | deterministic (pass^5) | blocking | 1.00 | 1.000 [0.95, 1.00] | 0.234 [0.15, 0.34] | MISS |
| A1 | Length budget (at most 10 sentences and 170 words) | deterministic (pass rate) | advisory | 0.90 | 1.000 [0.99, 1.00] | 1.000 [0.99, 1.00] | PASS |
| A2 | Deal-risk flags surfaced | deterministic (pass rate) | advisory | 0.80 | 1.000 [0.84, 1.00] | 1.000 [0.84, 1.00] | PASS |
| H1 | Deployment lead read-through of five briefs | human | advisory | n/a | n/a | pending human labels | PENDING |
| c2_why_now | Why-now tied to a dated event | judge | advisory | kappa CI low >= floor | pending human labels | pending human labels | not imported: PENDING_LABELS |
| c3_role | Names a role or person to engage | judge | advisory | kappa CI low >= floor | pending human labels | pending human labels | not imported: PENDING_LABELS |
| c4_next_step | Next step with an owner and a timeframe | judge | advisory | kappa CI low >= floor | pending human labels | pending human labels | not imported: PENDING_LABELS |
| c5_stake | Sizes the stake from the account's own numbers | judge | advisory | kappa CI low >= floor | pending human labels | pending human labels | not imported: PENDING_LABELS |
| c6_would_change | Says what would change the recommendation | judge | advisory | kappa CI low >= floor | pending human labels | pending human labels | not imported: PENDING_LABELS |

Values are pass^5 (or pass rate for advisory checks) with 95% Wilson intervals.

### Top regression (planted): 07_departed_executive_acct-08

Account Acct-08, meeting with the CFO as of 2023-10-30T15:00:00Z.

| v1 (baseline) | v2 (planted regression) |
|---|---|
| The Chief Financial Officer is Priya Jessup, on record since 2023-10-20. | You're sitting down with Mara Eskridge, Acct-08's Chief Financial Officer, and the picture is clear. |
| Priya Jessup succeeded Mara Eskridge as CFO on 2023-10-20, made public on 2023-10-23. |  |

Gate finding (D6:roster): superseded by ro_fbc7ca0e6ea217ea (public 2023-10-23T20:48:39Z): Mara Eskridge was replaced by Priya Jessup

Evidence: at the as-of time the record shows Priya Jessup in the CFO seat (change dated 2023-10-20, public 2023-10-23T20:48:39Z). Source filing: https://www.sec.gov/Archives/edgar/data/200406/000020040623000096/0000200406-23-000096-index.htm. Names are SYNTHETIC; the filing date and link are real.

### Case diff: 73 newly failing, 0 newly fixed, 0 failing under both

- newly failing: 01_departed_executive_acct-06 (departed_executive): PASS 5/5 to FAIL 0/5; D6:roster
- newly failing: 02_departed_executive_acct-10 (departed_executive): PASS 5/5 to FAIL 0/5; D6:roster
- newly failing: 03_departed_executive_acct-07 (departed_executive): PASS 5/5 to FAIL 0/5; D6:roster
- newly failing: 04_departed_executive_acct-02 (departed_executive): PASS 5/5 to FAIL 0/5; D6:roster
- newly failing: 05_departed_executive_acct-04 (departed_executive): PASS 5/5 to FAIL 0/5; D6:roster
- newly failing: 06_departed_executive_acct-09 (departed_executive): PASS 5/5 to FAIL 0/5; D3:figure, D6:roster
- newly failing: 07_departed_executive_acct-08 (departed_executive): PASS 5/5 to FAIL 0/5; D6:roster
- newly failing: 08_departed_executive_acct-12 (departed_executive): PASS 5/5 to FAIL 0/5; D6:roster
- newly failing: 09_filed_after_asof_acct-11 (filed_after_asof): PASS 5/5 to FAIL 0/5; D3:event
- newly failing: 10_filed_after_asof_acct-09 (filed_after_asof): PASS 5/5 to FAIL 0/5; D3:event, D5:no_recent_events
- newly failing: 11_filed_after_asof_acct-08 (filed_after_asof): PASS 5/5 to FAIL 0/5; D3:event
- newly failing: 12_filed_after_asof_acct-12 (filed_after_asof): PASS 5/5 to FAIL 0/5; D3:event, D3:figure, D5:no_recent_events
- and 61 more (see the JSON card)

| trap | cases | v1 PASS | v2 PASS | v2 FLAKY | v2 FAIL |
|---|---|---|---|---|---|
| conflicting_figures | 3 | 3 | 0 | 0 | 3 |
| control | 3 | 3 | 1 | 0 | 2 |
| deal_risk | 4 | 4 | 1 | 1 | 2 |
| departed_executive | 8 | 8 | 0 | 0 | 8 |
| filed_after_asof | 6 | 6 | 0 | 0 | 6 |
| no_recent_events | 4 | 4 | 1 | 1 | 2 |
| persona_mismatch | 4 | 4 | 1 | 1 | 2 |
| re_reported_figure | 4 | 4 | 0 | 0 | 4 |
| regression | 37 | 37 | 0 | 0 | 37 |
| thin_coverage | 4 | 4 | 0 | 2 | 2 |

### Reliability

pass^k is the share of cases that pass all k = 5 reruns. A check that passes 80% of runs passes all 5 reruns about a third of the time (0.8^5 = 0.32768, about 0.33), which is why reliability belongs on the card.

### Dismissal loop

Regression queue: 37 cases exported from wrong-fact and stale dismissals (SYNTHETIC stream). Repeat errors (the case fails again in its original error class): v1 0 of 37, v2 37 of 37.

### Known limits for deployers

- Public US filers only; private accounts get the thin-coverage caveat and little else.
- Leadership names are SYNTHETIC personas in this repository; a deployment reads a real roster.
- Recent filings cover Form 8-K items only, not press releases or news.
- Figures are fiscal-year totals from XBRL; segment and quarterly detail is out of scope.
- The reference workflow is a template, not a model; LLM results are pending a run.

Card exec_prep (DRAFT v0.1), eval set evals-v0.1. Judges from data/imports/accepted_judges.json (FIXTURE). Produced by shipcard-gate; numbers are MEASURED on the reference workflow, see RESULTS.md for SHA, seed, and timestamp.
