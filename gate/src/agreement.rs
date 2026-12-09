// Vendored code. Source: the author's judgeaudit crate (a private repository), files
// src/stats/agreement.rs and src/stats/mod.rs, at commit
// 2ae98f33b421d17d89d0179a4975f922ab42c09c.
// License: MIT OR Apache-2.0, copyright Nnaemeka Egbuhuzor; used here under MIT.
// From agreement.rs, copied without changes: `KappaWeighting`, `cohen_kappa_table`,
// `cohen_kappa`, `position`, and three Cohen's kappa tests.
// From mod.rs, adapted: `Undefined` keeps only the variants these functions return and
// implements Display by hand instead of through the thiserror crate; `Stat` and `finite`
// are unchanged.

//! Cohen's kappa for two raters. Used by `shipcard-gate kappa` once human labels exist; the
//! judge-acceptance rule (kappa CI low bound at or above the card's floor) reads its output.

use std::fmt;

use serde::Serialize;

/// Why a statistic has no value for the given input.
#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
#[serde(tag = "kind", rename_all = "snake_case")]
pub enum Undefined {
    /// There is no data at all.
    Empty,
    /// The statistic divides by a variance or expected disagreement that is
    /// zero.
    NoVariation {
        /// Which quantity has no variation.
        detail: String,
    },
    /// The input violates a precondition (mismatched lengths, a value
    /// outside the support).
    InvalidInput {
        /// The violated precondition.
        detail: String,
    },
}

impl fmt::Display for Undefined {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Undefined::Empty => write!(f, "no data"),
            Undefined::NoVariation { detail } => write!(f, "no variation: {detail}"),
            Undefined::InvalidInput { detail } => write!(f, "invalid input: {detail}"),
        }
    }
}

impl Undefined {
    /// Shorthand for [`Undefined::NoVariation`].
    pub fn no_variation(detail: impl Into<String>) -> Self {
        Undefined::NoVariation {
            detail: detail.into(),
        }
    }

    /// Shorthand for [`Undefined::InvalidInput`].
    pub fn invalid(detail: impl Into<String>) -> Self {
        Undefined::InvalidInput {
            detail: detail.into(),
        }
    }
}

/// The result of a point estimate: a finite value or a typed reason.
pub type Stat = Result<f64, Undefined>;

/// Returns `Ok(x)` when `x` is finite, otherwise an [`Undefined`] explaining
/// that the computation produced a non-finite value. Used as a last line of
/// defence so that no NaN or infinity ever escapes an estimator.
pub(crate) fn finite(x: f64, what: &str) -> Stat {
    if x.is_finite() {
        Ok(x)
    } else {
        Err(Undefined::no_variation(format!(
            "{what} is not finite for this input"
        )))
    }
}

/// Disagreement weighting for Cohen's kappa.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum KappaWeighting {
    /// Every disagreement costs 1: Cohen's (1960) original kappa.
    Unweighted,
    /// Disagreement cost `|x_i - x_j|`.
    Linear,
    /// Disagreement cost `(x_i - x_j)^2`.
    Quadratic,
}

impl KappaWeighting {
    /// Disagreement weight between two category values.
    pub fn disagreement(self, a: f64, b: f64) -> f64 {
        match self {
            KappaWeighting::Unweighted => {
                if a == b {
                    0.0
                } else {
                    1.0
                }
            }
            KappaWeighting::Linear => (a - b).abs(),
            KappaWeighting::Quadratic => (a - b) * (a - b),
        }
    }

    /// Short lowercase label.
    pub fn label(self) -> &'static str {
        match self {
            KappaWeighting::Unweighted => "unweighted",
            KappaWeighting::Linear => "linear",
            KappaWeighting::Quadratic => "quadratic",
        }
    }
}

