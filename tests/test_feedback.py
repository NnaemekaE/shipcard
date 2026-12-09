"""The SYNTHETIC seller-event stream and the weekly quality line."""

from __future__ import annotations

import pandas as pd

from feedback.generator import EVENTS_FILE, load_params, react
from feedback.weekly import COLUMNS, weekly_line
from runner.paths import REPORTS


def _events() -> pd.DataFrame:
    return pd.read_parquet(EVENTS_FILE)


def test_events_are_synthetic_and_named_so() -> None:
    ev = _events()
    assert "SYNTHETIC" in EVENTS_FILE.name
    assert ev["is_synthetic"].all()
    assert set(ev["reaction"]) <= {"accepted", "adjusted", "dismissed"}
    dismissed = ev[ev["reaction"] == "dismissed"]
    assert dismissed["reason"].notna().all()


def test_only_visible_errors_are_exported() -> None:
    ev = _events()
    exp = ev[ev["exported"]]
    assert len(exp) > 0
    assert (exp["reaction"] == "dismissed").all()
    assert exp["reason"].isin(["wrong_fact", "stale"]).all()
    assert exp["visible_error"].all()
    assert exp["regression_case_id"].notna().all()


def test_weekly_line_matches_the_events() -> None:
    ev = _events()
    line = weekly_line(ev)
    assert list(line.columns) == COLUMNS
    assert line["shown"].sum() == len(ev)
    assert line["exported"].sum() == int(ev["exported"].sum())
    for col in ("check_pass_rate", "uncorrected_use_rate", "dismissal_rate", "repeat_error_rate"):
        assert line[col].between(0, 1).all(), col
    assert line.iloc[0]["repeat_error_rate"] == 0.0  # nothing exported before week 1


def test_repeat_error_rate_counts_classes_exported_earlier() -> None:
    base = {
        "meeting_role": "CFO",
        "user_persona": "AE",
        "version": "v0",
        "visible_error": True,
        "reason": "stale",
        "regression_case_id": None,
    }
    rows = [
        {
            **base,
            "week": 1,
            "week_start": "2025-01-06",
            "meeting_id": "a",
            "checks_passed": False,
            "failed_classes": "D6:roster",
            "reaction": "dismissed",
            "exported": True,
        },
        {
            **base,
            "week": 2,
            "week_start": "2025-01-13",
            "meeting_id": "b",
            "checks_passed": False,
            "failed_classes": "D6:roster",
            "reaction": "accepted",
            "exported": False,
        },
        {
            **base,
            "week": 2,
            "week_start": "2025-01-13",
            "meeting_id": "c",
            "checks_passed": False,
            "failed_classes": "D5:thin_coverage",
            "reaction": "accepted",
            "exported": False,
        },
    ]
    line = weekly_line(pd.DataFrame(rows))
    assert list(line["repeat_error_rate"]) == [0.0, 0.5]
    assert list(line["exported"]) == [1, 0]


def test_reactions_are_seeded() -> None:
    p = load_params()
    a = [react(p, f"case-{i}", ["D6:roster"]) for i in range(50)]
    b = [react(p, f"case-{i}", ["D6:roster"]) for i in range(50)]
    assert a == b


def test_weekly_csv_is_labeled_synthetic() -> None:
    df = pd.read_csv(REPORTS / "weekly_SYNTHETIC.csv")
    assert df["is_synthetic"].all()
    assert "SYNTHETIC" in (REPORTS / "weekly_SYNTHETIC.md").read_text()
