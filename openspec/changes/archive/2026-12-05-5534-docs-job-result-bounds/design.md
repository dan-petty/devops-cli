# Design

## Decisions

1. **Typed job result table (`JOB_RESULTS`)**: Declare `JobResultContract` entries in `job_result.py` covering every `RoadmapJob`, reading intended results directly from `SUCCESS_RESULTS`, infra classes from `INFRA_CLASSES`, charset from `_NAME.pattern`, and first-pass rules from `FIRST_PASS`.
2. **Reuse `sync_marker_block` in `DocGenerator.synced_blocks()`**: Sync `JOB_RESULTS` in `docs/roadmap/job-success.md` with the existing `sync_marker_block` helper rather than duplicating marker partitioning.
3. **Public trend constants rendered in `JOB_GRADES`**: Promote `TOP_CLASSES`, `MIN_VERSION_ATTEMPTS`, `BROKEN_ATTEMPTS`, `INFRA_ATTEMPTS`, and `INFRA_SHARE` in `job_grade_report.py` and append the generated summary inside `render_grade_table()` so `JOB_GRADES` owns all grade thresholds.
4. **Schema-driven nested rows in `CONFIGURATION.md`**: Recursively emit dotted rows for nested `BaseModel` settings under each section and extract `minimum`, `maximum`, `exclusiveMinimum`, and `exclusiveMaximum` from `model_json_schema()`.

## Rejected alternatives

- **Cog (`cogapp`) inline doc scripts**: Rejected by ADR 0025 and lacks Pydantic JSON schema / job table support.
- **Hand-parsing `Field` metadata**: Rejected because Pydantic `model_json_schema()` already normalizes numeric bounds.
