# Spec Delta

## ADDED Requirements

### Requirement: The rate limiter sends four rate-limit gauges
The rate limiter SHALL send four gauges with the label `resource` only: `devops_cli_github_rate_limit_limit` (`1`), `devops_cli_github_rate_limit_remaining` (`1`), `devops_cli_github_rate_limit_used` (`1`), and `devops_cli_github_rate_limit_reset_seconds` (`s`).

#### Scenario: A refresh sends the four gauges
- **WHEN** `gh api rate_limit` answers with the quotas of `core` and `graphql`
- **THEN** the collector receives each of the four gauges for `core` and for `graphql`, with the values of the answer

## REMOVED Requirements

### Requirement: Declared rate-limit gauge instruments
**Reason**: The scenario reads the declaration of the gauges: the kind, the unit and the label names. The new scenario reads the samples.
**Migration**: The requirement "The rate limiter sends four rate-limit gauges" holds the behavior that stays.

### Requirement: Cluster documentation names the requests that count as other
**Reason**: The test looked for one sentence and a list of command names in a paragraph of `docs/CLUSTER.md`. It read no code, so a command that enters or leaves the group `other` did not make it fail.
**Migration**: The requirement "Each pod command that sends GitHub requests enters a scope" holds the behavior. The table of `tests/k8s/test_pod_command_request_scope.py` names each command of a pod with no scope and its reason.
