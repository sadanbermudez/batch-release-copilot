# ADR 0005: Retrieval, and versioned SOPs

Status: accepted, 2026-12-09

## Context
A deviation investigation must cite the SOP that applies. SOPs change. An old version that says "clean the probe window every 5 batches" is wrong today and right for a batch made last year. A retrieval system that ignores versions will quote the wrong rule with full confidence. Past deviation reports also mention old versions, so the wrong version can leak in through them.

## Decision
- **Chunks.** One chunk per SOP section and one per closed deviation. Each chunk keeps `doc_id`, `doc_type`, `version`, `status` (current or superseded), `effective_from`, `effective_to`, `section`.
- **Index.** Delta table `kb_chunks` (change data feed on) with a Delta Sync Vector Search index, managed embeddings from `databricks-gte-large-en`. Queries use hybrid search (vector plus keyword).
- **Filters.** `search_sops` always filters `doc_type = sop` and `status = current`. The model cannot turn this off. An optional `as_of_date` also filters by effective dates, so a version is only returned for dates when it was in force. `search_past_deviations` filters `doc_type = deviation`.
- **Citation check.** Every citation in the answer is checked against the corpus by `doc_id` and version. Unknown or superseded citations are removed from the output and counted. The eval scores the raw citations before removal, so it measures the model, not the guard.
- **Local fallback.** The same chunks and filters run on a BM25 index in memory (`LocalBackend`) for tests and offline work.

## Alternatives
- Only index current versions. Simpler, but then a past deviation about an old batch cannot be checked against what applied then. We keep both and filter.
- One big prompt with all SOPs. The corpus is small enough here, but it would not scale and would hide the retrieval problem.

## Consequences
- The filter is only as good as the metadata. A wrong `status` is a wrong answer. Version metadata is written by the build job from the document headers.
- Hybrid search on a single small Vector Search endpoint is enough for 20 SOP documents and 25 deviations. Latency of the Vector Search call is part of the p50/p95 numbers.
- Free Edition allows one Vector Search endpoint, so there is no separate staging index.
