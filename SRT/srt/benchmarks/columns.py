"""Small helpers for turning parquet / csv values into plain Python."""
from __future__ import annotations

import ast
import json
from typing import Any


def plain(x: Any) -> Any:
    """numpy / pyarrow values -> plain Python."""
    if hasattr(x, "tolist"):
        x = x.tolist()
    if isinstance(x, dict):
        return {k: plain(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [plain(v) for v in x]
    return x


def as_text(x: Any) -> str:
    if x is None:
        return ""
    if isinstance(x, (dict, list)):
        return json.dumps(x, ensure_ascii=False, default=str)
    return str(x)


def decode(x: Any) -> Any:
    """Decode a column stored as a Python repr (single quotes) or as JSON; other values pass through."""
    if not isinstance(x, str):
        return x
    s = x.strip()
    if s[:1] not in "{[":
        return x
    for parse in (ast.literal_eval, json.loads):
        try:
            return parse(s)
        except (ValueError, SyntaxError, json.JSONDecodeError):
            continue
    return x
