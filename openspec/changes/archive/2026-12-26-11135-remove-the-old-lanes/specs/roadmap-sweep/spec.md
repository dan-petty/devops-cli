## ADDED Requirements

### Requirement: A row that reads the job clone declares it
A row of `DEFAULT_DUE_TABLE` whose runner calls `_job_clone` SHALL set `needs_clone=True`.

#### Scenario: The guard over each row
- **WHEN** A test reads the source of the runner of each row with `inspect.getsource`, parses it with `ast`, and finds a call to `_job_clone`
- **THEN** The row sets `needs_clone=True`, and the message of a failing assertion names the row

### Requirement: Each runner that reads the clone fails without one and names its row
A runner that reads the job clone SHALL raise `GitOperationError` when its round gives it no clone, and its message SHALL name its row and `needs_clone`.

#### Scenario: The refine adapter without a clone
- **WHEN** A test calls `_run_refine_adapter` with `clone_path=None`
- **THEN** The call raises `GitOperationError` whose message names `refine` and `needs_clone`

### Requirement: The sync of a clone runs fetch, symbolic-ref and checkout without redundant git calls
`ensure_checkout` in `src/devops_cli/roadmap/run.py` SHALL update `refs/remotes/origin/HEAD` via `git -c remote.origin.followRemoteHEAD=always fetch --prune origin`, read it with `symbolic-ref`, check out the tip with `checkout --force -B` without `reset --hard`, and write `user.name`/`user.email` only at clone time and on the first sync per clone in a process. The Service image SHALL install git >= 2.48 from Debian `trixie-backports`, verified by `service-smoke`.

#### Scenario: Second sync runs three git commands and follows default-branch renames
- **WHEN** `uv run pytest tests/roadmap/test_roadmap_run_checkout.py` runs
- **THEN** a second sync runs only `fetch`, `symbolic-ref`, and `checkout`, default-branch renames and tracked-file discards succeed, dangling remote HEAD raises `GitOperationError` naming `git symbolic-ref`, and `ensure_checkout.__doc__` omits `remote set-head`
