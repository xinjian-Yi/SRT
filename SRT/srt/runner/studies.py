"""Reliability studies on a fixed library state: mutation audit and hidden-input pass rates.

Both studies start from the round-0 library of a (benchmark, seed), build SRT suites for it,
and present the same edits to every admission strategy, each on a fresh copy of the library.
"""
from __future__ import annotations

import copy
import logging
import random
from collections import defaultdict
from pathlib import Path

from ..baselines import Env, FailureSetReject, SelfVerifyOnce
from ..benchmarks import make_benchmark
from ..eval.audit import label, make_mutations, summarize
from ..eval.hidden import hidden_split, pass_rate
from ..llm.judge import MajorityJudge
from ..agent.policy import Policy
from ..srt.controller import Controller, ControllerConfig
from ..srt.executor import Executor
from ..srt.maintenance import make_maintenance
from ..srt.suite_store import SuiteStore
from ..srt.synthesizer import Synthesizer
from ..utils.io import deep_merge, ensure_dir, pmap, write_json
from ..utils.seed import set_seed
from .cell import ARM_OVERRIDES, ROOT, _round0, build_client, load_cfg

log = logging.getLogger(__name__)
AUDIT_STRATEGIES = ("failure_set", "selfverify", "srt", "srt_predicate_only", "srt_no_retirement",
                    "srt_no_negative", "srt_exact_match")


class _Ctx:
    def __init__(self, benchmark, seed, overrides, backend, out_dir):
        self.cfg, self.bcfg, self.models = load_cfg(benchmark, overrides)
        set_seed(seed)
        self.seed = seed
        self.workers = int(self.cfg.get("runtime", {}).get("workers", 8))
        self.client = build_client(self.cfg, self.models, backend, seed)
        self.judge = MajorityJudge(self.client, self.models.get("judge_panel"),
                                   votes=self.cfg["srt"].get("judge_votes", 5))
        self.bench = make_benchmark(self.bcfg, ROOT, judge=self.judge)
        self.splits = self.bench.splits(seed)
        llm = self.cfg["llm"]
        self.policy = Policy(self.client, self.models["policy"], self.bench.tools_for,
                             top_k=self.cfg["retrieval"]["top_k"], temperature=llm["policy_temperature"],
                             max_turns=self.cfg["policy"]["max_turns"], seed=seed)
        self.library, self.buffers = _round0(self.bench, self.splits, self.client, self.models, self.policy,
                                             self.cfg, self.bcfg, seed, out_dir, self.workers)
        self.executor = Executor(self.policy, task_lookup=self.bench.get, workers=self.workers)
        self.env = Env(policy=self.policy, client=self.client, buffers=self.buffers, verifier=self.bench.verify,
                       old_pool=self.splits.old, task_lookup=self.bench.get, proposer_model=self.models["proposer"],
                       rng=random.Random(seed), seed=seed, workers=self.workers)

    def solve(self, library, task) -> float:
        traj = self.policy.act(task, library=library)
        return float(self.bench.verify(task, traj))

    def srt(self, arm: str):
        c = deep_merge(self.cfg["srt"], ARM_OVERRIDES.get(arm, {}))
        suites = SuiteStore()
        synth = Synthesizer(self.client, self.models["synthesizer"], suite_size=c["suite_size"],
                            temperature=self.cfg["llm"]["synthesis_temperature"], seed=self.seed)
        kw = {k: c[k] for k in ("use_negative", "use_trace", "use_paraphrase", "use_severity", "exact_match_outcomes")}
        make_maintenance(c, synthesizer=synth, executor=self.executor, suites=suites, buffers=self.buffers,
                         judge=self.judge, synth_kwargs=kw, workers=self.workers).bootstrap(self.library, 0)
        ctrl = Controller(executor=self.executor, suites=suites, client=self.client,
                          proposer_model=self.models["proposer"], judge=self.judge, synthesizer=synth,
                          buffers=self.buffers, seed=self.seed,
                          cfg=ControllerConfig(beta=c["beta"], repair_budget=c["repair_budget"],
                                               repair_feedback=c["repair_feedback"],
                                               predicate_retirement=c["predicate_retirement"],
                                               use_severity=c["use_severity"]))
        return ctrl, suites

    def strategy(self, name: str):
        if name == "failure_set":
            return FailureSetReject(self.env), None
        if name == "selfverify":
            return SelfVerifyOnce(self.env), None
        return self.srt(name)


