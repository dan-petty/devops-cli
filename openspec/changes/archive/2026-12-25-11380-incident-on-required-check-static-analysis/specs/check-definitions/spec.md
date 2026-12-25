## ADDED Requirements

### Requirement: The ast-grep hook runs its files in one invocation
The hook `ast-grep-scan` of `.pre-commit-config.yaml` SHALL set `require_serial: true` and SHALL keep the `timeout` guard of its entry, so pre-commit starts the tool once over the files of the hook instead of once for each batch of them.

#### Scenario: The hook passes over all files
- **WHEN** a person runs `uv run pre-commit run ast-grep-scan --all-files --hook-stage manual`
- **THEN** the command exits 0 and its log holds no `exit code: 124`

### Requirement: The Static Analysis check concludes success on main
After this change merges, the required check `Static Analysis` of `.github/workflows/ci.yml` SHALL conclude `success` on `main`.

#### Scenario: Read the latest Static Analysis check run on main
- **WHEN** a person runs `uv run devops gh api repos/dan-petty/devops-cli/commits/main/check-runs --jq '[.check_runs[] | select(.name == "Static Analysis")] | sort_by(.started_at) | last | .conclusion'` after the merge
- **THEN** the command prints `success`
