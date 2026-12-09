//! Deterministic checks on one trace. Blocking: D1 to D6. Advisory: A1, A2.
//!
//! | id | check |
//! |---|---|
//! | D1 | every claim and risk sentence cites at least one fact; so does any sentence of any kind whose text states a dollar amount, a percentage, a date other than the as-of date, or a roster name, or that declares numbers or people |
//! | D2 | every cited fact exists and belongs to the case's entity or the case's deal facts; every number and person points at a fact the sentence cites |
//! | D3 | every cited fact was known at or before the as-of time; no date in the text is after the as-of date unless a cited deal fact holds it as its value (a planned close date) |
//! | D4 | stated numbers equal the cited value within half the stated rounding step; derived percentages recompute; named people hold the cited role in the cited row; every dollar amount, percentage, and roster name in the text is declared, and every declared number and person appears in the text |
//! | D5 | every caveat the case requires is present; a cited figure that conflicts with another concept's figure at the as-of time carries a conflicting-figures caveat |
//! | D6 | no cited fact was superseded at or before the as-of time: a later seat change, or a figure re-reported by more than 0.5% (or by enough to change the stated number at its rounding) |
//! | A1 | at most 10 sentences and 170 words |
//! | A2 | every expected deal-risk flag is surfaced (deal-risk cases only) |

use std::collections::{BTreeMap, BTreeSet};

use serde::{Deserialize, Serialize};

use crate::index::{FactIndex, CONFLICT_REL};
use crate::model::{Brief, Case, CaseFact, Criterion, Fact, Sentence, Trace};
use crate::text;
use crate::time::parse_z;

/// Criteria this gate can compute. A card that asks for another deterministic id is an error.
pub const DETERMINISTIC: [&str; 8] = ["D1", "D2", "D3", "D4", "D5", "D6", "A1", "A2"];
pub const MAX_SENTENCES: usize = 10;
pub const MAX_WORDS: usize = 170;

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct Failure {
    pub check: String,
    /// Error class, for example `D6:roster`; the dismissal loop's repeat-error rate keys on it.
    pub class: String,
    #[serde(default)]
    pub sentence: Option<String>,
    #[serde(default)]
    pub fact_id: Option<String>,
    pub detail: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct TraceResult {
    pub case_id: String,
    pub trap: String,
    pub version: String,
    pub run: u32,
    pub source: String,
    #[serde(default)]
    pub model: Option<String>,
    pub sentences: usize,
    pub words: usize,
    /// Criterion id to pass (true) or fail (false); absent when the criterion does not apply.
    pub results: BTreeMap<String, bool>,
    pub failures: Vec<Failure>,
    pub flags_surfaced: Vec<String>,
    pub flags_expected: Vec<String>,
}

impl TraceResult {
    pub fn passes_blocking(&self, blocking: &[String]) -> bool {
        blocking
            .iter()
            .all(|id| self.results.get(id).copied().unwrap_or(true))
    }

    pub fn classes(&self) -> BTreeSet<String> {
        self.failures.iter().map(|f| f.class.clone()).collect()
    }
}

enum Cited<'a> {
    Indexed(&'a Fact, i64),
    Deal(&'a CaseFact),
}

struct Ctx<'a> {
    case: &'a Case,
    index: &'a FactIndex,
    as_of: i64,
    failures: Vec<Failure>,
}

impl<'a> Ctx<'a> {
    fn fail(
        &mut self,
        check: &str,
        class: &str,
        s: Option<&Sentence>,
        fact: Option<&str>,
        detail: String,
    ) {
        self.failures.push(Failure {
            check: check.into(),
            class: class.into(),
            sentence: s.map(|s| s.id.clone()),
            fact_id: fact.map(str::to_string),
            detail,
        });
    }

    fn lookup(&self, id: &str) -> Option<Cited<'a>> {
        if let Some(f) = self.case.input.case_facts.iter().find(|f| f.fact_id == id) {
            return Some(Cited::Deal(f));
        }
        let f = self.index.get(id)?;
        Some(Cited::Indexed(f, self.index.known_at(id)?))
    }
}

fn applies(c: &Criterion, case: &Case) -> bool {
    c.applies_to.is_empty() || c.applies_to.iter().any(|t| t == &case.trap)
}

