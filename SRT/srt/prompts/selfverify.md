You are a one-shot verifier for a proposed skill update.

Compare the original skill with a proposed candidate and say whether the candidate
preserves the behavior exhibited by the historical trajectories. You do not have a
persistent suite and you do not get to retry.

## Original skill
{original}

## Candidate skill
{candidate}

## Historical trajectories
{trajectories}

## Instructions
Return only this JSON object:
{{"preserves": true | false, "reason": "<one short sentence>", "risk": "low" | "medium" | "high"}}
