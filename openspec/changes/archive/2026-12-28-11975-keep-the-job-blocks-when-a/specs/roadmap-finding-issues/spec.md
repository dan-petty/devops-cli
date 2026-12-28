# Spec Delta

## ADDED Requirements

### Requirement: A finding edit keeps the job record and job blocks
When the finding reconciliation confirms a body edit for a changed finding, the issue SHALL keep its job record, its refine section and its alternatives block.

#### Scenario: A changed finding on an issue with job blocks
- **WHEN** an open finding issue holds a record block with a verdict, a refine section and an alternatives block, and the finding reconciliation confirms an edit for a changed finding
- **THEN** the resulting body holds the record block, the refine section and the alternatives block, and the store records one body write

### Requirement: Finding text sits between markers
The finding body SHALL wrap the finding text, including its hidden fingerprint marker, between a finding start marker and a finding end marker, so an edit replaces only that text and keeps the job blocks after the end marker.

#### Scenario: A finding body edit keeps job blocks after the finding text
- **WHEN** an open finding issue has job blocks after its finding text and the findings change
- **THEN** the new body holds the same job blocks and the finding text sits between the finding start marker and the finding end marker

### Requirement: A clean finding run keeps text written after the search
A clean finding run SHALL rewrite only the miss count of the hidden finding marker in the current issue body and SHALL keep body text that a job added after the search hit was read.

#### Scenario: A clean run with a stale search hit
- **WHEN** the search hit body has no alternatives block but the current issue body has an alternatives block, and the finding reconciliation confirms a clean-run edit
- **THEN** the new body differs from the current body only in the marker miss count and still holds the alternatives block

### Requirement: Finding-issue body edits go through the roadmap store
The finding-issue writer SHALL write body edits through the roadmap store, which keeps the record block and takes the record lock, and SHALL NOT send them through the GitHub client body update.

#### Scenario: A confirmed finding edit
- **WHEN** the finding reconciliation confirms a changed finding or a clean-run miss edit
- **THEN** the store records one `write_issue_body` call for the issue and the fake GitHub client records no `update_issue_body` call
