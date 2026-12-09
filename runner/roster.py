"""SYNTHETIC leadership roster pinned to the timing of real Item 5.02 filings.

The SEC data in the fixture carries no names: the submissions JSON lists item codes and
dates, not who left or joined. A meeting-prep brief needs a named counterpart, so this module
generates SYNTHETIC personas:

- Every account starts with one persona per role, on record from the start of the window.
- Each real Item 5.02 filing ("Departure of Directors or Certain Officers; Election of
  Directors; Appointment of Certain Officers; ...") becomes, with probability P_ASSIGN, a
  SYNTHETIC seat change for one role: the holder leaves and a new persona takes the seat.
  The change takes the filing's real event date and real known_at, and links to the real
  filing as its timing source.

Names, roles, and successions are SYNTHETIC. The real filing supplies only the dates and the
link; what the filing actually says is not represented anywhere in this repository.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pyarrow as pa

from asofkit.store import write_parquet
from runner.paths import FIXTURE, stable_hash

ROLES = ("CEO", "CFO", "CIO", "COO")
ROLE_TITLES = {
    "CEO": "Chief Executive Officer",
    "CFO": "Chief Financial Officer",
    "CIO": "Chief Information Officer",
    "COO": "Chief Operating Officer",
}
SEED = 20261208
P_ASSIGN = 0.6  # ASSUMPTION: share of real Item 5.02 filings that become a SYNTHETIC seat change
BASELINE_KNOWN_AT = pd.Timestamp("2023-01-01T05:00:00Z")  # SYNTHETIC: roster on record
BASELINE_EVENT_DATE = "2022-12-30"
ROSTER_FILE = "roster_SYNTHETIC.parquet"

# Invented given names and family names. Combinations are SYNTHETIC personas.
FIRST = [
    "Avery",
    "Blake",
    "Camille",
    "Dorian",
    "Elena",
    "Farid",
    "Greta",
    "Hugo",
    "Imani",
    "Jonah",
    "Keira",
    "Lucas",
    "Mara",
    "Nikhil",
    "Odette",
    "Priya",
    "Quentin",
    "Rosa",
    "Soren",
    "Talia",
    "Umar",
    "Vera",
    "Wes",
    "Xiomara",
    "Yusuf",
    "Zara",
    "Anika",
    "Bram",
    "Celeste",
    "Dmitri",
    "Esme",
    "Felix",
]
LAST = [
    "Achterberg",
    "Bellweather",
    "Castellane",
    "Dunmore",
    "Eskridge",
    "Fairholm",
    "Galloway",
    "Hartigan",
    "Ingersoll",
    "Jessup",
    "Kestrel",
    "Lindqvist",
    "Marchetti",
    "Northcote",
    "Okafor",
    "Pemberton",
    "Quarles",
    "Ravensworth",
    "Stroud",
    "Thorvald",
    "Underhill",
    "Varga",
    "Whitcombe",
    "Yardley",
    "Zellner",
    "Ashdown",
    "Brightwater",
    "Coldfield",
    "Danforth",
    "Elsworth",
    "Fenwick",
    "Grimsby",
]

COLUMNS = [
    "fact_id",
    "entity_id",
    "role",
    "person",
    "predecessor",
    "change_type",
    "event_time",
    "known_at",
    "accession",
    "source_url",
    "is_synthetic",
]


def _rng(*parts: object) -> np.random.Generator:
    return np.random.default_rng(int(stable_hash(SEED, *parts)[:16], 16))


def roster_fact_id(entity_id: str, role: str, accession: str, person: str) -> str:
    return "ro_" + stable_hash("roster", entity_id, role, accession, person)[:16]


class _Names:
    def __init__(self) -> None:
        pool = [f"{f} {last}" for f in FIRST for last in LAST]
        order = _rng("names").permutation(len(pool))
        self._pool = [pool[i] for i in order]
        self._i = 0

    def next(self) -> str:
        name = self._pool[self._i]
        self._i += 1
        return name


def build_roster(events: pd.DataFrame, entity_ids: list[str]) -> pd.DataFrame:
    names = _Names()
    rows: list[dict] = []
    holder: dict[tuple[str, str], str] = {}
    for eid in sorted(entity_ids):
        for role in ROLES:
            person = names.next()
            holder[(eid, role)] = person
            rows.append(
                {
                    "fact_id": roster_fact_id(eid, role, "baseline", person),
                    "entity_id": eid,
                    "role": role,
                    "person": person,
                    "predecessor": None,
                    "change_type": "baseline",
                    "event_time": BASELINE_EVENT_DATE,
                    "known_at": BASELINE_KNOWN_AT,
                    "accession": None,
                    "source_url": None,
                    "is_synthetic": True,
                }
            )
    f502 = (
        events[events["item_code"] == "5.02"]
        .drop_duplicates("accession")
        .sort_values(["known_at", "accession"], kind="stable")
    )
    for r in f502.itertuples(index=False):
        rng = _rng("assign", r.accession)
        if rng.random() >= P_ASSIGN:
            continue
        role = ROLES[int(rng.integers(len(ROLES)))]
        person = names.next()
        prev = holder[(r.entity_id, role)]
        holder[(r.entity_id, role)] = person
        rows.append(
            {
                "fact_id": roster_fact_id(r.entity_id, role, r.accession, person),
                "entity_id": r.entity_id,
                "role": role,
                "person": person,
                "predecessor": prev,
                "change_type": "succession",
                "event_time": pd.Timestamp(r.event_time).date().isoformat(),
                "known_at": r.known_at,
                "accession": r.accession,
                "source_url": r.source_url,
                "is_synthetic": True,
            }
        )
    df = pd.DataFrame(rows, columns=COLUMNS)
    df["known_at"] = pd.to_datetime(df["known_at"], utc=True).astype("datetime64[us, UTC]")
    return df.sort_values(["entity_id", "role", "known_at", "fact_id"], kind="stable").reset_index(
        drop=True
    )


def write_roster(fixture=FIXTURE) -> pd.DataFrame:
    events = pd.read_parquet(fixture / "edgar_events.parquet")
    uni = pd.read_csv(fixture / "universe.csv", dtype=str)
    df = build_roster(events, list(uni["entity_id"]))
    schema = pa.schema(
        [
            ("fact_id", pa.string()),
            ("entity_id", pa.string()),
            ("role", pa.string()),
            ("person", pa.string()),
            ("predecessor", pa.string()),
            ("change_type", pa.string()),
            ("event_time", pa.string()),
            ("known_at", pa.timestamp("us", tz="UTC")),
            ("accession", pa.string()),
            ("source_url", pa.string()),
            ("is_synthetic", pa.bool_()),
        ]
    )
    write_parquet(
        pa.Table.from_pandas(df, schema=schema, preserve_index=False), fixture / ROSTER_FILE
    )
    return df


def load_roster(fixture=FIXTURE) -> pd.DataFrame:
    return pd.read_parquet(fixture / ROSTER_FILE)
