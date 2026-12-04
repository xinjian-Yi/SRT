"""Content-addressed, thread-safe disk cache.

Paired arms within one cell read the same proposal stream and model samples: every
cached LLM call is keyed by (namespace, payload), where the payload contains the seed,
so arms of the same seed replay identical samples and different seeds stay independent.
"""
from __future__ import annotations

import hashlib
import json
import os
import threading
import uuid
from pathlib import Path
from typing import Any


class DiskCache:
    def __init__(self, root: str | Path | None = None, enabled: bool = True):
        self.root = Path(root) if root else None
        self.enabled = enabled and self.root is not None
        self.hits = 0
        self.misses = 0
        self._lock = threading.Lock()

    @staticmethod
    def key(namespace: str, payload: Any) -> str:
        s = json.dumps([namespace, payload], sort_keys=True, default=str)
        return hashlib.sha256(s.encode()).hexdigest()[:32]

    def _path(self, namespace: str, k: str) -> Path:
        return self.root / namespace / k[:2] / f"{k}.json"

    def get(self, namespace: str, payload: Any) -> Any | None:
        if not self.enabled:
            return None
        p = self._path(namespace, self.key(namespace, payload))
        try:
            with open(p) as f:
                value = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            with self._lock:
                self.misses += 1
            return None
        with self._lock:
            self.hits += 1
        return value

    def put(self, namespace: str, payload: Any, value: Any) -> None:
        if not self.enabled:
            return
        p = self._path(namespace, self.key(namespace, payload))
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(f".{uuid.uuid4().hex[:8]}.tmp")
        with open(tmp, "w") as f:
            json.dump(value, f, ensure_ascii=False)
        os.replace(tmp, p)

    @property
    def hit_rate(self) -> float:
        total = self.hits + self.misses
        return self.hits / total if total else 0.0
