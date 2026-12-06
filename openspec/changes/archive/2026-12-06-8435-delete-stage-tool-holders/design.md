# Design

## Decisions
- **Clean removal of stage holders and rows**: Delete the three stage holder constants, three stage sets, and 16 stage-only entries from `TOOLS` and `__all__`, keeping all `_EVERY_JOB_ROLE`, `_PLANNING_AND_REVIEW`, `_PLANNING`, and `_IMPLEMENTATION` rows intact.
- **Zero stale literal references**: Update `tools.__doc__` and tests so `git grep -n -E 'HOLDER_STAGE|stage-extended|stage-research' -- src tests` matches nothing.

## Rejected alternatives
- **Leave empty holder sets or keep obsolete entries**: Retains dead constants and fails the done condition.
