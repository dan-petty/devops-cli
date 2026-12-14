## MODIFIED Requirements

### Requirement: The limits of a fix Job nest under the cap
The deadline of a fix Job SHALL be `roadmap.implement.step_time_limit_seconds` plus 1800 s, and `prepare_round` SHALL write `ends` so the agent phase enforces that limit across turns, hook install, and hook runs with class `timeout`. The Service SHALL refuse to build the Job when the order request < command < step < deadline <= 14400 s breaks, or when the deadline is less than 300 s above the step.

#### Scenario: The defaults and the cluster values nest
- **WHEN** the deadline is computed from the code defaults or from the values of `k8s/devops/configmap.yaml`
- **THEN** request < command < step < deadline <= 14400, and the deadline is at least 300 s above the step

#### Scenario: A deadline above the cap is refused
- **WHEN** the step limit gives a deadline above 14400 s, or the command limit is not below the step limit
- **THEN** the Service raises a configuration error that names the setting

#### Scenario: Fix-checks agent stops at its step end time
- **WHEN** a fix-checks agent phase runs past `ends` before hook install, during a hook command, or during a model turn
- **THEN** it stops with class `timeout` and writes result `failed`
