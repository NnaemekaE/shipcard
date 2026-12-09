//! The JSONL boundary: facts, cases, and traces as the Python runner writes them.
//! The gate depends on these shapes only, never on the workflow that produced a trace.

use std::collections::BTreeMap;

use serde::{Deserialize, Serialize};
use serde_json::Value;

/// One citable row from `data/fixture/fact_index.jsonl`.
#[derive(Debug, Clone, Deserialize, Serialize)]
pub struct Fact {
    pub fact_id: String,
    pub entity_id: String,
    /// `event`, `figure`, or `roster`.
    pub kind: String,
    pub attribute: String,
    #[serde(default)]
    pub label: Option<String>,
    #[serde(default)]
    pub event_time: Option<String>,
    pub known_at: String,
    #[serde(default)]
    pub source_url: Option<String>,
    pub supersede_key: String,
    #[serde(default)]
    pub conflict_key: Option<String>,
    #[serde(default)]
    pub value_num: Option<f64>,
    #[serde(default)]
    pub value_text: Option<String>,
    #[serde(default)]
    pub unit: Option<String>,
    #[serde(default)]
    pub role: Option<String>,
    #[serde(default)]
    pub person: Option<String>,
    #[serde(default)]
    pub predecessor: Option<String>,
    #[serde(default)]
    pub concept: Option<String>,
    #[serde(default)]
    pub form: Option<String>,
    #[serde(default)]
    pub is_synthetic: bool,
}

/// A deal fact carried inside a case (`input.case_facts`).
#[derive(Debug, Clone, Deserialize, Serialize)]
pub struct CaseFact {
    pub fact_id: String,
    pub kind: String,
    pub attribute_or_event: String,
    #[serde(default)]
    pub value: Value,
    #[serde(default)]
    pub known_at: Option<String>,
    #[serde(default)]
    pub source_url: Option<String>,
}

#[derive(Debug, Clone, Deserialize, Serialize)]
pub struct CaseInput {
    pub account: String,
    #[serde(default)]
    pub entity_id: Option<String>,
    pub as_of: String,
    pub meeting_role: String,
    pub user_persona: String,
    #[serde(default)]
    pub coverage: Option<Value>,
    #[serde(default)]
    pub case_facts: Vec<CaseFact>,
}

#[derive(Debug, Clone, Deserialize, Serialize)]
pub struct Expected {
    #[serde(default)]
    pub required_disclosures: Vec<String>,
    #[serde(default)]
    pub expected_flags: Vec<String>,
    #[serde(default)]
    pub trap_fact_ids: Vec<String>,
    #[serde(default)]
    pub notes: String,
}

/// An eval case, or a regression case exported from the dismissal loop (`origin` set).
#[derive(Debug, Clone, Deserialize, Serialize)]
pub struct Case {
    pub case_id: String,
    pub trap: String,
    #[serde(default)]
    pub title: String,
    /// Where the case came from, for example `fixture` or `FIXTURE:backcast`.
    #[serde(default)]
    pub source: String,
    pub input: CaseInput,
    pub expected: Expected,
    #[serde(default)]
    pub origin: Option<Origin>,
}

/// Where a regression case came from.
#[derive(Debug, Clone, Deserialize, Serialize)]
pub struct Origin {
    pub event_id: String,
    pub week: u32,
    pub version: String,
    pub reason: String,
    /// Error classes the gate found in the dismissed brief, for example `D6:roster`.
    #[serde(default)]
    pub error_classes: Vec<String>,
    #[serde(default)]
    pub source_case: Option<String>,
}

#[derive(Debug, Clone, Deserialize, Serialize)]
pub struct NumberRef {
    pub value: f64,
    pub unit: String,
    pub precision: f64,
    #[serde(default)]
    pub fact_id: Option<String>,
    #[serde(default)]
    pub derived: Option<String>,
    #[serde(default)]
    pub from_ids: Vec<String>,
}

#[derive(Debug, Clone, Deserialize, Serialize)]
pub struct PersonRef {
    pub name: String,
    pub role: String,
    pub fact_id: String,
}

#[derive(Debug, Clone, Deserialize, Serialize)]
pub struct Sentence {
    pub id: String,
    pub section: String,
    pub kind: String,
    pub text: String,
    #[serde(default)]
    pub citations: Vec<String>,
    #[serde(default)]
    pub numbers: Vec<NumberRef>,
    #[serde(default)]
    pub people: Vec<PersonRef>,
    #[serde(default)]
    pub disclosure_kind: Option<String>,
    #[serde(default)]
    pub flag: Option<String>,
    #[serde(default)]
    pub optional: bool,
}

