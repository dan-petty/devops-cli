# Spec Delta

## ADDED Requirements

### Requirement: The split row declares its clone
The `split` row of `DEFAULT_DUE_TABLE` (`src/devops_cli/roadmap/run.py`) SHALL set `needs_clone=True`, because its runner reads the job clone.

#### Scenario: The split row declares its clone
- **WHEN** A test reads the row whose `name` is `split` from `DEFAULT_DUE_TABLE`
- **THEN** The `needs_clone` of the row is `True`

### Requirement: A row that reads the job clone declares it
A row of `DEFAULT_DUE_TABLE` whose runner calls `_job_clone` SHALL set `needs_clone=True`.

#### Scenario: The guard over each row
- **WHEN** A test reads the source of the runner of each row with `inspect.getsource`, parses it with `ast`, and finds a call to `_job_clone`
- **THEN** The row sets `needs_clone=True`, and the message of a failing assertion names the row

### Requirement: A runner that reads the clone fails without one and names its row
A runner that reads the job clone SHALL raise `GitOperationError` when the Service gives it no clone, and its message SHALL name its row and `needs_clone`.

#### Scenario: The split adapter without a clone
- **WHEN** A test calls `_run_split_adapter` with `clone_path=None`
- **THEN** The call raises `GitOperationError` whose message names `split` and `needs_clone`
