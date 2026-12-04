"""Experiment grid. Each entry lists (benchmark, operator) cells, arms, seeds, and optional
config sweeps. `python -m srt run --exp <name>` runs one entry."""
from __future__ import annotations

BENCHMARKS = ["lifelong", "sealqa", "officeqa"]
OPERATORS = ["evoskill", "skillrl", "skillos", "alita-g"]
MAIN_SEEDS = [7, 19, 42]
ATTR_SEEDS = [7, 19, 42, 88, 137]
ANCHOR = [("lifelong", "skillrl")]
ATTR_CELLS = [("lifelong", "skillrl"), ("lifelong", "evoskill"), ("sealqa", "skillrl"),
              ("sealqa", "evoskill"), ("officeqa", "skillrl"), ("officeqa", "alita-g")]

EXPERIMENTS: dict[str, dict] = {
    "smoke": {"cells": ANCHOR, "arms": ["vanilla", "srt"], "seeds": [7], "rounds": 20,
              "overrides": {"eval.every": 10, "eval.heldout_size": 20, "eval.adapt_size": 20,
                            "benchmark.initial_skills": 8, "srt.refresh_period": 10}},
    "main": {"cells": [(b, o) for b in BENCHMARKS for o in OPERATORS], "arms": ["vanilla", "srt"],
             "seeds": MAIN_SEEDS},
    "cpe": {"cells": ANCHOR, "arms": ["vanilla", "replay", "cpe03", "cpe07", "srt"], "seeds": MAIN_SEEDS},
    "attribution": {"cells": ATTR_CELLS, "arms": ["vanilla", "replay", "selfverify", "failure_set", "srt"],
                    "seeds": ATTR_SEEDS, "rounds": 300},
    "persistence": {"cells": ANCHOR, "seeds": ATTR_SEEDS, "rounds": 300,
                    "arms": ["regen_matched_norepair", "regen_matched", "regen_uncapped_norepair",
                             "regen_uncapped", "srt_no_repair", "srt"]},
    "persistence_cells": {"cells": ATTR_CELLS, "arms": ["regen_matched", "srt"], "seeds": ATTR_SEEDS, "rounds": 300},
    "repair_tests": {"cells": ANCHOR, "arms": ["srt", "srt_repair_regen_history", "srt_repair_regen_candidate"],
                     "seeds": MAIN_SEEDS, "rounds": 300},
    "ablation": {"cells": ANCHOR, "seeds": MAIN_SEEDS,
                 "arms": ["srt", "srt_no_negative", "srt_no_repair", "srt_exact_match", "srt_no_paraphrase",
                          "srt_no_severity"]},
    "refresh": {"cells": ANCHOR, "seeds": MAIN_SEEDS,
                "arms": ["srt_fixed", "srt_append_only", "srt_periodic10", "srt", "srt_every_update",
                         "srt_carry_critical", "vanilla"]},
    "suite_size": {"cells": ANCHOR, "arms": ["srt"], "seeds": MAIN_SEEDS,
                   "sweep": [{"srt.suite_size": v} for v in (4, 6, 8, 10, 12)]},
    "beta": {"cells": ANCHOR, "arms": ["srt"], "seeds": MAIN_SEEDS,
             "sweep": [{"srt.beta": v} for v in (0.3, 0.4, 0.5, 0.6, 0.7)]},
    "repair_budget": {"cells": ANCHOR, "arms": ["srt"], "seeds": MAIN_SEEDS,
                      "sweep": [{"srt.repair_budget": v} for v in (0, 1, 2, 3, 5)]},
    "refresh_period": {"cells": ANCHOR, "arms": ["srt"], "seeds": MAIN_SEEDS,
                       "sweep": [{"srt.refresh_period": v} for v in (10, 25, 50, 100, 200)]},
    "buffer_size": {"cells": ANCHOR, "arms": ["srt"], "seeds": MAIN_SEEDS,
                    "sweep": [{"buffer.size": v} for v in (8, 16, 32, 64, 128)]},
    "buffer_policy": {"cells": ANCHOR, "arms": ["srt"], "seeds": MAIN_SEEDS,
                      "sweep": [{"buffer.policy": v} for v in ("fifo", "reservoir", "stratified", "kcenter")]},
    "lambda": {"cells": ANCHOR, "arms": ["vanilla", "replay", "cpe03", "cpe07", "srt"], "seeds": MAIN_SEEDS},
    "backbone": {"cells": ANCHOR, "arms": ["srt"], "seeds": [7],
                 "sweep": "backbone"},   # expanded from configs/models.json -> backbone_grid
}


def sweep_tag(ov: dict) -> str:
    return "__".join(f"{k.split('.')[-1]}={v}".replace("/", "-") for k, v in sorted(ov.items())) if ov else ""


def expand(name: str, models: dict | None = None) -> list[dict]:
    spec = EXPERIMENTS[name]
    sweep = spec.get("sweep") or [{}]
    if sweep == "backbone":
        grid = (models or {}).get("backbone_grid") or []
        if not grid:
            raise ValueError("add a `backbone_grid` list to configs/models.json for the backbone experiment")
        sweep = [{"models.policy": p, "models.synthesizer": s} for p in grid for s in grid]
    jobs = []
    for ov in sweep:
        merged = {**spec.get("overrides", {}), **ov}
        for b, o in spec["cells"]:
            for arm in spec["arms"]:
                for seed in spec["seeds"]:
                    jobs.append({"benchmark": b, "operator": o, "arm": arm, "seed": seed,
                                 "rounds": spec.get("rounds"), "overrides": merged, "sweep": sweep_tag(ov)})
    return jobs
