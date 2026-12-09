"""Repository paths and small shared helpers."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[1]
FIXTURE = REPO / "data" / "fixture"
IMPORTS = REPO / "data" / "imports"
SCHEMAS = REPO / "schemas"
WORKFLOW = REPO / "workflows" / "exec_prep"
CASES = REPO / "evals" / "cases"
REGRESSIONS = REPO / "evals" / "regressions"
RUNS = REPO / "runs"
REPORTS = REPO / "reports"
SITE = REPO / "site"
FEEDBACK = REPO / "feedback"
GATE = REPO / "gate"


def iso_z(ts: object) -> str:
    """UTC instant as 'YYYY-MM-DDTHH:MM:SSZ'. Refuses naive values and sub-second parts."""
    t = pd.Timestamp(ts)
    if t.tzinfo is None:
        raise ValueError(f"naive timestamp {ts!r}")
    t = t.tz_convert("UTC")
    if t.microsecond or t.nanosecond:
        raise ValueError(f"sub-second timestamp {ts!r}")
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_z(s: str) -> pd.Timestamp:
    t = pd.Timestamp(s)
    if t.tzinfo is None:
        raise ValueError(f"naive timestamp {s!r}")
    return t.tz_convert("UTC")


def date_str(d: object) -> str:
    if isinstance(d, dt.datetime):
        return d.date().isoformat()
    if isinstance(d, dt.date):
        return d.isoformat()
    return pd.Timestamp(d).date().isoformat()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def stable_hash(*parts: object) -> str:
    """Hex sha256 of the parts joined by the unit separator."""
    return hashlib.sha256("\x1f".join(str(p) for p in parts).encode("utf-8")).hexdigest()


def write_json(path: Path, obj: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n", "utf-8")


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, sort_keys=True, ensure_ascii=False) + "\n")


def read_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def rel(path: Path) -> str:
    try:
        return path.resolve().relative_to(REPO).as_posix()
    except ValueError:
        return str(path)
