//! From per-trace results to a release verdict: SHIP, SHIP WITH CAVEATS, or BLOCK.
//!
//! - BLOCK when a blocking criterion misses its threshold for the candidate, or when any case
//!   that passed every rerun under the baseline no longer does (newly failing).
//! - SHIP WITH CAVEATS when nothing blocks but an advisory criterion misses, an imported judge
//!   is pending or misses its bar, a human check is not yet PASS, or the traces come only from
//!   the reference workflow.
//! - SHIP otherwise. A card with no human check, no imported judge, and model traces that
//!   pass every criterion ships clean.
//!
//! Intervals are over cases, not traces: k reruns of one case are not independent draws.
//!
//! Case status under a version, over the blocking criteria: PASS when all k reruns pass,
//! FAIL when none do, FLAKY in between.

use std::collections::{BTreeMap, BTreeSet};

use serde::{Deserialize, Serialize};

use crate::checks::{Failure, TraceResult};
use crate::index::FactIndex;
use crate::model::{Card, Case, Criterion, JudgeFile, Trace};
use crate::passk::suite_pass_hat_k;
use crate::wilson::{wilson_counts, Interval};

pub const SHIP: &str = "SHIP";
pub const SHIP_WITH_CAVEATS: &str = "SHIP WITH CAVEATS";
pub const BLOCK: &str = "BLOCK";

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Metric {
    pub cases: usize,
    pub traces: usize,
    pub traces_pass: usize,
    pub cases_all_pass: usize,
    pub pass_hat_1: f64,
    pub pass_hat_k: f64,
    /// The criterion's own metric (pass^k or pass rate).
    pub value: f64,
    /// 95% Wilson interval with the case as the unit (n = `cases`).
    pub ci: Option<Interval>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CriterionRow {
    pub id: String,
    pub name: String,
    pub check: String,
    pub blocking: bool,
    pub metric: String,
    pub threshold: Option<f64>,
    pub applies_to: Vec<String>,
    pub baseline: Option<Metric>,
    pub candidate: Option<Metric>,
    /// PASS, MISS, or PENDING.
    pub status: String,
    pub note: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CaseDiff {
    pub case_id: String,
    pub trap: String,
    pub baseline_status: String,
    pub candidate_status: String,
    pub baseline_passes: usize,
    pub candidate_passes: usize,
    pub runs: usize,
    pub candidate_classes: Vec<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct TrapRow {
    pub trap: String,
    pub cases: usize,
    pub baseline_pass: usize,
    pub candidate_pass: usize,
    pub candidate_flaky: usize,
    pub candidate_fail: usize,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct JudgeBadge {
    pub id: String,
    pub name: String,
    pub upstream_status: String,
    pub imported: bool,
    pub kappa_ci_low: Option<f64>,
    pub badge: String,
    pub result: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Evidence {
    pub cited_fact_id: String,
    pub cited_person: Option<String>,
    pub current_fact_id: String,
    pub current_person: Option<String>,
    pub role: Option<String>,
    pub change_event_date: Option<String>,
    pub change_public_at: String,
    pub source_url: Option<String>,
    pub is_synthetic: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct TopRegression {
    pub case_id: String,
    pub trap: String,
    pub account: String,
    pub as_of: String,
    pub meeting_role: String,
    pub baseline_sentences: Vec<String>,
    pub candidate_sentences: Vec<String>,
    /// Indexes into `candidate_sentences` of the sentences the gate failed.
    pub candidate_flagged: Vec<usize>,
    pub failure: Failure,
    pub evidence: Option<Evidence>,
}

/// Eval set and regression queue, counted apart.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SplitRow {
    pub name: String,
    pub cases: usize,
    pub baseline_pass: usize,
    pub candidate_pass: usize,
    pub newly_failing: usize,
    pub newly_fixed: usize,
    /// Cases built from a FIXTURE stand-in for a producer file.
    pub fixture_cases: usize,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SignoffRow {
    pub stage: String,
    pub by: Vec<String>,
    pub status: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct RegressionSummary {
    pub queue: usize,
    pub baseline_repeats: usize,
    pub candidate_repeats: usize,
    /// Regression cases whose original error class the gate can name.
    pub classed: usize,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct VersionInfo {
    pub name: String,
    pub label: String,
    pub context_mode: String,
    pub style: String,
    pub model: Option<String>,
    pub sources: Vec<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PassKNote {
    pub p: f64,
    pub k: usize,
    pub value: f64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct GateReport {
    /// Honesty labels for every kind of content on the card.
    pub labels: BTreeMap<String, String>,
    pub workflow: String,
    pub title: String,
    pub card_status: String,
    pub eval_set: String,
    pub baseline: VersionInfo,
    pub candidate: VersionInfo,
    pub k: usize,
    pub cases: usize,
    pub regression_cases: usize,
    pub verdict: String,
    /// The verdict's reason in plain words, one sentence.
    pub summary: String,
    pub block_reasons: Vec<String>,
    pub caveats: Vec<String>,
    pub criteria: Vec<CriterionRow>,
    pub newly_failing: Vec<CaseDiff>,
    pub newly_fixed: Vec<CaseDiff>,
    pub still_failing: Vec<CaseDiff>,
    pub per_trap: Vec<TrapRow>,
    pub split: Vec<SplitRow>,
    pub judges_source: String,
    pub judges_label: Option<String>,
    pub judges: Vec<JudgeBadge>,
    pub human: Vec<CriterionRow>,
    pub top_regression: Option<TopRegression>,
    pub regressions: RegressionSummary,
    pub pass_k_note: PassKNote,
    pub known_limits: Vec<String>,
    pub signoff: Vec<SignoffRow>,
    pub rollback: String,
    pub inputs: BTreeMap<String, String>,
}

/// Results grouped by case for one version.
pub struct VersionResults<'a> {
    pub by_case: BTreeMap<&'a str, Vec<&'a TraceResult>>,
}

impl<'a> VersionResults<'a> {
    pub fn new(results: &'a [TraceResult]) -> Self {
        let mut by_case: BTreeMap<&str, Vec<&TraceResult>> = BTreeMap::new();
        for r in results {
            by_case.entry(r.case_id.as_str()).or_default().push(r);
        }
        for v in by_case.values_mut() {
            v.sort_by_key(|r| r.run);
        }
        Self { by_case }
    }

    fn status(&self, case_id: &str, blocking: &[String]) -> (String, usize, usize) {
        let runs = self.by_case.get(case_id).map(Vec::as_slice).unwrap_or(&[]);
        let ok = runs.iter().filter(|r| r.passes_blocking(blocking)).count();
        let s = if runs.is_empty() {
            "MISSING"
        } else if ok == runs.len() {
            "PASS"
        } else if ok == 0 {
            "FAIL"
        } else {
            "FLAKY"
        };
        (s.to_string(), ok, runs.len())
    }
}

fn metric(vr: &VersionResults<'_>, c: &Criterion, k: usize) -> Result<Option<Metric>, String> {
    let mut counts = Vec::new();
    let (mut traces, mut traces_pass) = (0usize, 0usize);
    for (case_id, runs) in &vr.by_case {
        let rs: Vec<bool> = runs
            .iter()
            .filter_map(|r| r.results.get(&c.id).copied())
            .collect();
        if rs.is_empty() {
            continue;
        }
        if rs.len() != k {
            return Err(format!(
                "case {case_id} has {} runs for {}, want k = {k}",
                rs.len(),
                c.id
            ));
        }
        let ok = rs.iter().filter(|&&b| b).count();
        counts.push((rs.len(), ok));
        traces += rs.len();
        traces_pass += ok;
    }
    if counts.is_empty() {
        return Ok(None);
    }
    let cases = counts.len();
    let cases_all_pass = counts.iter().filter(|(n, c)| n == c).count();
    let pass_hat_1 = suite_pass_hat_k(&counts, 1).unwrap_or(0.0);
    let pass_hat_k = suite_pass_hat_k(&counts, k).unwrap_or(0.0);
    // The case is the unit: the pass rate's interval treats each case's share of passing
    // reruns as one observation, so n is the number of cases, never the number of traces.
    let (value, ci) = match c.metric.as_deref() {
        Some("pass_rate") => {
            let rate = traces_pass as f64 / traces as f64;
            (rate, wilson_counts(rate * cases as f64, cases as f64))
        }
        _ => (
            pass_hat_k,
            wilson_counts(cases_all_pass as f64, cases as f64),
        ),
    };
    Ok(Some(Metric {
        cases,
        traces,
        traces_pass,
        cases_all_pass,
        pass_hat_1,
        pass_hat_k,
        value,
        ci,
    }))
}

pub struct GateInputs<'a> {
    pub card: &'a Card,
    pub cases: &'a [Case],
    pub index: &'a FactIndex,
    pub baseline_name: &'a str,
    pub candidate_name: &'a str,
    pub baseline_traces: &'a [Trace],
    pub candidate_traces: &'a [Trace],
    pub baseline: &'a [TraceResult],
    pub candidate: &'a [TraceResult],
    pub judges: &'a JudgeFile,
    pub inputs: BTreeMap<String, String>,
}

fn version_info(card: &Card, name: &str, traces: &[Trace]) -> VersionInfo {
    let spec = card.versions.get(name);
    let sources: BTreeSet<String> = traces.iter().map(|t| t.source.clone()).collect();
    let models: BTreeSet<String> = traces.iter().filter_map(|t| t.model.clone()).collect();
    VersionInfo {
        name: name.to_string(),
        label: spec.map(|s| s.label.clone()).unwrap_or_default(),
        context_mode: spec.map(|s| s.context_mode.clone()).unwrap_or_default(),
        style: spec.map(|s| s.style.clone()).unwrap_or_default(),
        model: if models.is_empty() {
            spec.and_then(|s| s.model.clone())
        } else {
            Some(models.into_iter().collect::<Vec<_>>().join(", "))
        },
        sources: sources.into_iter().collect(),
    }
}

pub fn judge_badges(card: &Card, judges: &JudgeFile) -> Vec<JudgeBadge> {
    judges
        .criteria
        .iter()
        .map(|j| {
            let imported = j.status == "ACCEPTED"
                && j.kappa_ci_low
                    .is_some_and(|lo| lo >= card.judges.min_kappa_ci_low);
            let badge = if imported {
                "ACCEPTED, advisory".to_string()
            } else {
                format!("not imported: {}", j.status)
            };
            JudgeBadge {
                id: j.id.clone(),
                name: j.name.clone(),
                upstream_status: j.status.clone(),
                imported,
                kappa_ci_low: j.kappa_ci_low,
                badge,
                result: if imported {
                    "pending run".into()
                } else {
                    "pending human labels".into()
                },
            }
        })
        .collect()
}

fn top_regression(
    inp: &GateInputs<'_>,
    newly: &[CaseDiff],
    cand: &VersionResults<'_>,
) -> Option<TopRegression> {
    let cases: BTreeMap<&str, &Case> = inp.cases.iter().map(|c| (c.case_id.as_str(), c)).collect();
    let first_roster = |d: &&CaseDiff| {
        cand.by_case
            .get(d.case_id.as_str())
            .and_then(|runs| runs.first())
            .is_some_and(|r| r.failures.iter().any(|f| f.class == "D6:roster"))
    };
    let role = |d: &&CaseDiff| {
        cases
            .get(d.case_id.as_str())
            .map(|c| c.input.meeting_role.as_str())
    };
    let pick = newly
        .iter()
        .filter(|d| first_roster(d) && role(d) == Some("CFO"))
        .chain(newly.iter().filter(first_roster))
        .chain(newly.iter())
        .next()?;
    let case = cases.get(pick.case_id.as_str())?;
    let cand_run = cand.by_case.get(pick.case_id.as_str())?.first()?;
    let failure = cand_run
        .failures
        .iter()
        .find(|f| f.class == "D6:roster")
        .or_else(|| cand_run.failures.first())?
        .clone();
    let trace_of = |traces: &[Trace]| {
        traces
            .iter()
            .find(|t| t.case_id == pick.case_id && t.run == 0)
            .and_then(|t| t.brief.clone())
    };
    let cand_brief = trace_of(inp.candidate_traces)?;
    let base_brief = trace_of(inp.baseline_traces);
    let cited = failure.fact_id.clone();
    // The excerpt: the first four sentences of each brief, plus any failing sentence of the
    // candidate that falls later.
    const EXCERPT: usize = 4;
    let failing: BTreeSet<&str> = cand_run
        .failures
        .iter()
        .filter(|f| f.check.starts_with('D'))
        .filter_map(|f| f.sentence.as_deref())
        .collect();
    let mut picked: Vec<&crate::model::Sentence> =
        cand_brief.sentences.iter().take(EXCERPT).collect();
    for s in cand_brief.sentences.iter().skip(EXCERPT) {
        if failing.contains(s.id.as_str()) {
            picked.push(s);
        }
    }
    let candidate_sentences = picked.iter().map(|s| s.text.clone()).collect();
    let candidate_flagged = picked
        .iter()
        .enumerate()
        .filter(|(_, s)| failing.contains(s.id.as_str()))
        .map(|(i, _)| i)
        .collect();
    let baseline_sentences = base_brief
        .map(|b| {
            b.sentences
                .iter()
                .take(EXCERPT)
                .map(|s| s.text.clone())
                .collect()
        })
        .unwrap_or_default();
    let as_of = crate::time::parse_z(&case.input.as_of).ok()?;
    let evidence = cited.as_deref().and_then(|id| {
        let f = inp.index.get(id)?;
        let g = inp.index.superseded_by(id, as_of)?;
        Some(Evidence {
            cited_fact_id: f.fact_id.clone(),
            cited_person: f.person.clone(),
            current_fact_id: g.fact_id.clone(),
            current_person: g.person.clone(),
            role: g.role.clone(),
            change_event_date: g.event_time.clone(),
            change_public_at: g.known_at.clone(),
            source_url: g.source_url.clone(),
            is_synthetic: f.is_synthetic || g.is_synthetic,
        })
    });
    Some(TopRegression {
        case_id: pick.case_id.clone(),
        trap: pick.trap.clone(),
        account: case.input.account.clone(),
        as_of: case.input.as_of.clone(),
        meeting_role: case.input.meeting_role.clone(),
        baseline_sentences,
        candidate_sentences,
        candidate_flagged,
        failure,
        evidence,
    })
}

pub fn decide(inp: &GateInputs<'_>) -> Result<GateReport, String> {
    let card = inp.card;
    let k = card.reliability.k;
    let blocking: Vec<String> = card
        .acceptance_criteria
        .iter()
        .filter(|c| c.blocking && c.check == "deterministic")
        .map(|c| c.id.clone())
        .collect();
    let base = VersionResults::new(inp.baseline);
    let cand = VersionResults::new(inp.candidate);
    let mut block_reasons = Vec::new();
    let mut caveats = Vec::new();

    let mut criteria = Vec::new();
    let mut human = Vec::new();
    for c in &card.acceptance_criteria {
        match c.check.as_str() {
            "deterministic" => {
                let b = metric(&base, c, k)?;
                let m = metric(&cand, c, k)?;
                let thr = c.threshold.unwrap_or(1.0);
                let (status, note) = match &m {
                    None => ("N/A".to_string(), "no applicable cases".to_string()),
                    Some(m) if m.value + 1e-12 >= thr => ("PASS".into(), String::new()),
                    Some(m) => {
                        let what = if c.blocking { "blocking" } else { "advisory" };
                        let line = format!(
                            "{} {} = {:.3} is below {:.2} ({what})",
                            c.id,
                            metric_label(c, k),
                            m.value,
                            thr
                        );
                        if c.blocking {
                            block_reasons.push(line.clone());
                        } else {
                            caveats.push(line.clone());
                        }
                        ("MISS".into(), line)
                    }
                };
                criteria.push(CriterionRow {
                    id: c.id.clone(),
                    name: c.name.clone(),
                    check: c.check.clone(),
                    blocking: c.blocking,
                    metric: metric_label(c, k),
                    threshold: c.threshold,
                    applies_to: c.applies_to.clone(),
                    baseline: b,
                    candidate: m,
                    status,
                    note,
                });
            }
            "human" => {
                let status = c
                    .status
                    .clone()
                    .unwrap_or_else(|| "PENDING HUMAN LABELS".into());
                let row_status = match status.as_str() {
                    "PASS" => "PASS",
                    "MISS" => "MISS",
                    _ => "PENDING",
                };
                match row_status {
                    "PASS" => {}
                    "MISS" if c.blocking => {
                        block_reasons.push(format!("{} ({}) missed", c.id, c.name));
                    }
                    _ => caveats.push(format!(
                        "{} ({}) is {}",
                        c.id,
                        c.name,
                        status.to_lowercase()
                    )),
                }
                human.push(CriterionRow {
                    id: c.id.clone(),
                    name: c.name.clone(),
                    check: c.check.clone(),
                    blocking: c.blocking,
                    metric: "human read-through".into(),
                    threshold: None,
                    applies_to: c.applies_to.clone(),
                    baseline: None,
                    candidate: None,
                    status: row_status.into(),
                    note: format!(
                        "{status}; template {}",
                        c.template.clone().unwrap_or_default()
                    ),
                });
            }
            other => return Err(format!("criterion {} has unknown check type {other}", c.id)),
        }
    }

    // A judge that is not imported is not part of this gate; only an imported judge whose
    // result is pending (or below its bar) is a caveat.
    let judges = judge_badges(card, inp.judges);
    let pending: Vec<&str> = judges
        .iter()
        .filter(|j| j.imported && j.result != "PASS")
        .map(|j| j.id.as_str())
        .collect();
    if !pending.is_empty() {
        caveats.push(format!(
            "imported judge criteria {} are advisory and {}",
            pending.join(", "),
            "pending a run"
        ));
    }

    let mut newly_failing = Vec::new();
    let mut newly_fixed = Vec::new();
    let mut still_failing = Vec::new();
    let mut traps: BTreeMap<String, TrapRow> = BTreeMap::new();
    for case in inp.cases {
        let (bs, bp, _) = base.status(&case.case_id, &blocking);
        let (cs, cp, runs) = cand.status(&case.case_id, &blocking);
        if bs == "MISSING" || cs == "MISSING" {
            return Err(format!(
                "case {} has no traces for one of the versions",
                case.case_id
            ));
        }
        let classes: BTreeSet<String> = cand
            .by_case
            .get(case.case_id.as_str())
            .map(|rs| rs.iter().flat_map(|r| r.classes()).collect())
            .unwrap_or_default();
        let diff = CaseDiff {
            case_id: case.case_id.clone(),
            trap: case.trap.clone(),
            baseline_status: bs.clone(),
            candidate_status: cs.clone(),
            baseline_passes: bp,
            candidate_passes: cp,
            runs,
            candidate_classes: classes.into_iter().filter(|c| c.starts_with('D')).collect(),
        };
        let row = traps.entry(case.trap.clone()).or_insert_with(|| TrapRow {
            trap: case.trap.clone(),
            cases: 0,
            baseline_pass: 0,
            candidate_pass: 0,
            candidate_flaky: 0,
            candidate_fail: 0,
        });
        row.cases += 1;
        row.baseline_pass += usize::from(bs == "PASS");
        row.candidate_pass += usize::from(cs == "PASS");
        row.candidate_flaky += usize::from(cs == "FLAKY");
        row.candidate_fail += usize::from(cs == "FAIL");
        match (bs == "PASS", cs == "PASS") {
            (true, false) => newly_failing.push(diff),
            (false, true) => newly_fixed.push(diff),
            (false, false) => still_failing.push(diff),
            (true, true) => {}
        }
    }
    if !newly_failing.is_empty() {
        block_reasons.push(format!(
            "{} case(s) newly failing: passed every rerun under {} and not under {}",
            newly_failing.len(),
            inp.baseline_name,
            inp.candidate_name
        ));
    }

    // The dismissal loop's regression cases.
    let mut reg = RegressionSummary {
        queue: 0,
        baseline_repeats: 0,
        candidate_repeats: 0,
        classed: 0,
    };
    for case in inp.cases {
        let Some(origin) = &case.origin else { continue };
        reg.queue += 1;
        if origin.error_classes.is_empty() {
            continue;
        }
        reg.classed += 1;
        let repeats = |vr: &VersionResults<'_>| {
            vr.by_case.get(case.case_id.as_str()).is_some_and(|rs| {
                rs.iter().any(|r| {
                    r.failures
                        .iter()
                        .any(|f| origin.error_classes.contains(&f.class))
                })
            })
        };
        reg.baseline_repeats += usize::from(repeats(&base));
        reg.candidate_repeats += usize::from(repeats(&cand));
    }

    let baseline = version_info(card, inp.baseline_name, inp.baseline_traces);
    let candidate = version_info(card, inp.candidate_name, inp.candidate_traces);
    let sources: Vec<&String> = baseline
        .sources
        .iter()
        .chain(candidate.sources.iter())
        .collect();
    let reference_only = !sources.is_empty() && sources.iter().all(|s| *s == "reference");
    if reference_only {
        caveats.push(
            "traces come from the deterministic reference workflow; the LLM run is pending (make llm)"
                .into(),
        );
    }

    let top = top_regression(inp, &newly_failing, &cand);
    let verdict = if !block_reasons.is_empty() {
        BLOCK
    } else if !caveats.is_empty() {
        SHIP_WITH_CAVEATS
    } else {
        SHIP
    };

    let split = split_rows(inp, &newly_failing, &newly_fixed, &base, &cand, &blocking);
    let summary = summary_line(
        verdict,
        inp,
        &split,
        &newly_failing,
        &newly_fixed,
        &block_reasons,
        &caveats,
    );
    let labels = labels(card, inp, reference_only, &split);
    let signoff = card
        .signoff
        .iter()
        .map(|g| SignoffRow {
            stage: g.stage.clone(),
            by: g
                .by
                .iter()
                .map(|r| {
                    card.owner
                        .iter()
                        .find(|o| &o.role == r)
                        .map(|o| o.who.trim_end_matches(" (role)").to_string())
                        .unwrap_or_else(|| r.clone())
                })
                .collect(),
            status: g.status.clone().unwrap_or_else(|| "not signed".into()),
        })
        .collect();
    Ok(GateReport {
        labels,
        workflow: card.workflow.clone(),
        title: card.title.clone(),
        card_status: card.status.clone(),
        eval_set: card.eval_set.version.clone(),
        baseline,
        candidate,
        k,
        cases: inp.cases.len(),
        regression_cases: reg.queue,
        verdict: verdict.to_string(),
        summary,
        block_reasons,
        caveats,
        criteria,
        newly_failing,
        newly_fixed,
        still_failing,
        per_trap: traps.into_values().collect(),
        split,
        judges_source: card.judges.source.clone(),
        judges_label: inp.judges.label.clone(),
        judges,
        human,
        top_regression: top,
        regressions: reg,
        pass_k_note: PassKNote {
            p: 0.8,
            k,
            value: 0.8f64.powi(i32::try_from(k).unwrap_or(5)),
        },
        known_limits: card.known_limits.clone(),
        signoff,
        rollback: card
            .rollback
            .split_whitespace()
            .collect::<Vec<_>>()
            .join(" "),
        inputs: inp.inputs.clone(),
    })
}

fn split_rows(
    inp: &GateInputs<'_>,
    newly_failing: &[CaseDiff],
    newly_fixed: &[CaseDiff],
    base: &VersionResults<'_>,
    cand: &VersionResults<'_>,
    blocking: &[String],
) -> Vec<SplitRow> {
    let mut rows = Vec::new();
    for (name, regression) in [("eval set", false), ("regression queue", true)] {
        let cases: Vec<&Case> = inp
            .cases
            .iter()
            .filter(|c| c.origin.is_some() == regression)
            .collect();
        if cases.is_empty() {
            continue;
        }
        let ids: BTreeSet<&str> = cases.iter().map(|c| c.case_id.as_str()).collect();
        let passes = |vr: &VersionResults<'_>| {
            cases
                .iter()
                .filter(|c| vr.status(&c.case_id, blocking).0 == "PASS")
                .count()
        };
        rows.push(SplitRow {
            name: name.into(),
            cases: cases.len(),
            baseline_pass: passes(base),
            candidate_pass: passes(cand),
            newly_failing: newly_failing
                .iter()
                .filter(|d| ids.contains(d.case_id.as_str()))
                .count(),
            newly_fixed: newly_fixed
                .iter()
                .filter(|d| ids.contains(d.case_id.as_str()))
                .count(),
            fixture_cases: cases
                .iter()
                .filter(|c| c.source.starts_with("FIXTURE"))
                .count(),
        });
    }
    rows
}

/// What a newly failing class means, in plain words.
pub fn class_words(class: &str) -> &'static str {
    match class {
        "D1:uncited" => "states something with no source",
        "D2:missing" | "D2:other_entity" | "D2:uncited_ref" | "D2:case" => {
            "cites a fact that does not support it"
        }
        "D4:figure" | "D4:derived" => "states a number the source does not give",
        "D4:roster" | "D4:text" => "states a name or number it did not declare",
        "D6:roster" => "names an executive who had already left",
        "D6:figure" => "quotes a figure a later filing re-reported",
        c if c.starts_with("D3") => "uses a fact or date that was not yet public",
        c if c.starts_with("D5") => "drops a required caveat",
        _ => "fails a blocking check",
    }
}

fn summary_line(
    verdict: &str,
    inp: &GateInputs<'_>,
    split: &[SplitRow],
    newly_failing: &[CaseDiff],
    newly_fixed: &[CaseDiff],
    block_reasons: &[String],
    caveats: &[String],
) -> String {
    let (b, c) = (inp.baseline_name, inp.candidate_name);
    if newly_failing.is_empty() {
        let fixed = if newly_fixed.is_empty() {
            String::new()
        } else {
            format!(" and newly passes {}", newly_fixed.len())
        };
        return match verdict {
            BLOCK => format!(
                "{c} breaks no case that {b} passed{fixed}, but a blocking bar is missed: {}.",
                block_reasons.join("; ")
            ),
            SHIP_WITH_CAVEATS => format!(
                "{c} breaks no case that {b} passed{fixed}; {} caveat(s) need a written acceptance.",
                caveats.len()
            ),
            _ => format!("{c} breaks no case that {b} passed{fixed}, and every bar is met."),
        };
    }
    let mut by_class: BTreeMap<&str, usize> = BTreeMap::new();
    for d in newly_failing {
        let mut words: BTreeSet<&str> =
            d.candidate_classes.iter().map(|x| class_words(x)).collect();
        if words.is_empty() {
            words.insert("fails a blocking check in some reruns");
        }
        for w in words {
            *by_class.entry(w).or_default() += 1;
        }
    }
    let parts: Vec<String> = split
        .iter()
        .filter(|r| r.newly_failing > 0)
        .map(|r| format!("{} of {} {} cases", r.newly_failing, r.cases, r.name))
        .collect();
    let why: Vec<String> = by_class
        .iter()
        .map(|(w, n)| {
            if *n == newly_failing.len() {
                format!("every one {w}")
            } else {
                format!("{n} {w}")
            }
        })
        .collect();
    format!(
        "{c} newly fails {} that {b} passed in every rerun; {}.",
        parts.join(" and "),
        why.join("; ")
    )
}

fn labels(
    card: &Card,
    inp: &GateInputs<'_>,
    reference_only: bool,
    split: &[SplitRow],
) -> BTreeMap<String, String> {
    let mut l = BTreeMap::new();
    l.insert(
        "briefs".into(),
        if reference_only {
            "template output from the deterministic reference workflow; no model ran (pending run: make llm)".into()
        } else {
            "model output, from the traces named in inputs".into()
        },
    );
    l.insert(
        "gate_numbers".into(),
        if reference_only {
            "SYNTHETIC: computed on template briefs, with reruns from a seeded SYNTHETIC sampler and regression cases from the SYNTHETIC seller-event stream".into()
        } else {
            "MEASURED on model traces".into()
        },
    );
    l.insert(
        "facts".into(),
        "real SEC EDGAR filing dates, links, and XBRL figures".into(),
    );
    l.insert(
        "executives".into(),
        "SYNTHETIC names, roles, and successions; a real Item 5.02 filing supplies only the dates"
            .into(),
    );
    let mut imported: BTreeMap<&str, usize> = BTreeMap::new();
    for c in inp.cases.iter() {
        if let Some(producer) = c.source.strip_prefix("IMPORT:") {
            *imported.entry(producer).or_default() += 1;
        }
    }
    if !imported.is_empty() {
        let n: usize = imported.values().sum();
        let from: Vec<String> = imported.iter().map(|(p, k)| format!("{p} {k}")).collect();
        l.insert(
            "imported_cases".into(),
            format!(
                "{n} case(s) built from producer files imported with the producer commit SHA and file sha256 ({}); their expected labels are known by construction, not hand-annotated",
                from.join(", ")
            ),
        );
    }
    let fixture: usize = split.iter().map(|r| r.fixture_cases).sum();
    if fixture > 0 {
        l.insert(
            "fixture_cases".into(),
            format!("{fixture} case(s) built from FIXTURE stand-ins for producer files (deal risk, thin coverage); their expected labels hold by construction"),
        );
    }
    if let Some(v) = card.versions.get(inp.candidate_name) {
        if v.label.to_lowercase().contains("planted") {
            l.insert(
                "candidate".into(),
                format!(
                    "{} is a PLANTED regression ({})",
                    inp.candidate_name,
                    v.label
                        .split_once(':')
                        .map_or(v.label.as_str(), |(_, rest)| rest.trim())
                ),
            );
        }
    }
    l.insert(
        "standard".into(),
        format!("card, standard, and trap taxonomy: {}", card.status),
    );
    l.insert("claim".into(), "NOT A CLAIM about any company".into());
    l
}

pub fn metric_label(c: &Criterion, k: usize) -> String {
    match c.metric.as_deref() {
        Some("pass_rate") => "pass rate".into(),
        _ => format!("pass^{k}"),
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::model::JudgeFile;
    use serde_json::json;

    const CARD: &str = r#"
card_version: "0.1"
status: DRAFT v0.1
workflow: t
title: T
job: j
user: AE
trigger: t
inputs: [a]
output_contract: {schema: s, sections: [headline], rules: [r]}
acceptance_criteria:
  - {id: D1, name: n, check: deterministic, blocking: true, metric: pass_hat_k, threshold: 1.0}
  - {id: A1, name: n, check: deterministic, blocking: false, metric: pass_rate, threshold: 0.9}
judges: {source: j, rule: r, min_kappa_ci_low: 0.6}
reliability: {k: 2, note: n}
eval_set: {version: e, cases: c, regressions: r, taxonomy: t}
versions:
  v1: {label: baseline, context_mode: known_at, style: plain}
  v2: {label: candidate, context_mode: known_at, style: plain}
known_limits: [l]
owner: [{role: author, who: a}]
signoff: [{stage: spec, by: [author]}]
rollback: r
monitoring: [m]
generalization: g
"#;

    fn result(case: &str, version: &str, run: u32, d1: bool) -> TraceResult {
        serde_json::from_value(json!({
            "case_id": case, "trap": "control", "version": version, "run": run, "source": "llm",
            "sentences": 1, "words": 5, "results": {"D1": d1, "A1": true},
            "failures": if d1 { json!([]) } else { json!([{"check": "D1", "class": "D1:uncited", "detail": "x"}]) },
            "flags_surfaced": [], "flags_expected": []
        }))
        .unwrap()
    }

    fn case(id: &str) -> Case {
        serde_json::from_value(json!({"case_id": id, "trap": "control",
            "input": {"account": "a", "entity_id": "cik:1", "as_of": "2024-01-01T00:00:00Z",
                      "meeting_role": "CFO", "user_persona": "AE"},
            "expected": {}}))
        .unwrap()
    }

    fn run(base: &[TraceResult], cand: &[TraceResult]) -> GateReport {
        let card: Card = serde_yaml_ng::from_str(CARD).unwrap();
        let cases = vec![case("a"), case("b")];
        let index = FactIndex::new(vec![]).unwrap();
        let judges = JudgeFile {
            label: None,
            criteria: vec![],
        };
        decide(&GateInputs {
            card: &card,
            cases: &cases,
            index: &index,
            baseline_name: "v1",
            candidate_name: "v2",
            baseline_traces: &[],
            candidate_traces: &[],
            baseline: base,
            candidate: cand,
            judges: &judges,
            inputs: BTreeMap::new(),
        })
        .unwrap()
    }

    #[test]
    fn a_flaky_case_blocks_and_is_newly_failing() {
        let base = vec![
            result("a", "v1", 0, true),
            result("a", "v1", 1, true),
            result("b", "v1", 0, true),
            result("b", "v1", 1, true),
        ];
        let cand = vec![
            result("a", "v2", 0, true),
            result("a", "v2", 1, false),
            result("b", "v2", 0, true),
            result("b", "v2", 1, true),
        ];
        let r = run(&base, &cand);
        assert_eq!(r.verdict, BLOCK);
        assert_eq!(r.newly_failing.len(), 1);
        assert_eq!(r.newly_failing[0].candidate_status, "FLAKY");
        let d1 = r.criteria.iter().find(|c| c.id == "D1").unwrap();
        assert!((d1.candidate.as_ref().unwrap().value - 0.5).abs() < 1e-12);
    }

    fn all_pass() -> Vec<TraceResult> {
        ["a", "b"]
            .iter()
            .flat_map(|c| (0..2).map(move |i| result(c, "v1", i, true)))
            .collect()
    }

    fn judge(status: &str, lo: Option<f64>) -> JudgeFile {
        serde_json::from_value(json!({"criteria": [
            {"id": "j1", "name": "judge one", "status": status, "kappa_ci_low": lo}]}))
        .unwrap()
    }

    fn run_with(card: &str, judges: &JudgeFile, traces: &[Trace]) -> GateReport {
        let card: Card = serde_yaml_ng::from_str(card).unwrap();
        let cases = vec![case("a"), case("b")];
        let index = FactIndex::new(vec![]).unwrap();
        let all = all_pass();
        decide(&GateInputs {
            card: &card,
            cases: &cases,
            index: &index,
            baseline_name: "v1",
            candidate_name: "v2",
            baseline_traces: traces,
            candidate_traces: traces,
            baseline: &all,
            candidate: &all,
            judges,
            inputs: BTreeMap::new(),
        })
        .unwrap()
    }

    fn trace(source: &str) -> Trace {
        serde_json::from_value(json!({"case_id": "a", "version": "v1", "run": 0, "source": source}))
            .unwrap()
    }

    #[test]
    fn a_clean_candidate_with_nothing_pending_ships() {
        let r = run(&all_pass(), &all_pass());
        assert_eq!(r.verdict, SHIP, "{:?}", r.caveats);
        assert!(r.block_reasons.is_empty() && r.caveats.is_empty());
        assert!(r.summary.contains("every bar is met"), "{}", r.summary);
    }

    #[test]
    fn a_judge_that_is_not_imported_is_no_caveat_but_an_imported_pending_one_is() {
        let none = JudgeFile {
            label: None,
            criteria: vec![],
        };
        let llm = [trace("llm")];
        assert_eq!(run_with(CARD, &none, &llm).verdict, SHIP);
        let pending_upstream = judge("PENDING_LABELS", None);
        assert_eq!(run_with(CARD, &pending_upstream, &llm).verdict, SHIP);
        let imported = judge("ACCEPTED", Some(0.7));
        let r = run_with(CARD, &imported, &llm);
        assert_eq!(r.verdict, SHIP_WITH_CAVEATS);
        assert!(
            r.caveats.iter().any(|c| c.contains("j1")),
            "{:?}",
            r.caveats
        );
    }

    #[test]
    fn a_human_check_is_a_caveat_only_until_it_passes() {
        let none = JudgeFile {
            label: None,
            criteria: vec![],
        };
        let llm = [trace("llm")];
        let pending = CARD.replace(
            "judges: {source",
            "  - {id: H1, name: h, check: human, blocking: false, status: PENDING HUMAN LABELS}\njudges: {source",
        );
        let r = run_with(&pending, &none, &llm);
        assert_eq!(r.verdict, SHIP_WITH_CAVEATS);
        assert!(
            r.caveats.iter().any(|c| c.starts_with("H1")),
            "{:?}",
            r.caveats
        );
        let passed = pending.replace("PENDING HUMAN LABELS", "PASS");
        assert_eq!(run_with(&passed, &none, &llm).verdict, SHIP);
    }

    #[test]
    fn template_traces_are_a_caveat() {
        let none = JudgeFile {
            label: None,
            criteria: vec![],
        };
        let r = run_with(CARD, &none, &[trace("reference")]);
        assert_eq!(r.verdict, SHIP_WITH_CAVEATS);
        assert!(r.labels["gate_numbers"].starts_with("SYNTHETIC"));
    }

    #[test]
    fn imported_cases_are_labeled_and_an_advisory_miss_under_both_versions_only_caveats() {
        let card: Card = serde_yaml_ng::from_str(CARD).unwrap();
        let mut a = case("a");
        a.source = "IMPORT:backcast".into();
        let mut b = case("b");
        b.source = "IMPORT:territory-health".into();
        let cases = vec![a, b];
        let index = FactIndex::new(vec![]).unwrap();
        let judges = JudgeFile {
            label: None,
            criteria: vec![],
        };
        // Every blocking check passes; the advisory A1 fails on case "a" under both versions.
        let res = |v: &str| -> Vec<TraceResult> {
            ["a", "b"]
                .iter()
                .flat_map(|c| {
                    (0..2).map(move |i| {
                        serde_json::from_value(json!({
                            "case_id": c, "trap": "control", "version": v, "run": i,
                            "source": "llm", "sentences": 1, "words": 5,
                            "results": {"D1": true, "A1": *c != "a"},
                            "failures": [], "flags_surfaced": [], "flags_expected": []
                        }))
                        .unwrap()
                    })
                })
                .collect()
        };
        let (base, cand) = (res("v1"), res("v2"));
        let llm = [trace("llm")];
        let r = decide(&GateInputs {
            card: &card,
            cases: &cases,
            index: &index,
            baseline_name: "v1",
            candidate_name: "v2",
            baseline_traces: &llm,
            candidate_traces: &llm,
            baseline: &base,
            candidate: &cand,
            judges: &judges,
            inputs: BTreeMap::new(),
        })
        .unwrap();
        assert_eq!(r.verdict, SHIP_WITH_CAVEATS, "{:?}", r.block_reasons);
        assert!(r.newly_failing.is_empty());
        assert!(
            r.caveats.iter().any(|c| c.starts_with("A1")),
            "{:?}",
            r.caveats
        );
        let label = &r.labels["imported_cases"];
        assert!(label.starts_with("2 case(s)"), "{label}");
        assert!(label.contains("backcast 1, territory-health 1"), "{label}");
        assert!(!r.labels.contains_key("fixture_cases"));
    }

    #[test]
    fn pass_rate_interval_counts_cases_not_traces() {
        let card: Card = serde_yaml_ng::from_str(CARD).unwrap();
        let all = all_pass();
        let vr = VersionResults::new(&all);
        let m = metric(&vr, &card.acceptance_criteria[1], 2)
            .unwrap()
            .unwrap();
        assert_eq!((m.cases, m.traces), (2, 4));
        let by_cases = wilson_counts(2.0, 2.0).unwrap();
        let ci = m.ci.unwrap();
        assert!(
            (ci.low - by_cases.low).abs() < 1e-12,
            "{ci:?} vs {by_cases:?}"
        );
    }

    #[test]
    fn wrong_run_count_is_an_error() {
        let card: Card = serde_yaml_ng::from_str(CARD).unwrap();
        let base = vec![result("a", "v1", 0, true)];
        let vr = VersionResults::new(&base);
        assert!(metric(&vr, &card.acceptance_criteria[0], 2).is_err());
    }
}
