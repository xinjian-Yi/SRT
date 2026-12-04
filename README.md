<a href="https://xinjian-yi.github.io/SRT/#film">
  <picture>
    <source media="(max-width: 640px)" srcset="media/cover-narrow.png">
    <img src="media/cover.png" width="100%" alt="Self-Regression-Test: Persistent Behavioral Contracts for Skill-Evolving Agents. Watch the 75-second paper film.">
  </picture>
</a>

<p align="center">
  <a href="https://arxiv.org/abs/2611.36802"><b>Paper</b></a> &nbsp;·&nbsp;
  <a href="https://xinjian-yi.github.io/SRT/">Project page</a> &nbsp;·&nbsp;
  <a href="https://xinjian-yi.github.io/SRT/#film">Watch the film</a> &nbsp;·&nbsp;
  <a href="SRT/README.md">Code</a> &nbsp;·&nbsp;
  <a href="SRT_benchmarks/README.md">Benchmark data</a> &nbsp;·&nbsp;
  <a href="#citation">Cite</a>
</p>

**Self-Regression-Test (SRT)** gives each editable agent skill a regression suite built from its own successful and failed runs. The suite follows the skill across versions. Before accepting an edit, SRT replays cached inputs to check whether the new version preserves behaviors that earlier tasks relied on.

Xinjian Yi, Rui Qian<sup>*</sup>, Xutao Mao, Yingbo Zhou, Boxue Yang, Junming Liu, Jiulin Cai, Zhisheng Chen, Jingyu Sun, Yu Li, Yuhe Wu  
<sup>*</sup> Corresponding author

## One edit, three checks

A passage-ranking skill replaces BM25 with a cross-encoder. The right passage still ranks first, but the edit drops deduplication and the same passage appears twice. The table follows this edit through the paper’s worked example.

| Check | What the skill must preserve | Proposed edit | After repair |
| :--- | :--- | :---: | :---: |
| **Outcome** | The verified answer ranks first | Pass | Pass |
| **Trace** | Deduplication runs before ranking | Fail | Pass |
| **Negative** | No duplicate appears in the top three | Fail | Pass |

The proposer restores deduplication and keeps the new reranker. SRT replays the same cached tests and commits the repaired skill when all checks pass. An edit with too many critical failures, or one that exhausts its repair budget, leaves the earlier version in place. The policy weights stay fixed. [Explore the example](https://xinjian-yi.github.io/SRT/#method) · [Full method figure](media/figure-2.png)

The 75-second film follows the same example with Mandarin narration and English captions. [Download MP4](https://github.com/xinjian-Yi/SRT/raw/refs/heads/main/media/srt-film.mp4)

## Retention and adaptation

Across three benchmarks and four evolution operators, retained-task accuracy rises by **8.3–11.4 percentage points** and new-task accuracy falls by **0.8–1.5 points**, compared with the same operators without SRT. The panels below are from Figure 1. [All twelve comparisons in Table 1](https://arxiv.org/pdf/2611.36802#page=7)

<picture>
  <source media="(max-width: 640px)" srcset="media/results-narrow.png">
  <img src="media/results.png" width="100%" alt="Mean retained accuracy increases from 49.2% to 59.9% on Lifelong, 23.3% to 33.5% on SealQA and 55.4% to 63.9% on OfficeQA Pro. On Lifelong with SkillRL, final adaptation accuracy is 60.9% with SRT versus 62.4% for vanilla.">
</picture>

## Run the offline tests

Run these commands from the repository root with Python 3.10 or later.

```sh
cd SRT
python -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
python -m pytest -q
```

The tests use synthetic fixtures and run without API keys or benchmark downloads. For the paper experiments, see the [implementation guide](SRT/README.md) and [benchmark setup](SRT_benchmarks/README.md).

## Citation

```bibtex
@misc{yi2026srt,
  title         = {Self-Regression-Test: Persistent Behavioral Contracts for Skill-Evolving Agents},
  author        = {Yi, Xinjian and Qian, Rui and Mao, Xutao and Zhou, Yingbo and Yang, Boxue and Liu, Junming and Cai, Jiulin and Chen, Zhisheng and Sun, Jingyu and Li, Yu and Wu, Yuhe},
  year          = {2026},
  eprint        = {2611.36802},
  archivePrefix = {arXiv},
  primaryClass  = {cs.AI},
  url           = {https://arxiv.org/abs/2611.36802}
}
```
