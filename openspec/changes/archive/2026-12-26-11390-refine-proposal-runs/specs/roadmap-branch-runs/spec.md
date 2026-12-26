## REMOVED Requirements

### Requirement: Branch-run setting and orchestration
**Reason**: No row submitted the Workflows that `src/devops_cli/roadmap/branch_runs.py` planned.
**Migration**: The refine unit makes its proposal runs itself (`roadmap-refine-phases`).

## ADDED Requirements

### Requirement: Only refine takes more than one branch run
The settings model SHALL accept `roadmap.refine.branch_runs` from 1 to 4 with the default 1. It SHALL refuse a value above 1 for `roadmap.stage.branch_runs` and `roadmap.implement.branch_runs`, with a message that says that no row of the job reads it.

#### Scenario: A value of 2 for each job
- **WHEN** `tests/roadmap/test_branch_runs.py` sets the value 2 for refine, stage and implement
- **THEN** refine takes it, and stage and implement refuse it with the reason and the name `roadmap.refine.branch_runs`