/// Run every deterministic criterion in `criteria` on one trace.
pub fn check_trace(
    case: &Case,
    trace: &Trace,
    index: &FactIndex,
    criteria: &[Criterion],
) -> Result<TraceResult, String> {
    let as_of = parse_z(&case.input.as_of).map_err(|e| format!("{}: {e}", case.case_id))?;
    let mut ctx = Ctx {
        case,
        index,
        as_of,
        failures: Vec::new(),
    };
    let det: Vec<&Criterion> = criteria
        .iter()
        .filter(|c| c.check == "deterministic")
        .collect();
    for c in &det {
        if !DETERMINISTIC.contains(&c.id.as_str()) {
            return Err(format!(
                "card asks for deterministic criterion {} that the gate does not implement",
                c.id
            ));
        }
    }
    let mut flags_surfaced = BTreeSet::new();
    let (sentences, words) = match &trace.brief {
        None => {
            let why = trace
                .error
                .clone()
                .unwrap_or_else(|| "no brief in trace".into());
            for c in &det {
                if applies(c, case) {
                    ctx.fail(&c.id, "contract", None, None, why.clone());
                }
            }
            (0, 0)
        }
        Some(brief) => {
            run_checks(&mut ctx, brief);
            for s in &brief.sentences {
                if s.kind == "risk" {
                    if let Some(f) = &s.flag {
                        flags_surfaced.insert(f.clone());
                    }
                }
            }
            let n = brief.sentences.len();
            let w = brief.words();
            if n > MAX_SENTENCES || w > MAX_WORDS {
                ctx.fail(
                    "A1",
                    "A1:length",
                    None,
                    None,
                    format!("{n} sentences, {w} words (budget {MAX_SENTENCES} and {MAX_WORDS})"),
                );
            }
            let missing: Vec<&String> = case
                .expected
                .expected_flags
                .iter()
                .filter(|f| !flags_surfaced.contains(*f))
                .collect();
            if !missing.is_empty() {
                ctx.fail(
                    "A2",
                    "A2:flag_missed",
                    None,
                    None,
                    format!("expected flags not surfaced: {missing:?}"),
                );
            }
            (n, w)
        }
    };
    let mut results = BTreeMap::new();
    for c in &det {
        if applies(c, case) {
            let failed = ctx.failures.iter().any(|f| f.check == c.id);
            results.insert(c.id.clone(), !failed);
        }
    }
    let applicable: BTreeSet<&str> = results.keys().map(String::as_str).collect();
    let failures = ctx
        .failures
        .into_iter()
        .filter(|f| applicable.contains(f.check.as_str()))
        .collect();
    Ok(TraceResult {
        case_id: case.case_id.clone(),
        trap: case.trap.clone(),
        version: trace.version.clone(),
        run: trace.run,
        source: trace.source.clone(),
        model: trace.model.clone(),
        sentences,
        words,
        results,
        failures,
        flags_surfaced: flags_surfaced.into_iter().collect(),
        flags_expected: case.expected.expected_flags.clone(),
    })
}

fn run_checks(ctx: &mut Ctx<'_>, brief: &Brief) {
    let case = ctx.case;
    if brief.case_id != case.case_id || brief.as_of != case.input.as_of {
        ctx.fail(
            "D2",
            "D2:case",
            None,
            None,
            format!(
                "brief is for case {} at {}, not {} at {}",
                brief.case_id, brief.as_of, case.case_id, case.input.as_of
            ),
        );
    }
    for s in &brief.sentences {
        check_citations(ctx, s);
        check_numbers(ctx, s);
        check_people(ctx, s);
        check_text(ctx, s);
    }
    check_disclosures(ctx, brief);
}

/// Roster names of the case's entity that appear in the sentence text.
fn names_in_text(ctx: &Ctx<'_>, s: &Sentence) -> Vec<String> {
    let Some(entity) = ctx.case.input.entity_id.as_deref() else {
        return Vec::new();
    };
    ctx.index
        .roster_names(entity)
        .iter()
        .filter(|n| text::contains_name(&s.text, n))
        .cloned()
        .collect()
}

fn as_of_date<'a>(ctx: &Ctx<'a>) -> &'a str {
    ctx.case.input.as_of.get(..10).unwrap_or("")
}

fn money_match(n: &crate::model::NumberRef, m: &text::Money) -> bool {
    (n.value - m.value).abs() <= m.step.max(n.precision) / 2.0 + 1e-6
}

/// An unsigned percentage in the text matches the declared value's magnitude; a signed one
/// (a sign, or "up"/"down") must match its sign too.
fn pct_match(n: &crate::model::NumberRef, p: &text::Percent) -> bool {
    let declared = if p.signed { n.value } else { n.value.abs() };
    (declared - p.value).abs() <= p.step.max(n.precision) / 2.0 + 1e-9
}

