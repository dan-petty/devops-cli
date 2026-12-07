# Design

## Decisions
- Make `log_job_result`'s `first_pass=<true|false>` line field (computed by `is_first_pass` against `FIRST_PASS`) the single source of truth for workflow rows, engine rows, model rows, drafted `implement` lines, and `grade-check` snapshots.
- Gate workflow and engine first-pass scoring with `_has_model_first_pass_rule(job)` (`job in RoadmapJob and RoadmapJob(job) in FIRST_PASS`) so jobs without a `FIRST_PASS` rule (`retitle`, `review`, `grade_check`) continue to keep `first_pass=None`.
- Filter `FIRST_PASSES` workflow and engine queries directly in LogQL (`| regexp \` first_pass=(?P<first_pass>\S+) \` | first_pass="true"`) while extracting `first_pass` in `DRAFTED` (`| keep repo, item, pull, first_pass`) instead of `repair_rounds`.

## Rejected alternatives
- Updating `job_grade_report.py` to read `FIRST_PASS` limits and recompute from count labels: rejected because it retains two evaluators that diverge on missing counts and adds six extra count regexes to Loki queries.
