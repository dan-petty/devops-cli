# Proposal

## Why

When an implement Job stops before its first model call, the Service gives it a check class such as `types`. Then it starts a Job for the next item. So one fault blocks many items, with an action (`repair`) that no item needs (#11389). On 2026-12-14, 23 implement Jobs of `dan-petty/devops-cli` stopped this way in 8 hours, all with the same last line of the log. The Service blocked 23 items with the class `types`. The item replaces the open part of #10639 (closed as completed): the class of such a stop and the hold of the implement lane.

## What Changes

- The failure taxonomy gains the class `job_start_failed`, with the action `retry`. `classify_failure` (`src/devops_cli/roadmap/failure.py`) gives it when the text holds an error line of the CLI (`✗ <CODE>: ...`) and the caller supplies an empty result and 0 tokens. The names of check tools in the log no longer change that class: the log of 2026-12-14 holds a warning that quotes `# pyright: ignore[...]`. A real mypy or pyright failure of a hook keeps `types`.
- `FailureEvidence` gains `result: str | None = None` and `tokens: int | None = None`. `None` means that the caller reports no Job. The other call sites keep their class, because the new rule matches only an empty result and 0 tokens.
- In a cluster pod, the CLI prints the traceback of an unexpected error before its error line (`src/devops_cli/main.py`). Today the traceback comes last and is longer than the 40 lines that the round reads, so the round does not see the error line.
- The record of the failures in a row (field `consecutive` of `roadmap:v1:failures:<repo>`) gains three values. They are the time of the last failure, the time when a hold began, and the runner digest of the failed Job.
- 3 Jobs of the class `job_start_failed` in a row in one repository hold the implement lane of that repository. One function of the round, `_lane_limit` (`src/devops_cli/roadmap/implement/implement_submit.py`), gives the limit of the parallel Jobs: 0 while the lane is held. Other repositories keep their Jobs, because a round runs for one repository. The round logs one line that names the hold, and `devops roadmap explain` prints the hold with its cause and its start time.
- A held lane has the limit 1 when the runner image is not the image of the last failed Job, or 1 hour after the last failure. So test Jobs run one at a time, whatever `roadmap.implement.max_parallel_jobs` is. A Job that recorded tokens ends the hold. A further failure with 0 tokens keeps the hold and starts the hour again, whatever its class.
- A Job of the class `job_start_failed` is no attempt of the item. The item goes back to the Status that its plan gives, and the round gives back the attempt count. The round writes no `implement.stopped`, no `implement.failure` and no result line. No person comments `implement: retry`. Such a Job uses one continuation of the item (`roadmap.implement.continuations_per_item`). With none left, the Job is a stop as before this change, so one faulty item cannot hold the lane.
- The new gauge `devops_cli_service_implement_hold_start_timestamp_seconds` holds the start time of a hold by `repo` and `class`. A round sends it only while the lane is held.
- The documents `docs/ROADMAP_WORKFLOW.md` and `docs/CLUSTER.md` name the class, the hold and the gauge. The generated documents list the gauge and the new sentence of `devops roadmap explain`.

The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-implement-job/stops`: the class `job_start_failed`, and the Job that is no stop and no attempt of its item.
- `roadmap-implement-job/record`: the times and the runner digest of the failures in a row, the end of a hold, its gauge and the outcome counter.
- `roadmap-implement-job/runner-job`: the limit of a held lane, the test Job, the digest of a created Job, and the report of a failed start.
- `roadmap-explain`: the line of the hold.
- `command-error-exit`: the order of the traceback and the error line in a cluster pod.

## Impact

- `src/devops_cli/roadmap/failure.py` (`FailureClass`, `ACTION_BY_CLASS`, `FailureEvidence`, `_CLI_ERROR_LINE`, `_start_failed`, `classify_failure`).
- `src/devops_cli/main.py` (the order of two calls in `_delegate`).
- `src/devops_cli/roadmap/state_stores.py` (`ConsecutiveFailure`, `read_consecutive_failure`, `write_consecutive_failure`).
- `src/devops_cli/roadmap/implement/consecutive_failures.py` (`ConsecutiveFailures`, `ImplementHold`, `hold_refuses`).
- `src/devops_cli/roadmap/implement/implement_submit.py` (`_new_tokens`, `_failure_of`, `_comment`, `_report`, `_release_marks`, `_emit_implement_metrics`, `_runner_digest`, `_create`, `_lane_limit`, `run_implement_round`).
- `src/devops_cli/roadmap/explain.py` (`Explanation`, `explain_item`, `render_explanation`).
- `src/devops_cli/config/constants.py` (`CONST_ROADMAP_IMPLEMENT_START_FAILURE_STOPS`, `CONST_ROADMAP_IMPLEMENT_START_FAILURE_HOLD_SECONDS`, `CONST_SERVICE_METRIC_IMPLEMENT_HOLD_START`), `src/devops_cli/telemetry/instruments.py` (`SERVICE_IMPLEMENT_HOLD_START_TIMESTAMP`), `src/devops_cli/lang/en/messages.py` (`implement_held`, `implement_job_report_start_failed`, `explain_implement_hold`) and `src/devops_cli/lang/en/help.py` (`explain`).
- `docs/ROADMAP_WORKFLOW.md`, `docs/CLUSTER.md`, and the generated `docs/TELEMETRY.md`, `docs/CLI_REFERENCE.md` and `docs/commands/roadmap.md` (`uv run devops docs generate`).
- Tests: `tests/roadmap/test_roadmap_failure.py`, `tests/commands/test_command_error_exit.py`, `tests/roadmap/test_roadmap_state_stores.py`, `tests/roadmap/implement/test_roadmap_implement_consecutive_failures.py`, `tests/roadmap/implement/test_roadmap_implement_submit.py`, `tests/roadmap/test_roadmap_explain.py`, `tests/roadmap/test_roadmap_limit_classes.py`, `tests/telemetry/test_row_pod_series.py`.
- No new dependency, no new setting, and no new exception class. The dashboard `k8s/devops/dashboards/roadmap-service-telemetry.json` gets one panel for the new gauge, because its test reads each series of the Service. The round reads the runner digest with `ClusterJobs.template_digest` (`src/devops_cli/k8s/cluster_job_api.py`), which the release roll already calls. The role of the implement row already lets it get CronJob `devops-cli-runner`.

## Feasibility

**Premise verdict:** holds

Both faults of the issue are in the tree at the branch point (`510b0f985`, after release 0.424.6). On 2026-12-25, a probe with `uv run python` in this checkout ran the reproduction of the issue. It printed:

```
types repair
ci_infra retry
```

The first line is `classify_failure(FailureEvidence(text="return self.x()  # pyright: ignore[reportPrivateUsage]\n✗ UNEXPECTED_ERROR: any text", exit_status=1))`, the second is the same call with only the error line. `_CHECK_RULES` (`src/devops_cli/roadmap/failure.py:401-415`) holds `\bpyright\b`, and `classify_failure` (`failure.py:477-481`) reads the text before it reads `_CHECK_NAMES`.

The hold is absent: `ConsecutiveFailures` (`src/devops_cli/roadmap/implement/consecutive_failures.py`) keeps only a class and a count. Its record in Valkey holds `{"class", "count"}` (`src/devops_cli/roadmap/state_stores.py:440-467`). `run_implement_round` (`implement_submit.py`) limits the Jobs of a repository only by `roadmap.implement.max_parallel_jobs`, by the free model slots and by the memory fit. Nothing reads a hold and no class `job_start_failed` exists in `FailureClass` (`failure.py:86-118`).

A third fault came after 2026-12-14. Since pull request #10031 (merged), `_delegate` (`src/devops_cli/main.py`) prints the error line of an unexpected error and then its traceback in a cluster pod. A trial on 2026-12-25 ran the real entry point with an exception of the deadline check. The log had 157 lines, the error line was line 1, and the last 40 lines (`CONST_ROADMAP_IMPLEMENT_JOB_LOG_LINES`) did not hold it. The class was `ci_infra`, so the new rule alone never matches in production. With the two calls in the other order, the error line is the last line and the class is `job_start_failed`.

The parts that the design uses are in the tree. One `spec.source.kustomize.images` entry pins the digest of the images `service`, `runner` and `mcp-server` (`docs/CLUSTER.md:410`). The implement WorkflowTemplate runs the `runner` image (`k8s/devops/workflowtemplate-roadmap-implement.yaml:149`). `ClusterJobs.template_digest(RUNNER_TEMPLATE)` reads the digest of that image from CronJob `devops-cli-runner` (`cluster_job_api.py:595-602`, `release_roll.py:49`). The record of the failures in a row is already in Valkey (`state_stores.py:46-52`), so `devops roadmap explain` can read a hold when `roadmap.state.url` is set.

A trial build on 2026-12-25 made the whole plan before this text was final. Each name and each test of `tasks.md` comes from that build.

## Existing Tool Considered

The alternatives check of 2026-12-25 found no maintained tool for this need. `pybreaker` (https://deps.dev/pypi/pybreaker, license non-standard, last activity 2025-09-21) keeps its breaker state in one process. So it cannot share the hold between the pod that reports a Job and the pod that creates the next one. That state is already in Valkey, in the record of the failures in a row. The change adds one limit to the round and three fields to the existing record, and adds no dependency and no service.

Written cost: the trial build has about 330 added and 80 deleted lines of source and about 530 added lines of tests. The estimate is about 30,000 tokens to write, keep and fix, and about 3 hours of elapsed time.

Internal code the change deletes: none. The change extends `ConsecutiveFailures`, `classify_failure` and the round in place.
