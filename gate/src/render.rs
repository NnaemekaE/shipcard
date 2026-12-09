//! The release card in Markdown (pull-request comment) and HTML (one page, no external assets).

use std::fmt::Write as _;

use crate::verdict::{CaseDiff, CriterionRow, GateReport, Metric};

const LABELS: &str = "Facts: real SEC EDGAR filing dates, links, and XBRL figures. \
Executive names, seller events, and deal signals: SYNTHETIC. \
The candidate is a PLANTED regression. Standard and taxonomy: DRAFT v0.1. NOT A CLAIM.";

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

pub fn fmt_metric(m: &Option<Metric>) -> String {
    match m {
        None => "n/a".into(),
        Some(m) => match m.ci {
            Some(ci) => format!("{:.3} [{:.2}, {:.2}]", m.value, ci.low, ci.high),
            None => format!("{:.3}", m.value),
        },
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

fn version_line(r: &GateReport) -> String {
    format!(
        "{} ({}) against {} ({}), {} cases ({} from the dismissal loop), k = {} reruns each",
        r.candidate.name,
        r.candidate.label,
        r.baseline.name,
        r.baseline.label,
        r.cases,
        r.regression_cases,
        r.k
    )
}

fn diff_line(d: &CaseDiff) -> String {
    format!(
        "{} ({}): {} {}/{} to {} {}/{}; {}",
        d.case_id,
        d.trap,
        d.baseline_status,
        d.baseline_passes,
        d.runs,
        d.candidate_status,
        d.candidate_passes,
        d.runs,
        if d.candidate_classes.is_empty() {
            "no blocking class".to_string()
        } else {
            d.candidate_classes.join(", ")
        }
    )
}

fn pass_k_sentence(r: &GateReport) -> String {
    format!(
        "pass^k is the share of cases that pass all k = {} reruns. A check that passes {:.0}% of runs passes all {} reruns about a third of the time ({}^{} = {:.5}, about {:.2}), which is why reliability belongs on the card.",
        r.k,
        r.pass_k_note.p * 100.0,
        r.pass_k_note.k,
        r.pass_k_note.p,
        r.pass_k_note.k,
        r.pass_k_note.value,
        r.pass_k_note.value
    )
}

pub fn markdown(r: &GateReport) -> String {
    let mut s = String::new();
    let _ = writeln!(s, "## Release card: {} ({})", r.title, r.workflow);
    let _ = writeln!(s);
    let _ = writeln!(s, "> {LABELS}");
    let _ = writeln!(s);
    let _ = writeln!(s, "### Verdict: **{}**", r.verdict);
    let _ = writeln!(s);
    let _ = writeln!(s, "{}.", version_line(r));
    let _ = writeln!(s);
    for b in &r.block_reasons {
        let _ = writeln!(s, "- BLOCK: {b}");
    }
    for c in &r.caveats {
        let _ = writeln!(s, "- Caveat: {c}");
    }
    let _ = writeln!(s);
    let _ = writeln!(
        s,
        "| id | criterion | check | flag | threshold | {} | {} | status |",
        r.baseline.name, r.candidate.name
    );
    let _ = writeln!(s, "|---|---|---|---|---|---|---|---|");
    for c in r.criteria.iter().chain(r.human.iter()) {
        let _ = writeln!(
            s,
            "| {} | {} | {} | {} | {} | {} | {} | {} |",
            c.id,
            md_cell(&c.name),
            if c.check == "human" {
                "human".to_string()
            } else {
                format!("{} ({})", c.check, c.metric)
            },
            kind(c),
            threshold(c),
            fmt_metric(&c.baseline),
            if c.check == "human" {
                "pending human labels".to_string()
            } else {
                fmt_metric(&c.candidate)
            },
            c.status
        );
    }
    for j in &r.judges {
        let _ = writeln!(
            s,
            "| {} | {} | judge | advisory | kappa CI low >= floor | {} | {} | {} |",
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
        "Values are pass^{} (or pass rate for advisory checks) with 95% Wilson intervals.",
        r.k
    );
    let _ = writeln!(s);
    if let Some(t) = &r.top_regression {
        let _ = writeln!(s, "### Top regression (planted): {}", t.case_id);
        let _ = writeln!(s);
        let _ = writeln!(
            s,
            "Account {}, meeting with the {} as of {}.",
            t.account, t.meeting_role, t.as_of
        );
        let _ = writeln!(s);
        let _ = writeln!(
            s,
            "| {} ({}) | {} ({}) |",
            r.baseline.name, r.baseline.label, r.candidate.name, r.candidate.label
        );
        let _ = writeln!(s, "|---|---|");
        let n = t.baseline_sentences.len().max(t.candidate_sentences.len());
        for i in 0..n {
            let a = t
                .baseline_sentences
                .get(i)
                .map(String::as_str)
                .unwrap_or("");
            let b = t
                .candidate_sentences
                .get(i)
                .map(String::as_str)
                .unwrap_or("");
            let _ = writeln!(s, "| {} | {} |", md_cell(a), md_cell(b));
        }
        let _ = writeln!(s);
        let _ = writeln!(
            s,
            "Gate finding ({}): {}",
            t.failure.class, t.failure.detail
        );
        if let Some(e) = &t.evidence {
            let _ = writeln!(s);
            let _ = writeln!(
                s,
                "Evidence: at the as-of time the record shows {} in the {} seat (change dated {}, public {}). Source filing: {}. Names are SYNTHETIC; the filing date and link are real.",
                e.current_person.clone().unwrap_or_default(),
                e.role.clone().unwrap_or_default(),
                e.change_event_date.clone().unwrap_or_default(),
                e.change_public_at,
                e.source_url.clone().unwrap_or_else(|| "none".into())
            );
        }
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
    for d in r.newly_failing.iter().take(12) {
        let _ = writeln!(s, "- newly failing: {}", diff_line(d));
    }
    if r.newly_failing.len() > 12 {
        let _ = writeln!(
            s,
            "- and {} more (see the JSON card)",
            r.newly_failing.len() - 12
        );
    }
    for d in r.newly_fixed.iter().take(6) {
        let _ = writeln!(s, "- newly fixed: {}", diff_line(d));
    }
    let _ = writeln!(s);
    let _ = writeln!(
        s,
        "| trap | cases | {} PASS | {} PASS | {} FLAKY | {} FAIL |",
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
    let _ = writeln!(s, "### Reliability");
    let _ = writeln!(s);
    let _ = writeln!(s, "{}", pass_k_sentence(r));
    let _ = writeln!(s);
    let _ = writeln!(s, "### Dismissal loop");
    let _ = writeln!(s);
    let _ = writeln!(
        s,
        "Regression queue: {} cases exported from wrong-fact and stale dismissals (SYNTHETIC stream). Repeat errors (the case fails again in its original error class): {} {} of {}, {} {} of {}.",
        r.regressions.queue,
        r.baseline.name,
        r.regressions.baseline_repeats,
        r.regressions.classed,
        r.candidate.name,
        r.regressions.candidate_repeats,
        r.regressions.classed
    );
    let _ = writeln!(s);
    let _ = writeln!(s, "### Known limits for deployers");
    let _ = writeln!(s);
    for l in &r.known_limits {
        let _ = writeln!(s, "- {l}");
    }
    let _ = writeln!(s);
    let _ = writeln!(
        s,
        "Card {} ({}), eval set {}. Judges from {} ({}). Produced by shipcard-gate; numbers are MEASURED on the reference workflow, see RESULTS.md for SHA, seed, and timestamp.",
        r.workflow,
        r.card_status,
        r.eval_set,
        r.judges_source,
        r.judges_label.clone().unwrap_or_else(|| "imported".into())
    );
    s
}

const CSS: &str = "body{font:14px/1.45 -apple-system,Segoe UI,Helvetica,Arial,sans-serif;color:#1d1f23;max-width:1080px;margin:16px auto;padding:0 16px}\
h1{font-size:20px;margin:4px 0}h2{font-size:15px;margin:18px 0 6px;border-bottom:1px solid #d9dce1;padding-bottom:3px}\
.labels{background:#fff7e0;border:1px solid #e8c95a;padding:6px 10px;font-size:12px;border-radius:4px}\
.verdict{margin:10px 0;padding:10px 14px;border-radius:6px;color:#fff;font-size:22px;font-weight:700}\
.v-block{background:#b42318}.v-caveats{background:#b54708}.v-ship{background:#067647}\
.verdict small{display:block;font-size:13px;font-weight:400;margin-top:4px}\
table{border-collapse:collapse;width:100%;font-size:12.5px}th,td{border:1px solid #d9dce1;padding:4px 6px;text-align:left;vertical-align:top}\
th{background:#f3f4f6}.miss{color:#b42318;font-weight:700}.pass{color:#067647;font-weight:700}.pending{color:#6b7280;font-style:italic}\
.cols{display:grid;grid-template-columns:1fr 1fr;gap:10px}.col{border:1px solid #d9dce1;border-radius:6px;padding:8px}\
.col h3{margin:0 0 6px;font-size:13px}.bad{background:#fef3f2}.good{background:#f6fef9}\
.evidence{background:#f3f4f6;border-left:4px solid #6b7280;padding:6px 10px;margin-top:8px;font-size:12.5px}\
.badge{display:inline-block;border:1px solid #9ca3af;border-radius:10px;padding:1px 8px;margin:2px 4px 2px 0;font-size:12px}\
ul{margin:4px 0 4px 18px;padding:0}li{margin:2px 0}.small{font-size:12px;color:#4b5563}";

fn status_class(status: &str) -> &'static str {
    match status {
        "PASS" => "pass",
        "MISS" => "miss",
        _ => "pending",
    }
}

pub fn html(r: &GateReport) -> String {
    let mut s = String::new();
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
    let _ = writeln!(s, "<div class=\"labels\">{}</div>", esc(LABELS));
    let _ = writeln!(s, "<h1>Release card: {}</h1>", esc(&r.title));
    let _ = writeln!(s, "<div class=\"small\">{}.</div>", esc(&version_line(r)));
    let _ = write!(
        s,
        "<div class=\"verdict {vclass}\">{}<small>",
        esc(&r.verdict)
    );
    for b in &r.block_reasons {
        let _ = write!(s, "{}<br>", esc(b));
    }
    let _ = writeln!(s, "</small></div>");

    let _ = writeln!(s, "<h2>Acceptance criteria</h2><table><tr><th>id</th><th>criterion</th><th>check</th><th>flag</th><th>threshold</th><th>{} {}</th><th>{} {}</th><th>status</th></tr>",
        esc(&r.baseline.name), esc(&r.baseline.label), esc(&r.candidate.name), esc(&r.candidate.label));
    for c in r.criteria.iter().chain(r.human.iter()) {
        let human = c.check == "human";
        let _ = writeln!(
            s,
            "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td class=\"{}\">{}</td></tr>",
            esc(&c.id),
            esc(&c.name),
            esc(&if human { "human".into() } else { format!("{} ({})", c.check, c.metric) }),
            kind(c),
            threshold(c),
            if human { "<span class=\"pending\">pending human labels</span>".to_string() } else { esc(&fmt_metric(&c.baseline)) },
            if human { "<span class=\"pending\">pending human labels</span>".to_string() } else { esc(&fmt_metric(&c.candidate)) },
            status_class(&c.status),
            esc(&c.status)
        );
    }
    let _ = writeln!(s, "</table><div class=\"small\">pass^{} with 95% Wilson intervals (pass rate for advisory checks). Reruns differ through a seeded SYNTHETIC sampler until the LLM run exists.</div>", r.k);

    if let Some(t) = &r.top_regression {
        let _ = writeln!(
            s,
            "<h2>Top regression, side by side (planted regression)</h2>"
        );
        let _ = writeln!(
            s,
            "<div class=\"small\">Case {}: account {}, meeting with the {} as of {}.</div><div class=\"cols\">",
            esc(&t.case_id),
            esc(&t.account),
            esc(&t.meeting_role),
            esc(&t.as_of)
        );
        let _ = write!(
            s,
            "<div class=\"col good\"><h3>{} ({})</h3><ul>",
            esc(&r.baseline.name),
            esc(&r.baseline.label)
        );
        for x in &t.baseline_sentences {
            let _ = write!(s, "<li>{}</li>", esc(x));
        }
        let _ = write!(
            s,
            "</ul></div><div class=\"col bad\"><h3>{} ({}): reads better, wrong person</h3><ul>",
            esc(&r.candidate.name),
            esc(&r.candidate.label)
        );
        for x in &t.candidate_sentences {
            let _ = write!(s, "<li>{}</li>", esc(x));
        }
        let _ = writeln!(s, "</ul></div></div>");
        let _ = write!(
            s,
            "<div class=\"evidence\"><b>Gate finding ({}):</b> {}",
            esc(&t.failure.class),
            esc(&t.failure.detail)
        );
        if let Some(e) = &t.evidence {
            let link = e.source_url.clone().unwrap_or_default();
            let _ = write!(
                s,
                "<br><b>Evidence:</b> at the as-of time the record shows {} in the {} seat (change dated {}, public {}). Source filing: <a href=\"{}\">{}</a>. Names are SYNTHETIC; the filing date and link are real SEC EDGAR data.",
                esc(&e.current_person.clone().unwrap_or_default()),
                esc(&e.role.clone().unwrap_or_default()),
                esc(&e.change_event_date.clone().unwrap_or_default()),
                esc(&e.change_public_at),
                esc(&link),
                esc(&link)
            );
        }
        let _ = writeln!(s, "</div>");
    }

    let _ = writeln!(
        s,
        "<h2>Case diff: {} newly failing, {} newly fixed, {} failing under both</h2><ul>",
        r.newly_failing.len(),
        r.newly_fixed.len(),
        r.still_failing.len()
    );
    for d in r.newly_failing.iter().take(8) {
        let _ = write!(s, "<li>newly failing: {}</li>", esc(&diff_line(d)));
    }
    if r.newly_failing.len() > 8 {
        let _ = write!(
            s,
            "<li>and {} more in the JSON card</li>",
            r.newly_failing.len() - 8
        );
    }
    for d in r.newly_fixed.iter().take(4) {
        let _ = write!(s, "<li>newly fixed: {}</li>", esc(&diff_line(d)));
    }
    let _ = writeln!(s, "</ul><table><tr><th>trap (DRAFT v0.1)</th><th>cases</th><th>{0} PASS</th><th>{1} PASS</th><th>{1} FLAKY</th><th>{1} FAIL</th></tr>",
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
    let _ = writeln!(s, "</table>");

    let _ = writeln!(
        s,
        "<h2>Reliability, judges, human sign-off</h2><p>{}</p><div>",
        esc(&pass_k_sentence(r))
    );
    for j in &r.judges {
        let _ = write!(
            s,
            "<span class=\"badge\">{}: {} ({})</span>",
            esc(&j.id),
            esc(&j.badge),
            esc(&j.result)
        );
    }
    for h in &r.human {
        let _ = write!(
            s,
            "<span class=\"badge\">{}: {}</span>",
            esc(&h.id),
            esc(&h.note)
        );
    }
    let _ = writeln!(s, "</div><div class=\"small\">Judge criteria are imported only when the upstream audit marked them ACCEPTED; they are advisory and never block. Source: {} ({}).</div>",
        esc(&r.judges_source), esc(&r.judges_label.clone().unwrap_or_else(|| "imported".into())));

    let _ = writeln!(
        s,
        "<h2>Dismissal loop</h2><p>Regression queue: <b>{}</b> cases exported from wrong-fact and stale dismissals (SYNTHETIC seller-event stream). Repeat errors (the case fails again in its original error class): {} {} of {}, {} {} of {}.</p>",
        r.regressions.queue,
        esc(&r.baseline.name),
        r.regressions.baseline_repeats,
        r.regressions.classed,
        esc(&r.candidate.name),
        r.regressions.candidate_repeats,
        r.regressions.classed
    );
    let _ = writeln!(s, "<h2>Known limits for deployers</h2><ul>");
    for l in &r.known_limits {
        let _ = write!(s, "<li>{}</li>", esc(l));
    }
    let _ = writeln!(s, "</ul><h2>Caveats</h2><ul>");
    for c in &r.caveats {
        let _ = write!(s, "<li>{}</li>", esc(c));
    }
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
    let _ = writeln!(s, ". Numbers are MEASURED by <code>make results</code> on the reference workflow; RESULTS.md records the git SHA, seed, timestamp, and command.</div>\n</body></html>");
    s
}
