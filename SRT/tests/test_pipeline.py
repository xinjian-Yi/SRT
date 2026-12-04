"""End-to-end pipeline tests on synthetic data with the offline backend (no network)."""
import json

import pytest

from srt.agent.policy import parse_calls
from srt.benchmarks.lifelong import build_sqlite, db_state_hash
from srt.utils.safe_math import safe_eval


def test_parse_calls_multiline_and_nested():
    text = 'thinking\n{"tool": "sql", "args": {"query": "SELECT {x}"}}\nmore\n{\n "tool": "calc",\n "args": {}\n}'
    calls = parse_calls(text)
    assert [c["tool"] for c in calls] == ["sql", "calc"]


def test_safe_eval():
    assert safe_eval("2,602 + 1") == 2603
    assert safe_eval("sqrt(16) * 2") == 8
    with pytest.raises(Exception):
        safe_eval("__import__('os')")


def test_decode_lifelong_fields():
    from srt.benchmarks.lifelong import decode, row_set, rows_from_answer, script_of

    table = "{'name': 'emp', 'column_info_list': [{'name': 'id', 'type': 'INT'}, " \
            "{'name': 'name', 'type': 'TEXT'}], 'row_list': [[1, 'a'], [2, 'b']]}"
    assert decode(table)["name"] == "emp"
    assert decode('{"a": 1}') == {"a": 1}
    assert decode("plain") == "plain"
    assert script_of("{'command_name': 'bash', 'script': 'exit 0'}") == "exit 0"
    assert row_set([[1, "a"]]) == {(1.0, "a")}


def test_build_sqlite_from_table_info():
    table = {"name": "emp", "column_info_list": [{"name": "id", "type": "INT"}, {"name": "name", "type": "TEXT"}],
             "row_list": [[1, "a"], [2, "b"]]}
    con = build_sqlite(table)
    assert con.execute("SELECT count(*) FROM emp").fetchone()[0] == 2
    h = db_state_hash(con)
    con.execute("DELETE FROM emp WHERE id=1")
    assert db_state_hash(con) != h


def test_rows_from_answer():
    from srt.benchmarks.lifelong import rows_from_answer

    assert rows_from_answer("[(1, 'a'), (2, 'b')]") == {(1.0, "a"), (2.0, "b")}
    assert rows_from_answer("[[9, 'Ivy']]") == {(9.0, "ivy")}


def test_offline_cell(tmp_path, monkeypatch):
    """Runs a 6-round SealQA-like stream through vanilla and srt with the offline backend."""
    import pandas as pd

    from srt.runner import cell as cellmod

    data = tmp_path / "data"
    data.mkdir()
    rows = [{"question": f"question number {i} about topic {i % 3}", "answer": f"mock-answer-{i % 5}"}
            for i in range(60)]
    pd.DataFrame(rows).to_parquet(data / "seal-0.parquet")
    bench_cfg = {"name": "sealqa", "data_root": str(data), "subsets": ["seal-0"], "rounds": 6, "initial_skills": 4,
                 "split": {"old_frac": 0.5, "heldout_frac": 0.2, "new_frac": 0.3, "validation_frac": 0.0}}
    orig = cellmod.load_cfg

    def fake_load(benchmark, overrides=None):
        cfg, _, models = orig("sealqa", overrides)
        cfg["llm"]["cache_dir"] = str(tmp_path / "cache")
        cfg["runtime"]["workers"] = 2
        cfg["eval"]["every"] = 3
        cfg["srt"]["refresh_period"] = 3
        return cfg, dict(bench_cfg), models

    monkeypatch.setattr(cellmod, "load_cfg", fake_load)
    for arm in ("vanilla", "srt", "replay", "cpe03", "selfverify", "failure_set", "regen_matched"):
        s = cellmod.run_cell("sealqa", "skillrl", arm, 7, out_dir=tmp_path / "runs", backend="mock")
        assert {"a_ret", "a_adapt", "erosion", "cpi"} <= set(s), arm
    assert (tmp_path / "runs" / "sealqa__skillrl" / "srt" / "seed7" / "suites.json").exists()

    from srt.report import write_report
    text = write_report(tmp_path / "runs", "t")
    assert "srt" in text and "vanilla" in text
