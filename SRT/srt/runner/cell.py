"""Assemble and run one (benchmark, operator, arm, seed) cell.

Arms
  vanilla, replay, cpe03, cpe07, selfverify, failure_set, random_control
  srt                       full method
  srt_<variant>             ablations / maintenance strategies (ARM_OVERRIDES)
  regen_<variant>           regenerated-tests arms of the persistence study (REGEN_ARMS)

Pairing: the round-0 library and buffers are built once per (benchmark, seed) and reused by
every arm and operator; all LLM calls are cached on the seed, so arms of a cell see the same
proposals and the same policy samples wherever their libraries coincide.
"""
from __future__ import annotations

import logging
import os
import pickle
import random
from pathlib import Path

from ..agent.policy import Policy
from ..baselines import (CPE, Env, FailureSetReject, RandomControl, Regenerated, Replay, SelfVerifyOnce,
                         Vanilla)
from ..benchmarks import make_benchmark
from ..core.library import SkillLibrary
from ..eval.coverage import coverage
from ..llm.client import CostTracker, LLMClient
from ..llm.judge import MajorityJudge
from ..llm.mock import OfflineBackend
from ..operators import make_operator
from ..srt.controller import Controller, ControllerConfig
from ..srt.executor import Executor
from ..srt.maintenance import make_maintenance
from ..srt.suite_store import SuiteStore
from ..srt.synthesizer import Synthesizer
from ..utils.cache import DiskCache
from ..utils.io import deep_merge, dotted_to_nested, ensure_dir, load_yaml, read_json, write_json
from ..utils.seed import set_seed
from .bootstrap import initial_library, warm_buffers
from .logging import RunLogger
from .stream import EvolutionStream, StreamConfig

log = logging.getLogger(__name__)
ROOT = Path(__file__).resolve().parents[2]

ARM_OVERRIDES: dict[str, dict] = {
    "srt": {},
    "srt_no_negative": {"use_negative": False},
    "srt_no_repair": {"repair_budget": 0},
    "srt_exact_match": {"exact_match_outcomes": True},
    "srt_no_paraphrase": {"use_paraphrase": False},
    "srt_no_severity": {"use_severity": False},
    "srt_predicate_only": {"repair_feedback": "predicate_only"},
    "srt_no_retirement": {"predicate_retirement": False},
    "srt_fixed": {"maintenance": "fixed"},
    "srt_append_only": {"maintenance": "append_only"},
    "srt_periodic10": {"maintenance": "periodic", "refresh_period": 10},
    "srt_every_update": {"maintenance": "every_update"},
    "srt_carry_critical": {"carry_critical": True},
    "srt_repair_regen_history": {"repair_tests": "regen_history"},
    "srt_repair_regen_candidate": {"repair_tests": "regen_candidate"},
}
REGEN_ARMS = {  # name -> (suite_size, repair, condition)
    "regen_matched_norepair": (4, False, "history"),
    "regen_matched": (4, True, "history"),
    "regen_uncapped_norepair": (8, False, "history"),
    "regen_uncapped": (8, True, "history"),
    "regen_candidate": (8, True, "candidate"),
}
BASELINE_ARMS = ("vanilla", "replay", "cpe03", "cpe07", "selfverify", "failure_set", "random_control")
ALL_ARMS = BASELINE_ARMS + tuple(ARM_OVERRIDES) + tuple(REGEN_ARMS)


def load_cfg(benchmark: str, overrides: dict | None = None) -> tuple[dict, dict, dict]:
    default = load_yaml(ROOT / "configs" / "default.yaml")
    bench = load_yaml(ROOT / "configs" / "benchmarks" / f"{benchmark}.yaml")
    models = read_json(ROOT / "configs" / "models.json")
    ov = dotted_to_nested(overrides or {})
    default = deep_merge(default, {k: v for k, v in ov.items() if k not in ("benchmark", "models")})
    bench = deep_merge(bench, ov.get("benchmark", {}))
    models = deep_merge(models, ov.get("models", {}))
    return default, bench, models


