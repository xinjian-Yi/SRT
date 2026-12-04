"""SelfVerify-Once: a single LLM verdict on (original skill, candidate, 8 historical
trajectories). No persistence, versioning, typed predicates, or repair."""
from __future__ import annotations

import logging

from ..core.types import Decision, Operation
from ..prompts import load as load_prompt
from .base import Admission

log = logging.getLogger(__name__)


class SelfVerifyOnce(Admission):
    name = "selfverify"

    def __init__(self, env, n_traj: int = 8, model: str | None = None):
        super().__init__(env)
        self.n_traj = n_traj
        self.model = model or env.proposer_model
        self.template = load_prompt("selfverify")

    def admit(self, proposal, library, *, round=0, inspiring_trajs=None, gold_by_task=None):
        if proposal.op == Operation.ADD:
            return self.decide(proposal, library, Decision.ADMIT_DIRECT)
        old = [library.get(t) for t in proposal.targets if library.get(t)]
        trajs = [t for sid in proposal.targets for t in getattr(self.env.buffers.get(sid), "items", [])]
        trajs = trajs[-self.n_traj:]
        prompt = self.template.format(
            original="\n\n".join(s.render() for s in old) or "(none)",
            candidate="\n\n".join(s.render() for s in proposal.new_skills) or "(skill deleted)",
            trajectories="\n\n".join(t.render(1200) for t in trajs) or "(none)")
        try:
            data = self.env.client.json(self.model, [{"role": "user", "content": prompt}], stage="judgment",
                                        temperature=0.0, cache_key={"seed": self.env.seed, "sv": proposal.proposal_id})
            ok = bool(data.get("preserves", True)) if isinstance(data, dict) else True
        except Exception as e:
            log.warning("selfverify call failed (%s); admitting", e)
            ok = True
        return self.decide(proposal, library, Decision.COMMIT if ok else Decision.REJECT_IMMEDIATE, 1)
