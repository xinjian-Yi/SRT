"""Erosion curves (held-out erosion every eval period) for one experiment directory.

    python scripts/make_figures.py runs/main
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402


def main(root: str) -> None:
    root = Path(root)
    curves: dict[tuple, dict[str, list]] = defaultdict(lambda: defaultdict(list))
    for f in root.rglob("evals.jsonl"):
        arm, cell = f.parent.parent.name, f.parent.parent.parent.name
        pts = [json.loads(l) for l in f.read_text().splitlines() if l.strip()]
        curves[cell][arm].append([(p["round"], p["erosion"]) for p in pts])
    if not curves:
        print(f"no evals.jsonl under {root}")
        return
    out = root / "figures"
    out.mkdir(exist_ok=True)
    for cell, arms in sorted(curves.items()):
        fig, ax = plt.subplots(figsize=(4.2, 3.0))
        for arm, runs in sorted(arms.items()):
            n = min(len(r) for r in runs)
            x = np.array([p[0] for p in runs[0][:n]])
            y = np.array([[p[1] for p in r[:n]] for r in runs])
            m, s = y.mean(0), y.std(0)
            ax.plot(x, m, label=arm, lw=1.8)
            ax.fill_between(x, m - s, m + s, alpha=0.15)
        ax.set_xlabel("round")
        ax.set_ylabel("erosion (pp)")
        ax.set_title(cell.replace("__", " × "), fontsize=10)
        ax.spines[["top", "right"]].set_visible(False)
        ax.legend(frameon=False, fontsize=8)
        fig.tight_layout()
        fig.savefig(out / f"erosion_{cell}.pdf")
        fig.savefig(out / f"erosion_{cell}.png", dpi=200)
        plt.close(fig)
    print(f"figures -> {out}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "runs/main")
