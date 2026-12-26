# Spec delta: ci-gitleaks

## MODIFIED Requirements

### Requirement: The domain hook refuses a push that it cannot scan
When gitleaks is missing, when gitleaks or git fails, or when the time limit of the hook ends, the hook `gitleaks-domain` SHALL refuse the push with a message that says that the scan failed or stopped. At a commit, the hook has the same time limit and the same message at its end. With no private config, it SHALL print the warning that names the path and the variable, and exit 0.

#### Scenario: A scan that fails or hangs
- **WHEN** the private config is not valid, `gitleaks` is not installed, or it does not end within the limit
- **THEN** the push exits 1, and the output says that the scan failed or that the hook stopped at its time limit

#### Scenario: A git log that ends early
- **WHEN** the `git log` that gives the commit messages, the file names or the merge resolutions exits with an error or a signal
- **THEN** the push exits 1, and the output says that the scan failed

#### Scenario: A push with no private config
- **WHEN** `GITLEAKS_DOMAIN_CONFIG` is unset and no folder holds the config
- **THEN** the hook prints the warning and the push exits 0
