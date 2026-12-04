<h1 align="center"><a href="https://xinjian-yi.github.io/SRT/" title="SRT project page"><img src="media/srt-mark.png" height="34" alt="SRT project page"></a> Self-Regression-Test: Persistent Behavioral Contracts for Skill-Evolving Agents</h1>

<p align="center">
  <a href="https://github.com/xinjian-Yi">Xinjian Yi</a><sup>1</sup>, <a href="mailto:qiianruii@gmail.com">Rui Qian</a><sup>2,*</sup>, <a href="https://arxiv.org/search/cs?searchtype=author&amp;query=Mao,+X">Xutao Mao</a><sup>3</sup>, <a href="https://arxiv.org/search/cs?searchtype=author&amp;query=Zhou,+Y">Yingbo Zhou</a><sup>2</sup>, <a href="https://arxiv.org/search/cs?searchtype=author&amp;query=Yang,+B">Boxue Yang</a><sup>4</sup>, <a href="https://arxiv.org/search/cs?searchtype=author&amp;query=Liu,+J">Junming Liu</a><sup>5</sup>,<br>
  <a href="https://arxiv.org/search/cs?searchtype=author&amp;query=Cai,+J">Jiulin Cai</a><sup>6</sup>, <a href="https://arxiv.org/search/cs?searchtype=author&amp;query=Chen,+Z">Zhisheng Chen</a><sup>7</sup>, <a href="https://arxiv.org/search/cs?searchtype=author&amp;query=Sun,+J">Jingyu Sun</a><sup>8</sup>, <a href="https://arxiv.org/search/cs?searchtype=author&amp;query=Li,+Y">Yu Li</a><sup>1</sup>, <a href="https://arxiv.org/search/cs?searchtype=author&amp;query=Wu,+Y">Yuhe Wu</a><sup>9</sup>
</p>

<p align="center">
  <sup>1</sup> <abbr title="Southeast University">SEU</abbr> &nbsp; <sup>2</sup> <abbr title="Fudan University">FDU</abbr> &nbsp; <sup>3</sup> <abbr title="City University of Hong Kong">CityUHK</abbr> &nbsp; <sup>4</sup> <abbr title="Shanghai Jiao Tong University">SJTU</abbr> &nbsp; <sup>5</sup> <abbr title="Tongji University">Tongji</abbr> &nbsp; <sup>6</sup> <abbr title="University of Science and Technology of China">USTC</abbr> &nbsp; <sup>7</sup> <abbr title="University of the Chinese Academy of Sciences">UCAS</abbr> &nbsp; <sup>8</sup> <abbr title="University of Manchester">UoM</abbr> &nbsp; <sup>9</sup> <abbr title="The Hong Kong University of Science and Technology (Guangzhou)">HKUST(GZ)</abbr><br><sup>*</sup> Corresponding author
</p>

<p align="center">
  <a href="https://arxiv.org/abs/2611.36802"><img src="media/link-arxiv.png" height="35" alt="arXiv"></a> &nbsp; <a href="SRT/README.md"><img src="media/link-github.png" height="35" alt="GitHub implementation"></a> &nbsp; <a href="https://xinjian-yi.github.io/SRT/#interactive"><img src="media/link-demo.png" height="35" alt="Interactive demo"></a>
</p>

<p align="center">
  <a href="https://xinjian-yi.github.io/SRT/#film"><img src="media/film-poster.jpg" width="100%" alt="Play the 75-second paper film, narrated in Mandarin with English captions."></a>
</p>

<p align="center">
  <a href="https://xinjian-yi.github.io/SRT/#film"><b>Watch the 75-second film</b></a> &nbsp; · &nbsp; <a href="https://xinjian-yi.github.io/SRT/">Project page</a>
</p>


Each editable agent skill carries a versioned suite of regression tests built from its past successes and failures. SRT replays cached inputs before admitting an update. An unchanged top answer can pass an outcome test while a missing tool call fails a trace test.

