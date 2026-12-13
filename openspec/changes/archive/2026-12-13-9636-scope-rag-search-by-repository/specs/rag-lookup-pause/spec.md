## ADDED Requirements

### Requirement: A missing index does not pause the lookups
The investigator, `investigate_rag_context`, SHALL NOT count a lookup that finds a missing index toward the `CONST_RAG_CIRCUIT_BREAKER_FAILURES` failures in a row. It SHALL remember the missing index for `CONST_RAG_CIRCUIT_BREAKER_PAUSE_SECONDS`. A lookup in that time SHALL return no context and SHALL send no request. A lookup after that time SHALL ask the store again. The investigator SHALL warn once for each process, and the warning SHALL name `devops ai rag index`.

#### Scenario: Two lookups in the time that the investigator remembers
- **WHEN** `investigate_rag_context` runs twice within 60 s on a store with no `devops_rag`
- **THEN** both calls return None, the store gets one search request, and the log holds one warning that names `devops ai rag index`

#### Scenario: A missing index is no failure in a row
- **WHEN** three lookups find a missing index, each one after the pause time, and then a test builds `devops_rag`
- **THEN** no warning says that the lookups paused, and the next lookup returns context

#### Scenario: The index appears in the time that the investigator remembers
- **WHEN** a lookup finds a missing index, a test builds `devops_rag`, and a lookup runs after the pause time
- **THEN** that lookup asks the store and returns context
