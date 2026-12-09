# Build, test, and handoff standard for GTM agent workflows (DRAFT v0.1)

DRAFT v0.1. Written to be argued with: expect its authors to rewrite half of it in week two.
NOT A CLAIM about how any team works today.

**Purpose.** Every workflow that reaches a seller ships against the same bar, and the bar is
written down where authors, reviewers, and the deployment team can all read it. One workflow,
one Workflow Card, one gate.

**Roles.** The *workflow author* writes the workflow and its card. The *evaluation reviewer*
owns how quality is measured. The *deployment lead* runs the workflow at customers and owns what
happens when it is wrong there. One person may hold two roles; nobody signs their own gate.

## The five stages

| stage | done means | evidence | signs |
|---|---|---|---|
| 1. Spec | The card names the job in one sentence, the user, the trigger, the inputs, and the output contract. Every acceptance criterion has a check type, a threshold, and a blocking or advisory flag. Known limits are written for deployers. | `card.yaml` merged; `CARD.md` renders on one page | workflow author, evaluation reviewer |
| 2. Eval | The eval set covers every trap class in the taxonomy that applies, plus controls. Expected behavior is known by construction or labeled by people, and the card says which. Every regression case from the field is included. | `evals/cases/`, `evals/regressions/`, the taxonomy version | evaluation reviewer |
| 3. Gate | The gate ran on the candidate and the baseline with k reruns. Verdict SHIP, or SHIP WITH CAVEATS with every caveat accepted in writing. Never BLOCK. | the release card (HTML and pull-request comment) | workflow author, evaluation reviewer |
| 4. Handoff | The deployment lead has read the card's known limits, the rollback rule, and the five-brief read-through, and knows who owns a fix when it is wrong. | H1 read-through recorded; owner and rollback on the card | deployment lead |
| 5. Monitor | The weekly line runs on live use: check pass rate, uncorrected-use rate, dismissal rate, top dismissal reason, repeat-error rate. Wrong-fact and stale dismissals become regression cases. | weekly line; regression queue | deployment lead, workflow author |

## What blocks a release

1. **Only seller-facing correctness blocks.** A criterion blocks when its failure would put a
   wrong, stale, unsourced, or uncaveated fact in front of an executive. Everything else is
   advisory (see docs/adr/001-blocking-vs-advisory.md).
2. **Blocking criteria are deterministic.** A blocking check must give the same answer every
   time on the same brief. In v0.1 a model-graded or human-graded criterion never blocks: the
   gate imports a judge only when its agreement with people was measured and accepted (Cohen's
   kappa, lower 95% bound at or above the card's floor; `shipcard-gate kappa` prints the
   bound), and even then it is advisory. Letting a judge block would be a change to the gate
   and to this standard, reviewed like code.
3. **Reliability is pass^k, not an average.** A blocking criterion must pass on every one of k
   reruns of every case (pass^k = 1.0, k = 5). A check that passes 80% of runs passes all five
   about a third of the time (0.8^5 = 0.33), so an average hides the case a seller will hit.
4. **No newly failing case.** A case that passed every rerun under the baseline and does not
   under the candidate blocks, even if the totals improve. The card lists newly failing and
   newly fixed cases by name.
5. **Field errors come back as cases.** Every "wrong fact" or "stale" dismissal is exported with
   its evidence to `evals/regressions/` and runs in the next gate. If a fixed error class comes
   back, the repeat-error rate shows it.

## What the card must say

The job in one sentence. The user (AE, SE, or CRO) and the trigger. The inputs. The output
contract (a schema). The acceptance criteria table. Judges, if any, and the agreement floor. k.
The eval set version. Known limits for deployers, in plain words. The owner roles and who signs
each stage. The rollback rule. The monitoring signals. A generalization note: which other
customers' asks the same workflow, or the same gate, would serve.

## Changing the bar

A change to a threshold, to k, to the blocking flag, or to the eval set is a change to
`card.yaml`, reviewed like code. Lowering a bar needs the evaluation reviewer and the deployment
lead. The gate reads the card, so the bar that was signed is the bar that ran.

## Rollback

The card names the trigger and the person. Default: if the weekly blocking-check pass rate
drops below 1.0, or the wrong-fact plus stale dismissal rate doubles week over week, the
deployment lead pins the previous version, files the dismissed briefs as regression cases, and
the fix ships only through the gate.

## Honesty labels

Every rendered page says what is MEASURED, SYNTHETIC, ASSUMPTION, ILLUSTRATIVE, DRAFT, or NOT
A CLAIM. A number on a card comes from a run that records its git SHA, seed, timestamp, and
command. Before a run exists, the card says "pending run" or "pending human labels", never an
estimate.
