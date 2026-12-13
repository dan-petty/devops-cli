# Proposal

## Why

The command metrics count a verdict exit as an error. On 2026-12-09, `pr monitor` gave 153 errors in 163 runs, and four verdict commands gave 226 of the 503 errors (45%). A check that finds a blocker, a pending check or a draft exits with a verdict code, and the metrics record `status="error"`. The command counter also has no `caller` label, so nobody can compare the error rate of an agent and a person (#9220).

## What Changes

- Give the `status` label of `devops_cli_command_total` and `devops_cli_subcommand_duration_seconds` the values `ok`, `verdict`, `usage` and `error`, and keep `terminated` on the command total. Keep the label name, so a query that filters `status="error"` or `status="ok"` needs no change.
- Add a verdict exit to `src/devops_cli/core/cli.py`. The two verdict commands of this change are `devops pr monitor` (exit 1, 2 or 3, on the table output and on the json, yaml and markdown output) and `devops pr checks` (exit 1 or 8). Issue #9658 holds the two other verdict commands, `devops gh pr checks` and `devops pr check-readiness`. A usage error of Typer records the status `usage`.
- Keep the status across the Click boundary in a `ContextVar` in `core/cli.py`, and record the same value in `main.py` on `devops_cli_command_total`.
- Add the `caller` label to both command instruments, with the value of `usage_caller()` cached once for each process.
- Add a `version` label to `devops_cli_command_total` only. Do not add `service.version` to `_METRIC_RESOURCE_KEYS`.
- Add `--allow-draft` to `devops pr monitor`, and pass `ReadinessOptions(allow_draft=...)` to `assess_merge_readiness`.
- Change `CONTRIBUTING.md:194` and the same step in `docs/ROUTINE_TASKS.md:40`, in step 6 of `docs/ROADMAP_WORKFLOW.md:28` and in the three copies of the `devops-pr-ci` skill to run `devops pr monitor --allow-draft --no-require-reviews <pr_number>` while the pull request is a draft. The monitor has a review gate, and `--require-reviews` is on by default, so `--allow-draft` alone gives exit 2 for an unreviewed draft.
- Change the three inbox hints `person_draft`, `draft_old` and `draft_failed` in `src/devops_cli/lang/en/messages.py` to the same flags, because each one sends a person to `devops pr monitor` for a draft, and the bare command exits 2 on a draft.
- Update the instrument descriptions, the generated `docs/TELEMETRY.md`, and the comment of `DevopsCommandFailuresHigh`.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `command-telemetry`: the status label values, the caller and version labels, the verdict and usage statuses, and the instrument descriptions.
- `pr-monitor`: the `--allow-draft` option and the verdict exit codes of the monitor.

## Impact

- Code: `src/devops_cli/main.py`, `src/devops_cli/core/cli.py`, `src/devops_cli/telemetry/instruments.py`, `src/devops_cli/telemetry/sigterm_export.py`, `src/devops_cli/commands/pr.py`, `src/devops_cli/github/pr_monitor.py`, `src/devops_cli/lang/en/messages.py` and `src/devops_cli/docs/generator.py`.
- Tests: `tests/telemetry/`, `tests/github/`, `tests/commands/test_pr.py`, `tests/roadmap/test_roadmap_inbox.py`, `tests/prometheus/test_k8s_monitoring_alerting.py`, `tests/prometheus/test_dashboard_queries.py` and `tests/ai/mcp/` (the snapshot of the `pr_monitor` tool schema, which gets the new `allow_draft` property).
- Documents: `docs/TELEMETRY.md`, `docs/CLI_REFERENCE.md`, `docs/commands/pr.md`, `docs/commands/gh.md` and `docs/MCP_TOOLS.md` (generated), `CONTRIBUTING.md`, `docs/ROUTINE_TASKS.md`, `docs/ROADMAP_WORKFLOW.md`, the three copies of `devops-pr-ci/SKILL.md` (`.agents`, `.claude` and `.kilocode`), `k8s/README.md` and `k8s/devops/monitoring/prometheus-rules-values.yaml`.
- The dashboard `k8s/devops/dashboards/devops-cli.json` and the alert `DevopsCommandFailuresHigh` read `status="error"` and `status="ok"`, so they exclude verdict and usage exits with no query change. The description of the hourly calls panel (`devops-cli.json:239`) says "ok and error together" and its query has no `status` filter, so the description changes to "all statuses together".

## Feasibility

The premise holds against `origin/main` at 2d07f5a88 and Typer 0.29.3:

- `src/devops_cli/main.py:294-299`, `:310-319`, `:326-331` and `src/devops_cli/core/cli.py:99-133` record each exit code other than 0 as `status="error"`.
- `src/devops_cli/github/pr_monitor.py:616-622` returns exit 1, 2 or 3, `src/devops_cli/github/merge_readiness.py:250` blocks a draft, and `src/devops_cli/github/check_verdict.py:112-125` gives 8 for pending checks.
- `src/devops_cli/github/pr_monitor.py:554` calls `assess_merge_readiness` with no options, and `CONTRIBUTING.md:194` asks for `devops pr monitor` after a draft opens.
- `src/devops_cli/commands/pr.py:901-902` (`_emit_structured_monitor_result`) raises `typer.Exit(result.exit_code)` for the json, yaml and markdown output, so it is a third exit site of `pr monitor`.
- `src/devops_cli/github/pr_monitor.py:497-522` blocks a pull request with no approval when `require_reviews` is on, and `tests/commands/test_pr.py:1203-1210` shows exit 2 for an unreviewed pull request and exit 0 with `--no-require-reviews`.
- Typer 0.29.3 `typer.core._main` catches `Exit` and returns `e.exit_code` when `standalone_mode` is false. So `main.py` gets only the exit code, and a `ContextVar` carries the status across that boundary.
- `_METRIC_RESOURCE_KEYS` at `src/devops_cli/telemetry/tracer.py:142-144` excludes `service.version`, and `k8s/devops/cronjob.yaml:84` sets one shared `service.instance.id` for the processes of a Job.
- The acceptance tests use the existing fakes: `FakeCollector` in `tests/telemetry`, `github_api_and_gh` in `tests/github`, and `promtool` in `tests/prometheus`.

The change is buildable as written. It fits one pull request.

## Existing Tool Considered

The alternatives check of 2026-12-12 found no open tool. Typer gives the usage class only through `typer.TyperException`, and the OpenTelemetry semantic conventions set `error.type` only for a failed operation. The change adds one small exit class and one `ContextVar`. The build cost is about 20 lines, about 2,000 tokens and less than 1 hour. The keep and fix cost is near zero because the change adds no package or separate service.

The change deletes the binary `ok`/`error` mapping in `main.py` and `core/cli.py`. It deletes no other internal code.
