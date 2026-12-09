"""Build the 12-company as-of fixture from the SEC data that `backcast` committed at a tag.

Maintainer command (needs the sibling `backcast` repository):

    make fixture          # uv run python -m runner.fixture --backcast ../backcast

The data is read from the tagged commit with `git archive`, never from backcast's working
tree, so the fixture is reproducible while backcast keeps changing. Everything written here is
real public SEC data (derived values, dates, accession numbers, links). Nothing is synthetic.
"""

from __future__ import annotations

import argparse
import io
import json
import subprocess
import tarfile
import tempfile
from pathlib import Path

import pandas as pd
import pyarrow as pa

from asofkit.store import write_parquet
from runner.paths import FIXTURE, REPO, sha256_file, write_json

TAG = "asofkit-v0.1.0"
SOURCE_REPO = "backcast"

# Twelve of backcast's 30 companies. Chosen so the eval set can draw every trap from real
# filings: officer-change (Item 5.02) filings that reach EDGAR after a weekly refresh
# boundary, re-reported (recast) prior-period figures, figures that disagree across XBRL
# concepts, and accounts with few XBRL attributes. Seven sectors. None of the excluded names
# appear in the upstream universe.
TICKERS = (
    "AMD",
    "INTC",
    "MU",
    "MMM",
    "EMR",
    "CAT",
    "JNJ",
    "PFE",
    "PEP",
    "HD",
    "FDX",
    "ALL",
)

UPSTREAM_FILES = {
    "universe": "data/public/universe.csv",
    "entities": "data/public/entities.parquet",
    "events": "data/public/edgar_events.parquet",
    "facts": "data/public/xbrl_facts.parquet",
    "filings": "data/public/filings.parquet",
    "manifest": "data/public/MANIFEST.json",
}

OUTPUT_FILES = {
    "universe": "universe.csv",
    "entities": "entities.parquet",
    "events": "edgar_events.parquet",
    "facts": "xbrl_facts.parquet",
    "filings": "filings.parquet",
}


def _git(repo: Path, *args: str) -> bytes:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, check=True).stdout


def extract_tag(backcast: Path, tag: str, dest: Path) -> str:
    """Extract data/public at the tag into dest and return the tag's commit SHA."""
    sha = _git(backcast, "rev-list", "-n1", tag).decode().strip()
    blob = _git(backcast, "archive", tag, "data/public")
    with tarfile.open(fileobj=io.BytesIO(blob)) as tar:
        tar.extractall(dest, filter="data")
    return sha


def pseudonyms(ciks: list[str]) -> dict[str, str]:
    """Co-01 .. Co-12 in CIK order. Rendered pages show pseudonyms, never names.

    The prefix differs from backcast's "Acct-NN" so the two numbering schemes cannot be
    confused; imported producer ids are namespaced ("backcast:Acct-14").
    """
    return {cik: f"Co-{i:02d}" for i, cik in enumerate(sorted(ciks), 1)}


def _write(df: pd.DataFrame, path: Path) -> None:
    write_parquet(pa.Table.from_pandas(df, preserve_index=False), path)


def build(backcast: Path, tag: str = TAG, out: Path = FIXTURE) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        sha = extract_tag(backcast, tag, root)
        src = {k: root / v for k, v in UPSTREAM_FILES.items()}
        upstream_manifest = json.loads(src["manifest"].read_text("utf-8"))

        uni = pd.read_csv(src["universe"], dtype=str, keep_default_na=False)
        missing = sorted(set(TICKERS) - set(uni["ticker"]))
        if missing:
            raise SystemExit(f"tickers not in the upstream universe: {missing}")
        uni = uni[uni["ticker"].isin(TICKERS)].copy()
        names = pseudonyms(list(uni["cik"]))
        uni["pseudonym"] = uni["cik"].map(names)
        uni["entity_id"] = "cik:" + uni["cik"]
        uni = uni.sort_values("cik")[
            ["entity_id", "cik", "ticker", "name", "sic", "sic_description", "sector_bucket"]
            + ["pseudonym"]
        ]
        ids = set(uni["entity_id"])

        out.mkdir(parents=True, exist_ok=True)
        uni.to_csv(out / OUTPUT_FILES["universe"], index=False, lineterminator="\n")
        for key in ("entities", "events", "facts", "filings"):
            df = pd.read_parquet(src[key])
            df = df[df["entity_id"].isin(ids)].reset_index(drop=True)
            _write(df, out / OUTPUT_FILES[key])

        provenance = {
            "source_repo": SOURCE_REPO,
            "tag": tag,
            "commit": sha,
            "method": f"git -C {SOURCE_REPO} archive {tag} data/public",
            "tickers": list(TICKERS),
            "upstream_sha256": {
                v: upstream_manifest.get("files", {}).get(Path(v).name, {}).get("sha256")
                if isinstance(upstream_manifest.get("files"), dict)
                else None
                for v in UPSTREAM_FILES.values()
                if not v.endswith("MANIFEST.json")
            },
            "note": "Real SEC EDGAR data, filtered to 12 companies. Unchanged values.",
        }
        write_json(out / "PROVENANCE.json", provenance)
    return provenance


# Not in the manifest: the manifest itself, the README, and the fact index, which `make derive`
# rebuilds from the files listed here and which is not committed.
UNLISTED = {"MANIFEST.json", "README.md", "fact_index.jsonl"}


def write_manifest(out: Path = FIXTURE) -> dict:
    files = sorted(p for p in out.iterdir() if p.is_file() and p.name not in UNLISTED)
    manifest = {p.name: sha256_file(p) for p in files}
    write_json(out / "MANIFEST.json", manifest)
    return manifest


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--backcast", type=Path, default=REPO.parent / "backcast")
    ap.add_argument("--tag", default=TAG)
    args = ap.parse_args(argv)
    if not (args.backcast / ".git").exists():
        raise SystemExit(
            f"make fixture needs the sibling backcast repository at {args.backcast.name}/ next "
            "to this one (pass --backcast). The committed fixture in data/fixture is complete; "
            "most users never rebuild it."
        )
    try:
        prov = build(args.backcast, args.tag)
    except subprocess.CalledProcessError as e:
        err = (e.stderr or b"").decode("utf-8", "replace").strip()
        raise SystemExit(f"could not read tag {args.tag} from backcast: {err}") from None
    write_manifest()
    print(f"fixture built from {SOURCE_REPO}@{prov['tag']} ({prov['commit'][:12]})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
