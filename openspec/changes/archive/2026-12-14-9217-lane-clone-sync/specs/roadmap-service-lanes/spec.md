## ADDED Requirements

### Requirement: Lane clone sync runs fetch, symbolic-ref, and checkout without redundant git calls
`ensure_checkout` in `src/devops_cli/roadmap/run.py` SHALL update `refs/remotes/origin/HEAD` via `git -c remote.origin.followRemoteHEAD=always fetch --prune origin`, read it with `symbolic-ref`, check out the tip with `checkout --force -B` without `reset --hard`, and write `user.name`/`user.email` only at clone time and on the first sync per clone in a process. The Service image SHALL install git >= 2.48 from Debian `trixie-backports`, verified by `service-smoke`.

#### Scenario: Second sync runs three git commands and follows default-branch renames
- **WHEN** `uv run pytest tests/roadmap/test_roadmap_run_checkout.py` runs
- **THEN** a second sync runs only `fetch`, `symbolic-ref`, and `checkout`, default-branch renames and tracked-file discards succeed, dangling remote HEAD raises `GitOperationError` naming `git symbolic-ref`, and `ensure_checkout.__doc__` omits `remote set-head`
