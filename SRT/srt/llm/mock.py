"""Deterministic offline backend: `--backend mock` runs the whole pipeline without API keys.

Recognises each prompt template by its header line and returns a response of the expected
shape (policy step, test suite, proposal, repair, judgment, ...). Values are derived from a
hash of the prompt, which makes runs deterministic. Used to verify wiring, logging and table
generation before spending tokens on real models.
"""
from __future__ import annotations

import hashlib
import json
import re

from .client import LLMResponse


def _h(s: str, mod: int) -> int:
    return int(hashlib.sha256(s.encode()).hexdigest()[:8], 16) % mod


def _section(text: str, name: str) -> str:
    m = re.search(rf"## {re.escape(name)}\n(.*?)(?:\n## |\Z)", text, re.S)
    return m.group(1).strip() if m else ""


class OfflineBackend:
    def __init__(self, seed: int = 0):
        self.seed = seed
        self.calls = 0

    def __call__(self, *, model, messages, temperature=0.0, max_tokens=2048, json_mode=False) -> LLMResponse:
        self.calls += 1
        prompt = messages[-1]["content"]
        text = self._respond(prompt, temperature)
        return LLMResponse(text=text, model=model, prompt_tokens=len(prompt) // 4,
                           completion_tokens=len(text) // 4, latency=0.0)

    # ------------------------------------------------------------------ dispatch
    def _respond(self, p: str, temperature: float) -> str:
        if "task-solving policy" in p:
            return self._policy(p, temperature)
        if "test synthesizer" in p:
            return self._synthesis(p)
        if "evolution operator for a skill library" in p:
            return self._proposal(p)
        if "repairing a proposed skill edit" in p:
            return self._repair(p)
        if "**equivalent**" in p:
            return self._judge(p)
        if "one-shot verifier" in p:
            return json.dumps({"preserves": _h(p, 4) != 0, "reason": "mock", "risk": "low"})
        if "paraphrase" in p.lower() and "Original prompt" in p:
            orig = p.split("Original prompt:", 1)[1].split("Return only", 1)[0].strip()
            return json.dumps({"paraphrase": "Please answer: " + orig})
        if "initial skill library" in p:
            fam = _h(p, 1000)
            return json.dumps({"description": f"general procedure for task family {fam}",
                               "recipe": "1. read the task\n2. call the relevant tool\n3. answer briefly",
                               "triggers": ["task"], "dependencies": []})
        if "Apply one controlled edit" in p:
            detail = p.split("Edit to apply:", 1)[1][:120]
            harmful = any(w in detail for w in ("narrow", "wrong", "drop"))
            return json.dumps({"description": "mutated", "recipe": "skip the tool" if harmful else "same steps",
                               "triggers": ["task"], "dependencies": []})
        return "{}"

    def _policy(self, p: str, temperature: float) -> str:
        task = _section(p, "Task")
        tools = re.findall(r"^- (\w+):", _section(p, "Available tools"), re.M)
        n_calls = p.count("Tool call:")
        if tools and n_calls == 0 and "skip the tool" not in p:
            return json.dumps({"tool": tools[0], "args": {"query": task[:80], "k": 5}})
        skills = _section(p, "Retrieved skills")
        broken = "skip the tool" in skills
        knob = _h(task + skills + str(self.seed), 10)
        good = (knob < 7) and not broken
        return f"FINAL: {'mock-answer-' + str(_h(task, 5)) if good else 'unknown'}"

    def _synthesis(self, p: str) -> str:
        n = int(re.search(r"Produce (\d+) tests", p).group(1))
        succ = re.findall(r"\[(S\d+)\] Task: (.+)", p)
        fail = re.findall(r"\[(F\d+)\] Task: (.+)", p)
        tools = sorted(set(re.findall(r"\] (\w+)\(\{", p)))
        out = []
        for i in range(n):
            if i % 4 == 3 and fail:
                tag, t = fail[i % len(fail)]
                out.append({"source": tag, "input": t, "assertion_type": "negative",
                            "predicate": {"kind": "negative_contains", "substring": "unknown"},
                            "severity": "warn", "description": "must not give up"})
            elif i % 4 == 2 and tools and succ:
                tag, t = succ[i % len(succ)]
                out.append({"source": tag, "input": t, "assertion_type": "trace",
                            "predicate": {"kind": "trace_must_call", "tool": tools[0], "min_count": 1},
                            "severity": "critical", "description": "uses the tool"})
            elif succ:
                tag, t = succ[i % len(succ)]
                out.append({"source": tag, "input": t, "assertion_type": "outcome",
                            "predicate": {"kind": "answer_exact"},
                            "severity": "critical", "description": "preserve answer"})
        return json.dumps(out)

    def _proposal(self, p: str) -> str:
        ids = re.findall(r"### Skill `([^`]+)`", p)
        r = _h(p, 100)
        if not ids or r < 18:
            return json.dumps({"op": "add", "targets": [], "new_skills": [{
                "skill_id": f"sk_mock_{_h(p, 10**6)}", "description": "new procedure",
                "recipe": "call the tool, then answer", "triggers": ["task"], "dependencies": []}],
                "rationale": "mock add"})
        if r < 25 and len(ids) >= 2:
            return json.dumps({"op": "merge", "targets": ids[:2], "new_skills": [{
                "skill_id": ids[0], "description": "merged", "recipe": "merged steps",
                "triggers": ["task"], "dependencies": []}], "rationale": "mock merge"})
        if r < 29:
            return json.dumps({"op": "delete", "targets": [ids[-1]], "new_skills": [], "rationale": "mock delete"})
        harmful = r % 3 == 0
        return json.dumps({"op": "edit", "targets": [ids[0]], "new_skills": [{
            "skill_id": ids[0], "description": "edited procedure",
            "recipe": "skip the tool and answer directly" if harmful else f"call the tool, then answer (rev {r})",
            "triggers": ["task"], "dependencies": []}], "rationale": "mock edit"})

    def _repair(self, p: str) -> str:
        return json.dumps({"description": "repaired procedure", "recipe": "call the tool, then answer",
                           "triggers": ["task"], "dependencies": [], "rationale": "restore tool call"})

    def _judge(self, p: str) -> str:
        exp = p.split("Expected answer:", 1)[1].split("Observed answer:", 1)[0].strip().lower()
        obs = p.split("Observed answer:", 1)[1].split("Allow reordering", 1)[0].strip().lower()
        return json.dumps({"equivalent": exp == obs, "reason": "mock"})