Across three benchmarks and four evolution operators, SRT improves retained-task accuracy by **8.3–11.4 percentage points**, with a **0.8–1.5-point** decrease in new-task accuracy against the unwrapped operators.

<details>
<summary>Evaluation details</summary>

| Benchmark | Vanilla retention | With SRT |
| --- | ---: | ---: |
| Lifelong AgentBench | 49.2% | 59.9% |
| SealQA | 23.3% | 33.5% |
| OfficeQA Pro | 55.4% | 63.9% |

Figure 1 reports means over four operators. [Explore all twelve settings](https://xinjian-yi.github.io/SRT/#interactive) · [Table 1 in the paper](https://arxiv.org/pdf/2611.36802#page=7)

</details>

<h2 align="center">Overview</h2>

<p align="center">
  <a href="https://xinjian-yi.github.io/SRT/media/figure-2.png"><img src="media/figure-2.png" alt="Figure 2. Contract synthesis, persistent tests, the admission loop and a worked reranking example." width="100%"></a>
</p>

The synthesizer turns past runs into outcome, trace and negative checks. The executor runs each candidate against the frozen suite. The controller commits an all-pass edit, rejects a severe regression, or requests a repair and replays the same tests.

<p align="center">
  <a href="https://xinjian-yi.github.io/SRT/#walkthrough">Follow one reranker update through repair</a>
</p>


<h2 align="center">Comparison to vanilla evolution</h2>

<p align="center">
  <strong>Lifelong AgentBench</strong>
</p>

<p align="center">
  <a href="https://xinjian-yi.github.io/SRT/#results"><img src="media/comparisons/lifelong-vanilla.png" width="45%" alt="Vanilla: Lifelong AgentBench retained accuracy by operator"></a> <a href="https://xinjian-yi.github.io/SRT/#results"><img src="media/comparisons/lifelong-srt.png" width="45%" alt="With SRT: Lifelong AgentBench retained accuracy by operator"></a><br>Vanilla operator &nbsp; | &nbsp; With SRT
</p>

<p align="center">
  <strong>SealQA</strong>
</p>

<p align="center">
  <a href="https://xinjian-yi.github.io/SRT/#results"><img src="media/comparisons/sealqa-vanilla.png" width="45%" alt="Vanilla: SealQA retained accuracy by operator"></a> <a href="https://xinjian-yi.github.io/SRT/#results"><img src="media/comparisons/sealqa-srt.png" width="45%" alt="With SRT: SealQA retained accuracy by operator"></a><br>Vanilla operator &nbsp; | &nbsp; With SRT
</p>

<p align="center">
  <strong>OfficeQA Pro</strong>
</p>

<p align="center">
  <a href="https://xinjian-yi.github.io/SRT/#results"><img src="media/comparisons/officeqa-vanilla.png" width="45%" alt="Vanilla: OfficeQA Pro retained accuracy by operator"></a> <a href="https://xinjian-yi.github.io/SRT/#results"><img src="media/comparisons/officeqa-srt.png" width="45%" alt="With SRT: OfficeQA Pro retained accuracy by operator"></a><br>Vanilla operator &nbsp; | &nbsp; With SRT
</p>


<h2 align="center">Comparison to other safeguards</h2>

<p align="center">
  <a href="https://xinjian-yi.github.io/SRT/#baselines"><img src="media/comparisons/figure-3.png" width="62%" alt="Figure 3. Erosion and adaptation on Lifelong AgentBench with SkillRL, compared with Vanilla, Replay and two CPE settings."></a>
</p>

<p align="center">
  <a href="https://xinjian-yi.github.io/SRT/#interactive">Explore all twelve benchmark–operator settings</a>
</p>


<details>
<summary>Run the offline tests</summary>

Run these commands from the repository root with Python 3.10 or later.

```sh
cd SRT
python -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
python -m pytest -q
```

The tests use synthetic fixtures and run without API keys or benchmark downloads. For the paper experiments, see the [implementation guide](SRT/README.md) and [benchmark setup](SRT_benchmarks/README.md).

</details>

<a id="citation"></a>

## BibTeX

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
