## ADDED Requirements

### Requirement: The brain role gives the whole answer of a command
The output bound of the brain role SHALL be 1,310,720 characters, which is above a search with 10 records of the largest entry. The endpoint SHALL set it for its own tool calls only. No argument, header or setting SHALL change it.

#### Scenario: The longest answer of each read
- **WHEN** a test gives the endpoint a search with 10 records of the largest entry, one such entry, a page of 200 rows and a digest of 8,000 characters
- **THEN** the client command gives each answer as the command of the server printed it
