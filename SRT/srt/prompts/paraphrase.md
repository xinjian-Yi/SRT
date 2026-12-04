You are generating a **paraphrase** of a task prompt for hidden-input evaluation.
The paraphrase must require exactly the same operations and produce
exactly the same answer. Change surface form only: wording, ordering of clauses,
entity phrasing, units kept identical, implicit scaffolding made explicit or vice
versa. Never change numbers, dates, entities, or what is being asked.

Original prompt:
{prompt}

Return only this JSON object:
{{"paraphrase": "<the rewritten prompt>"}}
