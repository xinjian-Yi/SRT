"""Print the schema of the benchmark files and the shape of the JSON columns.

    python scripts/inspect_data.py              # all benchmarks
    python scripts/inspect_data.py lifelong     # one benchmark

For every column of the first row it prints the type and, for JSON string columns, the
decoded keys (or element keys for JSON lists). Read-only.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def shape(v, depth: int = 0, max_depth: int = 3) -> str:
    """Short structural description of a decoded JSON value."""
    if depth >= max_depth:
        return type(v).__name__
    if isinstance(v, dict):
        inner = ", ".join(f"{k}: {shape(x, depth + 1, max_depth)}" for k, x in list(v.items())[:12])
        return "{" + inner + ("}" if len(v) <= 12 else ", ...}")
    if isinstance(v, list):
        head = shape(v[0], depth + 1, max_depth) if v else ""
        return f"[{len(v)}x {head}]"
    return type(v).__name__


def decode(v):
    if isinstance(v, str) and v.strip()[:1] in "{[\"":
        try:
            return json.loads(v)
        except json.JSONDecodeError:
            return v
    return v


def show(table: str, row: dict, n: int = 400) -> None:
    print(f"\n=== {table}")
    for k, v in row.items():
        d = decode(v)
        if isinstance(d, (dict, list)):
            print(f"  {k}: {shape(d)}")
            print(f"      {json.dumps(d, ensure_ascii=False, default=str)[:n]}")
        else:
            print(f"  {k}: {type(d).__name__} = {str(d)[:n]!r}")


def parquet(path: Path, n_rows: int = 2) -> None:
    import pandas as pd

    df = pd.read_parquet(path)
    print(f"\n## {path.relative_to(ROOT.parent)}  rows={len(df)}  columns={list(df.columns)}")
    for row in df.head(n_rows).to_dict("records"):
        show(path.stem, row)


def spreadsheets(path: Path) -> None:
    import pandas as pd

    df = pd.read_csv(path)
    print(f"\n## {path.relative_to(ROOT.parent)}  rows={len(df)}  columns={list(df.columns)}")
    show(path.name, df.iloc[0].to_dict())


BENCH = Path(__file__).resolve().parents[2] / "SRT_benchmarks"


def main(which: str | None = None) -> None:
    try:
        import pandas  # noqa: F401
    except ImportError:
        sys.exit("pandas is not installed for this interpreter; run `pip install pandas pyarrow`")

    if which in (None, "lifelong"):
        for sub in ("db_bench", "knowledge_graph", "os_interaction"):
            parquet(BENCH / "LifelongAgentBench" / sub / "train-00000-of-00001.parquet")
    if which in (None, "sealqa"):
        for f in ("seal-0", "seal-hard", "longseal"):
            parquet(BENCH / "SealQA" / f"{f}.parquet")
    if which in (None, "officeqa"):
        spreadsheets(BENCH / "OfficeQA_Pro" / "officeqa_pro.csv")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
