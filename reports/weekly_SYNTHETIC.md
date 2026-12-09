# Weekly quality line (SYNTHETIC)

Computed by `make feedback` from feedback/SYNTHETIC_events.parquet. Every seller event is SYNTHETIC, drawn from ASSUMPTION rates in feedback/params.yaml; the brief checks are real gate checks on reference-workflow briefs. v0 (event-date context) serves weeks 1 to 6, v1 (known-at context) from week 7.

| week | week_start | version | shown | check_pass_rate | uncorrected_use_rate | dismissal_rate | top_dismissal_reason | exported | repeat_error_rate |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 2025-09-22 | v0 | 24 | 0.583 | 0.5 | 0.417 | stale | 6 | 0.0 |
| 2 | 2025-09-29 | v0 | 24 | 0.458 | 0.458 | 0.417 | stale | 4 | 0.542 |
| 3 | 2025-10-06 | v0 | 24 | 0.625 | 0.625 | 0.25 | stale | 3 | 0.375 |
| 4 | 2025-10-13 | v0 | 24 | 0.583 | 0.458 | 0.292 | stale | 1 | 0.417 |
| 5 | 2025-10-20 | v0 | 24 | 0.792 | 0.5 | 0.167 | stale | 1 | 0.208 |
| 6 | 2025-10-27 | v0 | 24 | 0.625 | 0.458 | 0.25 | stale | 2 | 0.375 |
| 7 | 2025-11-03 | v1 | 24 | 1.0 | 0.583 | 0.25 | already_knew | 0 | 0.0 |
| 8 | 2025-11-10 | v1 | 24 | 1.0 | 0.75 | 0.083 | already_knew | 0 | 0.0 |
| 9 | 2025-11-17 | v1 | 24 | 1.0 | 0.625 | 0.125 | generic | 0 | 0.0 |
| 10 | 2025-11-24 | v1 | 24 | 1.0 | 0.667 | 0.125 | not_relevant | 0 | 0.0 |
| 11 | 2025-12-01 | v1 | 24 | 1.0 | 0.75 | 0.167 | not_relevant | 0 | 0.0 |
| 12 | 2025-12-08 | v1 | 24 | 1.0 | 0.708 | 0.125 | generic | 0 | 0.0 |
