"""JSONL run logging. Layout: <out>/<benchmark>__<operator>/<arm>/seed<seed>/"""
from __future__ import annotations

import time
from pathlib import Path

from ..utils.io import append_jsonl, ensure_dir, write_json


class RunLogger:
    def __init__(self, root: str | Path, benchmark: str, operator: str, arm: str, seed: int, tag: str = ""):
        self.dir = ensure_dir(Path(root) / f"{benchmark}__{operator}" / arm / f"seed{seed}")
        self.tag = tag or f"{benchmark}/{operator}/{arm}/s{seed}"
        for name in ("rounds.jsonl", "evals.jsonl", "decisions.jsonl"):
            (self.dir / name).unlink(missing_ok=True)
        self.t0 = time.time()

    def round(self, **kw) -> None:
        append_jsonl(self.dir / "rounds.jsonl", {"t": round(time.time() - self.t0, 2), **kw})

    def eval(self, **kw) -> None:
        append_jsonl(self.dir / "evals.jsonl", {"t": round(time.time() - self.t0, 2), **kw})

    def decision(self, entry: dict) -> None:
        append_jsonl(self.dir / "decisions.jsonl", entry)

    def save(self, name: str, obj) -> None:
        write_json(self.dir / name, obj)

    @property
    def summary_path(self) -> Path:
        return self.dir / "summary.json"

    @property
    def wall_clock(self) -> float:
        return time.time() - self.t0
