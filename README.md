<h1 align="center"><a href="https://xinjian-yi.github.io/SRT/" title="SRT project page"><img src="media/srt-mark.png" height="34" alt="SRT project page"></a> Self-Regression-Test: Persistent Behavioral Contracts for Skill-Evolving Agents</h1>

<p align="center">
  <a href="https://github.com/xinjian-Yi">Xinjian Yi</a><sup>1</sup>, <a href="mailto:qiianruii@gmail.com">Rui Qian</a><sup>2,*</sup>, <a href="https://arxiv.org/search/cs?searchtype=author&amp;query=Mao,+X">Xutao Mao</a><sup>3</sup>, <a href="https://arxiv.org/search/cs?searchtype=author&amp;query=Zhou,+Y">Yingbo Zhou</a><sup>2</sup>, <a href="https://arxiv.org/search/cs?searchtype=author&amp;query=Yang,+B">Boxue Yang</a><sup>4</sup>, <a href="https://arxiv.org/search/cs?searchtype=author&amp;query=Liu,+J">Junming Liu</a><sup>5</sup>,<br>
  <a href="https://arxiv.org/search/cs?searchtype=author&amp;query=Cai,+J">Jiulin Cai</a><sup>6</sup>, <a href="https://arxiv.org/search/cs?searchtype=author&amp;query=Chen,+Z">Zhisheng Chen</a><sup>7</sup>, <a href="https://arxiv.org/search/cs?searchtype=author&amp;query=Sun,+J">Jingyu Sun</a><sup>8</sup>, <a href="https://arxiv.org/search/cs?searchtype=author&amp;query=Li,+Y">Yu Li</a><sup>1</sup>, <a href="https://arxiv.org/search/cs?searchtype=author&amp;query=Wu,+Y">Yuhe Wu</a><sup>9</sup>
</p>

<p align="center">
  <sup>1</sup> <abbr title="Southeast University">SEU</abbr> &nbsp; <sup>2</sup> <abbr title="Fudan University">FDU</abbr> &nbsp; <sup>3</sup> <abbr title="City University of Hong Kong">CityUHK</abbr> &nbsp; <sup>4</sup> <abbr title="Shanghai Jiao Tong University">SJTU</abbr> &nbsp; <sup>5</sup> <abbr title="Tongji University">Tongji</abbr> &nbsp; <sup>6</sup> <abbr title="University of Science and Technology of China">USTC</abbr> &nbsp; <sup>7</sup> <abbr title="University of the Chinese Academy of Sciences">UCAS</abbr> &nbsp; <sup>8</sup> <abbr title="University of Manchester">UoM</abbr> &nbsp; <sup>9</sup> <abbr title="The Hong Kong University of Science and Technology (Guangzhou)">HKUST(GZ)</abbr><br><sup>*</sup> Corresponding author
</p>

<p align="center">
  <a href="https://arxiv.org/abs/2611.36802"><img src="media/link-arxiv.png" height="35" alt="arXiv"></a> &nbsp; <a href="https://github.com/xinjian-Yi/SRT/tree/main/SRT"><img src="media/link-github.png" height="35" alt="GitHub implementation"></a> &nbsp; <a href="https://xinjian-yi.github.io/SRT/method-figure.html"><img src="media/link-demo.png" height="35" alt="Open the interactive SRT method figure"></a>
</p>

<h2 align="center">Admission under a frozen behavioral contract</h2>

<p align="center"><a href="https://xinjian-yi.github.io/SRT/method-figure.html"><picture><source media="(max-width: 600px) and (prefers-reduced-motion: no-preference)" srcset="media/method/contract-compact-replay.webp"><source media="(max-width: 600px)" srcset="media/method/contract-compact.webp"><source media="(prefers-reduced-motion: reduce)" srcset="media/method/contract-still.webp"><img src="media/method/contract-replay.webp" width="940" alt="Three articulated 3D robots illustrate Algorithm 1. The synthesizer prepares the fixed suite, the executor evaluates revisions, and the controller decides whether to admit the edit. Two of eight checks fail on the proposal. One is critical. The proposer receives the violations, and the first repair passes the same eight checks."></picture></a></p>

