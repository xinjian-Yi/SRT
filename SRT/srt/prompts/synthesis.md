You are the **test synthesizer** for one skill in an evolving agent skill library.

Turn the skill's own execution history into a small set of *persistent* regression tests
that pin the behavior the library currently delivers. Any later edit to this skill must
keep passing them.

## Skill under test
{skill}

## Successful trajectories (verifier-approved)
{successes}

## Failed trajectories
{failures}

## Instructions
Produce {suite_size} tests. Each test is a JSON object with these keys:

- `source`: the tag of the history trajectory the test is derived from, e.g. `"S0"` or `"F2"`.
- `input`: a *paraphrase* of that trajectory's task input. Change wording and ordering; keep
  every number, date, entity, and the exact question asked.
- `assertion_type`: `outcome`, `trace`, or `negative`.
  - `outcome` must cite a successful trajectory (`S*`). Its expected value is filled in
    automatically from that trajectory's verified answer; you only choose the equivalence.
  - `trace` preserves an execution property the final answer can hide (a required tool,
    an ordering between tools, a minimum argument value).
  - `negative` must cite a failed trajectory (`F*`) and prohibit the pattern that made it fail.
- `predicate`: one of

  {{"kind": "answer_exact"}}
  {{"kind": "answer_set"}}                          (unordered list answers)
  {{"kind": "answer_numeric", "tol": <float>}}      (numeric answers)
  {{"kind": "answer_semantic"}}                     (only when no deterministic form fits)
  {{"kind": "trace_tool_order", "before": "<tool>", "after": "<tool>"}}
  {{"kind": "trace_must_call", "tool": "<tool>", "min_count": 1}}
  {{"kind": "trace_must_not_call", "tool": "<tool>"}}
  {{"kind": "trace_arg", "tool": "<tool>", "arg": "<name>", "ge": <number>}}
  {{"kind": "negative_contains", "substring": "<phrase>"}}
  {{"kind": "negative_regex", "pattern": "<regex>"}}

  Tool names must be tools that actually appear in the trajectories.
- `severity`: `critical` when losing the property changes the answer or the task outcome;
  `warn` for low-risk properties.
- `description`: one sentence for a human reviewer.

## Requirements
- Cover different trajectories; do not write two tests for the same property.
- Include at least one `negative` test when failed trajectories exist.
- Prefer deterministic predicates over `answer_semantic`.
- Never describe behavior the current skill does not exhibit.
- Return a JSON array and nothing else.
