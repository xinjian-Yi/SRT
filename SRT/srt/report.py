"""Aggregate summary.json files of one experiment into markdown + CSV tables.

Tables
  results      per (benchmark, operator, arm[, sweep]): A_ret, A_adapt, erosion, CPI, coverage (mean ± std over seeds)
  paired       per cell: CPI delta of every arm vs. vanilla (paired bootstrap 95% CI over seeds)
  decisions    commit / repair / reject decomposition
  cost         admission + maintenance wall-clock and verifier tokens, overhead vs. vanilla
  lambda       CPI for lambda in {0.25, 0.5, 1, 2, 4}
"""
from __future__ import annotations

import csv
import json
from collections import defaultdict
from pathlib import Path

import numpy as np

from .eval.stats import paired_bootstrap_ci

VERIFIER_STAGES = ("synthesis", "judgment", "repair")


def load(root: Path) -> list[dict]:
    rows = []
    for f in sorted(Path(root).rglob("summary.json")):
        try:
            d = json.loads(f.read_text())
        except json.JSONDecodeError:
            continue
        rel = f.relative_to(root).parts          # [sweep/] cell / arm / seedN / summary.json
        if rel[0].startswith("_") or "audit" in rel or "hidden" in rel:
            continue
        d["sweep"] = rel[0] if len(rel) > 4 else ""
        rows.append(d)
    return rows


def _ms(vals) -> str:
    vals = [v for v in vals if v is not None and not (isinstance(v, float) and np.isnan(v))]
    if not vals:
        return "-"
    m = float(np.mean(vals))
    s = float(np.std(vals, ddof=1)) if len(vals) > 1 else 0.0
    return f"{m:.1f} ± {s:.2f}" if len(vals) > 1 else f"{m:.1f}"


def _md(header: list[str], rows: list[list]) -> str:
    out = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def _csv(path: Path, header, rows) -> None:
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def _verifier_tokens(r: dict) -> float:
    return sum(v.get("tokens", 0) for k, v in (r.get("cost") or {}).items() if k in VERIFIER_STAGES)


def write_report(root: str | Path, exp: str = "") -> str:
    root = Path(root)
    rows = load(root)
    if not rows:
        return f"[{exp}] no summary.json under {root}"
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for r in rows:
        groups[(r["benchmark"], r["operator"], r["sweep"], r["arm"])].append(r)
    keys = sorted(groups)
    parts = [f"# {exp or root.name}\n"]
    tdir = root / "tables"
    tdir.mkdir(exist_ok=True)

    # results
    h = ["benchmark", "operator", "sweep", "arm", "seeds", "A_ret", "A_adapt", "erosion", "CPI", "coverage"]
    body = [[b, o, s or "-", a, len(g), _ms(x["a_ret"] for x in g), _ms(x["a_adapt"] for x in g),
             _ms(x["erosion"] for x in g), _ms(x["cpi"] for x in g), _ms(x.get("final_coverage") for x in g)]
            for (b, o, s, a), g in ((k, groups[k]) for k in keys)]
    parts += ["## Results\n", _md(h, body), ""]
    _csv(tdir / "results.csv", h, body)

    # paired vs vanilla
    h2 = ["benchmark", "operator", "sweep", "arm", "dCPI", "95% CI", "dErosion", "p"]
    body2 = []
    for (b, o, s, a) in keys:
        if a == "vanilla":
            continue
        base = {x["seed"]: x for x in groups.get((b, o, s, "vanilla"), []) or groups.get((b, o, "", "vanilla"), [])}
        pairs = [(x, base[x["seed"]]) for x in groups[(b, o, s, a)] if x["seed"] in base]
        if len(pairs) < 2:
            continue
        ci = paired_bootstrap_ci([x["cpi"] for x, _ in pairs], [y["cpi"] for _, y in pairs])
        de = float(np.mean([x["erosion"] - y["erosion"] for x, y in pairs]))
        body2.append([b, o, s or "-", a, f"{ci['delta']:+.1f}", f"[{ci['lo']:+.1f}, {ci['hi']:+.1f}]", f"{de:+.1f}",
                      f"{ci['p']:.3g}"])
    if body2:
        parts += ["## Paired difference vs. vanilla (CPI, bootstrap over seeds)\n", _md(h2, body2), ""]
        _csv(tdir / "paired.csv", h2, body2)

    # decisions
    h3 = ["benchmark", "operator", "sweep", "arm", "proposals", "commit %", "repair entered %", "repair success %",
          "immediate reject %", "eventual reject %"]
    body3 = []
    for k in keys:
        g = groups[k]
        d = [x.get("decisions") or {} for x in g]
        body3.append([*k[:2], k[2] or "-", k[3], _ms(x.get("n") for x in d), _ms(x.get("commit") for x in d),
                      _ms(x.get("repair_entered") for x in d), _ms(x.get("repair_success") for x in d),
                      _ms(x.get("immediate_reject") for x in d), _ms(x.get("eventual_reject") for x in d)])
    parts += ["## Admission decisions\n", _md(h3, body3), ""]
    _csv(tdir / "decisions.csv", h3, body3)

    # cost
    h4 = ["benchmark", "operator", "sweep", "arm", "wall-clock s", "admission+maint s", "verifier ktok",
          "overhead % (wall)"]
    body4 = []
    for (b, o, s, a) in keys:
        g = groups[(b, o, s, a)]
        van = groups.get((b, o, s, "vanilla")) or groups.get((b, o, "", "vanilla")) or []
        vw = np.mean([x["wall_clock"] for x in van]) if van else None
        ov = [100.0 * (x["wall_clock"] - vw) / vw for x in g] if vw else []
        body4.append([b, o, s or "-", a, _ms(x["wall_clock"] for x in g),
                      _ms(x.get("admission_seconds", 0) + x.get("maintenance_seconds", 0) for x in g),
                      _ms(_verifier_tokens(x) / 1000 for x in g), _ms(ov) if ov else "-"])
    parts += ["## Cost\n", _md(h4, body4), ""]
    _csv(tdir / "cost.csv", h4, body4)

    # lambda
    lams = sorted({l for r in rows for l in (r.get("cpi_by_lambda") or {})}, key=float)
    if lams:
        h5 = ["benchmark", "operator", "sweep", "arm"] + [f"CPI λ={l}" for l in lams]
        body5 = [[*k[:2], k[2] or "-", k[3]] + [_ms(x["cpi_by_lambda"].get(l) for x in groups[k]) for l in lams]
                 for k in keys]
        parts += ["## CPI across λ\n", _md(h5, body5), ""]
        _csv(tdir / "lambda.csv", h5, body5)

    text = "\n".join(parts)
    (root / "report.md").write_text(text)
    return text + f"\n(saved to {root / 'report.md'} and {tdir}/*.csv)"
