# Proposal

## Why

When an implement Job stops before its first model call, the Service gives it a check class such as `types` and starts the next Job for the next item, so one fault blocks many items with an action (`repair`) that no item needs (#11389). On 2026-12-14, 23 implement Jobs of `dan-petty/devops-cli` stopped this way in 8 hours, all with the same last line of the log, and 23 items were Blocked with the class `types`. The item replaces the part of #10639 (closed as completed) that was not built: the class of a stop before the first model call and the hold of the implement lane.

## What Changes

- The failure taxonomy gains the class `job_start_failed`, with the action `retry`. `classify_failure` (`src/devops_cli/roadmap/failure.py`) gives it when the evidence holds a line of an error of the CLI (`✗ <CODE>: ...`), the caller supplies an empty result and 0 tokens, and the Job made no model call. The names of check tools in the log no longer change that class: the log of 2026-12-14 holds a warning that quotes `# pyright: ignore[...]`. A real mypy or pyright failure of a hook keeps `types`.
- `FailureEvidence` gains `result: str | None = None` and `tokens: int | None = None`. `None` means that the caller supplied no value for the Job report. The other call sites keep their class, because the new rule matches only supplied values of an empty result and 0 tokens. design.md, Risks, lists those call sites.
- The consecutive failure record of `roadmap:v1:failures:<repo>` gains the time of the last stop, the time a hold began and the digest of the runner image of the Job that stopped. The new gauge `devops_cli_service_implement_hold_seconds` holds the start time of a hold by `repo` and `class`, or 0 when the lane is not held.
- After 3 stops of the class `job_start_failed` in a row in one repository, the create path of the implement round (`src/devops_cli/roadmap/implement/implement_submit.py`) creates no implement Job for that repository. Other repositories keep their Jobs, because a round runs for one repository. The round logs one line that names the hold, and `devops roadmap explain` prints the hold with its cause and its start time.
- While the hold is active, one test Job runs when the digest of the runner image differs from the digest that the held Jobs ran, or 1 hour after the last stop. A model call of that Job ends the hold. A further stop before a model call keeps it and restarts the hour, also when the class of that stop is another class.
- A stop of the class `job_start_failed` is no attempt of the item: the item goes back to the Status that its plan gives, the round gives back the attempt count, and it writes no `implement.stopped`, no `implement.result` and no result line. No person comments `implement: retry`.
- The documents `docs/ROADMAP_WORKFLOW.md` and `docs/CLUSTER.md` name the class, the hold and the gauge, and the generated telemetry table lists the gauge.
- The change alters what a round creates, what a user reads in `devops roadmap explain` and which series the Service exports, so it carries spec deltas for `roadmap-implement-job/stops`, `roadmap-implement-job/record` and `roadmap-implement-job/runner-job`. It fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-implement-job/stops`: the class `job_start_failed` and the stop that counts no attempt of its item.
- `roadmap-implement-job/record`: the consecutive failure record with its times and its runner digest, and the hold gauge.
- `roadmap-implement-job/runner-job`: the create path that refuses a Job while the lane is held, the one test Job, and the report of a Job that stopped before its first model call.

## Impact

- `src/devops_cli/roadmap/failure.py` (`FailureClass`, `ACTION_BY_CLASS`, `RETRY_AFTER`, `FailureEvidence`, `_CLI_ERROR_LINE`, `classify_failure`).
- `src/devops_cli/roadmap/implement/consecutive_failures.py` (`ConsecutiveFailures`, `ImplementHold`, `hold_refuses`).
- `src/devops_cli/roadmap/state_stores.py` (`ConsecutiveFailure`, `read_consecutive_failure`, `write_consecutive_failure`).
- `src/devops_cli/roadmap/implement/implement_submit.py` (`_create`, `_submit_selected_targets`, `_report`, `_failure_of`, `_release_marks`, `_emit_implement_metrics`, `_report_start_failed`).
- `src/devops_cli/exceptions/roadmap.py` (`RoadmapImplementHeldError`).
- `src/devops_cli/roadmap/explain.py` (`Explanation`, `explain_item`, `render_explanation`) and `src/devops_cli/commands/roadmap_items.py` (`explain_cmd` docstring).
- `src/devops_cli/config/constants.py` (`CONST_ROADMAP_IMPLEMENT_START_FAILURE_STOPS`, `CONST_ROADMAP_IMPLEMENT_START_FAILURE_HOLD_SECONDS`, `CONST_SERVICE_METRIC_IMPLEMENT_HOLD_SECONDS`), `src/devops_cli/telemetry/instruments.py` (`SERVICE_IMPLEMENT_HOLD_SECONDS`), `src/devops_cli/lang/en/messages.py` (the new lines of the comment and of `devops roadmap explain`).
- `docs/ROADMAP_WORKFLOW.md`, `docs/CLUSTER.md`, and the generated `docs/TELEMETRY.md` and `docs/CLI_REFERENCE.md` (`uv run devops docs generate`).
- Tests: `tests/roadmap/test_roadmap_failure.py`, `tests/roadmap/test_roadmap_state_stores.py`, `tests/roadmap/implement/test_roadmap_implement_consecutive_failures.py`, `tests/roadmap/implement/test_roadmap_implement_submit.py`, `tests/roadmap/test_roadmap_explain.py`, `tests/roadmap/test_roadmap_limit_classes.py`, `tests/telemetry/test_row_pod_series.py`.
- No new dependency. The hold reads the runner image digest through `ClusterJobs.template_digest` (`src/devops_cli/k8s/cluster_job_api.py:595`), which the release roll already calls.

## Feasibility

**Premise verdict:** holds

Both faults are in the tree at the branch point (`510b0f985`, after release 0.424.6). A probe with `uv run python` in this checkout ran the reproduction of the issue on 2026-12-25 and printed it:

```
types repair
ci_infra retry
```

The first line is `classify_failure(FailureEvidence(text="return self.x()  # pyright: ignore[reportPrivateUsage]\n✗ UNEXPECTED_ERROR: any text", exit_status=1))`, the second is the same call with only the error line. `_CHECK_RULES` (`src/devops_cli/roadmap/failure.py:401-415`) holds `\bpyright\b`, and `classify_failure` (`failure.py:477-481`) reads the text before it reads `_CHECK_NAMES`.

The hold is absent: `ConsecutiveFailures` (`src/devops_cli/roadmap/implement/consecutive_failures.py`) keeps only a class and a count, its record in Valkey holds `{"class", "count"}` (`src/devops_cli/roadmap/state_stores.py:440-467`), and `_create` (`implement_submit.py:764-825`) refuses a Job only for the memory fit (`require_fit`, `src/devops_cli/roadmap/implement/memory_fit.py:73-83`) and the maintenance pause. Nothing reads a hold and no class `job_start_failed` exists in `FailureClass` (`failure.py:86-118`).

The parts that the design uses are in the tree: the runner image digest of the release is pinned for `service`, `runner` and `mcp-server` by one `spec.source.kustomize.images` entry (`docs/CLUSTER.md:410`), the implement WorkflowTemplate runs the `runner` image (`k8s/devops/workflowtemplate-roadmap-implement.yaml:149`), and `ClusterJobs.template_digest(RUNNER_TEMPLATE)` reads the digest of that image from CronJob `devops-cli-runner` (`cluster_job_api.py:595-602`, `release_roll.py:49`). The consecutive failure record is already read and written through Valkey (`state_stores.py:46-52`), so `devops roadmap explain` can read a hold when `roadmap.state.url` is set.

## Existing Tool Considered

The alternatives check of 2026-12-25 found no maintained tool for this need. `pybreaker` (https://deps.dev/pypi/pybreaker, license non-standard, last activity 2025-09-21) keeps its breaker state in one process, so it cannot share the hold between the sweep pod that reports a Job and the round that creates the next one; that state already lives in Valkey with the consecutive failure record. The change adds one rule to the create path and one field set to the existing record, and adds no dependency and no service.

Written cost: about 150 added and 40 deleted lines of source and about 300 added lines of tests, about 12,000 tokens to write, keep and fix, and about 2 hours of elapsed time.

Internal code the change deletes: none. The change extends `ConsecutiveFailures`, `classify_failure` and `_create` in place.
