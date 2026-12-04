"""Data model.

Skill       s_k = (d_k, c_k, m_k): description, recipe, metadata (triggers, deps, version).
Trajectory  tau: task input, tool-call trace, final answer, verifier outcome, skill versions.
Predicate   (t*, phi, kappa) plus its lineage record
            <id, skill, v_created, (t*, phi, kappa), source_traj, v_last_pass, status>.
"""
from __future__ import annotations

import copy
import hashlib
import json
import uuid
from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any


class AssertionType(str, Enum):
    OUTCOME = "outcome"      # preserve a verified answer under an equivalence
    TRACE = "trace"          # preserve an execution property hidden by the answer
    NEGATIVE = "negative"    # prohibit a pattern seen in failed trajectories


class Severity(str, Enum):
    CRITICAL = "critical"
    WARN = "warn"


class PredicateStatus(str, Enum):
    ACTIVE = "active"
    SUSPENDED = "suspended"  # unresolved conflict; never enforced
    REPLACED = "replaced"    # not re-selected at refresh; kept for replay
    RETIRED = "retired"      # anchor behavior superseded / gold-label rule


class Operation(str, Enum):
    EDIT = "edit"
    ADD = "add"
    MERGE = "merge"
    DELETE = "delete"


class Decision(str, Enum):
    COMMIT = "commit"                      # all-pass on first execution
    COMMIT_REPAIRED = "repaired"           # all-pass after >= 1 repair
    REJECT_IMMEDIATE = "reject"            # critical fraction > beta
    REJECT_EXHAUSTED = "reject_exhausted"  # failures remain after K repairs
    ADMIT_DIRECT = "admit_direct"          # additions (no history) / vanilla

    @property
    def admitted(self) -> bool:
        return self in (Decision.COMMIT, Decision.COMMIT_REPAIRED, Decision.ADMIT_DIRECT)


def short_hash(obj: Any, n: int = 12) -> str:
    s = obj if isinstance(obj, str) else json.dumps(obj, sort_keys=True, default=str)
    return hashlib.sha256(s.encode()).hexdigest()[:n]


@dataclass
class Task:
    task_id: str
    benchmark: str
    category: str          # sub-benchmark / task family
    prompt: str
    gold: Any = None       # gold answer / verification payload
    meta: dict = field(default_factory=dict)

    @property
    def cluster(self) -> str:
        """Behavior cluster used for coverage and initial-library induction."""
        return str(self.meta.get("cluster") or self.category)

    def with_prompt(self, prompt: str, suffix: str) -> "Task":
        """Paraphrastic copy with the same verification payload."""
        t = copy.deepcopy(self)
        t.prompt = prompt
        t.task_id = f"{self.task_id}::{suffix}"
        t.meta["parent"] = self.task_id
        return t


@dataclass
class Skill:
    skill_id: str
    description: str
    recipe: str
    triggers: list[str] = field(default_factory=list)
    dependencies: list[str] = field(default_factory=list)
    version: int = 0
    meta: dict = field(default_factory=dict)

    def content_hash(self) -> str:
        return short_hash([self.skill_id, self.description, self.recipe, self.triggers, self.dependencies])

    def bumped(self, **changes) -> "Skill":
        s = copy.deepcopy(self)
        for k, v in changes.items():
            setattr(s, k, v)
        s.version = self.version + 1
        return s

    def render(self) -> str:
        deps = f"\nDepends on: {', '.join(self.dependencies)}" if self.dependencies else ""
        trig = f"\nUse when: {', '.join(self.triggers)}" if self.triggers else ""
        return f"### Skill `{self.skill_id}` (v{self.version})\n{self.description}{trig}{deps}\nRecipe:\n{self.recipe}"

    def to_dict(self) -> dict:
        return asdict(self)

    @staticmethod
    def from_dict(d: dict) -> "Skill":
        return Skill(**d)


@dataclass
class ToolCall:
    tool: str
    args: dict
    output: str = ""


