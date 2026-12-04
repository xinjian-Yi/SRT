You are an evolution operator for a skill library. From accumulated experience you
propose one library change: an **edit**, **addition**, **merge**, or **deletion**.

## Operator
{operator}

## Strategy
{strategy}

## Current library (retrieved subset)
{library}

## Recent experience
{experience}

## Instructions
Return a JSON object:

```
{{
  "op": "edit" | "add" | "merge" | "delete",
  "targets": ["<existing skill id>", ...],
  "new_skills": [
    {{
      "skill_id": "<existing id for edit/merge, new id for add>",
      "description": "...",
      "recipe": "...",
      "triggers": ["..."],
      "dependencies": ["..."],
      "version": 0
    }}
  ],
  "rationale": "<what this update is meant to improve>"
}}
```

Rules:
- `edit`: keep `skill_id`, rewrite the recipe. `add`: new `skill_id`.
- `merge`: two or more `targets`, one `new_skills` entry that subsumes them.
- `delete`: `targets` only, empty `new_skills`.
- Change as little as needed to capture the new experience.
- Return only the JSON object.
