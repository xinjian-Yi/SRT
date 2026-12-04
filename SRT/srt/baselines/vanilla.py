"""Vanilla evolution: every proposal is admitted unchanged."""
from __future__ import annotations

from ..core.types import Decision
from .base import Admission


class Vanilla(Admission):
    name = "vanilla"

    def admit(self, proposal, library, *, round=0, inspiring_trajs=None, gold_by_task=None):
        return self.decide(proposal, library, Decision.ADMIT_DIRECT)
