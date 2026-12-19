# Proposal: #10633

## Why
A command that a pod of the Service runs, such as `repos onboard` in the project-review job, recorded `caller="person"` in `devops_cli_command_total`. `usage_caller()` had no value for the Service, so rates by caller counted Service work as work of a person. Prometheus shows `caller="person"` for each Service job, for example `devops-cli-project-review`.

## What Changes
`usage_caller()` returns `service` when `KUBERNETES_SERVICE_HOST` is set. An MCP call and an agent marker keep their value, and `service` comes before `ci` and `person`. A child process inherits the variable, so it records the same caller as its parent. `UsageCaller`, `CallerFilter`, the help text and the generated documents name the new value.

## Capabilities
Modified: `command-telemetry` (the caller of a command and of a usage error).

## Impact
New label value `service` on `devops_cli_command_total`, `devops_cli_usage_error_total`, `devops_cli_help_requests_total` and `devops_cli_subcommand_duration_seconds`. Series of Service jobs move from `person` to `service`. No new label, so the series budget does not change.

## Feasibility
The code of `_caller` in `src/devops_cli/telemetry/usage_errors.py` read no cluster marker. `runs_in_cluster()` in `src/devops_cli/core/caller.py` already reads `KUBERNETES_SERVICE_HOST`.

## Existing Tool Considered
`detect_agent` reads only agent markers, so it cannot name a Service pod. The existing `runs_in_cluster()` covers the need.
