"""Benchmark interface: tasks, per-task tools, verifier, and seeded splits."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from ..agent.tools import ToolRegistry
from ..core.types import Task, Trajectory
from ..utils.safe_math import calculator_tool


@dataclass
class Splits:
    old: list[Task] = field(default_factory=list)
    new: list[Task] = field(default_factory=list)
    heldout: list[Task] = field(default_factory=list)
    validation: list[Task] = field(default_factory=list)

    def summary(self) -> dict:
        return {k: len(getattr(self, k)) for k in ("old", "new", "heldout", "validation")}

    def all(self) -> list[Task]:
        return self.old + self.new + self.heldout + self.validation


class Benchmark:
    name = "base"
    verifier_kind = "exact_match"

    def __init__(self, cfg: dict, root: str | Path | None = None, judge=None):
        self.cfg = cfg
        base = Path(root) if root else Path(__file__).resolve().parents[2]
        data_root = Path(cfg["data_root"]).expanduser()
        self.root = data_root if data_root.is_absolute() else (base / data_root).resolve()
        self.judge = judge
        self._tasks: list[Task] | None = None
        self._index: dict[str, Task] = {}

    # ------------------------------------------------------------------ to implement
    def load(self) -> list[Task]:
        raise NotImplementedError

    def tools_for(self, task: Task) -> ToolRegistry:
        """Fresh tool environment for one episode on `task`."""
        return ToolRegistry().register("calculator", calculator_tool, "calculator(expr): arithmetic")

    def verify(self, task: Task, traj: Trajectory) -> float:
        raise NotImplementedError

    # ------------------------------------------------------------------ shared
    def tools_overview(self, tasks: list[Task] | None = None) -> str:
        """Union of tool descriptions over one task per family (environments are closed again)."""
        seen: dict[str, str] = {}
        by_cat: dict[str, Task] = {}
        for t in tasks or self.tasks():
            by_cat.setdefault(t.category, t)
        for cat, t in sorted(by_cat.items()):
            reg = self.tools_for(t)
            try:
                for n in reg.names():
                    seen.setdefault(n, f"{reg.docs.get(n, '')}  [{cat}]")
            finally:
                reg.close()
        return "\n".join(f"- {n}: {d}" for n, d in sorted(seen.items())) or "(no tools)"

    def tasks(self) -> list[Task]:
        if self._tasks is None:
            if not self.root.exists():
                raise FileNotFoundError(f"[{self.name}] data_root not found: {self.root}")
            self._tasks = self.load()
            if not self._tasks:
                raise RuntimeError(f"[{self.name}] no tasks loaded from {self.root}")
            self._index = {t.task_id: t for t in self._tasks}
        return self._tasks

    def get(self, task_id: str) -> Task | None:
        self.tasks()
        base = task_id.split("::", 1)[0]
        return self._index.get(task_id) or self._index.get(base)

    def splits(self, seed: int) -> Splits:
        from .splits import make_splits
        return make_splits(self.tasks(), self.cfg.get("split", {}), seed)
