# Proposal: 5534-docs-job-result-bounds

## Why

`docs/roadmap/job-success.md` and `docs/CONFIGURATION.md` duplicate values owned by Python code: the result line format, job result contracts, trend thresholds, and nested setting bounds (#5534). Generating them from typed tables and Pydantic schemas removes drift across releases.

## What changes

- Add typed `JobResultContract` and `JOB_RESULTS` table plus `render_job_results_block` to `src/devops_cli/roadmap/job_result.py`.
- Expose `TOP_CLASSES`, `MIN_VERSION_ATTEMPTS`, `BROKEN_ATTEMPTS`, `INFRA_ATTEMPTS`, and `INFRA_SHARE` as public constants in `src/devops_cli/roadmap/job_grade_report.py` and render them inside `JOB_GRADES`.
- Extend `DocGenerator.synced_blocks()` to sync `JOB_RESULTS` via `sync_marker_block` in `docs/roadmap/job-success.md`, removing hand copies outside markers.
- Expand nested Pydantic settings models recursively in `DocGenerator.generate_configuration_docs()` with field type, default, and bounds from `model_json_schema()`.

## Impact

- `src/devops_cli/roadmap/job_result.py`
- `src/devops_cli/roadmap/job_grade.py`
- `src/devops_cli/roadmap/job_grade_report.py`
- `src/devops_cli/docs/generator.py`
- `docs/roadmap/job-success.md`, `docs/CONFIGURATION.md`
