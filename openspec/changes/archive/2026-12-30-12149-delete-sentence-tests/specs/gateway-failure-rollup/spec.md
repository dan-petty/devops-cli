# Spec Delta

## RENAMED Requirements

- FROM: `### Requirement: Empty split guard and runbook`
- TO: `### Requirement: Empty split guard`

## MODIFIED Requirements

### Requirement: Empty split guard
When total failures for the day are positive and the split query returns no series, `devops ai gateway rollup` MUST exit non-zero, name `--model-label` and `--error-label`, and issue no store write.

#### Scenario: Positive total failures with empty split stops without writing
- **WHEN** `devops ai gateway rollup` runs for a day with total failures greater than zero and no split series
- **THEN** the command exits non-zero, names `--model-label` and `--error-label`, and issues no PutObject call
