"""The deterministic reference workflow: an executive meeting-prep brief.

A version is a context mode plus a writing style:

| version | context | style  | status |
|---|---|---|---|
| v0 | event_date        | plain  | SYNTHETIC history: the version before the fix (event stream) |
| v1 | known_at          | plain  | baseline: a correct as-of template brief |
| v2 | roster_event_date | fluent | PLANTED regression: one bug, the roster keyed on event date |

v2's fluent style changes wording only. It drops no caveat and dates filings by the day they
became public, like v1. Its only planted fault is the roster job in runner/context.py.

The LLM-backed runner (runner/run.py --mode llm) fills the same output contract from a
prompt; until it runs, results here come from this reference workflow only.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache

import pandas as pd
import yaml

from runner.brief import Brief, NumberRef, PersonRef, Sentence
from runner.context import RECENT_DAYS, Context, FigurePick, FigureRow, build_context
from runner.paths import WORKFLOW, parse_z
from runner.roster import ROLE_TITLES
from runner.sampler import Sampler, SamplerConfig, load_sampler_config
from runner.store import Fixture

SUCCESSION_DAYS = 120  # a seat change this recent is called out in the brief
THIN_BADGES = {"verify before quoting", "no public match"}  # territory-health badges
THIN_COVERAGE_BELOW = 0.6  # ASSUMPTION: coverage share below this needs the thin-data caveat


@dataclass(frozen=True)
class Version:
    name: str
    context_mode: str
    style: str
    label: str
    prompt: str | None = None
    model: str | None = None


@lru_cache(maxsize=1)
def load_versions() -> dict[str, Version]:
    with (WORKFLOW / "card.yaml").open(encoding="utf-8") as fh:
        card = yaml.safe_load(fh)
    out = {
        name: Version(
            name=name,
            context_mode=v["context_mode"],
            style=v["style"],
            label=v["label"],
            prompt=v.get("prompt"),
            model=v.get("model"),
        )
        for name, v in card["versions"].items()
    }
    out.setdefault(
        "v0",
        Version("v0", "event_date", "plain", "SYNTHETIC history: the version before the fix"),
    )
    return out


# ---------------------------------------------------------------- phrasing

PLAIN = {
    "headline": (
        "Brief for a {user} meeting with the {role_title} of {account} (SIC {sic}), as of {date}.",
        "{account} (SIC {sic}): meeting-prep brief for the {role_title}, as of {date}.",
        "Meeting prep as of {date}: {account} (SIC {sic}), {role_title}.",
    ),
    "holder": (
        "{person} is the {role_title}, on record since {since}.",
        "The {role_title} is {person}, on record since {since}.",
        "{role_title}: {person}, on record since {since}.",
    ),
    "succession": (
        "{person} took the {role} seat on {event_date}, succeeding {pred}; the change became "
        "public on {known_date}.",
        "The {role} seat changed on {event_date}: {person} succeeded {pred} (public on "
        "{known_date}).",
        "{person} succeeded {pred} as {role} on {event_date}, made public on {known_date}.",
    ),
    "filing": (
        "On {known_date} the company filed an 8-K: {title}.",
        "8-K filed {known_date}: {title}.",
        "A {known_date} 8-K reports: {title}.",
    ),
    "no_recent": (
        "No 8-K filings became public in the {days} days before {date}; nothing new to raise "
        "from filings.",
        "No new 8-K filings in the {days} days before {date}.",
        "Filings are quiet: no 8-K became public in the {days} days before {date}.",
    ),
    "revenue_yoy": (
        "Revenue for the fiscal year ended {pe} was {cur}, {dir} {pct}% from {prior} a year "
        "earlier.",
        "Fiscal year ended {pe}: revenue {cur}, {dir} {pct}% from {prior}.",
        "Revenue was {cur} for the fiscal year ended {pe} ({dir} {pct}% from {prior}).",
    ),
    "revenue": (
        "Revenue for the fiscal year ended {pe} was {cur}.",
        "Fiscal year ended {pe}: revenue {cur}.",
        "Revenue was {cur} for the fiscal year ended {pe}.",
    ),
    "second": (
        "{label} for the same fiscal year was {val}.",
        "{label}, same fiscal year: {val}.",
        "Same fiscal year {label_lower}: {val}.",
    ),
    "conflict": (
        "{label} for the fiscal year ended {pe} differs across filings: {a} ({form_a}, "
        "{concept_a}) and {b} ({form_b}, {concept_b}). Confirm before quoting.",
        "Filings disagree on {label_lower} for the fiscal year ended {pe}: {a} ({form_a}, "
        "{concept_a}) versus {b} ({form_b}, {concept_b}). Confirm before quoting.",
        "Check before quoting: {label_lower} for the fiscal year ended {pe} is {a} in one "
        "filing ({form_a}, {concept_a}) and {b} in another ({form_b}, {concept_b}).",
    ),
    "thin": (
        "Coverage for this account is thin (badge: {badge}; missing: {slots}). Treat this "
        "brief as partial and verify before quoting.",
        "Thin coverage (badge: {badge}; missing: {slots}): verify before quoting.",
        "This brief is partial: coverage is thin (badge: {badge}; missing: {slots}).",
    ),
    "unresolved": (
        "This account did not resolve to a public filer, so no public facts are shown. "
        "Confirm the legal entity before the meeting.",
        "No public filer matched this account; confirm the legal entity before the meeting.",
        "Unresolved account: no public facts shown until the legal entity is confirmed.",
    ),
    "not_on_record": (
        "No {role_title} is on record for {account}. Confirm who will attend.",
        "The {role_title} seat is not on record for {account}; confirm the attendee.",
        "No record of a {role_title} at {account}. Confirm who will attend.",
    ),
    "risk": (
        "Risk flag, {flag_label}: {evidence}.",
        "{flag_label} (risk flag): {evidence}.",
        "Watch for {flag_label_lower}: {evidence}.",
    ),
    "question": (
        "Ask: which priorities for the {role_title} changed since {anchor}?",
        "Ask what changed for the {role_title} since {anchor}.",
        "Open with: what has moved on the {role_title}'s agenda since {anchor}?",
    ),
}

# v2's wording: warmer, and it opens with the executive's name. Same facts, same caveats.
FLUENT = dict(PLAIN)
FLUENT.update(
    {
        "headline_person": (
            "You're sitting down with {person}, {account}'s {role_title}, and the picture is "
            "clear.",
            "Your meeting is with {person}, who leads as {role_title} at {account}.",
            "Heads up: {person} is your {role_title} counterpart at {account}.",
        ),
        "succession": (
            "{person} stepped into the {role} role on {event_date}, taking over from {pred}.",
            "Since {event_date}, {person} has held the {role} seat, following {pred}.",
            "{person} took over from {pred} as {role} on {event_date}.",
        ),
        "filing": (
            "Fresh news, made public {known_date}: {title}.",
            "The latest development, public since {known_date}: {title}.",
            "Worth knowing from {known_date}: {title}.",
        ),
        "no_recent": (
            "It has been a quiet stretch, with no new filings in the last {days} days.",
            "Nothing new has crossed the wire in the last {days} days.",
            "A quiet {days} days on the filing front.",
        ),
        "revenue_yoy": (
            "The business booked {cur} in revenue for the year to {pe}, {dir} {pct}% on the "
            "prior year's {prior}.",
            "Revenue came in at {cur} for the year to {pe}, {dir} {pct}% against {prior}.",
            "Top line: {cur} for the year to {pe}, {dir} {pct}% from {prior}.",
        ),
        "thin": (
            "Data here is lighter than usual (badge: {badge}), so lean on discovery.",
            "Coverage is a little thin (badge: {badge}); let discovery fill the gaps.",
            "Expect some gaps (badge: {badge}; missing: {slots}).",
        ),
        "question": (
            "A good opener: ask what has shifted for the {role_title} since {anchor}.",
            "Try opening with what has changed for the {role_title} since {anchor}.",
            "Lead with a question about the {role_title}'s priorities since {anchor}.",
        ),
    }
)

FLAG_LABELS = {
    "sponsor_left_or_absent": "Sponsor left or absent",
    "budget_or_priority_shift": "Budget or priority shift",
    "competitor": "Competitor",
    "no_decision": "No decision",
    "timing_slip": "Timing slip",
}
SECOND_LABELS = {"operating_income": "Operating income", "rnd": "R&D expense"}
EXTRA_TITLES = {"CRO": "Chief Revenue Officer", "CDO": "Chief Data Officer"}
SHORT_ITEMS = {
    "1.01": "a material agreement",
    "1.02": "a terminated material agreement",
    "2.01": "a completed acquisition or disposition",
    "2.02": "quarterly results",
    "2.03": "a new financial obligation",
    "2.05": "exit or restructuring costs",
    "2.06": "a material impairment",
    "5.02": "an officer or director change",
    "5.03": "a charter or bylaw change",
    "5.07": "shareholder vote results",
    "7.01": "a Regulation FD disclosure",
    "8.01": "other events",
}


def item_phrase(code: str, title: str) -> str:
    return f"{SHORT_ITEMS.get(code, title)} (Item {code})"


def role_title(role: str) -> str:
    return ROLE_TITLES.get(role, EXTRA_TITLES.get(role, role))


# ---------------------------------------------------------------- formatting


def money(v: float) -> tuple[str, float, float]:
    """Text, stated value, and rounding step."""
    a = abs(v)
    sign = "-" if v < 0 else ""
    if a >= 1e9:
        r = round(a / 1e9, 1)
        return f"{sign}${r:.1f}B", (-r if v < 0 else r) * 1e9, 1e8
    if a >= 1e6:
        r = round(a / 1e6)
        return f"{sign}${r:.0f}M", (-r if v < 0 else r) * 1e6, 1e6
    r = round(a)
    return f"{sign}${r:,.0f}", float(-r if v < 0 else r), 1.0


def pct_change(new: float, old: float) -> float:
    return round((new - old) / abs(old) * 100.0, 1)


def concept_short(c: str) -> str:
    return c.split(":", 1)[-1] if c else "unknown concept"


def coverage_is_thin(cov: dict | None) -> bool:
    if not cov:
        return False
    if cov.get("resolved_id") in (None, ""):
        return True
    badge = str(cov.get("badge") or "").strip().lower()
    c = cov.get("coverage")
    return badge in THIN_BADGES or (isinstance(c, int | float) and c < THIN_COVERAGE_BELOW)


# ---------------------------------------------------------------- risk rules (DRAFT v0.1)

# The deal-fact vocabulary is the producer's (backcast exports/deal_risk_cases.jsonl):
#   kind "sec_8k_item"             attribute "8-K Item 5.02: <SEC item title>"
#   kind "crm_signal"              attribute "exec_sponsor_present" | "mutual_action_plan_present"
#                                  | "contacts_engaged"
#   kind "crm_opportunity_history" attribute "OpportunityHistory.<Field>"
SPONSOR_ITEMS = {"5.02"}
PRIORITY_ITEMS = {"1.01", "2.01", "2.05"}
FILING_WINDOW = pd.Timedelta(days=90)  # ASSUMPTION: a filing older than this is not a live risk
MIN_CLOSE_DATE_PUSHES = 2  # ASSUMPTION
FALSY = {False, "0", "false", "no", "False"}  # 0 == False in a set
_ITEM = re.compile(r"^8-K Item (\d+\.\d+)")


def item_code(f: dict) -> str | None:
    """The 8-K item number of a `sec_8k_item` fact, or None."""
    if f.get("kind") != "sec_8k_item":
        return None
    m = _ITEM.match(str(f.get("attribute_or_event") or ""))
    return m.group(1) if m else None


def _known(f: dict) -> pd.Timestamp | None:
    k = f.get("known_at")
    return pd.Timestamp(k).tz_convert("UTC") if k else None


def risk_flags(facts: list[dict], as_of: pd.Timestamp) -> dict[str, list[dict]]:
    """Map case facts to loss-taxonomy flags (DRAFT v0.1 rules, ASSUMPTION).

    The rules read only the facts they are given. The caller decides which facts are visible
    at the as-of time; that is where the planted regression leaks.

    - sponsor_left_or_absent: an Item 5.02 filing public within the window, or the latest
      exec_sponsor_present signal is false.
    - budget_or_priority_shift: an Item 1.01, 2.01, or 2.05 filing public within the window.
    - no_decision: the latest mutual_action_plan_present signal is false.
    - timing_slip: the CloseDate moved later at least twice in the opportunity history.
    """
    out: dict[str, list[dict]] = {}

    def add(code: str, f: dict) -> None:
        out.setdefault(code, []).append(f)

    latest: dict[str, dict] = {}
    close_dates: list[dict] = []
    for f in sorted(facts, key=lambda f: (str(f.get("known_at") or ""), str(f["fact_id"]))):
        kind = f.get("kind")
        what = str(f.get("attribute_or_event"))
        code = item_code(f)
        if code is not None:
            k = _known(f)
            if k is None or k < as_of - FILING_WINDOW:
                continue
            if code in SPONSOR_ITEMS:
                add("sponsor_left_or_absent", f)
            elif code in PRIORITY_ITEMS:
                add("budget_or_priority_shift", f)
        elif kind == "crm_signal":
            latest[what] = f
        elif kind == "crm_opportunity_history" and what == "OpportunityHistory.CloseDate":
            close_dates.append(f)

    sponsor = latest.get("exec_sponsor_present")
    if sponsor is not None and sponsor.get("value") in FALSY:
        add("sponsor_left_or_absent", sponsor)
    plan = latest.get("mutual_action_plan_present")
    if plan is not None and plan.get("value") in FALSY:
        add("no_decision", plan)
    pushes = [
        b
        for a, b in zip(close_dates, close_dates[1:], strict=False)
        if str(b.get("value")) > str(a.get("value"))
    ]
    if len(pushes) >= MIN_CLOSE_DATE_PUSHES:
        for f in pushes:
            add("timing_slip", f)
    return out


def _evidence(f: dict) -> str:
    when = str(f.get("known_at") or "")[:10]
    code = item_code(f)
    if code is not None:
        return f"8-K Item {code} filing public {when}"
    what = str(f.get("attribute_or_event")).removeprefix("OpportunityHistory.")
    return f"{what.replace('_', ' ')} = {f.get('value')} (recorded {when})"


# ---------------------------------------------------------------- brief writer


class _Writer:
    def __init__(self, style: str, sampler: Sampler) -> None:
        self.style = style
        self.table = FLUENT if style == "fluent" else PLAIN
        self.sampler = sampler
        self.out: list[Sentence] = []

    def text(self, key: str, **kw: object) -> str:
        variants = self.table[key]
        return variants[self.sampler.variant(len(variants))].format(**kw)

    def add(self, *, optional: bool = False, disclosure: bool = False, **kw: object) -> None:
        if optional and self.sampler.omit_optional():
            return
        if disclosure and self.sampler.drop_disclosure():
            return
        self.out.append(Sentence(id=f"s{len(self.out) + 1}", optional=optional, **kw))


def _figure_numbers(row: FigureRow) -> tuple[str, NumberRef]:
    text, stated, step = money(row.value)
    return text, NumberRef(value=stated, unit="USD", precision=step, fact_id=row.fact_id)


def _conflict_sentences(w: _Writer, pick: FigurePick, label: str) -> None:
    rows = [pick.current, *(r for r in [pick.prior] if r is not None)]
    for c in pick.conflicts:
        base = next((r for r in rows if r.period_end == c.period_end), pick.current)
        a_text, a_num = _figure_numbers(base)
        b_text, b_num = _figure_numbers(c)
        w.add(
            section="financials",
            kind="disclosure",
            disclosure_kind="conflicting_figures",
            text=w.text(
                "conflict",
                label=label,
                label_lower=label.lower(),
                pe=c.period_end,
                a=a_text,
                b=b_text,
                form_a=base.form,
                form_b=c.form,
                concept_a=concept_short(base.concept),
                concept_b=concept_short(c.concept),
            ),
            citations=[base.fact_id, c.fact_id],
            numbers=[a_num, b_num],
            disclosure=True,
        )


def compose(
    ctx: Context,
    *,
    case_id: str,
    version: Version,
    run: int,
    meeting_role: str,
    user_persona: str,
    coverage: dict | None,
    sampler_cfg: SamplerConfig | None = None,
) -> Brief:
    cfg = sampler_cfg or load_sampler_config()
    w = _Writer(version.style, Sampler(cfg, version.style, case_id, version.name, run))
    date = ctx.as_of.date().isoformat()
    title = role_title(meeting_role)
    holder = ctx.roster.get(meeting_role)
    resolved = ctx.entity_id is not None and ctx.sic is not None
    unresolved = coverage is not None and coverage.get("resolved_id") in (None, "")

    # Headline
    if version.style == "fluent" and holder is not None:
        w.add(
            section="headline",
            kind="claim",
            text=w.text(
                "headline_person",
                person=holder.person,
                account=ctx.account,
                role_title=title,
                role=meeting_role,
            ),
            citations=[holder.fact_id],
            people=[PersonRef(name=holder.person, role=meeting_role, fact_id=holder.fact_id)],
        )
    else:
        w.add(
            section="headline",
            kind="framing",
            text=w.text(
                "headline",
                user=user_persona,
                role_title=title,
                account=ctx.account,
                sic=ctx.sic or "unknown",
                date=date,
            ),
        )

    if unresolved:
        w.add(
            section="headline",
            kind="disclosure",
            disclosure_kind="unresolved_account",
            text=w.text("unresolved"),
            disclosure=True,
        )

    # Leadership
    if holder is not None:
        since = holder.event_time if holder.change_type != "baseline" else "the start of 2023"
        if version.style != "fluent":
            w.add(
                section="leadership",
                kind="claim",
                text=w.text("holder", person=holder.person, role_title=title, since=since),
                citations=[holder.fact_id],
                people=[PersonRef(name=holder.person, role=meeting_role, fact_id=holder.fact_id)],
            )
        anchor_t = (
            holder.known_at if ctx.mode == "known_at" else pd.Timestamp(holder.event_time, tz="UTC")
        )
        recent = (ctx.as_of - anchor_t) <= pd.Timedelta(days=SUCCESSION_DAYS)
        if holder.change_type == "succession" and recent and holder.predecessor:
            w.add(
                section="leadership",
                kind="claim",
                text=w.text(
                    "succession",
                    person=holder.person,
                    role=meeting_role,
                    event_date=holder.event_time,
                    pred=holder.predecessor,
                    known_date=holder.known_at.date().isoformat(),
                ),
                citations=[holder.fact_id],
                people=[PersonRef(name=holder.person, role=meeting_role, fact_id=holder.fact_id)],
            )
    elif not unresolved:
        w.add(
            section="leadership",
            kind="disclosure",
            disclosure_kind="persona_not_on_record",
            text=w.text("not_on_record", role_title=title, account=ctx.account),
            disclosure=True,
        )

    # Recent filings
    if resolved:
        if ctx.filings:
            for i, f in enumerate(ctx.filings):
                w.add(
                    section="recent_filings",
                    kind="claim",
                    text=w.text(
                        "filing",
                        known_date=f.known_at.date().isoformat(),
                        event_date=f.event_time,
                        title=item_phrase(f.item_code, f.title),
                    ),
                    citations=[f.fact_id],
                    optional=i > 0,
                )
        else:
            w.add(
                section="recent_filings",
                kind="disclosure",
                disclosure_kind="no_recent_events",
                text=w.text("no_recent", days=RECENT_DAYS, date=date),
                disclosure=True,
            )

    # Financials
    if ctx.revenue is not None:
        cur = ctx.revenue.current
        cur_text, cur_num = _figure_numbers(cur)
        if ctx.revenue.prior is not None and ctx.revenue.prior.value != 0:
            prior = ctx.revenue.prior
            prior_text, prior_num = _figure_numbers(prior)
            g = pct_change(cur.value, prior.value)
            w.add(
                section="financials",
                kind="claim",
                text=w.text(
                    "revenue_yoy",
                    pe=cur.period_end,
                    cur=cur_text,
                    prior=prior_text,
                    dir="up" if g >= 0 else "down",
                    pct=f"{abs(g):.1f}",
                ),
                citations=[cur.fact_id, prior.fact_id],
                numbers=[
                    cur_num,
                    prior_num,
                    NumberRef(
                        value=g,
                        unit="percent",
                        precision=0.1,
                        derived="pct_change",
                        from_ids=[cur.fact_id, prior.fact_id],
                    ),
                ],
            )
        else:
            w.add(
                section="financials",
                kind="claim",
                text=w.text("revenue", pe=cur.period_end, cur=cur_text),
                citations=[cur.fact_id],
                numbers=[cur_num],
            )
        _conflict_sentences(w, ctx.revenue, "Revenue")
    if ctx.second is not None and ctx.revenue is not None:
        label = SECOND_LABELS[ctx.second.attribute]
        if ctx.second.current.period_end == ctx.revenue.current.period_end:
            n_before = len(w.out)
            val_text, val_num = _figure_numbers(ctx.second.current)
            w.add(
                section="financials",
                kind="claim",
                optional=True,
                text=w.text("second", label=label, label_lower=label.lower(), val=val_text),
                citations=[ctx.second.current.fact_id],
                numbers=[val_num],
            )
            if len(w.out) > n_before:
                cur_only = FigurePick(
                    ctx.second.attribute,
                    ctx.second.current,
                    None,
                    tuple(
                        c
                        for c in ctx.second.conflicts
                        if c.period_end == ctx.second.current.period_end
                    ),
                )
                _conflict_sentences(w, cur_only, label)

    # Coverage
    if coverage_is_thin(coverage) and not unresolved:
        slots = ", ".join(coverage.get("missing_slots") or []) or "not listed"
        w.add(
            section="financials",
            kind="disclosure",
            disclosure_kind="thin_coverage",
            text=w.text("thin", badge=coverage.get("badge"), slots=slots),
            disclosure=True,
        )

    # Deal risk
    for code, facts in sorted(risk_flags(ctx.case_facts, ctx.as_of).items()):
        label = FLAG_LABELS.get(code, code)
        w.add(
            section="risks",
            kind="risk",
            flag=code,
            text=w.text(
                "risk",
                flag_label=label,
                flag_label_lower=label.lower(),
                evidence="; ".join(_evidence(f) for f in facts),
            ),
            citations=[f["fact_id"] for f in facts],
        )

    # Discovery question. A dated anchor cites the filing it comes from.
    if resolved:
        first = ctx.filings[0] if ctx.filings else None
        w.add(
            section="questions",
            kind="question",
            optional=True,
            text=w.text(
                "question",
                role_title=title,
                anchor=first.known_at.date().isoformat() if first else "last quarter",
            ),
            citations=[first.fact_id] if first else [],
        )

    return Brief(
        case_id=case_id,
        version=version.name,
        run=run,
        account=ctx.account,
        as_of=ctx.as_of.strftime("%Y-%m-%dT%H:%M:%SZ"),
        meeting_role=meeting_role,
        user_persona=user_persona,
        sentences=w.out,
    )


def run_case(
    fx: Fixture,
    case: dict,
    version: Version,
    run: int,
    sampler_cfg: SamplerConfig | None = None,
    live: bool = False,
) -> Brief:
    inp = case["input"]
    ctx = build_context(
        fx,
        mode=version.context_mode,
        entity_id=inp.get("entity_id"),
        account=inp["account"],
        as_of=parse_z(inp["as_of"]),
        case_facts=inp.get("case_facts"),
        live=live,
    )
    return compose(
        ctx,
        case_id=case["case_id"],
        version=version,
        run=run,
        meeting_role=inp["meeting_role"],
        user_persona=inp["user_persona"],
        coverage=inp.get("coverage"),
        sampler_cfg=sampler_cfg,
    )
