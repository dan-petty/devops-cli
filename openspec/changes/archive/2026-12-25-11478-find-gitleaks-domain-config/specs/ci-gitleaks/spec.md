## ADDED Requirements

### Requirement: The domain hook finds the config of an enclosing workspace
When `GITLEAKS_DOMAIN_CONFIG` is unset, and neither the checkout nor its main checkout holds a non-empty `.data/gitleaks/domain.toml`, the hook `gitleaks-domain` SHALL use the file of the nearest folder above the main checkout that holds one of the same user, such as the workspace of a clone. It SHALL skip a file that another user owns in a folder above.

#### Scenario: A staged file in a clone below a workspace
- **WHEN** a scratch workspace holds `.data/gitleaks/domain.toml` with one rule for `example.org`, a clone at `repos/org/app` of the workspace has no such file and stages `a.txt` that holds `example.org`, and `pre-commit run gitleaks-domain` runs in the clone, and in a linked worktree of the clone, with `GITLEAKS_DOMAIN_CONFIG` unset
- **THEN** each run exits 1, names `a.txt` and prints no warning that the config is unreadable

#### Scenario: A file of another user in a folder above
- **WHEN** a clone has no config, a folder above it holds a file of another user with an allowlist for each path, and `pre-commit run gitleaks-domain` runs with `GITLEAKS_DOMAIN_CONFIG` unset
- **THEN** the hook uses the file of the same user in a higher folder, and with no such file it exits 0 and prints the warning that names the path and the variable

#### Scenario: No config in any folder
- **WHEN** the clone has no config, no folder above it holds one, and `pre-commit run gitleaks-domain` runs with `GITLEAKS_DOMAIN_CONFIG` unset
- **THEN** the hook exits 0 and prints the warning that names the path and the variable
