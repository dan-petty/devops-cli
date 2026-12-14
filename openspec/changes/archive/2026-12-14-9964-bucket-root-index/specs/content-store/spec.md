## MODIFIED Requirements

### Requirement: Kind index pages
`publish` and `sync` MUST write `index.html` and `index.json` at the kind root from ListObjectsV2 plus the keys that the command just wrote, and MUST also write `index.html` and `index.json` at the bucket root listing each populated content kind of that bucket.

#### Scenario: New window appears in index
- **WHEN** A test publishes a new review window through the in-memory store fake whose ListObjectsV2 answer omits the new key.
- **THEN** Both kind index objects contain the new key, both bucket-root index objects list `review-window` at `windows/`, and the command exits 0.
