# Design

## Context

See `proposal.md` - Why. The rule `RoadmapToolErrorsRise` reads `devops_cli_roadmap_tool_calls_total` only (`k8s/devops/monitoring/prometheus-rules-values.yaml:575-598`). `_ToolMetrics.on_finished` counts a call of the persistent `shell` tool from its `CommandFinishedEvent` and, in the same step, emits `devops_cli_roadmap_shell_calls_total` with the `command_class` of the call (`src/devops_cli/roadmap/tool_metrics.py:280-295`). `command_class()` returns the first word of the command, after `redact_text`, when it is in `SHELL_COMMAND_CLASSES`, else `other` (`src/devops_cli/roadmap/tool_metrics.py:97-107`). `emit_tool_call` builds the five labels of the tool counter (`src/devops_cli/roadmap/tool_metrics.py:403-422`).

## Goals / Non-Goals

**Goals:**

- The tool counter names the command class of a `shell` call, so the alert can select one class.
- The alert leaves out the `exit_nonzero` errors of `command_class="pytest"` in the error count and in the 7-day baseline, and keeps every other error.
- The counts of the failed `shell` calls of the row `implement` by command class are in the pull request body.

**Non-Goals:**

- Fix a cause of the failed `shell` commands. The counts are read first; a cause other than a normal failed test run is a new issue.
- Change the threshold, the 10-error floor, the 0.05 ratio floor, the 50-call floor or the 1-hour wait of the alert.
- Add a command class to a tool other than the persistent `shell` tool, such as `run_command`.
- Record a command, its argument or its output in a metric, a span or a log line.

## Decisions

### D1: The tool counter carries `command_class` on a `shell` call

`emit_tool_call` takes the optional argument `command_class: str | None = None`, and adds the label `command_class` only when the argument is not None. `_ToolMetrics.count` takes the class and gives it to `emit_tool_call`. `on_finished` gives `self.classes.get(tool_call_id, _OTHER_CLASS)`, which is the value that the shell counter of the same call carries. `count_raised` gives the class of `self.classes` when the tool is the persistent `shell` tool, else None. A call of another tool keeps the five labels.

The description of `ROADMAP_TOOL_CALLS_TOTAL` in `src/devops_cli/telemetry/instruments.py` names the new label, and `docs/TELEMETRY.md:209` holds the same text.

### D2: The alert leaves out the pytest `exit_nonzero` series with `unless`

Each of the four error terms of the rule (`k8s/devops/monitoring/prometheus-rules-values.yaml:578,581,585,588`) becomes:

```promql
sum by (row, tool) (
  increase(devops_cli_roadmap_tool_calls_total{job=~"roadmap-service|roadmap-.+", outcome=~"error|refused"}[24h])
  unless
  increase(devops_cli_roadmap_tool_calls_total{job=~"roadmap-service|roadmap-.+", error_class="exit_nonzero", command_class="pytest"}[24h])
)
```

The term of the 7-day baseline uses `[7d] offset 1d` in both `increase()` calls. `unless` matches on the full label set: the left series of a `pytest` `exit_nonzero` call has the labels of the right series and is dropped. A `timeout` of `pytest` has `error_class="timeout"` and is kept, a `make` `exit_nonzero` has `command_class="make"` and is kept, and a series of another tool has no `command_class` label, which PromQL reads as an empty value, so it is kept. The denominator of each ratio stays as it is: a `pytest` call is a call.

### D3: The counts by command class come from the shell counter

The query of task 1.1 is `sum by (command_class) (increase(devops_cli_roadmap_shell_calls_total{row="implement", error_class="exit_nonzero"}[24h]))`, run with `uv run devops prometheus query`. The counter holds `row`, `toolset`, `command_class` and `error_class` and no `tool` label (`docs/TELEMETRY.md:216`), so the query needs no `tool` matcher. The pull request body records the counts of each class and the counts of `error_class="timeout"`.

### D4: The documents

`docs/CLUSTER.md:203` is the row of the alert in the alerting table. It gains the sentence that the rule leaves out the `exit_nonzero` errors of `pytest`, and that a `timeout` and every other command class still count. `docs/TELEMETRY.md:209` is the row of `devops_cli_roadmap_tool_calls_total`. It names the label `command_class` of a `shell` call.

## Rejected alternatives

- **Join the shell counter into the alert with `label_replace` and a subtraction.** The shell counter has no `tool` label and three values of `error_class` (`src/devops_cli/roadmap/tool_metrics.py:286-295`), and the rule has three error terms (`k8s/devops/monitoring/prometheus-rules-values.yaml:578-592`). A subtraction drops a label set that one side does not have, so each term needs `label_replace(<sum>, "tool", "shell", "", "")` and a fallback for a row with no pytest error. The `unless` of D2 is one matcher on one metric.
- **Keep the labels of the tool counter as they are, because #10594 (closed, merged in #10596) rejected the label with the reason that every other tool would add a series with an empty class.** A Prometheus series with an empty label value is the same series as a series without the label: `promtool` 3.17.0 evaluates the rule of D2 the same for a `read_file` series with `command_class=""` and without it. D1 also adds the label to a `shell` call only, so a series of another tool changes nothing.
- **Leave out every `exit_nonzero` error of `shell`.** The issue reports about 80 `exit_nonzero` errors of the row `implement`. A failed `make`, `git` or `uv` command is a real fault of the job, and the alert would not see it again.
- **Change the threshold or the floors of the alert.** The floors hold for small samples (`docs/CLUSTER.md:203`). A change of the threshold also hides the `timeout` errors of the issue data, which are a fault of the job and not a test result.
- **Read the failed commands from the Job logs or the traces.** The issue comment of 2026-12-18 18:08 UTC shows that the Loki line `roadmap job result` holds counts only, and that the Tempo span `execute_tool shell` holds no command attribute; `src/devops_cli/roadmap/tool_metrics.py:339` sets only `shell.command_class`. A command in a log line also breaks `SECURITY.md` rule 10.

## Risks / Trade-offs

- **Cardinality.** The series of the tool `shell` take at most 31 values of `command_class`: the 30 words of `SHELL_COMMAND_CLASSES` and `other`. The counter `devops_cli_roadmap_shell_calls_total` already carries that cardinality (`docs/TELEMETRY.md:216`). The zero sample that `start_run` emits for the `shell` tool carries no `command_class` and stays at 0, and the error terms of the alert select `outcome=~"error|refused"` only.
- **The ratio floor.** After the exclusion, the row `implement` fires only when the errors that are not `pytest` `exit_nonzero` pass 5% of the calls of 24 hours. With the 1265 calls of the issue data that needs about 63 such errors, and the about 10 `timeout` errors of the issue data are 0.8%. The alert then stays quiet, as the issue asks.
- **The query of task 1.1 needs the counter.** `devops_cli_roadmap_shell_calls_total` is in release 0.378.0 (`git tag --contains 51970dfdb`). A cluster that runs no release with that counter answers the query with an empty result, and the pull request body says so.
- **The rule repeats the `unless` term.** The expression is longer than today. A recording rule would shorten it, but it adds a series and a rule to keep, and the group `roadmap-service-tools` holds alert rules only (`k8s/devops/monitoring/prometheus-rules-values.yaml:556-598`).

## Open Questions

- The counts by command class are not known at plan time: this checkout holds no cluster credential. If the query of task 1.1 shows that a command class other than `pytest` causes most of the `exit_nonzero` errors, the cause is a new issue, and this change does not fix it.
