## ADDED Requirements

### Requirement: The domain hook finds its config in a linked worktree
When `GITLEAKS_DOMAIN_CONFIG` is unset and the checkout has no non-empty `.data/gitleaks/domain.toml`, the hook `gitleaks-domain` SHALL use `.data/gitleaks/domain.toml` of the main checkout, the parent of the common git directory. The variable and the own file of the checkout SHALL keep their priority. When no file is readable, the hook SHALL print the warning that names the path and the variable, and exit 0.

#### Scenario: A staged file in a linked worktree
- **WHEN** a scratch repository holds the `.pre-commit-config.yaml` of this repository, its main checkout has an ignored `.data/gitleaks/domain.toml` with one rule for `example.org`, a linked worktree of it stages `a.txt` that holds `example.org`, and `pre-commit run gitleaks-domain` runs in the worktree with `GITLEAKS_DOMAIN_CONFIG` unset
- **THEN** the hook exits 1, names `a.txt` and prints no warning that the config is unreadable
