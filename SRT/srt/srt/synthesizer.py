"""Synthesizer G: trajectories -> assertions.

Input: skill source, successful and failed trajectories from the buffer, suite size L.
Output: up to L predicates (t*, phi, kappa) in three families (outcome / trace / negative).

Truth source. Outcome predicates are anchored on verifier-approved trajectories: the
synthesizer names the history trajectory it paraphrases (`source`), and the expected
answer is taken from that trajectory's verified final answer, never invented. Outcome
predicates whose source is not a success are dropped. Negative predicates must cite a
failed trajectory.
"""
from __future__ import annotations

import json
import logging
from typing import Any

from ..core.types import AssertionType, Predicate, Severity, Skill, Trajectory
from ..llm.client import LLMClient
from ..prompts import load as load_prompt
from .predicates import OUTCOME_KINDS, _num, family_of, normalize_predicate

log = logging.getLogger(__name__)


class Synthesizer:
    def __init__(self, client: LLMClient, model: str, *, suite_size: int = 8,
                 temperature: float = 0.2, history: int = 12, seed: int = 0):
        self.client = client
        self.model = model
        self.suite_size = suite_size
        self.temperature = temperature
        self.history = history
        self.seed = seed
        self.template = load_prompt("synthesis")

    @staticmethod
    def _render(trajs: list[Trajectory], tag: str) -> str:
        if not trajs:
            return "(none)"
        return "\n\n".join(f"[{tag}{i}] {t.render(1800)}" for i, t in enumerate(trajs))

    def synthesize(self, skill: Skill, buffer, *, round: int = 0, suite_size: int | None = None,
                   use_negative: bool = True, use_trace: bool = True, use_paraphrase: bool = True,
                   use_severity: bool = True, exact_match_outcomes: bool = False,
                   condition_on: Skill | None = None, nonce: Any = None) -> list[Predicate]:
        """Return up to L predicates for `skill`.

        `condition_on` shows the synthesizer a candidate edit (regenerated-tests ablation).
        `nonce` distinguishes re-draws that should not share a cached sample.
        """
        L = int(suite_size or self.suite_size)
        succ = buffer.successes()[-self.history:]
        fail = buffer.failures()[-self.history:] if use_negative else []
        if not succ and not fail:
            return []

        skill_text = skill.render()
        if condition_on is not None:
            skill_text += "\n\n## Proposed candidate (the tests will be used to grade it)\n" + condition_on.render()
        prompt = self.template.format(skill=skill_text, successes=self._render(succ, "S"),
                                      failures=self._render(fail, "F"), suite_size=L)
        if not use_negative:
            prompt += "\n\nDo not produce `negative` tests."
        if not use_trace:
            prompt += "\n\nDo not produce `trace` tests."
        if not use_paraphrase:
            prompt += "\n\nUse each source trajectory's task input verbatim instead of a paraphrase."
        try:
            data = self.client.json(self.model, [{"role": "user", "content": prompt}], stage="synthesis",
                                    temperature=self.temperature,
                                    cache_key={"seed": self.seed, "skill": skill.content_hash(), "L": L,
                                               "hist": [t.traj_id for t in succ + fail],
                                               "cond": condition_on.content_hash() if condition_on else None,
                                               "nonce": nonce})
        except Exception as e:
            log.warning("synthesis failed for %s: %s", skill.skill_id, e)
            return []
        items = data if isinstance(data, list) else (data.get("tests") or data.get("predicates") or [])
        return self._build(items, skill, succ, fail, round, L, use_negative=use_negative, use_trace=use_trace,
                           use_paraphrase=use_paraphrase, use_severity=use_severity,
                           exact_match_outcomes=exact_match_outcomes)

    # ------------------------------------------------------------------ assembly
    def _build(self, items, skill, succ, fail, round, L, *, use_negative, use_trace, use_paraphrase,
               use_severity, exact_match_outcomes) -> list[Predicate]:
        out: list[Predicate] = []
        seen: set[str] = set()
        for raw in items if isinstance(items, list) else []:
            if not isinstance(raw, dict):
                continue
            raw_spec = raw.get("predicate")
            if isinstance(raw_spec, dict) and raw_spec.get("kind") in OUTCOME_KINDS:
                # the expected value is replaced by the verified answer below; validation needs a non-empty stand-in
                raw_spec = {**raw_spec, "expected": "0" if raw_spec["kind"] == "answer_numeric" else "_"}
            try:
                spec = normalize_predicate(raw_spec)
            except (ValueError, TypeError, KeyError):
                continue
            family = family_of(spec, str(raw.get("assertion_type", "")))
            if family == AssertionType.NEGATIVE and not use_negative:
                continue
            if family == AssertionType.TRACE and not use_trace:
                continue
            source = _resolve_source(str(raw.get("source", "")), succ, fail)
            if family == AssertionType.OUTCOME:
                if source is None or not source.success or not source.final_answer.strip():
                    continue                     # outcomes only from verified behavior
                spec = _anchor_outcome(spec, source.final_answer, exact_match_outcomes)
            elif family == AssertionType.NEGATIVE and (source is None or source.success):
                source = source if source is not None else (fail[0] if fail else None)
            text = str(raw.get("input", "")).strip()
            if source is not None and (not use_paraphrase or not text):
                text = source.task_prompt
            if not text:
                continue
            key = json.dumps([text, spec], sort_keys=True)
            if key in seen:
                continue
            seen.add(key)
            try:
                sev = Severity(str(raw.get("severity", "critical")).lower())
            except ValueError:
                sev = Severity.CRITICAL
            if not use_severity:
                sev = Severity.CRITICAL
            out.append(Predicate(
                skill_id=skill.skill_id, input=text, assertion_type=family, spec=spec, severity=sev,
                v_created=skill.version, source_traj=source.traj_id if source else "",
                source_task=source.task_id.split("::", 1)[0] if source else "",
                cluster_id=source.category if source else "", description=str(raw.get("description", ""))[:300],
                created_round=round))
        return _select(out, L, need_negative=use_negative and bool(fail))


def _resolve_source(tag: str, succ: list[Trajectory], fail: list[Trajectory]) -> Trajectory | None:
    tag = tag.strip().strip("[]").upper()
    try:
        if tag.startswith("S"):
            return succ[int(tag[1:])]
        if tag.startswith("F"):
            return fail[int(tag[1:])]
    except (ValueError, IndexError):
        return None
    return None


def _anchor_outcome(spec: dict, verified: str, exact: bool) -> dict:
    """Replace the expected value with the verified answer (and force exact if requested)."""
    kind = spec["kind"]
    if exact:
        return {"kind": "answer_exact", "expected": verified}
    if kind == "answer_set":
        items = [x.strip() for x in verified.replace("|", ";").replace(",", ";").split(";") if x.strip()]
        return {"kind": "answer_set", "expected": items or [verified]}
    if kind == "answer_numeric":
        v = _num(verified)
        if v is None:
            return {"kind": "answer_exact", "expected": verified}
        return {"kind": "answer_numeric", "expected": v, "tol": spec.get("tol", max(1e-6, abs(v) * 1e-4))}
    return {**spec, "expected": verified}


def _select(preds: list[Predicate], L: int, need_negative: bool) -> list[Predicate]:
    """Keep L predicates, guaranteeing at least one negative when failures exist."""
    if len(preds) <= L:
        return preds
    chosen = preds[:L]
    if need_negative and not any(p.assertion_type == AssertionType.NEGATIVE for p in chosen):
        neg = next((p for p in preds[L:] if p.assertion_type == AssertionType.NEGATIVE), None)
        if neg is not None:
            chosen[-1] = neg
    return chosen
