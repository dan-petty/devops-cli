# Guard Implement Report Against Duplicate Job Result Lines

## Why

Calling `_report` twice for the same ended runner Job (or overlapping report rounds reading the live item before `implement.job_state` is recorded) emits a second `roadmap job result:` line with `tokens=0` because `_report` re-fetches `item` with `_fresh(...)` without checking whether `implement.job_state` is already set (#5476).

## What Changes

- Check `if _record(item, ImplementRecordKey.JOB_STATE): return` inside `_report` (`src/devops_cli/roadmap/implement/implement_submit.py`) right after re-reading the live item with `_fresh(...)` and before posting any comment, incrementing counters, or logging `roadmap job result:`.
- Add regression tests in `tests/roadmap/implement/test_roadmap_implement_submit.py` covering duplicate `_report` calls writing only one `roadmap job result:` line, writing `implement.job_state` before logging the result line, subtracting `implement.spend_counted` on a second Job's result line, and logging `result=stopped class=types tokens=0` when `implement.spend` is absent.

## Capabilities

### Modified Capabilities

- `roadmap-implement-job/record`: Guarantee `_report` emits no second `roadmap job result:` line once `implement.job_state` is recorded, writes `implement.job_state` before logging the result line, and logs `tokens=0` with the recorded failure class when a stopped Job has no `implement.spend`.

## Impact

- `src/devops_cli/roadmap/implement/implement_submit.py`
- `tests/roadmap/implement/test_roadmap_implement_submit.py`
