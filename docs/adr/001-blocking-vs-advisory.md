# ADR 001: Which criteria block a release, and which only advise

Status: proposed (DRAFT v0.1). Deciders: workflow author, evaluation reviewer. Nobody has signed it yet.

## Context

A release gate that blocks on everything gets bypassed; a gate that blocks on nothing is a
report. The meeting-prep brief is read by a seller minutes before an executive meeting. The
failures that cost the seller the room are factual: a person who left, a figure that was
re-reported, a filing that had not happened yet, a number with no source, a gap smoothed over.
Style, length, and tone matter, but a seller can recover from them.

## Decision

1. **Blocking (D1 to D6), all deterministic:** citation present; cited fact exists and belongs
   to the account; known at or before the as-of time (cited facts and dates in the text);
   dollar amounts, percentages, and names in the text match the cited facts;
   required caveats present (thin data, no recent filings, conflicting figures, a role not on
   record, an unresolved account); no cited fact superseded at the as-of time.
2. **Advisory:** A1 length budget (10 sentences, 170 words), A2 deal-risk flags surfaced (the
   loss taxonomy is DRAFT v0.1), H1 the deployment lead's read-through (pending human labels),
   and every judge criterion.
3. **Judges never block in v0.1.** A judge criterion enters the card only if the upstream audit
   marked it ACCEPTED (Cohen's kappa against people, lower 95% bound at least 0.6). Even then it
   is advisory until a reviewed change to the card says otherwise.
4. **A newly failing case blocks** regardless of totals: a case that passed every rerun under the
   baseline and fails any rerun under the candidate.

## Why D6 exists

The design notes listed five blocking checks. Running them showed a gap: a departed executive
is named from a roster row that *was* public before the meeting, so "known at or before the
as-of time" passes. The error is that a later row (the successor) was also public. D6 checks
currency: no cited row may have a later, different row with the same key public by the as-of
time. Without D6 the planted regression's headline failure would pass the gate.

## Consequences

- Only seller-facing correctness can stop a release; the eval runs in minutes.
- A deterministic check can be wrong in a fixed way; every check has unit tests in `gate/` and
  the case set includes controls so a check that fires on everything shows up.
- Advisory misses appear on the card as caveats and move the verdict to SHIP WITH CAVEATS.
