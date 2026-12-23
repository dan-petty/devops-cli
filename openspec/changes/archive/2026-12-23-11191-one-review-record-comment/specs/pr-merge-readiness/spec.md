## MODIFIED Requirements

### Requirement: lenses-line-printed
The merge check SHALL print one line that starts with `lenses:` after its criterion lines. The line lists each clean lens of the head commit with the number of its clean records, sorted by the name of the lens, or `none` when the head commit has no clean record.

#### Scenario: lenses line format
- **WHEN** the head commit has one clean record of the lens `devsecops`, one `defects` record of the lens `devsecops` from another login, and one clean record of the lens `qa`
- **THEN** `devops pr merge-check` prints the line `lenses: devsecops=1 qa=1`
