//! UTC instants in the one format the repository writes: `YYYY-MM-DDTHH:MM:SSZ`.
//! Parsed to seconds since 1970-01-01T00:00:00Z so comparisons never depend on string
//! layout. Anything else is an error, not a guess.

/// Days from 1970-01-01 to a proleptic Gregorian date (Howard Hinnant's algorithm).
fn days_from_civil(y: i64, m: i64, d: i64) -> i64 {
    let y = if m <= 2 { y - 1 } else { y };
    let era = if y >= 0 { y } else { y - 399 } / 400;
    let yoe = y - era * 400;
    let mp = (m + 9) % 12;
    let doy = (153 * mp + 2) / 5 + d - 1;
    let doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    era * 146_097 + doe - 719_468
}

fn days_in_month(y: i64, m: i64) -> i64 {
    match m {
        1 | 3 | 5 | 7 | 8 | 10 | 12 => 31,
        4 | 6 | 9 | 11 => 30,
        _ => {
            if (y % 4 == 0 && y % 100 != 0) || y % 400 == 0 {
                29
            } else {
                28
            }
        }
    }
}

fn field(s: &str, range: std::ops::Range<usize>) -> Result<i64, String> {
    let part = s.get(range).ok_or_else(|| format!("bad timestamp {s:?}"))?;
    if !part.bytes().all(|b| b.is_ascii_digit()) {
        return Err(format!("bad timestamp {s:?}"));
    }
    part.parse::<i64>()
        .map_err(|_| format!("bad timestamp {s:?}"))
}

/// Parse `YYYY-MM-DDTHH:MM:SSZ` to Unix seconds.
pub fn parse_z(s: &str) -> Result<i64, String> {
    let b = s.as_bytes();
    if b.len() != 20
        || b[4] != b'-'
        || b[7] != b'-'
        || b[10] != b'T'
        || b[13] != b':'
        || b[16] != b':'
        || b[19] != b'Z'
    {
        return Err(format!("bad timestamp {s:?}: want YYYY-MM-DDTHH:MM:SSZ"));
    }
    let (y, mo, d) = (field(s, 0..4)?, field(s, 5..7)?, field(s, 8..10)?);
    let (h, mi, se) = (field(s, 11..13)?, field(s, 14..16)?, field(s, 17..19)?);
    if !(1..=12).contains(&mo) || d < 1 || d > days_in_month(y, mo) || h > 23 || mi > 59 || se > 59
    {
        return Err(format!("bad timestamp {s:?}: field out of range"));
    }
    Ok(days_from_civil(y, mo, d) * 86_400 + h * 3_600 + mi * 60 + se)
}

/// The date part (`YYYY-MM-DD`) of a timestamp string.
pub fn date_part(s: &str) -> &str {
    s.get(0..10).unwrap_or(s)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn epoch_and_known_instants() {
        assert_eq!(parse_z("1970-01-01T00:00:00Z"), Ok(0));
        assert_eq!(parse_z("2000-03-01T00:00:00Z"), Ok(951_868_800));
        assert_eq!(parse_z("2025-10-16T15:00:00Z"), Ok(1_760_626_800));
    }

    #[test]
    fn ordering_matches_time() {
        let a = parse_z("2024-02-29T23:59:59Z").unwrap();
        let b = parse_z("2024-03-01T00:00:00Z").unwrap();
        assert_eq!(b - a, 1);
    }

    #[test]
    fn rejects_other_formats() {
        assert!(parse_z("2024-02-30T00:00:00Z").is_err());
        assert!(parse_z("2023-02-29T00:00:00Z").is_err());
        assert!(parse_z("2024-01-01 00:00:00Z").is_err());
        assert!(parse_z("2024-01-01T00:00:00+00:00").is_err());
        assert!(parse_z("2024-01-01").is_err());
        assert!(parse_z("2024-13-01T00:00:00Z").is_err());
    }
}
