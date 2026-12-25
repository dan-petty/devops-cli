# ci-dependency-audit Specification

## MODIFIED Requirements

### Requirement: The audit hooks read the lockfiles
The hook `osv-scanner` SHALL run `osv-scanner scan source --lockfile package-lock.json` over the `package-lock.json` at the root, which pins OpenSpec and the packages of the UI bundle. The hook `uv-audit` SHALL run `uv audit` over the Python lockfile.

#### Scenario: The hook names the root lockfile
- **WHEN** `uv run pre-commit run osv-scanner --all-files --hook-stage manual` runs
- **THEN** it holds `osv-scanner scan source --lockfile package-lock.json`

#### Scenario: The hook runs only for a change of the lockfile
- **WHEN** `uv run pre-commit run osv-scanner --hook-stage manual --files package-lock.json` runs
- **THEN** it takes no file name, runs in the stage `manual` and matches `package-lock.json`
