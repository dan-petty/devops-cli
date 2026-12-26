# roadmap-branch-runs Specification

## Purpose

Define which roadmap job reads `branch_runs`, the number of runs that a job makes for one item at the same time (AW-J5).

## Requirements

### Requirement: Only refine takes more than one branch run
The settings model SHALL accept `roadmap.refine.branch_runs` from 1 to 4 with the default 1. It SHALL refuse a value above 1 for `roadmap.stage.branch_runs` and `roadmap.implement.branch_runs`, with a message that says that no row of the job reads it.

#### Scenario: A value of 2 for each job
- **WHEN** `tests/roadmap/test_branch_runs.py` sets the value 2 for refine, stage and implement
- **THEN** refine takes it, and stage and implement refuse it with the reason and the name `roadmap.refine.branch_runs`