def build_client(cfg: dict, models: dict, backend: str, seed: int) -> LLMClient:
    llm = cfg["llm"]
    cache_dir = Path(llm.get("cache_dir", "runs/llm_cache"))
    cache_dir = cache_dir if cache_dir.is_absolute() else ROOT / cache_dir
    if backend == "mock":
        cache_dir = cache_dir.parent / (cache_dir.name + "_mock")
    return LLMClient(llm, cache=DiskCache(cache_dir, enabled=llm.get("cache", True)), tracker=CostTracker(),
                     models=models, backend=OfflineBackend(seed) if backend == "mock" else None)


def run_cell(benchmark: str, operator: str, arm: str, seed: int, *, out_dir: str | Path = "runs",
             rounds: int | None = None, overrides: dict | None = None, backend: str = "litellm",
             heldout_eval_size: int | None = None, adapt_eval_size: int | None = None,
             skip_done: bool = True, tag: str = "") -> dict:
    if arm not in ALL_ARMS:
        raise KeyError(f"unknown arm {arm!r}; choose from {', '.join(ALL_ARMS)}")
    cfg, bcfg, models = load_cfg(benchmark, overrides)
    out_dir = Path(out_dir)
    logger_dir = out_dir / f"{benchmark}__{operator}" / arm / f"seed{seed}"
    if skip_done and (logger_dir / "summary.json").exists():
        log.info("skip %s (summary exists)", logger_dir)
        return read_json(logger_dir / "summary.json")

    rng = set_seed(seed)
    workers = int(cfg.get("runtime", {}).get("workers", 8))
    client = build_client(cfg, models, backend, seed)
    judge = MajorityJudge(client, models.get("judge_panel"), votes=cfg["srt"].get("judge_votes", 5))
    bench = make_benchmark(bcfg, ROOT, judge=judge)
    splits = bench.splits(seed)
    log.info("[%s] splits %s", benchmark, splits.summary())
    llm = cfg["llm"]
    policy = Policy(client, models["policy"], bench.tools_for, top_k=cfg["retrieval"]["top_k"],
                    temperature=llm["policy_temperature"], max_turns=cfg["policy"]["max_turns"], seed=seed,
                    max_tokens=cfg["policy"].get("max_tokens"))

    # ---- round-0 state, shared by every arm/operator of this (benchmark, seed)
    library, buffers = _round0(bench, splits, client, models, policy, cfg, bcfg, seed, out_dir, workers)

    gold = {t.task_id: t.gold for t in splits.old + splits.new}
    env = Env(policy=policy, client=client, buffers=buffers, verifier=bench.verify, old_pool=splits.old,
              task_lookup=bench.get, proposer_model=models["proposer"], rng=random.Random(seed), seed=seed,
              workers=workers)
    op = make_operator(operator, client, models["proposer"], temperature=llm["proposer_temperature"], seed=seed)
    logger = RunLogger(out_dir, benchmark, operator, arm, seed, tag=tag)

    srt_cfg = deep_merge(cfg["srt"], ARM_OVERRIDES.get(arm, {}))
    executor = Executor(policy, task_lookup=bench.get, workers=workers)
    synth = Synthesizer(client, models["synthesizer"], suite_size=srt_cfg["suite_size"],
                        temperature=llm["synthesis_temperature"], seed=seed)
    ctrl_cfg = ControllerConfig(beta=srt_cfg["beta"], repair_budget=srt_cfg["repair_budget"],
                                repair_feedback=srt_cfg["repair_feedback"],
                                predicate_retirement=srt_cfg["predicate_retirement"],
                                use_severity=srt_cfg["use_severity"], repair_tests=srt_cfg["repair_tests"])
    maintenance, suites, coverage_fn = None, None, None
    if arm.startswith("srt"):
        suites = SuiteStore()
        synth_kw = {k: srt_cfg[k] for k in ("use_negative", "use_trace", "use_paraphrase", "use_severity",
                                           "exact_match_outcomes")}
        maintenance = make_maintenance(srt_cfg, synthesizer=synth, executor=executor, suites=suites,
                                       buffers=buffers, judge=judge, synth_kwargs=synth_kw, workers=workers)
        log.info("[%s] synthesizing initial suites for %d skills", logger.tag, len(library))
        maintenance.bootstrap(library, 0)
        admission = Controller(executor=executor, suites=suites, client=client, proposer_model=models["proposer"],
                               judge=judge, cfg=ctrl_cfg, synthesizer=synth, buffers=buffers, seed=seed)
        coverage_fn = lambda tasks: coverage(tasks, suites, lambda t: [s.skill_id for s in
                                                                      library.retrieve(t.prompt, k=policy.top_k)])
    elif arm in REGEN_ARMS:
        size, repair, cond = REGEN_ARMS[arm]
        admission = Regenerated(env, executor, synth, suite_size=size, repair=repair, condition=cond,
                                judge=judge, cfg=ctrl_cfg)
    else:
        b = cfg.get("baselines", {})
        admission = {
            "vanilla": lambda: Vanilla(env),
            "replay": lambda: Replay(env, budget=b.get("replay_budget", 512), sample=b.get("replay_sample", 16)),
            "cpe03": lambda: CPE(env, lam=0.3),
            "cpe07": lambda: CPE(env, lam=0.7),
            "selfverify": lambda: SelfVerifyOnce(env, n_traj=b.get("selfverify_traj", 8)),
            "failure_set": lambda: FailureSetReject(env, n_tasks=b.get("failure_set_tasks", 8)),
            "random_control": lambda: RandomControl(env, n_tasks=b.get("failure_set_tasks", 8)),
        }[arm]()

    scfg = StreamConfig(rounds=rounds or bcfg["rounds"], eval_every=cfg["eval"]["every"],
                        lambdas=cfg["eval"]["lambdas"], cpi_lambda=cfg["eval"]["cpi_lambda"],
                        heldout_eval_size=heldout_eval_size or cfg["eval"].get("heldout_size"),
                        adapt_eval_size=adapt_eval_size or cfg["eval"].get("adapt_size"),
                        seed=seed, workers=workers)
    stream = EvolutionStream(library=library, buffers=buffers, policy=policy, operator=op, admission=admission,
                             verifier=bench.verify, splits=splits, cfg=scfg, logger=logger,
                             maintenance=maintenance, buf_cfg=cfg["buffer"], coverage_fn=coverage_fn,
                             gold_by_task=gold)
    summary = stream.run()
    summary.update({"benchmark": benchmark, "operator": operator, "arm": arm, "seed": seed,
                    "rounds": scfg.rounds, "backend": backend, "splits": splits.summary(),
                    "cost": client.tracker.summary(), "wall_clock": logger.wall_clock,
                    "cache_hit_rate": client.cache.hit_rate if client.cache else 0.0,
                    "config": {"srt": srt_cfg, "buffer": cfg["buffer"]}})
    if suites is not None:
        summary["lifecycle_per_100"] = maintenance.lifecycle_per_100()
        summary["final_coverage"] = coverage_fn(splits.heldout)
        logger.save("suites.json", suites.to_dict())
    logger.save("library.json", library.to_dict())
    logger.save("summary.json", summary)
    return summary


