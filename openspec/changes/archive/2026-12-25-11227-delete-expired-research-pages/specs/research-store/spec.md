## ADDED Requirements

### Requirement: The Service deletes the expired pages each day
The roadmap Service SHALL call `ResearchStore.expire` when it starts its rows and then every 24 hours, with a store that creates no collection. A Service with no `qdrant.url`, a preview Service and a Qdrant with no research collection SHALL get no delete.

#### Scenario: The Service starts with one expired page and one live page
- **WHEN** the Service starts its rows while the research collection holds one expired page and one live page
- **THEN** the collection holds only the live page

#### Scenario: One day passes
- **WHEN** 24 hours pass after a delete
- **THEN** the Service calls the delete again

#### Scenario: The research collection is absent
- **WHEN** the step runs against a Qdrant with no research collection
- **THEN** it sends no delete and creates no collection

### Requirement: An unavailable Qdrant stops no other work of the Service
When the daily delete fails, the Service SHALL log the error at ERROR with its trace, SHALL continue its other periodic work, and SHALL try the delete again after 24 hours.

#### Scenario: Qdrant does not answer
- **WHEN** Qdrant refuses each request of the daily delete
- **THEN** the log has one ERROR line for each run, the probe of the Job creates runs again after its hour, and no page changes
