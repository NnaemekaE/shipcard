"""The provider-agnostic client and its cache. No test reaches a network or cache/llm."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from runner import llm_client as lc
from runner.llm_client import (
    AnthropicMessages,
    CachedClient,
    CacheMiss,
    FakeProvider,
    LLMError,
    OpenAICompatible,
    Request,
    model_for,
    prompt_hash,
    provider_from_env,
)

REQ = Request(model="model-a", system="sys", user="hello", max_tokens=100)


@pytest.fixture(autouse=True)
def _never_touch_the_real_cache(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    real = lc.CACHE_DIR

    def snapshot() -> list[tuple[str, int]]:
        if not real.exists():
            return []
        return sorted((str(p), p.stat().st_size) for p in real.rglob("*"))

    before = snapshot()
    monkeypatch.setattr(lc, "CACHE_DIR", tmp_path / "must-not-be-used")
    yield
    assert not (tmp_path / "must-not-be-used").exists()
    assert snapshot() == before, "a test wrote to cache/llm"


def test_prompt_hash_covers_every_request_field() -> None:
    base = prompt_hash("fake", REQ)
    assert base == prompt_hash("fake", Request("model-a", "sys", "hello", 100))
    variants = [
        Request("model-b", "sys", "hello", 100),
        Request("model-a", "other", "hello", 100),
        Request("model-a", "sys", "bye", 100),
        Request("model-a", "sys", "hello", 200),
        Request("model-a", "sys", "hello", 100, sample=1),
        Request("model-a", "sys", "hello", 100, params={"effort": "low"}),
    ]
    assert len({prompt_hash("fake", r) for r in variants} | {base}) == len(variants) + 1
    assert prompt_hash("other", REQ) != base


def test_cache_records_model_and_run_date_and_hits_on_repeat(tmp_path: Path) -> None:
    fake = FakeProvider(lambda r: f"reply to {r.user}")
    client = CachedClient(fake, cache_dir=tmp_path, offline=False, run_date="2026-01-05")
    first = client.complete(REQ)
    second = client.complete(REQ)
    assert first == second
    assert len(fake.calls) == 1 and client.hits == 1 and client.misses == 1
    assert first["model_id"] == "model-a"
    assert first["served_model"] == "model-a"
    assert first["run_date"] == "2026-01-05"
    assert first["response_text"] == "reply to hello"
    assert first["prompt_hash"] == prompt_hash("fake", REQ)
    lines = (tmp_path / "fake__model-a.jsonl").read_text().splitlines()
    assert len(lines) == 1 and json.loads(lines[0]) == first


def test_samples_are_separate_cache_entries(tmp_path: Path) -> None:
    fake = FakeProvider()
    client = CachedClient(fake, cache_dir=tmp_path, offline=False, run_date="2026-01-05")
    for k in range(5):
        client.complete(Request("model-a", "sys", "hello", 100, sample=k))
    assert len(fake.calls) == 5
    assert len((tmp_path / "fake__model-a.jsonl").read_text().splitlines()) == 5


def test_offline_miss_raises_and_calls_nothing(tmp_path: Path) -> None:
    fake = FakeProvider()
    client = CachedClient(fake, cache_dir=tmp_path, offline=True)
    with pytest.raises(CacheMiss):
        client.complete(REQ)
    assert fake.calls == []
    assert not any(tmp_path.iterdir())


def test_offline_flag_comes_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SHIPCARD_LLM_OFFLINE", "1")
    assert CachedClient(FakeProvider(), cache_dir=Path("unused")).offline is True
    monkeypatch.setenv("SHIPCARD_LLM_OFFLINE", "0")
    assert CachedClient(FakeProvider(), cache_dir=Path("unused")).offline is False


def test_offline_replays_a_cached_response(tmp_path: Path) -> None:
    CachedClient(FakeProvider(lambda r: "cached"), cache_dir=tmp_path, offline=False).complete(REQ)
    replay = CachedClient(FakeProvider(lambda r: "fresh"), cache_dir=tmp_path, offline=True)
    assert replay.complete(REQ)["response_text"] == "cached"


class _Messages:
    def __init__(self, reply: SimpleNamespace) -> None:
        self.reply = reply
        self.kwargs: dict = {}

    def create(self, **kwargs):
        self.kwargs = kwargs
        return self.reply


def _anthropic(stop: str = "end_turn") -> tuple[AnthropicMessages, _Messages]:
    reply = SimpleNamespace(
        model="model-a",
        stop_reason=stop,
        content=[
            SimpleNamespace(type="thinking", thinking="..."),
            SimpleNamespace(type="text", text='{"a": '),
            SimpleNamespace(type="text", text="1}"),
        ],
        usage=SimpleNamespace(input_tokens=10, output_tokens=5),
    )
    messages = _Messages(reply)
    return AnthropicMessages(client=SimpleNamespace(messages=messages), effort="high"), messages


def test_anthropic_adapter_request_shape_and_text_blocks() -> None:
    adapter, messages = _anthropic()
    out = adapter.complete(REQ)
    assert messages.kwargs == {
        "model": "model-a",
        "max_tokens": 100,
        "system": "sys",
        "messages": [{"role": "user", "content": "hello"}],
        "output_config": {"effort": "high"},
    }
    assert out.text == '{"a": 1}'
    assert out.usage == {"input_tokens": 10, "output_tokens": 5}


def test_anthropic_adapter_omits_effort_when_unset() -> None:
    adapter, messages = _anthropic()
    adapter.effort = None
    adapter.complete(REQ)
    assert "output_config" not in messages.kwargs


def test_anthropic_refusal_is_an_error_not_a_brief() -> None:
    adapter, _ = _anthropic(stop="refusal")
    with pytest.raises(LLMError, match="refusal"):
        adapter.complete(REQ)


def test_openai_compatible_adapter_over_a_mock_transport() -> None:
    seen: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers["Authorization"]
        seen["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "model": "served-model",
                "choices": [{"message": {"content": "hi"}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 3},
            },
        )

    adapter = OpenAICompatible(
        base_url="http://local.test/v1/", api_key="k", transport=httpx.MockTransport(handler)
    )
    out = adapter.complete(Request("model-a", "sys", "hello", 100, params={"effort": "low"}))
    assert seen["url"] == "http://local.test/v1/chat/completions"
    assert seen["auth"] == "Bearer k"
    assert seen["body"] == {
        "model": "model-a",
        "max_tokens": 100,
        "messages": [
            {"role": "system", "content": "sys"},
            {"role": "user", "content": "hello"},
        ],
    }
    assert (out.text, out.served_model, out.stop_reason) == ("hi", "served-model", "stop")


def test_openai_compatible_errors() -> None:
    transport = httpx.MockTransport(lambda r: httpx.Response(500, json={}))
    with pytest.raises(LLMError, match="HTTP 500"):
        OpenAICompatible("http://local.test/v1", "k", transport).complete(REQ)
    with pytest.raises(LLMError, match="OPENAI_API_KEY"):
        OpenAICompatible("http://local.test/v1", "", transport).complete(REQ)


def test_provider_and_model_selection(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SHIPCARD_PROVIDER", "openai_compatible")
    assert provider_from_env().name == "openai_compatible"
    monkeypatch.setenv("SHIPCARD_PROVIDER", "anthropic")
    monkeypatch.setenv("SHIPCARD_EFFORT", "low")
    p = provider_from_env()
    assert p.name == "anthropic" and p.effort == "low"
    monkeypatch.setenv("SHIPCARD_PROVIDER", "nope")
    with pytest.raises(LLMError):
        provider_from_env()
    monkeypatch.delenv("SHIPCARD_MODEL_V2", raising=False)
    assert model_for("v2", "default-id") == "default-id"
    monkeypatch.setenv("SHIPCARD_MODEL_V2", "override-id")
    assert model_for("v2", "default-id") == "override-id"
    monkeypatch.delenv("SHIPCARD_MODEL_V1", raising=False)
    with pytest.raises(LLMError):
        model_for("v1", None)


def test_no_cache_files_are_committed() -> None:
    from repo_files import REPO, repo_files

    assert not [p for p in repo_files() if p.is_relative_to(REPO / "cache")]
