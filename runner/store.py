"""Read-only access to the fixture: the asofkit store plus the SYNTHETIC roster."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import pandas as pd

from asofkit import ITEM_TITLES, AsOfStore, parse_method, with_row_ids
from runner.paths import FIXTURE
from runner.roster import load_roster

ANNUAL_DAYS = (350, 380)  # a fiscal year in XBRL duration terms (52/53-week years included)
SKIP_ITEMS = {"9.01"}  # "Financial Statements and Exhibits" travels with other items


@dataclass(frozen=True)
class Fixture:
    root: Path
    store: AsOfStore
    universe: pd.DataFrame
    events: pd.DataFrame  # every event row, with row_id
    facts: pd.DataFrame  # every XBRL row, with row_id, concept, form, days
    roster: pd.DataFrame  # SYNTHETIC

    def pseudonym(self, entity_id: str) -> str:
        return str(self.universe.loc[self.universe["entity_id"] == entity_id, "pseudonym"].iloc[0])

    def sic(self, entity_id: str) -> str:
        return str(self.universe.loc[self.universe["entity_id"] == entity_id, "sic"].iloc[0])

    @property
    def entity_ids(self) -> list[str]:
        return sorted(self.universe["entity_id"])


def enrich_facts(facts: pd.DataFrame) -> pd.DataFrame:
    df = with_row_ids("facts", facts)
    parsed = df["method"].map(parse_method)
    df["concept"] = parsed.map(lambda d: d.get("concept", ""))
    df["form"] = parsed.map(lambda d: d.get("form", ""))
    ps = pd.to_datetime(df["period_start"])
    pe = pd.to_datetime(df["period_end"])
    df["days"] = (pe - ps).dt.days
    return df


def enrich_events(events: pd.DataFrame) -> pd.DataFrame:
    df = with_row_ids("events", events)
    df["item_title"] = df["item_code"].map(lambda c: ITEM_TITLES.get(c, c))
    return df


@lru_cache(maxsize=4)
def load_fixture(root: Path = FIXTURE) -> Fixture:
    store = AsOfStore.from_parquet(
        events=root / "edgar_events.parquet",
        facts=root / "xbrl_facts.parquet",
        entities=root / "entities.parquet",
    )
    universe = pd.read_csv(root / "universe.csv", dtype=str, keep_default_na=False)
    events = enrich_events(pd.read_parquet(root / "edgar_events.parquet"))
    facts = enrich_facts(pd.read_parquet(root / "xbrl_facts.parquet"))
    roster = load_roster(root)
    return Fixture(root, store, universe, events, facts, roster)


def is_annual(days: pd.Series) -> pd.Series:
    return days.between(*ANNUAL_DAYS)
