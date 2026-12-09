"""The output contract of the meeting-prep brief (pydantic models, exported as JSON Schema).

A brief is a list of sentences. Every sentence says what kind it is:

- `claim`: a factual statement about the account. Needs at least one citation (a fact id).
  Numbers and named people inside it are listed separately so the gate can check them
  against the cited rows.
- `disclosure`: a caveat the seller must see (thin coverage, no recent filings, conflicting
  figures, a role not on record, an unresolved account). Carries `disclosure_kind`.
- `risk`: a deal-risk flag from the loss taxonomy, with the facts behind it.
- `framing` and `question`: no factual content (a heading line, a discovery question).
"""

from __future__ import annotations

import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from runner.paths import SCHEMAS

SentenceKind = Literal["claim", "disclosure", "risk", "framing", "question"]
Section = Literal["headline", "leadership", "recent_filings", "financials", "risks", "questions"]
DisclosureKind = Literal[
    "thin_coverage",
    "no_recent_events",
    "conflicting_figures",
    "persona_not_on_record",
    "unresolved_account",
]


class NumberRef(BaseModel):
    model_config = ConfigDict(extra="forbid")
    value: float = Field(description="The number as stated, in base units (USD, percent).")
    unit: Literal["USD", "percent"]
    precision: float = Field(gt=0, description="Rounding step of the stated number.")
    fact_id: str | None = None
    derived: Literal["pct_change"] | None = None
    from_ids: list[str] = Field(default_factory=list, description="[new, old] for pct_change")


class PersonRef(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    role: str
    fact_id: str


class Sentence(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    section: Section
    kind: SentenceKind
    text: str
    citations: list[str] = Field(default_factory=list)
    numbers: list[NumberRef] = Field(default_factory=list)
    people: list[PersonRef] = Field(default_factory=list)
    disclosure_kind: DisclosureKind | None = None
    flag: str | None = None
    optional: bool = False


class Brief(BaseModel):
    model_config = ConfigDict(extra="forbid")
    case_id: str
    workflow: Literal["exec_prep"] = "exec_prep"
    version: str
    run: int
    account: str
    as_of: str
    meeting_role: str
    user_persona: Literal["AE", "SE", "CRO"]
    sentences: list[Sentence]

    def words(self) -> int:
        return sum(len(s.text.split()) for s in self.sentences)


def export_schema() -> None:
    SCHEMAS.mkdir(parents=True, exist_ok=True)
    schema = Brief.model_json_schema()
    schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    schema["title"] = "exec_prep brief (output contract)"
    (SCHEMAS / "brief.schema.json").write_text(
        json.dumps(schema, indent=2, sort_keys=True) + "\n", "utf-8"
    )
