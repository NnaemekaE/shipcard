"""What the model would see on `make llm`, checked offline. No test calls a model."""

from __future__ import annotations

import json
import re

import pytest

from runner.llm_client import (
    CachedClient,
    FakeProvider,
    LLMError,
    OpenAICompatible,
    provider_from_env,
    require_credentials,
)
from runner.paths import REPO
from runner.run import (
    all_cases,
    build_request,
    contamination_probe,
    names_real_company,
    probe_request,
)
from runner.store import Fixture
from runner.workflow import load_versions

LEAKY_KEYS = ("sic", "raw_name", "resolved_id", "source_url", "deal_flag_rules", "is_thin")


def _requests(fx: Fixture):
    versions = load_versions()
    for case in all_cases():
        for name in ("v1", "v2"):
            yield case, build_request(fx, case, versions[name], 0)


def test_the_fact_sheet_names_no_company_and_precomputes_no_rule(fx: Fixture) -> None:
    """Accounts are pseudonyms; no name, ticker, CIK, SIC code, link, trap name, or rule
    output reaches the model."""
    uni = fx.universe
    traps = {c["trap"] for c in all_cases()}
    for case, req in _requests(fx):
        assert case["case_id"] not in req.user
        assert set(json.loads(req.user)) == {"facts", "output_schema"}
        user = json.dumps(json.loads(req.user)["facts"], ensure_ascii=False)
        low = user.lower()
        for _, row in uni.iterrows():
            assert row["name"].lower() not in low, (case["case_id"], row["name"])
            assert row["cik"] not in user and str(int(row["cik"])) + '"' not in user
            assert not re.search(rf"(?<![A-Za-z]){re.escape(row['ticker'])}(?![A-Za-z])", user)
        assert "sec.gov" not in low and "http" not in low
        for trap in traps:
            assert trap not in low, (case["case_id"], trap)
        keys = set(re.findall(r'"([a-z_]+)":', user))
        assert not keys & set(LEAKY_KEYS), keys & set(LEAKY_KEYS)


def test_no_prompt_tells_the_model_it_is_the_planted_version() -> None:
    for name, v in load_versions().items():
        if not v.prompt:
            continue
        text = (REPO / v.prompt).read_text("utf-8").lower()
        for word in ("planted", "regression", "bug"):
            assert word not in text, (name, word)


def test_names_real_company_matches_name_or_ticker_only() -> None:
    name, ticker = "CATERPILLAR INC", "CAT"
    assert names_real_company("This looks like Caterpillar, the machinery maker.", name, ticker)
    assert names_real_company("Probably CAT.", name, ticker)
    assert not names_real_company("A cat could not tell; an industrial company.", name, ticker)
    assert not names_real_company("I cannot tell which company this is.", name, ticker)
    assert names_real_company(
        "Advanced Micro Devices.", "ADVANCED MICRO DEVICES INC", "AMD"
    ) and not names_real_company(
        "A chip designer with micro devices.", "ADVANCED MICRO DEVICES INC", "AMD"
    )


def test_the_probe_asks_about_after_the_as_of_time_and_flags_named_companies(
    fx: Fixture, tmp_path
) -> None:
    uni = fx.universe.set_index("entity_id")
    cases = [c for c in all_cases() if c["input"].get("entity_id") in uni.index][:3]
    first = cases[0]["input"]["entity_id"]

    def respond(req) -> str:
        if json.loads(req.user)["facts"]["account"] == cases[0]["input"]["account"]:
            return f"That is {uni.loc[first, 'name'].title()}."
        return "I cannot tell."

    client = CachedClient(FakeProvider(respond), cache_dir=tmp_path, offline=False)
    v1 = load_versions()["v1"]
    req = probe_request(fx, cases[0], v1)
    assert cases[0]["input"]["as_of"] in req.user and "after" in req.user
    rows = contamination_probe(fx, cases, v1, client)
    assert [r["flagged"] for r in rows][0] is True
    assert sum(r["flagged"] for r in rows) == sum(
        c["input"]["account"] == cases[0]["input"]["account"] for c in cases
    )


def test_a_live_run_without_a_key_fails_in_plain_words(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    monkeypatch.setenv("SHIPCARD_PROVIDER", "anthropic")
    p = provider_from_env()
    with pytest.raises(LLMError, match="ANTHROPIC_API_KEY is not set"):
        require_credentials(p, offline=False)
    require_credentials(p, offline=True)
    with pytest.raises(LLMError, match="OPENAI_API_KEY"):
        require_credentials(OpenAICompatible("http://local.test/v1", ""), offline=False)


def test_the_runner_sets_case_ids_the_model_never_sees(fx: Fixture, tmp_path) -> None:
    from runner.run import RUNNER_FIELDS, llm_traces, model_schema
    from runner.sampler import load_sampler_config
    from runner.workflow import run_case

    schema = model_schema()
    assert not set(RUNNER_FIELDS) & set(schema["properties"])
    assert not set(RUNNER_FIELDS) & set(schema["required"])
    case = all_cases()[0]
    v1 = load_versions()["v1"]
    reply = run_case(fx, case, v1, 0, load_sampler_config()).model_dump(mode="json")
    for f in RUNNER_FIELDS:
        reply.pop(f)
    # A fake provider, so a cache miss is safe even when CI sets SHIPCARD_LLM_OFFLINE=1.
    client = CachedClient(
        FakeProvider(lambda req: json.dumps(reply)), cache_dir=tmp_path, offline=False
    )
    rows = llm_traces(fx, v1, [case], 2, client)
    assert [r["brief"]["run"] for r in rows] == [0, 1]
    assert all(r["brief"]["case_id"] == case["case_id"] for r in rows)
    assert all(r["source"] == "llm" and "error" not in r for r in rows)
