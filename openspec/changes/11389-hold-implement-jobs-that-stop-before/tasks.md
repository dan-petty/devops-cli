# Tasks

Each test of a task fails on the base, unless the task says that it is a guard. A guard passes on the base and must stay green.

## 1. The class `job_start_failed` for a Job that stops before its first model call

Kind: behavior. Reads: `src/devops_cli/roadmap/failure.py`, `src/devops_cli/exceptions/base.py`, `src/devops_cli/main.py`, `src/devops_cli/output/console.py`. Changes: `src/devops_cli/roadmap/failure.py`, `tests/roadmap/test_roadmap_failure.py`.

- [ ] 1.1 Write the tests in `tests/roadmap/test_roadmap_failure.py`.
  - `test_the_log_of_2026_12_14_gives_job_start_failed`: `FailureEvidence(text="return self.x()  # pyright: ignore[reportPrivateUsage]\n✗ UNEXPECTED_ERROR: The request deadline must be set before the stream is iterated", exit_status=1, result="", tokens=0)` gives `FailureClass.JOB_START_FAILED`, and `action_for` gives `FailureAction.RETRY`. The same text with only the error line and the same `result=""` and `tokens=0` gives the same class. The same text of the reproduction with no `result` or `tokens` gives `FailureClass.TYPES`, the class of the base, because the two fields stay `None`.
  - `test_a_real_type_error_of_a_hook_keeps_types`: a log of a check hook with the line `src/a.py:3: error: Incompatible return value type [return-value]` and no error line of the CLI gives `FailureClass.TYPES`. A guard: it passes on the base.
  - `test_a_stop_after_a_model_call_is_no_job_start_failure`: `FailureEvidence(text="✗ UNEXPECTED_ERROR: any text", exit_status=1, result="", tokens=40)` gives `FailureClass.CI_INFRA` (not `JOB_START_FAILED`).
  - `test_a_message_without_an_error_code_is_no_job_start_failure`: `FailureEvidence(text="✗ Failed: the checks did not pass", exit_status=1, result="", tokens=0)` gives `FailureClass.CI_INFRA` (not `JOB_START_FAILED`).
  - `test_a_caller_without_result_or_tokens_is_no_job_start_failure`: `FailureEvidence(text="✗ UNEXPECTED_ERROR: any text", exit_status=1)` gives `FailureClass.CI_INFRA` (not `JOB_START_FAILED`), because the two fields stay `None`. A guard: it passes on the base and fails if the defaults of the two fields match the rule.
  - `test_the_retry_wait_of_job_start_failed_is_one_hour`: `retry_after(FailureClass.JOB_START_FAILED) == timedelta(hours=1)`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_failure.py -k "2026_12_14 or job_start_failed"` (the first and the last case fail)
- [ ] 1.2 Write the code of `design.md` decision 1 in `src/devops_cli/roadmap/failure.py`: `FailureClass.JOB_START_FAILED`, the row of `ACTION_BY_CLASS`, the row of `RETRY_AFTER` with a comment that names the 1 hour of the hold, `_CLI_ERROR_LINE = re.compile(r"^✗ [A-Z][A-Z0-9_]*: ", re.MULTILINE)` with the comment that it carries no `re.IGNORECASE`, and the rule in `classify_failure` between `_CAUSE_RULES` and `_CHECK_RULES`. Write also the two fields of `FailureEvidence` that decision 2 defines, `result: str | None = None` and `tokens: int | None = None`, because the rule reads them. In `tests/roadmap/test_roadmap_failure.py`, add `FailureClass.JOB_START_FAILED` to the classifier set of `test_the_classifier_never_returns_a_class_that_a_site_sets`. Read the docstring of `classify_failure` again: it says which rule wins.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_failure.py`
  - Verification: `$ uv run mypy src/devops_cli/roadmap/failure.py`

## 2. The evidence of a Job that spent no token

Kind: behavior. Reads: `src/devops_cli/roadmap/implement/implement_submit.py`, `src/devops_cli/roadmap/implement/implement_report.py`. Changes: `src/devops_cli/roadmap/failure.py`, `src/devops_cli/roadmap/implement/implement_submit.py`, `src/devops_cli/roadmap/implement/implement_report.py`, `tests/roadmap/implement/test_roadmap_implement_submit.py`.