The synthesizer caches the contract, the executor replays each revision, and the controller sends any repair request to the upstream proposer. Each row is one candidate and each column follows the same predicate across attempts. The controller computes the critical-failure fraction over the full suite. With eight checks and a threshold of 0.5, four critical failures still permit a repair if budget remains. Five trigger immediate rejection. [Rotate the three robots and explore all five decision paths](https://xinjian-yi.github.io/SRT/method-figure.html).

On Lifelong AgentBench with SkillRL, **9%** of versions admitted after repair regressed on held-out old tasks with a frozen suite. The rate was **13%** when tests were regenerated from history on each attempt and **24%** when regeneration was conditioned on the candidate. [Table 13](https://arxiv.org/html/2611.36802v1#A3.T13).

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

<h2 align="center">A worked example in passage reranking</h2>

<p align="center"><a href="https://xinjian-yi.github.io/SRT/reranker-example.html"><picture><source media="(prefers-reduced-motion: reduce)" srcset="media/method/admission-still.webp"><img src="media/method/admission.webp" width="880" alt="A frozen suite checks two reranker revisions. The first keeps the top answer but skips deduplication. The repaired trace passes all three predicates."></picture></a></p>

The proposed reranker keeps the right answer first but returns passage B twice. SRT checks the execution trace as well as the outputs. The same three predicates run again after the proposer restores deduplication. [Replay the update or select a predicate to compare both revisions](https://xinjian-yi.github.io/SRT/reranker-example.html).

<h2 align="center">Overview</h2>

<p align="center">
  <a href="https://xinjian-yi.github.io/SRT/media/figure-2.png"><img src="media/figure-2.png" alt="Figure 2. Contract synthesis, persistent tests, the admission loop and a worked reranking example." width="100%"></a>
</p>

The synthesizer turns past runs into outcome, trace and negative checks. The executor runs each candidate against the frozen suite. The controller commits an all-pass edit, rejects a severe regression, or requests a repair and replays the same tests.

<p align="center">
  <a href="https://xinjian-yi.github.io/SRT/#walkthrough"><picture><source media="(prefers-reduced-motion: reduce)" srcset="media/studies/predicate-layers-still.png"><img src="media/studies/predicate-layers.webp" alt="The three layers of a reranker’s contract. The proposed edit passes the outcome check and fails the trace and negative checks." width="870"></picture></a><br>
  <a href="https://xinjian-yi.github.io/SRT/#walkthrough">Explore the three predicate layers in 3D</a>
</p>


<h2 align="center">Comparison to vanilla evolution</h2>

<p align="center"><a href="https://xinjian-yi.github.io/SRT/#interactive"><picture><source media="(max-width: 600px)" srcset="media/comparisons/retention-compact.png"><img src="media/comparisons/retention-overview.png" width="100%" alt="Retained accuracy on the same scale for all twelve benchmark and operator pairs. Every operator retains more with SRT. Open the interactive figure for the exact values."></picture></a></p>

Each open dot is a vanilla operator. The filled dot shows the same operator with SRT. [Select an operator to compare retention, adaptation, erosion and CPI](https://xinjian-yi.github.io/SRT/#interactive).

<details>
<summary>Original retention plots by benchmark</summary>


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


</details>

<h2 align="center">Comparison to other safeguards</h2>

<p align="center">
  <a href="https://xinjian-yi.github.io/SRT/#baselines"><img src="media/comparisons/figure-3.png" width="62%" alt="Figure 3. Erosion and adaptation on Lifelong AgentBench with SkillRL, compared with Vanilla, Replay and two CPE settings."></a>
</p>

<h2 align="center">What do persistent tests catch or miss?</h2>

| Study | What the paper found |
| --- | --- |
| [Persistent tests](https://xinjian-yi.github.io/SRT/#study-persistence) | At 14.0% verifier overhead and with the same repair loop, erosion was 8.9 points with regenerated tests and 7.3 with persistent tests. |
| [Hidden paraphrases](https://xinjian-yi.github.io/SRT/#study-paraphrases) | Across 300 episodes, SRT passed 90.3% of hidden paraphrases. Snapshot exact matching passed 71.0%. |
| [Natural edits](https://xinjian-yi.github.io/SRT/#study-audits) | F1 was 0.85 on 150 edits sampled from the operators and 0.90 in the independent 600-update mutation audit. |
| [Human review](https://xinjian-yi.github.io/SRT/#study-review) | In 1,080 judgments, accuracy was 54.8% with a diff, 67.1% with the diff and raw trajectories, and 84.6% with the diff and generated tests. |

<p align="center"><a href="https://xinjian-yi.github.io/SRT/#study-paraphrases"><img width="92%" src="media/studies/reliability-generalization.png" alt="The paper’s hidden-input and independent mutation audits, shown in Figure 8."></a></p>

[**Explore 25 policy–synthesizer pairs.**](https://xinjian-yi.github.io/SRT/#model-pairings) With a GPT-5.1 policy, CPI was 115.2 using the same family for synthesis and 119.9 using Claude Opus 4.7. All five policies scored lowest with a same-family synthesizer in this experiment.

[**Replay of 204 merged pull requests.**](https://xinjian-yi.github.io/SRT/#repository-replay) Of the 23 changes later patched or reverted for an old behavior, 12 had received a direct commit verdict, four a repair verdict and seven a rollback verdict in the retrospective replay.

**Where the contract breaks.** A date-format change can trigger a false rollback. An edit that handles only one customer can pass if all cached tests miss other customers. Two edits can also interact through a shared memory key that neither skill checks. [Read the cases](https://xinjian-yi.github.io/SRT/#failure-cases)

<a id="citation"></a>

## BibTeX

```bibtex
@inproceedings{yi2026srt,
  title = {{Self-Regression-Test}: Persistent Behavioral Contracts for Skill-Evolving Agents},
  author = {Yi, Xinjian and Qian, Rui and Mao, Xutao and Zhou, Yingbo and Yang, Boxue and Liu, Junming and Cai, Jiulin and Chen, Zhisheng and Sun, Jingyu and Li, Yu and Wu, Yuhe},
  booktitle = {Preprint},
  year = {2026}
}
```
