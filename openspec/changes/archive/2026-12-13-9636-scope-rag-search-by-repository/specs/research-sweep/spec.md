## ADDED Requirements

### Requirement: The sweep corpus logs a failed RAG search and answers no hit
The code search of the sweep corpus SHALL log a failed RAG search at the warning level, with the error. It SHALL answer no hit, and a failed search SHALL NOT stop the sweep.

#### Scenario: The index is missing
- **WHEN** the code search of the sweep corpus runs on a store with no `devops_rag`
- **THEN** it returns no hit, and the log holds a warning at the warning level that names the missing collection

#### Scenario: Qdrant fails the search
- **WHEN** Qdrant fails the search of a collection that exists
- **THEN** the code search returns no hit, and the log holds a warning at the warning level that names the error
