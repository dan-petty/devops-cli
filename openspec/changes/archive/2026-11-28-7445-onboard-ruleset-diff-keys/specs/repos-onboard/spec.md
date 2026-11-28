## ADDED Requirements

### Requirement: Row 10 names each differing ruleset key and rule type
When a ruleset differs from the live ruleset, row 10 SHALL report each differing top-level key and each added, modified, or removed rule type in both `--plan` and `--confirm` outputs, and SHALL report `required checks` only when the required checks differ or checks are dropped.

#### Scenario: Baseline adds code_scanning and code_quality while checks match
- **WHEN** the live `main` ruleset matches `required_status_checks` but lacks `code_scanning` and `code_quality`
- **THEN** row 10 change lines in both `--plan` and `--confirm` name `code_scanning` and `code_quality` and do not include `required checks`

#### Scenario: Non-rule key and required checks both differ
- **WHEN** the live ruleset differs on `enforcement` as well as required checks
- **THEN** row 10 change lines include both the `enforcement` difference and the updated `required checks` list
