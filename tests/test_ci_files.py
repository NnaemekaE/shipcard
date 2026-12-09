"""CI and the pull-request action: offline, no secrets, pinned to the expected actions."""

from __future__ import annotations

import yaml

from runner.paths import REPO

WF = REPO / ".github" / "workflows"


def _yaml(path):
    return yaml.safe_load(path.read_text("utf-8"))


def test_ci_is_offline_and_uses_the_expected_actions() -> None:
    text = (WF / "ci.yml").read_text("utf-8")
    ci = _yaml(WF / "ci.yml")
    assert ci["permissions"] == {"contents": "read"}
    uses = [s.get("uses", "") for s in ci["jobs"]["ci"]["steps"]]
    assert "actions/checkout@v4" in uses
    assert any(u.startswith("astral-sh/setup-uv@") for u in uses)
    assert "dtolnay/rust-toolchain@stable" in uses
    assert "secrets." not in text
    assert ci["env"]["SHIPCARD_LLM_OFFLINE"] == "1"
    runs = " ".join(s.get("run", "") for s in ci["jobs"]["ci"]["steps"])
    for target in ("lint", "format-check", "rust-fmt-check", "clippy", "rust-test",
                   "pipeline", "test", "results-check"):  # fmt: skip
        assert f"make {target}" in runs, target
    assert "make llm" not in runs


def test_pr_workflow_posts_the_card_with_the_default_token() -> None:
    text = (WF / "shipcard-pr.yml").read_text("utf-8")
    pr = _yaml(WF / "shipcard-pr.yml")
    on = pr.get("on", pr.get(True))
    assert "workflows/*.yaml" in on["pull_request"]["paths"]
    assert pr["permissions"]["pull-requests"] == "write"
    assert "GITHUB_TOKEN" in text
    for name in ("ANTHROPIC", "OPENAI"):
        assert name not in text
    action = _yaml(REPO / ".github" / "actions" / "shipcard" / "action.yml")
    assert action["runs"]["using"] == "composite"
