# Design

## Decisions

- Store `stage.size` in the hidden job record block of the issue body as JSON via a frozen Pydantic `StageSize` model (`groups`, `tasks`, `requirements`, `paths`) and write it in `_stage_one`.
- Exclude `StageRecordKey.SIZE` from `STAGE_PLAN_KEYS` (and therefore `STAGE_REMOVAL_KEYS`, which filters `STAGE_PLAN_KEYS` by `STAGE_LEDGER_KEYS`). Closed-branch removal and plan rejection then keep `stage.size`, while a newly staged plan overwrites it.
- Reuse `parse_task_groups` (`markdown-it-py`) for numbered `## N. <title>` groups and their checkbox tasks, `read_spec` for requirement headings in `specs/**/spec.md`, and `group_files` for distinct `reads` and `changes` paths across task groups.
- Define bounded `SizeBucket` (`none`, `s` for 1, `m` for 2, `l` for 3-4, `xl` for 5+ groups) and `item_class_of` using `commit_type(title) or "chore"` (bounded to the 11 `CONST_BRANCH_TYPES` values, giving at most 5 x 11 = 55 label pairs).
- Prime all `size_bucket` x `item_class` combinations at zero in `prime_service_counters` for `devops_cli_service_implement_jobs_total` and `devops_cli_service_implement_failures_total`.

## Rejected alternatives

- Keeping `stage.size` in `STAGE_PLAN_KEYS` or `STAGE_LEDGER_KEYS`: `STAGE_REMOVAL_KEYS` would delete it on close or publish would clear it.
- Adding a second Markdown parser or reading OpenSpec folders during Service implement reporting: duplicates parsers and fails on archived changes.
- Limiting `item_class` to a 7-value subset or omitting `none` from `size_bucket`: loses types already tracked on implement counters (`perf`, `revert`, `test`, `build`, `style`) and misclassifies skipped/unplanned items as `s`.
