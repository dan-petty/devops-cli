## MODIFIED Requirements

### Requirement: Exit 2 on drift

`devops tf drift` SHALL exit `2` when the saved refresh-only plan holds a counted `resource_drift` entry or an `output_changes` entry with an action other than `no-op`. A plan error, a failed check or an unknown check gives exit `1` instead. The exit code `2` of `tofu plan` alone SHALL NOT give exit `2`. A change of an ignored attribute also makes `tofu plan -detailed-exitcode` exit `2`.

#### Scenario: Recorded replay with drift

- **WHEN** `tofu plan` returns exit code `2` and `tofu show -json <plan file>` reports a counted `resource_drift` entry
- **THEN** `devops tf drift` prints the drift report and exits `2`

#### Scenario: An output change

- **WHEN** `tofu plan` returns exit code `2` and `tofu show -json <plan file>` holds only an ignored `resource_drift` entry and an `output_changes` entry `vpc_id` with the action `update`
- **THEN** `devops tf drift` names `vpc_id` and exits `2`, and with `--json` the report holds `vpc_id` in `output_changes`

### Requirement: Exit 0 on a clean stack

`devops tf drift` SHALL exit `0` when all checks pass, each `resource_drift` entry is ignored, and no `output_changes` entry has an action other than `no-op`. This SHALL apply when `tofu plan` returns `0` and when it returns `2`.

#### Scenario: No drift

- **WHEN** `tofu plan` returns `0`, `checks` contains only `pass` entries, and resources match state
- **THEN** `devops tf drift` prints the in-sync message and exits `0`

#### Scenario: Only ignored drift

- **WHEN** `tofu plan` returns `2`, and `tofu show -json <plan file>` holds only 2 entries. One is an `etag`-only `resource_drift` entry of `registry.opentofu.org/integrations/github`. The other is an `output_changes` entry with the action `no-op`
- **THEN** `devops tf drift` lists the entry as ignored and exits `0`, in table output and in JSON output

#### Scenario: Plan exit 2 with no entry

- **WHEN** `tofu plan` returns `2` and `tofu show -json <plan file>` holds no `resource_drift` entry and no output change
- **THEN** `devops tf drift` prints the in-sync message and exits `0`

## ADDED Requirements

### Requirement: Exit 1 on a saved plan that is no JSON object

`read_plan_drift` SHALL return a plan error with `plan_returncode == 1` when `tofu show -json <plan file>` exits `0` and writes no JSON object. `devops tf drift` SHALL then exit `1`, because its exit code comes from the saved plan.

#### Scenario: The saved plan is no JSON object

- **WHEN** `tofu plan` returns `2` and `tofu show -json <plan file>` writes an empty output, `not json` or `[]`
- **THEN** `read_plan_drift` returns `plan_returncode == 1` and a `plan_error` that names JSON, and `devops tf drift` exits `1`
