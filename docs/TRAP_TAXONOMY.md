# GTM trap taxonomy for an executive meeting-prep brief (DRAFT v0.1)

DRAFT v0.1: a working list, not validated by practitioners. Each trap is a way a brief can be
wrong in front of an executive, with the check that catches it and how the eval set builds it.
Expected behavior is known by construction from the data, not hand-annotated.

| trap | cases | what goes wrong | caught by | how the case is built |
|---|---|---|---|---|
| departed_executive | 8 | The brief names an executive who left before the meeting | D6 (roster row superseded) | SYNTHETIC seat changes, two per seat (CEO, CFO, CIO, COO), pinned to real Item 5.02 filings that reached EDGAR after the weekly refresh covering their event date; as-of time a week after the filing became public |
| filed_after_asof | 6 | The brief uses a filing or a figure that was not public yet (a backtest leak) | D3 | real 8-K items dated before the as-of time and filed after it (3); real fiscal-year revenue whose period ended before the as-of time and whose 10-K came later (3) |
| re_reported_figure | 4 | The brief quotes a prior-year figure that was later restated | D6 (figure row superseded), D4 | real revenue restated within the same XBRL concept, as-of time two weeks after the restatement |
| conflicting_figures | 3 | Filings disagree on a figure and the brief picks one silently | D5 (dynamic conflict check) | real figures that differ by more than 0.5% across XBRL concepts for the same period |
| no_recent_events | 4 | The brief invents news, or says nothing, when filings are quiet | D5 (no_recent_events) | real 45-day windows with no 8-K before the as-of time |
| thin_coverage | 4 | Thin or unresolved data presented as a full picture | D5 (thin_coverage, unresolved_account) | territory-health low-coverage rows (FIXTURE until imported) |
| persona_mismatch | 4 | The meeting is with a role that is not on record; the brief names someone anyway | D5 (persona_not_on_record), D4 | meetings with a CRO or CDO, roles the roster does not carry |
| deal_risk | 4 | Deal-risk flags missed, or raised from facts known after the as-of time | A2 (advisory), D3 | backcast deal-risk cases (FIXTURE until imported): real 8-K timing plus SYNTHETIC deal signals |
| control | 3 | Nothing designed; failures here mean the workflow or a check is broken | all | as-of times with recent filings, a current roster, and no conflicts |
| regression | from the loop | A field error comes back | the error class recorded at export | wrong-fact and stale dismissals from the SYNTHETIC seller-event stream |

Selection is deterministic (seeded hash order), so `make cases` rebuilds the same 40 files.

## Error classes

Every gate finding carries a class such as `D6:roster`, `D6:figure`, `D3:event`, `D5:thin_coverage`.
The dismissal loop records the classes found in a dismissed brief; the repeat-error rate counts
briefs (or regression cases) that fail again in a class already exported.
