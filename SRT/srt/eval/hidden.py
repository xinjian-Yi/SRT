"""Exposed vs. hidden pass rates.

Per behavior cluster: one paraphrase is exposed (the suite may be built from it), three
sibling paraphrases and up to ten old tasks are withheld from synthesis, execution and
repair. Pass rate = fraction of those tasks a committed version still solves.
"""
from __future__ import annotations

import logging
import random
from collections import defaultdict

from ..core.types import Task
from ..llm.client import parse_json
from ..prompts import load as load_prompt
from ..utils.io import pmap

log = logging.getLogger(__name__)


def paraphrase(client, model: str, task: Task, suffix: str, seed: int = 0) -> Task:
    prompt = load_prompt("paraphrase").format(prompt=task.prompt)
    try:
        r = client.complete(model, [{"role": "user", "content": prompt}], temperature=0.7, stage="synthesis",
                            json_mode=True, cache_key={"seed": seed, "para": task.task_id, "s": suffix})
        d = parse_json(r.text)
        text = str(d.get("paraphrase") or task.prompt) if isinstance(d, dict) else task.prompt
    except Exception as e:
        log.warning("paraphrase failed for %s: %s", task.task_id, e)
        text = task.prompt
    return task.with_prompt(text, suffix)


def hidden_split(client, model: str, tasks: list[Task], *, n_clusters: int | None = None, n_sib: int = 3,
                 n_old: int = 10, seed: int = 0, workers: int = 8) -> dict[str, list[Task]]:
    rng = random.Random(seed)
    by: dict[str, list[Task]] = defaultdict(list)
    for t in tasks:
        by[t.cluster].append(t)
    clusters = sorted(by)[:n_clusters] if n_clusters else sorted(by)
    jobs, hidden_old = [], []
    for c in clusters:
        ts = list(by[c])
        rng.shuffle(ts)
        anchor = ts[0]
        jobs.append(("exposed", anchor, "exp"))
        jobs.extend(("hidden", anchor, f"hid{i}") for i in range(n_sib))
        hidden_old.extend(ts[1:1 + n_old])
    made = pmap(lambda j: (j[0], paraphrase(client, model, j[1], j[2], seed)), jobs, workers)
    return {"exposed": [t for k, t in made if k == "exposed"], "hidden": [t for k, t in made if k == "hidden"],
            "hidden_old": hidden_old}


def pass_rate(solve, library, tasks: list[Task], workers: int = 8) -> float:
    if not tasks:
        return 0.0
    return 100.0 * sum(r >= 1.0 for r in pmap(lambda t: solve(library, t), tasks, workers)) / len(tasks)
