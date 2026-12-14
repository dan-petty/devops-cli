# roadmap-project-review Specification

## ADDED Requirements

### Requirement: The self-improvement section reads the kept snapshots
The self-improvement section SHALL read the listing snapshot from the roadmap state directory: the snapshot of the review, else the snapshot of intake.

#### Scenario: The dispatch kept a snapshot
- **WHEN** a test keeps a snapshot in the review store at its default place, with an absolute data directory, and runs a review with the self-improvement section
- **THEN** the section grades the jobs from that snapshot
