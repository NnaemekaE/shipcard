//! The fact index: every citable row, with lookups for the currency checks.

use std::collections::HashMap;
use std::io::BufRead;
use std::path::Path;

use crate::model::Fact;
use crate::time::parse_z;

/// Relative gap above which two figures for the same period conflict (0.5%).
pub const CONFLICT_REL: f64 = 0.005;

pub struct FactIndex {
    facts: Vec<Fact>,
    known: Vec<i64>,
    by_id: HashMap<String, usize>,
    by_supersede: HashMap<String, Vec<usize>>,
    by_conflict: HashMap<String, Vec<usize>>,
    /// Every person a roster row names for an entity (holders and predecessors), sorted.
    names: HashMap<String, Vec<String>>,
}

impl FactIndex {
    pub fn new(facts: Vec<Fact>) -> Result<Self, String> {
        let mut known = Vec::with_capacity(facts.len());
        let mut by_id = HashMap::new();
        let mut by_supersede: HashMap<String, Vec<usize>> = HashMap::new();
        let mut by_conflict: HashMap<String, Vec<usize>> = HashMap::new();
        let mut names: HashMap<String, Vec<String>> = HashMap::new();
        for (i, f) in facts.iter().enumerate() {
            if f.kind == "roster" {
                let list = names.entry(f.entity_id.clone()).or_default();
                list.extend(f.person.iter().cloned());
                list.extend(f.predecessor.iter().cloned());
            }
            known.push(parse_z(&f.known_at).map_err(|e| format!("{}: {e}", f.fact_id))?);
            if by_id.insert(f.fact_id.clone(), i).is_some() {
                return Err(format!("duplicate fact id {}", f.fact_id));
            }
            by_supersede
                .entry(f.supersede_key.clone())
                .or_default()
                .push(i);
            if let Some(k) = &f.conflict_key {
                by_conflict.entry(k.clone()).or_default().push(i);
            }
        }
        for list in names.values_mut() {
            list.sort();
            list.dedup();
        }
        Ok(Self {
            facts,
            known,
            by_id,
            by_supersede,
            by_conflict,
            names,
        })
    }

    pub fn load(path: &Path) -> Result<Self, String> {
        let file =
            std::fs::File::open(path).map_err(|e| format!("open {}: {e}", path.display()))?;
        let mut facts = Vec::new();
        for (n, line) in std::io::BufReader::new(file).lines().enumerate() {
            let line = line.map_err(|e| format!("read {}: {e}", path.display()))?;
            if line.trim().is_empty() {
                continue;
            }
            let f: Fact = serde_json::from_str(&line)
                .map_err(|e| format!("{} line {}: {e}", path.display(), n + 1))?;
            facts.push(f);
        }
        Self::new(facts)
    }

    pub fn len(&self) -> usize {
        self.facts.len()
    }

    pub fn is_empty(&self) -> bool {
        self.facts.is_empty()
    }

    pub fn get(&self, id: &str) -> Option<&Fact> {
        self.by_id.get(id).map(|&i| &self.facts[i])
    }

    /// Every person named by a roster row of `entity_id`, holders and predecessors alike.
    pub fn roster_names(&self, entity_id: &str) -> &[String] {
        self.names.get(entity_id).map(Vec::as_slice).unwrap_or(&[])
    }

    pub fn known_at(&self, id: &str) -> Option<i64> {
        self.by_id.get(id).map(|&i| self.known[i])
    }

    fn differs(a: &Fact, b: &Fact) -> bool {
        match (a.value_num, b.value_num) {
            (Some(x), Some(y)) => (x - y).abs() > 1e-9 * x.abs().max(y.abs()).max(1.0),
            _ => a.value_text != b.value_text,
        }
    }

    /// The newest row with the same supersede key, a different value, and a known_at after
    /// the cited row's and at or before `t`. `None` when the cited row is current at `t`.
    pub fn superseded_by(&self, id: &str, t: i64) -> Option<&Fact> {
        let &i = self.by_id.get(id)?;
        let f = &self.facts[i];
        let k0 = self.known[i];
        self.by_supersede
            .get(&f.supersede_key)?
            .iter()
            .filter(|&&j| j != i && self.known[j] > k0 && self.known[j] <= t)
            .filter(|&&j| Self::differs(f, &self.facts[j]))
            .max_by(|&&a, &&b| {
                (self.known[a], &self.facts[a].fact_id)
                    .cmp(&(self.known[b], &self.facts[b].fact_id))
            })
            .map(|&j| &self.facts[j])
    }

