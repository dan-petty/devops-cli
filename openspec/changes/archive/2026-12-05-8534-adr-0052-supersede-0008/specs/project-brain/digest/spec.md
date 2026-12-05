## MODIFIED Requirements

### Requirement: The digest holds the ADR status of a tool
The digest SHALL hold, for the tool of each near item, the number of each ADR in force that the check reads and that rejects the tool under a rejected option.

#### Scenario: A tool that an ADR rejects
- **WHEN** the fixture brain names Temporal and Argo Workflows, and a fixture ADR 9001 in force rejects Temporal under a rejected option and chooses Argo Workflows
- **THEN** the digest holds Temporal with ADR 9001, and Argo Workflows with no ADR
