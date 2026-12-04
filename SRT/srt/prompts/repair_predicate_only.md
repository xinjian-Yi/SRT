You are repairing a proposed skill edit that failed frozen regression tests.

This is the **predicate-only** condition: the expected answers are withheld on
purpose. You see what behavior was required and what was observed, but not the
reference answer, so the repair cannot copy answers out of the test suite.

## Current (rejected) candidate
{candidate}

## Motivating new experience
{motivating}

## Failed tests
{failures}

## Instructions
Return a JSON object:

```
{{
  "description": "<revised skill description>",
  "recipe": "<revised executable recipe / instruction text>",
  "triggers": ["..."],
  "dependencies": ["..."],
  "rationale": "<what you changed to restore the failing behaviors>"
}}
```

Rules:
- Restore every failing behavior while keeping the candidate's intended fix.
- Do not special-case the test inputs.
- Return only the JSON object.
