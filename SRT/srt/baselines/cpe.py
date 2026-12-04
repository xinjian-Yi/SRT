"""CPE: diff-magnitude preservation with weight lambda (0.3 or 0.7).

An edit is admitted only if its normalised textual change is at most 1 - lambda; a larger
lambda trades adaptation for retention along a single scalar.
"""
from __future__ import annotations

import difflib

from ..core.types import Decision, Operation
from .base import Admission


def change_ratio(old, new) -> float:
    a = f"{old.description}\n{old.recipe}\n{' '.join(old.triggers)}"
    b = f"{new.description}\n{new.recipe}\n{' '.join(new.triggers)}"
    return 1.0 - difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()


class CPE(Admission):
    name = "cpe"

    def __init__(self, env, lam: float = 0.3):
        super().__init__(env)
        self.lam = lam

    def admit(self, proposal, library, *, round=0, inspiring_trajs=None, gold_by_task=None):
        if proposal.op == Operation.ADD:
            return self.decide(proposal, library, Decision.ADMIT_DIRECT)
        if proposal.op == Operation.DELETE:
            change = 1.0
        else:
            olds = [library.get(t) for t in proposal.targets if library.get(t)]
            change = max((min(change_ratio(o, s) for o in olds) for s in proposal.new_skills), default=0.0) \
                if olds else 0.0
        ok = change <= 1.0 - self.lam
        return self.decide(proposal, library, Decision.COMMIT if ok else Decision.REJECT_IMMEDIATE)
