# ADR 002: k = 5 reruns, pass^5 = 1.0 for blocking criteria

Status: proposed (DRAFT v0.1). Deciders: evaluation reviewer, deployment lead. Nobody has signed it yet.

## Context

A model-backed workflow gives different briefs on reruns of the same input. An average pass
rate hides the case a seller will hit. pass^k (the share of cases that pass all k reruns, from
the tau-bench line of work) measures what a seller sees over repeated use.

The arithmetic that sets the bar: a check that passes 80% of runs passes all five reruns
0.8^5 = 0.32768 of the time, about a third. At 95% per run it is 0.774; at 99%, 0.951.

## Decision

- **k = 5.** Enough reruns that a 20% flake rate shows up in most cases (a case with p = 0.8
  fails at least one of five reruns 67% of the time), cheap enough to run on every change.
  The estimator is the unbiased `C(c, k) / C(n, k)`; with n = k it is all or nothing per case.
- **Blocking threshold: pass^5 = 1.0** on every blocking criterion, over the eval set plus the
  regression cases. One flaky case blocks.
- **Advisory thresholds:** A1 pass rate 0.9, A2 pass rate 0.8. Reported with 95% Wilson
  intervals; they move the verdict to SHIP WITH CAVEATS, never BLOCK.
- **Intervals.** Every rate on the card carries a 95% Wilson interval over cases: n is the
  number of cases, because the k reruns of one case are not independent draws. A perfect
  pass^5 on a finite case set still has a lower bound below 1.0: the card shows the bound
  rather than claiming certainty.

## Consequences

- The reference workflow's reruns differ only through a seeded SYNTHETIC sampler (phrasing and
  optional sentences; the caveat-drop rate is 0 for both styles). The numbers show how the
  gate treats variance; they say nothing about a real model until `make llm` runs.
- k and the thresholds live in `card.yaml`. Changing them is a reviewed change to the card.
- If an LLM run makes pass^5 = 1.0 unreachable on a criterion, the fix is the workflow or the
  check, argued in a new ADR, not a quiet threshold change.
