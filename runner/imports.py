"""Cross-repository imports (`make import`) with a FIXTURE fallback.

Three files come from sibling repositories:

| contract | producer | file |
|---|---|---|
| deal_risk_cases | backcast | exports/deal_risk_cases.jsonl |
| thin_coverage_accounts | territory-health | exports/thin_coverage_accounts.jsonl |
| accepted_judges | two-bars | exports/accepted_judges.json |

`make import` reads each file from the producer's committed HEAD (`git show HEAD:<path>`),
validates it against the JSON Schema in schemas/, and writes it to data/imports/ with a
provenance stamp: producer repo, producer git SHA, file sha256, import time (UTC).

When a producer file does not exist yet, nothing is imported and the loaders fall back to a
tiny schema-valid file in data/imports/fixtures/ whose name starts with FIXTURE. Every case
built from a fixture says so, and RESULTS.md reports "import pending".
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import subprocess
from dataclasses import dataclass
from pathlib import Path

import jsonschema

from runner.paths import IMPORTS, REPO, SCHEMAS, rel, write_json


@dataclass(frozen=True)
class Contract:
    name: str
    producer: str
    path: str  # inside the producer repository
    jsonl: bool

    @property
    def filename(self) -> str:
        return Path(self.path).name

    @property
    def schema_path(self) -> Path:
        return SCHEMAS / f"{self.name}.schema.json"

    def imported(self, base: Path = IMPORTS) -> Path:
        return base / self.filename

    def provenance(self, base: Path = IMPORTS) -> Path:
        return base / f"{self.filename}.provenance.json"

    @property
    def fixture(self) -> Path:
        return IMPORTS / "fixtures" / f"FIXTURE_{self.filename}"


CONTRACTS = {
    c.name: c
    for c in (
        Contract("deal_risk_cases", "backcast", "exports/deal_risk_cases.jsonl", True),
        Contract(
            "thin_coverage_accounts",
            "territory-health",
            "exports/thin_coverage_accounts.jsonl",
            True,
        ),
        Contract("accepted_judges", "two-bars", "exports/accepted_judges.json", False),
    )
}


class ImportPending(RuntimeError):
    """The producer has not committed the file yet."""


def parse(contract: Contract, data: bytes) -> list[dict] | dict:
    text = data.decode("utf-8")
    if contract.jsonl:
        return [json.loads(line) for line in text.splitlines() if line.strip()]
    return json.loads(text)


def validate(contract: Contract, obj: list[dict] | dict) -> None:
    schema = json.loads(contract.schema_path.read_text("utf-8"))
    items = obj if contract.jsonl else [obj]
    for i, item in enumerate(items):
        try:
            jsonschema.validate(item, schema)
        except jsonschema.ValidationError as e:
            raise ValueError(f"{contract.name} item {i}: {e.message}") from e


def _git(repo: Path, *args: str) -> bytes:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, check=True).stdout


def fetch_committed(contract: Contract, root: Path) -> tuple[bytes, str]:
    repo = root / contract.producer
    if not (repo / ".git").exists():
        raise ImportPending(f"{contract.producer} not found at {repo}")
    try:
        sha = _git(repo, "rev-parse", "HEAD").decode().strip()
        data = _git(repo, "show", f"{sha}:{contract.path}")
    except subprocess.CalledProcessError as e:
        raise ImportPending(f"{contract.producer} has no committed {contract.path}") from e
    return data, sha


def import_contract(
    contract: Contract, root: Path, now: dt.datetime | None = None, base: Path = IMPORTS
) -> dict:
    data, sha = fetch_committed(contract, root)
    obj = parse(contract, data)
    validate(contract, obj)
    base.mkdir(parents=True, exist_ok=True)
    contract.imported(base).write_bytes(data)
    stamp = {
        "contract": contract.name,
        "producer_repo": contract.producer,
        "producer_path": contract.path,
        "producer_git_sha": sha,
        "sha256": hashlib.sha256(data).hexdigest(),
        "imported_at_utc": (now or dt.datetime.now(dt.UTC)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "rows": len(obj) if contract.jsonl else len(obj.get("criteria", [])),
        "schema": contract.schema_path.relative_to(REPO).as_posix(),
    }
    write_json(contract.provenance(base), stamp)
    return stamp


@dataclass(frozen=True)
class Loaded:
    contract: str
    source: str  # "IMPORT" or "FIXTURE"
    data: list[dict] | dict
    provenance: dict | None
    path: str


def load(name: str, base: Path = IMPORTS) -> Loaded:
    """Imported file when present and stamped, else the FIXTURE."""
    c = CONTRACTS[name]
    imported, provenance = c.imported(base), c.provenance(base)
    if imported.exists() and provenance.exists():
        data = imported.read_bytes()
        prov = json.loads(provenance.read_text("utf-8"))
        if hashlib.sha256(data).hexdigest() != prov.get("sha256"):
            raise ValueError(f"{imported} does not match its provenance sha256")
        obj = parse(c, data)
        validate(c, obj)
        return Loaded(name, "IMPORT", obj, prov, rel(imported))
    obj = parse(c, c.fixture.read_bytes())
    validate(c, obj)
    return Loaded(name, "FIXTURE", obj, None, rel(c.fixture))


def status(base: Path = IMPORTS) -> dict[str, str]:
    out = {}
    for name in CONTRACTS:
        got = load(name, base)
        if got.source == "IMPORT":
            out[name] = (
                f"imported from {got.provenance['producer_repo']}@"
                + (got.provenance["producer_git_sha"][:12])
            )
        else:
            out[name] = "import pending (FIXTURE in use)"
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Import producer files from sibling repositories.")
    ap.add_argument("--root", type=Path, default=REPO.parent, help="directory holding siblings")
    ap.add_argument("--which", choices=sorted(CONTRACTS), help="print the file in use and exit")
    ap.add_argument("--status", action="store_true", help="print each contract's status and exit")
    args = ap.parse_args(argv)
    if args.which:
        print(load(args.which).path)
        return 0
    if args.status:
        for name, state in status().items():
            print(f"{name}: {state}")
        return 0
    for c in CONTRACTS.values():
        try:
            stamp = import_contract(c, args.root)
            sha = stamp["producer_git_sha"][:12]
            print(f"{c.name}: imported {stamp['rows']} rows from {c.producer}@{sha}")
        except ImportPending as e:
            print(f"{c.name}: import pending ({e}); the FIXTURE stays in use")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
