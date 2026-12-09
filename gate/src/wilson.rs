// Vendored code. Source: the author's fair-eval-runner crate (a private repository), file
// src/stats.rs, at commit 72b48814b9093ad0e8f85214b34d76f164092507.
// License: MIT OR Apache-2.0, copyright Nnaemeka Egbuhuzor; used here under MIT.
// Copied without changes: `Z_95`, `Interval`, `wilson`, `wilson_counts`, their doc comments,
// and the two Wilson tests. The module comment is shipcard's own.

//! Wilson score interval for a proportion. It stays inside [0, 1] and does not collapse to
//! zero width at 0 or 1, which matters because a sound workflow often has zero observed
//! failures on a criterion.

use serde::{Deserialize, Serialize};

/// Two-sided 95% normal quantile.
pub const Z_95: f64 = 1.959_963_984_540_054;

/// A closed interval.
#[derive(Debug, Clone, Copy, PartialEq, Serialize, Deserialize)]
pub struct Interval {
    /// Lower bound.
    pub low: f64,
    /// Upper bound.
    pub high: f64,
}

/// Wilson score interval for proportion `p` from `n` samples. `n` may be a
/// non-integer effective sample size. Returns `None` when `n <= 0` or `p`
/// is outside [0, 1].
pub fn wilson(p: f64, n: f64, z: f64) -> Option<Interval> {
    if n <= 0.0 || !(0.0..=1.0).contains(&p) || !n.is_finite() {
        return None;
    }
    let z2 = z * z;
    let denom = 1.0 + z2 / n;
    let center = (p + z2 / (2.0 * n)) / denom;
    let half = z * (p * (1.0 - p) / n + z2 / (4.0 * n * n)).sqrt() / denom;
    Some(Interval {
        low: (center - half).max(0.0),
        high: (center + half).min(1.0),
    })
}

/// 95% Wilson interval from a count of successes.
pub fn wilson_counts(successes: f64, n: f64) -> Option<Interval> {
    if n <= 0.0 {
        return None;
    }
    wilson(successes / n, n, Z_95)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn close(a: f64, b: f64) -> bool {
        (a - b).abs() < 1e-4
    }

    #[test]
    fn wilson_known_values() {
        // 0 of 10: [0, z^2 / (n + z^2)].
        let iv = wilson_counts(0.0, 10.0).expect("defined");
        assert!(close(iv.low, 0.0) && close(iv.high, 0.2775), "{iv:?}");
        // 5 of 10.
        let iv = wilson_counts(5.0, 10.0).expect("defined");
        assert!(close(iv.low, 0.2366) && close(iv.high, 0.7634), "{iv:?}");
        // 10 of 10 mirrors 0 of 10.
        let iv = wilson_counts(10.0, 10.0).expect("defined");
        assert!(close(iv.low, 0.7225) && close(iv.high, 1.0), "{iv:?}");
        // 1 of 54.
        let iv = wilson_counts(1.0, 54.0).expect("defined");
        assert!(close(iv.low, 0.0033) && close(iv.high, 0.0978), "{iv:?}");
    }

    #[test]
    fn wilson_rejects_degenerate_inputs() {
        assert!(wilson(0.5, 0.0, Z_95).is_none());
        assert!(wilson(1.5, 10.0, Z_95).is_none());
        assert!(wilson_counts(0.0, 0.0).is_none());
    }
}
