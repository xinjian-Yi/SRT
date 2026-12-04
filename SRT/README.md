# SRT: Self-Regression-Test

SRT is an admission controller for evolving agent skill libraries. Every skill keeps a persistent,
versioned regression suite built from its own execution history. When an evolution operator
proposes a change, the candidate runs against the frozen suite. If everything passes, it is committed.
If too many critical tests fail, it is rejected. Otherwise it goes through a bounded repair loop
with typed feedback.

## Layout

```
SRT/
├── configs/
│   ├── default.yaml              hyperparameters, LLM settings, runtime
│   ├── models.json               model ids per role (LiteLLM strings)
│   └── benchmarks/               lifelong.yaml, sealqa.yaml, officeqa.yaml
├── srt/
│   ├── cli.py                    `python -m srt ...`
│   ├── experiments.py            experiment grid (cells × arms × seeds × sweeps)
│   ├── report.py                 summaries -> markdown / CSV tables
│   ├── core/                     Skill, Trajectory, Predicate, SkillLibrary (BM25 retrieval), buffers
│   ├── srt/                      synthesizer, executor, predicates, controller, suite store, maintenance
│   ├── operators/                EvoSkill, SkillRL, SkillOS, ALITA-G
│   ├── baselines/                vanilla, replay, CPE, SelfVerify-Once, failure-set, random control, regenerated
│   ├── agent/                    ReAct policy, tool registry
│   ├── benchmarks/               loaders, per-task tool environments, verifiers
│   ├── eval/                     metrics, coverage, bootstrap CIs, mutation audit, hidden-input study
│   ├── runner/                   evolution stream, cell assembly, audit / hidden studies
│   ├── llm/                      LiteLLM client (retry, cache, cost), 5-vote judge, offline backend
│   └── prompts/                  all prompt templates (.md)
├── scripts/                      smoke.sh, make_figures.py
└── tests/                        unit + offline end-to-end tests
```

## Install

```bash
cd SRT
python -m venv .venv && source .venv/bin/activate      # or a conda env, Python >= 3.10
pip install -e ".[dev]"
```

## Configure models

`configs/models.json` sets the model for each role, as LiteLLM model strings:

```json
{
  "policy":      "openai/gpt-5.1",
  "synthesizer": "anthropic/claude-opus-4-7",
  "proposer":    "openai/gpt-5.1",
  "judge_panel": ["openai/gpt-5.1", "openai/gpt-5.1",
                  "anthropic/claude-opus-4-7", "anthropic/claude-opus-4-7",
                  "together_ai/meta-llama/Meta-Llama-3.1-405B-Instruct-Turbo"]
}
```

Export the matching keys, e.g. `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `TOGETHERAI_API_KEY`.
A self-hosted OpenAI-compatible server (vLLM, SGLang) works with `"policy": "openai/<name>"` plus
`OPENAI_API_BASE=http://host:port/v1`. If a provider rejects `response_format`, set
`llm.json_mode: false`.

The `backbone` experiment needs a `"backbone_grid": [...]` list in the same file.

## Check the setup

```bash
python -m srt check                  # dependencies, data loading, splits, tools, API keys
python -m srt check --backend mock   # same, without requiring keys
python scripts/inspect_data.py       # every column and the decoded shape of the JSON columns
```

`inspect_data.py` prints, per benchmark, the row count, the columns, and for each JSON-like
column its structure with a short sample. Use it before running to confirm gold answers and
table definitions are non-empty.

`check` prints, for each benchmark, the task count, the split sizes, a sample task, and the tools.

## Run

```bash
bash scripts/smoke.sh mock                 # 20-round vanilla vs. srt, offline backend, no keys
bash scripts/smoke.sh                      # same with the configured models

python -m srt cell --benchmark lifelong --operator skillrl --arm srt --seed 7
python -m srt run  --exp main --workers 4  # 3 benchmarks × 4 operators × {vanilla, srt} × 3 seeds
python -m srt run  --exp ablation --dry-run
python -m srt audit  --benchmark lifelong --seed 42
python -m srt hidden --benchmark lifelong --seed 42
python -m srt tables --exp main
python scripts/make_figures.py runs/main
```

Common flags: `--backend {litellm,mock}`, `--out runs`, `--set key=value` (repeatable), `--force`
(rerun finished cells), `--rounds N`.

### Experiments (`srt/experiments.py`)

| `--exp` | cells | arms |
|---|---|---|
| `smoke` | lifelong × skillrl, 20 rounds | vanilla, srt |
| `main` | 3 benchmarks × 4 operators | vanilla, srt |
| `cpe` | lifelong × skillrl | vanilla, replay, cpe03, cpe07, srt |
| `attribution` | 6 cells, 5 seeds, 300 rounds | vanilla, replay, selfverify, failure_set, srt |
| `persistence` | lifelong × skillrl, 5 seeds | regenerated (budget-matched / uncapped, ± repair), srt ± repair |
| `persistence_cells` | 6 cells | regen_matched vs. srt |
| `repair_tests` | lifelong × skillrl | frozen vs. regenerated tests during repair |
| `ablation` | lifelong × skillrl | srt, no_negative, no_repair, exact_match, no_paraphrase, no_severity |
| `refresh` | lifelong × skillrl | fixed, append_only, periodic10, periodic50, every_update, carry_critical |
| `suite_size` / `beta` / `repair_budget` / `refresh_period` | lifelong × skillrl | sweeps over L / β / K / T |
| `buffer_size` / `buffer_policy` | lifelong × skillrl | 8–128 / fifo, reservoir, stratified, kcenter |
| `lambda` | lifelong × skillrl | CPI over λ ∈ {0.25, 0.5, 1, 2, 4} |
| `backbone` | lifelong × skillrl | policy × synthesizer grid from `backbone_grid` |

