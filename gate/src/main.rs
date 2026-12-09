//! shipcard-gate command line.
//!
//! ```text
//! shipcard-gate check --card C --index I --cases DIR|FILE.jsonl [--regressions DIR] --traces T --out O
//! shipcard-gate gate  --card C --index I --cases DIR [--regressions DIR] --judges J
//!                     --baseline T1 --candidate T2 --out-json J --out-md M --out-html H [--fail-on-block]
//! shipcard-gate card  --card C --out O [--check]
//! shipcard-gate kappa --csv F --a COLUMN --b COLUMN
//! ```
//!
//! Exit codes: 0 success; 1 verdict BLOCK with --fail-on-block, or a stale file with --check;
//! 2 bad input.

use std::collections::{BTreeMap, BTreeSet, HashMap};
use std::path::{Path, PathBuf};
use std::process::ExitCode;

use shipcard_gate::agreement::{cohen_kappa, KappaWeighting};
use shipcard_gate::checks::{check_trace, TraceResult};
use shipcard_gate::index::FactIndex;
use shipcard_gate::io::{load_cases, load_judges, read_jsonl, sha256_dir, sha256_file};
use shipcard_gate::model::{Card, Case, Trace};
use shipcard_gate::verdict::{decide, GateInputs, BLOCK};
use shipcard_gate::{card, render};

struct Args {
    values: HashMap<String, String>,
    flags: BTreeSet<String>,
}

impl Args {
    fn parse(raw: &[String]) -> Result<Self, String> {
        let mut values = HashMap::new();
        let mut flags = BTreeSet::new();
        let mut i = 0;
        while i < raw.len() {
            let a = &raw[i];
            let Some(name) = a.strip_prefix("--") else {
                return Err(format!("unexpected argument {a}"));
            };
            match raw.get(i + 1) {
                Some(v) if !v.starts_with("--") => {
                    values.insert(name.to_string(), v.clone());
                    i += 2;
                }
                _ => {
                    flags.insert(name.to_string());
                    i += 1;
                }
            }
        }
        Ok(Self { values, flags })
    }

    fn path(&self, name: &str) -> Result<PathBuf, String> {
        self.values
            .get(name)
            .map(PathBuf::from)
            .ok_or_else(|| format!("missing --{name}"))
    }

    fn opt_path(&self, name: &str) -> Option<PathBuf> {
        self.values.get(name).map(PathBuf::from)
    }

    fn get(&self, name: &str) -> Result<&str, String> {
        self.values
            .get(name)
            .map(String::as_str)
            .ok_or_else(|| format!("missing --{name}"))
    }

    fn flag(&self, name: &str) -> bool {
        self.flags.contains(name)
    }
}

fn cases_from(args: &Args) -> Result<Vec<Case>, String> {
    let p = args.path("cases")?;
    if p.is_dir() {
        load_cases(&p, args.opt_path("regressions").as_deref())
    } else {
        read_jsonl(&p)
    }
}

fn write(path: &Path, text: &str) -> Result<(), String> {
    if let Some(dir) = path.parent() {
        std::fs::create_dir_all(dir).map_err(|e| format!("mkdir {}: {e}", dir.display()))?;
    }
    std::fs::write(path, text).map_err(|e| format!("write {}: {e}", path.display()))
}

fn version_of(traces: &[Trace], path: &Path) -> Result<String, String> {
    let names: BTreeSet<&str> = traces.iter().map(|t| t.version.as_str()).collect();
    match names.len() {
        1 => Ok(names.into_iter().next().unwrap_or_default().to_string()),
        0 => Err(format!("{} has no traces", path.display())),
        _ => Err(format!("{} mixes versions {names:?}", path.display())),
    }
}

fn check_all(
    card: &Card,
    cases: &[Case],
    index: &FactIndex,
    traces: &[Trace],
) -> Result<Vec<TraceResult>, String> {
    let by_id: BTreeMap<&str, &Case> = cases.iter().map(|c| (c.case_id.as_str(), c)).collect();
    let mut out = Vec::with_capacity(traces.len());
    for t in traces {
        let case = by_id
            .get(t.case_id.as_str())
            .ok_or_else(|| format!("trace for unknown case {}", t.case_id))?;
        out.push(check_trace(case, t, index, &card.acceptance_criteria)?);
    }
    Ok(out)
}

fn cmd_check(args: &Args) -> Result<ExitCode, String> {
    let card = card::load(&args.path("card")?)?;
    let index = FactIndex::load(&args.path("index")?)?;
    let cases = cases_from(args)?;
    let tpath = args.path("traces")?;
    let traces: Vec<Trace> = read_jsonl(&tpath)?;
    let results = check_all(&card, &cases, &index, &traces)?;
    let mut text = String::new();
    for r in &results {
        text.push_str(&serde_json::to_string(r).map_err(|e| e.to_string())?);
        text.push('\n');
    }
    write(&args.path("out")?, &text)?;
    let failing = results.iter().filter(|r| !r.failures.is_empty()).count();
    println!(
        "checked {} traces against {} facts: {} with at least one finding",
        results.len(),
        index.len(),
        failing
    );
    Ok(ExitCode::SUCCESS)
}

