# Design

## Context

See `proposal.md` for the motivation. The current tree records every non-zero exit as `status="error"` in two places: the sub-command histogram of `core/cli.py` and the command total of `main.py`. Click gives `main.py` only the exit code, because Typer 0.29.3 `typer.core._main` returns `e.exit_code` when `standalone_mode` is false. The SIGTERM handler in `telemetry/sigterm_export.py` records the status `terminated` with `command_labels()`, and the metric Resource keeps only the keys of `_METRIC_RESOURCE_KEYS`.

## Goals / Non-Goals

**Goals:**

- Record the status `verdict` for the two verdict commands, `devops pr monitor` (on every output format) and `devops pr checks`, and the status `usage` for a Typer usage error.
- Add the `caller` label to both command instruments and the `version` label to the command total only.
- Add `--allow-draft` to `devops pr monitor`.
- Keep the existing dashboard and alert queries unchanged.

**Non-Goals:**

- `devops pr check-readiness` and the `devops gh pr checks` pass-through keep the status `error` in this change. They hold 29 of the 503 errors of #9220, so the error share of the four commands falls from 45% to about 40% and not to 0. Issue #9658 holds their conversion.
- The `devops_cli.command_result` log record, the `cli.status` value `terminated` and the alert expression do not change. Only the status values of the two command metrics and the alert comment change.
- No new package, service or manifest is added.

## Decisions

### The verdict exit crosses the Click boundary in a `ContextVar`

Add `VerdictExit(typer.Exit)` to `src/devops_cli/core/cli.py`. `pr monitor` raises it for exit 1, 2 and 3 at each of its three exit sites (`_report_terminal_monitor_result`, `_handle_monitor_exit` and `_emit_structured_monitor_result`, the last for `--format json`, `yaml` and `markdown`), and `pr checks` for exit 1 and 8. `_execute_traced_cli_command` catches the exit before Typer does, records the histogram point and sets `COMMAND_STATUS`, a `ContextVar` in `core/cli.py`. `main._delegate` resets the variable before the command and reads it after `command.main` returns, so it records the same value on `devops_cli_command_total`. A usage error that Click raises before a command starts is caught in `_delegate` and records `usage` directly.

The status values are `ok`, `verdict`, `usage`, `error` and `terminated`. `_record_cli_success` sets `ok`. `_record_cli_failure` sets `verdict` for `VerdictExit`, `usage` for `typer.TyperException`, `ok` for exit 0 and `error` otherwise. `_delegate` uses the same value for `cli.status` and for `devops_cli_command_total`, so the binary mapping disappears from both files. The SIGTERM handler keeps `terminated`.

### The caller label is read once for each process

Add `caller_label()` to `src/devops_cli/telemetry/instruments.py`. It calls `usage_caller()` from `telemetry/usage_errors.py` and returns the value. A `functools.cache` keeps it for the process, because `usage_caller()` reads only the environment. `_subcommand_labels` in `core/cli.py` adds `caller` to the histogram labels, and `command_labels` in `sigterm_export.py` adds it to the command total labels, so a `terminated` point carries the same labels. A test that simulates two processes calls `caller_label.cache_clear()` between the two reads.

### The version label stays on the command total

`command_labels` adds `version` from `devops_cli.__version__`. `_METRIC_RESOURCE_KEYS` stays as it is, so the metric Resource holds no `service.version`. `k8s/devops/cronjob.yaml:84` sets one `service.instance.id` for the processes of a Job. Two Resources with different versions would write one Prometheus series for one instance, and the series would split. The `version` label on the point keeps the series apart without a Resource change.

### `--allow-draft` threads through the monitor

Add the option to `monitor_pr_command` with the existing `HELP.pr.readiness_allow_draft` text. The flag lifts only the draft gate. The review gate of the monitor stays, and `--require-reviews` is on by default, so an unreviewed draft still exits 2 with the blocker "requires review approval". A green draft here is a draft with approval, or a draft that runs with `--no-require-reviews`. The documents give the draft step as `devops pr monitor --allow-draft --no-require-reviews <pr_number>`. Pass it through `monitor_pr` to `get_pr_monitoring_status`, which passes `ReadinessOptions(allow_draft=...)` to `assess_merge_readiness`. The default stays `False`, so `pr monitor` still blocks a draft without the flag. The dry-run plan does not need the value, because draft handling is local.

### The instrument descriptions and the generated documents change in one step

Update the descriptions in `telemetry/instruments.py` and the prose in `src/devops_cli/docs/generator.py`, then run `uv run devops docs generate`. The command rewrites `docs/TELEMETRY.md` and `docs/CLI_REFERENCE.md` from the descriptions and the command tree. Commit the generated result. Update the comment of `DevopsCommandFailuresHigh` and its row in `k8s/README.md` to say that verdict and usage exits are not command errors. Reword the description of the hourly calls panel in `k8s/devops/dashboards/devops-cli.json` from "ok and error together" to "all statuses together", because its query has no `status` filter.

## Risks / Trade-offs

- A consumer that counts `status="error"` sees fewer errors after the release. This is the purpose of the change. The dashboard error-share panel and the alert read `status="error"` and now show command errors only. The post-merge query confirms that the `pr monitor` share falls below 0.2.
- The `caller` label adds at most four series for each command. The version label adds one series for each release. The old release series stops and the new one starts, so `increase()` over a window that spans a release still reads each series on its own.
- A command that does not start `_execute_traced_cli_command`, such as a parse error, leaves `COMMAND_STATUS` unset. `_delegate` resets the variable before the command and defaults to `ok` for exit 0 and `error` otherwise. The usage-error branch sets `usage` itself.
- `caller_label()` is cached in a process. A test that changes the environment after the first call must clear the cache. The production environment does not change during a process.

## Rejected alternatives

- Map the exit codes in `main.py`: exit 1 and 2 are ambiguous between a verdict, a usage error and a command error. Evidence: `src/devops_cli/commands/pr.py:661` raises exit 1 for a failed check, `src/devops_cli/commands/pr.py:758` raises exit 1 or 2 for a monitor result, and `src/devops_cli/main.py:310` records a usage error with exit 2.
- Change Click to pass the exception to `main.py`: this changes the entry point and the standalone mode. Evidence: Typer 0.29.3 `typer.core._main` returns `e.exit_code` when `standalone_mode` is false.
- Rename the label to `outcome`: the dashboard and the alert read `status`. Evidence: `k8s/devops/dashboards/devops-cli.json:199` and `k8s/devops/monitoring/prometheus-rules-values.yaml:738`.
- Read the environment for each emit: this adds a read for each point and can change the value in one process. Evidence: `usage_caller()` reads `os.environ` at `src/devops_cli/telemetry/usage_errors.py:272`.
- Add `service.version` to the metric Resource: two Resources with one `service.instance.id` write one Prometheus series. Evidence: `k8s/devops/cronjob.yaml:84` sets one instance for a Job, and `_METRIC_RESOURCE_KEYS` at `src/devops_cli/telemetry/tracer.py:142-144` excludes `service.version`.
- Change `_judge_draft` to allow drafts everywhere: this removes the draft gate from `pr ready` and other callers. Evidence: `_judge_draft` at `src/devops_cli/github/merge_readiness.py:250`, and `pr ready` already passes `allow_draft=True` at `src/devops_cli/commands/pr.py:1524`.
- Keep the binary `ok`/`error` status: this counts a verdict exit as an error and hides a usage error. Evidence: the issue reports 503 errors, and four verdict commands gave 226 of them.

## Open Questions

None. The two other verdict commands are non-goals for this change, and issue #9658 holds them.
