# shipcard

**The decision this supports: is this version of an agent workflow safe to put in front of a
CRO, and who signs?** shipcard answers it with a one-page release card and a gate that can say
no. The project explores problems in GTM decision systems: here, how a team builds, tests, and
hands off one workflow, and how every "wrong fact" a seller flags becomes a test case for the
next release.

## The 2-minute artifact: the release card

Read [`reports/card_v1_v2.md`](reports/card_v1_v2.md): the release card as a pull request gets
it in a comment. The same card as one printable page is
[`site/card_v1_v2.html`](site/card_v1_v2.html) (open it locally; `site/index.html` forwards
there), and a picture of it is [`site/card_v1_v2.png`](site/card_v1_v2.png).

![The release card: verdict BLOCK for v2 against v1](site/card_v1_v2.png)

The card shows:

- the verdict in plain words: **BLOCK**, because v2 newly fails cases that v1 passed in every
  rerun, and every one of them names an executive who had already left;
- the labels first: no model ran (template output), gate numbers are SYNTHETIC, executive
  names are SYNTHETIC, and v2 is a **planted regression** with one bug (its roster job is keyed
  on event date);
- the criteria with thresholds, values for v1 and v2, pass^1 next to pass^5, and intervals over
  cases;
- the top regression side by side, with the failing sentence marked. The dates and link come
  from a real SEC Item 5.02 filing used only for its dates; the filing does not describe the
  SYNTHETIC change;
- the case diff split into eval-set and regression-queue rows, the sign-off strip, the rollback
  rule, and known limits for deployers.

The rules behind the card: [`STANDARD_v0.1.md`](STANDARD_v0.1.md) (two pages: what "done"
means at spec, eval, gate, handoff, and monitor, and who signs) and the Workflow Card
[`workflows/exec_prep/card.yaml`](workflows/exec_prep/card.yaml), rendered on one page as
[`workflows/exec_prep/CARD.md`](workflows/exec_prep/CARD.md). A screenshot of a blocked pull
request is pending: no pull request has been opened.

## What is real and what is not

| item | label |
|---|---|
| 8-K filing dates, links, item codes, and XBRL figures for 12 public companies | real SEC EDGAR data, via the `asofkit` fixture |
| Executive names, roles, and seat changes (for example "CFO-08 (SYNTHETIC)"), meetings, seller reactions | SYNTHETIC |
| Deal-risk cases (4) and thin-coverage rows (4) | IMPORTED from backcast and territory-health, stamped with the producer commit SHA and file sha256; the deals, CRM signals, and account list are SYNTHETIC, the 8-K, XBRL, GLEIF, and SEC facts on them are real |
| The v2 regression: one bug, its roster job keyed on event date; its wording is warmer but drops nothing | planted, on purpose |
| Briefs | template output of a deterministic reference workflow; no model ran |
| Reruns (k = 5) of the reference workflow | SYNTHETIC variation from a seeded sampler |
| Rates in `feedback/params.yaml`, the refresh schedule, the 45-day recent-filings window, the deal-risk rules and their 90-day filing window | ASSUMPTION |
| "v2 reads better" | ILLUSTRATIVE: no reader has rated the briefs |
| Standard, card, trap taxonomy, risk rules | DRAFT v0.1: expect its authors to rewrite half of it in week two |
| Anything about a vendor's product, data, terms, or methods | NOT A CLAIM: nothing here describes one |

Company names, tickers, CIKs, and links never reach the model's fact sheet: accounts are
pseudonyms (Co-01 to Co-12), and `tests/test_llm_path.py` checks every request.

Terms used below. **Eval set**: the 40 designed cases. **Regression queue**: cases exported
from SYNTHETIC seller dismissals. **pass^5**: the share of cases that pass all five reruns.
**pass^1**: the share of single runs that pass. **Newly failing**: passed every rerun under v1
and not under v2. **PASS / FLAKY / FAIL**: every rerun passes the blocking checks, some do, none
do.

## Results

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

## Limits

- One workflow (an executive meeting-prep brief). The gate and the taxonomy are meant to carry
  over; that is not shown yet.
