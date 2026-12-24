## ADDED Requirements

### Requirement: A large comparison set does not block a deferred part
Refine SHALL complete and file a deferred part through intake when the comparison set has more than 10,000 texts and the embedding gateway permits 120 requests each minute. The intake embed call SHALL return one vector for each text within the job deadline when the gateway answers HTTP 429 with or without a `Retry-After` header, and refine SHALL file the part and link it from the item.

#### Scenario: 10,500-text comparison set with a gateway rate limit
- **WHEN** a refine job with `--confirm` refines an item with one deferred part, the comparison set has 10,500 texts, and a fake gateway answers HTTP 429 without a `Retry-After` header after 120 requests in each 60 s window and HTTP 200 otherwise
- **THEN** the embed call returns one vector for each text, refine files the deferred issue, and the item records the new issue under `### Moved to new items`
