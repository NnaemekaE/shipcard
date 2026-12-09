# H1: deployment-lead read-through (PENDING HUMAN LABELS)

Status: PENDING HUMAN LABELS. No label in this directory has been filled in, and none may be
filled in by code or by a model.

`PENDING_HUMAN_LABELS.csv` lists five v1 briefs (run 0), one each from the control,
departed-executive, thin-coverage, conflicting-figures, and deal-risk traps (the first case of
each trap in `evals/cases/`). To fill it:

1. `make traces`, then read each brief in `runs/reference/v1.jsonl` (match `case_id` and
   `run`).
2. Two reviewers each answer one question per brief: would you hand this to a seller before a
   meeting with this executive? Write `yes` or `no` in your `reviewer_N_usable` column and,
   optionally, a note (no commas) in `reviewer_N_notes`.
3. Agreement: `gate/target/release/shipcard-gate kappa --csv evals/human_review/PENDING_HUMAN_LABELS.csv --a reviewer_1_usable --b reviewer_2_usable`.
   With empty columns it prints "pending human labels".
4. When both reviewers are done, rename the file, set H1's `status` in `card.yaml`, and record
   the sign-off in the pull request. Five briefs is a read-through, not a measurement; the card
   treats H1 as advisory.
