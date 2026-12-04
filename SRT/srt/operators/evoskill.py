"""EvoSkill / CoEvoSkills: co-evolve a skill with its success criterion, starting from the
most recent failure and preferring edits of the responsible skill."""
from __future__ import annotations

from .base import EvolutionOperator, OperatorContext


class EvoSkillOperator(EvolutionOperator):
    name = "EvoSkill"
    strategy = (
        "Co-evolve the skill with its success criterion. Start from the most recent FAILED "
        "trajectory, name the step where the recipe stopped being sufficient, and edit the skill "
        "responsible for that step so it is covered. Add a new skill only if no existing skill "
        "is responsible. Reuse existing dependency names.")

    def propose(self, ctx: OperatorContext):
        fails = self.failures(ctx)
        if not fails and ctx.round % 2:
            return None                       # nothing to learn from this round
        return self.ask(ctx, hint=fails[-1].retrieved[:1] if fails else None)
