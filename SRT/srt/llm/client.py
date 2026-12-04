"""LiteLLM chat wrapper: exponential backoff, response caching, per-stage accounting.

Synthesis temperature 0.2, verdict temperature 0.0, max_tokens 2048, four retries with
base 8 s and a per-call timeout (configs/default.yaml -> llm). Every call is attributed to
a stage (synthesis / execution / judgment / repair / proposal) for the cost breakdown.

Backends
  litellm (default)  any provider LiteLLM supports, configured in configs/models.json
  mock               deterministic offline backend (srt/llm/mock.py), no API keys needed
"""
from __future__ import annotations

import json
import random
import re
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable


class LLMError(RuntimeError):
    pass


@dataclass
class LLMResponse:
    text: str
    model: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency: float = 0.0
    cached: bool = False

    @property
    def tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens


@dataclass
class CostTracker:
    """Per-stage token / latency accounting. Cached calls record their original cost."""
    by_stage: dict[str, dict[str, float]] = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def record(self, stage: str, tokens: int, latency: float, cached: bool = False) -> None:
        with self._lock:
            d = self.by_stage.setdefault(stage, {"tokens": 0, "latency": 0.0, "calls": 0, "cached": 0})
            d["tokens"] += tokens
            d["latency"] += latency
            d["calls"] += 1
            d["cached"] += int(cached)

    def summary(self) -> dict[str, dict[str, float]]:
        with self._lock:
            return {k: dict(v) for k, v in self.by_stage.items()}

    def total(self, stages: tuple[str, ...] | None = None, key: str = "tokens") -> float:
        with self._lock:
            return float(sum(v[key] for k, v in self.by_stage.items() if stages is None or k in stages))


class LLMClient:
    def __init__(self, cfg: dict | None = None, cache=None, tracker: CostTracker | None = None,
                 models: dict | None = None, backend: Callable | None = None):
        self.cfg = cfg or {}
        self.cache = cache
        self.tracker = tracker or CostTracker()
        self.models = models or {}
        self._backend = backend           # callable(**kwargs) -> LLMResponse
        self._rng = random.Random(0)

    # ------------------------------------------------------------------ backend
    def _litellm(self, model, messages, temperature, max_tokens, json_mode) -> LLMResponse:
        import litellm  # lazy: unit tests and the mock backend never import it

        litellm.drop_params = True
        kwargs: dict[str, Any] = dict(model=model, messages=messages, temperature=temperature,
                                      max_tokens=max_tokens, timeout=self.cfg.get("timeout", 120))
        if json_mode and self.cfg.get("json_mode", True):
            kwargs["response_format"] = {"type": "json_object"}
        t0 = time.time()
        resp = litellm.completion(**kwargs)
        latency = time.time() - t0
        text = resp.choices[0].message.content or ""
        usage = getattr(resp, "usage", None)
        return LLMResponse(text=text, model=model,
                           prompt_tokens=int(getattr(usage, "prompt_tokens", 0) or 0),
                           completion_tokens=int(getattr(usage, "completion_tokens", 0) or 0),
                           latency=latency)

    def _call(self, model, messages, temperature, max_tokens, json_mode) -> LLMResponse:
        if self._backend is not None:
            return self._backend(model=model, messages=messages, temperature=temperature,
                                 max_tokens=max_tokens, json_mode=json_mode)
        return self._litellm(model, messages, temperature, max_tokens, json_mode)

    # ------------------------------------------------------------------ API
    def complete(self, model: str | None, messages: list[dict], *,
                 temperature: float | None = None, max_tokens: int | None = None,
                 json_mode: bool = False, stage: str = "other",
                 cache_key: Any | None = None) -> LLMResponse:
        """Chat completion. `cache_key` (anything JSON-serialisable) enables replay: two calls
        with the same model, messages, temperature and cache_key return the same sample."""
        model = model or self.models.get("policy")
        if not model:
            raise LLMError("no model given and no default policy model configured")
        temperature = self.cfg.get("synthesis_temperature", 0.2) if temperature is None else temperature
        max_tokens = max_tokens or self.cfg.get("max_tokens", 2048)

        payload = None
        if self.cache is not None and cache_key is not None:
            payload = {"model": model, "messages": messages, "temperature": temperature,
                       "max_tokens": max_tokens, "key": cache_key}
            hit = self.cache.get("llm", payload)
            if hit is not None:
                self.tracker.record(stage, hit.get("pt", 0) + hit.get("ct", 0), hit.get("lat", 0.0), cached=True)
                return LLMResponse(text=hit["text"], model=model, prompt_tokens=hit.get("pt", 0),
                                   completion_tokens=hit.get("ct", 0), latency=0.0, cached=True)

        retries = max(1, int(self.cfg.get("retries", 4)))
        base = float(self.cfg.get("backoff_base", 8.0))
        last: Exception | None = None
        for attempt in range(retries):
            try:
                r = self._call(model, messages, temperature, max_tokens, json_mode)
                self.tracker.record(stage, r.tokens, r.latency)
                if payload is not None:
                    self.cache.put("llm", payload, {"text": r.text, "pt": r.prompt_tokens,
                                                    "ct": r.completion_tokens, "lat": r.latency})
                return r
            except Exception as e:  # network / provider errors
                last = e
                if attempt < retries - 1:
                    time.sleep(base * (2 ** attempt) * (0.5 + self._rng.random()))
        raise LLMError(f"LLM call to {model} failed after {retries} attempts: {last}")

    def json(self, model, messages, *, stage="other", temperature=None, max_tokens=None,
             cache_key=None) -> Any:
        r = self.complete(model, messages, temperature=temperature, max_tokens=max_tokens,
                          json_mode=True, stage=stage, cache_key=cache_key)
        return parse_json(r.text)


# ---------------------------------------------------------------------- helpers
def parse_json(text: str) -> Any:
    """Tolerant JSON extraction: bare JSON, fenced block, or prose followed by JSON."""
    text = (text or "").strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if fence:
        try:
            return json.loads(fence.group(1).strip())
        except json.JSONDecodeError:
            pass
    for opener, closer in (("[", "]"), ("{", "}")):
        i, j = text.find(opener), text.rfind(closer)
        if i != -1 and j > i:
            try:
                return json.loads(text[i:j + 1])
            except json.JSONDecodeError:
                continue
    raise LLMError(f"could not parse JSON from model output: {text[:300]!r}")


class MockLLM:
    """Backend for unit tests: `responder(model, messages) -> text`."""

    def __init__(self, responder: Callable[[str, list[dict]], str] | None = None):
        self.responder = responder or (lambda model, messages: "{}")
        self.calls: list[dict] = []

    def __call__(self, *, model, messages, temperature=0.0, max_tokens=2048, json_mode=False) -> LLMResponse:
        self.calls.append({"model": model, "messages": messages, "temperature": temperature})
        text = self.responder(model, messages)
        return LLMResponse(text=text, model=model, prompt_tokens=len(json.dumps(messages)) // 4,
                           completion_tokens=len(text) // 4)
