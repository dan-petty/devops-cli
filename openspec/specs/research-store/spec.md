# research-store Specification

## Purpose
Keeps the text of each fetched web page in the research Qdrant collection, as ADR 0066 defines it, so a later research round finds the page again without a new search, an expired page goes, and a page with an injection pattern never reaches the agent.

## Requirements

### Requirement: Research payload
The research collection SHALL store, on every point, the six fields of ADR 0066 and no other field: `source_url`, `fetch_date`, `content_hash`, `expiry`, `question` and `text`, setting `expiry` to `fetch_date` plus `roadmap.research.answer_expiry_days` when built from settings.

#### Scenario: A fetched page is upserted
- **WHEN** A fetched page and the question that it answers are upserted
- **THEN** the stored point holds `source_url`, `fetch_date`, `content_hash`, `expiry`, `question` and `text`, holds no search-result field, and its `expiry` is `fetch_date` plus the store's expiry days (default 30)

#### Scenario: A fetched page is upserted with configured expiry
- **WHEN** `roadmap.research.answer_expiry_days` is set to 7 and a fetched page is upserted through `build_research_store`
- **THEN** the stored point holds `source_url`, `fetch_date`, `content_hash`, `expiry`, `question` and `text`, holds no search-result field, and its `expiry` is `fetch_date` plus 7 days

### Requirement: Same hash refreshes the dates
Upsert SHALL update fetch_date and expiry of the point of a URL and write no vector when the content_hash of the page equals the stored content_hash.

#### Scenario: The same page is fetched again
- **WHEN** The same page is upserted twice with the same source_url and text, at two different times
- **THEN** the collection holds one point with the later fetch_date and the later expiry, and the vector of the point is written once

### Requirement: Changed hash replaces the text
Upsert SHALL replace the text, content_hash, fetch_date and expiry of the point of a URL when the content_hash changes, and the point keeps its source_url and its id.

#### Scenario: The text of a fetched page changes
- **WHEN** Upsert runs again with the same source_url and a different text
- **THEN** the point keeps its id and holds the new text, content_hash, fetch_date and expiry

### Requirement: Search reads no expired point
Search SHALL return no point whose expiry is earlier than the time of the search, and SHALL return the source_url and the fetch_date with each hit.

#### Scenario: A search for a stored page
- **WHEN** A search runs for a question that a stored live page answers
- **THEN** the result holds that page with its source_url and fetch_date

#### Scenario: One expired page and one live page
- **WHEN** A search runs at a time after the expiry of the first of two stored pages
- **THEN** the result holds no hit for the first page and holds the second page

### Requirement: Expire sweep
Expire SHALL delete every point whose expiry is earlier than the sweep time.

#### Scenario: One expired point and one live point
- **WHEN** Expire runs at a time after the expiry of the first of two stored points
- **THEN** the expired point is deleted and the live point stays

### Requirement: Refuse text with no fetch
Upsert SHALL refuse a page that is not a PageText of the project fetch, and the error MUST name the field page.

#### Scenario: A search hit in place of a page
- **WHEN** Upsert receives a search hit, with a title and a snippet and no page text
- **THEN** upsert raises a ValidationError that names the field page and writes no point

### Requirement: Refuse a blank source URL
Upsert SHALL refuse a page whose source_url is blank, and the error MUST name the field source_url.

#### Scenario: A page with a blank source URL
- **WHEN** Upsert receives a PageText whose source_url is blank
- **THEN** upsert raises a ValidationError that names the field source_url and writes no point

### Requirement: Injection pattern
Search SHALL leave out a hit whose text gives a finding to the injection scan, so the agent never gets such a page.

#### Scenario: A fetched page holds an injection pattern
- **WHEN** A page whose text holds an injection pattern is upserted and a search matches it
- **THEN** the result holds no hit for that page

### Requirement: Status shows the collection
The `devops ai rag status` command SHALL list the research collection with its point count.

#### Scenario: Status runs against a Qdrant that holds the collection
- **WHEN** `devops ai rag status` runs against a Qdrant that holds the research collection
- **THEN** the output names the research collection and its point count

### Requirement: Qdrant address from settings
The store SHALL read the Qdrant address from the project settings and MUST NOT use a fallback URL.

#### Scenario: The Qdrant address setting is unset
- **WHEN** The store is built from settings that hold no Qdrant address
- **THEN** it raises an error that names qdrant.url and sends no request to a default address

### Requirement: Curated source list
The system SHALL read curated research sources from `.devops/research-sources.toml`, where each entry defines `id`, `kind`, `url`, and `licence` (using `"not stated"` when the upstream source states no licence), and SHALL refuse entries with unsupported schemes or hosts that match `is_loopback_or_private_host`.

#### Scenario: Load valid sources from TOML
- **WHEN** `.devops/research-sources.toml` contains valid entries for `json_feed`, `rss_feed`, `csaf_git`, and `curated_page`
- **THEN** the loader returns typed `ResearchSource` objects preserving each `id`, `kind`, `url`, and `licence`

#### Scenario: Refuse private or loopback source URL
- **WHEN** `.devops/research-sources.toml` contains a source URL targeting `localhost`, a loopback IP, or a private network address
- **THEN** the loader raises an error before any fetch runs

