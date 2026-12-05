## ADDED Requirements

### Requirement: No second write after an open fence
The onboard job SHALL close an open fence in the rendered report before it compares the report with the text of the issue.

#### Scenario: Open fence with a record
- **WHEN** The rendered report leaves a fenced code block open and the issue body holds a record.
- **THEN** A second round with the same report sends no `PATCH` request to the issue.

### Requirement: A record mark set after the listing survives
The onboard job MUST keep a record mark that another writer sets after the listing and before the write.

#### Scenario: Mark set between the listing and the write
- **WHEN** Another writer adds a record mark to the issue after `_find_open_onboarding_issue` lists it and before the job writes a changed report.
- **THEN** The body of the `PATCH` request holds the mark.

### Requirement: Person text below the report survives a changed report
The onboard job MUST keep the text after the end marker of its report.

#### Scenario: Person line between the report and the first job block
- **WHEN** The issue body holds the previous report, its end marker, a person line and a job block, and the next round renders a changed report.
- **THEN** The body of the `PATCH` request holds the person line between the new report and the job block.

### Requirement: An open issue without the end marker migrates
The onboard job SHALL add the end marker to an open issue that has none.

#### Scenario: Migration of an open issue
- **WHEN** The issue body holds the report and a job block and no end marker, and the job writes a changed report.
- **THEN** The body of the `PATCH` request holds the end marker after the report.