- A self-built, self-labeled eval set. Expected behavior is known by construction from the data
  (for example, which roster row was current at the as-of time), not hand-annotated. Nobody
  outside this repository has reviewed the cases. v1 passes every case by construction.
- No model ran. The traces come from a deterministic reference workflow; LLM nondeterminism is
  the reason for pass^k, and until `make llm` runs, the reruns differ only through a seeded
  SYNTHETIC sampler and every LLM-dependent number reads "pending run".
- Judge criteria and the human read-through (H1) are pending human labels. two-bars marks all
  six of its criteria PENDING_LABELS, so the gate imports none.
- The deal-risk expected flags are backcast's, set by its generator's rules, which differ from
  this workflow's DRAFT v0.1 risk rules. The advisory A2 check shows the gap; it is not a
  verdict on either rule set.
- The checks read dollar amounts, percentages, ISO dates, and roster names out of the text, and
  check the structured fields (citations, numbers, people). They do not read counts,
  spelled-out numbers, or dates in other formats.

## Other renderings of the card

The card is a checklist, not a file format. YAML plus a pull-request comment is one rendering.
The same fields (job, user, trigger, output contract, criteria with a blocking flag, k, known
limits, owner, rollback, monitoring) could live as a form in a workflow editor, with the gate
running on every saved edit instead of every pull request.

## Using the gate elsewhere

This repository's pull-request workflow is a demo: its card holds two fixed versions, so the
gate always compares v1 (baseline) with v2 (the planted regression). In a repository that
holds a real workflow, the action would build the base branch's version and the head's and
pass them as `baseline` and `candidate`.

## Method

1. **Fixture.** `make fixture` reads the `asofkit` fixture from the `backcast` repository at tag
   `asofkit-v0.1.0` with `git archive` (never its working tree) and keeps 12 companies.
   `known_at` is when a filing became public: `max(acceptance time, 6:00 a.m. ET on the filing
   date)`. `make derive` adds a SYNTHETIC roster (four seats per company; every seat change is
   dated by a real Item 5.02 filing, which does not describe the change) and the fact index the
   gate reads.
2. **Workflow under test.** `runner/workflow.py` writes a brief as a list of typed sentences
   (`schemas/brief.schema.json`). v1 sees only rows public at the as-of time. v2 has one bug:
   its leadership roster comes from a weekly incremental job that asks for "changes dated last
   week", so a seat change filed late is never picked up. Its filings, figures, and deal facts
   are read as of the known time, exactly like v1, so every case v2 newly fails is a roster
   case. How often real Item 5.02 filings arrive too late for such a job is measured in the
   results; the job itself is built for this demo.
3. **Eval set.** `make cases` builds 40 cases across nine traps
   ([docs/TRAP_TAXONOMY.md](docs/TRAP_TAXONOMY.md)). The answer key (`runner/cases.py`) is
   written apart from the workflow, so a workflow bug cannot also write the expected labels.
   Eight cases come from the imports: one backcast deal-risk case per expected flag code and
   one territory-health row per (id type, badge) stratum, picked in seeded hash order, with
   every producer id namespaced (`backcast:Acct-NN`, `territory-health:TH-NNN`).
4. **Gate.** `gate/` is a Rust binary. Blocking checks D1 to D6 (citation present, cited fact
   exists, known at the as-of time, amounts, percentages, and names in the text match, required
   caveats present, not superseded). Advisory checks A1 (length) and A2 (deal-risk flags).
   pass^k with k = 5, Wilson intervals over cases, judge import (ACCEPTED only, advisory), a v1
   against v2 case diff, and the verdict: SHIP when every bar is met and nothing is pending,
   SHIP WITH CAVEATS when an advisory item misses or is pending, BLOCK when a blocking bar
   misses or a case newly fails. Decisions on what blocks:
   [ADR 001](docs/adr/001-blocking-vs-advisory.md) and
   [ADR 002](docs/adr/002-k-and-thresholds.md) (both proposed, not signed).
