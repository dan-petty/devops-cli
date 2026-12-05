# Tasks

## 1. Behavior

- [x] 1.1 Add failing tests for `JOB_RESULTS` generation, `JOB_GRADES` trend constants, nested `CONFIGURATION.md` rows/bounds, and stale block checks
  - Verification: `$ uv run pytest -n 0 tests/docs/test_docs_job_result_bounds.py`
- [x] 1.2 Add `JOB_RESULTS`, public trend constants, synced `JOB_RESULTS`/`JOB_GRADES` blocks, and nested schema rows in `DocGenerator`
  - Verification: `$ uv run pytest -n 0 tests/docs/`

## 2. Documents

- [x] 2.1 Regenerate docs, wrap `JOB_RESULTS` in `docs/roadmap/job-success.md`, remove hand copies, and verify `make lint`
  - Verification: `$ uv run devops docs generate && uv run devops docs check && make lint`
