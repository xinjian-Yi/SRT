"""SkillRL: utility-driven updates. The skill most often retrieved in recent failures is
updated, tightening both its recipe and its retrieval triggers."""
from __future__ import annotations

from collections import Counter

from .base import EvolutionOperator, OperatorContext


class SkillRLOperator(EvolutionOperator):
    name = "SkillRL"
    strategy = (
        "Tie the update to skill utility. The first skill listed is the one most often retrieved in "
        "recent failures. Update it: tighten its retrieval triggers as well as its recipe so it fires "
        "where it helps and stops firing where it hurts. Prefer a narrow edit over a rewrite.")

    def propose(self, ctx: OperatorContext):
        fails = self.failures(ctx)
        if not fails:
            return None
        counts = Counter(sid for t in fails for sid in t.retrieved if sid in ctx.library)
        return self.ask(ctx, hint=[sid for sid, _ in counts.most_common(3)])
