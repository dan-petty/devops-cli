## ADDED Requirements

### Requirement: The session paces a GraphQL request by its operation
The GitHub session SHALL pace a GraphQL request as a read when the operation that its body names is a query, and as a write when that operation is a mutation. A body with no document, with a document that does not parse, or with more than one operation and no operation name SHALL count as a write. A read SHALL take no place in the write-request windows of the installation.

#### Scenario: A query and a mutation of the session
- **WHEN** a test sends a GraphQL query and a GraphQL mutation through the session
- **THEN** the limiter paces the query with `is_mutation` false and the mutation with `is_mutation` true

#### Scenario: A body that names no operation
- **WHEN** a test sends a GraphQL request whose document does not parse, or whose body has no document
- **THEN** the limiter paces the request with `is_mutation` true