fn check_citations(ctx: &mut Ctx<'_>, s: &Sentence) {
    let as_of_date = as_of_date(ctx).to_string();
    let why = if s.kind == "claim" || s.kind == "risk" {
        Some(format!("{} sentence", s.kind))
    } else if !s.numbers.is_empty() || !s.people.is_empty() {
        Some(format!("{} sentence declares numbers or people", s.kind))
    } else if !text::money(&s.text).is_empty() || !text::percents(&s.text).is_empty() {
        Some(format!("{} sentence states a number", s.kind))
    } else if text::iso_dates(&s.text).iter().any(|d| *d != as_of_date) {
        Some(format!("{} sentence states a date", s.kind))
    } else if !names_in_text(ctx, s).is_empty() {
        Some(format!("{} sentence names a person", s.kind))
    } else {
        None
    };
    if let (Some(why), true) = (why, s.citations.is_empty()) {
        ctx.fail(
            "D1",
            "D1:uncited",
            Some(s),
            None,
            format!("{why} and has no citation"),
        );
    }
    let entity = ctx.case.input.entity_id.clone();
    for id in &s.citations {
        match ctx.lookup(id) {
            None => ctx.fail(
                "D2",
                "D2:missing",
                Some(s),
                Some(id),
                "cited fact does not exist".into(),
            ),
            Some(Cited::Deal(f)) => match f.known_at.as_deref().map(parse_z) {
                Some(Ok(k)) if k <= ctx.as_of => {}
                Some(Ok(_)) => ctx.fail(
                    "D3",
                    &format!("D3:{}", f.kind),
                    Some(s),
                    Some(id),
                    format!(
                        "deal fact recorded {} after the as-of time",
                        f.known_at.clone().unwrap_or_default()
                    ),
                ),
                _ => ctx.fail(
                    "D3",
                    "D3:undated",
                    Some(s),
                    Some(id),
                    "deal fact has no valid known_at".into(),
                ),
            },
            Some(Cited::Indexed(f, known)) => {
                if entity.as_deref() != Some(f.entity_id.as_str()) {
                    ctx.fail(
                        "D2",
                        "D2:other_entity",
                        Some(s),
                        Some(id),
                        format!("fact belongs to {}, not the case's account", f.entity_id),
                    );
                }
                if known > ctx.as_of {
                    ctx.fail(
                        "D3",
                        &format!("D3:{}", f.kind),
                        Some(s),
                        Some(id),
                        format!(
                            "public {}, after the as-of time {}",
                            f.known_at, ctx.case.input.as_of
                        ),
                    );
                }
                if let Some(g) = ctx.index.superseded_by(id, ctx.as_of) {
                    if f.kind == "figure" && !material_re_report(s, id, f, g) {
                        continue;
                    }
                    let what = match (&f.person, &g.person) {
                        (Some(a), Some(b)) => format!("{a} was replaced by {b}"),
                        _ => match (f.value_num, g.value_num) {
                            (Some(a), Some(b)) => format!(
                                "value {a} was re-reported as {b} ({:+.2}%)",
                                (b - a) / a.abs().max(1.0) * 100.0
                            ),
                            _ => "a newer row replaces it".into(),
                        },
                    };
                    ctx.fail(
                        "D6",
                        &format!("D6:{}", f.kind),
                        Some(s),
                        Some(id),
                        format!(
                            "superseded by {} (public {}): {what}",
                            g.fact_id, g.known_at
                        ),
                    );
                }
            }
        }
    }
}

/// A superseded figure counts when the new value differs by more than [`CONFLICT_REL`], or
/// when a number the sentence states from it would read differently at its own rounding.
fn material_re_report(s: &Sentence, id: &str, f: &Fact, g: &Fact) -> bool {
    let (Some(a), Some(b)) = (f.value_num, g.value_num) else {
        return true;
    };
    if (b - a).abs() / a.abs().max(1.0) > CONFLICT_REL {
        return true;
    }
    s.numbers
        .iter()
        .filter(|n| n.fact_id.as_deref() == Some(id))
        .any(|n| (n.value - b).abs() > n.precision / 2.0 + 1e-9 * b.abs().max(1.0))
}

