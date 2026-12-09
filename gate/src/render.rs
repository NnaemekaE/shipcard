//! The release card in Markdown (pull-request comment) and HTML (one printable page, no
//! external assets). Both carry the same content: honesty labels first, the verdict in plain
//! words, the criteria with intervals over cases, the planted regression side by side, the
//! case diff, the sign-off strip, the rollback rule, and links to the attached documents.

use std::fmt::Write as _;

use crate::verdict::{class_words, CaseDiff, CriterionRow, GateReport, Metric};

/// Where the rendered file sits relative to the repository and the JSON card, for links.
#[derive(Debug, Clone)]
pub struct Links {
    /// Prefix from the rendered file's folder to the repository root, for example `../`.
    pub root: String,
    /// Link from the rendered file to the JSON card.
    pub json: String,
}

impl Default for Links {
    fn default() -> Self {
        Self {
            root: "../".into(),
            json: "card.json".into(),
        }
    }
}

const ATTACHED: [(&str, &str); 5] = [
    (
        "Standard v0.1 (the five sign-off stages)",
        "STANDARD_v0.1.md",
    ),
    ("Workflow card", "workflows/exec_prep/CARD.md"),
    (
        "ADR 001: blocking versus advisory checks",
        "docs/adr/001-blocking-vs-advisory.md",
    ),
    (
        "ADR 002: k and the thresholds",
        "docs/adr/002-k-and-thresholds.md",
    ),
    (
        "RESULTS.md: git SHA, seeds, timestamp, command",
        "RESULTS.md",
    ),
];
const PR_SCREENSHOT: &str = "Blocked pull-request screenshot: pending. The action in .github/actions/shipcard has not run on a hosted pull request yet.";

pub fn esc(s: &str) -> String {
    let mut out = String::with_capacity(s.len());
    for ch in s.chars() {
        match ch {
            '&' => out.push_str("&amp;"),
            '<' => out.push_str("&lt;"),
            '>' => out.push_str("&gt;"),
            '"' => out.push_str("&quot;"),
            '\'' => out.push_str("&#39;"),
            _ => out.push(ch),
        }
    }
    out
}

fn md_cell(s: &str) -> String {
    s.replace('|', "\\|").replace('\n', " ")
}

/// `2024-06-04T15:00:00Z` as `2024-06-04 15:00 UTC`.
fn when(ts: &str) -> String {
    match (ts.get(..10), ts.get(11..16)) {
        (Some(d), Some(hm)) => format!("{d} {hm} UTC"),
        _ => ts.to_string(),
    }
}

fn day(ts: &str) -> &str {
    ts.get(..10).unwrap_or(ts)
}

pub fn fmt_metric(m: &Option<Metric>) -> String {
    match m {
        None => "n/a".into(),
        Some(m) => match m.ci {
            Some(ci) => format!(
                "{:.3} [{:.2}, {:.2}], n = {}",
                m.value, ci.low, ci.high, m.cases
            ),
            None => format!("{:.3}, n = {}", m.value, m.cases),
        },
    }
}

fn pass1(c: &CriterionRow) -> String {
    match (&c.candidate, c.metric.as_str()) {
        (Some(m), x) if x.starts_with("pass^") => format!("{:.3}", m.pass_hat_1),
        _ => "n/a".into(),
    }
}

fn threshold(c: &CriterionRow) -> String {
    c.threshold.map_or("n/a".into(), |t| format!("{t:.2}"))
}

fn kind(c: &CriterionRow) -> &'static str {
    if c.blocking {
        "blocking"
    } else {
        "advisory"
    }
}

fn human_cell(c: &CriterionRow) -> String {
    if c.status == "PENDING" {
        "pending human labels".into()
    } else {
        c.status.clone()
    }
}

fn banner(r: &GateReport) -> Vec<String> {
    let order = [
        ("briefs", "Briefs"),
        ("gate_numbers", "Gate numbers"),
        ("executives", "Executive names, roles, and successions"),
        ("facts", "Facts"),
        ("imported_cases", "IMPORTED"),
        ("fixture_cases", "FIXTURE"),
        ("candidate", "Candidate"),
        ("standard", "Status"),
        ("claim", "Claim"),
    ];
    order
        .iter()
        .filter_map(|(k, name)| r.labels.get(*k).map(|v| format!("{name}: {v}.")))
        .collect()
}

