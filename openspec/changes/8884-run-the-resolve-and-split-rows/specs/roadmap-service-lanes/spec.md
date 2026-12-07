# Spec Delta

## ADDED Requirements

### Requirement: Each runner that reads the clone fails without one and names its row
A runner that reads the job clone SHALL raise `GitOperationError` when the Service gives it no clone, and its message SHALL name its row and `needs_clone`.

#### Scenario: The refine adapter without a clone
- **WHEN** A test calls `_run_refine_adapter` with `clone_path=None`
- **THEN** The call raises `GitOperationError` whose message names `refine` and `needs_clone`

## REMOVED Requirements

### Requirement: A runner that reads the clone fails without one and names its row
**Reason**: Its only scenario names `_run_split_adapter`, which leaves `src/devops_cli/roadmap/run.py` with the `split` row, so the scenario cannot stay. The requirement is added again for the runners that remain.
**Migration**: None. The behavior holds for each remaining runner that reads the job clone.

### Requirement: The split row declares its clone
**Reason**: The `split` row leaves `MODEL_ROWS`, so the Service runs no split lane and `_run_split_adapter` is gone. CronWorkflow `roadmap-split` is the only schedule of the row, and a run reads no checkout.
**Migration**: None. A person runs `devops roadmap split --repo owner/name` by hand when a row run must be repeated.
