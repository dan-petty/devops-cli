## REMOVED Requirements

### Requirement: Bounded notice feed ingestion
**Reason**: The title of a scenario of the requirement cites ADR 0028, which ADR 0066 superseded. A scenario title of a MODIFIED requirement cannot change, so the requirement goes and the next one takes its place with the same text.
**Migration**: The requirement "Notice feeds ingest within a byte limit" holds the same rules and cites ADR 0066.

## ADDED Requirements

### Requirement: Notice feeds ingest within a byte limit
The JSON and RSS/Atom feed collectors SHALL fetch feeds via `public_api_client` within a configured byte limit (refusing redirects and oversized responses), pass only raw bytes to `feedparser.parse` for RSS/Atom, and upsert each item as a `PageText` through `ResearchStore.upsert`.

#### Scenario: JSON and RSS feed items upsert with ADR 0066 payload and expiry
- **WHEN** JSON and RSS/Atom feeds return valid items
- **THEN** each item is stored in `ResearchStore` with the six ADR 0066 payload fields, `question` set to the source `id`, and expiry equal to fetch time plus 30 days

#### Scenario: Feed response exceeding byte cap is rejected
- **WHEN** a feed response exceeds `DEFAULT_RESEARCH_INGEST_MAX_BYTES`
- **THEN** reading fails before full buffering and no points are upserted for that response
