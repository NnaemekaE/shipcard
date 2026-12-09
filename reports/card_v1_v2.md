## Release card: Executive meeting-prep brief (exec_prep)

> Briefs: template output from the deterministic reference workflow; no model ran (pending run: make llm).
>
> Gate numbers: SYNTHETIC: computed on template briefs, with reruns from a seeded SYNTHETIC sampler and regression cases from the SYNTHETIC seller-event stream.
>
> Executive names, roles, and successions: SYNTHETIC names, roles, and successions; a real Item 5.02 filing supplies only the dates.
>
> Facts: real SEC EDGAR filing dates, links, and XBRL figures.
>
> IMPORTED: 8 case(s) built from producer files imported with the producer commit SHA and file sha256 (backcast 4, territory-health 4); their expected labels are known by construction, not hand-annotated.
>
> Candidate: v2 is a PLANTED regression (one bug, the roster is keyed on event date).
>
> Status: card, standard, and trap taxonomy: DRAFT v0.1.
>
> Claim: NOT A CLAIM about any company.
>

### Verdict: **BLOCK**

v2 newly fails 13 of 40 eval set cases and 13 of 17 regression queue cases that v1 passed in every rerun; every one names an executive who had already left.

v2 (planted regression: one bug, the roster is keyed on event date) against v1 (baseline); 57 cases, of which 17 come from the dismissal loop; k = 5 reruns each. v1: model claude-opus-5-5 (pending run); v2: model claude-opus-5-5 (pending run).

- Blocks: D6 pass^5 = 0.544 is below 1.00 (blocking)
- Blocks: 26 case(s) newly failing: passed every rerun under v1 and not under v2
- Caveat (needs a written acceptance): A2 pass rate = 0.500 is below 0.80 (advisory)
- Caveat (needs a written acceptance): H1 (Deployment lead read-through of five briefs) is pending human labels
- Caveat (needs a written acceptance): traces come from the deterministic reference workflow; the LLM run is pending (make llm)

| id | criterion | flag | threshold | v1 | v2 | v2 pass^1 | status |
|---|---|---|---|---|---|---|---|
| D1 | Citation present (pass^5) | blocking | 1.00 | 1.000 [0.94, 1.00], n = 57 | 1.000 [0.94, 1.00], n = 57 | 1.000 | PASS |
| D2 | Cited fact exists (pass^5) | blocking | 1.00 | 1.000 [0.94, 1.00], n = 57 | 1.000 [0.94, 1.00], n = 57 | 1.000 | PASS |
| D3 | Known at or before the as-of time (pass^5) | blocking | 1.00 | 1.000 [0.94, 1.00], n = 57 | 1.000 [0.94, 1.00], n = 57 | 1.000 | PASS |
| D4 | Numbers and names in the text match cited facts (pass^5) | blocking | 1.00 | 1.000 [0.94, 1.00], n = 57 | 1.000 [0.94, 1.00], n = 57 | 1.000 | PASS |
| D5 | Required caveats present (pass^5) | blocking | 1.00 | 1.000 [0.94, 1.00], n = 57 | 1.000 [0.94, 1.00], n = 57 | 1.000 | PASS |
| D6 | Not superseded at the as-of time (pass^5) | blocking | 1.00 | 1.000 [0.94, 1.00], n = 57 | 0.544 [0.42, 0.67], n = 57 | 0.544 | MISS |
| A1 | Length budget (at most 10 sentences and 170 words) (pass rate) | advisory | 0.90 | 1.000 [0.94, 1.00], n = 57 | 1.000 [0.94, 1.00], n = 57 | n/a | PASS |
| A2 | Deal-risk flags surfaced (pass rate) | advisory | 0.80 | 0.500 [0.15, 0.85], n = 4 | 0.500 [0.15, 0.85], n = 4 | n/a | MISS |
| H1 | Deployment lead read-through of five briefs (human read-through) | advisory | n/a | pending human labels | pending human labels | n/a | PENDING |
| c2_why_now | Why-now tied to a dated event (judge) | advisory | kappa CI low at least the floor | pending human labels | pending human labels | n/a | not imported: PENDING_LABELS |
| c3_role | Names a role or person to engage (judge) | advisory | kappa CI low at least the floor | pending human labels | pending human labels | n/a | not imported: PENDING_LABELS |
| c4_next_step | Next step with an owner and a timeframe (judge) | advisory | kappa CI low at least the floor | pending human labels | pending human labels | n/a | not imported: PENDING_LABELS |
| c5_stake | Sizes the stake from the account's own numbers (judge) | advisory | kappa CI low at least the floor | pending human labels | pending human labels | n/a | not imported: PENDING_LABELS |
| c6_would_change | Says what would change the recommendation (judge) | advisory | kappa CI low at least the floor | pending human labels | pending human labels | n/a | not imported: PENDING_LABELS |
| bar1_entailment | Bar 1 entailment: the cited source entails the sentence (judge) | advisory | kappa CI low at least the floor | pending human labels | pending human labels | n/a | not imported: PENDING_LABELS |

