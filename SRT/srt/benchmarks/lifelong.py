"""Lifelong AgentBench: db_bench / knowledge_graph / os_interaction; program verifiers.

Columns
  db_bench         sample_index, instruction, table_info, answer_info, skill_list
  knowledge_graph  sample_index, question, qid, source, entity_dict, s_expression, action_list,
                   answer_list, skill_list
  os_interaction   sample_index, instruction, initialization_command_item, evaluation_info,
                   skill_list, raw_entry_hash

The JSON-ish columns are stored as Python repr strings (single quotes), so `literal_eval`
is tried before `json.loads`.

  table_info                 {'name': str, 'column_info_list': [{'name','type'}], 'row_list': [[...]]}
  answer_info                {'direct': rows | None, 'md5': str | None, 'sql': str}
  initialization_command_item{'command_name': 'bash', 'script': str}
  evaluation_info            {'evaluation_command_item': {'command_name','script'},
                              'ground_truth_command_item': {'command_name','script'}}

Environments (fresh per episode)
  db_bench        in-memory SQLite built from `table_info`; `sql(query)` tool.
  os_interaction  `shell(cmd)` in a throwaway Docker container (or a temp dir with
                  `os.backend: local`), initialised with `initialization_command_item`.
  knowledge_graph answer-set match; `kg_query` is served by `Lifelong.kg_backend` if set.

Verification
  db_bench        query tasks compare the returned rows with `answer_info.direct`; mutation
                  tasks compare the final database state with the state produced by running
                  `answer_info.sql` on a fresh copy of the table.
  os_interaction  exit status of `evaluation_info.evaluation_command_item.script`.
  knowledge_graph answer-set equality against `answer_list`.

`Lifelong.external_verifier` replaces all of the above.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import shutil
import sqlite3
import subprocess
import tempfile
from typing import Any, Callable

from ..agent.tools import ToolRegistry
from ..core.types import Task, Trajectory
from ..llm.judge import normalize_answer
from ..utils.safe_math import calculator_tool
from .base import Benchmark
from .columns import as_text, decode, plain

log = logging.getLogger(__name__)

_SELECT = re.compile(r"^\s*(select|with)\b", re.I)
_BLOCK = re.compile(r"\b(rm\s+-rf\s+/(?!tmp)|mkfs|shutdown|reboot|sudo|dd\s+if=|:\(\)\s*\{)")


# ---------------------------------------------------------------------- decoding
def script_of(v: Any) -> str | None:
    """`{'command_name': 'bash', 'script': ...}` -> the script text."""
    v = decode(v)
    if isinstance(v, dict):
        s = v.get("script") or v.get("cmd") or v.get("command")
        return script_of(s) if s is not None else None
    if isinstance(v, list):
        parts = [p for p in (script_of(x) for x in v) if p]
        return "\n".join(parts) or None
    if isinstance(v, str) and v.strip():
        return v
    return None


# ---------------------------------------------------------------------- rows
def _cell(v: Any) -> Any:
    if isinstance(v, (int, float)):
        return v
    s = str(v).strip().strip("'\"")
    try:
        return float(s.replace(",", "")) if re.fullmatch(r"-?\d[\d,]*\.?\d*", s) else s.lower()
    except ValueError:
        return s.lower()


def row_set(rows: Any) -> set[tuple]:
    rows = decode(rows)
    if rows is None:
        return set()
    if isinstance(rows, (list, tuple)):
        out = {tuple(_cell(c) for c in r) for r in rows if isinstance(r, (list, tuple))}
        if out:
            return out
        return {(normalize_answer(r),) for r in rows}
    return {(normalize_answer(rows),)}


def answer_set(x: Any) -> set[Any]:
    """answer_list values (lists, or scalars) -> comparable set."""
    x = decode(x)
    if x is None:
        return set()
    if isinstance(x, (list, tuple, set)):
        out = set()
        for v in x:
            if isinstance(v, (list, tuple)):
                out.add(tuple(normalize_answer(c) for c in v))
            else:
                out.add(normalize_answer(v))
        return out
    return {normalize_answer(x)}


def rows_from_answer(text: str) -> set[tuple]:
    """Parse a result table written as `[[1, 'a'], [2, 'b']]`, `[(1, 'a'), (2, 'b')]`,
    or one comma-separated row per line."""
    s = str(text).strip()
    parsed = decode(s)
    if isinstance(parsed, list):
        return row_set(parsed)
    body = s.strip("[]")
    if "), (" in body:
        parts = re.findall(r"\(([^()]*)\)", body)
        return {tuple(_cell(c) for c in p.split(",")) for p in parts}
    return {tuple(_cell(c) for c in line.split(",")) for line in body.splitlines() if line.strip()}


# ---------------------------------------------------------------------- sqlite
def build_sqlite(table: Any) -> sqlite3.Connection:
    """Create an in-memory DB from a `table_info` value (or a SQL script)."""
    con = sqlite3.connect(":memory:", check_same_thread=False)
    table = decode(table)
    if table is None:
        return con
    if isinstance(table, str):
        con.executescript(table)
        return con
    for t in (table if isinstance(table, list) else [table]):
        if not isinstance(t, dict):
            continue
        name = str(t.get("name") or t.get("table_name") or "t").strip('"')
        cols = t.get("column_info_list") or t.get("columns") or []
        cols = [c.get("name") if isinstance(c, dict) else c for c in cols]
        rows = t.get("row_list") or t.get("rows") or []
        if not cols:
            continue
        quoted = ", ".join('"' + str(c).replace('"', '""') + '"' for c in cols)
        con.execute(f'CREATE TABLE "{name}" ({quoted})')
        ph = ", ".join("?" * len(cols))
        for r in rows:
            vals = [r.get(c) for c in cols] if isinstance(r, dict) else list(r)
            con.execute(f'INSERT INTO "{name}" VALUES ({ph})',
                        [as_text(v) if isinstance(v, (dict, list)) else v for v in vals[:len(cols)]])
    con.commit()
    return con


def db_state_hash(con: sqlite3.Connection) -> str:
    h = hashlib.sha256()
    names = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
    for n in names:
        h.update(n.encode())
        for row in sorted(repr(r) for r in con.execute(f'SELECT * FROM "{n}"')):
            h.update(row.encode())
    return h.hexdigest()[:16]


class Lifelong(Benchmark):
    name = "lifelong"
    verifier_kind = "program"
    external_verifier: Callable[[Task, Trajectory], float] | None = None
    kg_backend: Callable[[str], str] | None = None

    SUBSETS = ("db_bench", "knowledge_graph", "os_interaction")

    # ------------------------------------------------------------------ load
    def load(self) -> list[Task]:
        import pandas as pd

        tasks: list[Task] = []
        for sub in self.cfg.get("subsets", list(self.SUBSETS)):
            path = self.root / sub / "train-00000-of-00001.parquet"
            if not path.exists():
                raise FileNotFoundError(f"[lifelong] missing {path}")
            df = pd.read_parquet(path)
            for row in df.to_dict("records"):
                row = {k: plain(v) for k, v in row.items()}
                tid = f"{sub}-{int(row['sample_index']):04d}"
                if sub == "db_bench":
                    tasks.append(self._db_task(row, tid))
                elif sub == "knowledge_graph":
                    tasks.append(self._kg_task(row, tid))
                else:
                    tasks.append(self._os_task(row, tid))
            log.info("[lifelong] %s: %d tasks", sub, len(df))
        return tasks

    def _cluster(self, sub: str, row: dict) -> str:
        skills = decode(row.get("skill_list")) or []
        skills = skills if isinstance(skills, list) else [skills]
        return f"{sub}/{','.join(sorted(map(str, skills))[:2]) or 'all'}"

    def _db_task(self, row: dict, tid: str) -> Task:
        info = decode(row.get("answer_info")) or {}
        if not isinstance(info, dict):
            info = {}
        return Task(task_id=tid, benchmark=self.name, category="db_bench",
                    prompt=as_text(row["instruction"]).strip(),
                    gold=info.get("direct"),
                    meta={"table": row.get("table_info"), "sql": info.get("sql"),
                          "md5": info.get("md5"), "cluster": self._cluster("db_bench", row)})

    def _kg_task(self, row: dict, tid: str) -> Task:
        return Task(task_id=tid, benchmark=self.name, category="knowledge_graph",
                    prompt=as_text(row["question"]).strip(),
                    gold=decode(row.get("answer_list")),
                    meta={"entity_dict": decode(row.get("entity_dict")), "qid": row.get("qid"),
                          "source": row.get("source"), "s_expression": row.get("s_expression"),
                          "cluster": self._cluster("knowledge_graph", row)})

    def _os_task(self, row: dict, tid: str) -> Task:
        ev = decode(row.get("evaluation_info")) or {}
        check = script_of((ev or {}).get("evaluation_command_item")) if isinstance(ev, dict) else None
        return Task(task_id=tid, benchmark=self.name, category="os_interaction",
                    prompt=as_text(row["instruction"]).strip(), gold=None,
                    meta={"init": script_of(row.get("initialization_command_item")), "check": check,
                          "reference": script_of((ev or {}).get("ground_truth_command_item"))
                          if isinstance(ev, dict) else None,
                          "cluster": self._cluster("os_interaction", row)})

    # ------------------------------------------------------------------ tools
    def tools_for(self, task: Task) -> ToolRegistry:
        reg = ToolRegistry().register("calculator", calculator_tool, "calculator(expr): arithmetic")
        if task.category == "db_bench":
            return self._db_tools(task, reg)
        if task.category == "os_interaction":
            return self._os_tools(task, reg)
        kg = type(self).kg_backend
        if kg is not None:
            reg.register("kg_query", lambda a: kg(str(a.get("query", ""))),
                         "kg_query(query): query the knowledge graph")
        return reg

    def _db_tools(self, task: Task, reg: ToolRegistry) -> ToolRegistry:
        con = build_sqlite(task.meta.get("table"))

        def sql(a: dict) -> str:
            q = str(a.get("query", a.get("sql", "")))
            try:
                cur = con.execute(q)
                rows = cur.fetchall()
                con.commit()
                return json.dumps(rows[:50], default=str) + (f" ...({len(rows)} rows)" if len(rows) > 50 else "")
            except sqlite3.Error as e:
                return f"ERROR: {e}"

        reg.register("sql", sql, "sql(query): run one SQL statement on the task database")
        reg.register("__state__", lambda a: db_state_hash(con), "")
        reg.register("__close__", lambda a: con.close(), "")
        return reg

    def _os_tools(self, task: Task, reg: ToolRegistry) -> ToolRegistry:
        ocfg = self.cfg.get("os", {}) or {}
        backend = ocfg.get("backend", "docker")
        if backend == "docker" and shutil.which("docker") is None:
            log.warning("[lifelong] docker not found; os_interaction uses a local temp dir")
            backend = "local"
        sandbox = DockerShell(ocfg.get("docker_image", "ubuntu:22.04")) if backend == "docker" else LocalShell()
        if task.meta.get("init"):
            sandbox.run(task.meta["init"], timeout=60)
        reg.register("shell", lambda a: sandbox.run(str(a.get("cmd", a.get("command", "")))),
                     "shell(cmd): run a bash command in the task machine")
        reg.register("__state__", lambda a: f"exit={sandbox.exit_code(task.meta['check'], 30)}"
                     if task.meta.get("check") else "", "")
        reg.register("__close__", lambda a: sandbox.close(), "")
        return reg

    # ------------------------------------------------------------------ verifier
    def verify(self, task: Task, traj: Trajectory) -> float:
        if type(self).external_verifier is not None:
            return float(type(self).external_verifier(task, traj))
        if task.category == "db_bench":
            return self._verify_db(task, traj)
        if task.category == "knowledge_graph":
            return self._verify_kg(task, traj)
        return self._verify_os(task, traj)

    def _verify_kg(self, task: Task, traj: Trajectory) -> float:
        gold = answer_set(task.gold)
        if not gold:
            return 0.0
        ans = normalize_answer(traj.final_answer)
        pieces = answer_set([p for p in re.split(r"\s*[;,|\n]\s*", traj.final_answer) if p.strip()])
        if pieces == gold:
            return 1.0
        return float(all(str(g) in ans for g in gold))

    def _verify_db(self, task: Task, traj: Trajectory) -> float:
        ref_sql = task.meta.get("sql")
        if ref_sql and not _SELECT.match(str(ref_sql)) and traj.env_state:
            ref = build_sqlite(task.meta.get("table"))
            try:
                ref.executescript(as_text(ref_sql))
                return float(db_state_hash(ref) == traj.env_state)
            except sqlite3.Error as e:
                log.debug("reference SQL failed on %s: %s", task.task_id, e)
            finally:
                ref.close()
        direct = task.gold
        if direct is None:
            return 0.0
        want = row_set(direct)
        got = rows_from_answer(traj.final_answer)
        if got:
            return float(want == got)
        return float(normalize_answer(as_text(direct)) in normalize_answer(traj.final_answer))

    def _verify_os(self, task: Task, traj: Trajectory) -> float:
        if traj.env_state.startswith("exit="):
            return float(traj.env_state == "exit=0")
        return 0.0


# ---------------------------------------------------------------------- shells
class LocalShell:
    def __init__(self):
        self.dir = tempfile.mkdtemp(prefix="srt_os_")

    def run(self, cmd: str, timeout: int = 20) -> str:
        if not cmd.strip():
            return ""
        if _BLOCK.search(cmd):
            return "ERROR: command refused by sandbox policy"
        try:
            p = self._exec(cmd, timeout)
            return (p.stdout + p.stderr).strip()
        except subprocess.TimeoutExpired:
            return "ERROR: timeout"

    def _exec(self, cmd: str, timeout: int):
        return subprocess.run(["bash", "-c", cmd], cwd=self.dir, capture_output=True, text=True,
                              timeout=timeout, env={"HOME": self.dir, "PATH": "/usr/bin:/bin:/usr/local/bin"})

    def exit_code(self, cmd: str, timeout: int = 30) -> int:
        if _BLOCK.search(cmd):
            return 126
        try:
            return self._exec(cmd, timeout).returncode
        except subprocess.TimeoutExpired:
            return 124

    def close(self) -> None:
        shutil.rmtree(self.dir, ignore_errors=True)


class DockerShell:
    def __init__(self, image: str):
        r = subprocess.run(["docker", "run", "-d", "--rm", "--network", "none", "--memory", "2g",
                            image, "sleep", "3600"], capture_output=True, text=True, timeout=180)
        if r.returncode != 0:
            raise RuntimeError(f"docker run failed: {r.stderr.strip()}")
        self.cid = r.stdout.strip()

    def run(self, cmd: str, timeout: int = 20) -> str:
        if not cmd.strip():
            return ""
        try:
            p = self._exec(cmd, timeout)
            return (p.stdout + p.stderr).strip()
        except subprocess.TimeoutExpired:
            return "ERROR: timeout"

    def _exec(self, cmd: str, timeout: int):
        return subprocess.run(["docker", "exec", self.cid, "bash", "-c", cmd],
                              capture_output=True, text=True, timeout=timeout)

    def exit_code(self, cmd: str, timeout: int = 30) -> int:
        try:
            return self._exec(cmd, timeout).returncode
        except subprocess.TimeoutExpired:
            return 124

    def close(self) -> None:
        subprocess.run(["docker", "rm", "-f", self.cid], capture_output=True, timeout=60)
