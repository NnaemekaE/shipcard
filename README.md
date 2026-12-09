# shipcard

**The decision this supports: is this version of an agent workflow safe to put in front of a
CRO, and who signs?** shipcard answers it with a one-page release card and a gate that can say
no. The project explores problems in GTM decision systems: here, how a team builds, tests, and
hands off one workflow, and how every "wrong fact" a seller flags becomes a test case for the
next release.

## The 2-minute artifact: the release card

Open [`site/card_v1_v2.html`](site/card_v1_v2.html) in a browser (one self-contained page; the
Markdown version is [`reports/card_v1_v2.md`](reports/card_v1_v2.md), the same text a pull
request gets as a comment). It shows:

- the verdict banner: **BLOCK** for v2 against v1;
- the acceptance criteria with threshold, v1 value, v2 value, and status;
- the top regression side by side: v2 reads better and names a CFO who left before the as-of
  time, with the SEC filing that recorded the change (a **planted regression**);
- judge badges (none imported yet) and the reliability note: a check that passes 80% of runs
  passes all five reruns about a third of the time (0.8^5 = 0.32768);
- known limits for deployers and the regression-queue count from the dismissal loop.

The rules behind the card: [`STANDARD_v0.1.md`](STANDARD_v0.1.md) (two pages: what "done"
means at spec, eval, gate, handoff, and monitor, and who signs) and the Workflow Card
[`workflows/exec_prep/card.yaml`](workflows/exec_prep/card.yaml), rendered on one page as
[`workflows/exec_prep/CARD.md`](workflows/exec_prep/CARD.md). A screenshot of the card and of a
blocked pull request are pending: no pull request has been opened.

## What is real and what is not

| item | label |
|---|---|
| 8-K filing dates, links, item codes, and XBRL figures for 12 public companies | real SEC EDGAR data, via the `asofkit` fixture |
| Executive names on the roster, deal signals, meetings, seller reactions | SYNTHETIC |
| The v2 regression (event-date context, fluent style) | planted, on purpose |
| Reruns (k = 5) of the reference workflow | SYNTHETIC variation from a seeded sampler |
| Rates in `feedback/params.yaml`, the refresh schedule, the 45-day recent-filings window, the deal-risk rules and their 90-day filing window | ASSUMPTION |
| Standard, card, trap taxonomy, risk rules | DRAFT v0.1: expect builders to rewrite half of it in week two |
| Anything about a vendor's product, data, terms, or methods | NOT A CLAIM: nothing here describes one |

Company names never reach the workflow: accounts are pseudonyms (Acct-01 to Acct-12).

## Results (MEASURED)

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

## Limits

- One workflow (an executive meeting-prep brief). The gate and the taxonomy are meant to carry
  over; that is not shown yet.
- A self-built, self-labeled eval set. Expected behavior is known by construction from the data
  (for example, which roster row was current at the as-of time), not hand-annotated. Nobody
  outside this repository has reviewed the cases.
- The traces come from a deterministic reference workflow, not a model. LLM nondeterminism is
  the reason for pass^k; until `make llm` runs, the reruns differ only through a seeded
  SYNTHETIC sampler, and every LLM-dependent number reads "pending run".
- Judge criteria and the human read-through (H1) are pending human labels. The three
  cross-repository imports are pending; FIXTURE files stand in (see below).
- The checks verify the structured fields of a brief (citations, numbers, people) and that a
  named person appears in the text. They do not parse every number out of free text.

## How the card maps to a no-code studio

The card is a checklist, not a file format. YAML plus a pull-request comment is one rendering.
The same fields (job, user, trigger, output contract, criteria with a blocking flag, k, known
limits, owner, rollback, monitoring) could live as a form in a builder's studio, with the gate
running on every saved edit instead of every pull request.

## Method

