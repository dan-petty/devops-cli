# Design

## Decisions
- **Read effort at attempt time via `item_effort(item)`**: Normalize `Item.effort` (falling back to `effort/*` labels) against `CONST_ROADMAP_SIZE_OPTIONS` in lowercase, defaulting to `none`.
- **Emit `effort=` right after `first_pass=` only for `stage` and `implement`**: `log_job_result` accepts `effort: str | None = None` and inserts `effort=<low|medium|high|none>` immediately after `first_pass=` whenever `job in EFFORT_JOBS` (`STAGE`, `IMPLEMENT`), leaving all other jobs unchanged.
- **Add `--by effort` without breaking `--by-model` or default queries**: Add `GradeBy.EFFORT` on `devops roadmap eval grades --by`, planning one extra `EffortQueryKind.COUNTS` LogQL query that extracts optional `effort` via `regexp` so lines written before this change count as `none`.
- **Keep workflow grade independent of the split**: Each `WorkflowGrade.efforts` entry summarizes `measure_grade(attempts=counts.attempts, successes=counts.successes, first_pass=None)` ordered `low`, `medium`, `high`, `none` without changing `WorkflowGrade.measure`, `attempts`, or `ratio`.

## Rejected alternatives
- **Joining current labels from GitHub at report time**: Rejected because labels can change after the attempt and add GitHub API calls per item.
- **Modifying `_FIELDS` to require `effort=`**: Rejected because pre-existing result lines in the Loki window do not hold `effort=` and would stop matching base grade queries.
- **Emitting `value=` alongside `effort=`**: Rejected as untested extra scope since no report consumes `value=`.