fn cmd_gate(args: &Args) -> Result<ExitCode, String> {
    let card_path = args.path("card")?;
    let card = card::load(&card_path)?;
    let index_path = args.path("index")?;
    let index = FactIndex::load(&index_path)?;
    let cases = cases_from(args)?;
    let bpath = args.path("baseline")?;
    let cpath = args.path("candidate")?;
    let btraces: Vec<Trace> = read_jsonl(&bpath)?;
    let ctraces: Vec<Trace> = read_jsonl(&cpath)?;
    let bname = version_of(&btraces, &bpath)?;
    let cname = version_of(&ctraces, &cpath)?;
    let judges_path = args.path("judges")?;
    let judges = load_judges(&judges_path)?;
    let bres = check_all(&card, &cases, &index, &btraces)?;
    let cres = check_all(&card, &cases, &index, &ctraces)?;

    let mut inputs = BTreeMap::new();
    inputs.insert("card".to_string(), sha256_file(&card_path)?);
    inputs.insert("fact_index".to_string(), sha256_file(&index_path)?);
    inputs.insert(format!("traces_{bname}"), sha256_file(&bpath)?);
    inputs.insert(format!("traces_{cname}"), sha256_file(&cpath)?);
    inputs.insert("judges".to_string(), sha256_file(&judges_path)?);
    let cases_path = args.path("cases")?;
    if cases_path.is_dir() {
        inputs.insert("cases".to_string(), sha256_dir(&cases_path, "json")?);
        if let Some(r) = args.opt_path("regressions") {
            inputs.insert("regressions".to_string(), sha256_dir(&r, "jsonl")?);
        }
    } else {
        inputs.insert("cases".to_string(), sha256_file(&cases_path)?);
    }

    let report = decide(&GateInputs {
        card: &card,
        cases: &cases,
        index: &index,
        baseline_name: &bname,
        candidate_name: &cname,
        baseline_traces: &btraces,
        candidate_traces: &ctraces,
        baseline: &bres,
        candidate: &cres,
        judges: &judges,
        inputs,
    })?;
    let json = serde_json::to_string_pretty(&report).map_err(|e| e.to_string())? + "\n";
    write(&args.path("out-json")?, &json)?;
    write(&args.path("out-md")?, &render::markdown(&report))?;
    write(&args.path("out-html")?, &render::html(&report))?;
    println!(
        "verdict {}: {} vs {}, {} cases, {} newly failing, {} newly fixed",
        report.verdict,
        cname,
        bname,
        report.cases,
        report.newly_failing.len(),
        report.newly_fixed.len()
    );
    if args.flag("fail-on-block") && report.verdict == BLOCK {
        return Ok(ExitCode::from(1));
    }
    Ok(ExitCode::SUCCESS)
}

fn cmd_card(args: &Args) -> Result<ExitCode, String> {
    let card = card::load(&args.path("card")?)?;
    let text = card::markdown(&card);
    let out = args.path("out")?;
    if args.flag("check") {
        let have = std::fs::read_to_string(&out).unwrap_or_default();
        if have != text {
            eprintln!("{} is stale; run make card", out.display());
            return Ok(ExitCode::from(1));
        }
        println!("{} is current", out.display());
        return Ok(ExitCode::SUCCESS);
    }
    write(&out, &text)?;
    println!("wrote {}", out.display());
    Ok(ExitCode::SUCCESS)
}

fn label_value(s: &str) -> Option<f64> {
    match s.trim().to_ascii_lowercase().as_str() {
        "" => None,
        "yes" | "y" | "true" | "pass" => Some(1.0),
        "no" | "n" | "false" | "fail" => Some(0.0),
        other => other.parse::<f64>().ok(),
    }
}

fn cmd_kappa(args: &Args) -> Result<ExitCode, String> {
    let path = args.path("csv")?;
    let text =
        std::fs::read_to_string(&path).map_err(|e| format!("read {}: {e}", path.display()))?;
    let mut lines = text
        .lines()
        .filter(|l| !l.trim().is_empty() && !l.starts_with('#'));
    let header: Vec<&str> = lines
        .next()
        .ok_or("empty file")?
        .split(',')
        .map(str::trim)
        .collect();
    let col = |name: &str| {
        header
            .iter()
            .position(|h| *h == name)
            .ok_or_else(|| format!("no column {name}"))
    };
    let (ia, ib) = (col(args.get("a")?)?, col(args.get("b")?)?);
    let mut pairs = Vec::new();
    for line in lines {
        let cells: Vec<&str> = line.split(',').collect();
        let a = cells.get(ia).and_then(|c| label_value(c));
        let b = cells.get(ib).and_then(|c| label_value(c));
        if let (Some(a), Some(b)) = (a, b) {
            pairs.push((a, b));
        }
    }
    if pairs.is_empty() {
        println!(
            "pending human labels: 0 labeled pairs in {}",
            path.display()
        );
        return Ok(ExitCode::SUCCESS);
    }
    match cohen_kappa(&pairs, KappaWeighting::Unweighted) {
        Ok(k) => println!(
            "Cohen's kappa ({}) = {k:.3} over {} pairs",
            KappaWeighting::Unweighted.label(),
            pairs.len()
        ),
        Err(e) => println!("Cohen's kappa undefined over {} pairs: {e}", pairs.len()),
    }
    Ok(ExitCode::SUCCESS)
}

fn main() -> ExitCode {
    let raw: Vec<String> = std::env::args().skip(1).collect();
    let Some((cmd, rest)) = raw.split_first() else {
        eprintln!("usage: shipcard-gate <check|gate|card|kappa> [--options]");
        return ExitCode::from(2);
    };
    let run = Args::parse(rest).and_then(|args| match cmd.as_str() {
        "check" => cmd_check(&args),
        "gate" => cmd_gate(&args),
        "card" => cmd_card(&args),
        "kappa" => cmd_kappa(&args),
        other => Err(format!("unknown command {other}")),
    });
    match run {
        Ok(code) => code,
        Err(e) => {
            eprintln!("shipcard-gate: {e}");
            ExitCode::from(2)
        }
    }
}