1. **Fixture.** `make fixture` reads the `asofkit` fixture from the `backcast` repository at tag
   `asofkit-v0.1.0` with `git archive` (never its working tree) and keeps 12 companies.
   `known_at` is when a filing became public: `max(acceptance time, 6:00 a.m. ET on the filing
   date)`. `make derive` adds a SYNTHETIC roster (four seats per company; every seat change is
   pinned to a real Item 5.02 filing's dates and link) and the fact index the gate reads.
2. **Workflow under test.** `runner/workflow.py` writes a brief as a list of typed sentences
   (`schemas/brief.schema.json`). v1 sees only rows public at the as-of time. v2 keys on event
   dates: its leadership roster comes from a weekly incremental job that asks for "events dated
   last week", so a filing that arrives late is never picked up, and its figures keep the first
   value reported for a period. Both are real failure patterns; the results block measures how
   often real filings arrive late.
3. **Eval set.** `make cases` builds 40 cases across nine traps
   ([docs/TRAP_TAXONOMY.md](docs/TRAP_TAXONOMY.md)).
4. **Gate.** `gate/` is a Rust binary. Blocking checks D1 to D6 (citation present, cited fact
   exists, known at the as-of time, numbers and names match, required caveats present, not
   superseded). Advisory checks A1 (length) and A2 (deal-risk flags). pass^k with k = 5, Wilson
   intervals, judge import (ACCEPTED only, advisory), a v1 against v2 case diff, and the verdict.
   Decisions on what blocks: [ADR 001](docs/adr/001-blocking-vs-advisory.md) and
   [ADR 002](docs/adr/002-k-and-thresholds.md).
5. **Dismissal loop.** `make feedback` runs 12 SYNTHETIC weeks of meetings (v0 before the fix,
   v1 after), checks every brief with the gate, draws seller reactions from ASSUMPTION rates,
   and exports every "wrong fact" and "stale" dismissal to `evals/regressions/` with its
   evidence. The next gate run includes them. The weekly quality line is in
   [`reports/weekly_SYNTHETIC.md`](reports/weekly_SYNTHETIC.md).
6. **GitHub Action.** `.github/actions/shipcard/action.yml` runs the gate;
   `.github/workflows/shipcard-pr.yml` posts the card on pull requests that edit
   `workflows/*.yaml`.

Where the build differs from its design notes, and why: [docs/VERIFICATION.md](docs/VERIFICATION.md).

## Reproduce

Needs `uv` (Python 3.12) and a Rust toolchain. No data downloads and no keys; package installs
are the only network use.

```
make sync          # Python environment from uv.lock
make results       # fact index, cases, stream, traces, gate, card, RESULTS.md and this README block
make ci            # lint, format check, clippy -D warnings, Rust and Python tests, drift checks
make reproduce     # rerun the pipeline and fail if any committed output changes
```

Optional:

```
make import        # copy producer files from ../backcast, ../territory-health, ../two-bars
make llm           # v1 and v2 prompts through a model; needs ANTHROPIC_API_KEY, or
                   # SHIPCARD_PROVIDER=openai_compatible with OPENAI_API_KEY and OPENAI_BASE_URL;
                   # responses cached in cache/llm/ with model id, run date, and prompt hash
```

## Cross-repository inputs

| file | producer | status |
|---|---|---|
| `exports/deal_risk_cases.jsonl` | backcast | import pending (FIXTURE in use) |
| `exports/thin_coverage_accounts.jsonl` | territory-health | import pending (FIXTURE in use) |
| `exports/accepted_judges.json` | two-bars | import pending (FIXTURE in use) |

`make import` copies each file from the producer's committed HEAD, validates it against
`schemas/`, and stamps it with the producer repository, its git SHA, the file's sha256, and the
import time. Until then, tiny schema-valid files labeled FIXTURE in `data/imports/fixtures/`
stand in, and every case built from them says so.

## Layout

```
STANDARD_v0.1.md  RESULTS.md  DATA_LICENSES.md  LICENSE  Makefile
workflows/exec_prep/   card.yaml  CARD.md  prompt_v1.md  prompt_v2.md  sampler.yaml
evals/                 cases/*.json  regressions/*.jsonl  human_review/
runner/                run.py  llm_client.py  workflow.py  context.py  cases.py  results.py
gate/                  Cargo.toml  src/{checks,passk,agreement,wilson,verdict,render,card}.rs
feedback/              generator.py  weekly.py  params.yaml  SYNTHETIC_events.parquet
data/fixture/          SEC fixture (12 companies) + roster_SYNTHETIC.parquet
vendor/asofkit/        vendored, unmodified (VENDORED.md)
docs/                  adr/  TRAP_TAXONOMY.md  VERIFICATION.md  DATA_CARD_SYNTHETIC.md
site/card_v1_v2.html   the release card
```

## Licenses

Code: MIT ([LICENSE](LICENSE)). Data sources, terms, and attribution:
[DATA_LICENSES.md](DATA_LICENSES.md). The gate vendors three small statistics modules (pass^k,
Wilson interval, Cohen's kappa) from the author's own MIT or Apache-2.0 crates; each file names
its source repository, file, and commit.
