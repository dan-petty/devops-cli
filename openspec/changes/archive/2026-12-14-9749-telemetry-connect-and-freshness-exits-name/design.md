# Design

## Context

See `proposal.md` - Why. Each command of a `new_typer()` app runs inside `_report_devops_error` (`src/devops_cli/core/cli.py:545-557`) and `_execute_traced_cli_command` (`:136-190`). A `DevOpsCLIError` that the body raises is recorded on the command span first (`:95-133`), and the seam then prints its message and raises `typer.Exit(exc.exit_code) from exc`. An exit that wraps no error gives `_OTHER` and no message (`src/devops_cli/core/cli.py:41-65`).

`telemetry_connect_cmd` (`src/devops_cli/commands/telemetry.py:159-205`) finds the collector endpoint, then calls `OTelTelemetryClient(endpoint=endpoint).test_connection(timeout=3.0)` (`:191-193`). When the collector does not answer, it prints the error and raises a bare exit (`:195-196`). The other failure of the command chains its cause (`:190`).

`telemetry_freshness_cmd` (`:639-675`) checks `report is None` and prints the error and raises a bare exit (`:659-660`). Its report error chains its cause (`:671`).

Both commands are registered with a positional name, so the inner traced callback uses the function name as its `cmd_name`. A probe of the registered commands shows `telemetry-connect-cmd` and `telemetry-freshness-cmd`, so `_execute_traced_cli_command` names the spans `cli.telemetry-connect-cmd` and `cli.telemetry-freshness-cmd` (`src/devops_cli/core/cli.py:152`). `_delegate` names the group span `cli.telemetry` (`src/devops_cli/main.py:277-278`) and writes the class of the command run to it (`:375`).

## Goals / Non-Goals

**Goals:**

- Each of the 2 paths exits from a typed cause, so the command span holds `error.type` and the masked message, and the group span holds the same `error.type`.
- The message text and the exit status of each path stay as they are.
- The command does not print a `DevOpsCLIError` itself; the seam reports it.

**Non-Goals:**

- Change the span recording (`src/devops_cli/core/cli.py`, `src/devops_cli/main.py`, `src/devops_cli/telemetry/tracer.py`).
- Add a `print_error` hook.
- Convert the 2 paths that already chain their cause (`src/devops_cli/commands/telemetry.py:190`, `:671`).
- Turn `--report` into a required Typer option.

## Decisions

### Decision 1: One error class for each path

| Site | Class | Exit status |
| --- | --- | --- |
| `telemetry.py:195-196`, the collector does not answer | `TelemetryError` | 1 |
| `telemetry.py:659-660`, `--report` is not given | `ValidationError` with the field `--report` | 1 |

`TelemetryError` is the domain error for a telemetry fault, and a collector that does not answer is one (`src/devops_cli/exceptions/telemetry.py:8-18`). `ValidationError` names a value that the caller gave for an option and that the command cannot use; the missing value of `--report` is one (`src/devops_cli/exceptions/validation.py:13-30`). Both classes keep the exit status of `DevOpsCLIError`, `CONST_EXIT_FAILURE` = 1 (`src/devops_cli/exceptions/base.py:47-48`).

### Decision 2: The commands raise, and the seam prints

Both sites drop `print_error` and raise the class of Decision 1. The seam prints `exc.message` with `print_error(..., safe=True)` and raises `typer.Exit(exc.exit_code) from exc` (`src/devops_cli/core/cli.py:551-557`), so the command obeys the rule of CONTRIBUTING.md, "A command raises the error and does not report it".

The message text and the exit status stay. Both sites print with `prefix=False` (`src/devops_cli/commands/telemetry.py:195`, `:659`), and the seam prints with the default prefix, so each line gains the error prefix.

### Decision 3: The freshness check stays in the command body

The command keeps the `report is None` check and raises a `ValidationError` there. A required Typer option would make Click raise a usage error at the parse with exit code 2, and the root group would record a `cli_usage_error` record. That changes the exit code and the record of a path that the issue asks to keep.

### Decision 4: The tests live beside the tests of their command

The connect test goes in `tests/commands/test_telemetry_cmd.py`, which holds the CLI tests of the telemetry commands with the `cli` and `otlp` fixtures (`:47-63`). The freshness test goes in `tests/telemetry/test_renovate_freshness.py`, which holds the tests of `devops telemetry freshness` and the missing-report case (`:241-261`). This follows #9474, which put the profile refusal span test in `tests/commands/test_telemetry_profile.py:194-225`.

### Decision 5: The connect test fakes both process edges

The test replaces `devops_cli.telemetry.collector.collector_endpoint`, which the command imports inside its body (`src/devops_cli/commands/telemetry.py:184`), so the command reaches no cluster. It replaces `devops_cli.telemetry.tracer.OTelTelemetryClient.test_connection`, which the command calls at `:191-193`, so the probe sends no request. The fake returns `(False, "HTTP 503 Service Unavailable", 0.0)`, and the endpoint is `http://collector.example.com:4318`. The test then asserts the exit status, the printed line, the `error.type` of the spans `cli.telemetry-connect-cmd` and `cli.telemetry`, and the command span's `error.message`.

The freshness test needs no fake. It invokes `cli("telemetry", "freshness")` with no `--report` and asserts the same 4 values for the spans `cli.telemetry-freshness-cmd` and `cli.telemetry`.

## Risks / Trade-offs

- **Each line gains the error prefix** -> the message text and the exit status stay, and each test asserts the text.
- **The connect message holds the endpoint and the health reply in the span** -> the endpoint is the cluster address that the command already prints, and the health reply is the probe's own text. `DevOpsCLIError.__init__` masks secrets (`src/devops_cli/exceptions/base.py:50-64`), and `_record_cli_failure` masks the message again (`src/devops_cli/core/cli.py:122-131`).
- **A future bare exit returns** -> the tests assert the class of each path. No guard test is added, because the issue asks for the 2 sites and not for a scan of the command module.

## Rejected alternatives

- **Keep `print_error` and raise `typer.Exit(1) from <error>`.** It records the cause but keeps a second report path. CONTRIBUTING.md says a command raises the error and does not report it, and #9474 chose the seam for the same gap.
- **Add a `print_error` hook that writes a span event.** #9474 rejected it. It reverses the #8408 decision, which records a failure on the span of the command (`src/devops_cli/core/cli.py:95-133`), and it adds the argument-leak risk to each `print_error` call site.
- **Declare `--report` as a required Typer option.** Click raises a usage error at the parse with exit code 2 and the root group writes a `cli_usage_error` record. The issue asks to keep the path and its exit code 1.
- **Put both tests in `tests/commands/test_failed_command_record.py`.** The Proposed design of the item names that file. Its span helper is hardcoded to the `cli.stub` group (`tests/commands/test_failed_command_record.py:164-167`), and its `stub_commands` fixture registers a stub module (`:33-45`). It holds no telemetry fixture, and the 2 commands already have test files with the `cli` and `otlp` fixtures (`tests/commands/test_telemetry_cmd.py:47-63`, `tests/telemetry/test_renovate_freshness.py:241-261`).
- **Fake `node_port_address` and the HTTP transport in the connect test.** It doubles 2 more process edges than Decision 5 and reads less directly. The command's local import of `collector_endpoint` and its call of `test_connection` are the 2 edges that decide the path.

## Open Questions

None.
