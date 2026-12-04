"""SealQA: fact-seeking QA under noisy search; normalized exact-match verifier.

Files seal-0 / seal-hard / longseal.parquet, columns: question, answer, urls, freshness,
question_types, effective_year, search_results (retrieved pages: title, url, date, text).
Tools:
  read_documents(start, count)   the search results shipped with the question
  search(query)                  only when SealQA.search_fn is set (live web search)
  calculator(expr)
"""
from __future__ import annotations

import logging
import re
import unicodedata
from typing import Callable

from ..agent.tools import ToolRegistry
from ..core.types import Task, Trajectory
from ..utils.safe_math import calculator_tool
from .base import Benchmark
from .columns import as_text, decode, plain

log = logging.getLogger(__name__)


def normalize(s: str) -> str:
    s = unicodedata.normalize("NFKC", str(s)).lower().strip()
    s = re.sub(r"[^\w\s.%-]", " ", s)
    s = re.sub(r"\b(a|an|the)\b", " ", s)
    s = re.sub(r"(?<=\d),(?=\d{3})", "", s)
    s = re.sub(r"\.(?!\d)", " ", s)
    return " ".join(s.split())


class SealQA(Benchmark):
    name = "sealqa"
    verifier_kind = "exact_match"
    search_fn: Callable[[str], str] | None = None   # plug a real web-search backend here

    def load(self) -> list[Task]:
        import pandas as pd

        tasks: list[Task] = []
        for sub in self.cfg.get("subsets", ["seal-0", "seal-hard", "longseal"]):
            path = self.root / f"{sub}.parquet"
            if not path.exists():
                raise FileNotFoundError(f"[sealqa] missing {path}")
            df = pd.read_parquet(path)
            for i, row in enumerate(df.to_dict("records")):
                docs = plain(decode(row.get("search_results")))
                if isinstance(docs, str):
                    docs = [docs] if docs.strip() else None
                qtype = as_text(plain(row.get("question_types"))) or "all"
                tasks.append(Task(
                    task_id=f"{sub}-{i:04d}", benchmark=self.name, category=sub,
                    prompt=as_text(row["question"]).strip(), gold=as_text(plain(row["answer"])).strip(),
                    meta={"documents": docs or None, "urls": as_text(row.get("urls")),
                          "freshness": as_text(plain(row.get("freshness"))),
                          "cluster": f"{sub}/{qtype[:40]}"}))
            log.info("[sealqa] %s: %d tasks", sub, len(df))
        return tasks

    def tools_for(self, task: Task) -> ToolRegistry:
        reg = ToolRegistry().register("calculator", calculator_tool, "calculator(expr): arithmetic")
        fn = type(self).search_fn
        if fn is not None:
            reg.register("search", lambda a: fn(str(a.get("query", ""))),
                         "search(query): web search, returns titles + snippets")
        docs = task.meta.get("documents")
        if docs:
            items = docs if isinstance(docs, list) else [docs]

            def fmt(d) -> str:
                if isinstance(d, dict):
                    head = " | ".join(str(d.get(k, "")) for k in ("title", "url", "date") if d.get(k))
                    return f"{head}\n{str(d.get('text', ''))[:3000]}"
                return as_text(d)[:3000]

            def read_documents(a: dict) -> str:
                i, n = int(a.get("start", 0)), int(a.get("count", 3))
                return "\n\n".join(f"[{j}] {fmt(d)}" for j, d in enumerate(items[i:i + n], start=i)) \
                    or "no more documents"

            reg.register("read_documents", read_documents,
                         f"read_documents(start, count): read the {len(items)} retrieved documents")
        return reg

    def verify(self, task: Task, traj: Trajectory) -> float:
        a, g = normalize(traj.final_answer), normalize(task.gold)
        if not a or not g:
            return 0.0
        return float(a == g or (len(g) >= 4 and re.search(rf"(^|\s){re.escape(g)}($|\s)", a) is not None
                                and len(a) <= 3 * len(g)))
