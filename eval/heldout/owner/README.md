# Owner-written held-out cases (to be added)

Ten cases written by hand by the project owner, without looking at `eval/dev/`, `scripts/gen_corpus.py`
or `data/synthetic/deviations/`. They are scored separately from the generated held-out set, because
the author knows the domain and the agent in a different way than the blind generator model did.

## How to add them
1. Copy `TEMPLATE.json` to `scenarios.json` in this folder and write ten cases (`OW-01` to `OW-10`).
   - Read the SOPs in `data/synthetic/sops/` (headers give effective dates) and one normal batch record
     (for example `data/synthetic/batches/B26-0120.json`) for field names.
   - `batch_overrides` is deep-merged onto a normal batch on the same line nearest to `manufacture_date`
     (dicts merge, lists replace, `materials` merge by name). `in_process_controls.soft_sensor`
     picks the five NIR tablets: instrument 1 or 2, and how many of the five carry a drift flag.
   - `must_cite` lists SOP ids only; the version in force on the batch date is filled in.
   - Mix: at least 2 "undetermined" cases, 2 with an acceptable second category, 2 dated before a SOP
     revision, and descriptions in your own words (terse, messy, misleading are all welcome).
2. `python scripts/gen_corpus.py` writes the batches and `cases.jsonl` here. It replaces ten normal
   batches only; the dev cases, the other held-out cases and the closed deviations do not change.
3. `python eval/freeze.py` and add the `owner_*` hashes to `eval/FROZEN.md`, in the same commit.
4. Rebuild the knowledge base (bundle job `b2-build-kb`), then score once:
   `python eval/run_eval.py --set owner --endpoint databricks-qwen3-next-80b-a3b-instruct`.
5. `python eval/report.py` adds an `owner` section to `eval/results/current.json`. It is reported
   next to, never pooled with, the generated held-out set.

Do not tune prompts or code on these cases. If a change is made after seeing them, they become dev
cases and a new owner set is needed.