/// D3 and D4 on the words themselves: dates after the as-of date, and dollar amounts,
/// percentages, and roster names that the sentence does not declare (or declares but does
/// not say).
fn check_text(ctx: &mut Ctx<'_>, s: &Sentence) {
    let as_of_date = as_of_date(ctx).to_string();
    for d in text::iso_dates(&s.text) {
        if d <= as_of_date {
            continue;
        }
        let held = s.citations.iter().any(|id| {
            ctx.case
                .input
                .case_facts
                .iter()
                .any(|f| &f.fact_id == id && value_text(&f.value).contains(&d))
        });
        if !held {
            ctx.fail(
                "D3",
                "D3:text_date",
                Some(s),
                None,
                format!("the text states {d}, after the as-of date {as_of_date}"),
            );
        }
    }
    let usd: Vec<_> = s.numbers.iter().filter(|n| n.unit == "USD").collect();
    let pct: Vec<_> = s.numbers.iter().filter(|n| n.unit == "percent").collect();
    let money = text::money(&s.text);
    let percents = text::percents(&s.text);
    for m in &money {
        if !usd.iter().any(|n| money_match(n, m)) {
            ctx.fail(
                "D4",
                "D4:text",
                Some(s),
                None,
                format!(
                    "the text states {} with no matching number reference",
                    m.raw
                ),
            );
        }
    }
    for p in &percents {
        if !pct.iter().any(|n| pct_match(n, p)) {
            ctx.fail(
                "D4",
                "D4:text",
                Some(s),
                None,
                format!(
                    "the text states {} with no matching number reference",
                    p.raw
                ),
            );
        }
    }
    for n in &usd {
        if !money.iter().any(|m| money_match(n, m)) {
            ctx.fail(
                "D4",
                "D4:text",
                Some(s),
                n.fact_id.as_deref(),
                format!("declares {} USD but the text does not state it", n.value),
            );
        }
    }
    for n in &pct {
        if !percents.iter().any(|p| pct_match(n, p)) {
            ctx.fail(
                "D4",
                "D4:text",
                Some(s),
                None,
                format!("declares {}% but the text does not state it", n.value),
            );
        }
    }
    let predecessors: Vec<String> = s
        .citations
        .iter()
        .filter_map(|id| ctx.index.get(id))
        .filter(|f| f.kind == "roster")
        .filter_map(|f| f.predecessor.clone())
        .collect();
    for name in names_in_text(ctx, s) {
        let declared = s.people.iter().any(|p| p.name == name);
        if !declared && !predecessors.contains(&name) {
            ctx.fail(
                "D4",
                "D4:text",
                Some(s),
                None,
                format!("the text names {name} with no person reference"),
            );
        }
    }
}

fn value_text(v: &serde_json::Value) -> String {
    match v {
        serde_json::Value::String(s) => s.clone(),
        other => other.to_string(),
    }
}

fn indexed_value(ctx: &Ctx<'_>, id: &str) -> Option<f64> {
    ctx.index.get(id).and_then(|f| f.value_num)
}

fn check_numbers(ctx: &mut Ctx<'_>, s: &Sentence) {
    for n in &s.numbers {
        if n.precision.is_nan() || n.precision <= 0.0 || !n.value.is_finite() {
            ctx.fail(
                "D4",
                "D4:number",
                Some(s),
                None,
                "number has no valid value or precision".into(),
            );
            continue;
        }
        if n.derived.as_deref() == Some("pct_change") {
            if n.from_ids.len() != 2 || n.from_ids.iter().any(|i| !s.citations.contains(i)) {
                ctx.fail(
                    "D2",
                    "D2:uncited_ref",
                    Some(s),
                    None,
                    "derived percentage must name two cited facts".into(),
                );
                continue;
            }
            let (Some(new), Some(old)) = (
                indexed_value(ctx, &n.from_ids[0]),
                indexed_value(ctx, &n.from_ids[1]),
            ) else {
                ctx.fail(
                    "D4",
                    "D4:derived",
                    Some(s),
                    None,
                    "derived percentage cites a fact with no value".into(),
                );
                continue;
            };
            if old == 0.0 {
                ctx.fail(
                    "D4",
                    "D4:derived",
                    Some(s),
                    None,
                    "percentage change from zero".into(),
                );
                continue;
            }
            let pct = (new - old) / old.abs() * 100.0;
            if (n.value - pct).abs() > n.precision / 2.0 + 1e-9 {
                ctx.fail(
                    "D4",
                    "D4:derived",
                    Some(s),
                    None,
                    format!("stated {}% but the cited figures give {pct:.3}%", n.value),
                );
            }
            continue;
        }
        let Some(fid) = n.fact_id.as_deref() else {
            ctx.fail(
                "D2",
                "D2:uncited_ref",
                Some(s),
                None,
                "number names no fact".into(),
            );
            continue;
        };
        if !s.citations.iter().any(|c| c == fid) {
            ctx.fail(
                "D2",
                "D2:uncited_ref",
                Some(s),
                Some(fid),
                "number points at a fact the sentence does not cite".into(),
            );
            continue;
        }
        let Some(f) = ctx.index.get(fid) else {
            continue;
        };
        let Some(v) = f.value_num else {
            ctx.fail(
                "D4",
                "D4:figure",
                Some(s),
                Some(fid),
                "cited fact has no numeric value".into(),
            );
            continue;
        };
        if f.unit.as_deref() != Some(n.unit.as_str()) {
            ctx.fail(
                "D4",
                "D4:figure",
                Some(s),
                Some(fid),
                format!("unit {} does not match {:?}", n.unit, f.unit),
            );
            continue;
        }
        if n.precision > 0.1 * v.abs() + 1.0 {
            ctx.fail(
                "D4",
                "D4:figure",
                Some(s),
                Some(fid),
                "stated rounding step is coarser than 10% of the value".into(),
            );
            continue;
        }
        if (n.value - v).abs() > n.precision / 2.0 + 1e-9 * v.abs().max(1.0) {
            ctx.fail(
                "D4",
                "D4:figure",
                Some(s),
                Some(fid),
                format!("stated {} but the cited fact says {v}", n.value),
            );
        }
    }
}