#[derive(Debug, Clone, Deserialize, Serialize)]
pub struct Brief {
    pub case_id: String,
    pub version: String,
    pub run: u32,
    pub account: String,
    pub as_of: String,
    pub meeting_role: String,
    pub user_persona: String,
    pub sentences: Vec<Sentence>,
}

impl Brief {
    pub fn words(&self) -> usize {
        self.sentences
            .iter()
            .map(|s| s.text.split_whitespace().count())
            .sum()
    }
}

/// One line of a trace file.
#[derive(Debug, Clone, Deserialize, Serialize)]
pub struct Trace {
    pub case_id: String,
    pub version: String,
    pub run: u32,
    pub source: String,
    #[serde(default)]
    pub model: Option<String>,
    #[serde(default)]
    pub brief: Option<Brief>,
    #[serde(default)]
    pub error: Option<String>,
}

/// One acceptance criterion from the Workflow Card.
#[derive(Debug, Clone, Deserialize, Serialize)]
pub struct Criterion {
    pub id: String,
    pub name: String,
    pub check: String,
    pub blocking: bool,
    #[serde(default)]
    pub metric: Option<String>,
    #[serde(default)]
    pub threshold: Option<f64>,
    #[serde(default)]
    pub applies_to: Vec<String>,
    #[serde(default)]
    pub status: Option<String>,
    #[serde(default)]
    pub template: Option<String>,
    #[serde(default)]
    pub why: String,
}

#[derive(Debug, Clone, Deserialize, Serialize)]
pub struct Judges {
    pub source: String,
    pub rule: String,
    pub min_kappa_ci_low: f64,
}

#[derive(Debug, Clone, Deserialize, Serialize)]
pub struct Reliability {
    pub k: usize,
    #[serde(default)]
    pub note: String,
}

#[derive(Debug, Clone, Deserialize, Serialize)]
pub struct VersionSpec {
    pub label: String,
    pub context_mode: String,
    pub style: String,
    #[serde(default)]
    pub prompt: Option<String>,
    #[serde(default)]
    pub model: Option<String>,
}

#[derive(Debug, Clone, Deserialize, Serialize)]
pub struct OutputContract {
    pub schema: String,
    pub sections: Vec<String>,
    pub rules: Vec<String>,
}

#[derive(Debug, Clone, Deserialize, Serialize)]
pub struct EvalSet {
    pub version: String,
    pub cases: String,
    pub regressions: String,
    pub taxonomy: String,
}

#[derive(Debug, Clone, Deserialize, Serialize)]
pub struct Owner {
    pub role: String,
    pub who: String,
}

#[derive(Debug, Clone, Deserialize, Serialize)]
pub struct Signoff {
    pub stage: String,
    pub by: Vec<String>,
    /// Where the stage stands, for example `not signed` or `not reached`.
    #[serde(default)]
    pub status: Option<String>,
}

/// The Workflow Card (`workflows/<name>/card.yaml`).
#[derive(Debug, Clone, Deserialize, Serialize)]
pub struct Card {
    pub card_version: String,
    pub status: String,
    pub workflow: String,
    pub title: String,
    pub job: String,
    pub user: String,
    #[serde(default)]
    pub also_used_by: Vec<String>,
    pub trigger: String,
    pub inputs: Vec<String>,
    pub output_contract: OutputContract,
    pub acceptance_criteria: Vec<Criterion>,
    pub judges: Judges,
    pub reliability: Reliability,
    pub eval_set: EvalSet,
    pub versions: BTreeMap<String, VersionSpec>,
    pub known_limits: Vec<String>,
    pub owner: Vec<Owner>,
    pub signoff: Vec<Signoff>,
    pub rollback: String,
    pub monitoring: Vec<String>,
    pub generalization: String,
}

/// One criterion from an upstream judge audit (`accepted_judges.json`).
#[derive(Debug, Clone, Deserialize, Serialize)]
pub struct JudgeCriterion {
    pub id: String,
    pub name: String,
    pub status: String,
    #[serde(default)]
    pub kappa: Option<f64>,
    #[serde(default)]
    pub kappa_ci_low: Option<f64>,
    #[serde(default)]
    pub kappa_ci_high: Option<f64>,
    #[serde(default)]
    pub reason: Option<String>,
}

#[derive(Debug, Clone, Deserialize, Serialize)]
pub struct JudgeFile {
    #[serde(default)]
    pub label: Option<String>,
    pub criteria: Vec<JudgeCriterion>,
}
