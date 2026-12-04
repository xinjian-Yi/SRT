"""Command-line interface.

    python -m srt check                                   environment, data, and model config
    python -m srt cell  --benchmark lifelong --operator skillrl --arm srt --seed 7
    python -m srt run   --exp main [--workers 4] [--dry-run]
    python -m srt audit --benchmark lifelong --seed 42
    python -m srt hidden --benchmark lifelong --seed 42
    python -m srt tables [--exp main]

Common options: --backend {litellm,mock}  --out runs  --set key=value (repeatable)
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import traceback
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path


def _setup_logging(level: str) -> None:
    logging.basicConfig(level=getattr(logging, level.upper()), format="%(asctime)s %(levelname)s %(message)s",
                        datefmt="%H:%M:%S")
    for noisy in ("LiteLLM", "litellm", "httpx", "httpcore", "openai", "anthropic"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def _parse_set(items: list[str]) -> dict:
    out = {}
    for it in items or []:
        if "=" not in it:
            raise SystemExit(f"--set expects key=value, got {it!r}")
        k, v = it.split("=", 1)
        try:
            out[k.strip()] = json.loads(v)
        except json.JSONDecodeError:
            out[k.strip()] = v
    return out


def _common(p: argparse.ArgumentParser) -> None:
    p.add_argument("--backend", choices=["litellm", "mock"], default=os.environ.get("SRT_BACKEND", "litellm"),
                   help="mock = offline deterministic backend, no API keys")
    p.add_argument("--out", default="runs")
    p.add_argument("--set", dest="overrides", action="append", default=[], metavar="KEY=VALUE",
                   help="config override, e.g. --set srt.beta=0.3 --set runtime.workers=16")
    p.add_argument("--log", default="INFO")


# ---------------------------------------------------------------------- commands
def cmd_check(a) -> int:
    from .benchmarks import make_benchmark
    from .runner.cell import ROOT, load_cfg

    ok = True
    print(f"python {sys.version.split()[0]}")
    for mod in ("litellm", "pandas", "pyarrow", "numpy", "yaml"):
        try:
            __import__(mod)
            print(f"  [ok] {mod}")
        except ImportError:
            print(f"  [missing] {mod}  ->  pip install -e .")
            ok = False
    for name in ("lifelong", "sealqa", "officeqa"):
        cfg, bcfg, models = load_cfg(name, _parse_set(a.overrides))
        try:
            b = make_benchmark(bcfg, ROOT)
            tasks = b.tasks()
            s = b.splits(7).summary()
            t = tasks[0]
            print(f"  [ok] {name}: {len(tasks)} tasks, splits(seed 7)={s}")
            print(f"       sample: id={t.task_id} cluster={t.cluster} prompt={t.prompt[:90]!r} gold={str(t.gold)[:60]!r}")
            clusters = sorted({x.cluster for x in tasks})
            print(f"       {len(clusters)} behavior clusters, e.g. {clusters[:4]}")
            if name != "lifelong" or bcfg.get("os", {}).get("backend") == "local":
                print("       tools:\n" + "\n".join("         " + l for l in b.tools_overview().splitlines()))
        except Exception as e:
            print(f"  [fail] {name}: {e}")
            ok = False
    print("models:", json.dumps({k: v for k, v in models.items() if k != "backbone_grid"}, indent=2))
    keys = {"openai/": "OPENAI_API_KEY", "anthropic/": "ANTHROPIC_API_KEY", "together_ai/": "TOGETHERAI_API_KEY",
            "gemini/": "GEMINI_API_KEY", "deepseek/": "DEEPSEEK_API_KEY"}
    used = {models.get("policy"), models.get("synthesizer"), models.get("proposer"), *models.get("judge_panel", [])}
    for prefix, env in keys.items():
        if any(str(m).startswith(prefix) for m in used):
            have = bool(os.environ.get(env))
            print(f"  [{'ok' if have else 'missing'}] {env}")
            ok &= have or a.backend == "mock"
    return 0 if ok else 1


def _run_job(job: dict) -> dict:
    from .runner.cell import run_cell

    _setup_logging(job.pop("_log", "INFO"))
    try:
        return run_cell(job["benchmark"], job["operator"], job["arm"], job["seed"], out_dir=job["out"],
                        rounds=job.get("rounds"), overrides=job.get("overrides"), backend=job["backend"],
                        skip_done=not job.get("force"), tag=job.get("tag", ""))
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}", "trace": traceback.format_exc(),
                **{k: job[k] for k in ("benchmark", "operator", "arm", "seed")}}


def cmd_cell(a) -> int:
    job = {"benchmark": a.benchmark, "operator": a.operator, "arm": a.arm, "seed": a.seed, "rounds": a.rounds,
           "overrides": _parse_set(a.overrides), "backend": a.backend, "out": a.out, "force": a.force, "_log": a.log}
    res = _run_job(job)
    if "error" in res:
        print(res["trace"], file=sys.stderr)
        return 1
    keys = ("a_ret0", "a_ret", "a_adapt", "erosion", "cpi", "final_coverage", "decisions", "wall_clock")
    print(json.dumps({k: res.get(k) for k in keys if k in res}, indent=2, default=str))
    return 0


def cmd_run(a) -> int:
    from .experiments import expand
    from .runner.cell import load_cfg

    _, _, models = load_cfg("lifelong")
    jobs = expand(a.exp, models)
    extra = _parse_set(a.overrides)
    out = Path(a.out) / a.exp
    for j in jobs:
        j.update(backend=a.backend, force=a.force, _log=a.log, overrides={**j["overrides"], **extra},
                 out=str(out / j["sweep"]) if j["sweep"] else str(out),
                 tag=f"{a.exp}:{j['benchmark']}/{j['operator']}/{j['arm']}/s{j['seed']}" + (f"[{j['sweep']}]" if j["sweep"] else ""))
        if a.rounds:
            j["rounds"] = a.rounds
    print(f"[{a.exp}] {len(jobs)} cells -> {out}")
    if a.dry_run:
        for j in jobs:
            print(f"  {j['tag']}  rounds={j['rounds'] or 'default'}")
        return 0
    # round-0 state is shared per (benchmark, seed): build it once before fanning out
    seen, first = set(), []
    for j in jobs:
        key = (j["benchmark"], j["seed"], j["out"], json.dumps(j["overrides"], sort_keys=True))
        if key not in seen:
            seen.add(key)
            first.append(j)
    rest = [j for j in jobs if j not in first]
    failures = []

    def consume(results):
        for r in results:
            if "error" in r:
                failures.append(r)
                print(f"  [fail] {r['benchmark']}/{r['operator']}/{r['arm']}/s{r['seed']}: {r['error']}")
            else:
                print(f"  [done] {r['benchmark']}/{r['operator']}/{r['arm']}/s{r['seed']}  "
                      f"A_ret={r['a_ret']:.1f} A_adapt={r['a_adapt']:.1f} erosion={r['erosion']:.1f} CPI={r['cpi']:.1f}")

    for batch in (first, rest):
        if a.workers <= 1:
            consume(_run_job(dict(j)) for j in batch)
        else:
            with ProcessPoolExecutor(a.workers) as ex:
                consume(f.result() for f in as_completed([ex.submit(_run_job, dict(j)) for j in batch]))
    print(f"[{a.exp}] {len(jobs) - len(failures)} ok, {len(failures)} failed")
    if failures:
        (out / "failures.json").write_text(json.dumps(failures, indent=2))
    from .report import write_report
    print(write_report(out, a.exp))
    return 1 if failures else 0


def cmd_audit(a) -> int:
    from .runner.studies import AUDIT_STRATEGIES, run_audit

    res = run_audit(a.benchmark, a.seed, n_per_kind=a.n_per_kind, strategies=a.strategies or AUDIT_STRATEGIES,
                    overrides=_parse_set(a.overrides), backend=a.backend, out_dir=a.out)
    for k, v in res["results"].items():
        o = v["overall"]
        print(f"{k:22s} F1={o['f1']:.3f}  false_rollback={o['false_rollback']:.3f}  missed={o['missed_regression']:.3f}")
    return 0


def cmd_hidden(a) -> int:
    from .runner.studies import run_hidden

    res = run_hidden(a.benchmark, a.seed, n_episodes=a.episodes, strategies=a.strategies or ("srt", "srt_predicate_only"),
                     overrides=_parse_set(a.overrides), backend=a.backend, out_dir=a.out)
    for k, v in res["results"].items():
        print(f"{k:22s} exposed={v['exposed']:.1f}  hidden={v['hidden']:.1f}  hidden_old={v['hidden_old']:.1f}")
    return 0


def cmd_tables(a) -> int:
    from .report import write_report

    root = Path(a.out)
    exps = [a.exp] if a.exp else sorted(p.name for p in root.iterdir() if p.is_dir() and not p.name.startswith("_"))
    for e in exps:
        print(write_report(root / e, e))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m srt", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("check", help="verify data, dependencies, and API keys")
    _common(p)
    p.set_defaults(fn=cmd_check)

    from .runner.cell import ALL_ARMS
    p = sub.add_parser("cell", help="run one (benchmark, operator, arm, seed)")
    p.add_argument("--benchmark", required=True, choices=["lifelong", "sealqa", "officeqa"])
    p.add_argument("--operator", default="skillrl", choices=["evoskill", "skillrl", "skillos", "alita-g"])
    p.add_argument("--arm", default="srt", choices=ALL_ARMS)
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--rounds", type=int)
    p.add_argument("--force", action="store_true", help="rerun even if summary.json exists")
    _common(p)
    p.set_defaults(fn=cmd_cell)

    from .experiments import EXPERIMENTS
    p = sub.add_parser("run", help="run a whole experiment from srt/experiments.py")
    p.add_argument("--exp", required=True, choices=sorted(EXPERIMENTS))
    p.add_argument("--workers", type=int, default=1, help="cells in parallel (processes)")
    p.add_argument("--rounds", type=int, help="override rounds for every cell")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--force", action="store_true")
    _common(p)
    p.set_defaults(fn=cmd_run)

    p = sub.add_parser("audit", help="mutation audit (F1 / false rollback / missed regression)")
    p.add_argument("--benchmark", default="lifelong", choices=["lifelong", "sealqa", "officeqa"])
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--n-per-kind", type=int, default=50, help="edits per mutation kind (6 kinds)")
    p.add_argument("--strategies", nargs="*")
    _common(p)
    p.set_defaults(fn=cmd_audit)

    p = sub.add_parser("hidden", help="exposed vs. hidden pass rates")
    p.add_argument("--benchmark", default="lifelong", choices=["lifelong", "sealqa", "officeqa"])
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--episodes", type=int, default=300)
    p.add_argument("--strategies", nargs="*")
    _common(p)
    p.set_defaults(fn=cmd_hidden)

    p = sub.add_parser("tables", help="aggregate summaries into markdown/CSV tables")
    p.add_argument("--exp")
    _common(p)
    p.set_defaults(fn=cmd_tables)

    a = ap.parse_args(argv)
    _setup_logging(a.log)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