def run_audit(benchmark: str, seed: int, *, n_per_kind: int = 50, strategies=AUDIT_STRATEGIES,
              overrides=None, backend="litellm", out_dir="runs", label_tasks_per_skill: int = 6) -> dict:
    ctx = _Ctx(benchmark, seed, overrides, backend, out_dir)
    skills = [s for s in ctx.library.skills.values() if ctx.buffers.get(s.skill_id) and
              ctx.buffers[s.skill_id].successes()]
    items = make_mutations(ctx.client, ctx.models["synthesizer"], skills, n_per_kind, seed, ctx.workers)
    # label tasks: held-out old tasks routed to each skill (never seen by any strategy)
    routed = defaultdict(list)
    for t in ctx.splits.heldout:
        for s in ctx.library.retrieve(t.prompt, k=ctx.policy.top_k):
            if len(routed[s.skill_id]) < label_tasks_per_skill:
                routed[s.skill_id].append(t)
    items = label(items, ctx.library, routed, ctx.solve, workers=ctx.workers)
    log.info("[audit] %d edits, %d harmful by execution", len(items), sum(bool(i.harmful) for i in items))

    results = {}
    for name in strategies:
        strat, _ = ctx.strategy(name)

        def decide(item):
            lib = copy.deepcopy(ctx.library)
            res = strat.admit(copy.deepcopy(item.proposal), lib, round=0)
            return not res.admitted

        rolled = pmap(decide, items, max(1, ctx.workers // 4))
        results[name] = summarize(items, rolled)
        log.info("[audit] %-20s F1=%.3f  FR=%.3f  MR=%.3f", name, results[name]["overall"]["f1"],
                 results[name]["overall"]["false_rollback"], results[name]["overall"]["missed_regression"])
    out = {"benchmark": benchmark, "seed": seed, "items": [i.to_dict() for i in items], "results": results}
    write_json(ensure_dir(Path(out_dir) / "audit") / f"{benchmark}_seed{seed}.json", out)
    return out


def run_hidden(benchmark: str, seed: int, *, n_episodes: int = 100, strategies=("srt", "srt_predicate_only"),
               overrides=None, backend="litellm", out_dir="runs") -> dict:
    """Snapshot matching = exact-match outcomes without paraphrases (`srt_exact_match` + no paraphrase)."""
    ctx = _Ctx(benchmark, seed, overrides, backend, out_dir)
    split = hidden_split(ctx.client, ctx.models["synthesizer"], ctx.splits.heldout, seed=seed, workers=ctx.workers)
    skills = [s for s in ctx.library.skills.values() if ctx.buffers.get(s.skill_id) and
              ctx.buffers[s.skill_id].successes()]
    items = make_mutations(ctx.client, ctx.models["synthesizer"], skills, max(1, n_episodes // 6), seed, ctx.workers)
    results = {}
    for name in strategies:
        strat, _ = ctx.strategy(name)
        rates = {"exposed": [], "hidden": [], "hidden_old": []}
        for item in items:
            lib = copy.deepcopy(ctx.library)
            res = strat.admit(copy.deepcopy(item.proposal), lib, round=0)
            if not res.admitted:
                continue
            for k in rates:
                rates[k].append(pass_rate(ctx.solve, lib, split[k], ctx.workers))
        results[name] = {k: (sum(v) / len(v) if v else float("nan")) for k, v in rates.items()}
        results[name]["n_admitted"] = len(rates["exposed"])
        log.info("[hidden] %-20s exposed=%.1f hidden=%.1f old=%.1f", name, results[name]["exposed"],
                 results[name]["hidden"], results[name]["hidden_old"])
    out = {"benchmark": benchmark, "seed": seed, "results": results}
    write_json(ensure_dir(Path(out_dir) / "hidden") / f"{benchmark}_seed{seed}.json", out)
    return out
