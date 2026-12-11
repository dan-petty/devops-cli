---
status: accepted
date: 2026-12-10
decision-makers: [owner]
issue: 4015
supersedes: ["0028"]
body-hash: 9aacf3f13e0d1ac22adadef64c1df4ffba47e86474fe6f45391f5be5bb24adf0
---

# Research tools use Qdrant and collection-scoped tokens

## Context and Problem Statement

[ADR 0028](0028-a-research-agent-composes-open-tools-and-a-research-index.md) chose SearXNG, Crawl4AI, ripgrep, and a Qdrant research index behind `pydantic-ai`. [ADR 0045](0045-page-text-comes-from-a-playwright-browser-server.md) later replaced Crawl4AI with the Playwright browser server. In code, `devops research ingest` wrote curated notices to Qdrant `ResearchStore`, while `research_lookup` and `research_grep` read a separate local SQLite file (`index.sqlite3`) and no module ran ripgrep. The project needs one research index in Qdrant with in-memory matching, configured expiry, and least-privilege Service access.

## Decision Drivers

- Keep one research index in Qdrant so ask tools read pages that `devops research ingest` writes and store one point per `source_url`.
- Match exact terms and regular expressions in memory without storing duplicate page files on disk.
- Enforce `roadmap.research.answer_expiry_days` as the expiry window for stored pages.
- Give the roadmap Service read-write access only to `devops_research`, never the Qdrant admin key, and degrade gracefully when unavailable.
- Keep the egress, query-guard, hosted-model, and per-run budget limits of ADR 0028 in force.

## Considered Options

- **Qdrant `ResearchStore` with Python `re` in-memory matching, `answer_expiry_days` expiry, and collection-scoped HS256 JWT token**: chosen.
- **Keep the SQLite index and amend ADR 0028**: rejected, because it keeps two stores, matches only exact question strings, and leaves ingested notices unread.
- **Give `roadmap-service` the Qdrant admin key**: rejected, because it grants write and delete access across every collection, violating `SECURITY.md`.
- **Give `roadmap-service` only the Qdrant read-only key**: rejected, because a cache miss cannot store its fetched page.
- **ripgrep over stored text on disk**: rejected, because the Qdrant index keeps no page files on disk.
- **GPT Researcher**: rejected, because it returns a model summary and keeps no fetched text for exact string checks.
- **LangChain open deep research agent**: rejected, because it adds a large dependency and returns a summary instead of page text.
- **STORM**: rejected, because it writes a long article and checks no exact string on a page.
- **Brave Search API**: rejected, because its terms forbid storing results and it has no free tier.
- **Firecrawl alone**: rejected, because #3877 recorded HTTP 402 and the chain falls back to DuckDuckGo with no key.
- **A model summary or search-result fields in the index**: rejected, because neither holds verified fetched page text for exact string checks.

## Decision Outcome

Chosen option: "Qdrant `ResearchStore` with Python `re` in-memory matching, `answer_expiry_days` expiry, and collection-scoped HS256 JWT token", because it unifies ingested and fetched pages in one store while preserving least-privilege credentials and graceful degradation.

- **Single research index (`src/devops_cli/ai/research/store.py`).** Collection `devops_research` stores one point per `source_url` (UUID v5 point id) with exactly six payload fields: `source_url`, `fetch_date`, `content_hash`, `expiry`, `question`, and `text`. It stores no search-result field and no model summary. An unchanged `content_hash` refreshes `fetch_date` and `expiry` without re-embedding; a changed hash replaces the text and vector.
- **Configured expiry.** `build_research_store` sets `expiry` to `fetch_date` plus `roadmap.research.answer_expiry_days` (default 30). Search and live scroll filter out points whose `expiry` is not in the future and skip pages matching `scan_injection_text`. `ResearchStore.expire` sweeps expired points.
- **In-memory exact and regex matching (`src/devops_cli/roadmap/ask_tools.py`).** `research_grep` scrolls live points from `ResearchStore` and matches exact substrings and Python `re` patterns line by line in memory, returning bounded `url:line:content` lines across up to 5 pages.
- **Search chain and page fetch.** The search chain stays `searxng`, `duckduckgo`, `firecrawl` (`search.providers`) with no `keep` parameter. Page fetching follows [ADR 0045](0045-page-text-comes-from-a-playwright-browser-server.md).
- **Scoped Service token and degradation.** `devops k8s push-secrets` derives an HS256 JWT (`QdrantJwtSource`, no `exp` claim) granting `rw` on `devops_research` only from `qdrant.api_key` and writes Secret `devops/qdrant-research-token`. `roadmap-service` reads it with `optional: true` and uses `create_collection=False`; `devops research ingest` creates `devops_research` with the admin key. When no key is present, Qdrant refuses the token (HTTP 401/403), or the collection is absent, `research_lookup` searches, fetches, returns the page with an unavailability notice without storing, and `research_grep` reports the index unavailable.
- **Limits and measure.** Egress rules (`SECURITY.md`), the query guard, `roadmap.research.max_calls_per_run`, and gateway tag budgets stay in force. `devops research measure` runs `measure_research` over up to 10 `recorded_questions` to report hit rate and cost per question against the web baseline.

### Consequences

- Good, because refine and alternatives share ingested security notices and fetched pages in one Qdrant collection.
- Good, because the Service cannot modify or delete other Qdrant collections and never fails a row when Qdrant is unavailable.
- Bad, because Qdrant lacks payload regex filters and point TTLs, requiring in-memory scrolling for `research_grep` and periodic expiry sweeps.

### Confirmation

`tests/ai/research/test_research_store.py`, `tests/roadmap/test_roadmap_ask_tools.py`, `tests/commands/test_research_measure.py`, `tests/k8s/test_cluster_secret_push.py`, `tests/invariants/test_adr_records.py`, and `tests/invariants/test_adr_superseded_citations.py` verify the store, tools, scoped token, measure command, and ADR invariants.

## More Information

- Supersedes [ADR 0028](0028-a-research-agent-composes-open-tools-and-a-research-index.md)
- Page fetch: [ADR 0045](0045-page-text-comes-from-a-playwright-browser-server.md)
- Specs: [roadmap-ask-tools](../../openspec/specs/roadmap-ask-tools/spec.md), [research-store](../../openspec/specs/research-store/spec.md)
- Issue #4015 (follow-up to #3877)

## Status History

2026-12-10: Supersedes ADR 0028 (#4015).
