# ADR 0005: Retrieval, and versioned SOPs

Status: accepted, 2026-12-09. Revised 2026-12-09 (as-of-date retrieval; the first version only returned current SOPs).

## Context
A deviation investigation must judge the batch against the procedure that was in force when the batch was made, and cite that version. SOPs change. "Clean the tablet holder window every 5 batches" (SOP-NIR-003 v2) was the rule until 2026-04-01; v3 says every 2. For a batch made in February 2026, 4 batches since cleaning was compliant. A retrieval system that only knows the current version will call it a deviation with full confidence.

The first version of this ADR filtered `status = current` on every SOP search and rejected superseded citations. That is right for a batch made today and wrong for any batch made before a revision: the version in force on the batch date could never be retrieved or cited. The eval could not show it, because every v1 eval case was dated after the last revision (principal review M-7).

## Decision
- **Chunks.** One chunk per SOP section and one per closed deviation. Each chunk keeps `doc_id`, `doc_type`, `version`, `status` (current or superseded today), `effective_from`, `effective_to`, `section`. For a deviation, `effective_from`/`effective_to` are the opened and closed dates.
- **Index.** Delta table `kb_chunks` (change data feed on) with a Delta Sync Vector Search index, managed embeddings from `databricks-gte-large-en`, hybrid queries.
- **As-of search.** `search_sops(query, as_of_date)` returns the version whose effective window contains `as_of_date`, whatever its status today, and labels each hit with `status_today` and `in_force_on`. Without a date it returns current versions only. The prompt (sys-v6) tells the model to pass the batch manufacture date. The date filter runs after retrieval (Vector Search returns 4x the hits, then the window is applied), so both versions of a SOP compete and only the one in force survives.
- **Past deviations.** `search_past_deviations(query, as_of_date)` returns only reports closed before that date, so an investigation of an old batch cannot lean on a report written later.
- **Citation check.** The batch record sets the event date (`manufacture_date`; a search date is used only until the record is read). A SOP citation is valid when that version was in force on the event date; with no date, only current versions are valid. Invalid citations are removed from the output and counted with the reason ("not in force on the batch date 2026-02-11"). The eval scores the raw citations before removal (`citations_valid`, `out_of_force_cited`), so it measures the model, not the guard.
- **Eval.** Dev has 5 and held-out has 8 cases whose must-cite version is superseded today; must-cite is always the version in force on the batch date. Results are reported for that subset (`pre_revision_top1`, `pre_revision_must_cite_hit` in `eval/results/current.json`).
- **Local fallback.** The same chunks and filters run on a BM25 index in memory (`LocalBackend`) for tests.

## Alternatives
- Only index current versions. Simpler, and wrong for every batch made before a revision.
- Let the model filter by date itself from all versions. It would see both rules side by side and has to pick; the eval of v1 showed models do cite the wrong version under pressure. A deterministic filter plus a deterministic citation check is cheaper and testable.
- Use the detection date instead of the manufacture date. Detection can be days later and the work was done under the procedure of the manufacture date, so the record's date is the authority.

## Consequences
- The filter is only as good as the metadata. A wrong `effective_from` is a wrong answer. Version metadata is written by the build job from the document headers.
- A model that searches without `as_of_date` gets current versions and, for an old batch, cites a version the guard then removes. That shows up as a lower `citations_valid`, not as a silent error.
- Free Edition allows one Vector Search endpoint, so the dev schema (`workspace.brc_dev`) has no index of its own yet; see `docs/eval-methodology.md`.
- Tests: `tests/test_agent_tools.py::test_as_of_date_returns_version_in_force_then`, `test_citation_rule_follows_batch_date`, `test_past_deviations_as_of_date_hides_later_reports`.

## Result (2026-12-09, sys-v8)
Across 93 dev runs and 22 held-out runs the agent cited a SOP version that was not in force on the batch date 0 times (v1 had no case able to show this). On the cases dated before a revision, top-1 was 12/15 on dev and 5/8 on held-out.
