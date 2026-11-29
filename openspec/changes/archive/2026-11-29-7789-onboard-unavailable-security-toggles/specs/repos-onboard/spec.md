## ADDED Requirements

### Requirement: Unavailable security toggles report not available
Row 3 SHALL treat HTTP `403` and `404` responses on `empty_answer=False` toggles (`private_vulnerability_reporting` and `immutable_releases`) as `not available on this plan` instead of `pending` drift, while continuing to treat `404` on `vulnerability_alerts` (`empty_answer=True`) as disabled.

#### Scenario: Private vulnerability reporting returns 404 while other settings match
- **WHEN** the fake GitHub returns `404` for `private-vulnerability-reporting` and matching states for the other row 3 settings on an onboarded repository
- **THEN** row 3 is `present` with reason `not available on this plan: private_vulnerability_reporting`, sends no `PUT` to `private-vulnerability-reporting`, and the drift count is 0

#### Scenario: Vulnerability alerts returns 404 when disabled
- **WHEN** the fake GitHub returns `404` for `vulnerability-alerts` and `--plan` runs
- **THEN** row 3 is `pending` with change `vulnerability_alerts: true`
