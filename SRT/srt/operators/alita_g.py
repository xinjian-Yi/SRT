"""ALITA-G / SkillFoundry: abstract a recurring procedure from several successes into a
reusable template skill, then instantiate it; adds new skills more often than the others."""
from __future__ import annotations

from .base import EvolutionOperator, OperatorContext


class AlitaGOperator(EvolutionOperator):
    name = "ALITA-G"
    strategy = (
        "Abstract before instantiating. Look across the trajectories for a repeated procedure. If no "
        "listed skill covers it, ADD a general template skill with descriptive triggers. If a listed "
        "skill already covers it, EDIT that skill so the template is instantiated correctly for the "
        "new inputs.")

    def propose(self, ctx: OperatorContext):
        wins, fails = [t for t in ctx.recent if t.success], self.failures(ctx)
        if not fails and len(wins) < 3:
            return None
        extra = "Prefer adding a template skill this round." if len(wins) >= 3 and ctx.round % 3 == 0 else ""
        return self.ask(ctx, hint=fails[-1].retrieved[:1] if fails else None, extra=extra)