@dataclass
class Trajectory:
    task_id: str
    task_prompt: str
    category: str
    trace: list[ToolCall]
    final_answer: str
    reward: float | None = None             # verifier outcome r(tau, t)
    retrieved: list[str] = field(default_factory=list)
    skills_used: list[str] = field(default_factory=list)
    skill_versions: dict[str, int] = field(default_factory=dict)
    traj_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    round: int = -1
    tokens: int = 0
    env_state: str = ""                     # benchmark-specific post-episode state (e.g. DB hash)

    @property
    def success(self) -> bool:
        return bool(self.reward is not None and self.reward >= 1.0 - 1e-9)

    def tool_sequence(self) -> list[str]:
        return [c.tool for c in self.trace]

    def render(self, max_chars: int = 2500) -> str:
        lines = [f"Task: {self.task_prompt[:800]}"]
        for i, c in enumerate(self.trace):
            out = c.output if len(c.output) < 300 else c.output[:300] + "..."
            lines.append(f"  [{i}] {c.tool}({json.dumps(c.args, ensure_ascii=False)[:300]}) -> {out}")
        lines.append(f"Final answer: {self.final_answer}")
        if self.reward is not None:
            lines.append(f"Verifier: {'PASS' if self.success else 'FAIL'}")
        s = "\n".join(lines)
        return s if len(s) <= max_chars else s[:max_chars] + "\n...[truncated]"

    def to_dict(self) -> dict:
        return asdict(self)

    @staticmethod
    def from_dict(d: dict) -> "Trajectory":
        d = dict(d)
        d["trace"] = [ToolCall(**c) for c in d.get("trace", [])]
        return Trajectory(**d)


@dataclass
class Predicate:
    """One regression test (t*, phi, kappa) with its lineage record."""
    skill_id: str
    input: str                      # t*: paraphrastic test input
    assertion_type: AssertionType
    spec: dict                      # phi: machine-readable predicate (srt/srt/predicates.py)
    severity: Severity
    v_created: int
    source_traj: str = ""
    source_task: str = ""           # original task id (carries tools / verification payload)
    cluster_id: str = ""            # behavior cluster of the source task
    v_last_pass: int = -1
    status: PredicateStatus = PredicateStatus.ACTIVE
    description: str = ""
    pid: str = field(default_factory=lambda: "p_" + uuid.uuid4().hex[:10])
    created_round: int = 0

    @property
    def is_active(self) -> bool:
        return self.status == PredicateStatus.ACTIVE

    def to_dict(self) -> dict:
        d = asdict(self)
        d["assertion_type"] = self.assertion_type.value
        d["severity"] = self.severity.value
        d["status"] = self.status.value
        return d

    @staticmethod
    def from_dict(d: dict) -> "Predicate":
        d = dict(d)
        d["assertion_type"] = AssertionType(d["assertion_type"])
        d["severity"] = Severity(d["severity"])
        d["status"] = PredicateStatus(d["status"])
        return Predicate(**d)


@dataclass
class Verdict:
    pid: str
    passed: bool
    severity: Severity
    assertion_type: AssertionType
    observed: str = ""
    detail: str = ""


@dataclass
class Proposal:
    """A candidate library change proposed by the evolution operator Phi."""
    op: Operation
    targets: list[str]                       # affected existing skill ids
    new_skills: list[Skill] = field(default_factory=list)
    rationale: str = ""
    motivating_tasks: list[str] = field(default_factory=list)
    round: int = -1
    proposal_id: str = field(default_factory=lambda: "u_" + uuid.uuid4().hex[:10])

    def with_skills(self, skills: list[Skill]) -> "Proposal":
        p = copy.copy(self)
        p.new_skills = list(skills)
        return p

    def to_dict(self) -> dict:
        return {
            "proposal_id": self.proposal_id, "op": self.op.value, "targets": self.targets,
            "new_skills": [s.to_dict() for s in self.new_skills], "rationale": self.rationale,
            "motivating_tasks": self.motivating_tasks, "round": self.round,
        }

    @staticmethod
    def from_dict(d: dict) -> "Proposal":
        return Proposal(
            op=Operation(d["op"]), targets=list(d["targets"]),
            new_skills=[Skill.from_dict(s) for s in d.get("new_skills", [])],
            rationale=d.get("rationale", ""), motivating_tasks=d.get("motivating_tasks", []),
            round=d.get("round", -1), proposal_id=d.get("proposal_id", "u_" + uuid.uuid4().hex[:10]),
        )
