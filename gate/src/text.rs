//! Tokens the gate reads out of a sentence's text: dollar amounts, percentages, ISO dates,
//! and known names. The brief's declared `numbers` and `people` are reconciled against them,
//! so a sentence cannot state a figure or a name it did not declare.
//!
//! Scope (stated on the card): `$1,250`, `$730M`, `$51.4B`, `$2.1 billion`, `-$1.2B`;
//! `5.3%` with an optional `up`/`down` or sign before it; `YYYY-MM-DD` dates. Counts, years,
//! and numbers written in words are not read.

/// A dollar amount as written.
#[derive(Debug, Clone, PartialEq)]
pub struct Money {
    pub raw: String,
    pub value: f64,
    /// The rounding step the text implies (`$51.4B` is to the nearest $0.1B).
    pub step: f64,
}

/// A percentage as written. `value` is signed when a sign or `up`/`down` says so.
#[derive(Debug, Clone, PartialEq)]
pub struct Percent {
    pub raw: String,
    pub value: f64,
    pub signed: bool,
    pub step: f64,
}

fn number_at(chars: &[char], start: usize) -> Option<(f64, usize, usize)> {
    // Returns (value, decimals, end index) for digits with optional commas and one dot.
    let mut i = start;
    let mut s = String::new();
    let mut decimals = 0usize;
    let mut seen_dot = false;
    while i < chars.len() {
        let c = chars[i];
        if c.is_ascii_digit() {
            s.push(c);
            if seen_dot {
                decimals += 1;
            }
        } else if c == ',' && !seen_dot && i + 1 < chars.len() && chars[i + 1].is_ascii_digit() {
            // thousands separator
        } else if c == '.' && !seen_dot && i + 1 < chars.len() && chars[i + 1].is_ascii_digit() {
            seen_dot = true;
            s.push('.');
        } else {
            break;
        }
        i += 1;
    }
    if s.is_empty() {
        return None;
    }
    s.parse::<f64>().ok().map(|v| (v, decimals, i))
}

fn word_after(chars: &[char], mut i: usize) -> (String, usize) {
    while i < chars.len() && chars[i] == ' ' {
        i += 1;
    }
    let start = i;
    while i < chars.len() && chars[i].is_ascii_alphabetic() {
        i += 1;
    }
    (chars[start..i].iter().collect::<String>().to_lowercase(), i)
}

fn word_before(chars: &[char], end: usize) -> String {
    let mut i = end;
    while i > 0 && chars[i - 1] == ' ' {
        i -= 1;
    }
    let stop = i;
    while i > 0 && chars[i - 1].is_ascii_alphabetic() {
        i -= 1;
    }
    chars[i..stop].iter().collect::<String>().to_lowercase()
}

/// Every dollar amount in `text`.
pub fn money(text: &str) -> Vec<Money> {
    let chars: Vec<char> = text.chars().collect();
    let mut out = Vec::new();
    let mut i = 0;
    while i < chars.len() {
        if chars[i] != '$' {
            i += 1;
            continue;
        }
        let neg = i > 0 && chars[i - 1] == '-';
        let Some((v, decimals, mut end)) = number_at(&chars, i + 1) else {
            i += 1;
            continue;
        };
        let mut mult = 1.0;
        if end < chars.len() && matches!(chars[end], 'B' | 'M' | 'K') {
            let after = chars.get(end + 1).copied().unwrap_or(' ');
            if !after.is_ascii_alphanumeric() {
                mult = match chars[end] {
                    'B' => 1e9,
                    'M' => 1e6,
                    _ => 1e3,
                };
                end += 1;
            }
        } else {
            let (w, wend) = word_after(&chars, end);
            let m = match w.as_str() {
                "billion" | "bn" => 1e9,
                "million" | "mn" => 1e6,
                "thousand" => 1e3,
                _ => 1.0,
            };
            if m > 1.0 {
                mult = m;
                end = wend;
            }
        }
        let start = if neg { i - 1 } else { i };
        let sign = if neg { -1.0 } else { 1.0 };
        out.push(Money {
            raw: chars[start..end].iter().collect(),
            value: sign * v * mult,
            step: mult * 10f64.powi(-(decimals as i32)),
        });
        i = end;
    }
    out
}

