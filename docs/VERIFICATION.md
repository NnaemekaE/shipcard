# Verification and deviations

Where the design notes for this build and reality disagree, the build follows reality. Each
entry says what was planned, what was found (with a source where one exists), and what the
code does. Checked on 2026-12-08 and updated on 2026-12-09.

## 1. Executive names cannot come from the 8-K text here

- **Planned.** Executives, and who left when, from Item 5.02 filings.
- **Found.** The fixture holds item codes and dates from EDGAR's submissions data, not
  names. Names would need the filing documents themselves, and this repository makes no SEC
  requests (section 8). The SEC asks automated tools to identify themselves
  (https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data), and this
  project puts no personal contact details in a User-Agent.
- **Code.** `runner/roster.py` builds a SYNTHETIC roster: labels such as "CFO-08 (SYNTHETIC)" on
  four seats, each seat change dated by a real Item 5.02 filing's event date, `known_at`, and
  link. The filing is used only for its dates; it does not describe the SYNTHETIC change, and
  the card says so wherever it shows the link.

## 2. `known_at` is public availability, not the acceptance stamp

- **Planned.** `known_at` = acceptance time.
- **Found.** Filings accepted after 5:30 p.m. ET get the next business day's filing date and are
  disseminated then (SEC: https://www.sec.gov/submit-filings/filer-support-resources/how-do-i-guides/determine-status-my-filing).
  Details and counts: backcast `docs/VERIFICATION.md`, section 2.
- **Code.** The fixture uses asofkit's rule, `known_at = max(acceptance time, 6:00 a.m. ET on
  the filing date)`. shipcard inherits it unchanged.

## 3. A sixth blocking check (D6, not superseded)

- **Planned.** Five blocking checks: citation present, cited fact exists, `known_at` at or
  before the as-of date, numbers match, thin data disclosed.
- **Found.** The departed-executive trap passes all five: the stale roster row was public
  before the meeting. What makes it wrong is that a later row for the same seat was also
  public.
- **Code.** D6 checks currency against the fact index's `supersede_key`. "Thin data disclosed"
  is part of D5, which also covers no recent filings, conflicting figures, a role not on
  record, and an unresolved account. Rationale: docs/adr/001-blocking-vs-advisory.md.

## 4. The "model swap" exists only in the LLM path

- **Planned.** v2 is a prompt change plus a model swap.
- **Found.** No model run is allowed in this build.
- **Code.** The swap was dropped: a second difference would make the card unable to say why a
  case changed. Both versions name `claude-opus-5-5` in `card.yaml` (an ASSUMPTION default,
  overridable with `SHIPCARD_MODEL_V1` and `SHIPCARD_MODEL_V2`; check it against the
  provider's live model list before `make llm`, for example
  https://platform.claude.com/docs/en/about-claude/models/overview). v2 differs from v1 in its
  roster job (the planted bug) and in wording only; its wording drops no caveat. Every LLM
  number reads "pending run", and RESULTS.md records "Model ids: none" until a model runs.

## 5. The planted regression is a data-layer bug, not only a prompt

- **Found.** Real filings often arrive after a weekly job keyed on event date has already run
  for their week (the RESULTS block measures the share for Item 5.02). A prompt alone cannot
  make a model name a departed executive if its context is correct; a roster built by an
  event-date job can.
- **Code.** v2's context (`runner/context.py`, `roster_event_date` mode) is the planted bug,
  and the only one: its roster comes from the weekly event-date job, while its filings,
  figures, and deal facts are read as of the known time, exactly like v1
  (`tests/test_workflow.py::test_the_planted_bug_touches_only_the_roster`). So every case v2
  newly fails is a roster case, and the card says how many. Its prompt (`prompt_v2.md`) asks
  for a warmer style and still dates filings by when they became public. An earlier version
  also kept first-reported figures and dropped caveats in some reruns; three faults made the
  BLOCK impossible to attribute, so they were removed. The weekly job is an illustration
  built for this demo, not a measured pipeline; only the late-arrival share is measured.

## 6. Fallback models are off by default

- **Code.** `runner/llm_client.py` never retries a request on another model: a fallback would
  mix two models' outputs under one version's name and corrupt the eval. A deployment can add
  one; the cache records the model that actually served each response (`served_model`).

## 7. Vendored statistics modules

- **Planned.** Publish the source crates or vendor the needed modules with attribution.
- **Code.** `gate/src/passk.rs` (ledgerbench `src/metrics.rs` at
  `b3e0f6c7bf1d0d967b2b9dcc12b096f421639614`), `gate/src/wilson.rs` (fair-eval-runner
  `src/stats.rs` at `72b48814b9093ad0e8f85214b34d76f164092507`), `gate/src/agreement.rs`
  (judgeaudit `src/stats/agreement.rs` and `src/stats/mod.rs` at
  `2ae98f33b421d17d89d0179a4975f922ab42c09c`). Functions copied without changes; the only
  adaptation is a smaller `Undefined` type without the thiserror dependency, stated in the
  header.

## 8. SEC request rate

- **Planned.** At most 10 requests per second (the SEC's stated maximum).
- **Code.** This repository makes no SEC requests. Any future fetch uses at most 2 per second,
  the stricter rule for these builds.

## 9. GitHub Action comment permissions

- **Found.** The workflow token can write pull-request comments when the workflow grants
  `pull-requests: write`; on pull requests from forks the token is read-only
  (https://docs.github.com/en/actions/security-for-github-actions/security-guides/automatic-token-authentication).
- **Code.** `.github/workflows/shipcard-pr.yml` grants `pull-requests: write` and posts with
  `gh`. On a fork the gate still runs and the card is written to the job summary; only the
  comment fails.

## 10. Arithmetic on the card

- 0.8^5 = 0.32768 (unit test `eighty_percent_passes_five_reruns_about_a_third_of_the_time` in
  `gate/src/passk.rs`). The notes' "about 0.33" holds.

## 11. Producer contracts: the consumer follows the producers' published vocabulary

- **Planned.** Deal-risk cases from backcast and low-coverage rows from territory-health, with
  shapes left open in the design notes.
- **Found.** All three producers now publish JSON Schemas (backcast `backcast/exports.py`,
  territory-health `exports/thin_coverage_accounts.schema.json`, two-bars
  `schemas/accepted_judges.schema.json`). On 2026-12-09 all three export files were
  committed, and `make import` copied them from backcast 41e07bebfda2, territory-health
  ddbc8d7e7bf8, and two-bars 726258eb8dc3 (stamps in `data/imports/*.provenance.json`). Every
  row validated against `schemas/`. The producers' facts use kinds `sec_8k_item`
  (attribute `8-K Item 5.02: <title>`), `crm_signal`, and `crm_opportunity_history`; the
  thin-coverage badges are `High`, `Medium`, `Verify before quoting`, and `No public match`;
  two-bars judges criteria `c2_why_now` to `c6_would_change`.
- **Code.** `schemas/*.schema.json` mirror the producers' schemas (a FIXTURE row may also carry
  `label`). `runner/cases.py` takes a seeded, stratified selection of the imports (one deal-risk
  case per expected flag code, one thin-coverage row per id type and badge), namespaces every
  producer id, and refuses to build cases from the FIXTURE stand-ins. The deal-risk rules in
  `runner/workflow.py` (DRAFT v0.1, ASSUMPTION) read 8-K items within 90 days of the as-of
  time, the latest CRM signal per attribute, and CloseDate pushes. backcast's expected flags
  also use deal stage, days in stage, and a known revenue decline, and count one CloseDate push
  as a slip, so the advisory A2 check shows misses on the imported cases (RESULTS.md lists
  them). A2 is advisory by design (ADR 001); closing the gap is a reviewed change to the rules,
  not something this integration step decides.
- **Judges.** two-bars lists six criteria, all PENDING_LABELS, so the gate imports none (0 of
  6) and shows each as not imported.

## 12. The checks read the text, within limits

- **Found.** A brief could state a figure, a date, or a name in its text that its structured
  fields did not declare, and the gate would not see it.
- **Code.** `gate/src/text.rs` reads dollar amounts (`$51.4B`, `$730M`, `$1,250`), signed and
  worded percentages, ISO dates, and roster names out of each sentence. D4 fails a stated
  amount or percentage that no declared number matches, a declared number the text never
  states, and a roster name the sentence does not cite (a predecessor named in a cited
  succession row is allowed). D3 fails a date later than the as-of time unless a cited deal
  fact holds it (a planned close date). D1 fails an uncited sentence that states a date.
  Limits: counts, spelled-out numbers, and dates in other formats are not read.

## 13. Re-reported, not restated

- **Found.** 8 of 51 fiscal-year revenue series change value in a later filing, one by
  0.002%. The fixture does not record why a value changed (a restatement, a recast after a
  business was separated, a reclassification), so "restated" would claim more than the data
  shows.
- **Code.** The cases and the card say "re-reported". D6 treats a re-reported figure as
  superseded only when it moved by more than 0.5% (`CONFLICT_REL`, the same bar as conflicting
  figures); a smaller change is not a trap and builds no case.

## 14. Not done in this build

- The 90-second recording and GitHub Pages hosting (out of scope); `site/` opens locally, and
  `site/index.html` forwards to the card.
- A demo pull request blocked by the gate: no pull request is opened from this build, so the
  card lists that screenshot as pending.