- [ ] 2.1 Write the tests of the evidence in `tests/roadmap/implement/test_roadmap_implement_submit.py`, with `classify_failure` replaced by a stub that records its argument (a `def` in one test, not a module patch of the whole file).
  - `test_the_evidence_of_a_failed_job_holds_the_result_and_the_tokens`: a Job of an item that failed, spent 0 tokens (`implement.spend` absent) and left no result gives `FailureEvidence(result="", tokens=0)`.
  - `test_the_evidence_of_a_job_that_spent_tokens_holds_the_count`: the same with `implement.spend` of 40 gives `tokens=40`.
  - `test_a_stop_that_the_runner_wrote_is_no_job_start_failure`: `implement_report.stop` passes `result=ImplementResult.STOPPED.value` into the evidence.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/implement/test_roadmap_implement_submit.py -k evidence` (each case fails)
- [ ] 2.2 Write the rest of `design.md` decision 2: the move of the computation of `new_tokens` above `_failure_of` and the two keyword arguments of `_failure_of` in `src/devops_cli/roadmap/implement/implement_submit.py`, and the one argument in `src/devops_cli/roadmap/implement/implement_report.py`. The two fields of `FailureEvidence` are already written in task 1.2.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/implement tests/roadmap/test_roadmap_failure.py`
  - Verification: `$ uv run mypy src/devops_cli/roadmap`

## 3. The consecutive record holds the times and the runner digest

Kind: behavior. Reads: `src/devops_cli/roadmap/state_stores.py`, `src/devops_cli/roadmap/implement/consecutive_failures.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/telemetry/instruments.py`. Changes: the same four files, `tests/roadmap/test_roadmap_state_stores.py`, `tests/roadmap/implement/test_roadmap_implement_consecutive_failures.py`, `tests/roadmap/test_roadmap_limit_classes.py`, `tests/telemetry/test_row_pod_series.py`, `tests/telemetry/test_telemetry_instruments.py`.

- [ ] 3.1 Write the tests of the record in `tests/roadmap/test_roadmap_state_stores.py`.
  - `test_the_consecutive_record_keeps_its_times_and_its_digest`: a write of `ConsecutiveFailure("job_start_failed", 3, last_at, hold_since, digest)` reads the same five values back.
  - `test_a_consecutive_record_of_an_earlier_release_has_no_time`: the value `{"class": "types", "count": 2}` reads as `ConsecutiveFailure("types", 2)`, and `hold(...)` gives `None`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_state_stores.py -k consecutive` (each case fails)
- [ ] 3.2 Write the tests of the hold in `tests/roadmap/implement/test_roadmap_implement_consecutive_failures.py`.
  - `test_the_third_stop_in_a_row_begins_the_hold`: `failed` 3 times with `FailureClass.JOB_START_FAILED` gives `hold(repo)` with `since` equal to the time of the third stop and the digest of the call; a fourth stop keeps `since` and moves `last_at` and the digest.
  - `test_a_model_call_or_a_delivery_ends_the_hold`: `failed(repo, FailureClass.TYPES, tokens=40)` and `delivered(repo)` each leave `hold(repo)` as `None`.
  - `test_a_stop_of_another_class_without_a_model_call_keeps_the_hold`: after the third stop, `failed(repo, FailureClass.OOM, tokens=0, at=later, job_digest=other)` keeps `since` and moves `last_at` and the digest to that stop.
  - `test_hold_refuses`: `hold_refuses` gives `True` for the same digest 20 minutes after the last stop; `False` for another digest; `False` 2 hours after the last stop; `True` when the digest of the record or the argument is empty.
  - `test_the_hold_gauge_names_the_start_time`: the recorder holds `devops_cli_service_implement_hold_seconds` with `repo`, `class` and the timestamp, and 0 after a `delivered`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/implement/test_roadmap_implement_consecutive_failures.py` (the new cases fail)
