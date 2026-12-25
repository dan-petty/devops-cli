# Tasks

Each new test fails on the base, unless the task says that it is a guard. A guard passes on the base and must stay green.

## 1. The class `job_start_failed`

Kind: behavior. Reads: `src/devops_cli/roadmap/failure.py`, `src/devops_cli/output/console.py`. Changes: `src/devops_cli/roadmap/failure.py`, `tests/roadmap/test_roadmap_failure.py`.

- [x] 1.1 Write the tests in `tests/roadmap/test_roadmap_failure.py`. The helper `_ended_job(text, *, result="", tokens=0)` gives the class of a Job that exited with status 1. `ERROR_LINE` is `✗ UNEXPECTED_ERROR: The request deadline must be set before the stream is iterated`, and `EXCERPT_11389` is the line `    return self.x()  # pyright: ignore[reportPrivateUsage]` and then `ERROR_LINE`.
  - `test_the_log_of_2026_12_14_gives_job_start_failed`: `EXCERPT_11389` and `ERROR_LINE` each give `FailureClass.JOB_START_FAILED`, and `action_for` gives `FailureAction.RETRY`.
  - `test_a_log_that_shows_no_start_failure_keeps_its_class`, with these cases: `EXCERPT_11389` with no result and no tokens, and with no tokens, gives `types`; `ERROR_LINE` with 40 tokens, and with the result `stopped`, gives `ci_infra`; `✗ Failed: the checks did not pass` gives `ci_infra`; the line `MemoryError` before `ERROR_LINE` gives `oom`; the line `src/a.py:3: error: Incompatible return value type [return-value]` gives `types`.
  - `test_the_classifier_never_returns_a_class_that_a_site_sets` compares the classes with the whole of `FailureClass`. Add `FailureClass.JOB_START_FAILED` to its set, beside `FailureClass.READ_ONLY_PATH`, because the tests of this task give that class.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_failure.py` (fails before 1.2, passes after)
- [x] 1.2 Write the code of `design.md` decision 1 in `src/devops_cli/roadmap/failure.py`: the enum member, the row of `ACTION_BY_CLASS`, the two fields of `FailureEvidence` with their sentence in the docstring, `_CLI_ERROR_LINE`, `_start_failed` and its place in `classify_failure`. Name the order of the rules in the docstring of `classify_failure`. Add no row to `RETRY_AFTER`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_failure.py`
  - Verification: `$ uv run mypy src/devops_cli/roadmap/failure.py`

## 2. The error line is the last line of a pod log

Kind: behavior. Reads: `src/devops_cli/main.py`. Changes: `src/devops_cli/main.py`, `tests/commands/test_command_error_exit.py`.

- [x] 2.1 In `test_unexpected_exception_at_cli_boundary_in_cluster_prints_traceback` of `tests/commands/test_command_error_exit.py`, assert that the last line of the output is `✗ UNEXPECTED_ERROR: cluster job exploded`.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_command_error_exit.py` (fails before 2.2, passes after)
- [x] 2.2 Write the code of `design.md` decision 2: in `_delegate` of `src/devops_cli/main.py`, call `_print_unexpected_traceback` before `print_error`, with a comment that gives the reason and #11389.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_command_error_exit.py`
  - Verification: `$ uv run mypy src/devops_cli/main.py`

## 3. The record holds the times, the runner digest and the hold

Kind: behavior. Reads: `src/devops_cli/roadmap/state_stores.py`, `src/devops_cli/roadmap/implement/consecutive_failures.py`. Changes: these two files, `src/devops_cli/config/constants.py`, `tests/roadmap/test_roadmap_state_stores.py`, `tests/roadmap/implement/test_roadmap_implement_consecutive_failures.py`, `tests/roadmap/test_roadmap_limit_classes.py`.

- [x] 3.1 Write the tests of the record in `tests/roadmap/test_roadmap_state_stores.py`.
  - `test_the_consecutive_record_keeps_its_times_and_its_digest`: a write of `ConsecutiveFailure("job_start_failed", 3, last_at, hold_since, digest)` reads as an equal record.
  - `test_a_consecutive_record_that_another_release_wrote`: the value `{"class": "types", "count": 2}` reads as `ConsecutiveFailure("types", 2)`; a value with no count and a value that is no JSON read as None; `hold` gives None for each.
  - `test_failure_ledger_and_consecutive_failures_in_valkey_and_fail_closed` compares the raw JSON with a class and a count. Compare only these two keys, because the record now has more.