fn version_line(r: &GateReport) -> String {
    format!(
        "{} ({}) against {} ({}); {} cases, of which {} come from the dismissal loop; k = {} reruns each",
        r.candidate.name,
        r.candidate.label,
        r.baseline.name,
        r.baseline.label,
        r.cases,
        r.regression_cases,
        r.k
    )
}

fn models_line(r: &GateReport) -> String {
    let m = |v: &crate::verdict::VersionInfo| {
        let model = v.model.clone().unwrap_or_else(|| "none".into());
        if v.sources.iter().all(|s| s == "reference") {
            format!("{}: model {model} (pending run)", v.name)
        } else {
            format!("{}: model {model}", v.name)
        }
    };
    format!("{}; {}", m(&r.baseline), m(&r.candidate))
}

fn diff_line(d: &CaseDiff) -> String {
    let why: std::collections::BTreeSet<&str> =
        d.candidate_classes.iter().map(|c| class_words(c)).collect();
    let why: Vec<&str> = why.into_iter().collect();
    format!(
        "{} ({}): {} {}/{} reruns, then {} {}/{}; {}",
        d.case_id,
        d.trap,
        d.baseline_status,
        d.baseline_passes,
        d.runs,
        d.candidate_status,
        d.candidate_passes,
        d.runs,
        if why.is_empty() {
            "no blocking class named".to_string()
        } else {
            why.join("; ")
        }
    )
}

fn pass_k_sentence(r: &GateReport) -> String {
    format!(
        "pass^k is the share of cases that pass all k = {} reruns; pass^1 is the share of single runs that pass. A check that passes {:.0}% of runs passes all {} reruns about a third of the time ({}^{} = {:.5}), which is why reliability belongs on the card.",
        r.k,
        r.pass_k_note.p * 100.0,
        r.pass_k_note.k,
        r.pass_k_note.p,
        r.pass_k_note.k,
        r.pass_k_note.value
    )
}

fn evidence_sentence(r: &GateReport) -> Option<String> {
    let t = r.top_regression.as_ref()?;
    let e = t.evidence.as_ref()?;
    Some(format!(
        "{} names {} as {}. At the as-of time ({}) the record shows {} in that seat: the change is dated {} and became public on {}, after the weekly roster job had already covered that date, so {}'s roster never picked it up.",
        r.candidate.name,
        e.cited_person.clone().unwrap_or_default(),
        e.role.clone().unwrap_or_default(),
        when(&t.as_of),
        e.current_person.clone().unwrap_or_default(),
        e.change_event_date.clone().unwrap_or_default(),
        day(&e.change_public_at),
        r.candidate.name
    ))
}

const SOURCE_NOTE: &str = "The dates and the link come from a real SEC Item 5.02 filing used only for its dates. The seat, the role, and the names are SYNTHETIC, and the filing does not describe this change.";
const ILLUSTRATIVE: &str = "\"Reads better\" is ILLUSTRATIVE: no reader has rated these briefs.";
const STATUS_KEY: &str = "PASS: every rerun passes the blocking checks. FAIL: no rerun does. FLAKY: some reruns do and some do not.";

