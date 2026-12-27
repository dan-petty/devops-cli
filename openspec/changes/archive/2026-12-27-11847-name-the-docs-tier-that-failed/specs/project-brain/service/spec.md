## ADDED Requirements

### Requirement: A search names the docs tier only when it failed
A search SHALL name `docs` in `unavailable` when the docs tier is on and the embedding endpoint or Qdrant refuses or does not answer, or the store has no docs collection. It SHALL NOT name a docs tier that is off: `ai.rag.enabled` is false, or `qdrant.url` is not set. The checkout SHALL answer in both cases. A failure SHALL log one warning with the type of the error and its HTTP status, and SHALL log no text of the query.

#### Scenario: The embedding endpoint refuses the key
- **WHEN** the embedding endpoint answers 401 with the text of the query in its body
- **THEN** the answer has `docs` in `unavailable` and the hits of the index and of the checkout, the search asked for one embedding, and the warning has the status 401 and not the text

#### Scenario: Qdrant refuses, does not answer or has no collection
- **WHEN** Qdrant answers 403 for the docs collection, is down, or has no docs collection
- **THEN** the answer has `docs` in `unavailable` and the hits of the index and of the checkout, and the command exits 0

#### Scenario: The docs tier is off
- **WHEN** `ai.rag.enabled` is false, or `qdrant.url` is not set
- **THEN** the answer has no key `unavailable`, holds the hits of the checkout, and no warning is logged

### Requirement: The plain output of a search names each tier that failed
The plain output of the brain search command SHALL have one line with the names of the tiers in `unavailable`, for a local search and for an answer of the endpoint. It SHALL have no such line when `unavailable` is empty.

#### Scenario: Two tiers failed behind the endpoint
- **WHEN** the endpoint answers with `docs` and `entries` in `unavailable`
- **THEN** the output has the hits and one line that names `docs, entries`