- [ ] 3.3 Write the code of `design.md` decision 3: the dataclass `ConsecutiveFailure` and its JSON in `src/devops_cli/roadmap/state_stores.py`; the record, the `tokens` argument of `failed`, `hold`, `ImplementHold`, `hold_refuses`, the read of the hold at load and the gauge in `src/devops_cli/roadmap/implement/consecutive_failures.py`; the three constants in `src/devops_cli/config/constants.py`; the instrument `SERVICE_IMPLEMENT_HOLD_SECONDS` and its row of `INSTRUMENTS` in `src/devops_cli/telemetry/instruments.py`; the two `CONST_ROADMAP_` names in the `LIMITS` registry of `tests/roadmap/test_roadmap_limit_classes.py`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_state_stores.py tests/roadmap/implement/test_roadmap_implement_consecutive_failures.py tests/roadmap/test_roadmap_limit_classes.py tests/telemetry`
  - Verification: `$ uv run mypy src/devops_cli/roadmap src/devops_cli/telemetry/instruments.py`

## 4. The create path refuses a Job while the lane is held

Kind: behavior. Reads: `src/devops_cli/roadmap/implement/implement_submit.py`, `src/devops_cli/roadmap/implement/memory_fit.py`, `src/devops_cli/roadmap/job_launcher.py`, `src/devops_cli/roadmap/stage/stage_submit.py`. Changes: `src/devops_cli/exceptions/roadmap.py`, `src/devops_cli/roadmap/implement/implement_submit.py`, `src/devops_cli/lang/en/messages.py`, `tests/roadmap/implement/test_roadmap_implement_submit.py`.

- [ ] 4.1 Write the tests in `tests/roadmap/implement/test_roadmap_implement_submit.py`, over the fake cluster API that the file already uses and a consecutive record written with `write_consecutive_failure`.
  - `test_a_held_lane_creates_no_job`: a record of 3 stops of `job_start_failed` with a `last_at` of 20 minutes ago, a digest equal to the one that `template_digest` gives, and a Staged item: `run_implement_round` creates nothing, `create_workflow` is called no time, and the record of the item holds no key from the write.
  - `test_another_repository_keeps_its_job`: the same record for repository A, and a round of repository B creates the Job of its item.
  - `test_a_new_runner_image_lets_one_job_start` and `test_an_hour_after_the_last_stop_lets_one_job_start`: the digest of the record differs from `template_digest` in the first, and `last_at` is 2 hours ago in the second; each round creates 1 Job.
  - `test_the_hold_refusal_is_no_cluster_refusal`: `_create` raises `RoadmapImplementHeldError`, and `pytest.raises(ClusterJobRefusedError)` does not catch it.
  - `test_the_create_records_the_runner_digest`: the record of the created item holds `implement.job_digest` equal to the digest of `template_digest`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/implement/test_roadmap_implement_submit.py -k "held or another_repository or one_job or hold_refusal or runner_digest"` (each case fails)
- [ ] 4.2 Write the code of `design.md` decision 4: `RoadmapImplementHeldError` in `src/devops_cli/exceptions/roadmap.py`; the two reads, the raise before `service_claim` and the `JOB_DIGEST` value of `_create` in `src/devops_cli/roadmap/implement/implement_submit.py`; the `except RoadmapImplementHeldError` with one INFO line and `break` in `_submit_selected_targets`; the message `implement_held` in `src/devops_cli/lang/en/messages.py`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/implement`
  - Verification: `$ uv run mypy src/devops_cli/roadmap src/devops_cli/exceptions`

## 5. The report of a Job that stopped before its first model call counts no attempt

Kind: behavior. Reads: `src/devops_cli/roadmap/implement/implement_submit.py`, `src/devops_cli/roadmap/checkout.py`, `src/devops_cli/roadmap/status_sync.py`. Changes: `src/devops_cli/roadmap/implement/implement_submit.py`, `src/devops_cli/lang/en/messages.py`, `tests/roadmap/implement/test_roadmap_implement_submit.py`.

- [ ] 5.1 Write the tests in `tests/roadmap/implement/test_roadmap_implement_submit.py`.
  - `test_a_stop_before_a_model_call_leaves_the_item_ready`: a Job of a Staged item that the Job set to In Progress, ended Failed, with the line `✗ UNEXPECTED_ERROR: any text` in its log and `implement.spend` absent: after the report the Status is `Ready`, `implement.stopped` is not set, `implement.result` is not set, `implement.attempts` holds the value before the Job, the log holds no `roadmap job result:` line for the Job, `devops_cli_service_implement_failures_total` increased by 1 with `class="job_start_failed"`, and the consecutive record holds 1 stop with the digest of the Job.
  - `test_a_planned_item_goes_back_to_planned`: the same for an item whose plan is Planned.
  - `test_a_stop_after_a_model_call_leaves_no_hold`: the same Job with `implement.spend` of 40 and a mypy error line in the log: the class is `types`, the record holds `types` with count 1 and no `hold_since`, and the item is Blocked as before.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/implement/test_roadmap_implement_submit.py -k "before_a_model_call or back_to_planned or leaves_no_hold"` (each case fails)
