"""Cross-repository imports: schema validation, provenance stamp, FIXTURE fallback."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import subprocess
from pathlib import Path

import pytest

from runner.imports import CONTRACTS, ImportPending, import_contract, load, status, validate

NOW = dt.datetime(2026, 1, 5, 12, 0, tzinfo=dt.UTC)
# A throwaway identity for commits in temporary repositories (never the global config).
_KEY = "user." + "em" + "ail"
GIT_ID = ["-c", "user.name=test", "-c", f"{_KEY}=test" + "@" + "example.invalid"]


def _producer(root: Path, name: str, files: dict[str, bytes], commit: bool = True) -> Path:
    repo = root / name
    repo.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    for rel, data in files.items():
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_bytes(data)
    if commit:
        subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True)
        subprocess.run(
            ["git", "-C", str(repo), *GIT_ID, "commit", "-q", "-m", "export"], check=True
        )
    return repo


def _fixture_bytes(name: str) -> bytes:
    return CONTRACTS[name].fixture.read_bytes()


@pytest.mark.parametrize("name", sorted(CONTRACTS))
def test_fixture_is_schema_valid_and_labeled(name: str) -> None:
    c = CONTRACTS[name]
    assert c.fixture.name.startswith("FIXTURE_")
    got = load(name, base=c.fixture.parent / "no-such-dir")
    assert got.source == "FIXTURE"
    rows = got.data if c.jsonl else got.data["criteria"]
    assert rows, "a fixture must not be empty"
    labels = [r.get("label") for r in got.data] if c.jsonl else [got.data.get("label")]
    assert set(labels) == {"FIXTURE"}


def test_import_writes_file_and_provenance_stamp(tmp_path: Path) -> None:
    c = CONTRACTS["deal_risk_cases"]
    data = _fixture_bytes(c.name)
    repo = _producer(tmp_path / "siblings", "backcast", {c.path: data})
    sha = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True, check=True
    ).stdout.strip()
    base = tmp_path / "imports"
    stamp = import_contract(c, tmp_path / "siblings", now=NOW, base=base)
    assert stamp == {
        "contract": "deal_risk_cases",
        "producer_repo": "backcast",
        "producer_path": "exports/deal_risk_cases.jsonl",
        "producer_git_sha": sha,
        "sha256": hashlib.sha256(data).hexdigest(),
        "imported_at_utc": "2026-01-05T12:00:00Z",
        "rows": len(data.decode().splitlines()),
        "schema": "schemas/deal_risk_cases.schema.json",
    }
    assert (base / "deal_risk_cases.jsonl").read_bytes() == data
    on_disk = json.loads((base / "deal_risk_cases.jsonl.provenance.json").read_text())
    assert on_disk == stamp
    got = load(c.name, base=base)
    assert got.source == "IMPORT"
    assert got.provenance["producer_git_sha"] == sha
    assert status(base)["deal_risk_cases"].startswith("imported from backcast@")


def test_import_reads_the_commit_not_the_working_tree(tmp_path: Path) -> None:
    c = CONTRACTS["accepted_judges"]
    data = _fixture_bytes(c.name)
    repo = _producer(tmp_path / "siblings", "two-bars", {c.path: data})
    (repo / c.path).write_text("not json", "utf-8")  # uncommitted edit
    base = tmp_path / "imports"
    import_contract(c, tmp_path / "siblings", now=NOW, base=base)
    assert (base / "accepted_judges.json").read_bytes() == data


def test_uncommitted_producer_file_is_import_pending(tmp_path: Path) -> None:
    c = CONTRACTS["thin_coverage_accounts"]
    _producer(tmp_path / "siblings", "territory-health", {"README.md": b"x\n"})
    (tmp_path / "siblings" / "territory-health" / "exports").mkdir()
    (tmp_path / "siblings" / "territory-health" / c.path).write_bytes(_fixture_bytes(c.name))
    with pytest.raises(ImportPending):
        import_contract(c, tmp_path / "siblings", now=NOW, base=tmp_path / "imports")
    assert load(c.name, base=tmp_path / "imports").source == "FIXTURE"
    assert status(tmp_path / "imports")[c.name] == "import pending (FIXTURE in use)"


def test_missing_producer_is_import_pending(tmp_path: Path) -> None:
    with pytest.raises(ImportPending):
        import_contract(CONTRACTS["deal_risk_cases"], tmp_path, base=tmp_path / "imports")


def test_invalid_producer_file_is_rejected(tmp_path: Path) -> None:
    c = CONTRACTS["thin_coverage_accounts"]
    bad = json.dumps({"raw_name": "X", "badge": "Low"}).encode() + b"\n"
    _producer(tmp_path / "siblings", "territory-health", {c.path: bad})
    with pytest.raises(ValueError, match="thin_coverage_accounts item 0"):
        import_contract(c, tmp_path / "siblings", now=NOW, base=tmp_path / "imports")
    assert not (tmp_path / "imports" / "thin_coverage_accounts.jsonl").exists()


def test_tampered_import_fails_its_stamp(tmp_path: Path) -> None:
    c = CONTRACTS["accepted_judges"]
    _producer(tmp_path / "siblings", "two-bars", {c.path: _fixture_bytes(c.name)})
    base = tmp_path / "imports"
    import_contract(c, tmp_path / "siblings", now=NOW, base=base)
    (base / "accepted_judges.json").write_bytes(_fixture_bytes(c.name) + b" ")
    with pytest.raises(ValueError, match="provenance sha256"):
        load(c.name, base=base)


def test_accepted_judge_needs_a_kappa_bound() -> None:
    c = CONTRACTS["accepted_judges"]
    row = {
        "id": "c2_why_now",
        "name": "Why-now tied to a dated event",
        "status": "ACCEPTED",
        "kappa": 0.7,
        "kappa_ci_low": 0.4,
        "kappa_ci_high": 0.9,
        "reason": "test",
    }
    with pytest.raises(ValueError):
        validate(c, {"criteria": [row]})
    validate(c, {"criteria": [{**row, "kappa_ci_low": 0.61}]})


def test_committed_imports_dir_holds_no_stale_import() -> None:
    """Until a producer commits its export, nothing but fixtures lives in data/imports."""
    for c in CONTRACTS.values():
        if c.imported().exists():
            assert c.provenance().exists(), f"{c.imported()} has no provenance stamp"


@pytest.mark.parametrize("name", sorted(CONTRACTS))
def test_committed_import_is_stamped_with_repo_commit_and_sha256(name: str) -> None:
    """Every committed import names its producer repository, the producer commit, and the
    file's sha256. A stamp never records a local filesystem path."""
    c = CONTRACTS[name]
    got = load(name)
    assert got.source == "IMPORT", f"{name}: run make import"
    stamp = got.provenance
    assert stamp["producer_repo"] == c.producer
    assert stamp["producer_path"] == c.path
    assert len(stamp["producer_git_sha"]) == 40
    assert set(stamp["producer_git_sha"]) <= set("0123456789abcdef")
    assert stamp["sha256"] == hashlib.sha256(c.imported().read_bytes()).hexdigest()
    for value in stamp.values():
        text = str(value)
        assert not text.startswith(("/", "~")) and ":\\" not in text, value