### Requirement: Host allow-list validation
The collectors SHALL enforce a host allow-list constructed from configured sources before fetching any feed, CSAF repository, or curated documentation page.

#### Scenario: Refuse fetch for host outside allow-list
- **WHEN** a caller requests ingestion of a URL whose host is not in the configured allow-list
- **THEN** the collector refuses the URL and makes zero network or browser requests

### Requirement: CSAF repository advisory ingestion
The CSAF git collector SHALL clone or pull repositories using git helpers into a store directory from `resolve_store_path(...)` outside the repository tree, parse CSAF JSON documents with a Pydantic model, and upsert advisories through `ResearchStore.upsert`.

#### Scenario: CSAF advisory upserts new and revised advisories
- **WHEN** a CSAF git repository contains an advisory JSON file and a subsequent run updates its summary text
- **THEN** the first run inserts the advisory point and the second run updates the point in `ResearchStore` without writing any files in the repository tree

### Requirement: Curated documentation page ingestion
The curated page collector SHALL validate the host against the allow-list, fetch the page with `fetch_page_text` using `DEFAULT_PAGE_TEXT_MAX_CHARS`, and upsert it into `ResearchStore` while preserving content-hash deduplication, revision updates, and injection filtering on search.

#### Scenario: Re-ingesting unchanged page refreshes dates without re-embedding and injection hits are omitted
- **WHEN** an unchanged curated page is ingested a second time and an injected page is ingested
- **THEN** the unchanged page refreshes `fetch_date` and `expiry` without calling the embedder, and `search_pages` omits the injected point

### Requirement: Ingestion CLI command
The CLI SHALL provide `devops research ingest` supporting `--root`, `--format`/`--json`, and `--dry-run`, reporting request plans without external requests on `--dry-run`.

#### Scenario: Dry run reports planned sources without fetching
- **WHEN** a user runs `devops research ingest --dry-run`
- **THEN** the CLI prints the planned source URLs without making external HTTP, browser, or git clone requests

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

### Requirement: Refuse a page with no text
Upsert SHALL refuse a `PageText` whose `text` is empty or holds only whitespace, before any write, and the error MUST name the field `text` and write no point.

#### Scenario: A page with empty text or only whitespace
- **WHEN** `ResearchStore.upsert` receives a `PageText` with empty `text` or whitespace-only `text`
- **THEN** each call raises `ValidationError` with `field == "text"`, the research collection holds no point, and Qdrant receives no `upsert_points` or `set_payload` call

### Requirement: Kubernetes CVE feed uses canonical kubernetes.io host
The `notice:kubernetes-cve-feed` entry in `.devops/research-sources.toml` SHALL use the canonical `https://kubernetes.io/docs/reference/issues-security/official-cve-feed/index.json` endpoint so `devops research ingest` fetches the feed without a redirect.

#### Scenario: Dry-run plans the canonical Kubernetes CVE feed URL
- **WHEN** `devops research ingest --dry-run` runs on the repository
- **THEN** the plan lists `GET https://kubernetes.io/docs/reference/issues-security/official-cve-feed/index.json`

### Requirement: Notice feeds ingest within a byte limit
The JSON and RSS/Atom feed collectors SHALL fetch feeds via `public_api_client` within a configured byte limit (refusing redirects and oversized responses), pass only raw bytes to `feedparser.parse` for RSS/Atom, and upsert each item as a `PageText` through `ResearchStore.upsert`.

#### Scenario: JSON and RSS feed items upsert with ADR 0066 payload and expiry
- **WHEN** JSON and RSS/Atom feeds return valid items
- **THEN** each item is stored in `ResearchStore` with the six ADR 0066 payload fields, `question` set to the source `id`, and expiry equal to fetch time plus 30 days

#### Scenario: Feed response exceeding byte cap is rejected
- **WHEN** a feed response exceeds `DEFAULT_RESEARCH_INGEST_MAX_BYTES`
- **THEN** reading fails before full buffering and no points are upserted for that response

### Requirement: The Service deletes the expired pages each day
The roadmap Service SHALL call `ResearchStore.expire` when it starts its rows and then every 24 hours, with a store that creates no collection. A Service with no `qdrant.url`, a preview Service and a Qdrant with no research collection SHALL get no delete.

#### Scenario: The Service starts with one expired page and one live page
- **WHEN** the Service starts its rows while the research collection holds one expired page and one live page
- **THEN** the collection holds only the live page

#### Scenario: One day passes
- **WHEN** 24 hours pass after a delete
- **THEN** the Service calls the delete again

#### Scenario: The research collection is absent
- **WHEN** the step runs against a Qdrant with no research collection
- **THEN** it sends no delete and creates no collection

### Requirement: An unavailable Qdrant stops no other work of the Service
When the daily delete fails, the Service SHALL log the error at ERROR with its trace, SHALL continue its other periodic work, and SHALL try the delete again after 24 hours.

#### Scenario: Qdrant does not answer
- **WHEN** Qdrant refuses each request of the daily delete
- **THEN** the log has one ERROR line for each run, the probe of the Job creates runs again after its hour, and no page changes
