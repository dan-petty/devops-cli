# Proposal

## Why

Issue #9474. `devops k8s push-secrets` and `devops telemetry profile` report a failure with `print_error` and then raise `typer.Exit(n)` with no cause. `error_type()` (`src/devops_cli/core/cli.py:57-65`) unwraps an exit to the error that it wraps, and gives `_OTHER` when it wraps none. So the spans `cli.push-secrets` and `cli.telemetry-profile-cmd` hold the `error.type` `_OTHER` and no `error.message`, the option 1 code of #9281 has no error to record, and an agent that reads the trace later cannot find why the run failed. In the 24 h to 2026-12-10 14:21Z, 4 failed runs had this gap.

## What Changes

- `devops telemetry profile` raises a `DevOpsCLIError` subclass for each of its 5 refusals and no longer prints the error itself. `ConfigurationError` for an argument that is not a `devops` command line (`src/devops_cli/commands/telemetry.py:324-325`), `ValidationError` with exit status 2 for neither a command nor `--trace-id` (`:385-387`), `ConfigurationError` with the key `telemetry.enabled` for telemetry export off (`:390-397`), `ConfigurationError` with the key `tempo.url` for no Tempo URL (`:400-406`) and `TelemetryError` for a trace that reached Tempo with no span (`:408-414`). The `new_typer()` exit seam (`src/devops_cli/core/cli.py:544-557`) prints the message and exits with the status of the error.
- `devops k8s push-secrets` raises its plan-problem exit from `ClusterSecretPushError(describe_problems(plan))` (`src/devops_cli/commands/k8s/cluster_secret_push.py:176-177`), as its other `_fail` paths chain their cause, and raises a `ValidationError` with exit status 2 for an unknown `--only` name (`:64-71`) and an unknown `--stack` (`:74-81`).
- The issue lists 3 sites. A probe of the two command modules finds 8 exits that print an error and wrap no cause (see Feasibility). This change fixes all 8: the Signal of the issue counts every span of the two commands with the `error.type` `_OTHER`, and it cannot reach 0 spans while 4 of the 8 remain. The 5th site that the issue does not list, telemetry export off (`src/devops_cli/commands/telemetry.py:390-397`), runs with no exporter, so it never writes a span and the Signal does not count it. This change fixes that site too, for the exit status and the typed cause, and proves it without a span.
- The message text and the exit status of each refusal stay the same. Three lines gain the error prefix of `print_error`: the no-Tempo-URL line, and the line of an unknown `--only` name and the line of an unknown `--stack`, which printed with `prefix=False`.
- A test proves each site: 4 span cases and the existing export-off test in `tests/commands/test_telemetry_profile.py`, and 3 span cases in `tests/k8s/test_cluster_secret_push.py`. Each of the 7 span cases asserts the exit status, the printed line, the `error.type` of the command span and its masked `error.message`. The export-off test has no span, so it asserts the exit status, the printed line and that no process started.
- The span attributes and the printed lines are observable, so the change carries a spec delta for `command-error-exit`.
- The exits of `devops telemetry connect` (`src/devops_cli/commands/telemetry.py:193`) and `devops telemetry freshness` (`:658`) wrap no error too. They are outside the two commands of #9474, and this change does not fix them.
- This change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `command-error-exit`: two ADDED requirements, one for each command, that name the error class and the exit status of each refusal and the `error.type` that the span of the command holds. No existing requirement changes: the span behavior that #9281 added to `command-telemetry` already covers an exit that wraps an error.

## Impact

- Code: `src/devops_cli/commands/telemetry.py` and `src/devops_cli/commands/k8s/cluster_secret_push.py`.
- Tests: `tests/commands/test_telemetry_profile.py` and `tests/k8s/test_cluster_secret_push.py`.
- Telemetry: the spans `cli.telemetry-profile-cmd` and `cli.telemetry`, `cli.push-secrets` and `cli.k8s` name the class of the error and its masked message for each of these failures, as the other `_fail` paths of the push already do.
- A caller sees the same message text and the same exit status for each refusal. Three lines gain the error prefix of the seam.
- No dependency, no manifest and no document: the help text and the command reference do not change.

## Feasibility

- `error_type()` gives the class of the error that an exit wraps, and `_OTHER` when it wraps none (`src/devops_cli/core/cli.py:41-65`). `_record_cli_failure` writes that class to `error.type` and the masked message of the wrapped error to `error.message` (`:95-133`), and `_execute_traced_cli_command` records the error of the command body before the seam turns it into an exit (`:170-179`). `_delegate` writes the class of the command run to the group span (`src/devops_cli/main.py:160-163`, `:366`). `_report_devops_error` prints the message of a `DevOpsCLIError` and raises `typer.Exit(exc.exit_code) from exc` (`src/devops_cli/core/cli.py:544-557`).
- Probe on the tree of `cb94d708f` (the head of `origin/main` when the plan was written and the parent of the plan commit), with a temporary test on the `cli` and `otlp` fixtures:
  - `cli("telemetry", "profile", "ls")` gives exit 1 and the spans `cli.telemetry-profile-cmd` and `cli.telemetry` with `error.type` `_OTHER` and no `error.message`.
  - `cli("telemetry", "profile", "--trace-id", "0" * 32)` with `tempo.url` unset gives exit 1 and the same two spans with `_OTHER`.
  - `cli("k8s", "push-secrets", "--context", "test-ctx", "--stack", "devops")` with an empty keyring gives exit 1, prints `Cluster Secrets not pushed; nothing was written. Missing or invalid sources: ...`, and gives the spans `cli.push-secrets` and `cli.k8s` with `_OTHER`.
- Census of the exits that wrap no cause in the two commands:
  ```
  $ grep -n "raise typer.Exit" src/devops_cli/commands/telemetry.py src/devops_cli/commands/k8s/cluster_secret_push.py
  ```
  gives 9 lines in `telemetry.py` and 2 in `cluster_secret_push.py`. `telemetry.py:187` and `:669` chain their cause; `:193` and `:658` belong to `telemetry connect` and `telemetry freshness`. The 5 of `telemetry profile` (`:325`, `:387`, `:397`, `:406`, `:414`) and the 2 of `_select` (`cluster_secret_push.py:71`, `:81`) wrap none. The third site of the push raises `_fail(...)` with no `from` (`cluster_secret_push.py:176-177`), which `grep` does not show because `_fail` returns the exit. That is 8 sites in the two commands.
- The failing tests of this change fail on this tree with `error.type` `_OTHER` and no `error.message`, as the probe shows.

## Existing Tool Considered

The alternatives check of #9474 (2026-12-12) returned `none`. `opentelemetry-instrumentation-click` and the Click instrumentation of OpenTelemetry record an exception that a command raises, but neither reads the cause of a `typer.Exit` nor masks its message, as #9281 found. So the change uses the `DevOpsCLIError` classes and the `new_typer()` exit seam that exist, and adds no library. The cost of the change is about 30 changed lines and 8 test cases, about 2 hours and about 4,000 tokens to build, keep and fix.

Internal code deleted: the 5 `print_error` calls of `telemetry profile`, the 2 `print_error` calls and the 2 `raise typer.Exit(2)` calls of `_select`, and the cause-less exit of the plan problems. No module, class, message or helper is deleted. `_fail` keeps its `print_error`, as the other paths of the push do.

## Dependencies

None.
