"""Evolution operator Phi: skill library + experience -> at most one proposed change per round.

The four operators (EvoSkill, SkillRL, SkillOS, ALITA-G) differ in *what* they propose;
admission is always the controller's job, so the same operator output feeds every arm.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass

from ..core.types import Operation, Proposal, Skill, Trajectory
from ..llm.client import LLMClient
from ..prompts import load as load_prompt

log = logging.getLogger(__name__)


@dataclass
class OperatorContext:
    library: object
    buffers: dict
    round: int
    recent: list[Trajectory]


class EvolutionOperator:
    name = "base"
    strategy = "Make the smallest change that captures the new experience."

    def __init__(self, client: LLMClient, model: str, *, temperature: float = 0.7, seed: int = 0,
                 library_view: int = 8):
        self.client = client
        self.model = model
        self.temperature = temperature
        self.seed = seed
        self.library_view = library_view
        self.template = load_prompt("proposal")
        self._counter = 0

    def propose(self, ctx: OperatorContext) -> Proposal | None:
        raise NotImplementedError

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def failures(ctx: OperatorContext) -> list[Trajectory]:
        return [t for t in ctx.recent if t.reward is not None and not t.success]

    def relevant_skills(self, ctx: OperatorContext, hint: list[str] | None) -> list[Skill]:
        ids = [i for i in (hint or []) if i in ctx.library]
        for t in reversed(ctx.recent):
            ids.extend(i for i in t.retrieved if i in ctx.library and i not in ids)
        if len(ids) < self.library_view and ctx.recent:
            for s in ctx.library.retrieve(ctx.recent[-1].task_prompt, k=self.library_view):
                if s.skill_id not in ids:
                    ids.append(s.skill_id)
        return [ctx.library.get(i) for i in ids[: self.library_view]]

    def ask(self, ctx: OperatorContext, hint: list[str] | None = None, extra: str = "") -> Proposal | None:
        skills = self.relevant_skills(ctx, hint)
        prompt = self.template.format(
            operator=self.name, strategy=self.strategy + (f"\n\n{extra}" if extra else ""),
            library="\n\n".join(s.render() for s in skills) or "(empty library)",
            experience="\n\n".join(t.render(1500) for t in ctx.recent[-6:]) or "(no experience yet)")
        try:
            data = self.client.json(self.model, [{"role": "user", "content": prompt}], stage="proposal",
                                    temperature=self.temperature,
                                    cache_key={"seed": self.seed, "op": self.name, "round": ctx.round,
                                               "lib": [s.content_hash() for s in skills],
                                               "recent": [t.task_id for t in ctx.recent[-6:]]})
        except Exception as e:
            log.warning("[%s] proposal failed at round %d: %s", self.name, ctx.round, e)
            return None
        return self.to_proposal(data, ctx)

    def new_skill_id(self, ctx: OperatorContext) -> str:
        self._counter += 1
        return f"sk_{self.name.lower().replace('-', '')}_{ctx.round:04d}_{self._counter}"

    def to_proposal(self, data, ctx: OperatorContext) -> Proposal | None:
        if isinstance(data, list):
            data = data[0] if data else None
        if not isinstance(data, dict):
            return None
        try:
            op = Operation(str(data.get("op", "")).lower().strip())
        except ValueError:
            return None
        targets = [t for t in (data.get("targets") or []) if t in ctx.library]
        new: list[Skill] = []
        for raw in (data.get("new_skills") or []):
            if not isinstance(raw, dict):
                continue
            sid = str(raw.get("skill_id") or "")
            if op == Operation.ADD and (not sid or sid in ctx.library):
                sid = self.new_skill_id(ctx)
            if op == Operation.EDIT and sid not in targets:
                sid = targets[0] if targets else sid
            if op == Operation.MERGE:
                sid = sid if sid in targets else (targets[0] if targets else sid)
            if not sid:
                continue
            prev = ctx.library.get(sid)
            new.append(Skill(skill_id=sid, description=str(raw.get("description", "")).strip(),
                             recipe=str(raw.get("recipe", "")).strip(),
                             triggers=[str(x) for x in raw.get("triggers") or []],
                             dependencies=[str(x) for x in raw.get("dependencies") or []],
                             version=(prev.version + 1) if prev else 0,
                             meta={"proposed_by": self.name, "round": ctx.round}))
            if op in (Operation.EDIT, Operation.MERGE, Operation.ADD):
                break                                   # one resulting skill per proposal
        valid = {
            Operation.EDIT: bool(targets) and bool(new) and bool(new[0].recipe),
            Operation.ADD: bool(new) and bool(new[0].recipe),
            Operation.MERGE: len(targets) >= 2 and bool(new),
            Operation.DELETE: bool(targets) and len(ctx.library) > 1,
        }[op]
        if not valid:
            return None
        if op == Operation.EDIT:
            targets = targets[:1]
        if op == Operation.DELETE:
            targets, new = targets[:1], []
        return Proposal(op=op, targets=targets, new_skills=new, rationale=str(data.get("rationale", ""))[:500],
                        motivating_tasks=[t.task_id for t in ctx.recent[-3:]], round=ctx.round,
                        proposal_id=f"u_{self.seed}_{ctx.round:05d}")


def make_operator(name: str, client: LLMClient, model: str, **kw) -> EvolutionOperator:
    from .alita_g import AlitaGOperator
    from .evoskill import EvoSkillOperator
    from .skillos import SkillOSOperator
    from .skillrl import SkillRLOperator

    table = {"evoskill": EvoSkillOperator, "skillrl": SkillRLOperator, "skillos": SkillOSOperator,
             "alita-g": AlitaGOperator, "alita_g": AlitaGOperator, "alitag": AlitaGOperator}
    key = name.strip().lower()
    if key not in table:
        raise KeyError(f"unknown operator {name!r}; choose from evoskill, skillrl, skillos, alita-g")
    return table[key](client, model, **kw)
