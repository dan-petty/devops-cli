# research-store Delta Specification

## MODIFIED Requirements

### Requirement: Research payload
The research collection SHALL store, on every point, the six fields of ADR 0066 and no other field: `source_url`, `fetch_date`, `content_hash`, `expiry`, `question` and `text`, setting `expiry` to `fetch_date` plus `roadmap.research.answer_expiry_days` when built from settings.

#### Scenario: A fetched page is upserted
- **WHEN** A fetched page and the question that it answers are upserted
- **THEN** the stored point holds `source_url`, `fetch_date`, `content_hash`, `expiry`, `question` and `text`, holds no search-result field, and its `expiry` is `fetch_date` plus the store's expiry days (default 30)

#### Scenario: A fetched page is upserted with configured expiry
- **WHEN** `roadmap.research.answer_expiry_days` is set to 7 and a fetched page is upserted through `build_research_store`
- **THEN** the stored point holds `source_url`, `fetch_date`, `content_hash`, `expiry`, `question` and `text`, holds no search-result field, and its `expiry` is `fetch_date` plus 7 days

## ADDED Requirements

### Requirement: Collection-scoped writers do not create the collection
When `ResearchStore` is built with `create_collection=False`, `upsert` MUST NOT call `ensure_collection` or create `devops_research`, and SHALL fail cleanly when the collection does not exist so callers can degrade.

#### Scenario: Scoped writer on a missing collection does not create it
- **WHEN** `ResearchStore(..., create_collection=False).upsert` runs while `devops_research` does not exist
- **THEN** `ensure_collection` is not called and `QdrantClientError` is raised

### Requirement: Live page scroll skips expired and injected points
`ResearchStore.live_pages` SHALL scroll points whose `expiry` is later than `now` and omit points that lack provenance or trigger `scan_injection_text`.

#### Scenario: Live scroll filters expired and injected pages
- **WHEN** `devops_research` holds one live clean page, one expired page, and one live injected page
- **THEN** `live_pages` yields only the live clean page