- [ ] 5.2 Write the code of `design.md` decision 6: `_report_start_failed` and its call in `_report` of `src/devops_cli/roadmap/implement/implement_submit.py`, the digest and `tokens` arguments of the `ConsecutiveFailures.failed` call of `_emit_implement_metrics`, and the message `implement_job_report_start_failed` in `src/devops_cli/lang/en/messages.py`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/implement`
  - Verification: `$ uv run mypy src/devops_cli/roadmap/implement`

## 6. `devops roadmap explain` shows the hold

Kind: behavior. Reads: `src/devops_cli/roadmap/explain.py`, `src/devops_cli/commands/roadmap_items.py`, `src/devops_cli/lang/en/messages.py`. Changes: the same three files, `tests/roadmap/test_roadmap_explain.py`.

- [ ] 6.1 Write the tests in `tests/roadmap/test_roadmap_explain.py`.
  - `test_the_explain_line_names_the_hold_its_cause_and_its_start_time`: with `write_consecutive_failure` of `ConsecutiveFailure("job_start_failed", 3, last_at, hold_since, digest)` and `hold_since` equal to `2026-12-14T02:00:00Z`, `explain_item` fills `implement_hold` and `render_explanation` holds a line with `job_start_failed`, `3` and `2026-12-14T02:00:00Z`.
  - `test_no_hold_prints_no_hold_line`: a guard, it passes on the base: the output holds no line of the hold.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_explain.py -k hold` (the first case fails)
- [ ] 6.2 Write the code of `design.md` decision 7: `implement_hold` in `Explanation`, its fill in `explain_item`, its line in `render_explanation` and the sentence of the module docstring in `src/devops_cli/roadmap/explain.py`; the message `explain_implement_hold` in `src/devops_cli/lang/en/messages.py`; the docstring of `explain_cmd` in `src/devops_cli/commands/roadmap_items.py`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_explain.py tests/roadmap/test_roadmap_explain_command.py`
  - Verification: `$ uv run mypy src/devops_cli/roadmap/explain.py`

## 7. Documents and generated tables

Kind: docs. Reads: `docs/ROADMAP_WORKFLOW.md`, `docs/CLUSTER.md`, `docs/TELEMETRY.md`, `docs/CLI_REFERENCE.md`. Changes: `docs/ROADMAP_WORKFLOW.md`, `docs/CLUSTER.md`, and the files that `devops docs generate` writes.

- [ ] 7.1 In `docs/ROADMAP_WORKFLOW.md`, add the row of `job_start_failed` with the action `retry` and with the cause and the hold in the table of the failure classes that starts at line 260, and a paragraph after the table that states the rule of `classify_failure` (an error line of the CLI, a supplied empty result and 0 tokens, the tool names do not change the class), the hold of 3 stops in a row, the one test Job on a new runner image or after 1 hour, that the hold ends at a model call and a stop before a model call keeps it, and that such a stop counts no attempt of the item.
  - Verification: `$ uv run pytest -n 4 tests/docs tests/invariants/test_roadmap_workflow_doc.py`
- [ ] 7.2 In `docs/CLUSTER.md`, name the gauge `devops_cli_service_implement_hold_seconds`, the hold and the test Job in the row of the alert `RoadmapServiceImplementConsecutiveFailures` (line 148), and name the gauge in the list of the series that the pod of the Workflow `roadmap-sweep` sends over OTLP (line 55).
  - Verification: `$ uv run pytest -n 4 tests/prometheus tests/docs`
- [ ] 7.3 Run `uv run devops docs generate` and commit the files it writes, among them `docs/TELEMETRY.md` with the row of the new gauge and `docs/CLI_REFERENCE.md` with the new line of `explain`.
  - Verification: `$ uv run devops docs generate` leaves no change in the tree
  - Verification: `$ uv run pytest -n 4 tests/docs`

## 8. Checks of the branch

- [ ] 8.1 Run the static checks and the test files that this change edits.
  - Verification: `$ make lint`
  - Verification: `$ uv run pytest -n 4 tests/roadmap tests/telemetry tests/docs tests/prometheus -q`

## Workflow follow-up

- Archive the change when every task is ticked: `uv run devops openspec archive 11389-hold-implement-jobs-that-stop-before`.
- Pending an agent: run `uv run pytest -n 4 tests/roadmap/test_roadmap_failure.py tests/roadmap/implement -q` on `origin/main` after the merge, and post one comment on the item with the count of passed tests.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
- Post-merge, read the series `devops_cli_service_implement_hold_seconds` of `job="roadmap-sweep"` in Prometheus and confirm that it holds 0 while no repository is held.