/// Every percentage in `text`.
pub fn percents(text: &str) -> Vec<Percent> {
    let chars: Vec<char> = text.chars().collect();
    let mut out = Vec::new();
    for (pct_at, &c) in chars.iter().enumerate() {
        if c != '%' {
            continue;
        }
        let mut i = pct_at;
        while i > 0 && (chars[i - 1].is_ascii_digit() || chars[i - 1] == '.') {
            i -= 1;
        }
        if i == pct_at {
            continue;
        }
        let Some((v, decimals, end)) = number_at(&chars, i) else {
            continue;
        };
        if end != pct_at {
            continue;
        }
        let (mut value, mut signed, mut start) = (v, false, i);
        if i > 0 && (chars[i - 1] == '-' || chars[i - 1] == '+') {
            signed = true;
            start = i - 1;
            if chars[i - 1] == '-' {
                value = -v;
            }
        } else {
            match word_before(&chars, i).as_str() {
                "down" | "fell" | "decreased" | "declined" | "lower" => {
                    signed = true;
                    value = -v;
                }
                "up" | "rose" | "increased" | "grew" | "higher" => signed = true,
                _ => {}
            }
        }
        out.push(Percent {
            raw: chars[start..=pct_at].iter().collect(),
            value,
            signed,
            step: 10f64.powi(-(decimals as i32)),
        });
    }
    out
}

/// Every `YYYY-MM-DD` date in `text`.
pub fn iso_dates(text: &str) -> Vec<String> {
    let b = text.as_bytes();
    let mut out = Vec::new();
    let shape = |w: &[u8]| {
        w.len() == 10
            && w.iter().enumerate().all(|(j, &c)| match j {
                4 | 7 => c == b'-',
                _ => c.is_ascii_digit(),
            })
    };
    let mut i = 0;
    while i + 10 <= b.len() {
        let before_ok = i == 0 || !b[i - 1].is_ascii_alphanumeric();
        let after_ok = i + 10 == b.len() || !b[i + 10].is_ascii_alphanumeric();
        if before_ok && after_ok && shape(&b[i..i + 10]) {
            out.push(text[i..i + 10].to_string());
            i += 10;
        } else {
            i += 1;
        }
    }
    out
}

/// True when `name` appears in `text` with no letter or digit on either side.
pub fn contains_name(text: &str, name: &str) -> bool {
    if name.is_empty() {
        return false;
    }
    let mut from = 0;
    while let Some(pos) = text[from..].find(name) {
        let at = from + pos;
        let end = at + name.len();
        let before_ok = text[..at]
            .chars()
            .next_back()
            .is_none_or(|c| !c.is_alphanumeric());
        let after_ok = text[end..]
            .chars()
            .next()
            .is_none_or(|c| !c.is_alphanumeric());
        if before_ok && after_ok {
            return true;
        }
        from = at + name.len().max(1);
    }
    false
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn reads_dollar_amounts_with_their_rounding_step() {
        let m =
            money("Revenue was $51.4B, up from -$1.2B and $730M; a fee of $1,250 or $2.1 billion.");
        let got: Vec<(f64, f64)> = m.iter().map(|x| (x.value, x.step)).collect();
        let want = [
            (51.4e9, 1e8),
            (-1.2e9, 1e8),
            (730e6, 1e6),
            (1250.0, 1.0),
            (2.1e9, 1e8),
        ];
        assert_eq!(got.len(), want.len(), "{m:?}");
        for ((v, s), (wv, ws)) in got.iter().zip(want) {
            assert!((v - wv).abs() < 1e-3 * wv.abs().max(1.0), "{v} vs {wv}");
            assert!((s - ws).abs() < 1e-9 * ws, "{s} vs {ws}");
        }
    }

    #[test]
    fn reads_signed_and_unsigned_percentages() {
        let p = percents("Revenue was down 5.3% while margin rose 2% and share is 40%.");
        assert_eq!(p.len(), 3);
        assert_eq!((p[0].value, p[0].signed), (-5.3, true));
        assert_eq!((p[1].value, p[1].signed), (2.0, true));
        assert_eq!((p[2].value, p[2].signed), (40.0, false));
        assert!((p[0].step - 0.1).abs() < 1e-12);
    }

    #[test]
    fn reads_iso_dates_only() {
        assert_eq!(
            iso_dates("Filed 2024-03-05 (Item 5.02), not 2024-3-5 or 12024-03-05x."),
            vec!["2024-03-05".to_string()]
        );
    }

    #[test]
    fn names_match_on_boundaries() {
        assert!(contains_name(
            "Meet CFO-08 (SYNTHETIC) today.",
            "CFO-08 (SYNTHETIC)"
        ));
        assert!(!contains_name(
            "Meet CFO-108 (SYNTHETIC).",
            "CFO-08 (SYNTHETIC)"
        ));
        assert!(contains_name("Ada Old left.", "Ada Old"));
        assert!(!contains_name("Adam Oldfield left.", "Ada Old"));
    }
}
