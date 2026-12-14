# Tasks

## 1. Verdict and usage status

Kind: behavior.

- [x] 1.1 Add `tests/telemetry/test_command_status.py` with the cases of a verdict exit on both instruments, a Typer usage error, and a plain exit 1 with no verdict and no usage error. The verdict case uses `VerdictExit(2)`.
  - Verification: `$ uv run pytest -n 4 tests/telemetry -k "verdict or usage"`
- [x] 1.2 Add `VerdictExit(typer.Exit)` and `COMMAND_STATUS` to `src/devops_cli/core/cli.py`. In `_record_cli_success` and `_record_cli_failure`, set the status to `ok`, `verdict`, `usage` or `error`, emit it on `devops_cli_subcommand_duration_seconds`, and set the same value on the span. In `src/devops_cli/main.py`, reset the variable before the command and read it for `cli.status` and `devops_cli_command_total`; record `usage` in the `typer.TyperException` branch. Keep `terminated` in `src/devops_cli/telemetry/sigterm_export.py`.
  - Verification: `$ uv run pytest -n 4 tests/telemetry -k "verdict or usage"`
- [x] 1.3 Raise `VerdictExit` in `src/devops_cli/commands/pr.py` for the verdict codes of `pr monitor` (1, 2 and 3 in `_report_terminal_monitor_result`, `_handle_monitor_exit` and `_emit_structured_monitor_result`) and `pr checks` (1 and 8 from `verdict.exit_code`). Add a test in `tests/commands/test_pr.py` of `pr monitor --format json` with a blocker that expects `status="verdict"` and exit 2. Leave the `gh` pass-through exits, `pr check-readiness` (issue #9658) and the other `pr` commands as they are.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_pr.py`

## 2. Caller and version labels

Kind: behavior.

- [x] 2.1 Add the cases to `tests/telemetry/test_command_status.py` for two processes that share one `service.instance.id` and name two callers, and for a command total with the `version` label and a metric Resource with no `service.version`. The caller case clears `caller_label.cache_clear()` between the two reads.
  - Verification: `$ uv run pytest -n 4 tests/telemetry -k "caller or version or resource"`
- [x] 2.2 Add the cached `caller_label()` to `src/devops_cli/telemetry/instruments.py`. Add `caller` to `_subcommand_labels` in `src/devops_cli/core/cli.py`, and add `caller` and `version` to `command_labels` in `src/devops_cli/telemetry/sigterm_export.py`. Keep `_METRIC_RESOURCE_KEYS` in `src/devops_cli/telemetry/tracer.py` unchanged. Update the `COMMAND_TOTAL` and `SUBCOMMAND_DURATION` descriptions.
  - Verification: `$ uv run pytest -n 4 tests/telemetry -k "caller or version or resource"`
- [x] 2.3 Update the exact label sets in `tests/telemetry/test_sigterm_export.py` and `tests/telemetry/test_telemetry_instruments.py` for the `caller` and `version` labels.
  - Verification: `$ uv run pytest -n 4 tests/telemetry/test_sigterm_export.py tests/telemetry/test_telemetry_instruments.py`

## 3. `--allow-draft` for `devops pr monitor`

Kind: behavior.

- [x] 3.1 Add the failing tests: a unit case in `tests/github/test_merge_readiness.py` that a green draft is not a blocker with `allow_draft=True` and is one with `allow_draft=False`, and command cases in `tests/commands/test_pr.py` that an approved green draft exits 0 with `--allow-draft` and 2 without it, that an unreviewed draft exits 2 with `--allow-draft` alone, and that it exits 0 with `--allow-draft --no-require-reviews`.
  - Verification: `$ uv run pytest -n 4 tests/github -k allow_draft` and `$ uv run pytest -n 4 tests/commands/test_pr.py -k allow_draft`
- [x] 3.2 Add the `--allow-draft` option to `monitor_pr_command` in `src/devops_cli/commands/pr.py` with the existing `HELP.pr.readiness_allow_draft` text. Pass it through `monitor_pr` and `get_pr_monitoring_status` in `src/devops_cli/github/pr_monitor.py` to `assess_merge_readiness` as `ReadinessOptions(allow_draft=...)`.
  - Verification: `$ uv run pytest -n 4 tests/github -k allow_draft` and `$ uv run pytest -n 4 tests/commands/test_pr.py -k allow_draft`
- [x] 3.3 Update the snapshot of the `pr_monitor` tool schema in `tests/ai/mcp/__snapshots__/test_mcp_tool_listing/test_the_tool_listing_matches_the_snapshot.json` for the new `allow_draft` property (`uv run pytest tests/ai/mcp/test_mcp_tool_listing.py --snapshot-update`), and check the diff names only `allow_draft`.
  - Verification: `$ uv run pytest -n 4 tests/ai/mcp/test_mcp_tool_listing.py`

## 4. Documents and generated reference

Kind: documents.

- [x] 4.1 Change `CONTRIBUTING.md:194`, `docs/ROUTINE_TASKS.md:40`, the Agentic coder cell of step 6 in `docs/ROADMAP_WORKFLOW.md:28` and step 3 of `devops-pr-ci/SKILL.md` in `.agents/skills`, `.claude/skills` and `.kilocode/skills` to run `devops pr monitor --allow-draft --no-require-reviews <pr_number>` while the pull request is a draft.
  - Verification: `$ git grep -n "devops pr monitor --allow-draft --no-require-reviews" CONTRIBUTING.md docs/ROUTINE_TASKS.md docs/ROADMAP_WORKFLOW.md .agents .claude .kilocode`
- [x] 4.2 Update the telemetry prose in `src/devops_cli/docs/generator.py` for the statuses `ok`, `verdict`, `usage`, `error` and `terminated`, and for the `caller` and `version` labels. Run `uv run devops docs generate`, and commit the changed `docs/TELEMETRY.md`, `docs/CLI_REFERENCE.md`, `docs/commands/pr.md`, `docs/commands/gh.md` and `docs/MCP_TOOLS.md`. The last two hold the option table of `pr monitor`.
  - Verification: `$ uv run devops docs generate` and `$ git diff --exit-code docs/`
- [x] 4.3 Update the comment of `DevopsCommandFailuresHigh` in `k8s/devops/monitoring/prometheus-rules-values.yaml` and its row in `k8s/README.md` to say that a verdict exit and a usage exit are not command errors, and that the rule reads only `status="error"`.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py` and `$ git grep -n "verdict" k8s/devops/monitoring/prometheus-rules-values.yaml`

- [x] 4.4 Reword the description of the hourly calls panel in `k8s/devops/dashboards/devops-cli.json` from "ok and error together" to "all statuses together".
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_dashboard_queries.py`

- [x] 4.5 Change the inbox hints `person_draft`, `draft_old` and `draft_failed` in `src/devops_cli/lang/en/messages.py` (`inbox_clears`) to run `devops pr monitor {number} --repo {repo} --allow-draft --no-require-reviews`. A draft that runs the bare command exits 2. Update the three expected texts in `tests/roadmap/test_roadmap_inbox.py` first, and see them fail.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_inbox.py`

## 5. Integration checks

Kind: behavior.

- [x] 5.1 Run the acceptance checks on the final tree: the telemetry cases, the `allow_draft` cases, the Prometheus alerting test, and the generated documentation.
  - Verification: `$ uv run pytest -n 4 tests/telemetry -k "verdict or usage or caller"` and `$ uv run pytest -n 4 tests/github -k allow_draft` and `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py tests/prometheus/test_dashboard_queries.py tests/ai/mcp/test_mcp_tool_listing.py` and `$ uv run devops docs generate` and `$ git diff --exit-code docs/` and `$ uv run pytest -n 4 tests/roadmap/test_roadmap_inbox.py`

## Workflow follow-up

- Pending an agent: at least 2 days and at most 3 days after the release, run `sum(histogram_count(last_over_time(devops_cli_subcommand_duration_seconds{job="devops-cli",sub_command="pr monitor",status="error"}[2d]))) / sum(histogram_count(last_over_time(devops_cli_subcommand_duration_seconds{job="devops-cli",sub_command="pr monitor"}[2d])))` and post the value in one comment; the value must be below 0.2.
- Pending an agent: at least 1 day and at most 2 days after the release, run `count by (caller)(last_over_time(devops_cli_command_total{job="devops-cli"}[1d]))` and post the result in one comment; it must name at least `agent` and `person`.
- Pending an agent: at least 1 day and at most 2 days after the release, run `count(last_over_time(devops_cli_command_total{job="devops-cli",version!=""}[1d])) > 0` and post the result in one comment; the value must be greater than 0.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
