# Design

## Context

See `proposal.md` - Why. Each command of a `new_typer()` app runs inside `_report_devops_error` (`src/devops_cli/core/cli.py:544-557`) and `_execute_traced_cli_command` (`:136-185`). A `DevOpsCLIError` that the body raises is recorded on the command span first (`:170-179`, `:95-133`), and the seam then prints its message and raises `typer.Exit(exc.exit_code) from exc`. `_delegate` writes the class of the command run to the group span (`src/devops_cli/main.py:160-163`, `:366`). An exit that wraps no error gives `_OTHER` and no message (`src/devops_cli/core/cli.py:41-65`, `:122-131`).

`run_push` reports a failure with `_fail` (`src/devops_cli/commands/k8s/cluster_secret_push.py:112-115`), which prints the line `Cluster Secrets not pushed; nothing was written. <reason>` and returns `typer.Exit(1)`. Three of its four call sites chain the cause (`:135`, `:165`, `:183`); the plan-problem site does not (`:176-177`). `_select` (`:56-86`) prints an unknown `--only` name or `--stack` and raises `typer.Exit(2)` with no cause. `telemetry_profile_cmd` (`src/devops_cli/commands/telemetry.py:349-414`) and `_devops_entry_argv` (`:307-326`) print each refusal and raise `typer.Exit` with no cause at 5 sites.

## Goals / Non-Goals

**Goals:**

- Each refusal of `devops telemetry profile` and `devops k8s push-secrets` exits from a typed cause, so the command span and the group span hold `error.type` and the masked message.
- The message text and the exit status of each refusal stay as they are.
- The command does not print a `DevOpsCLIError` itself; the seam reports it.

**Non-Goals:**

