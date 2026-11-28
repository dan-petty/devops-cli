# Design

## Decisions
- Keep a hand-set constant `PIPELINE_VERSION: Final[int] = 1` in `src/devops_cli/roadmap/job_result.py` rather than hashing code at build time or reusing `__version__`, so pipeline bumps reflect behavioral changes to jobs/predicates.
- Add optional keyword argument `unit: str | None = None` to `log_job_result` and format missing text values with `_TEXT_NONE = "-"` to preserve fixed-schema parsing.
- Append `pipeline={PIPELINE_VERSION}` and `unit={unit}` immediately before `version={__version__}` so `version` continues to terminate the line.

## Rejected alternatives
- Reusing `__version__` for `pipeline`: package releases include unrelated changes.
- Omitting `unit` when unset: breaks fixed field sets for downstream log parsers.
- Changing existing `class`, `attempt`, or `extensions` fields: conflicts with `FailureClass` and `FIRST_PASS` telemetry (deferred to #6260, #7077-#7079).