- [x] 3.2 Write the tests of the hold in `tests/roadmap/implement/test_roadmap_implement_consecutive_failures.py`. The fixture `tracker` gives one tracker on a fake Valkey and one with no Valkey.
  - `test_the_third_stop_in_a_row_begins_the_hold`: 2 failures of `job_start_failed` give no hold; the third one gives `ImplementHold(since, last_at, job_digest)` with its time and digest; a fourth one keeps `since` and moves the other two; another repository has no hold.
  - `test_three_stops_of_another_class_begin_no_hold`: 3 failures of `ci_infra` give no hold.
  - `test_a_stop_of_another_class_without_a_token_keeps_the_hold`: after the third failure, a failure of `oom` with 0 tokens keeps `since` and moves `last_at` and the digest.
  - `test_a_model_call_or_a_delivery_ends_the_hold`: a failure of `types` with 40 tokens ends the hold; 3 more failures begin one again, and `delivered` ends it.
  - `test_hold_refuses`, with the time since the last failure: the same digest after 20 and after 59 minutes gives True; another digest after 20 minutes gives False; the same digest after 60 minutes gives False; an empty digest in the record or None as the argument after 20 minutes gives True; no digest after 60 minutes gives False.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_state_stores.py tests/roadmap/implement/test_roadmap_implement_consecutive_failures.py` (fails before 3.3, passes after)
- [x] 3.3 Write the code of `design.md` decisions 4 and 9: `ConsecutiveFailure` and its read and write in `src/devops_cli/roadmap/state_stores.py`; `ImplementHold`, `hold_refuses`, `_hold_since`, `hold` and the new arguments of `failed` in `src/devops_cli/roadmap/implement/consecutive_failures.py`; the two `CONST_ROADMAP_` constants in `src/devops_cli/config/constants.py`; their two rows, with the class `kept`, in `LIMITS` of `tests/roadmap/test_roadmap_limit_classes.py`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_state_stores.py tests/roadmap/implement/test_roadmap_implement_consecutive_failures.py tests/roadmap/test_roadmap_limit_classes.py`
  - Verification: `$ uv run mypy src/devops_cli/roadmap/state_stores.py src/devops_cli/roadmap/implement/consecutive_failures.py`

## 4. The report counts no attempt for a Job that failed at its start

Kind: behavior. Reads: `src/devops_cli/roadmap/implement/implement_submit.py`, `src/devops_cli/roadmap/checkout.py`. Changes: `src/devops_cli/roadmap/implement/implement_submit.py`, `src/devops_cli/lang/en/messages.py`, `tests/roadmap/implement/test_roadmap_implement_submit.py`.

- [x] 4.1 Write the tests in `tests/roadmap/implement/test_roadmap_implement_submit.py`. The helper `_fail_at_the_start(store, repo, kube, log=..., index=0)` ends a Workflow as Failed with a log and runs the round that reports it.
  - `test_a_start_failure_counts_no_attempt_of_its_item`, for a Staged item (Ready) and a Planned item (Planned): the record holds 2 attempts, and the create makes it 3. After the report, the Status is Ready or Planned, the claim of the Service is gone, `implement.job_state` is `failed`, `implement.attempts` is `2`, `implement.continuations` is `1`, and the record holds no `implement.stopped`, `implement.failure` or `implement.result`. The Jobs counter with `result="failed"`, the failures counter and the gauge of the failures in a row are 1 for the class. The log holds no `roadmap job result:` line. The comment holds the error line and the class, and not the word `Blocked`.
  - `test_a_start_failure_of_a_closed_item_writes_no_comment`: the item closed during the run. It has no comment and no Status, `implement.job_state` is `failed`, and the gauge of the failures in a row is 1.
  - `test_an_item_that_changes_during_the_report_keeps_its_status_and_the_class_of_its_job`: the log quotes `# pyright: ignore` and ends with the error line, and the item changes while the round releases its claim. In Review with 0 tokens counts as `job_start_failed`. In Review with 40 tokens counts as `types`, which fails when the round counts the tokens again after the release. A stop that the runner writes with the class `provider` counts as `provider`. The round keeps the Status of each item.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/implement/test_roadmap_implement_submit.py -k "start_failure or changes_during_the_report"` (fails before 4.2, passes after)
- [x] 4.2 Write the code of `design.md` decisions 3 and 7 in `src/devops_cli/roadmap/implement/implement_submit.py`: `_new_tokens`, the argument `tokens` of `_failure_of`, the marks of `_release_marks`, the Status, the comment, the missing result line, and the arguments `tokens` and `job_digest` of the `failed` call in `_emit_implement_metrics`. Add the message `implement_job_report_start_failed` to `src/devops_cli/lang/en/messages.py`. `_report` stays at the complexity limit of 10.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/implement/test_roadmap_implement_submit.py`
  - Verification: `$ uv run mypy src/devops_cli/roadmap/implement/implement_submit.py`
  - Verification: `$ uv run ruff check src/devops_cli/roadmap/implement/implement_submit.py`
