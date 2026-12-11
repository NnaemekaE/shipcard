# Data sources, terms, and attribution

## Code

All code in this repository is under the MIT License (`LICENSE`). `vendor/asofkit` is vendored
unmodified from the backcast repository (MIT; `vendor/asofkit/LICENSE`, `VENDORED.md`). Three
files in `gate/src` (`passk.rs`, `wilson.rs`, `agreement.rs`) contain code copied from the
author's own crates ledgerbench, fair-eval-runner, and judgeaudit (private repositories), each
licensed MIT OR Apache-2.0 and used here under MIT; each file's header names the source crate,
file, and commit.

## U.S. Securities and Exchange Commission, EDGAR

- **Used for.** Form 8-K item codes, event dates, acceptance times, accession numbers, filing
  index links, and fiscal-year XBRL values for 12 US public companies. Company names appear
  only in two fixture tables, `data/fixture/universe.csv` and `data/fixture/entities.parquet`
  (EDGAR's registered names), and as perturbed names (`raw_name`) in the imported
  `data/imports/thin_coverage_accounts.jsonl`; the workflow, every brief, every case, and
  every model request use pseudonyms (Co-01 to Co-12).
- **How it arrives.** shipcard makes no request to sec.gov. `make fixture` reads the fixture
  that the backcast repository committed at tag `asofkit-v0.1.0` (commit
  `ca9af030d4763afa618c1db8c850ea2cb0f08f73`) with `git archive`. backcast fetched it with a
  declared User-Agent at no more than 2 requests per second and kept raw responses in a
  gitignored cache. A future fetch from this repository would use the same vendored client,
  a User-Agent from `SEC_USER_AGENT` (default `shipcard/0.1 (open-source research prototype)`,
  no personal contact details), at most 2 requests per second, and the gitignored `cache/`.
- **Terms.** The SEC privacy and security policy (https://www.sec.gov/about/privacy-information)
  says information presented on sec.gov is public information that may be copied or further
  distributed, and asks users to consider citing the SEC as the source. It asks that the SEC
  seal, logos, and artwork not be used; none is used here. Fair-access rules:
  https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data.
- **What is committed.** Derived values only: dates, times, accession numbers, item codes, form
  types, XBRL numbers, concept names, and links to filing index pages. No filing text.
- **Attribution.** Source: U.S. Securities and Exchange Commission, EDGAR,
  https://www.sec.gov/edgar. Retrieved by backcast in December 2026.

## Files imported from sibling repositories

`make import` copies each file byte for byte from a commit of its producer and stamps it with
the producer repository, the producer commit SHA, the file's sha256, and the import time
(`data/imports/*.provenance.json`). Each producer's own DATA_LICENSES.md holds the full terms.

| file | producer | what | terms |
|---|---|---|---|
| `data/imports/deal_risk_cases.jsonl` | backcast | SYNTHETIC deals and CRM signals, with real 8-K item and XBRL facts (derived values and links, no filing text) known at each as-of time | backcast dedicates its exports to the public domain (CC0 1.0); the SEC parts are public SEC data, cited as above |
| `data/imports/thin_coverage_accounts.jsonl` | territory-health | coverage scores for a SYNTHETIC account list resolved against public records; resolved ids are GLEIF LEIs or SEC CIKs | SYNTHETIC, CC0 1.0 per territory-health; GLEIF data CC0 1.0; SEC data as above |
| `data/imports/accepted_judges.json` | two-bars | judge criteria and their status (all PENDING_LABELS) | from an MIT-licensed repository |

## SYNTHETIC data generated here

| file | what | generator |
|---|---|---|
| `data/fixture/roster_SYNTHETIC.parquet` | SYNTHETIC labels such as "CFO-08 (SYNTHETIC)" on four seats per company; every seat change reuses a real Item 5.02 filing's dates and link, and the filing does not describe that change | `runner/roster.py` |
| `feedback/SYNTHETIC_events.parquet` | 288 SYNTHETIC meetings and seller reactions | `feedback/generator.py`, rates in `feedback/params.yaml` |
| `evals/regressions/SYNTHETIC_regressions.jsonl` | regression cases exported from SYNTHETIC dismissals | `feedback/generator.py` |
| `data/imports/fixtures/FIXTURE_*` | schema-valid stand-ins for three cross-repository files, retired from the eval set and kept for the import-fallback tests; invented facts on placeholder accounts (CIK 0000000000, synthetic:// links) | `runner/contract_fixtures.py` |

Every SYNTHETIC table has an `is_synthetic` column or field. See docs/DATA_CARD_SYNTHETIC.md.
Executive names are role labels with a number, so none can match a real person.

## Model outputs

None are committed. `make llm` would cache responses in the gitignored `cache/llm/` with the
model id, run date, and prompt hash.

## Not used

shipcard fetches no GLEIF, Wikidata, or GDELT data in this version. GLEIF LEIs arrive only
inside the territory-health import listed above. No user CSV (a user's own file would stay
in the gitignored `data/user/`).

## Third-party software (installed, not redistributed)

Python runtime: anthropic (Apache-2.0 since version 2.0; this lock has 2.18.0), httpx (BSD-3-Clause), jsonschema (MIT), NumPy
(BSD-3-Clause), pandas (BSD-3-Clause), PyArrow (Apache-2.0), pydantic (MIT), PyYAML (MIT),
DuckDB (MIT, via asofkit), and their dependencies; certifi (MPL-2.0) is used unmodified.
Development only: pytest (MIT), ruff (MIT), Hypothesis (MPL-2.0, unmodified, never shipped).

Rust (gate): serde, serde_json, sha2, and their dependencies (MIT OR Apache-2.0),
serde_yaml_ng and unsafe-libyaml (MIT), ryu (Apache-2.0 OR BSL-1.0, where BSL-1.0 is the
permissive Boost Software License; used under Apache-2.0), memchr (Unlicense OR MIT),
unicode-ident (MIT OR Apache-2.0, plus Unicode-3.0 data). No AGPL, Business Source License,
ODbL, or non-commercial license anywhere.
