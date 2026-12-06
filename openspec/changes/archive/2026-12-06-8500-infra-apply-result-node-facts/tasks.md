# Tasks

## 1. Behavior

- [x] 1.1 Add failing tests for `INFRA_APPLY` job results and new `infra status` columns and help
  - Verification: `uv run pytest -n 0 -q tests/roadmap/test_job_result.py tests/infra/test_status.py tests/commands/test_infra_status.py tests/commands/test_infra_apply.py tests/roadmap/steps/test_roadmap_step_infra_apply.py` (failed RED before fix)
- [x] 1.2 Implement `InfraApplyResult`, `log_job_result` call in `record_apply`, and 7 node columns in `devops infra status`
  - Verification: `uv run pytest -n 4 -q tests/infra/ tests/commands/test_infra_status.py tests/commands/test_infra_apply.py tests/roadmap/steps/test_roadmap_step_infra_apply.py tests/roadmap/test_job_result.py`

## 2. Documents & Verification

- [x] 2.1 Regenerate generated docs (`docs/CLI_REFERENCE.md`, `docs/roadmap/job-success.md`), archive OpenSpec, and run `make lint`
  - Verification: `uv run devops openspec validate --all --strict && make lint`
