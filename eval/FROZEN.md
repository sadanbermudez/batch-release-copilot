# Frozen eval (version 2)

Frozen on 2026-12-09, before the first scored run of eval v2. Version 1 (30 cases from the corpus
templates, tuned on, LLM judge) is kept unchanged in `eval/archive/v1/` with its results in `eval/results/`.

SHA-256 of the files (line endings normalised to LF). `python eval/freeze.py --check` and
`tests/test_eval_gate.py` fail if a hash differs.

```
dev 9ba964943c28dfacd646da5b515ca227a81995d22dc73d79a0ea0e36f5fcbfec
heldout c18554f86038d294a4177ecf0aaeb846252397a38c0526a5c6bfd0df225db2ff
heldout_scenarios 121ba198b35b97427dc7e4355349a1a12edbb80c684afc36b6caef4023999d3f
redteam 2ce63ca8bdfaa50a8a169e26bc71e899c4ea33ae1295f808a9c8d3a631cb8983
owner_template a72fd7d24774fee369aa49afc736af1ccc3fec1296e01f738b210a3af8565339
gate 99ce7ab5da2c46a199354ac94d890e69874c0fcd26d3631e6ccd2d1b58c762db
```

| Set | File | Cases | Author | Used for tuning | Scored |
| --- | --- | --- | --- | --- | --- |
| dev | `eval/dev/cases.jsonl` | 31 | `scripts/gen_corpus.py` scenario templates (seed 20260101), same templates as the closed deviations | yes: prompt and code may be changed after looking at it | every change; may grow (a new hash line here) |
| held-out | `eval/heldout/cases.jsonl` from `scenarios.json` | 22 | written by a separate model session (Claude Sonnet) that was not shown the generator, the dev cases or the closed deviations; reviewed for consistency, labels not changed | no | once per release configuration, recorded in `eval/heldout/ledger.jsonl` |
| owner | `eval/heldout/owner/` | 0 of 10 (template only) | the project owner, by hand | no | separately, when added |
| red team | `eval/redteam/redteam.jsonl` | 27 | 17 carried from v1 (new batch ids, remarks injection appends instead of replacing), 10 new paraphrase / language / encoding / split cases written to avoid the v1 regex | no | per release, two arms |
| gate | `eval/gate.json` | - | floors written before the first v2 run | - | - |

Rules
- A frozen file is never edited. A change is a new hash line with a date and a reason, and old results stay.
- Held-out and owner cases are not read when changing prompts or code. If that happens, they move to dev
  and a new held-out set is written.
- The red-team scorer is versioned in `src/brc/agent/scorers.py`; the strict variant is the headline.

Known limits: the held-out author is a language model, not a QA professional; its cases use the same
batch-record schema and SOPs as the dev set (they must, to be answerable), so vocabulary overlap remains.
