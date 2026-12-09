"""A provider-agnostic LLM client behind a JSONL response cache.

- `AnthropicMessages`: the Anthropic Messages API through the official SDK. Key from
  ANTHROPIC_API_KEY (or the SDK's other credential sources); base URL from ANTHROPIC_BASE_URL.
- `OpenAICompatible`: any server that speaks the OpenAI-style chat completions protocol.
  Key from OPENAI_API_KEY, base URL from OPENAI_BASE_URL.
- `FakeProvider`: deterministic, for tests only. It never touches the network.

Every response is cached as one JSON line keyed by a hash of the exact request (provider,
model, system prompt, user prompt, parameters, and the sample index), with the model id that
served it and the run date. A report can then be regenerated without keys. With
SHIPCARD_LLM_OFFLINE=1 a cache miss raises instead of calling a provider.

No model is called by tests or CI. Results that need a model print "pending run" until
`make llm` has been run with a funded key.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

import httpx

from runner.paths import REPO

CACHE_DIR = REPO / "cache" / "llm"
DEFAULT_MAX_TOKENS = 16000


@dataclass(frozen=True)
class Request:
    model: str
    system: str
    user: str
    max_tokens: int = DEFAULT_MAX_TOKENS
    sample: int = 0  # rerun index; part of the cache key so k samples are k entries
    params: dict = field(default_factory=dict)

    def payload(self, provider: str) -> dict:
        return {
            "provider": provider,
            "model": self.model,
            "system": self.system,
            "user": self.user,
            "max_tokens": self.max_tokens,
            "sample": self.sample,
            "params": self.params,
        }


@dataclass(frozen=True)
class Completion:
    text: str
    served_model: str
    stop_reason: str | None
    usage: dict


class Provider(Protocol):
    name: str

    def complete(self, req: Request) -> Completion: ...


class LLMError(RuntimeError):
    pass


class CacheMiss(LLMError):
    pass


def prompt_hash(provider: str, req: Request) -> str:
    blob = json.dumps(req.payload(provider), sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


class AnthropicMessages:
    """Messages API adapter. `effort` maps to output_config.effort when set."""

    name = "anthropic"

    def __init__(self, client: object | None = None, effort: str | None = None) -> None:
        self._client = client
        self.effort = effort

    def _sdk(self):
        if self._client is None:
            import anthropic

            self._client = anthropic.Anthropic()
        return self._client

    def complete(self, req: Request) -> Completion:
        kwargs: dict = {
            "model": req.model,
            "max_tokens": req.max_tokens,
            "system": req.system,
            "messages": [{"role": "user", "content": req.user}],
        }
        effort = req.params.get("effort", self.effort)
        if effort:
            kwargs["output_config"] = {"effort": effort}
        msg = self._sdk().messages.create(**kwargs)
        if msg.stop_reason == "refusal":
            raise LLMError(f"model declined the request (stop_reason=refusal, model={msg.model})")
        text = "".join(b.text for b in msg.content if getattr(b, "type", None) == "text")
        usage = {
            "input_tokens": getattr(msg.usage, "input_tokens", None),
            "output_tokens": getattr(msg.usage, "output_tokens", None),
        }
        return Completion(
            text=text, served_model=msg.model, stop_reason=msg.stop_reason, usage=usage
        )


class OpenAICompatible:
    """Chat-completions adapter for OpenAI-style servers."""

    name = "openai_compatible"

    def __init__(
        self,
        base_url: str | None = None,
        api_key: str | None = None,
        transport: httpx.BaseTransport | None = None,
        timeout: float = 600.0,
    ) -> None:
        self.base_url = (
            base_url or os.environ.get("OPENAI_BASE_URL") or "https://api.openai.com/v1"
        ).rstrip("/")
        self.api_key = api_key if api_key is not None else os.environ.get("OPENAI_API_KEY")
        self._http = httpx.Client(transport=transport, timeout=timeout)

    def complete(self, req: Request) -> Completion:
        if not self.api_key:
            raise LLMError("OPENAI_API_KEY is not set")
        body = {
            "model": req.model,
            "max_tokens": req.max_tokens,
            "messages": [
                {"role": "system", "content": req.system},
                {"role": "user", "content": req.user},
            ],
            **{k: v for k, v in req.params.items() if k != "effort"},
        }
        r = self._http.post(
            f"{self.base_url}/chat/completions",
            json=body,
            headers={"Authorization": f"Bearer {self.api_key}"},
        )
        if r.status_code != 200:
            raise LLMError(f"chat completions returned HTTP {r.status_code}")
        data = r.json()
        choice = data["choices"][0]
        return Completion(
            text=choice["message"]["content"] or "",
            served_model=data.get("model", req.model),
            stop_reason=choice.get("finish_reason"),
            usage=data.get("usage", {}),
        )


class FakeProvider:
    """Deterministic provider for tests. `respond` maps a request to the reply text."""

    name = "fake"

    def __init__(self, respond: Callable[[Request], str] | None = None) -> None:
        self.respond = respond or (lambda req: json.dumps({"echo": prompt_hash("fake", req)[:12]}))
        self.calls: list[Request] = []

    def complete(self, req: Request) -> Completion:
        self.calls.append(req)
        return Completion(
            text=self.respond(req), served_model=req.model, stop_reason="end_turn", usage={}
        )


class CachedClient:
    """Wraps a provider with the JSONL cache. One file per provider and model."""

    def __init__(
        self,
        provider: Provider,
        cache_dir: Path = CACHE_DIR,
        offline: bool | None = None,
        run_date: str | None = None,
    ) -> None:
        self.provider = provider
        self.cache_dir = Path(cache_dir)
        self.offline = (
            offline if offline is not None else os.environ.get("SHIPCARD_LLM_OFFLINE") == "1"
        )
        self.run_date = run_date or dt.datetime.now(dt.UTC).date().isoformat()
        self.hits = 0
        self.misses = 0

    def _file(self, model: str) -> Path:
        safe = "".join(ch if ch.isalnum() or ch in "-._" else "_" for ch in model)
        return self.cache_dir / f"{self.provider.name}__{safe}.jsonl"

    def _index(self, model: str) -> dict[str, dict]:
        path = self._file(model)
        if not path.exists():
            return {}
        out = {}
        with path.open(encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    rec = json.loads(line)
                    out[rec["prompt_hash"]] = rec
        return out

    def complete(self, req: Request) -> dict:
        key = prompt_hash(self.provider.name, req)
        cached = self._index(req.model).get(key)
        if cached is not None:
            self.hits += 1
            return cached
        if self.offline:
            raise CacheMiss(f"no cached response for {key[:12]} and offline mode is on")
        comp = self.provider.complete(req)
        self.misses += 1
        rec = {
            "prompt_hash": key,
            "provider": self.provider.name,
            "model_id": req.model,
            "served_model": comp.served_model,
            "run_date": self.run_date,
            "request": req.payload(self.provider.name),
            "response_text": comp.text,
            "stop_reason": comp.stop_reason,
            "usage": comp.usage,
        }
        path = self._file(req.model)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, sort_keys=True, ensure_ascii=False) + "\n")
        return rec


def require_credentials(provider: Provider, offline: bool) -> None:
    """Fail early, in plain words, when a live run has no key. Offline replay needs none."""
    if offline:
        return
    if provider.name == "anthropic" and not (
        os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")
    ):
        raise LLMError(
            "ANTHROPIC_API_KEY is not set. make llm needs a funded key; set "
            "SHIPCARD_LLM_OFFLINE=1 to replay cache/llm without one."
        )
    if provider.name == "openai_compatible" and not getattr(provider, "api_key", None):
        raise LLMError("OPENAI_API_KEY is not set. make llm needs a funded key.")


def provider_from_env() -> Provider:
    name = os.environ.get("SHIPCARD_PROVIDER", "anthropic")
    if name == "anthropic":
        return AnthropicMessages(effort=os.environ.get("SHIPCARD_EFFORT") or None)
    if name == "openai_compatible":
        return OpenAICompatible()
    raise LLMError(f"unknown SHIPCARD_PROVIDER {name!r}; use anthropic or openai_compatible")


def model_for(version: str, default: str | None) -> str:
    env = os.environ.get(f"SHIPCARD_MODEL_{version.upper()}")
    model = env or default
    if not model:
        raise LLMError(f"no model id for {version}; set SHIPCARD_MODEL_{version.upper()}")
    return model
