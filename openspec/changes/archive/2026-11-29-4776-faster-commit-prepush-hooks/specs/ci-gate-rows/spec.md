## ADDED Requirements

### Requirement: Staged ast-grep commit scan and rule-gated tests
`.pre-commit-config.yaml` SHALL configure `ast-grep-scan` to run `uv run --no-sync ast-grep scan` over staged Python files matching `^(src|tests)/` with `types: [python]` (without `pass_filenames: false`), and SHALL configure `ast-grep-test` to run `uv run --no-sync ast-grep test --skip-snapshot-tests` only for files matching `^(\.ast-grep/|sgconfig\.yml$)`.

#### Scenario: Staged scan and source-only skip of rule tests
- **WHEN** `ast-grep-scan` runs over staged Python files and `ast-grep-test` runs for `src/devops_cli/config/constants.py`
- **THEN** `ast-grep-scan` runs only on staged paths under `src/` and `tests/`, and `ast-grep-test` is skipped.

### Requirement: Local Ruff hooks and pre-commit 4.4+ configuration
`.pre-commit-config.yaml` SHALL set `minimum_pre_commit_version: 4.4.0`, use `language: unsupported` for local hooks, omit redundant `stages: [pre-commit]` entries, keep `pre-commit-hooks` at `v6.0.0`, and run `ruff-check` (`--config pyproject.toml --fix`) and `ruff-format` locally via `uv run --no-sync ruff`.

#### Scenario: Local Ruff hooks validate cleanly
- **WHEN** `uv run pre-commit validate-config` and the workflow-contract tests inspect `.pre-commit-config.yaml`
- **THEN** configuration validation passes with no external `ruff-pre-commit` repository or legacy `system` language.

### Requirement: Bounded OpenSpec gate and expanded pre-push checks
`.pre-commit-config.yaml` SHALL run `timeout 90 uv run devops ci --only openspec` for `openspec-gate`, keep `branch-current` first in `pre-push`, and run `timeout 40 uv run devops ci --check --only lint,format,constructs,swallowed-failures,deps,uv-check,domain` in `devops-ci-pre-push`.

#### Scenario: Bounded hook timeouts hold under pre-push budget
- **WHEN** the workflow-contract tests validate `pre-push` hook order and timeouts
- **THEN** `branch-current` runs first and total `pre-push` hook timeouts remain under 120 seconds.
