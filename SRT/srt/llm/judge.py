"""Five-vote majority semantic judgment.

Default panel is mixed-family (2x GPT-5.1, 2x Claude Opus 4.7, 1x Llama-3.1-405B), configured
in configs/models.json -> judge_panel. Votes run concurrently; ties count as "not equivalent".
"""
from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from .client import LLMClient
from ..prompts import load as load_prompt


class MajorityJudge:
    def __init__(self, client: LLMClient, panel: list[str] | None = None, votes: int = 5,
                 temperature: float = 0.0):
        self.client = client
        self.panel = list(panel or [])
        self.votes = votes or len(self.panel) or 5
        self.temperature = temperature
        self.template = load_prompt("semantic_judge")

    def _model(self, i: int) -> str:
        if not self.panel:
            return self.client.models.get("policy")
        return self.panel[i % len(self.panel)]

    def _vote(self, i: int, messages: list[dict], expected: str, observed: str, allow_order: bool) -> bool:
        try:
            data = self.client.json(self._model(i), messages, temperature=self.temperature,
                                    stage="judgment", cache_key={"vote": i})
            return _coerce_bool(data)
        except Exception:
            return equivalent_text(expected, observed, allow_order)

    def equivalent(self, question: str, expected: str, observed: str,
                   allow_order: bool = True) -> tuple[bool, list[bool]]:
        """Return (majority verdict, per-vote verdicts)."""
        if equivalent_text(expected, observed, allow_order=False):
            return True, [True] * self.votes        # identical after normalisation: no call needed
        if not str(observed).strip():
            return False, [False] * self.votes
        prompt = self.template.format(question=question, expected=expected,
                                      observed=observed, allow_order=allow_order)
        messages = [{"role": "user", "content": prompt}]
        with ThreadPoolExecutor(max_workers=self.votes) as ex:
            votes = list(ex.map(lambda i: self._vote(i, messages, expected, observed, allow_order),
                                range(self.votes)))
        return (sum(votes) * 2 > len(votes)), votes


def _coerce_bool(data: Any) -> bool:
    if isinstance(data, bool):
        return data
    if isinstance(data, dict):
        for key in ("equivalent", "verdict", "same", "match", "answer"):
            if key in data:
                return _coerce_bool(data[key])
        return False
    if isinstance(data, str):
        return data.strip().lower() in {"true", "yes", "equivalent", "1", "pass"}
    return bool(data)


def normalize_answer(s: Any) -> str:
    s = str(s).strip().lower()
    s = re.sub(r"\s+", " ", s)
    return s.strip(" .。!！?？\"'`")


def equivalent_text(expected: Any, observed: Any, allow_order: bool = True) -> bool:
    """Deterministic comparison used to short-circuit the judge and to detect conflicts."""
    a, b = normalize_answer(expected), normalize_answer(observed)
    if a == b:
        return True
    if allow_order:
        split = lambda s: {x.strip() for x in re.split(r"[;,|\n]", s) if x.strip()}
        sa, sb = split(a), split(b)
        if len(sa) > 1 and sa == sb:
            return True
    return False
