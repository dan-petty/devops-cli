## ADDED Requirements

### Requirement: A cut answer of the brain endpoint is an error
The client SHALL exit 1 with the cause when an answer names dropped records in `_meta.dropped`, and when it is a text and no JSON. It SHALL print no part of the answer. The error SHALL open no breaker, and no local answer SHALL replace the cut one.

#### Scenario: An endpoint of an older release
- **WHEN** a test gives the endpoint a bound of 4,000 characters and runs `search`, `show`, `list` and `digest` with their longest answer
- **THEN** each command exits 1, says that the answer is not complete, and prints nothing on standard output

#### Scenario: The next call after a cut answer
- **WHEN** a test gets a cut answer and then asks for a short one
- **THEN** the first call is counted as `error`, and the second call reaches the endpoint
