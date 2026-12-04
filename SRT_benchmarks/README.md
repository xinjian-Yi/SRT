# Benchmark data setup

Download the benchmark files from their upstream sources and place them under this directory, alongside the implementation in `SRT/`. The default configs in [`SRT/configs/benchmarks`](../SRT/configs/benchmarks) refer to these paths.

| Benchmark | Upstream revision | Local layout |
| --- | --- | --- |
| Lifelong AgentBench | [Dataset](https://huggingface.co/datasets/csyq/LifelongAgentBench/tree/75054b60177d4dcddb93b984413ff799b0a1fdbc) | `LifelongAgentBench/{db_bench,knowledge_graph,os_interaction}/train-00000-of-00001.parquet` |
| SealQA | [Dataset](https://huggingface.co/datasets/vtllms/sealqa/tree/0e75db526ad93dd039714897b7631afc03510e30) | `SealQA/seal-0.parquet`, `SealQA/seal-hard.parquet`, `SealQA/longseal.parquet` |
| OfficeQA Pro | [Dataset](https://huggingface.co/datasets/databricks/officeqa/tree/763a8366abf2a3605c381d53586d844dc60fa756) | `OfficeQA_Pro/officeqa_pro.csv` and parsed Treasury Bulletin `.txt` files in `OfficeQA_Pro/treasury_bulletins_parsed/transformed/` |

From `SRT/`, run `python -m srt check --backend mock` to check data loading and splits without calling a model API.
