## ADDED Requirements

### Requirement: A search with a failed tier counts as degraded
The endpoint SHALL count a search as `degraded` when the brain index answered and `unavailable` names a tier. It SHALL count a search as `ok` when no tier failed, also when the docs tier is off.

#### Scenario: The docs tier fails
- **WHEN** a client calls `brain_search` while the embedding endpoint answers 401, Qdrant answers 403, or Qdrant is down
- **THEN** the outcome is `degraded`, and the answer has `docs` in `unavailable`

#### Scenario: The docs tier is off
- **WHEN** a client calls `brain_search` while `ai.rag.enabled` is false
- **THEN** the outcome is `ok`
