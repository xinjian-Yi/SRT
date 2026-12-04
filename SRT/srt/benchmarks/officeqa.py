"""OfficeQA Pro: questions over parsed U.S. Treasury Bulletins; LLM-judge verifier.

CSV columns: uid, question, answer, source_docs, source_files, difficulty. Tools:
  list_bulletins()                      the files referenced by this question
  search_bulletin(file, query)          keyword search inside one bulletin
  read_bulletin(file, start, length)    raw text window
  calculator(expr)
Numeric answers are checked with a relative tolerance first (`verify.numeric_rtol`);
otherwise the five-vote judge decides.
"""
from __future__ import annotations

import logging
import re
from functools import lru_cache
from pathlib import Path

from ..agent.tools import ToolRegistry
from ..core.types import Task, Trajectory
from ..llm.judge import equivalent_text
from ..utils.safe_math import calculator_tool
from .base import Benchmark

log = logging.getLogger(__name__)
_NUM = re.compile(r"-?\$?\d[\d,]*\.?\d*")


def parse_number(s: str) -> float | None:
    s = str(s)
    m = _NUM.search(s)
    if not m:
        return None
    try:
        v = float(m.group(0).replace(",", "").replace("$", ""))
    except ValueError:
        return None
    return v / 100.0 if "%" in s[m.end():m.end() + 2] else v


class OfficeQA(Benchmark):
    name = "officeqa"
    verifier_kind = "llm_judge"

    def load(self) -> list[Task]:
        import pandas as pd

        df = pd.read_csv(self.root / self.cfg.get("csv", "officeqa_pro.csv"))
        missing = 0
        tasks: list[Task] = []
        for i, row in enumerate(df.to_dict("records")):
            files = [f.strip() for f in re.split(r"[;,\s]+", str(row.get("source_files", ""))) if f.strip().endswith(".txt")]
            missing += sum(1 for f in files if not (self.corpus / f).exists())
            diff = str(row.get("difficulty", "all"))
            tasks.append(Task(task_id=str(row.get("uid") or f"oq-{i:04d}"), benchmark=self.name,
                              category=diff, prompt=str(row["question"]).strip(), gold=str(row["answer"]).strip(),
                              meta={"files": files, "cluster": f"{diff}/{_topic(str(row['question']))}"}))
        if missing:
            log.warning("[officeqa] %d referenced bulletin files are missing from %s", missing, self.corpus)
        return tasks

    @property
    def corpus(self) -> Path:
        return self.root / self.cfg.get("corpus_dir", "treasury_bulletins_parsed/transformed")

    @lru_cache(maxsize=256)
    def _read(self, name: str) -> str:
        p = (self.corpus / Path(name).name)
        return p.read_text(errors="ignore") if p.exists() else ""

    def tools_for(self, task: Task) -> ToolRegistry:
        files = list(task.meta.get("files", []))
        reg = ToolRegistry().register("calculator", calculator_tool, "calculator(expr): arithmetic")

        def list_bulletins(a: dict) -> str:
            return "\n".join(f"{f} ({len(self._read(f))} chars)" for f in files) or "no source files"

        def search_bulletin(a: dict) -> str:
            f = str(a.get("file") or (files[0] if files else ""))
            text = self._read(f)
            if not text:
                return f"ERROR: file {f!r} not available"
            terms = [t for t in re.split(r"\s+", str(a.get("query", "")).lower()) if len(t) > 2]
            hits = []
            for m in re.finditer(re.escape(terms[0]) if terms else r"$^", text.lower()):
                window = text[max(0, m.start() - 300): m.start() + 600]
                score = sum(t in window.lower() for t in terms)
                hits.append((score, m.start(), window))
            hits.sort(key=lambda h: (-h[0], h[1]))
            return "\n---\n".join(f"@{pos}: {w}" for _, pos, w in hits[: int(a.get("k", 3))]) or "no hits"

        def read_bulletin(a: dict) -> str:
            f = str(a.get("file") or (files[0] if files else ""))
            text = self._read(f)
            start = max(0, int(a.get("start", 0)))
            return text[start:start + min(int(a.get("length", 3000)), 6000)] or "ERROR: empty range"

        reg.register("list_bulletins", list_bulletins, "list_bulletins(): source files for this question")
        reg.register("search_bulletin", search_bulletin, "search_bulletin(file, query, k=3): find passages")
        reg.register("read_bulletin", read_bulletin, "read_bulletin(file, start, length): read a text window")
        return reg

    def verify(self, task: Task, traj: Trajectory) -> float:
        ans, gold = traj.final_answer, str(task.gold)
        if not ans.strip():
            return 0.0
        a, g = parse_number(ans), parse_number(gold)
        if a is not None and g is not None:
            rtol = float(self.cfg.get("verify", {}).get("numeric_rtol", 0.01))
            if abs(a - g) <= rtol * max(1.0, abs(g)):
                return 1.0
            if _is_numeric(gold):
                return 0.0
        if equivalent_text(gold, ans):
            return 1.0
        if self.judge is None:
            return 0.0
        ok, _ = self.judge.equivalent(task.prompt, gold, ans, allow_order=True)
        return float(ok)


def _is_numeric(s: str) -> bool:
    return bool(re.fullmatch(r"\s*-?\$?[\d,]*\.?\d+\s*%?\s*(million|billion|thousand)?\s*", s, re.I))


def _topic(q: str) -> str:
    q = q.lower()
    for k in ("defense", "debt", "receipts", "expenditure", "interest", "savings", "gold", "tax", "deficit"):
        if k in q:
            return k
    return "other"