def _round0(bench, splits, client, models, policy, cfg, bcfg, seed, out_dir, workers):
    """Build (or load) the initial library and warmed buffers for this benchmark and seed."""
    key = f"{bench.name}_seed{seed}_{models['policy'].replace('/', '-')}_{bcfg.get('initial_skills')}"
    path = ensure_dir(Path(out_dir) / "_round0") / f"{key}.pkl"
    if path.exists():
        with open(path, "rb") as f:
            return pickle.load(f)          # fresh objects on every load
    log.info("[%s] inducing initial library (%d skills) from %d old tasks", bench.name,
             bcfg.get("initial_skills", 62), len(splits.old))
    tools_desc = bench.tools_overview(splits.old)
    skills = initial_library(client, models["proposer"], splits.old, tools_desc,
                             n_skills=bcfg.get("initial_skills", 62), seed=seed, workers=workers)
    library = SkillLibrary(skills)
    log.info("[%s] warming buffers on %d old tasks", bench.name, len(splits.old))
    buffers, trajs = warm_buffers(policy, bench.verify, library, splits.old, cfg["buffer"], seed, workers)
    log.info("[%s] round-0 old-pool accuracy %.1f%%", bench.name,
             100 * sum(t.reward for t in trajs) / max(len(trajs), 1))
    tmp = path.with_suffix(f".{os.getpid()}.tmp")
    with open(tmp, "wb") as f:
        pickle.dump((library, buffers), f)
    os.replace(tmp, path)
    with open(path, "rb") as f:
        return pickle.load(f)
