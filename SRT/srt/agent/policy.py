"""Frozen policy pi: retrieve skills S_t, then produce a trajectory tau.

ReAct-style loop. Each turn the model emits tool calls as JSON lines
`{"tool": ..., "args": {...}}` or a final answer on a line starting with `FINAL:`.
Tools are built per task by the benchmark (`benchmark.tools_for(task)`), so each
episode starts from a fresh environment. Retrieval uses the frozen BM25 retriever of
SkillLibrary. Every model call is cached on (seed, task, skill contents, transcript), so
two arms that present the same skills on the same task replay the same sample.
"""
from __future__ import annotations

import json
import re

from ..core.types import Skill, Task, ToolCall, Trajectory
from ..llm.client import LLMClient
from ..prompts import load as load_prompt

_FINAL = re.compile(r"^\s*\**FINAL\**\s*:\s*(.*)$", re.M | re.I)


class Policy:
    def __init__(self, client: LLMClient, model: str, tool_provider, *, top_k: int = 3,
                 temperature: float = 0.7, max_turns: int = 6, seed: int = 0,
                 max_tokens: int | None = None):
        self.client = client
        self.model = model
        self.tool_provider = tool_provider   # callable(Task) -> ToolRegistry
        self.top_k = top_k
        self.temperature = temperature
        self.max_turns = max_turns
        self.seed = seed
        self.max_tokens = max_tokens
        self.template = load_prompt("policy")

    def act(self, task: Task, *, skills: list[Skill] | None = None, library=None,
            round: int = -1, sample: int = 0, max_turns: int | None = None) -> Trajectory:
        """Run one episode on `task`, either with explicit `skills` or retrieving from `library`."""
        if skills is None:
            skills = library.retrieve(task.prompt, k=self.top_k) if library is not None else []
        tools = self.tool_provider(task)
        skill_block = "\n\n".join(s.render() for s in skills) or "(no skills retrieved)"
        transcript = self.template.format(skills=skill_block, tools=tools.describe(), task=task.prompt)
        skill_key = [s.content_hash() for s in skills]

        trace: list[ToolCall] = []
        final, tokens = "", 0
        try:
            for turn in range(max_turns or self.max_turns):
                r = self.client.complete(
                    self.model, [{"role": "user", "content": transcript}],
                    temperature=self.temperature, max_tokens=self.max_tokens, stage="execution",
                    cache_key={"seed": self.seed, "sample": sample, "task": task.task_id,
                               "skills": skill_key, "turn": turn})
                tokens += r.tokens
                text = r.text or ""
                m = _FINAL.search(text)
                calls = parse_calls(text[: m.start()] if m else text)
                if not m:
                    calls = calls[:1]   # one action per turn unless the model also finishes
                for c in calls:
                    out = tools.call(str(c["tool"]), c.get("args", {}) or {})
                    trace.append(ToolCall(tool=str(c["tool"]), args=c.get("args", {}) or {}, output=out))
                    transcript += f"\n\nTool call: {json.dumps(c, ensure_ascii=False)}\nTool output: {out}"
                if m:
                    final = m.group(1).strip()
                    break
                if not calls:
                    lines = [l for l in text.strip().splitlines() if l.strip()]
                    final = lines[-1].strip() if lines else ""
                    break
                transcript += "\n\nContinue. Call another tool or give `FINAL: <answer>`."
        finally:
            env_state = tools.internal("__state__")
            tools.close()

        ids = [s.skill_id for s in skills]
        return Trajectory(task_id=task.task_id, task_prompt=task.prompt, category=task.cluster,
                          trace=trace, final_answer=final.splitlines()[0].strip() if final else "",
                          retrieved=ids, skills_used=ids,
                          skill_versions={s.skill_id: s.version for s in skills},
                          round=round, tokens=tokens, env_state=env_state)


def parse_calls(text: str) -> list[dict]:
    """Extract every top-level JSON object with a "tool" key, single- or multi-line."""
    out, depth, start, in_str, esc = [], 0, -1, False, False
    for i, ch in enumerate(text):
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"' and depth > 0:
            in_str = True
        elif ch == "{":
            if depth == 0:
                start = i
            depth += 1
        elif ch == "}" and depth > 0:
            depth -= 1
            if depth == 0 and start >= 0:
                try:
                    d = json.loads(text[start:i + 1])
                except json.JSONDecodeError:
                    d = None
                if isinstance(d, dict) and "tool" in d:
                    if not isinstance(d.get("args", {}), dict):
                        d["args"] = {"input": d.get("args")}
                    out.append(d)
                start = -1
    return out
