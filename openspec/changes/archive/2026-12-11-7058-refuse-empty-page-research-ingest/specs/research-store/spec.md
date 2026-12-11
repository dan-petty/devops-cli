## ADDED Requirements

### Requirement: Refuse a page with no text
Upsert SHALL refuse a `PageText` whose `text` is empty or holds only whitespace, before any write, and the error MUST name the field `text` and write no point.

#### Scenario: A page with empty text or only whitespace
- **WHEN** `ResearchStore.upsert` receives a `PageText` with empty `text` or whitespace-only `text`
- **THEN** each call raises `ValidationError` with `field == "text"`, the research collection holds no point, and Qdrant receives no `upsert_points` or `set_payload` call
