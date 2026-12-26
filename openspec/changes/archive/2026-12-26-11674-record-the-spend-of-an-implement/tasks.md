# Tasks

## 1. Behavior: the agent runner returns a stop report with spend after an unexpected error

Kind: behavior. Reads: `src/devops_cli/roadmap/phases/agent.py`, `src/devops_cli/roadmap/implement/implement_phases.py`, `src/devops_cli/roadmap/implement/implement_report.py`, `src/devops_cli/roadmap/failure.py`, `src/devops_cli/roadmap/implement/consecutive_failures.py`, `tests/roadmap/phases/test_roadmap_phase_agent.py`, `tests/roadmap/implement/test_roadmap_implement_phases.py`, `tests/roadmap/implement/test_roadmap_implement_submit.py`. Changes: `src/devops_cli/roadmap/phases/agent.py`, `tests/roadmap/phases/test_roadmap_phase_agent.py`, `tests/roadmap/implement/test_roadmap_implement_phases.py`, `tests/roadmap/implement/test_roadmap_implement_submit.py`.

- [x] 1.1 In `tests/roadmap/phases/test_roadmap_phase_agent.py`, add the three tests below. Use the existing `_run` helper, the existing `repo` and `process_fake` fixtures and the `Hooks` fake, and `ModelScript` (`tests/support/model_script.py`). The model raises an error only on the request after a completed call, as in `ModelScript(tool_call("shell", command="ls"), RuntimeError("boom"))`.
  - `test_an_unexpected_error_after_a_model_call_returns_a_report_with_its_spend`: assert that `_run(script, repo)` returns, that `report.failure is FailureClass.CI_INFRA`, that `"RuntimeError"` is in `report.reason`, and that `report.spend.input_tokens > 0` and `report.spend.output_tokens > 0`.
  - `test_an_unexpected_error_before_the_first_model_call_raises`: with `ModelScript(RuntimeError("boom"))`, assert that `_run` raises `RuntimeError`.
  - `test_a_refused_key_after_a_model_call_raises`: with `ModelScript(tool_call("shell", command="ls"), ModelHTTPError(401, "example-model", {}))`, which `model_call_error` turns into `AICredentialsError` (`src/devops_cli/roadmap/agent_run.py:98-102`), assert that `_run` raises `AICredentialsError`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/phases/test_roadmap_phase_agent.py -k "unexpected_error or refused_key_after_a_model_call"` fails on the first test before task 1.4.
- [x] 1.2 In `tests/roadmap/implement/test_roadmap_implement_phases.py`, add `test_a_crash_after_a_model_call_records_the_spend`. Use the `job_world` fixture and the `_prepare`, `_agent` and `_publish` helpers in that file. Make the agent run of `_agent` complete one model call and then fail with an unexpected error: either a `ModelScript` reply that raises on its second request, or a monkeypatch of `devops_cli.roadmap.phases.agent._uncommitted` that raises `RuntimeError` after the first turn. Call `_publish` after the agent phase. Assert that `_record(world)` holds `implement.spend` with the input and output tokens of the call above 0, `implement.result` equal to `"stopped"` and `implement.failure` equal to `"ci_infra"`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/implement/test_roadmap_implement_phases.py -k a_crash_after_a_model_call` fails before task 1.4.
- [x] 1.3 In `tests/roadmap/implement/test_roadmap_implement_submit.py`, add the three tests below. Use the existing `store`, `stage_repo`, `api`, `kube` and `config` fixtures, the `_round`, `_ready_item` and `_fail_at_the_start` helpers, and `store.set_marks` to write `ImplementRecordKey.SPEND` on the item. The log of the failed Job holds the line of a tool call (`MESSAGES.roadmap.agent_tool_call`) and `ERROR_LINE`.
  - `test_a_job_with_recorded_spend_and_no_result_is_no_start_failure`: write `implement.spend` with input and output tokens above 0 to the item, fail its Job with no result, and assert that the record holds `implement.failure` equal to `"ci_infra"`, and that the result line and the failure counter of the class `job_start_failed` do not grow.
  - `test_three_spent_crashes_in_a_row_hold_no_lane`: set `roadmap.implement.continuations_per_item` to 4, write a spend above 0, fail 3 Jobs in a row with no result and run the round again. Assert that `get_consecutive_failures().hold(STAGE_REPO)` is None and that the round creates the Job of the next due item.
  - `test_a_job_with_no_spend_and_no_result_keeps_job_start_failed_and_the_hold`: the existing `_fail_at_the_start` path with no spend asserts the result line holds `job_start_failed` and `tokens=0`, and that 3 such Jobs in a row hold the lane.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/implement/test_roadmap_implement_submit.py -k "recorded_spend_and_no_result or three_spent_crashes or no_spend_and_no_result"` passes only after task 1.4; the second and third tests guard the classifier and the hold that this change does not touch.
- [x] 1.4 In `src/devops_cli/roadmap/phases/agent.py`, change the block of `run_agent` that calls `_checked` inside `attempt_context`. Add `except (AICredentialsError, GitHubUnauthenticatedError, ServiceStoppingError): raise` first, then `except Exception as exc` with `# noqa: BLE001` and the reason on its line. In the second handler, `raise` again when `conversation.usage.requests == 0`; else set `report = AgentReport(reason=f"{type(exc).__name__}: {bounded_text(str(exc))}", failure=FailureClass.CI_INFRA)`. Keep the `finally` with `ImplementUsageLedger().drain(home)` and the final `return report.model_copy(update=...)`, so the report holds the warnings, the spend and the tool statistics. Import `GitHubUnauthenticatedError` and `ServiceStoppingError` where the module imports its other exception classes. Extend the docstring of `run_agent` with the new behavior.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/phases/test_roadmap_phase_agent.py -k "unexpected_error or refused_key_after_a_model_call"` passes.
- [x] 1.5 Run the three test files of this group and confirm they pass.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/phases/test_roadmap_phase_agent.py tests/roadmap/implement/test_roadmap_implement_phases.py tests/roadmap/implement/test_roadmap_implement_submit.py`

## 2. Checks: confirm the changed files and the change delta

Kind: other.

- [x] 2.1 Run the linter, the type check and the formatting of the changed Python files and confirm they report no finding.
  - Verification: `$ uv run ruff check src/devops_cli/roadmap/phases/agent.py tests/roadmap/phases/test_roadmap_phase_agent.py tests/roadmap/implement/test_roadmap_implement_phases.py tests/roadmap/implement/test_roadmap_implement_submit.py && uv run ruff format --check src/devops_cli/roadmap/phases/agent.py && uv run mypy src/devops_cli/roadmap/phases/agent.py`
- [x] 2.2 Validate the change with strict validation and confirm it passes with no finding.
  - Verification: `$ openspec validate 11674-record-the-spend-of-an-implement --strict`

## Workflow follow-up

- Archive the change after every task is ticked: `uv run devops openspec archive 11674-record-the-spend-of-an-implement`.
- Pending an agent: after the merge, run `uv run pytest -n 4 tests/roadmap/phases/test_roadmap_phase_agent.py -k "unexpected_error or refused_key_after_a_model_call"` and `uv run pytest -n 4 tests/roadmap/implement/test_roadmap_implement_submit.py -k "recorded_spend_and_no_result or three_spent_crashes or no_spend_and_no_result"` on `origin/main`, and post in one comment on #11674 that these tests pass.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
