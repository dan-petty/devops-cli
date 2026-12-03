## MODIFIED Requirements

### Requirement: The policy names the judge and the time
`SECURITY.md` SHALL name who judges a new `Trivy-config` alert, the time in which it happens, the REST call `PATCH /repos/{owner}/{repo}/code-scanning/alerts/{alert_number}` to dismiss an alert, the reasons and the limits of a dismissal by an agent, and the ignore file with its reason and expiry fields, with no `trivy-config-alerts.yml` workflow reference.

#### Scenario: The Trivy-config rule in the policy
- **WHEN** a test reads the `Trivy-config` rule of `SECURITY.md`
- **THEN** the rule names an agent as the judge of a CRITICAL alert within 24 hours and of each other severity within 14 days, and the owner as the one who accepts the risk of a CRITICAL alert, a `won't fix` dismissal and each risk past 14 days. It allows a dismissal of any severity only as `false positive` with evidence, `used in tests` only for MEDIUM or LOW, a review by a second agent before the dismissal of a HIGH or CRITICAL alert, and at most 10 dismissals in a run. It names `PATCH /repos/{owner}/{repo}/code-scanning/alerts/{alert_number}`, and `.trivyignore.yaml` with `statement` and `expired_at`, and holds no `trivy-config-alerts.yml`
