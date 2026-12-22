# Design

## Decisions
- Support both `incident.py`'s dict literal `Labels: {...}` format and `Labels: key=value` format.
- When `job_name` is present, use `(namespace, "job", job_name)`. Otherwise resolve `pod`'s `Job` `ownerReference` when a `pod_reader` is supplied, falling back to `(namespace, "pod", pod)`.
- Match only open issues created within 24 hours before the new issue, selecting the oldest match.
- Post the comment through `store.job_comment` (with `ALERT_CAUSE_COMMENT_MARKER`) and link via `store.add_sub_issue(match_number, new_number)`.
- Run only after existing duplicate detection finds no duplicate.

## Rejected alternatives
- Run alert cause matching before existing duplicate detection: duplicates existing logic.
- Comment without setting the sub-issue parent link: still allows separate plans.
