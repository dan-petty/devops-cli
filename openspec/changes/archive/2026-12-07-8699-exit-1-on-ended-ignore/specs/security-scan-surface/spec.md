# Delta for security-scan-surface

## REMOVED Requirements

### Requirement: Ended entry is listed without a failing status
**Reason:** Replaced by failing exit status `1` when an ignore entry has already ended (#8699).

## ADDED Requirements

### Requirement: Ended entry is listed with a failing status
`devops scan report` SHALL list any active scanner ignore entry whose expiry date has passed (`days_left < 0`) or falls within 1 UTC day and SHALL exit `1`, while entries 2 or more UTC days away SHALL exit `0`.

#### Scenario: An entry ended yesterday exits 1
- **WHEN** `evaluate_ignore_expiry` runs with scanner `trivy` on a directory holding `.trivyignore.yaml` with `expired_at` set to 1 UTC day before today
- **THEN** `evaluate_ignore_expiry` returns a line with the finding ID and end date and exit status `1`

#### Scenario: An entry ending in 2 days exits 0
- **WHEN** `evaluate_ignore_expiry` runs with `expired_at` set to 2 UTC days from today
- **THEN** `evaluate_ignore_expiry` lists the entry and returns exit status `0`