- [x] 4.3 Limit the Jobs that one item can use. Write `test_one_item_whose_jobs_all_fail_at_their_start_leaves_the_lane_to_the_next_item`: with the limit of 2 continuations, the third Job of the first due item is a stop, the test Job of the held lane runs on the other item, and its 40 tokens end the hold. Then write `next_continuation` in `src/devops_cli/roadmap/stop_clear.py`, which `_continue_decision` also uses, and `_start_continuation` in `src/devops_cli/roadmap/implement/implement_submit.py`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/implement/test_roadmap_implement_submit.py -k "leaves_the_lane"` (fails before the code, passes after)
  - Verification: `$ uv run mypy src/devops_cli/roadmap/stop_clear.py src/devops_cli/roadmap/implement/implement_submit.py`

## 5. A held lane has a limit of no Job or of one test Job

Kind: behavior. Reads: `src/devops_cli/roadmap/implement/implement_submit.py`, `src/devops_cli/k8s/cluster_job_api.py`, `src/devops_cli/roadmap/pause.py`. Changes: `src/devops_cli/roadmap/implement/implement_submit.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/telemetry/instruments.py`, `src/devops_cli/lang/en/messages.py`, `tests/roadmap/implement/test_roadmap_implement_submit.py`, `tests/telemetry/test_row_pod_series.py`, `docs/TELEMETRY.md`.

- [x] 5.1 Write the tests in `tests/roadmap/implement/test_roadmap_implement_submit.py`. The helper `_hold_lane(ago=..., repo=..., digest=...)` records 3 failures in a row, the last one `ago`.
  - `test_three_start_failures_in_a_row_hold_the_lane`: 3 Jobs of one item fail at their start, and the next round creates no Job. The item is Ready.
  - `test_a_held_lane_creates_no_job_and_writes_nothing_on_the_item`: 20 minutes after the last failure with the same image, the round creates no Job, and the record and the Status of the item do not change. The gauge of the hold holds the start time, and the log holds the line `implement_held`.
  - `test_a_hold_of_another_repository_holds_no_job_and_sends_no_series`: the round creates its Job, and the export holds no series of the gauge.
  - `test_a_held_lane_runs_one_test_job_at_a_time`, for a new image and for a last failure of 2 hours ago: `max_parallel_jobs` is 2 and two items with disjoint change sets are due. The round creates exactly one Job, and the next round, while that Job runs, creates no second Job. It fails with the limit of the setting.
  - `test_a_test_job_that_fails_at_its_start_keeps_the_hold`: the test Job of a new image fails at its start. The hold keeps its start time, holds the digest of the new image, and the next round creates no Job.
  - `test_a_test_job_with_a_model_call_ends_the_hold`: the test Job recorded 40 tokens and its log holds a mypy error. The item is Blocked with the class `types`, and the lane is not held.
  - `test_a_missing_cronjob_keeps_a_held_lane_held`: 20 minutes after the last failure and with no CronJob, the round creates no Job. A guard for the read of the digest.
  - `test_the_record_of_a_created_job_holds_the_digest_of_the_runner_image`: `implement.job_digest` holds the digest of the CronJob.
  - `test_a_missing_cronjob_does_not_block_creating_an_implement_workflow` (a guard) also asserts that the record holds no `implement.job_digest`.
  - In `tests/telemetry/test_row_pod_series.py`, add `SERVICE_IMPLEMENT_HOLD_START_TIMESTAMP` to `ROW_POD_GAUGES`. The limit of 149 series in that file does not change.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/implement/test_roadmap_implement_submit.py -k "lane or test_job or digest_of_the_runner_image"` (fails before 5.2, passes after)
