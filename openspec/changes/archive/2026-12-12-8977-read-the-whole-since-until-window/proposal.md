# Proposal: #8977

## Why
`devops telemetry usage-errors --source loki` does not send its `--since`/`--until` window to Loki (#8977). Loki reads the newest part of the log, and the command then drops each record outside the window. A past window gives 0 records or a count that is too low, with no warning. The read also takes one page of 5,000 lines, so the oldest records of a larger window go missing. #6496 plans its own read around this limit.

## What Changes
- One shared helper `read_loki_window` in `src/devops_cli/k8s/logql.py` reads a window backward in pages of `CONST_LOKI_PAGE_LIMIT` (5,000) entries. It sends `start` and `end` as nanosecond Unix epochs. After a full page it sets the next `end` to the oldest timestamp of the page plus 1 ns and drops the entries that it already returned. It stops at a page shorter than the page size, or at a page that adds no entry.
- `_stream_loki_entries` sends `start` equal to `--since`, `end` equal to `--until` plus 1 ns, and no `since` parameter, and it reads through `read_loki_window`.
- `read_result_lines` reads through `read_loki_window` in place of its own loop, so an entry at the oldest timestamp of a page is no longer lost.
- `parse_usage_window` returns `(since_dt, until_dt)`. The field `loki_since`, the constant `DEFAULT_USAGE_ERRORS_LOKI_LIMIT` and the page loop of `read_result_lines` are deleted.
- The dry-run plan shows `start` and `end` in ISO-8601 UTC and the page size in place of `since`. `plan_telemetry_usage_errors` takes `start` and `end`, so its three call sites pass a window.
- `--limit` keeps one meaning: the number of printed rows. It no longer sets the Loki line limit.
- The change carries a spec delta, because a consumer observes the plan text of the dry run, the number of Loki requests and the parameters of each request. `usage-error-ranking` and `roadmap-job-grades` are modified. `k8s-logs` takes one added requirement for the paged read of the Loki client.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities
- `k8s-logs`: an added requirement gives the paged window read of the Loki client: the bounds as nanosecond epochs, the backward page rule, and the stop conditions.
- `usage-error-ranking`: the requirement "Rotated ledger streaming, Loki source, dry run, and registration" states the paged read with `start` and `end` in place of one `execute_loki_query` call, the page size, and the plan of the dry run.
- `roadmap-job-grades`: the requirement "Release compare version window and paged result-line read" states the shared helper and the entry at the oldest timestamp of a page.

## Impact
- Code: `src/devops_cli/config/constants.py` (the page size), `src/devops_cli/k8s/logql.py` (the helper), `src/devops_cli/telemetry/usage_error_report.py`, `src/devops_cli/telemetry/telemetry_plans.py`, `src/devops_cli/commands/telemetry.py`, `src/devops_cli/roadmap/version_compare.py`, `src/devops_cli/roadmap/steps/usage_errors.py`.
- Tests: a new `tests/k8s/test_loki_window_pages.py`, `tests/telemetry/test_usage_error_report.py`, `tests/roadmap/test_version_compare.py`, and the two plan tests of `src/devops_cli/roadmap/steps/usage_errors.py`.
- Requests: a window over 5,000 lines costs one Loki request for each 5,000 lines. Each request asks for at most the server cap, so Loki refuses none of them.
- Documents: no page of `docs/` states this read, and the help of no option changes, so no document changes.

## Feasibility
The premise holds on the merge base of `origin/main`. `DEVOPS_CLI_LOKI_URL=http://192.0.2.10:3100 uv run devops telemetry usage-errors --source loki --since 7d --until 2026-11-20T00:00:00Z --dry-run` printed:

```
devops telemetry usage-errors
  1. GET http://192.0.2.10:3100/loki/api/v1/query_range
       query={service_name="devops-cli"} |= "cli_usage_error" (since=7d, limit=5000)
```

A probe replaced `devops_cli.k8s.logql.execute_loki_query` and called `build_usage_error_report(since="7d", until="2026-11-20T00:00:00Z", source=UsageSource.LOKI, now=2026-12-06T21:00Z)`. It recorded one request, `{'limit': 5000, 'since': '7d', 'start': None, 'end': None}`, and the report held the window `2026-11-13T00:00:00+00:00 .. 2026-11-20T00:00:00+00:00` with 0 records.

The Loki HTTP API of `GET /loki/api/v1/query_range` gives `start`, `end` and `limit`, sets `start` from `since` before `end`, sets `end` to now, treats `end` as exclusive, and caps one query at `max_entries_limit_per_query`, 5000 by default.

A `grep` of `src/` gave these sets:
- `parse_usage_window(` has 2 call sites, in `src/devops_cli/commands/telemetry.py:580` and `src/devops_cli/telemetry/usage_error_report.py:540`. The issue names both.
- `plan_telemetry_usage_errors(` has 3 call sites. The issue names `src/devops_cli/commands/telemetry.py:583`. `src/devops_cli/roadmap/steps/usage_errors.py:182` and `:230` also call it, and they pass the duration `7d` and the row limit `30`. This change updates all three.
- `read_result_lines(` has 2 call sites, in `src/devops_cli/commands/roadmap_eval_grades.py:137` and `src/devops_cli/roadmap/project_review/self_improvement.py:230`. Neither passes a page size.
- `execute_loki_query` is imported or called by 6 modules of `src/`: `k8s/logql.py` itself, `roadmap/plan_outcome.py`, `roadmap/judge_verdict.py`, `roadmap/project_review/sre.py`, `roadmap/version_compare.py` and `telemetry/usage_error_report.py`. This change removes the last 2, which the issue names. The 4 that stay each pass `start` and `end` today, or serve `devops k8s logs`, whose `since` duration its own requirement gives.

The dependency #8943 is done: `--loki-url` is in `src/devops_cli/commands/telemetry.py:554-557`, and the requirement "The command takes the Loki address" is in `openspec/specs/usage-error-ranking/spec.md`. It blocks nothing.

## Existing Tool Considered
The open tool is the Loki HTTP API (`https://github.com/grafana/loki`, AGPL-3.0, active on 2026-12-07). The alternatives check in the issue body gives the verdict `in-use`. The command already calls `query_range` through `execute_loki_query`, which takes `start` and `end`, so this change adds no second client and no dependency.

The tool lacks the page loop: one query reads at most `max_entries_limit_per_query` lines, and its `end` bound is exclusive. The change adds the loop in one place, `src/devops_cli/k8s/logql.py`, with the page rule of logcli: the next `end` is the oldest timestamp of the page plus 1 ns, and the entries that the helper already holds are dropped. Cost of the helper: about 30k tokens and half a day, because the loop and its tests already exist. The helper replaces the loop of `read_result_lines`, so the code to keep does not grow.

`logcli query --from --to --batch` is no runtime option: no image of the project holds `logcli`, and a subprocess adds a second Loki client.

The change deletes these parts of the code:
- the page loop of `read_result_lines` and its `_to_ns`, in `src/devops_cli/roadmap/version_compare.py:144-191` and `:90-91`.
- the constant `DEFAULT_USAGE_ERRORS_LOKI_LIMIT`, the parameter `loki_limit` of `build_usage_error_report`, and the field `loki_since` with its `math` import, in `src/devops_cli/telemetry/usage_error_report.py`.
- the `since` branch of the dry-run plan and the call `max(limit, DEFAULT_USAGE_ERRORS_LOKI_LIMIT)`, in `src/devops_cli/commands/telemetry.py` and `src/devops_cli/telemetry/telemetry_plans.py`.
