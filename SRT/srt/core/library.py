"""Versioned skill library S with a frozen lexical retriever q(. | t, S).

Retrieval is deterministic BM25 over skill id, description and triggers, so held-out
evaluation always uses the same retriever. The BM25 index is rebuilt lazily after a change.
"""
from __future__ import annotations

import copy
import math
import re
import threading
from collections import Counter

from .types import Operation, Proposal, Skill

_TOKEN = re.compile(r"[A-Za-z0-9_]+")


def tokenize(text: str) -> list[str]:
    return [w.lower() for w in _TOKEN.findall(text)]


class _BM25:
    def __init__(self, skills: list[Skill], k1: float = 1.5, b: float = 0.75):
        self.skills = skills
        self.k1, self.b = k1, b
        self.docs = [Counter(tokenize(f"{s.skill_id.replace('_', ' ')} {s.description} {' '.join(s.triggers)}"))
                     for s in skills]
        self.lens = [sum(d.values()) for d in self.docs]
        self.avgdl = sum(self.lens) / max(len(self.lens), 1)
        df = Counter(w for d in self.docs for w in d)
        n = len(self.docs)
        self.idf = {w: math.log(1 + (n - c + 0.5) / (c + 0.5)) for w, c in df.items()}

    def top(self, query: str, k: int) -> list[Skill]:
        if not self.skills:
            return []
        q = set(tokenize(query)) & set(self.idf)
        scores = []
        for i, (d, ln) in enumerate(zip(self.docs, self.lens)):
            s = 0.0
            for w in q:
                tf = d.get(w)
                if tf:
                    s += self.idf[w] * tf * (self.k1 + 1) / (tf + self.k1 * (1 - self.b + self.b * ln / max(self.avgdl, 1e-9)))
            scores.append(s)
        order = sorted(range(len(self.skills)), key=lambda i: (-scores[i], self.skills[i].skill_id))
        hits = [self.skills[i] for i in order[:k] if scores[i] > 0]
        return hits or [self.skills[order[0]]]


class SkillLibrary:
    def __init__(self, skills: list[Skill] | None = None):
        self.skills: dict[str, Skill] = {}
        self.history: dict[str, list[Skill]] = {}    # every accepted version per skill id
        self._index: _BM25 | None = None
        self._lock = threading.Lock()
        for s in skills or []:
            self.put(s)

    # ------------------------------------------------------------------ basic ops
    def _dirty(self) -> None:
        self._index = None

    def put(self, skill: Skill) -> None:
        self.skills[skill.skill_id] = skill
        self.history.setdefault(skill.skill_id, []).append(copy.deepcopy(skill))
        self._dirty()

    def remove(self, skill_id: str) -> None:
        if self.skills.pop(skill_id, None) is not None:
            self._dirty()

    def get(self, skill_id: str) -> Skill | None:
        return self.skills.get(skill_id)

    def __contains__(self, skill_id: str) -> bool:
        return skill_id in self.skills

    def __len__(self) -> int:
        return len(self.skills)

    def ids(self) -> list[str]:
        return list(self.skills)

    def versions(self) -> dict[str, int]:
        return {k: s.version for k, s in self.skills.items()}

    def __getstate__(self):
        return {"skills": self.skills, "history": self.history}

    def __setstate__(self, state):
        self.skills, self.history = state["skills"], state["history"]
        self._index, self._lock = None, threading.Lock()

    # ------------------------------------------------------------------ proposals
    def apply(self, proposal: Proposal) -> "SkillLibrary":
        """Candidate library S' that `proposal` would produce. Shares unchanged Skill objects
        with S (skills are never mutated in place) and skips lineage bookkeeping."""
        cand = SkillLibrary()
        cand.skills = dict(self.skills)
        if proposal.op in (Operation.MERGE, Operation.DELETE):
            for sid in proposal.targets:
                cand.skills.pop(sid, None)
        for s in proposal.new_skills:
            cand.skills[s.skill_id] = s
        return cand

    def commit(self, proposal: Proposal) -> None:
        if proposal.op in (Operation.MERGE, Operation.DELETE):
            for sid in proposal.targets:
                self.remove(sid)
        for s in proposal.new_skills:
            if proposal.op == Operation.MERGE:
                s.meta.setdefault("merged_from", list(proposal.targets))
            self.put(s)

    # ------------------------------------------------------------------ retrieval
    def retrieve(self, query: str, k: int = 3) -> list[Skill]:
        index = self._index
        if index is None:
            with self._lock:
                if self._index is None:
                    self._index = _BM25(sorted(self.skills.values(), key=lambda s: s.skill_id))
                index = self._index
        return index.top(query, k)

    # ------------------------------------------------------------------ io
    def to_dict(self) -> dict:
        return {"skills": [s.to_dict() for s in self.skills.values()]}

    @staticmethod
    def from_dict(d: dict) -> "SkillLibrary":
        return SkillLibrary([Skill.from_dict(s) for s in d["skills"]])
