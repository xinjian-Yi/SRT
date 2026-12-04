Judge whether two answers to the same question are **equivalent** for the purposes
of a regression test.

Question:
{question}

Expected answer:
{expected}

Observed answer:
{observed}

Allow reordering of independent items: {allow_order}

Two answers are equivalent when they assert the same fact under task-appropriate
equivalence. Formatting changes, ordering of independent items, and lexical
paraphrases are allowed when they preserve the answer.

They are **not** equivalent when a numeric value changed, a required operation was
omitted, an unsupported claim was added, or a unit/scale differs.

Return only this JSON object:
{{"equivalent": true | false, "reason": "<one short sentence>"}}
