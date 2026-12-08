# Delta Specification: content-store

## ADDED Requirements

### Requirement: Project review content kinds, UTF-8 text content types, and request timeouts
`CONTENT_KINDS` SHALL include `project-review`, `project-review-private`, `project-review-version`, and `project-review-version-private`, `guess_content_type` SHALL append `; charset=utf-8` to `text/*` MIME types, and `BotoStoreClient` SHALL enforce `store.request_timeout_seconds` on connect and read operations.

#### Scenario: Kinds, charset, and hung S3 timeout
- **WHEN** Tests inspect `CONTENT_KINDS`, call `guess_content_type`, and point `publish_review` with `store.request_timeout_seconds=1.0` at a hung loopback socket
- **THEN** All four kinds map cleanly, `index.html` yields `text/html; charset=utf-8`, and the hung socket raises `StoreError` well under 30 seconds
