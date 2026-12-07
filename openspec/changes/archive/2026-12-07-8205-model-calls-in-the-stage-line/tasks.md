# Tasks

## 1. The stage line (behavior)

- [x] 1.1 Write the failing assertion `model_calls=154` in `test_an_agent_run_with_many_requests_is_one_plan_call_and_a_first_pass`, and the case of an outcome file that `publish` refuses with no `model_calls` key.
  - Verification: `$ uv run pytest tests/roadmap/stage/test_roadmap_stage_publish.py -q`
- [x] 1.2 Add `model_calls` to `StageAttempt` and set it from `outcome.requests` in `_Publish.run`.
  - Verification: `$ uv run pytest tests/roadmap/stage -q`

## 2. The contract (documents)

- [x] 2.1 Name `model_calls` and the two stage rules in the `stage` row of `JOB_RESULTS`, give the class rule in the `fix_checks` row, and run `uv run devops docs generate`.
  - Verification: `$ uv run pytest tests/docs/test_docs_job_result_bounds.py -q && uv run devops docs check`
- [x] 2.2 Validate the change artifacts.
  - Verification: `$ uv run devops openspec validate 8205-model-calls-in-the-stage-line --strict`
