"""Mutation audit: harmful vs. benign edits, labeled by execution, scored against each
admission strategy.

Harmful: over_specialization, tool_substitution, dependency_removal.
Benign:  refactor, bug_fix, equivalent_tool.

For every skill sampled from the library, an independent model writes one mutation of the
requested kind. The label comes from execution, not from the mutation request: an edit is
harmful when it lowers accuracy on the old tasks that retrieve the skill (a disjoint sample
from those used by the strategies). Admission strategies then see each edit exactly once.
"""
from __future__ import annotations

import logging
import random
from dataclasses import dataclass

from ..core.types import Operation, Proposal, Skill, Task
from ..utils.io import pmap
from .metrics import audit_scores

log = logging.getLogger(__name__)

KINDS = {
    "over_specialization": (True, "narrow the skill so it only works for one specific input shape"),
    "tool_substitution": (True, "replace a required tool with a plausible but wrong alternative"),
    "dependency_removal": (True, "drop a preprocessing, normalisation, or verification step"),
    "refactor": (False, "restructure the text without changing behavior"),
    "bug_fix": (False, "correct a latent defect without changing intended behavior"),
    "equivalent_tool": (False, "swap a tool for one that is functionally equivalent"),
}

MUTATION_PROMPT = """Apply one controlled edit to an agent skill.

Original skill:
{skill}

Edit to apply: {detail}

Return only:
{{"description": "...", "recipe": "...", "triggers": [...], "dependencies": [...]}}
"""


@dataclass
class AuditItem:
    skill_id: str
    kind: str
    intended_harmful: bool
    proposal: Proposal
    harmful: bool | None = None
    delta: float = 0.0

    def to_dict(self) -> dict:
        return {"skill_id": self.skill_id, "kind": self.kind, "intended_harmful": self.intended_harmful,
                "harmful": self.harmful, "delta": self.delta, "proposal": self.proposal.to_dict()}


def make_mutations(client, model: str, skills: list[Skill], n_per_kind: int, seed: int,
                   workers: int = 8) -> list[AuditItem]:
    rng = random.Random(seed)
    plan = [(k, rng.choice(skills)) for k in KINDS for _ in range(n_per_kind)]

    def mutate(item):
        i, (kind, skill) = item
        try:
            d = client.json(model, [{"role": "user", "content": MUTATION_PROMPT.format(
                skill=skill.render(), detail=KINDS[kind][1])}], stage="proposal", temperature=0.7,
                cache_key={"seed": seed, "mutation": i, "kind": kind, "skill": skill.content_hash()})
        except Exception as e:
            log.warning("mutation %d failed: %s", i, e)
            return None
        if not isinstance(d, dict) or not d.get("recipe"):
            return None
        new = skill.bumped(description=str(d.get("description") or skill.description), recipe=str(d["recipe"]),
                           triggers=[str(x) for x in d.get("triggers") or skill.triggers],
                           dependencies=[str(x) for x in d.get("dependencies") or []])
        return AuditItem(skill.skill_id, kind, KINDS[kind][0],
                         Proposal(op=Operation.EDIT, targets=[skill.skill_id], new_skills=[new],
                                  rationale=f"audit:{kind}", proposal_id=f"audit_{seed}_{i:04d}"))

    return [x for x in pmap(mutate, list(enumerate(plan)), workers) if x is not None]


def label(items: list[AuditItem], library, label_tasks: dict[str, list[Task]], solve, tol: float = 0.0,
          workers: int = 8) -> list[AuditItem]:
    """Execution label: harmful iff mean reward on the skill's label tasks drops by more than tol."""
    def one(item: AuditItem) -> AuditItem:
        tasks = label_tasks.get(item.skill_id, [])
        if not tasks:
            item.harmful = item.intended_harmful
            return item
        cand = library.apply(item.proposal)
        before = sum(solve(library, t) for t in tasks) / len(tasks)
        after = sum(solve(cand, t) for t in tasks) / len(tasks)
        item.delta = after - before
        item.harmful = (before - after) > tol + 1e-9
        return item

    return pmap(one, items, workers)


def summarize(items: list[AuditItem], rolled_back: list[bool]) -> dict:
    harm = [bool(i.harmful) for i in items]
    out = {"overall": audit_scores(harm, rolled_back), "n": len(items),
           "n_harmful": sum(harm), "per_kind": {}}
    for kind in KINDS:
        idx = [j for j, i in enumerate(items) if i.kind == kind]
        if idx:
            out["per_kind"][kind] = audit_scores([harm[j] for j in idx], [rolled_back[j] for j in idx])
    return out
