# rag-lookup-pause Specification

## Purpose
The pause of the RAG lookups of a review, chat or analysis run: how transient failures in a row pause the lookups, and how a probe after the pause resumes them or pauses them again.

## Requirements

### Requirement: Three transient failures in a row pause RAG lookups
After `CONST_RAG_CIRCUIT_BREAKER_FAILURES` (3) transient failures in a row, the RAG lookups SHALL pause for `CONST_RAG_CIRCUIT_BREAKER_PAUSE_SECONDS` (60 s), and a warning SHALL give the pause, the number of failures and the error of the failure that started the pause. A lookup in the pause SHALL return no context and SHALL send no request. A transient error, such as a 429 reply, SHALL NOT stop RAG for the run.

#### Scenario: Lookups in the pause send no request
- **WHEN** three lookups time out, and two lookups come 15 s and 30 s later
- **THEN** the two lookups return no context and send no request

### Requirement: A probe after the pause resumes the lookups
The first lookup after the pause SHALL be a probe. A probe that succeeds SHALL resume the lookups. A probe that fails SHALL pause the lookups for 60 s more, with one more warning.

#### Scenario: A probe that succeeds
- **WHEN** the pause has passed and the embedding model answers
- **THEN** the probe and the next lookup return context

#### Scenario: A probe that fails
- **WHEN** three lookups time out, and 60 s later the probe times out too
- **THEN** a lookup 59 s after the failed probe sends no request, the probe 60 s after the failed probe and the next lookup return context, and the two warnings are `RAG lookups paused for 60s after 3 failures: Timeout embedding query 3.` and `RAG lookups paused for 60s after 3 failures: Timeout embedding probe 1.`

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

### Requirement: A missing index and another failed lookup warn apart
The investigator SHALL warn once for each process of a missing index, and the warning SHALL hold the whole text of the error. A failed lookup of another kind SHALL warn once for each process too, apart from the warning of a missing index. So the first failure of one kind never hides the warning of the other kind, in either order.

#### Scenario: A failed lookup, then a missing index
- **WHEN** a lookup fails with a `ValueError`, and the next lookup finds a missing index
- **THEN** the log holds two warnings: the first holds the text of the `ValueError`, and the second holds the whole text of the missing-index error, which names `devops ai rag index` and ends with the hint to read the setting `qdrant.url`

#### Scenario: A missing index, then a failed lookup
- **WHEN** a lookup finds a missing index, and two lookups after the pause time fail with a `ValueError`
- **THEN** the log holds one warning for the missing index and one warning for the `ValueError`, and the second failure of the `ValueError` is logged at debug level

#### Scenario: The warning holds the whole text of the error
- **WHEN** two lookups find a missing index, the second one after the pause time
- **THEN** the log holds one warning that holds the whole text of the missing-index error, with no cut before the hint to read the setting `qdrant.url`
