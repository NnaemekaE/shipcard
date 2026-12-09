# Verification and deviations

Where the design notes for this build and reality disagree, the build follows reality. Each
entry says what was planned, what was found (with a source where one exists), and what the
code does. Checked on 2026-12-08.

## 1. Executive names cannot come from the 8-K text here

- **Planned.** Executives, and who left when, from Item 5.02 filings.
- **Found.** The submissions JSON gives item codes and dates, not names. Reading names needs the
  filing documents on www.sec.gov, which refused requests from a generic automated User-Agent
  during the backcast build. The SEC asks automated tools to identify themselves
  (https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data), and this
  project puts no personal contact details in a User-Agent.
- **Code.** `runner/roster.py` builds a SYNTHETIC roster: invented names on four seats, each
  seat change pinned to a real Item 5.02 filing's event date, `known_at`, and link. The release
  card and every brief say the names are SYNTHETIC.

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
- **Code.** `card.yaml` and the prompts carry the swap (v1 `claude-opus-5-5`, v2
  `claude-sonnet-5-5`; both ASSUMPTION defaults, overridable with `SHIPCARD_MODEL_V1` and
  `SHIPCARD_MODEL_V2`; check them against the provider's live model list before `make llm`,
  for example https://platform.claude.com/docs/en/about-claude/models/overview). The model ids
  were checked against the provider's model table on 2026-12-08. The reference workflow
  reproduces the prompt change's effect deterministically (event-date context, fluent style).
  Every LLM number reads "pending run".

## 5. The planted regression is a data-layer bug, not only a prompt

- **Found.** Real filings often arrive after a weekly job keyed on event date has already run
  for their week (the RESULTS block measures the share for Item 5.02). A prompt alone cannot
  make a model name a departed executive if its context is correct; a context built by an
  event-date job can.
- **Code.** v2's context (`runner/context.py`, `event_date` mode) is the planted bug; its prompt
  (`prompt_v2.md`) asks for the warmer style and event dates.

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
  `schemas/accepted_judges.schema.json`), but none has committed its export file yet, so
  `make import` reports "import pending". The producers' facts use kinds `sec_8k_item`
  (attribute `8-K Item 5.02: <title>`), `crm_signal`, and `crm_opportunity_history`; the
  thin-coverage badges are `High`, `Medium`, `Verify before quoting`, and `No public match`;
  two-bars judges criteria `c2_why_now` to `c6_would_change`.
- **Code.** `schemas/*.schema.json` mirror the producers' schemas (a FIXTURE row may also carry
  `label`). The FIXTURE files use the same vocabulary, and the working-tree exports of backcast
  (251 rows) and territory-health (125 rows) validated against these schemas on 2026-12-08. The
  deal-risk rules in `runner/workflow.py` (DRAFT v0.1, ASSUMPTION) read 8-K items within 90 days
  of the as-of time, the latest CRM signal per attribute, and CloseDate pushes. backcast's own
  expected flags also use deal stage and revenue decline, which these rules do not read, so
  once the real file is imported the advisory A2 check will show misses. A2 is advisory by
  design (ADR 001); closing the gap is a reviewed change to the rules.

## 12. Not done in this build

- The 90-second recording and GitHub Pages hosting (out of scope); `site/` opens locally.
- A screenshot of the card and a demo pull request blocked by the gate: no pull request is
  opened from this build.
