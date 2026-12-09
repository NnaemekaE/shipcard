# shipcard. Every number in RESULTS.md comes from `make results`.
SHELL := /bin/bash
export PATH := $(HOME)/.cargo/bin:$(PATH)

UV ?= uv
PY := $(UV) run --locked python
CARGO := cargo
GATE_DIR := gate
GATE := $(GATE_DIR)/target/release/shipcard-gate
CARD ?= workflows/exec_prep/card.yaml
BASELINE ?= v1
CANDIDATE ?= v2
REPORT ?= reports/card_$(BASELINE)_$(CANDIDATE)
SITE ?= site/card_$(BASELINE)_$(CANDIDATE).html
GATE_FLAGS ?=
INDEX := data/fixture/fact_index.jsonl
STREAM := runs/stream

.PHONY: help sync lint format format-check test gate-build rust-fmt rust-fmt-check clippy \
	rust-test fixture derive contract-fixtures cases stream feedback traces gate card \
	card-check pipeline results results-check import llm ci reproduce clean

help:
	@echo "make results    rebuild every derived file and write RESULTS.md (offline)"
	@echo "make ci         lint, format check, clippy, tests, drift checks (what CI runs)"
	@echo "make reproduce  rerun the pipeline and fail if a committed output changes"
	@echo "make import     copy producer files from sibling repositories (FIXTURE fallback)"
	@echo "make llm        run v1 and v2 through a model (needs a key; never run by CI)"

sync:
	$(UV) sync --locked

lint:
	$(UV) run --locked ruff check .

format:
	$(UV) run --locked ruff format .

format-check:
	$(UV) run --locked ruff format --check .

test:
	$(UV) run --locked pytest

gate-build:
	$(CARGO) build --release --locked --manifest-path $(GATE_DIR)/Cargo.toml

rust-fmt:
	$(CARGO) fmt --manifest-path $(GATE_DIR)/Cargo.toml

rust-fmt-check:
	$(CARGO) fmt --manifest-path $(GATE_DIR)/Cargo.toml --check

clippy:
	$(CARGO) clippy --locked --manifest-path $(GATE_DIR)/Cargo.toml --all-targets -- -D warnings

rust-test:
	$(CARGO) test --locked --manifest-path $(GATE_DIR)/Cargo.toml

# Rebuild data/fixture from the backcast tag (needs ../backcast; the result is committed).
fixture:
	$(PY) -m runner.fixture

# Offline: SYNTHETIC roster, fact index, manifest.
derive:
	$(PY) -m runner.derive

contract-fixtures:
	$(PY) -m runner.contract_fixtures

cases: derive
	$(PY) -m runner.cases

# The SYNTHETIC seller-event stream: meetings and briefs, gate findings, reactions, regressions.
stream: gate-build derive
	$(PY) -m feedback.generator briefs
	$(GATE) check --card $(CARD) --index $(INDEX) --cases $(STREAM)/cases_SYNTHETIC.jsonl \
		--traces $(STREAM)/briefs_SYNTHETIC.jsonl --out $(STREAM)/checks_SYNTHETIC.jsonl
	$(PY) -m feedback.generator events
	$(PY) -m feedback.weekly

feedback: stream

traces: derive
	$(PY) -m runner.run --versions $(BASELINE),$(CANDIDATE)

gate: gate-build derive
	$(GATE) gate --card $(CARD) --index $(INDEX) --cases evals/cases --regressions evals/regressions \
		--judges $$($(PY) -m runner.imports --which accepted_judges) \
		--baseline runs/reference/$(BASELINE).jsonl --candidate runs/reference/$(CANDIDATE).jsonl \
		--out-json $(REPORT).json --out-md $(REPORT).md --out-html $(SITE) $(GATE_FLAGS)

card: gate-build
	$(GATE) card --card $(CARD) --out workflows/exec_prep/CARD.md

card-check: gate-build
	$(GATE) card --card $(CARD) --out workflows/exec_prep/CARD.md --check

# Everything RESULTS.md reads, in order.
pipeline: cases stream traces gate card

results: pipeline
	$(PY) -m runner.results

results-check:
	$(PY) -m runner.results --check

# Rerun the pipeline and fail if any committed output changed. The events parquet is compared
# by content inside the weekly report and RESULTS.md, not by bytes.
reproduce: pipeline results-check
	git diff --exit-code -- evals site reports workflows/exec_prep/CARD.md

import:
	$(PY) -m runner.imports

llm:
	$(PY) -m runner.run --mode llm --versions v1,v2

ci: lint format-check rust-fmt-check clippy rust-test reproduce test

clean:
	rm -rf runs $(INDEX) $(GATE_DIR)/target