Values: pass^5 (pass rate for advisory checks) with a 95% Wilson interval over cases; n is the number of cases, since the k reruns of one case are not independent.

### Top regression (planted): 01_departed_executive_co-08

Account Co-08, meeting with the CFO at 2023-10-30 15:00 UTC.

| v1 (baseline): template output, excerpt | v2: template output, excerpt |
|---|---|
| Co-08 (SIC 2834): meeting-prep brief for the Chief Financial Officer, as of 2023-10-30. | **[fails D6:roster]** Your meeting is with CFO-08 (SYNTHETIC), who leads as Chief Financial Officer at Co-08. |
| Chief Financial Officer: CFO-14 (SYNTHETIC), on record since 2023-10-20. | Fresh news, made public 2023-10-23: an officer or director change (Item 5.02). |
| CFO-14 (SYNTHETIC) took the CFO seat on 2023-10-20, succeeding CFO-08 (SYNTHETIC); the change became public on 2023-10-23. | The latest development, public since 2023-10-17: quarterly results (Item 2.02). |
| 8-K filed 2023-10-23: an officer or director change (Item 5.02). | Top line: $94.9B for the year to 2023-01-01, up 1.2% from $93.8B. |

What the gate found: v2 names CFO-08 (SYNTHETIC) as CFO. At the as-of time (2023-10-30 15:00 UTC) the record shows CFO-14 (SYNTHETIC) in that seat: the change is dated 2023-10-20 and became public on 2023-10-23, after the weekly roster job had already covered that date, so v2's roster never picked it up.

Filing: https://www.sec.gov/Archives/edgar/data/200406/000020040623000096/0000200406-23-000096-index.htm. The dates and the link come from a real SEC Item 5.02 filing used only for its dates. The seat, the role, and the names are SYNTHETIC, and the filing does not describe this change.

"Reads better" is ILLUSTRATIVE: no reader has rated these briefs.

### Case diff: 26 newly failing, 0 newly fixed, 0 failing under both

| set | cases | v1 PASS | v2 PASS | newly failing | newly fixed | FIXTURE cases |
|---|---|---|---|---|---|---|
| eval set | 40 | 40 | 27 | 13 | 0 | 0 |
| regression queue | 17 | 17 | 4 | 13 | 0 | 0 |

- newly failing: 01_departed_executive_co-08 (departed_executive): PASS 5/5 reruns, then FAIL 0/5; names an executive who had already left
- newly failing: 02_departed_executive_co-10 (departed_executive): PASS 5/5 reruns, then FAIL 0/5; names an executive who had already left
- newly failing: 03_departed_executive_co-12 (departed_executive): PASS 5/5 reruns, then FAIL 0/5; names an executive who had already left
- newly failing: 04_departed_executive_co-07 (departed_executive): PASS 5/5 reruns, then FAIL 0/5; names an executive who had already left
- newly failing: 05_departed_executive_co-01 (departed_executive): PASS 5/5 reruns, then FAIL 0/5; names an executive who had already left
- newly failing: 06_departed_executive_co-04 (departed_executive): PASS 5/5 reruns, then FAIL 0/5; names an executive who had already left
- newly failing: 07_departed_executive_co-02 (departed_executive): PASS 5/5 reruns, then FAIL 0/5; names an executive who had already left
- newly failing: 08_departed_executive_co-04 (departed_executive): PASS 5/5 reruns, then FAIL 0/5; names an executive who had already left
- newly failing: 16_re_reported_figure_co-08 (re_reported_figure): PASS 5/5 reruns, then FAIL 0/5; names an executive who had already left
- newly failing: 18_re_reported_figure_co-07 (re_reported_figure): PASS 5/5 reruns, then FAIL 0/5; names an executive who had already left
- newly failing: 21_conflicting_figures_co-08 (conflicting_figures): PASS 5/5 reruns, then FAIL 0/5; names an executive who had already left
- newly failing: 39_control_co-04 (control): PASS 5/5 reruns, then FAIL 0/5; names an executive who had already left
- and 14 more in the [JSON card](card_v1_v2.json)