Arms: `vanilla`, `replay`, `cpe03`, `cpe07`, `selfverify`, `failure_set`, `random_control`, `srt`,
`srt_*` (ablations and maintenance variants), `regen_*` (regenerated tests). The full list is in
`srt/runner/cell.py`.

## Configuration (`configs/default.yaml`)

| key | default | meaning |
|---|---|---|
| `srt.suite_size` | 8 | tests per skill (L) |
| `srt.beta` | 0.5 | immediate reject when critical failures / L > β |
| `srt.repair_budget` | 3 | repair attempts (K) |
| `srt.refresh_period` | 50 | rounds between suite refreshes (T) |
| `srt.maintenance` | periodic | fixed / append_only / periodic / every_update |
| `srt.repair_feedback` | full | full / predicate_only (expected answers withheld) |
| `srt.repair_tests` | frozen | frozen / regen_history / regen_candidate |
| `srt.predicate_retirement` | true | retire outcome predicates contradicted by the gold label |
| `srt.judge_votes` | 5 | votes for semantic outcome checks |
| `buffer.size`, `buffer.policy` | 64, reservoir | per-skill trajectory buffer |
| `retrieval.top_k` | 3 | skills retrieved per task |
| `policy.max_turns` | 6 | tool-use turns per episode |
| `eval.every` | 50 | held-out evaluation period |
| `eval.heldout_size`, `eval.adapt_size` | null | cap evaluation sets to save cost |
| `runtime.workers` | 8 | concurrent episodes per cell |
| `llm.cache` | true | response cache in `runs/llm_cache` |

Benchmark files set `rounds`, `initial_skills`, split sizes (fractions or absolute counts),
`os.backend` (`docker` or `local`) for Lifelong `os_interaction`, and `verify.numeric_rtol` for
OfficeQA Pro.

## Benchmarks

| benchmark | data | tools | verifier |
|---|---|---|---|
| Lifelong AgentBench | `db_bench` (instruction, `table_info`{name, column_info_list, row_list}, `answer_info`{direct, md5, sql}), `knowledge_graph` (question, entity_dict, answer_list), `os_interaction` (instruction, `initialization_command_item`, `evaluation_info`{evaluation_command_item, ground_truth_command_item}) | `sql` (in-memory SQLite built from `table_info`), `shell` (Docker container or temp dir, initialised with `initialization_command_item.script`), `kg_query` (pluggable) | query rows vs. `answer_info.direct`; final DB state vs. state of `answer_info.sql`; exit status of `evaluation_command_item.script`; answer-set equality |
| SealQA | `seal-0`, `seal-hard`, `longseal` (question, answer, question_types, search_results, ...) | `read_documents` over `search_results`, `search` (pluggable), `calculator` | normalized exact match |
| OfficeQA Pro | `officeqa_pro.csv` (uid, question, answer, source_files, difficulty) + parsed Treasury Bulletins | `list_bulletins`, `search_bulletin`, `read_bulletin`, `calculator` | numeric tolerance, then 5-vote judge |

Plug-in points:

```python
from srt.benchmarks import Lifelong, SealQA
Lifelong.external_verifier = my_verifier        # (task, trajectory) -> reward in [0, 1]
Lifelong.kg_backend = my_kg_query               # str -> str
SealQA.search_fn = my_search                    # str -> str
```

## Outputs

Each cell writes to `runs/<exp>/<benchmark>__<operator>/<arm>/seed<seed>/`:

| file | content |
|---|---|
| `summary.json` | A_ret, A_adapt, erosion, CPI (all λ), decision shares, coverage, per-stage tokens and latency |
| `evals.jsonl` | held-out accuracy, erosion and coverage every `eval.every` rounds, with per-task rewards |
| `rounds.jsonl` | per-round task, reward, proposal, decision, library size, refresh stats |
| `decisions.jsonl` | every admission decision with attempts, number of tests and retired predicates |
| `suites.json` | final suite store, including lineage, statuses, and the replayable decision log |
| `library.json` | final skill library |

`python -m srt tables` writes `report.md` and `tables/*.csv` per experiment: results (mean ± std
over seeds), paired CPI difference vs. vanilla with a bootstrap 95% CI, decision decomposition, cost
and overhead, and CPI across λ. The round-0 library and buffers are cached per (benchmark, seed) in
`runs/<exp>/_round0/` and shared by every arm and operator. Finished cells are skipped on rerun.

## Tests

```bash
pytest -q
```

The tests cover predicate semantics, buffers, every branch of the admission loop (commit, repair,
reject, exhausted, merge/delete contracts, retirement, predicate-only feedback), maintenance
(schedules, gate, conflicts, append-only), tool parsing, SQLite environments, and an offline
end-to-end run of seven arms plus report generation.
