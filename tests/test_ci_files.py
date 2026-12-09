"""CI and the pull-request action: offline, no secrets, pinned to the expected actions."""

from __future__ import annotations

import yaml

from runner.paths import REPO

WF = REPO / ".github" / "workflows"


def _yaml(path):
    return yaml.safe_load(path.read_text("utf-8"))


# The first major of each JavaScript action that runs on Node 24 (Node 20 is retired).
NODE24_MAJOR = {"actions/checkout": 5, "astral-sh/setup-uv": 7}
UV_VERSION = "0.5.28"
RUST_VERSION = "1.100.1"


def _steps(doc: dict) -> list[dict]:
    return [s for job in doc["jobs"].values() for s in job["steps"]]


def test_actions_run_on_a_current_node_and_tools_are_pinned() -> None:
    for name in ("ci.yml", "shipcard-pr.yml"):
        steps = _steps(_yaml(WF / name))
        seen = set()
        for s in steps:
            action, _, ref = s.get("uses", "").partition("@")
            if action in NODE24_MAJOR:
                seen.add(action)
                assert ref.startswith("v") and int(ref[1:].split(".")[0]) >= NODE24_MAJOR[action]
            if action == "astral-sh/setup-uv":
                assert s["with"]["version"] == UV_VERSION, name
            if action == "dtolnay/rust-toolchain":
                assert str(s["with"]["toolchain"]) == RUST_VERSION, name
        assert seen == set(NODE24_MAJOR), name
    cargo = (REPO / "gate" / "Cargo.toml").read_text("utf-8")
    assert 'rust-version = "1.85"' in cargo


def test_ci_is_offline_and_uses_the_expected_actions() -> None:
    text = (WF / "ci.yml").read_text("utf-8")
    ci = _yaml(WF / "ci.yml")
    assert ci["permissions"] == {"contents": "read"}
    steps = ci["jobs"]["ci"]["steps"]
    checkout = next(s for s in steps if s.get("uses", "").startswith("actions/checkout@"))
    assert checkout["with"]["fetch-depth"] == 0, "the hygiene test reads every commit message"
    assert "secrets." not in text
    assert ci["env"]["SHIPCARD_LLM_OFFLINE"] == "1"
    runs = " ".join(s.get("run", "") for s in ci["jobs"]["ci"]["steps"])
    for target in ("lint", "format-check", "rust-fmt-check", "clippy", "rust-test",
                   "pipeline", "test", "results-check"):  # fmt: skip
        assert f"make {target}" in runs, target
    assert "make llm" not in runs
    assert "python -m runner.drift" in runs, "the drift check must cover untracked files"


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


def test_drift_check_sees_untracked_files(tmp_path, monkeypatch) -> None:
    """A new file the pipeline writes and nobody commits fails `make reproduce` and CI."""
    import subprocess

    from runner import drift

    def git(*args: str) -> None:
        subprocess.run(["git", "-C", str(tmp_path), *args], check=True, capture_output=True)

    git("init", "-q")
    monkeypatch.setattr(drift, "REPO", tmp_path)
    assert drift.main() == 0
    (tmp_path / "reports").mkdir()
    (tmp_path / "reports" / "new.md").write_text("new\n")
    assert drift.changed_files() == ["?? reports/new.md"]
    assert drift.main() == 1


def test_make_test_builds_the_gate_first() -> None:
    text = (REPO / "Makefile").read_text("utf-8")
    assert "\ntest: gate-build\n" in text
    assert "reproduce: pipeline results-check\n\t$(PY) -m runner.drift" in text