pub fn markdown(r: &GateReport, links: &Links) -> String {
    let mut s = String::new();
    let root = &links.root;
    let _ = writeln!(s, "## Release card: {} ({})", r.title, r.workflow);
    let _ = writeln!(s);
    for line in banner(r) {
        let _ = writeln!(s, "> {line}");
        let _ = writeln!(s, ">");
    }
    let _ = writeln!(s);
    let _ = writeln!(s, "### Verdict: **{}**", r.verdict);
    let _ = writeln!(s);
    let _ = writeln!(s, "{}", r.summary);
    let _ = writeln!(s);
    let _ = writeln!(s, "{}. {}.", version_line(r), models_line(r));
    let _ = writeln!(s);
    for b in &r.block_reasons {
        let _ = writeln!(s, "- Blocks: {b}");
    }
    for c in &r.caveats {
        let _ = writeln!(s, "- Caveat (needs a written acceptance): {c}");
    }
    let _ = writeln!(s);
    let _ = writeln!(
        s,
        "| id | criterion | flag | threshold | {b} | {c} | {c} pass^1 | status |",
        b = r.baseline.name,
        c = r.candidate.name
    );
    let _ = writeln!(s, "|---|---|---|---|---|---|---|---|");
    for c in &r.criteria {
        let _ = writeln!(
            s,
            "| {} | {} ({}) | {} | {} | {} | {} | {} | {} |",
            c.id,
            md_cell(&c.name),
            c.metric,
            kind(c),
            threshold(c),
            fmt_metric(&c.baseline),
            fmt_metric(&c.candidate),
            pass1(c),
            c.status
        );
    }
    for c in &r.human {
        let _ = writeln!(
            s,
            "| {} | {} (human read-through) | {} | n/a | {} | {} | n/a | {} |",
            c.id,
            md_cell(&c.name),
            kind(c),
            human_cell(c),
            human_cell(c),
            c.status
        );
    }
    for j in &r.judges {
        let _ = writeln!(
            s,
            "| {} | {} (judge) | advisory | kappa CI low at least the floor | {} | {} | n/a | {} |",
            j.id,
            md_cell(&j.name),
            j.result,
            j.result,
            md_cell(&j.badge)
        );
    }
    let _ = writeln!(s);
    let _ = writeln!(
        s,
        "Values: pass^{} (pass rate for advisory checks) with a 95% Wilson interval over cases; n is the number of cases, since the k reruns of one case are not independent.",
        r.k
    );
    let _ = writeln!(s);
    if let Some(t) = &r.top_regression {
        let _ = writeln!(s, "### Top regression (planted): {}", t.case_id);
        let _ = writeln!(s);
        let _ = writeln!(
            s,
            "Account {}, meeting with the {} at {}.",
            t.account,
            t.meeting_role,
            when(&t.as_of)
        );
        let _ = writeln!(s);
        let _ = writeln!(
            s,
            "| {} ({}): template output, excerpt | {}: template output, excerpt |",
            r.baseline.name, r.baseline.label, r.candidate.name
        );
        let _ = writeln!(s, "|---|---|");
        let n = t.baseline_sentences.len().max(t.candidate_sentences.len());
        for i in 0..n {
            let a = t
                .baseline_sentences
                .get(i)
                .map(String::as_str)
                .unwrap_or("");
            let b = t.candidate_sentences.get(i).map_or(String::new(), |x| {
                if t.candidate_flagged.contains(&i) {
                    format!("**[fails {}]** {x}", t.failure.class)
                } else {
                    x.clone()
                }
            });
            let _ = writeln!(s, "| {} | {} |", md_cell(a), md_cell(&b));
        }
        let _ = writeln!(s);
        match evidence_sentence(r) {
            Some(e) => {
                let _ = writeln!(s, "What the gate found: {e}");
            }
            None => {
                let _ = writeln!(
                    s,
                    "What the gate found ({}): {}",
                    t.failure.class,
                    class_words(&t.failure.class)
                );
            }
        }
        if let Some(url) = t.evidence.as_ref().and_then(|e| e.source_url.clone()) {
            let _ = writeln!(s);
            let _ = writeln!(s, "Filing: {url}. {SOURCE_NOTE}");
        }
        let _ = writeln!(s);
        let _ = writeln!(s, "{ILLUSTRATIVE}");
        let _ = writeln!(s);
    }
    let _ = writeln!(
        s,
        "### Case diff: {} newly failing, {} newly fixed, {} failing under both",
        r.newly_failing.len(),
        r.newly_fixed.len(),
        r.still_failing.len()
    );
    let _ = writeln!(s);
    let _ = writeln!(
        s,
        "| set | cases | {} PASS | {} PASS | newly failing | newly fixed | FIXTURE cases |",
        r.baseline.name, r.candidate.name
    );
    let _ = writeln!(s, "|---|---|---|---|---|---|---|");
    for x in &r.split {
        let _ = writeln!(
            s,
            "| {} | {} | {} | {} | {} | {} | {} |",
            x.name,
            x.cases,
            x.baseline_pass,
            x.candidate_pass,
            x.newly_failing,
            x.newly_fixed,
            x.fixture_cases
        );
    }
    let _ = writeln!(s);
    for d in r.newly_failing.iter().take(12) {
        let _ = writeln!(s, "- newly failing: {}", diff_line(d));
    }
    if r.newly_failing.len() > 12 {
        let _ = writeln!(
            s,
            "- and {} more in the [JSON card]({})",
            r.newly_failing.len() - 12,
            links.json
        );
    }
    for d in r.newly_fixed.iter().take(6) {
        let _ = writeln!(s, "- newly fixed: {}", diff_line(d));
    }
    let _ = writeln!(s);
    let _ = writeln!(
        s,
        "| trap (DRAFT v0.1) | cases | {} PASS | {} PASS | {} FLAKY | {} FAIL |",
        r.baseline.name, r.candidate.name, r.candidate.name, r.candidate.name
    );
    let _ = writeln!(s, "|---|---|---|---|---|---|");
    for t in &r.per_trap {
        let _ = writeln!(
            s,
            "| {} | {} | {} | {} | {} | {} |",
            t.trap, t.cases, t.baseline_pass, t.candidate_pass, t.candidate_flaky, t.candidate_fail
        );
    }
    let _ = writeln!(s);
    let _ = writeln!(s, "{STATUS_KEY}");
    let _ = writeln!(s);
    let _ = writeln!(s, "### Reliability");
    let _ = writeln!(s);
    let _ = writeln!(s, "{}", pass_k_sentence(r));
    let _ = writeln!(s);
    let _ = writeln!(s, "### Dismissal loop (SYNTHETIC)");
    let _ = writeln!(s);
    let _ = writeln!(
        s,
        "Regression queue: {} cases exported from wrong-fact and stale dismissals in the SYNTHETIC seller-event stream. Repeat errors (the case fails again in its original error class): {} {} of {}, {} {} of {}.",
        r.regressions.queue,
        r.baseline.name,
        r.regressions.baseline_repeats,
        r.regressions.classed,
        r.candidate.name,
        r.regressions.candidate_repeats,
        r.regressions.classed
    );
    let _ = writeln!(s);
    let _ = writeln!(s, "### Sign-off and rollback");
    let _ = writeln!(s);
    let _ = writeln!(s, "| stage | signs | status |");
    let _ = writeln!(s, "|---|---|---|");
    for g in &r.signoff {
        let _ = writeln!(s, "| {} | {} | {} |", g.stage, g.by.join(", "), g.status);
    }
    let _ = writeln!(s);
    let _ = writeln!(s, "Rollback: {}", r.rollback);
    let _ = writeln!(s);
    let _ = writeln!(s, "### Known limits for deployers");
    let _ = writeln!(s);
    for l in &r.known_limits {
        let _ = writeln!(s, "- {l}");
    }
    let _ = writeln!(s);
    let _ = writeln!(s, "### Attached");
    let _ = writeln!(s);
    for (name, path) in ATTACHED {
        let _ = writeln!(s, "- [{name}]({root}{path})");
    }
    let _ = writeln!(s, "- [Full card data (JSON)]({})", links.json);
    let _ = writeln!(s, "- {PR_SCREENSHOT}");
    let _ = writeln!(s);
    let _ = writeln!(
        s,
        "Card {} ({}), eval set {}. Judges: {} ({}). Produced by shipcard-gate. {}",
        r.workflow,
        r.card_status,
        r.eval_set,
        r.judges_source,
        r.judges_label.clone().unwrap_or_else(|| "imported".into()),
        footer(r)
    );
    s
}

