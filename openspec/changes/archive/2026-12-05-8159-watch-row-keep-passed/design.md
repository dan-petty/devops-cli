# Design

## Decisions
- Use `_resolve_bucket` in a shared helper for both `_latest_contexts` and `_parse_contexts` in `src/devops_cli/roadmap/watch_row.py` so "passed" has a single definition (`CheckBucket.PASS`) across parsing and filtering.
- Include `"status"` and `"conclusion"` in the check-run dicts constructed inside `_latest_contexts` so `latest_run_of_each_check` can inspect run conclusions via `_check_run_dict_to_item` and honor `keep_passed`.
- Pass `keep_passed=(CONST_FAIL_TO_PASS_CHECK_NAME,)` on the REST call to `read_check_runs` in `_process_rest_pulls`, matching `src/devops_cli/github/pr_evidence.py`.

## Rejected alternatives
- Duplicating conclusion string lists in `watch_row.py` instead of calling `_resolve_bucket`: rejected because a second list can drift from the bucket parser.
- Keeping the latest-run-only rule (#5383) without `keep_passed`: rejected because it makes the watch row and `devops pr evidence` disagree when a newer skipped run follows a passed run on the same head.
