"""Tool registry. A trajectory is always a list of ToolCall(tool, args, output), which is
what trace and negative predicates inspect."""
from __future__ import annotations

from typing import Callable

ToolFn = Callable[[dict], str]


class ToolRegistry:
    def __init__(self, tools: dict[str, ToolFn] | None = None, docs: dict[str, str] | None = None,
                 max_output: int = 4000):
        self.tools: dict[str, ToolFn] = dict(tools or {})
        self.docs: dict[str, str] = dict(docs or {})
        self.max_output = max_output

    def register(self, name: str, fn: ToolFn, doc: str = "") -> "ToolRegistry":
        self.tools[name] = fn
        self.docs[name] = doc
        return self

    def names(self) -> list[str]:
        """Model-visible tools. Names starting with `__` are internal hooks (state, close)."""
        return sorted(n for n in self.tools if not n.startswith("__"))

    def describe(self) -> str:
        names = self.names()
        if not names:
            return "(no tools)"
        return "\n".join(f"- {n}: {self.docs.get(n, '')}" for n in names)

    def internal(self, name: str) -> str:
        fn = self.tools.get(name)
        if fn is None:
            return ""
        try:
            return str(fn({}))
        except Exception as e:
            return f"ERROR: {type(e).__name__}: {e}"

    def call(self, name: str, args: dict) -> str:
        fn = None if name.startswith("__") else self.tools.get(name)
        if fn is None:
            return f"ERROR: unknown tool {name!r}. Available: {', '.join(self.names())}"
        if not isinstance(args, dict):
            args = {"input": args}
        try:
            out = str(fn(args))
        except Exception as e:  # tool failures are part of the trace
            out = f"ERROR: {type(e).__name__}: {e}"
        return out if len(out) <= self.max_output else out[: self.max_output] + "...[truncated]"

    def close(self) -> None:
        self.internal("__close__")