fn footer(r: &GateReport) -> String {
    let label = r
        .labels
        .get("gate_numbers")
        .map(|g| g.split(':').next().unwrap_or("").trim().to_string())
        .unwrap_or_default();
    format!(
        "Gate numbers are {label}; RESULTS.md records the git SHA, seeds, timestamp, and command."
    )
}

const CSS: &str = "body{font:14px/1.45 -apple-system,Segoe UI,Helvetica,Arial,sans-serif;color:#1d1f23;max-width:1080px;margin:16px auto;padding:0 16px}\
h1{font-size:20px;margin:4px 0}h2{font-size:15px;margin:16px 0 6px;border-bottom:1px solid #d9dce1;padding-bottom:3px}\
.labels{background:#fff7e0;border:1px solid #e8c95a;padding:6px 10px;font-size:12px;border-radius:4px}.labels b{display:block;font-size:13px}\
.verdict{margin:10px 0;padding:10px 14px;border-radius:6px;color:#fff;font-size:22px;font-weight:700}\
.v-block{background:#b42318}.v-caveats{background:#b54708}.v-ship{background:#067647}\
.verdict small{display:block;font-size:14px;font-weight:400;margin-top:4px}\
.tech{font-size:12px;color:#4b5563;margin:0 0 6px}\
.scroll{overflow-x:auto;max-width:100%}\
table{border-collapse:collapse;width:100%;font-size:12.5px}th,td{border:1px solid #d9dce1;padding:4px 6px;text-align:left;vertical-align:top}\
th{background:#f3f4f6}.miss{color:#b42318;font-weight:700}.pass{color:#067647;font-weight:700}.pending{color:#6b7280;font-style:italic}\
.cols{display:grid;grid-template-columns:1fr 1fr;gap:10px}.col{border:1px solid #d9dce1;border-radius:6px;padding:8px;min-width:0}\
.col h3{margin:0 0 6px;font-size:13px}.bad{background:#fef3f2}.good{background:#f6fef9}.flag{background:#fee4e2;font-weight:600}\
.evidence{background:#f3f4f6;border-left:4px solid #6b7280;padding:6px 10px;margin-top:8px;font-size:12.5px;overflow-wrap:anywhere}\
.badge{display:inline-block;border:1px solid #9ca3af;border-radius:10px;padding:1px 8px;margin:2px 4px 2px 0;font-size:12px}\
.strip{display:flex;flex-wrap:wrap;gap:6px}.stage{border:1px solid #d9dce1;border-radius:6px;padding:4px 8px;font-size:12px;flex:1 1 150px}.stage b{display:block}\
ul{margin:4px 0 4px 18px;padding:0}li{margin:2px 0}.small{font-size:12px;color:#4b5563;overflow-wrap:anywhere}\
details{margin:6px 0}summary{cursor:pointer;font-weight:600}\
@media (max-width:700px){.cols{grid-template-columns:1fr}body{margin:8px auto;padding:0 8px}}\
@media print{body{max-width:none;margin:0;font-size:11px}.verdict{font-size:16px;padding:6px 10px}h2{margin:8px 0 4px}table{font-size:10px}details:not([open]){display:none}a{color:inherit}}";