    /// Figures for the same attribute and period under another XBRL concept whose newest
    /// value known at `t` differs from the cited value by more than [`CONFLICT_REL`].
    pub fn conflicts_at(&self, id: &str, t: i64) -> Vec<&Fact> {
        let Some(&i) = self.by_id.get(id) else {
            return Vec::new();
        };
        let f = &self.facts[i];
        let (Some(key), Some(v)) = (&f.conflict_key, f.value_num) else {
            return Vec::new();
        };
        let mut newest: HashMap<&str, usize> = HashMap::new();
        for &j in self.by_conflict.get(key).map(Vec::as_slice).unwrap_or(&[]) {
            let g = &self.facts[j];
            if g.supersede_key == f.supersede_key || self.known[j] > t {
                continue;
            }
            let slot = newest.entry(g.supersede_key.as_str()).or_insert(j);
            if (self.known[j], &g.fact_id) > (self.known[*slot], &self.facts[*slot].fact_id) {
                *slot = j;
            }
        }
        let scale = v.abs().max(1.0);
        let mut out: Vec<&Fact> = newest
            .values()
            .map(|&j| &self.facts[j])
            .filter(|g| {
                g.value_num
                    .is_some_and(|w| (w - v).abs() / scale > CONFLICT_REL)
            })
            .collect();
        out.sort_by(|a, b| a.fact_id.cmp(&b.fact_id));
        out
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn fig(id: &str, key: &str, concept: &str, known: &str, v: f64) -> Fact {
        Fact {
            fact_id: id.into(),
            entity_id: "cik:1".into(),
            kind: "figure".into(),
            attribute: "revenue".into(),
            label: None,
            event_time: Some("2024-12-31".into()),
            known_at: known.into(),
            source_url: None,
            supersede_key: format!("{key}|{concept}"),
            conflict_key: Some(key.into()),
            value_num: Some(v),
            value_text: None,
            unit: Some("USD".into()),
            role: None,
            person: None,
            predecessor: None,
            concept: Some(concept.into()),
            form: Some("10-K".into()),
            is_synthetic: false,
        }
    }

    fn t(s: &str) -> i64 {
        parse_z(s).unwrap()
    }

    #[test]
    fn re_report_supersedes_only_once_known() {
        let idx = FactIndex::new(vec![
            fig("a", "k", "Rev", "2024-02-01T12:00:00Z", 100.0),
            fig("b", "k", "Rev", "2025-02-01T12:00:00Z", 90.0),
            fig("c", "k", "Rev", "2025-03-01T12:00:00Z", 90.0),
        ])
        .unwrap();
        assert!(idx.superseded_by("a", t("2024-06-01T00:00:00Z")).is_none());
        assert_eq!(
            idx.superseded_by("a", t("2025-06-01T00:00:00Z"))
                .unwrap()
                .fact_id,
            "c"
        );
        // Same value re-reported later is not a supersession.
        assert!(idx.superseded_by("b", t("2025-06-01T00:00:00Z")).is_none());
    }

    #[test]
    fn conflicts_compare_newest_row_per_concept() {
        let idx = FactIndex::new(vec![
            fig("a", "k", "Rev", "2024-02-01T12:00:00Z", 100.0),
            fig("b", "k", "Other", "2024-02-01T12:00:00Z", 100.2),
            fig("c", "k", "Other", "2024-05-01T12:00:00Z", 120.0),
        ])
        .unwrap();
        assert!(idx.conflicts_at("a", t("2024-03-01T00:00:00Z")).is_empty());
        let c = idx.conflicts_at("a", t("2024-06-01T00:00:00Z"));
        assert_eq!(c.len(), 1);
        assert_eq!(c[0].fact_id, "c");
    }

    #[test]
    fn duplicate_ids_are_rejected() {
        let r = FactIndex::new(vec![
            fig("a", "k", "Rev", "2024-02-01T12:00:00Z", 1.0),
            fig("a", "k", "Rev", "2024-02-01T12:00:00Z", 1.0),
        ]);
        assert!(r.is_err());
    }
}
