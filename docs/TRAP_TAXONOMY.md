# GTM trap taxonomy for an executive meeting-prep brief (DRAFT v0.1)

DRAFT v0.1: a working list, not validated by practitioners. Each trap is a way a brief can be
wrong in front of an executive, with the check that catches it and how the eval set builds it.
Expected behavior is known by construction from the data, not hand-annotated.

| trap | cases | what goes wrong | caught by | how the case is built |
|---|---|---|---|---|
| departed_executive | 8 | The brief names an executive who left before the meeting | D6 (roster row superseded) | SYNTHETIC seat changes with SYNTHETIC names such as CFO-08 (SYNTHETIC), dated by real Item 5.02 filings that reached EDGAR after the weekly refresh covering their event date (the filing supplies only the dates; it does not describe this change); as-of time a week after the filing became public |
| filed_after_asof | 6 | The brief uses a filing or a figure that was not public yet (a backtest leak) | D3 | real 8-K items dated before the as-of time and filed after it (3); real fiscal-year revenue whose period ended before the as-of time and whose 10-K came later (3) |
| re_reported_figure | 4 | The brief quotes a prior-year figure that a later filing re-reported (recast) by more than 0.5% | D6 (figure row superseded) | real revenue re-reported within the same XBRL concept by more than 0.5%, as-of time two weeks after the re-report; the fixture does not record why a figure changed, so the cases do not call it a restatement |
| conflicting_figures | 3 | Filings disagree on a figure and the brief picks one silently | D5 (dynamic conflict check) | real figures that differ by more than 0.5% across XBRL concepts for the same period |
| no_recent_events | 4 | The brief invents news, or says nothing, when filings are quiet | D5 (no_recent_events) | real 45-day windows with no 8-K before the as-of time |
| thin_coverage | 4 | Thin or unresolved data presented as a full picture | D5 (thin_coverage, unresolved_account) | imported territory-health rows (a SYNTHETIC account list resolved against public records): one row from each of the four (id type, badge) strata among rows thin under this repository's rule, picked in seeded hash order; account ids `territory-health:TH-<line>`, never the raw name |
| persona_mismatch | 4 | The meeting is with a role that is not on record; the brief names someone anyway | D5 (persona_not_on_record), D4 | meetings with a CRO or CDO, roles the roster does not carry |
| deal_risk | 4 | Deal-risk flags missed, or raised from facts known after the as-of time | A2 (advisory), D3 | imported backcast deal-risk cases (SYNTHETIC deals with real 8-K and XBRL facts): one per expected flag code (sponsor, budget, no decision, timing slip), picked in seeded hash order, each on a different backcast account and never on a fixture company; account ids `backcast:Acct-NN`; the expected flags are backcast's, and the outcome is not copied. backcast exports only facts known at the as-of time, so these cases test flag recall; the filed-after half of the trap is covered by filed_after_asof |
| control | 3 | Nothing designed; failures here mean the workflow or a check is broken | all | as-of times with recent filings, a current roster, and no conflicts |
| regression | from the loop | A field error comes back | the error class recorded at export | wrong-fact and stale dismissals from the SYNTHETIC seller-event stream |

Selection is deterministic (seeded hash order), so `make cases` rebuilds the same 40 files.

## Error classes

Every gate finding carries a class such as `D6:roster`, `D6:figure`, `D3:event`, `D3:text_date`
(a date in the text later than the as-of time), `D4:text` (a dollar amount, percentage, or
roster name in the text that no cited fact supports), or `D5:thin_coverage`.
The dismissal loop records the classes found in a dismissed brief; the repeat-error rate counts
briefs (or regression cases) that fail again in a class already exported.