fn status_class(status: &str) -> &'static str {
    match status {
        "PASS" => "pass",
        "MISS" => "miss",
        _ => "pending",
    }
}

pub fn html(r: &GateReport, links: &Links) -> String {
    let mut s = String::new();
    let root = &links.root;
    let vclass = match r.verdict.as_str() {
        "BLOCK" => "v-block",
        "SHIP" => "v-ship",
        _ => "v-caveats",
    };
    let _ = write!(
        s,
        "<!doctype html>\n<html lang=\"en\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width,initial-scale=1\"><title>Release card: {} {} vs {}</title><style>{CSS}</style></head><body>\n",
        esc(&r.workflow),
        esc(&r.candidate.name),
        esc(&r.baseline.name)
    );
    let lines = banner(r);
    let _ = write!(s, "<div class=\"labels\">");
    if let Some((first, rest)) = lines.split_first() {
        let _ = write!(s, "<b>{}</b>", esc(first));
        for l in rest {
            let _ = write!(s, "{} ", esc(l));
        }
    }
    let _ = writeln!(s, "</div>");
    let _ = writeln!(s, "<h1>Release card: {}</h1>", esc(&r.title));
    let _ = writeln!(
        s,
        "<div class=\"small\">{}. {}.</div>",
        esc(&version_line(r)),
        esc(&models_line(r))
    );
    let _ = writeln!(
        s,
        "<div class=\"verdict {vclass}\">{}<small>{}</small></div>",
        esc(&r.verdict),
        esc(&r.summary)
    );
    if !r.block_reasons.is_empty() || !r.caveats.is_empty() {
        let _ = write!(s, "<div class=\"tech\">");
        for b in &r.block_reasons {
            let _ = write!(s, "Blocks: {}<br>", esc(b));
        }
        for c in &r.caveats {
            let _ = write!(s, "Caveat (needs a written acceptance): {}<br>", esc(c));
        }
        let _ = writeln!(s, "</div>");
    }

    let _ = writeln!(s, "<h2>Acceptance criteria</h2><div class=\"scroll\"><table><tr><th>id</th><th>criterion</th><th>flag</th><th>threshold</th><th>{} {}</th><th>{} {}</th><th>{} pass^1</th><th>status</th></tr>",
        esc(&r.baseline.name), esc(&r.baseline.label), esc(&r.candidate.name), esc(&r.candidate.label), esc(&r.candidate.name));
    for c in &r.criteria {
        let _ = writeln!(
            s,
            "<tr><td>{}</td><td>{} ({})</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td class=\"{}\">{}</td></tr>",
            esc(&c.id),
            esc(&c.name),
            esc(&c.metric),
            kind(c),
            threshold(c),
            esc(&fmt_metric(&c.baseline)),
            esc(&fmt_metric(&c.candidate)),
            esc(&pass1(c)),
            status_class(&c.status),
            esc(&c.status)
        );
    }
    for c in &r.human {
        let _ = writeln!(
            s,
            "<tr><td>{}</td><td>{} (human read-through)</td><td>{}</td><td>n/a</td><td class=\"pending\">{}</td><td class=\"pending\">{}</td><td>n/a</td><td class=\"{}\">{}</td></tr>",
            esc(&c.id),
            esc(&c.name),
            kind(c),
            esc(&human_cell(c)),
            esc(&human_cell(c)),
            status_class(&c.status),
            esc(&c.status)
        );
    }
    let _ = writeln!(s, "</table></div><div class=\"small\">Values: pass^{} (pass rate for advisory checks) with a 95% Wilson interval over cases; n is the number of cases, since the k reruns of one case are not independent. Until the model run exists, reruns differ only through a seeded SYNTHETIC sampler.</div>", r.k);

    if let Some(t) = &r.top_regression {
        let _ = writeln!(s, "<h2>Top regression, side by side (planted)</h2>");
        let _ = writeln!(
            s,
            "<div class=\"small\">Case {}: account {}, meeting with the {} at {}.</div><div class=\"cols\">",
            esc(&t.case_id),
            esc(&t.account),
            esc(&t.meeting_role),
            esc(&when(&t.as_of))
        );
        let _ = write!(
            s,
            "<div class=\"col good\"><h3>{} ({}): template output, excerpt</h3><ul>",
            esc(&r.baseline.name),
            esc(&r.baseline.label)
        );
        for x in &t.baseline_sentences {
            let _ = write!(s, "<li>{}</li>", esc(x));
        }
        let _ = write!(
            s,
            "</ul></div><div class=\"col bad\"><h3>{}: template output, excerpt</h3><ul>",
            esc(&r.candidate.name)
        );
        for (i, x) in t.candidate_sentences.iter().enumerate() {
            if t.candidate_flagged.contains(&i) {
                let _ = write!(
                    s,
                    "<li class=\"flag\">[fails {}] {}</li>",
                    esc(&t.failure.class),
                    esc(x)
                );
            } else {
                let _ = write!(s, "<li>{}</li>", esc(x));
            }
        }
        let _ = writeln!(s, "</ul></div></div>");
        let _ = write!(s, "<div class=\"evidence\"><b>What the gate found:</b> ");
        match evidence_sentence(r) {
            Some(e) => {
                let _ = write!(s, "{}", esc(&e));
            }
            None => {
                let _ = write!(
                    s,
                    "{} ({})",
                    esc(class_words(&t.failure.class)),
                    esc(&t.failure.class)
                );
            }
        }
        if let Some(url) = t.evidence.as_ref().and_then(|e| e.source_url.clone()) {
            let _ = write!(
                s,
                "<br><b>Filing:</b> <a href=\"{0}\">{0}</a>. {1}",
                esc(&url),
                esc(SOURCE_NOTE)
            );
        }
        let _ = writeln!(s, "<br>{}</div>", esc(ILLUSTRATIVE));
    }

    let _ = writeln!(
        s,
        "<h2>Case diff: {} newly failing, {} newly fixed, {} failing under both</h2><div class=\"scroll\"><table><tr><th>set</th><th>cases</th><th>{} PASS</th><th>{} PASS</th><th>newly failing</th><th>newly fixed</th><th>FIXTURE cases</th></tr>",
        r.newly_failing.len(),
        r.newly_fixed.len(),
        r.still_failing.len(),
        esc(&r.baseline.name),
        esc(&r.candidate.name)
    );
    for x in &r.split {
        let _ = writeln!(
            s,
            "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>",
            esc(&x.name),
            x.cases,
            x.baseline_pass,
            x.candidate_pass,
            x.newly_failing,
            x.newly_fixed,
            x.fixture_cases
        );
    }
    let _ = writeln!(s, "</table></div><ul>");
    for d in r.newly_failing.iter().take(6) {
        let _ = write!(s, "<li>newly failing: {}</li>", esc(&diff_line(d)));
    }
    if r.newly_failing.len() > 6 {
        let _ = write!(
            s,
            "<li>and {} more in the <a href=\"{}\">JSON card</a></li>",
            r.newly_failing.len() - 6,
            esc(&links.json)
        );
    }
    for d in r.newly_fixed.iter().take(4) {
        let _ = write!(s, "<li>newly fixed: {}</li>", esc(&diff_line(d)));
    }
    let _ = writeln!(s, "</ul><details><summary>By trap (DRAFT v0.1 taxonomy)</summary><div class=\"scroll\"><table><tr><th>trap</th><th>cases</th><th>{0} PASS</th><th>{1} PASS</th><th>{1} FLAKY</th><th>{1} FAIL</th></tr>",
        esc(&r.baseline.name), esc(&r.candidate.name));
    for t in &r.per_trap {
        let _ = writeln!(
            s,
            "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>",
            esc(&t.trap),
            t.cases,
            t.baseline_pass,
            t.candidate_pass,
            t.candidate_flaky,
            t.candidate_fail
        );
    }
    let _ = writeln!(
        s,
        "</table></div><div class=\"small\">{}</div></details>",
        esc(STATUS_KEY)
    );

    let _ = writeln!(s, "<h2>Sign-off and rollback</h2><div class=\"strip\">");
    for g in &r.signoff {
        let _ = write!(
            s,
            "<div class=\"stage\"><b>{}</b>{}: {}</div>",
            esc(&g.stage),
            esc(&g.by.join(", ")),
            esc(&g.status)
        );
    }
    let _ = writeln!(
        s,
        "</div><p class=\"small\"><b>Rollback:</b> {}</p>",
        esc(&r.rollback)
    );

    let _ = writeln!(
        s,
        "<h2>Reliability, judges, human read-through</h2><p class=\"small\">{}</p><div>",
        esc(&pass_k_sentence(r))
    );
    for j in &r.judges {
        let _ = write!(
            s,
            "<span class=\"badge\">{} {}: {} ({})</span>",
            esc(&j.id),
            esc(&j.name),
            esc(&j.badge),
            esc(&j.result)
        );
    }
    for h in &r.human {
        let _ = write!(
            s,
            "<span class=\"badge\">{} {}: {}</span>",
            esc(&h.id),
            esc(&h.name),
            esc(&h.note)
        );
    }
    let _ = writeln!(s, "</div><div class=\"small\">Judge criteria are imported only when the upstream audit marked them ACCEPTED; they are advisory and never block. A judge that is not imported is not part of this gate. Source: {} ({}).</div>",
        esc(&r.judges_source), esc(&r.judges_label.clone().unwrap_or_else(|| "imported".into())));

    let _ = writeln!(
        s,
        "<h2>Dismissal loop (SYNTHETIC)</h2><p class=\"small\">Regression queue: <b>{}</b> cases exported from wrong-fact and stale dismissals in the SYNTHETIC seller-event stream. Repeat errors (the case fails again in its original error class): {} {} of {}, {} {} of {}.</p>",
        r.regressions.queue,
        esc(&r.baseline.name),
        r.regressions.baseline_repeats,
        r.regressions.classed,
        esc(&r.candidate.name),
        r.regressions.candidate_repeats,
        r.regressions.classed
    );
    let _ = writeln!(
        s,
        "<details><summary>Known limits for deployers</summary><ul>"
    );
    for l in &r.known_limits {
        let _ = write!(s, "<li>{}</li>", esc(l));
    }
    let _ = writeln!(s, "</ul></details><h2>Attached</h2><ul class=\"small\">");
    for (name, path) in ATTACHED {
        let _ = write!(
            s,
            "<li><a href=\"{}{}\">{}</a></li>",
            esc(root),
            esc(path),
            esc(name)
        );
    }
    let _ = write!(
        s,
        "<li><a href=\"{}\">Full card data (JSON)</a></li><li>{}</li>",
        esc(&links.json),
        esc(PR_SCREENSHOT)
    );
    let _ = writeln!(
        s,
        "</ul><div class=\"small\">Card {} ({}), eval set {}. Inputs (sha256, first 12):",
        esc(&r.workflow),
        esc(&r.card_status),
        esc(&r.eval_set)
    );
    for (k, v) in &r.inputs {
        let _ = write!(s, " {}={}", esc(k), esc(v.get(..12).unwrap_or(v)));
    }
    let _ = writeln!(s, ". {}</div>\n</body></html>", esc(&footer(r)));
    s
}