5. **Dismissal loop.** `make feedback` runs 12 SYNTHETIC weeks of meetings (v0 before the fix,
   v1 after), checks every brief with the gate, draws seller reactions from ASSUMPTION rates,
   and exports each distinct "wrong fact" or "stale" error to `evals/regressions/` with its
   evidence; a repeat dismissal of the same error is linked to the first case. The next gate
   run includes them. The weekly quality line is in
   [`reports/weekly_SYNTHETIC.md`](reports/weekly_SYNTHETIC.md).
6. **GitHub Action.** `.github/actions/shipcard/action.yml` runs the gate;
   `.github/workflows/shipcard-pr.yml` posts the card on pull requests that edit
   `workflows/*.yaml`.

Where the build differs from its design notes, and why: [docs/VERIFICATION.md](docs/VERIFICATION.md).

## Reproduce

Needs `uv` (0.5.28 in CI, Python 3.12) and Rust (1.100.1 in CI; the gate builds on 1.85 or
later). No data downloads and no keys; package installs are the only network use.

```
make sync          # Python environment from uv.lock
make results       # fact index, cases, stream, traces, gate, card, RESULTS.md and this README block
make ci            # lint, format check, clippy -D warnings, Rust and Python tests, drift checks
make reproduce     # rerun the pipeline; fail if any file differs from the commit, new files included
```

Optional:

```
make import        # copy producer files from ../backcast, ../territory-health, ../two-bars
make llm           # v1 and v2 prompts through a model, then the contamination probe; needs
                   # ANTHROPIC_API_KEY (or SHIPCARD_PROVIDER=openai_compatible with
                   # OPENAI_API_KEY and OPENAI_BASE_URL) and fails in plain words without one;
                   # responses cached in cache/llm/ with model id, run date, and prompt hash
make gate SOURCE=llm GATE_FLAGS="--exclude runs/llm/contaminated.txt"
                   # gate the model traces, leaving out cases the probe flagged
make screenshot    # site/card_v1_v2.png from the HTML card (needs a local Chrome)
```

Keys belong in the environment or a local `.env`, which git ignores.

## Cross-repository inputs

| file | producer | status |
|---|---|---|
| `exports/deal_risk_cases.jsonl` | backcast | imported (294 rows; 4 enter the eval set) |
| `exports/thin_coverage_accounts.jsonl` | territory-health | imported (128 rows; 4 enter the eval set) |
| `exports/accepted_judges.json` | two-bars | imported (6 criteria, all PENDING_LABELS, so 0 ACCEPTED) |

`make import` copies each file from the producer's committed HEAD (never its working tree),
validates it against `schemas/`, and stamps it with the producer repository, its git SHA, the
file's sha256, and the import time (`data/imports/*.provenance.json`). A stamp holds no local
path. `make cases` refuses to build the eval set from the FIXTURE stand-ins in
`data/imports/fixtures/`; they remain only for the tests of the import fallback.

## Layout

```
STANDARD_v0.1.md  RESULTS.md  DATA_LICENSES.md  LICENSE  Makefile
workflows/exec_prep/   card.yaml  CARD.md  prompt_v1.md  prompt_v2.md  sampler.yaml
evals/                 cases/*.json  regressions/*.jsonl  human_review/
runner/                run.py  llm_client.py  workflow.py  context.py  cases.py  results.py  drift.py
gate/                  Cargo.toml  src/{checks,text,passk,agreement,wilson,verdict,render,card}.rs
feedback/              generator.py  weekly.py  params.yaml  SYNTHETIC_events.parquet
data/fixture/          SEC fixture (12 companies) + roster_SYNTHETIC.parquet
vendor/asofkit/        vendored, unmodified (VENDORED.md)
docs/                  adr/  TRAP_TAXONOMY.md  VERIFICATION.md  DATA_CARD_SYNTHETIC.md
reports/               card_v1_v2.{md,json}  weekly_SYNTHETIC.{md,csv}
site/                  card_v1_v2.html (the printable card)  card_v1_v2.png  index.html
```

## Licenses

Code: MIT ([LICENSE](LICENSE)). Data sources, terms, and attribution:
[DATA_LICENSES.md](DATA_LICENSES.md). The gate vendors three small statistics modules (pass^k,
Wilson interval, Cohen's kappa) from the author's own MIT or Apache-2.0 crates; each file names
its source crate, file, and commit.
