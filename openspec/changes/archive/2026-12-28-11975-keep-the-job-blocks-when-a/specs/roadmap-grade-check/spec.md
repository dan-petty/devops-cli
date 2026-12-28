# Spec Delta

## ADDED Requirements

### Requirement: A grade-check edit keeps the job record and job blocks
When grade-check confirms a body edit, the issue SHALL keep its job record, its refine section and its alternatives block.

#### Scenario: A grade-check run on an issue with job blocks
- **WHEN** an open grade-check issue holds a record block, a refine section and an alternatives block, and the grade-check step confirms an edit
- **THEN** the resulting body holds the record block, the refine section and the alternatives block, and the store records one body write

### Requirement: Grade-check text sits between markers
The grade-check body SHALL wrap its grade marker, measures and failure classes between a grade-check start marker and a grade-check end marker, so an edit replaces only that text and keeps the job blocks after the end marker.

#### Scenario: A grade-check edit keeps job blocks after the grade text
- **WHEN** an open grade-check issue has job blocks after its grade text, and the held grade or the top failure classes change
- **THEN** the new body holds the same job blocks and the grade text sits between the grade-check start marker and the grade-check end marker

### Requirement: Grade-check body edits go through the roadmap store
The grade-check writer SHALL write body edits through the roadmap store, which keeps the record block and takes the record lock, and SHALL NOT send them through the GitHub client body update.

#### Scenario: A confirmed grade-check edit
- **WHEN** the grade-check step confirms an edit of an open issue
- **THEN** the store records one `write_issue_body` call for the issue and the fake GitHub client records no `update_issue_body` call
