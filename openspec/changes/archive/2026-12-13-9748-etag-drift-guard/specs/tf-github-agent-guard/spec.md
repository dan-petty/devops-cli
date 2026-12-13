## ADDED Requirements

### Requirement: Converge drift check counts drift by the rule of tf drift
The drift check of `devops tf converge` after the apply SHALL use the exit-code rule of `devops tf drift` (`drift_exit_code`). It SHALL stop on a plan error, a failed or unknown check, a counted `resource_drift` entry or an output change that is not `no-op`. It SHALL NOT stop on an ignored `resource_drift` entry or on the exit code `2` of `tofu plan` alone. It SHALL print each ignored entry, and its error SHALL name the changed attributes of each counted entry.

#### Scenario: Only etag changed after the apply
- **WHEN** the refresh plan of the drift check exits `2`. Its saved plan holds only `github_repository_ruleset` entries of `registry.opentofu.org/integrations/github` whose only changed attribute is `etag`
- **THEN** the run applies the plan and finishes with no error

#### Scenario: A counted entry after the apply
- **WHEN** the saved plan of the drift check holds a `github_repository_ruleset` entry whose `etag` and `enforcement` changed
- **THEN** the run stops at step `drift`, and the error names `enforcement`

#### Scenario: An output change after the apply
- **WHEN** the saved plan of the drift check holds an `etag`-only entry of integrations/github and an output change `ids` with the action `update`
- **THEN** the run stops at step `drift`, and the error names `ids`