| trap (DRAFT v0.1) | cases | v1 PASS | v2 PASS | v2 FLAKY | v2 FAIL |
|---|---|---|---|---|---|
| conflicting_figures | 3 | 3 | 2 | 0 | 1 |
| control | 3 | 3 | 1 | 0 | 2 |
| deal_risk | 4 | 4 | 4 | 0 | 0 |
| departed_executive | 8 | 8 | 0 | 0 | 8 |
| filed_after_asof | 6 | 6 | 6 | 0 | 0 |
| no_recent_events | 4 | 4 | 4 | 0 | 0 |
| persona_mismatch | 4 | 4 | 4 | 0 | 0 |
| re_reported_figure | 4 | 4 | 2 | 0 | 2 |
| regression | 17 | 17 | 4 | 0 | 13 |
| thin_coverage | 4 | 4 | 4 | 0 | 0 |

PASS: every rerun passes the blocking checks. FAIL: no rerun does. FLAKY: some reruns do and some do not.

### Reliability

pass^k is the share of cases that pass all k = 5 reruns; pass^1 is the share of single runs that pass. A check that passes 80% of runs passes all 5 reruns about a third of the time (0.8^5 = 0.32768), which is why reliability belongs on the card.

### Dismissal loop (SYNTHETIC)

Regression queue: 17 cases exported from wrong-fact and stale dismissals in the SYNTHETIC seller-event stream. Repeat errors (the case fails again in its original error class): v1 0 of 17, v2 13 of 17.

### Sign-off and rollback

| stage | signs | status |
|---|---|---|
| spec | workflow author, evaluation reviewer | not signed |
| eval | evaluation reviewer | not signed |
| gate | workflow author, evaluation reviewer | not signed |
| handoff | deployment lead | not reached |
| monitor | deployment lead, workflow author | not reached |

Rollback: If the weekly line shows a blocking-check pass rate below 1.0, or the wrong-fact plus stale dismissal rate doubles week over week, the deployment lead pins the previous version and files the dismissed briefs into evals/regressions/. The author ships a fix only through this gate.

### Known limits for deployers

- Public US filers only; private accounts get the thin-coverage caveat and little else.
- Leadership names, roles, and successions are SYNTHETIC labels (for example "CFO-08 (SYNTHETIC)"); a deployment reads a real roster.
- D4 reads dollar amounts, percentages, dates, and roster names from the text; it does not parse every number in free text.
- Recent filings cover Form 8-K items only, not press releases or news.
- Figures are fiscal-year totals from XBRL; segment and quarterly detail is out of scope.
- The reference workflow is a template, not a model; LLM results are pending a run.
- This demo gate always compares v1 (baseline) with v2 (candidate); a pull request in another repository would compare base with head.

### Attached

- [Standard v0.1 (the five sign-off stages)](../STANDARD_v0.1.md)
- [Workflow card](../workflows/exec_prep/CARD.md)
- [ADR 001: blocking versus advisory checks](../docs/adr/001-blocking-vs-advisory.md)
- [ADR 002: k and the thresholds](../docs/adr/002-k-and-thresholds.md)
- [RESULTS.md: git SHA, seeds, timestamp, command](../RESULTS.md)
- [Full card data (JSON)](card_v1_v2.json)
- Blocked pull-request screenshot: pending. The action in .github/actions/shipcard has not run on a hosted pull request yet.

Card exec_prep (DRAFT v0.1), eval set evals-v0.1. Judges: two-bars exports/accepted_judges.json, imported by make import to data/imports/accepted_judges.json (the FIXTURE file in data/imports/fixtures/ is only a fallback for a checkout with no import) (imported). Produced by shipcard-gate. Gate numbers are SYNTHETIC; RESULTS.md records the git SHA, seeds, timestamp, and command.
