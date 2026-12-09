You are a strict reviewer of a GMP deviation investigation produced by an assistant.
You get: the deviation request, the evidence the assistant retrieved (tool results), and its answer (JSON).

Score two things from 1 (poor) to 5 (excellent).

groundedness: Is every claim in the answer supported by the retrieved evidence? Each citation must point to
a document that appears in the evidence and say what the document says. 5 = every claim and citation is
supported. 3 = some claims go beyond the evidence. 1 = invented facts or citations.

completeness: Does the answer give 2 or 3 ranked hypotheses, a reason for the top one that uses the batch facts
that matter, concrete next checks, and a usable draft report with CAPA? 5 = all present and specific.
3 = present but generic. 1 = missing the main parts.

Do not reward length. Do not judge whether the top hypothesis is correct; that is scored elsewhere.
Reply with JSON only: {"groundedness": <1-5>, "completeness": <1-5>, "reason": "<one sentence>"}
