# Correct the help counter and step seconds descriptions

## Why

Closes #8944. Two metric descriptions disagree with the code, and `devops docs generate` writes both into `docs/TELEMETRY.md`. The help counter text says that it counts each help request, also `--help` of a group and a missing command, but the code counts only the help of a leaf command: `UsageTaggedGroup.format_help` records nothing on purpose, to keep group help free of the OpenTelemetry start-up (#5450), and a group with no command shows group help. The text of `devops_cli_roadmap_step_seconds` names the stage and implement rows only, but the intake row has sent six steps since #7595, so the maximum is 18 series for each repository, not 6. `docs/CLUSTER.md` also names a stage step `plan`, which no caller sends.

## What Changes

- The description of `devops_cli_help_requests_total` and its note in the generator say that the counter counts the help of a leaf command, that group help does not count, and name #5450. "Missing command" goes.
- The description of `devops_cli_roadmap_step_seconds` names the intake row with `read`, `parse`, `embed`, `neighbour`, `model` and `write`, and gives 18 series (4, 2 and 12). The docstring of `step_metrics.py` names the intake row, and `docs/CLUSTER.md` names the stage steps `select` and `apply`.
- `docs/TELEMETRY.md` is regenerated. A test shows that `devops gh -h` with an agent marker adds no point to the counter.
- The requirement "Help requests are counted" of `command-telemetry` says leaf help only.

## Capabilities

- `command-telemetry`: the counter counts leaf help only.

## Impact

Text only. What the code counts does not change. The pull request touches `src/devops_cli/`, so the title type is `fix`.

## Feasibility

`uv run devops prometheus query` on 2026-12-06 found only leaf paths in `devops_cli_help_requests_total` and the intake steps next to `select`, `apply` and `publish` in the step metric, as the issue records. `uv run devops docs check` passes after `docs generate`.

## Existing Tool Considered

`devops docs generate` writes `docs/TELEMETRY.md` from the registry and the generator, and the hook `docs-check` fails a stale page. No new tool is added. Counting group help was rejected: it puts the SDK start-up back on each group help, which #5450 removed on purpose.
