"""SkillOS: manage the library as a resource pool -- merge overlapping skills, delete skills
that never help, otherwise edit the weakest one."""
from __future__ import annotations

import itertools

from ..core.library import tokenize
from ..core.types import Operation, Proposal
from .base import EvolutionOperator, OperatorContext


class SkillOSOperator(EvolutionOperator):
    name = "SkillOS"
    strategy = (
        "Manage the library as a resource pool. If two listed skills overlap in purpose, merge them; "
        "if a listed skill never helps, delete it; otherwise edit the skill with the weakest recent "
        "history.")

    def __init__(self, *a, merge_threshold: float = 0.6, gc_every: int = 25, **kw):
        super().__init__(*a, **kw)
        self.merge_threshold = merge_threshold
        self.gc_every = gc_every

    def _overlap(self, ctx: OperatorContext):
        ids = [s.skill_id for s in self.relevant_skills(ctx, None)]
        best, best_j = None, 0.0
        for a, b in itertools.combinations(ids, 2):
            wa = set(tokenize(ctx.library.get(a).description + " " + " ".join(ctx.library.get(a).triggers)))
            wb = set(tokenize(ctx.library.get(b).description + " " + " ".join(ctx.library.get(b).triggers)))
            if wa and wb:
                j = len(wa & wb) / len(wa | wb)
                if j > best_j:
                    best, best_j = (a, b), j
        return best if best_j >= self.merge_threshold else None

    def _unused(self, ctx: OperatorContext) -> str | None:
        for sid in sorted(ctx.library.ids()):
            buf = ctx.buffers.get(sid)
            if buf is not None and len(buf) >= 8 and not buf.successes():
                return sid
        return None

    def propose(self, ctx: OperatorContext):
        pair = self._overlap(ctx)
        if pair is not None:
            return self.ask(ctx, hint=list(pair),
                            extra=f"Skills `{pair[0]}` and `{pair[1]}` overlap; propose a merge.")
        if ctx.round % self.gc_every == 0 and len(ctx.library) > 10:
            victim = self._unused(ctx)
            if victim is not None:
                return Proposal(op=Operation.DELETE, targets=[victim], round=ctx.round,
                                rationale="retrieved repeatedly, never part of a successful trajectory",
                                proposal_id=f"u_{self.seed}_{ctx.round:05d}")
        if not self.failures(ctx):
            return None
        return self.ask(ctx)
