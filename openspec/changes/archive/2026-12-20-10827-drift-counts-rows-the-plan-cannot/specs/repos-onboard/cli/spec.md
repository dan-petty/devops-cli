# Spec Delta

## ADDED Requirements

### Requirement: Row 10 leaves out code scanning that the repository cannot have
When `GET /repos/<repo>/code-scanning/default-setup` answers HTTP 403 or 404, row 10 SHALL add no `code_scanning` rule of the baseline, SHALL report `code_scanning` as not available, and SHALL plan no change for that rule. When the probe answers HTTP 200, row 10 SHALL keep the baseline `code_scanning` rule.

#### Scenario: Private repository without code scanning
- **WHEN** the baseline ruleset holds a `code_scanning` rule, the live ruleset equals the rest of the baseline, the repository is private without GitHub Advanced Security, and the default setup probe answers 404
- **THEN** row 10 is `present`, its output names `code_scanning` as not available, its changes hold no `code_scanning` line, and the drift count is 0

#### Scenario: Private repository without code scanning that answers 403
- **WHEN** the baseline ruleset holds a `code_scanning` rule, the live ruleset equals the rest of the baseline, the repository is private without GitHub Advanced Security, and the default setup probe answers 403
- **THEN** row 10 is `present`, its output names `code_scanning` as not available, its changes hold no `code_scanning` line, and the drift count is 0

#### Scenario: Public repository with code scanning
- **WHEN** the baseline ruleset holds a `code_scanning` rule, the live ruleset lacks it, the repository is public, and the default setup probe answers 200
- **THEN** row 10 is `pending` and its changes name the `code_scanning` rule

#### Scenario: Private repository with GitHub Advanced Security
- **WHEN** the baseline ruleset holds a `code_scanning` rule, the live ruleset lacks it, the repository is private with GitHub Advanced Security, and the default setup probe answers 200
- **THEN** row 10 is `pending` and its changes name the `code_scanning` rule
