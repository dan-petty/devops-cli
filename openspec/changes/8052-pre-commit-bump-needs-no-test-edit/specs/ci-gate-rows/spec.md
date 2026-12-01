## RENAMED Requirements

- FROM: `### Requirement: Local Ruff hooks and pre-commit 4.4+ configuration`
- TO: `### Requirement: Local Ruff hooks run from the project environment`

## MODIFIED Requirements

### Requirement: Local Ruff hooks run from the project environment
`.pre-commit-config.yaml` SHALL use `language: unsupported` for local hooks, omit redundant `stages: [pre-commit]` entries, and run `ruff-check` (`--config pyproject.toml --fix`) and `ruff-format` locally via `uv run --no-sync ruff`.

#### Scenario: Local Ruff hooks validate cleanly
- **WHEN** `uv run pre-commit validate-config` checks `.pre-commit-config.yaml`
- **THEN** configuration validation passes.

### Requirement: Bounded OpenSpec gate and expanded pre-push checks
`.pre-commit-config.yaml` SHALL run `timeout 90 uv run devops ci --only openspec` for `openspec-gate`, keep `branch-current` first in `pre-push`, and run `timeout 40 uv run devops ci --check --only lint,format,constructs,swallowed-failures,deps,uv-check,domain` in `devops-ci-pre-push`.

#### Scenario: Bounded hook timeouts hold under pre-push budget
- **WHEN** `uv run pre-commit run --hook-stage pre-push --all-files` runs on a branch that holds `origin/main`
- **THEN** `branch-current` runs first, and each later hook ends before its `timeout` limit.
