# Proposal: #10594

## Why

The alert `RoadmapToolErrorsRise` fires for the tool `shell` in the row `implement` (#10575), and no data names the failed command. `devops_cli_roadmap_tool_calls_total` has the labels `row`, `tool`, `toolset`, `outcome` and `error_class` (`src/devops_cli/telemetry/instruments.py:571`), and the spans `execute_tool shell` hold no command. A person cannot tell a real fault from a normal failed test run.

## What Changes

- Add `command_class(command)` to `src/devops_cli/roadmap/tool_metrics.py`. It takes the first word of a shell command, passes it through `redact_text`, and returns it when it is in a fixed list, else `other`. It keeps no argument.
- Set the span attribute `shell.command_class` on the span of each `shell` tool call, and count each finished `shell` call in the new counter `devops_cli_roadmap_shell_calls_total` with the labels `row`, `toolset`, `command_class` and `error_class`. A separate counter keeps the labels of `devops_cli_roadmap_tool_calls_total` as they are, so the other tools add no series.
- Document the counter in `docs/TELEMETRY.md`. This is an observable change (a metric and a span attribute), so the change has a spec delta.
- Fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-tool-errors`: the command class of each `shell` call.

## Impact

- Changed source: `src/devops_cli/roadmap/tool_metrics.py`, `src/devops_cli/telemetry/instruments.py`.
- Tests: `tests/roadmap/test_roadmap_tool_error_classes.py`, `tests/telemetry/test_telemetry_instruments.py`.
- Documents: `docs/TELEMETRY.md`.
- Series: at most 3 rows x toolsets x 31 classes x 3 error classes; no argument or output text is recorded.

## Feasibility

- `observe_tool_calls` already sees the arguments of each `shell` call in `_ToolMetrics.on_execute` (`src/devops_cli/roadmap/tool_metrics.py`, `args.get("mode")`) and the end of the call in `on_finished` (`CommandFinishedEvent`). The command is `args["command"]`, as the tests call it (`tool_call("shell", command="exit 2")`).
- `redact_text` is in `src/devops_cli/security/sanitizer.py:453`.

## Existing Tool Considered

The harness (`pydantic_ai_harness.shell`) and pydantic-ai instrumentation emit no command class, and OpenTelemetry has no semantic attribute for it. This change adds about 30 lines inside the existing hooks and reuses `redact_text`. Cost: about 20,000 tokens and 1 hour. Internal code deleted: none.
