# Design

## Decision

1. Keep `.gitleaks.toml` unchanged for local pre-commit, `ci.yml`, and `devops scan report` (which have no `.workflow-source/` directory), and add `.github/gitleaks-private-data.toml` specifically for `dan-petty/github-workflows`'s `private-data.yml` with `[extend] path = ".workflow-source/.gitleaks.toml"`.
2. Set `pre_commit_workflow: false` in `.copier-answers.yml` because `CI Quality Gate / Static Analysis` (`make lint`) already runs every hook in `.pre-commit-config.yaml` inside the synced `.venv`.

## Rejected Alternatives

- Changing `.gitleaks.toml` to `[extend] path = ".workflow-source/.gitleaks.toml"`: breaks local `pre-commit` hooks, `ci.yml`, and `devops scan report`, none of which check out `.workflow-source/`.
- Keeping `.github/workflows/pre-commit.yml`: fails in the `devtools` container because `devops-cli`'s local hooks invoke `uv run --no-sync` against the project virtual environment.