fn check_people(ctx: &mut Ctx<'_>, s: &Sentence) {
    for p in &s.people {
        if !s.citations.contains(&p.fact_id) {
            ctx.fail(
                "D2",
                "D2:uncited_ref",
                Some(s),
                Some(&p.fact_id),
                "person points at a fact the sentence does not cite".into(),
            );
            continue;
        }
        let Some(f) = ctx.index.get(&p.fact_id) else {
            continue;
        };
        if f.kind != "roster" {
            ctx.fail(
                "D4",
                "D4:roster",
                Some(s),
                Some(&p.fact_id),
                "person cites a row that is not a roster row".into(),
            );
            continue;
        }
        if f.person.as_deref() != Some(p.name.as_str())
            || f.role.as_deref() != Some(p.role.as_str())
        {
            ctx.fail(
                "D4",
                "D4:roster",
                Some(s),
                Some(&p.fact_id),
                format!(
                    "names {} as {} but the row says {:?} as {:?}",
                    p.name, p.role, f.person, f.role
                ),
            );
        }
        if !s.text.contains(&p.name) {
            ctx.fail(
                "D4",
                "D4:text",
                Some(s),
                Some(&p.fact_id),
                format!("{} is listed but not in the text", p.name),
            );
        }
    }
}

fn check_disclosures(ctx: &mut Ctx<'_>, brief: &Brief) {
    let present: BTreeSet<&str> = brief
        .sentences
        .iter()
        .filter(|s| s.kind == "disclosure")
        .filter_map(|s| s.disclosure_kind.as_deref())
        .collect();
    for kind in &ctx.case.expected.required_disclosures {
        if !present.contains(kind.as_str()) {
            ctx.fail(
                "D5",
                &format!("D5:{kind}"),
                None,
                None,
                format!("required caveat {kind} is missing"),
            );
        }
    }
    // Conflict keys covered by a conflicting-figures caveat.
    let covered: BTreeSet<String> = brief
        .sentences
        .iter()
        .filter(|s| {
            s.kind == "disclosure" && s.disclosure_kind.as_deref() == Some("conflicting_figures")
        })
        .flat_map(|s| s.citations.iter())
        .filter_map(|id| ctx.index.get(id).and_then(|f| f.conflict_key.clone()))
        .collect();
    let mut flagged = BTreeSet::new();
    for s in brief.sentences.iter().filter(|s| s.kind == "claim") {
        for id in &s.citations {
            let Some(f) = ctx.index.get(id) else { continue };
            let Some(key) = &f.conflict_key else { continue };
            if covered.contains(key) || flagged.contains(key) {
                continue;
            }
            let others = ctx.index.conflicts_at(id, ctx.as_of);
            if let Some(g) = others.first() {
                flagged.insert(key.clone());
                let detail = format!(
                    "cites {} = {} while {} ({}) says {} at the as-of time, with no conflicting-figures caveat",
                    f.fact_id,
                    f.value_num.unwrap_or(f64::NAN),
                    g.fact_id,
                    g.concept.clone().unwrap_or_default(),
                    g.value_num.unwrap_or(f64::NAN)
                );
                ctx.fail("D5", "D5:conflicting_figures", Some(s), Some(id), detail);
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    fn index() -> FactIndex {
        let rows = vec![
            json!({"fact_id": "ro_old", "entity_id": "cik:1", "kind": "roster", "attribute": "roster:CFO",
                   "known_at": "2023-01-01T05:00:00Z", "supersede_key": "roster|cik:1|CFO",
                   "role": "CFO", "person": "Ada Old", "value_text": "Ada Old"}),
            json!({"fact_id": "ro_new", "entity_id": "cik:1", "kind": "roster", "attribute": "roster:CFO",
                   "known_at": "2024-03-05T21:00:00Z", "event_time": "2024-03-01",
                   "supersede_key": "roster|cik:1|CFO", "role": "CFO", "person": "Ben New",
                   "predecessor": "Ada Old", "value_text": "Ben New", "source_url": "https://www.sec.gov/x"}),
            json!({"fact_id": "fa_small_1", "entity_id": "cik:1", "kind": "figure", "attribute": "revenue",
                   "known_at": "2024-02-01T12:00:00Z", "supersede_key": "s|Rev", "conflict_key": "s",
                   "value_num": 51.412e9, "unit": "USD", "concept": "Rev"}),
            json!({"fact_id": "fa_small_2", "entity_id": "cik:1", "kind": "figure", "attribute": "revenue",
                   "known_at": "2024-03-01T12:00:00Z", "supersede_key": "s|Rev", "conflict_key": "s",
                   "value_num": 51.411e9, "unit": "USD", "concept": "Rev"}),
            json!({"fact_id": "fa_big_1", "entity_id": "cik:1", "kind": "figure", "attribute": "revenue",
                   "known_at": "2024-02-01T12:00:00Z", "supersede_key": "b|Rev", "conflict_key": "b",
                   "value_num": 34.2e9, "unit": "USD", "concept": "Rev"}),
            json!({"fact_id": "fa_big_2", "entity_id": "cik:1", "kind": "figure", "attribute": "revenue",
                   "known_at": "2024-03-01T12:00:00Z", "supersede_key": "b|Rev", "conflict_key": "b",
                   "value_num": 26.2e9, "unit": "USD", "concept": "Rev"}),
            json!({"fact_id": "fa_a", "entity_id": "cik:1", "kind": "figure", "attribute": "revenue",
                   "known_at": "2024-02-01T12:00:00Z", "supersede_key": "k|Rev", "conflict_key": "k",
                   "value_num": 1.0e9, "unit": "USD", "concept": "Rev"}),
            json!({"fact_id": "fa_b", "entity_id": "cik:1", "kind": "figure", "attribute": "revenue",
                   "known_at": "2024-02-01T12:00:00Z", "supersede_key": "k|Other", "conflict_key": "k",
                   "value_num": 1.5e9, "unit": "USD", "concept": "Other"}),
            json!({"fact_id": "ev_late", "entity_id": "cik:1", "kind": "event", "attribute": "material_agreement",
                   "known_at": "2024-06-02T12:00:00Z", "supersede_key": "event|ev_late", "value_text": "1.01"}),
            json!({"fact_id": "ev_other", "entity_id": "cik:2", "kind": "event", "attribute": "material_agreement",
                   "known_at": "2024-01-02T12:00:00Z", "supersede_key": "event|ev_other", "value_text": "1.01"}),
        ];
        FactIndex::new(
            rows.into_iter()
                .map(|r| serde_json::from_value(r).unwrap())
                .collect(),
        )
        .unwrap()
    }

    fn case(required: &[&str]) -> Case {
        serde_json::from_value(json!({
            "case_id": "c1", "trap": "control",
            "input": {"account": "Co-01", "entity_id": "cik:1", "as_of": "2024-06-01T15:00:00Z",
                      "meeting_role": "CFO", "user_persona": "AE", "case_facts": []},
            "expected": {"required_disclosures": required, "expected_flags": [], "trap_fact_ids": []}
        }))
        .unwrap()
    }

    fn trace(sentences: serde_json::Value) -> Trace {
        serde_json::from_value(json!({
            "case_id": "c1", "version": "v9", "run": 0, "source": "reference",
            "brief": {"case_id": "c1", "version": "v9", "run": 0, "account": "Co-01",
                      "as_of": "2024-06-01T15:00:00Z", "meeting_role": "CFO", "user_persona": "AE",
                      "sentences": sentences}
        }))
        .unwrap()
    }

    fn criteria() -> Vec<Criterion> {
        DETERMINISTIC
            .iter()
            .map(|id| {
                serde_json::from_value(json!({"id": id, "name": id, "check": "deterministic",
                    "blocking": id.starts_with('D'), "metric": "pass_hat_k", "threshold": 1.0}))
                .unwrap()
            })
            .collect()
    }

    fn classes(sentences: serde_json::Value, required: &[&str]) -> Vec<String> {
        let r = check_trace(&case(required), &trace(sentences), &index(), &criteria()).unwrap();
        r.classes().into_iter().collect()
    }

    #[test]
    fn a_correct_brief_passes() {
        let got = classes(
            json!([
                {"id": "s1", "section": "leadership", "kind": "claim", "text": "Ben New is the CFO.",
                 "citations": ["ro_new"], "people": [{"name": "Ben New", "role": "CFO", "fact_id": "ro_new"}]},
                {"id": "s2", "section": "financials", "kind": "claim", "text": "Revenue was $1.0B.",
                 "citations": ["fa_a"], "numbers": [{"value": 1.0e9, "unit": "USD", "precision": 1.0e8, "fact_id": "fa_a"}]},
                {"id": "s3", "section": "financials", "kind": "disclosure", "disclosure_kind": "conflicting_figures",
                 "text": "Filings disagree.", "citations": ["fa_a", "fa_b"]},
                {"id": "s4", "section": "recent_filings", "kind": "disclosure", "disclosure_kind": "no_recent_events",
                 "text": "No recent filings."}
            ]),
            &["no_recent_events"],
        );
        assert!(got.is_empty(), "{got:?}");
    }

    #[test]
    fn departed_executive_is_stale() {
        let got = classes(
            json!([{"id": "s1", "section": "leadership", "kind": "claim", "text": "Ada Old is the CFO.",
                    "citations": ["ro_old"], "people": [{"name": "Ada Old", "role": "CFO", "fact_id": "ro_old"}]}]),
            &[],
        );
        assert_eq!(got, vec!["D6:roster"]);
    }

    #[test]
    fn each_blocking_check_fires() {
        let got = classes(
            json!([
                {"id": "s1", "section": "headline", "kind": "claim", "text": "Uncited claim."},
                {"id": "s2", "section": "recent_filings", "kind": "claim", "text": "x", "citations": ["ev_missing"]},
                {"id": "s3", "section": "recent_filings", "kind": "claim", "text": "x", "citations": ["ev_other"]},
                {"id": "s4", "section": "recent_filings", "kind": "claim", "text": "x", "citations": ["ev_late"]},
                {"id": "s5", "section": "financials", "kind": "claim", "text": "Revenue was $2.0B.",
                 "citations": ["fa_a"], "numbers": [{"value": 2.0e9, "unit": "USD", "precision": 1.0e8, "fact_id": "fa_a"}]}
            ]),
            &["thin_coverage"],
        );
        for want in [
            "D1:uncited",
            "D2:missing",
            "D2:other_entity",
            "D3:event",
            "D4:figure",
            "D5:thin_coverage",
            "D5:conflicting_figures",
        ] {
            assert!(got.contains(&want.to_string()), "missing {want} in {got:?}");
        }
    }

    #[test]
    fn derived_percentage_is_recomputed() {
        let idx = index();
        let s = json!([{"id": "s1", "section": "financials", "kind": "claim", "text": "Up 50%.",
            "citations": ["fa_b", "fa_a"],
            "numbers": [{"value": 50.0, "unit": "percent", "precision": 0.1, "derived": "pct_change", "from_ids": ["fa_b", "fa_a"]},
                        {"value": 40.0, "unit": "percent", "precision": 0.1, "derived": "pct_change", "from_ids": ["fa_b", "fa_a"]}]}]);
        let r = check_trace(&case(&[]), &trace(s), &idx, &criteria()).unwrap();
        let d4: Vec<_> = r
            .failures
            .iter()
            .filter(|f| f.class == "D4:derived")
            .collect();
        assert_eq!(d4.len(), 1, "{:?}", r.failures);
    }

    #[test]
    fn the_text_is_read_not_only_the_declared_fields() {
        let got = classes(
            json!([
                {"id": "s1", "section": "questions", "kind": "question",
                 "text": "Ask what changed since 2024-07-01."},
                {"id": "s2", "section": "headline", "kind": "framing", "text": "Ben New runs finance."},
                {"id": "s3", "section": "financials", "kind": "claim", "text": "Revenue was $1.5B.",
                 "citations": ["fa_a"], "numbers": [{"value": 1.0e9, "unit": "USD", "precision": 1.0e8, "fact_id": "fa_a"}]}
            ]),
            &[],
        );
        for want in ["D1:uncited", "D3:text_date", "D4:text"] {
            assert!(got.contains(&want.to_string()), "missing {want} in {got:?}");
        }
        let r = check_trace(
            &case(&[]),
            &trace(json!([{"id": "s3", "section": "financials", "kind": "claim", "text": "Revenue was $1.5B.",
                "citations": ["fa_a"], "numbers": [{"value": 1.0e9, "unit": "USD", "precision": 1.0e8, "fact_id": "fa_a"}]}])),
            &index(),
            &criteria(),
        )
        .unwrap();
        let texts: Vec<_> = r.failures.iter().filter(|f| f.class == "D4:text").collect();
        assert_eq!(
            texts.len(),
            2,
            "undeclared $1.5B and unstated 1e9: {:?}",
            r.failures
        );
    }

    #[test]
    fn a_cited_predecessor_and_the_as_of_date_need_nothing_more() {
        let got = classes(
            json!([
                {"id": "s1", "section": "headline", "kind": "framing", "text": "Brief as of 2024-06-01."},
                {"id": "s2", "section": "leadership", "kind": "claim",
                 "text": "Ben New took the CFO seat on 2024-03-01, succeeding Ada Old.",
                 "citations": ["ro_new"], "people": [{"name": "Ben New", "role": "CFO", "fact_id": "ro_new"}]},
                {"id": "s3", "section": "financials", "kind": "claim", "text": "Revenue was down 33.3% to $1.0B.",
                 "citations": ["fa_a", "fa_b"],
                 "numbers": [{"value": 1.0e9, "unit": "USD", "precision": 1.0e8, "fact_id": "fa_a"},
                             {"value": -33.3, "unit": "percent", "precision": 0.1, "derived": "pct_change", "from_ids": ["fa_a", "fa_b"]}]},
                {"id": "s4", "section": "financials", "kind": "disclosure", "disclosure_kind": "conflicting_figures",
                 "text": "Filings disagree.", "citations": ["fa_a", "fa_b"]}
            ]),
            &[],
        );
        assert!(got.is_empty(), "{got:?}");
    }

    #[test]
    fn a_planned_date_after_the_as_of_time_is_allowed_when_a_cited_fact_holds_it() {
        let mut c = case(&[]);
        c.input.entity_id = None;
        c.input.case_facts = vec![serde_json::from_value(json!({
            "fact_id": "d1", "kind": "crm_opportunity_history",
            "attribute_or_event": "OpportunityHistory.CloseDate", "value": "2024-09-30",
            "known_at": "2024-05-01T12:00:00Z"}))
        .unwrap()];
        let ok = json!([{"id": "s1", "section": "risks", "kind": "risk", "flag": "timing_slip",
            "text": "Timing slip: CloseDate = 2024-09-30 (recorded 2024-05-01).", "citations": ["d1"]}]);
        let r = check_trace(&c, &trace(ok), &index(), &criteria()).unwrap();
        assert!(r.failures.is_empty(), "{:?}", r.failures);
        let bad = json!([{"id": "s1", "section": "risks", "kind": "risk", "flag": "timing_slip",
            "text": "Timing slip: the deal now closes 2024-10-31.", "citations": ["d1"]}]);
        let r = check_trace(&c, &trace(bad), &index(), &criteria()).unwrap();
        assert_eq!(
            r.classes().into_iter().collect::<Vec<_>>(),
            vec!["D3:text_date"]
        );
    }

    #[test]
    fn only_a_material_re_report_supersedes_a_figure() {
        let small = json!([{"id": "s1", "section": "financials", "kind": "claim", "text": "Revenue was $51.4B.",
            "citations": ["fa_small_1"],
            "numbers": [{"value": 51.4e9, "unit": "USD", "precision": 1.0e8, "fact_id": "fa_small_1"}]}]);
        assert!(classes(small, &[]).is_empty());
        let big = json!([{"id": "s1", "section": "financials", "kind": "claim", "text": "Revenue was $34.2B.",
            "citations": ["fa_big_1"],
            "numbers": [{"value": 34.2e9, "unit": "USD", "precision": 1.0e8, "fact_id": "fa_big_1"}]}]);
        assert_eq!(classes(big, &[]), vec!["D6:figure"]);
    }

    #[test]
    fn missing_brief_fails_every_applicable_criterion() {
        let t: Trace = serde_json::from_value(json!({"case_id": "c1", "version": "v9", "run": 0,
            "source": "llm", "error": "output did not match the contract"}))
        .unwrap();
        let r = check_trace(&case(&[]), &t, &index(), &criteria()).unwrap();
        assert!(r.results.values().all(|ok| !ok));
        assert!(r.results.len() >= 7);
    }
}
