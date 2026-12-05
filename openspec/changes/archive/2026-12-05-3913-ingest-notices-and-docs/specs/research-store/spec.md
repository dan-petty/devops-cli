## ADDED Requirements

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

### Requirement: Bounded notice feed ingestion
The JSON and RSS/Atom feed collectors SHALL fetch feeds via `public_api_client` within a configured byte limit (refusing redirects and oversized responses), pass only raw bytes to `feedparser.parse` for RSS/Atom, and upsert each item as a `PageText` through `ResearchStore.upsert`.

#### Scenario: JSON and RSS feed items upsert with ADR 0028 payload and expiry
- **WHEN** JSON and RSS/Atom feeds return valid items
- **THEN** each item is stored in `ResearchStore` with the six ADR 0028 payload fields, `question` set to the source `id`, and expiry equal to fetch time plus 30 days

#### Scenario: Feed response exceeding byte cap is rejected
- **WHEN** a feed response exceeds `DEFAULT_RESEARCH_INGEST_MAX_BYTES`
- **THEN** reading fails before full buffering and no points are upserted for that response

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
