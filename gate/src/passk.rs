// Vendored code. Source: the author's ledgerbench crate (a private repository), file
// src/metrics.rs, at commit b3e0f6c7bf1d0d967b2b9dcc12b096f421639614.
// License: MIT OR Apache-2.0, copyright Nnaemeka Egbuhuzor; used here under MIT.
// Copied without changes: `binomial`, `pass_hat_k`, `suite_pass_hat_k`, and their doc
// comments. The module comment and the tests at the bottom are shipcard's own.

//! pass^k (Yao et al., 2024): the probability that `k` trials drawn without replacement
//! from the `n` are all successful, `C(c, k) / C(n, k)` for one case, averaged over cases.
//! With `n = k` reruns per case it is the share of cases that pass every rerun.

/// Binomial coefficient `C(n, k)`, or `None` on overflow.
pub fn binomial(n: u64, k: u64) -> Option<u128> {
    if k > n {
        return Some(0);
    }
    let k = k.min(n - k);
    let mut acc: u128 = 1;
    for i in 0..k {
        acc = acc.checked_mul(u128::from(n - i))? / u128::from(i + 1);
    }
    Some(acc)
}

/// Unbiased pass^k estimate for one task: `C(c, k) / C(n, k)`. Returns `None`
/// when `k` is 0, `k > n`, or `c > n`.
pub fn pass_hat_k(n: usize, c: usize, k: usize) -> Option<f64> {
    if k == 0 || k > n || c > n {
        return None;
    }
    if c < k {
        return Some(0.0);
    }
    let mut ratio = 1.0f64;
    for i in 0..k {
        ratio *= (c - i) as f64 / (n - i) as f64;
    }
    Some(ratio)
}

/// Mean of [`pass_hat_k`] over tasks given `(n, c)` pairs.
pub fn suite_pass_hat_k(counts: &[(usize, usize)], k: usize) -> Option<f64> {
    if counts.is_empty() {
        return None;
    }
    let mut total = 0.0;
    for &(n, c) in counts {
        total += pass_hat_k(n, c, k)?;
    }
    Some(total / counts.len() as f64)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn eighty_percent_passes_five_reruns_about_a_third_of_the_time() {
        // The card's arithmetic note: 0.8^5 = 0.32768.
        let p = 0.8f64.powi(5);
        assert!((p - 0.32768).abs() < 1e-12);
        // Same number from the estimator in the limit of many trials: C(800, 5) / C(1000, 5)
        // is close to 0.8^5 (sampling without replacement), and exact for one case at n = k.
        let est = pass_hat_k(1000, 800, 5).unwrap();
        assert!((est - p).abs() < 0.002, "{est}");
    }

    #[test]
    fn pass_hat_k_at_n_equals_k_is_all_or_nothing() {
        assert_eq!(pass_hat_k(5, 5, 5), Some(1.0));
        assert_eq!(pass_hat_k(5, 4, 5), Some(0.0));
        assert_eq!(pass_hat_k(5, 0, 5), Some(0.0));
        assert_eq!(
            suite_pass_hat_k(&[(5, 5), (5, 4), (5, 5), (5, 5)], 5),
            Some(0.75)
        );
    }

    #[test]
    fn pass_hat_1_is_the_mean_success_rate() {
        let v = suite_pass_hat_k(&[(5, 4), (5, 2)], 1).unwrap();
        assert!((v - 0.6).abs() < 1e-12);
    }

    #[test]
    fn degenerate_inputs() {
        assert_eq!(pass_hat_k(5, 3, 0), None);
        assert_eq!(pass_hat_k(5, 6, 1), None);
        assert_eq!(pass_hat_k(4, 4, 5), None);
        assert_eq!(suite_pass_hat_k(&[], 5), None);
        assert_eq!(binomial(5, 2), Some(10));
        assert_eq!(binomial(2, 5), Some(0));
    }
}
