"""Rebuild the derived fixture files offline (`make derive`).

Writes data/fixture/roster_SYNTHETIC.parquet and data/fixture/fact_index.jsonl from the
committed SEC fixture, then refreshes data/fixture/MANIFEST.json. Deterministic: running it
twice gives the same bytes, and a test checks that the committed files match.
"""

from __future__ import annotations

from runner.factindex import write_index
from runner.fixture import write_manifest
from runner.roster import write_roster
from runner.store import load_fixture


def main() -> int:
    roster = write_roster()
    load_fixture.cache_clear()
    n = write_index()
    write_manifest()
    print(f"roster rows (SYNTHETIC): {len(roster)}; fact index rows: {n}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
