"""Round-0 library and buffer warm-up.

The initial library is induced from the old pool: tasks are grouped by behavior cluster and
one skill is written per group with the proposer model (up to `n_skills`). Buffers are then
filled by running the frozen policy on the old pool; every trajectory goes into the buffer
of each skill it retrieved.
"""
from __future__ import annotations

import logging
from collections import defaultdict

from ..core.buffer import make_buffer
from ..core.types import Skill, Task
from ..llm.client import LLMClient
from ..utils.io import pmap

log = logging.getLogger(__name__)

INDUCE_PROMPT = """You are writing one entry of an agent's initial skill library.

Tasks in this family:
{tasks}

Available tools for these tasks:
{tools}

Write one reusable skill that would help solve any task of this family. The recipe must be
a short, concrete, step-by-step procedure that names the tools to call.

Return only:
{{"description": "...", "recipe": "...", "triggers": ["..."], "dependencies": []}}
"""


def initial_library(client: LLMClient, model: str, old_tasks: list[Task], tools_desc: str,
                    n_skills: int = 62, per_skill: int = 6, seed: int = 0, workers: int = 8) -> list[Skill]:
    groups: dict[str, list[Task]] = defaultdict(list)
    for t in old_tasks:
        groups[t.cluster].append(t)
    # split large clusters so the library reaches n_skills
    chunks: list[tuple[str, list[Task]]] = []
    order = sorted(groups, key=lambda c: -len(groups[c]))
    quota = {c: max(1, round(n_skills * len(groups[c]) / max(len(old_tasks), 1))) for c in order}
    for c in order:
        ts = groups[c]
        k = min(quota[c], max(1, len(ts) // 2))
        for i in range(k):
            chunks.append((c, ts[i::k][:per_skill]))
    chunks = chunks[:n_skills]

    def induce(item):
        i, (cluster, ts) = item
        prompt = INDUCE_PROMPT.format(tasks="\n".join(f"- {t.prompt[:400]}" for t in ts), tools=tools_desc)
        try:
            d = client.json(model, [{"role": "user", "content": prompt}], stage="proposal", temperature=0.7,
                            cache_key={"seed": seed, "induce": i, "tasks": [t.task_id for t in ts]})
        except Exception as e:
            log.warning("skill induction failed for %s: %s", cluster, e)
            d = {}
        d = d if isinstance(d, dict) else {}
        return Skill(skill_id=f"sk_{i:03d}", description=str(d.get("description") or f"Solve {cluster} tasks"),
                     recipe=str(d.get("recipe") or "Read the task, call the relevant tool, answer concisely."),
                     triggers=[str(x) for x in d.get("triggers") or [cluster.split("/")[-1]]],
                     dependencies=[str(x) for x in d.get("dependencies") or []], meta={"cluster": cluster})

    return pmap(induce, list(enumerate(chunks)), workers)


def warm_buffers(policy, verifier, library, tasks: list[Task], buf_cfg: dict, seed: int,
                 workers: int = 8) -> tuple[dict, list]:
    def run(t: Task):
        traj = policy.act(t, library=library, round=0)
        traj.reward = float(verifier(t, traj))
        return traj

    trajs = pmap(run, tasks, workers)
    buffers: dict = {}
    for traj in trajs:
        for sid in traj.retrieved:
            buffers.setdefault(sid, make_buffer(buf_cfg, seed)).add(traj)
    for sid in library.ids():
        buffers.setdefault(sid, make_buffer(buf_cfg, seed))
    return buffers, trajs