/// Cohen's kappa from a square contingency table.
///
/// `table[i][j]` counts units that rater A put in category `i` and rater B
/// put in category `j`; `values[i]` is the numeric value of category `i`,
/// used only by the weighted forms. With `p_ij = table[i][j] / n`, row
/// marginals `p_i.` and column marginals `p_.j`, and disagreement weights
/// `d_ij` from [`KappaWeighting::disagreement`]:
///
/// ```text
/// kappa_w = 1 - (sum_ij d_ij p_ij) / (sum_ij d_ij p_i. p_.j)
/// ```
///
/// With unweighted `d_ij = [i != j]` this is Cohen's (1960)
/// `kappa = (p_o - p_e) / (1 - p_e)`, where `p_o = sum_i p_ii` and
/// `p_e = sum_i p_i. p_.i`. Linear weights use `|x_i - x_j|` and quadratic
/// weights use `(x_i - x_j)^2`. Because the ratio is invariant to rescaling
/// the weights, this equals the usual normalised forms
/// `w_ij = 1 - |i - j| / (q - 1)` and `w_ij = 1 - (i - j)^2 / (q - 1)^2`
/// when the category values are equally spaced.
///
/// Undefined when the table is empty or when the expected disagreement is
/// zero (both raters used one and the same category for every unit).
pub fn cohen_kappa_table(table: &[Vec<f64>], values: &[f64], weighting: KappaWeighting) -> Stat {
    let q = values.len();
    if table.len() != q || table.iter().any(|row| row.len() != q) {
        return Err(Undefined::invalid(format!(
            "contingency table must be {q} x {q} to match the category values"
        )));
    }
    if table.iter().flatten().any(|c| !c.is_finite() || *c < 0.0) {
        return Err(Undefined::invalid("counts must be finite and non-negative"));
    }
    let n: f64 = table.iter().flatten().sum();
    if n <= 0.0 {
        return Err(Undefined::Empty);
    }
    let rows: Vec<f64> = table.iter().map(|r| r.iter().sum::<f64>() / n).collect();
    let cols: Vec<f64> = (0..q)
        .map(|j| table.iter().map(|r| r[j]).sum::<f64>() / n)
        .collect();
    let mut observed = 0.0;
    let mut expected = 0.0;
    for i in 0..q {
        for j in 0..q {
            let d = weighting.disagreement(values[i], values[j]);
            observed += d * table[i][j] / n;
            expected += d * rows[i] * cols[j];
        }
    }
    if expected <= f64::EPSILON {
        return Err(Undefined::no_variation(
            "expected disagreement is zero: both raters used a single, identical category",
        ));
    }
    finite(1.0 - observed / expected, "Cohen's kappa")
}

/// Cohen's kappa for paired ratings given as numeric category values.
///
/// The categories are the distinct values that occur in either column, and
/// the weighted forms use those values as category positions (see
/// [`cohen_kappa_table`]).
pub fn cohen_kappa(pairs: &[(f64, f64)], weighting: KappaWeighting) -> Stat {
    if pairs.is_empty() {
        return Err(Undefined::Empty);
    }
    if pairs.iter().any(|(a, b)| !a.is_finite() || !b.is_finite()) {
        return Err(Undefined::invalid("ratings must be finite numbers"));
    }
    let mut values: Vec<f64> = pairs.iter().flat_map(|&(a, b)| [a, b]).collect();
    values.sort_by(|a, b| a.total_cmp(b));
    values.dedup();
    let q = values.len();
    let mut table = vec![vec![0.0; q]; q];
    for &(a, b) in pairs {
        let i = position(&values, a);
        let j = position(&values, b);
        table[i][j] += 1.0;
    }
    cohen_kappa_table(&table, &values, weighting)
}

fn position(sorted: &[f64], x: f64) -> usize {
    sorted
        .binary_search_by(|v| v.total_cmp(&x))
        .unwrap_or_else(|insert_at| insert_at.min(sorted.len().saturating_sub(1)))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn kappa_table_dimension_mismatch_is_invalid() {
        let table = vec![vec![1.0, 2.0]];
        assert!(matches!(
            cohen_kappa_table(&table, &[0.0, 1.0], KappaWeighting::Unweighted),
            Err(Undefined::InvalidInput { .. })
        ));
    }

    #[test]
    fn kappa_of_two_constant_identical_raters_is_undefined() {
        let pairs = vec![(1.0, 1.0); 10];
        assert!(matches!(
            cohen_kappa(&pairs, KappaWeighting::Quadratic),
            Err(Undefined::NoVariation { .. })
        ));
    }

    #[test]
    fn kappa_of_two_constant_different_raters_is_zero() {
        // p_o = 0 and p_e = 0, so kappa = 0: no agreement beyond chance.
        let pairs = vec![(1.0, 2.0); 10];
        assert_eq!(cohen_kappa(&pairs, KappaWeighting::Unweighted), Ok(0.0));
    }

    // shipcard's own test: a textbook 2 x 2 table.
    #[test]
    fn kappa_textbook_two_by_two() {
        // p_o = 0.7, p_e = 0.5 * 0.6 + 0.5 * 0.4 = 0.5, kappa = 0.4.
        let table = vec![vec![20.0, 5.0], vec![10.0, 15.0]];
        let k = cohen_kappa_table(&table, &[0.0, 1.0], KappaWeighting::Unweighted).unwrap();
        assert!((k - 0.4).abs() < 1e-12, "{k}");
    }
}
