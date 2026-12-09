"""The weekly quality line, from the SYNTHETIC seller-event stream.

Per week: the version served, briefs shown, blocking-check pass rate, uncorrected-use rate
(accepted without edits, divided by shown), dismissal rate, top dismissal reason, regression
cases exported, and the repeat-error rate: the share of briefs shown that carry an error class
already exported to evals/regressions/ in an earlier week. A fixed error class that comes back
shows up here first. Week 1 has no earlier export, so its repeat-error rate is 0 by
definition; means of that rate start at week 2.

All rates are computed on SYNTHETIC events and are labeled SYNTHETIC wherever they appear.
"""

from __future__ import annotations

import pandas as pd

from feedback.generator import EVENTS_FILE, VISIBLE
from runner.paths import REPORTS

COLUMNS = [
    "week",
    "week_start",
    "version",
    "shown",
    "check_pass_rate",
    "uncorrected_use_rate",
    "dismissal_rate",
    "top_dismissal_reason",
    "exported",
    "repeat_error_rate",
]


def _visible(classes: str) -> set[str]:
    return {c for c in classes.split(",") if c and c.split(":", 1)[0] in VISIBLE}


def weekly_line(events: pd.DataFrame | None = None, digits: int | None = 3) -> pd.DataFrame:
    """One row per week. Rates are rounded to `digits` for display; pass None to keep them
    exact (means over weeks are taken from exact rates, never from rounded ones)."""
    df = events if events is not None else pd.read_parquet(EVENTS_FILE)

    def r(x: float) -> float:
        return x if digits is None else round(x, digits)

    out = []
    exported_classes: set[str] = set()
    for week, g in df.sort_values(["week", "meeting_id"]).groupby("week", sort=True):
        shown = len(g)
        dismissed = g[g["reaction"] == "dismissed"]
        reasons = dismissed["reason"].value_counts()
        top = ""
        if not reasons.empty:
            best = reasons.max()
            top = sorted(r for r, n in reasons.items() if n == best)[0]
        repeat = sum(bool(_visible(c) & exported_classes) for c in g["failed_classes"])
        out.append(
            {
                "week": int(week),
                "week_start": g["week_start"].iloc[0],
                "version": ",".join(sorted(g["version"].unique())),
                "shown": shown,
                "check_pass_rate": r(float(g["checks_passed"].mean())),
                "uncorrected_use_rate": r(float((g["reaction"] == "accepted").mean())),
                "dismissal_rate": r(len(dismissed) / shown),
                "top_dismissal_reason": top,
                "exported": int(g["exported"].sum()),
                "repeat_error_rate": r(repeat / shown),
            }
        )
        for c in g.loc[g["exported"], "failed_classes"]:
            exported_classes |= _visible(c)
    return pd.DataFrame(out, columns=COLUMNS)


def to_markdown(line: pd.DataFrame) -> str:
    head = "| " + " | ".join(COLUMNS) + " |"
    sep = "|" + "---|" * len(COLUMNS)
    rows = []
    for r in line.itertuples(index=False):
        cells = [str(getattr(r, c)) if getattr(r, c) != "" else "none" for c in COLUMNS]
        rows.append("| " + " | ".join(cells) + " |")
    return "\n".join([head, sep, *rows])


def main() -> int:
    line = weekly_line()
    REPORTS.mkdir(parents=True, exist_ok=True)
    line.assign(is_synthetic=True).to_csv(
        REPORTS / "weekly_SYNTHETIC.csv", index=False, lineterminator="\n"
    )
    text = (
        "# Weekly quality line (SYNTHETIC)\n\n"
        "Computed by `make feedback` from feedback/SYNTHETIC_events.parquet. Every seller event "
        "is SYNTHETIC, drawn from ASSUMPTION rates in feedback/params.yaml; the brief checks "
        "are real gate checks on reference-workflow briefs. v0 (event-date context) serves "
        "weeks 1 to 6, v1 (known-at context) from week 7.\n\n" + to_markdown(line) + "\n"
    )
    (REPORTS / "weekly_SYNTHETIC.md").write_text(text, "utf-8")
    print(to_markdown(line))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
