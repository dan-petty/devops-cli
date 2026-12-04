## ADDED Requirements

### Requirement: The job holds an item that intake flagged as fixed before
The stage job SHALL leave out an item whose flag `intake.duplicate_of` is younger than 7 days, with the reason kind `flagged`. A person who names the item SHALL overrule the hold.

#### Scenario: The hold of 7 days
- **WHEN** an item holds a flag of 6 days 23 hours, and a flag of 7 days
- **THEN** the job leaves out the first item as `flagged` and stages the second