- [x] 5.2 Write the code of `design.md` decisions 5, 6 and 8: `_runner_digest`, its value in `_create`, `_lane_limit` and its call in `run_implement_round` of `src/devops_cli/roadmap/implement/implement_submit.py`; the paragraph on the hold in the module docstring, and the docstring of `run_implement_round`, which no longer names a missing CronJob as an error; `CONST_SERVICE_METRIC_IMPLEMENT_HOLD_START` in `src/devops_cli/config/constants.py`; the instrument, its row of `INSTRUMENTS` and its name in `__all__` of `src/devops_cli/telemetry/instruments.py`; the message `implement_held`. Then run `uv run devops docs generate`, which adds the gauge to `docs/TELEMETRY.md`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/implement tests/telemetry`
  - Verification: `$ uv run mypy src/devops_cli/roadmap/implement src/devops_cli/telemetry/instruments.py`

## 6. `devops roadmap explain` prints the hold

Kind: behavior. Reads: `src/devops_cli/roadmap/explain.py`, `src/devops_cli/roadmap/pause.py`. Changes: `src/devops_cli/roadmap/explain.py`, `src/devops_cli/lang/en/messages.py`, `src/devops_cli/lang/en/help.py`, `tests/roadmap/test_roadmap_explain.py`, and the files that `devops docs generate` writes.

- [x] 6.1 Write `test_explain_names_the_hold_of_the_implement_lane` in `tests/roadmap/test_roadmap_explain.py`: before the hold, the report has no line of a hold. After 3 failures at 2026-12-14T02:00:00Z, it holds the line `Implement lane of the repository: held since 2026-12-14T02:00:00Z, cause job_start_failed.`, and the verdict of the implement job is the same.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_explain.py -k hold_of_the_implement_lane` (fails before 6.2, passes after)
- [x] 6.2 Write the code of `design.md` decision 8 for the command: `implement_hold` of `Explanation`, its value in `explain_item`, its line in `render_explanation` and the sentence of the module docstring in `src/devops_cli/roadmap/explain.py`; the message `explain_implement_hold` in `src/devops_cli/lang/en/messages.py`; the sentence of the command in `explain` of `src/devops_cli/lang/en/help.py`. Then run `uv run devops docs generate`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_explain.py tests/roadmap/test_roadmap_explain_command.py`
  - Verification: `$ uv run mypy src/devops_cli/roadmap/explain.py`

## 7. Documents

Kind: docs. Reads: `docs/ROADMAP_WORKFLOW.md`, `docs/CLUSTER.md`. Changes: the same two files.

- [x] 7.1 In `docs/ROADMAP_WORKFLOW.md`, add the row of `job_start_failed` to the table of "The failure classes" and two paragraphs after the table: the rule of the class with the Job that is no attempt, and the hold with its test Jobs and its end. In "The stop and retry path", item 3, say that a Job of this class is no stop.
  - Verification: `$ uv run pytest -n 4 tests/invariants/test_roadmap_workflow_doc.py`
- [x] 7.2 In `docs/CLUSTER.md`, add the gauge to the list of the series in "Roadmap service", step 12, and add the hold, the test Job and the command `devops roadmap explain` to the row of the alert `RoadmapServiceImplementConsecutiveFailures`.
  - Verification: `$ uv run devops docs check`

## 8. Checks of the branch

Kind: checks. Changes: no file.

- [x] 8.1 Run the static checks and the tests of the changed areas.
  - Verification: `$ make lint`
  - Verification: `$ uv run pytest -n 4 tests/roadmap/implement tests/roadmap/test_roadmap_failure.py tests/telemetry tests/docs tests/invariants`

## Workflow follow-up

- Archive the change when every task is ticked: `uv run devops openspec archive 11389-hold-implement-jobs-that-stop-before`.
- Pending an agent: after the release that holds the change, query `devops_cli_service_implement_hold_start_timestamp_seconds{job="roadmap-sweep"}` in Prometheus, and `increase(devops_cli_service_implement_failures_total{class="job_start_failed"}[24h] anchored)`. The first query gives no series while no lane is held. Post both results in one comment on the item.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
