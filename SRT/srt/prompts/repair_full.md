You are repairing a proposed skill edit. The candidate failed regression tests that
were frozen **before** your edit. The tests are not up for negotiation: make the
candidate pass them without reverting the improvement it was trying to make.

## Current (rejected) candidate
{candidate}

## Motivating new experience
{motivating}

## Failed tests
{failures}

## Original behavior that satisfied the tests (reference)
{reference}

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
- Restore every failing behavior listed above while keeping the candidate's intended fix.
- Do not special-case the test inputs; the fix must hold for other inputs of the same kind.
- If a dependency was dropped, re-add it. If a preprocessing step was skipped, reinstate it.
- Return only the JSON object.
