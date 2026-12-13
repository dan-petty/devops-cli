# Proposal

## Why

The command metrics count a verdict exit as an error. On 2026-12-09, `pr monitor` gave 153 errors in 163 runs, and four verdict commands gave 226 of the 503 errors (45%). A check that finds a blocker, a pending check or a draft exits with a verdict code, and the metrics record `status="error"`. The command counter also has no `caller` label, so nobody can compare the error rate of an agent and a person (#9220).

## What Changes

- Give the `status` label of `devops_cli_command_total` and `devops_cli_subcommand_duration_seconds` the values `ok`, `verdict`, `usage` and `error`, and keep `terminated` on the command total. Keep the label name, so a query that filters `status="error"` or `status="ok"` needs no change.
- Add a verdict exit to `src/devops_cli/core/cli.py`. The two verdict commands of this change are `devops pr monitor` (exit 1, 2 or 3) and `devops pr checks` (exit 1 or 8). A usage error of Typer records the status `usage`.
- Keep the status across the Click boundary in a `ContextVar` in `core/cli.py`, and record the same value in `main.py` on `devops_cli_command_total`.
- Add the `caller` label to both command instruments, with the value of `usage_caller()` cached once for each process.
- Add a `version` label to `devops_cli_command_total` only. Do not add `service.version` to `_METRIC_RESOURCE_KEYS`.
- Add `--allow-draft` to `devops pr monitor`, and pass `ReadinessOptions(allow_draft=...)` to `assess_merge_readiness`.
- Change `CONTRIBUTING.md:194` to run `devops pr monitor --allow-draft <pr_number>` while the pull request is a draft.
- Update the instrument descriptions, the generated `docs/TELEMETRY.md`, and the comment of `DevopsCommandFailuresHigh`.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `command-telemetry`: the status label values, the caller and version labels, the verdict and usage statuses, and the instrument descriptions.
- `pr-monitor`: the `--allow-draft` option and the verdict exit codes of the monitor.

## Impact

- Code: `src/devops_cli/main.py`, `src/devops_cli/core/cli.py`, `src/devops_cli/telemetry/instruments.py`, `src/devops_cli/telemetry/sigterm_export.py`, `src/devops_cli/commands/pr.py`, `src/devops_cli/github/pr_monitor.py` and `src/devops_cli/docs/generator.py`.
- Tests: `tests/telemetry/`, `tests/github/`, `tests/commands/test_pr.py` and `tests/prometheus/test_k8s_monitoring_alerting.py`.
- Documents: `docs/TELEMETRY.md` and `docs/CLI_REFERENCE.md` (generated), `CONTRIBUTING.md`, `k8s/README.md` and `k8s/devops/monitoring/prometheus-rules-values.yaml`.
- The dashboard `k8s/devops/dashboards/devops-cli.json` and the alert `DevopsCommandFailuresHigh` read `status="error"` and `status="ok"`, so they exclude verdict and usage exits with no query change.

## Feasibility

The premise holds against `origin/main` at 5b69ea030 and Typer 0.29.3:

- `src/devops_cli/main.py:294-299`, `:310-319`, `:326-331` and `src/devops_cli/core/cli.py:99-133` record each exit code other than 0 as `status="error"`.
- `src/devops_cli/github/pr_monitor.py:616-622` returns exit 1, 2 or 3, `src/devops_cli/github/merge_readiness.py:250` blocks a draft, and `src/devops_cli/github/check_verdict.py:112-125` gives 8 for pending checks.
- `src/devops_cli/github/pr_monitor.py:554` calls `assess_merge_readiness` with no options, and `CONTRIBUTING.md:194` asks for `devops pr monitor` after a draft opens.
- Typer 0.29.3 `typer.core._main` catches `Exit` and returns `e.exit_code` when `standalone_mode` is false. So `main.py` gets only the exit code, and a `ContextVar` carries the status across that boundary.
- `_METRIC_RESOURCE_KEYS` at `src/devops_cli/telemetry/tracer.py:142-144` excludes `service.version`, and `k8s/devops/cronjob.yaml:79` sets one shared `service.instance.id` for the processes of a Job.
- The acceptance tests use the existing fakes: `FakeCollector` in `tests/telemetry`, `github_api_and_gh` in `tests/github`, and `promtool` in `tests/prometheus`.

The change is buildable as written. It fits one pull request.

## Existing Tool Considered

The alternatives check of 2026-12-12 found no open tool. Typer gives the usage class only through `typer.TyperException`, and the OpenTelemetry semantic conventions set `error.type` only for a failed operation. The change adds one small exit class and one `ContextVar`. The build cost is about 20 lines, about 2,000 tokens and less than 1 hour. The keep and fix cost is near zero because the change adds no package or separate service.

The change deletes the binary `ok`/`error` mapping in `main.py` and `core/cli.py`. It deletes no other internal code.