- Change the span recording (`src/devops_cli/core/cli.py`, `src/devops_cli/main.py`, `src/devops_cli/telemetry/tracer.py`).
- Add a `print_error` hook (option 3 of #9281).
- Convert the other command modules, including `devops telemetry connect` (`src/devops_cli/commands/telemetry.py:193`) and `devops telemetry freshness` (`:658`), to typed exits.
- Turn a hand-rolled usage exit into a Typer usage error.

## Decisions

### Decision 1: One error class per kind of cause

| Site | Class | Exit status |
| --- | --- | --- |
| `telemetry.py:324-325`, the argument is not a `devops` command line | `ConfigurationError` | 1 |
| `telemetry.py:385-387`, neither a command nor `--trace-id` | `ValidationError` | 2 |
| `telemetry.py:390-397`, telemetry export off | `ConfigurationError` with the key `telemetry.enabled` | 1 |
| `telemetry.py:400-406`, no `tempo.url` | `ConfigurationError` with the key `tempo.url` | 1 |
| `telemetry.py:408-414`, Tempo holds no span | `TelemetryError` | 1 |
| `cluster_secret_push.py:64-71`, unknown `--only` name | `ValidationError` with the field `--only` | 2 |
| `cluster_secret_push.py:74-81`, unknown `--stack` | `ValidationError` with the field `--stack` | 2 |
| `cluster_secret_push.py:176-177`, the plan reports a problem | `ClusterSecretPushError` | 1 |

`ConfigurationError` names the two settings that are missing or off, and the command line that `devops telemetry profile` cannot run (`src/devops_cli/exceptions/config.py:10-30`); it takes the key that the message names. `ValidationError` names a value that the caller gave for an option and that the command cannot use (`src/devops_cli/exceptions/validation.py:13-30`); it takes the field and the exit status. `TelemetryError` names a Tempo that holds no span for the trace (`src/devops_cli/exceptions/telemetry.py:8-18`). A plan problem is the `ClusterSecretPushError` that the other push paths already use (`src/devops_cli/exceptions/k8s.py:170-174`).

### Decision 2: The telemetry refusals raise, and the seam prints

The 5 sites drop `print_error` and raise the class of Decision 1. The seam prints `exc.message` with `print_error(..., safe=True)` and raises `typer.Exit(exc.exit_code) from exc` (`src/devops_cli/core/cli.py:551-557`), so the command obeys the rule of CONTRIBUTING.md, "A command raises the error and does not report it".

The seam prints with the default prefix. Four of the 5 sites already printed with the prefix. The no-Tempo-URL line printed with `prefix=False` (`src/devops_cli/commands/telemetry.py:402-405`) and gains it. The message text and the exit status stay.

Each class takes the message that the site printed, without a change of wording. The detail keys (`key`, `field`) hold the setting or the option name, and the message already names it.

### Decision 3: The push plan-problem exit keeps `_fail` and chains its cause

`run_push` hoists the problem text into a local and raises the exit from the error:

```python
problems = describe_problems(plan)
raise _fail(problems) from ClusterSecretPushError(problems)
```

`describe_problems` reads the plan and builds a string, with no request (`src/devops_cli/k8s/secret_push.py:516-529`). The cause holds the problem text, without the `push_failed` wrapper, as the causes of the other paths hold the bare reason of `SecretStorageError` or `ClusterSecretPushError` (`src/devops_cli/commands/k8s/cluster_secret_push.py:135`, `:165`). The terminal line keeps the wrapper, because `_fail` prints it.

### Decision 4: `_select` raises a `ValidationError` with exit status 2

The two refusals of `_select` raise `ValidationError(message, field="--only", exit_code=2)` and `ValidationError(message, field="--stack", exit_code=2)` with the message that the site printed. The seam prints it and exits 2 (`src/devops_cli/core/cli.py:551-557`), so the status and the text stay. The line gains the error prefix, because the sites printed with `prefix=False` (`src/devops_cli/commands/k8s/cluster_secret_push.py:69`, `:79`).

### Decision 5: The status of a refusal is the status of its class, or the one the site gave

`ConfigurationError` and `TelemetryError` keep the exit status of `DevOpsCLIError`, `CONST_EXIT_FAILURE` = 1 (`src/devops_cli/exceptions/base.py:47-48`, `src/devops_cli/config/constants.py:2108`). The three usage refusals give `exit_code=2`, the status that they exit with today (`src/devops_cli/commands/telemetry.py:387`, `src/devops_cli/commands/k8s/cluster_secret_push.py:71`, `:81`), as CONTRIBUTING.md allows for a status that the class does not have.

### Decision 6: The tests live beside the tests of their command

The 4 span cases of `devops telemetry profile` go in `tests/commands/test_telemetry_profile.py`, next to the existing test of the export-off refusal, and the 3 cases of `devops k8s push-secrets` go in `tests/k8s/test_cluster_secret_push.py`, which holds the push fixtures `_install`, `stub_keyring` and `_push` (`:122-156`) and the plan-problem test (`:589-601`). `tests/commands/k8s/test_k8s.py` holds the tests of `deploy-stack` and no test of the `push-secrets` command. The Proposed design of the item named that file for the push tests.

Each test, except the case of telemetry export off, invokes the root app with the `cli` fixture, so the span of the command and the span of its group exist, and reads them from the `otlp` fixture: `cli.telemetry-profile-cmd` with `cli.telemetry`, and `cli.push-secrets` with `cli.k8s`. The case of telemetry export off cannot use the `otlp` fixture: the fixture installs an exporter, so the tracer is enabled and the refusal is never reached. With export off no span is exported, so that case runs the app with no `otlp` fixture, as `test_profile_refuses_a_command_when_telemetry_export_is_off` does, and asserts only the exit status, the printed line and that no process started. A test that invoked the command function, or its group app, as the existing tests of these modules do, would read no span. The probe of `proposal.md` - Feasibility ran this way.

## Rejected alternatives

- **Fix only the 3 sites that the issue lists.** 5 further exits of the two commands wrap no cause: `src/devops_cli/commands/telemetry.py:387`, `:397`, `:414` and `src/devops_cli/commands/k8s/cluster_secret_push.py:71`, `:81` (census in `proposal.md` - Feasibility). The spans of 4 of those runs (all but `:397`, which runs with no exporter and writes no span) keep `_OTHER` and no message, so the Signal of the issue, `{ resource.service.name = "devops-cli" && name =~ "cli.(push-secrets|telemetry-profile-cmd)" && span.error.type = "_OTHER" }` over 24 h, cannot return 0 spans.
- **Add a `print_error` hook that records the message as a span event (option 3 of #9281).** The issue rejects it. It reverses the #8408 decision, which reports a failure on the span of the command (`src/devops_cli/core/cli.py:95-133`) and not at the print. It adds the argument-leak risk of #1996 and #2028 to each of the 564 `print_error` call sites of `src/` (`grep -rn "print_error(" src/ --include=*.py | wc -l`). It covers about 4 runs a day.
- **Add a new telemetry error class for each refusal.** Two classes for two one-line raises, when `ConfigurationError`, `ValidationError` and `TelemetryError` already name the three kinds of cause (`src/devops_cli/exceptions/config.py:10`, `validation.py:13`, `telemetry.py:8`).
- **Raise `typer.BadParameter` for the three usage refusals.** A usage error writes a `cli_usage_error` record through `record_usage_error` (`src/devops_cli/core/cli.py:394-409`) and prints Typer's error box, so the ledger of the usage errors would hold a refusal that the parser did not make, and the one-line message of the two commands would change shape.
- **Drop `_fail` and let the seam print the push failure.** The printed line would lose `Cluster Secrets not pushed; nothing was written. `, because the seam prints `exc.message` (`src/devops_cli/core/cli.py:556`), and the other 3 paths that `_fail` serves (`src/devops_cli/commands/k8s/cluster_secret_push.py:135`, `:165`, `:183`) would need the same change. The issue asks for the cause on the exit.
- **Raise `ValidationError` for the argument that is not a `devops` command line.** It fits user input, but the Proposed design of the item names `ConfigurationError` for that refusal, and the test asserts that class.

## Risks / Trade-offs

- **Three lines gain the error prefix** -> the message text and the exit status stay, and the tests assert the text. The change names the 3 lines in `proposal.md` - What Changes.
- **The span message holds the plan problem text** -> it names cluster Secret refs, entry keys and namespaces, never a value (`src/devops_cli/k8s/secret_push.py:516-529`). `DevOpsCLIError.__init__` masks secrets and cuts each detail (`src/devops_cli/exceptions/base.py:50-64`), and `_record_cli_failure` masks the message again (`src/devops_cli/core/cli.py:124-131`).
- **A future refusal of the two commands prints and exits again** -> the tests assert the class of each refusal. No guard test is added: the issue asks for the sites and not for a scan of the command modules.
- **The refusal of a `devops` command line reads as a configuration fault** -> the class is `ConfigurationError` and the trace shows that class. The site holds no key detail, so the message carries the whole cause.

## Open Questions

None.
