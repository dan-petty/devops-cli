## MODIFIED Requirements

### Requirement: The OpenSpec hook runs the validator directly
The hook `openspec-validate` SHALL run `openspec validate --all --strict` and SHALL end within 5 minutes.

#### Scenario: The hook passes on a loaded host
- **WHEN** a person runs `pre-commit run openspec-validate --all-files --hook-stage manual`
- **THEN** the command exits 0 and its log holds no exit 124

### Requirement: The check jobs of CI run the hooks and the targets
The jobs `Static Analysis` and `Tests & Coverage` of `.github/workflows/ci.yml` SHALL run `make lint`, `make test-bwrap` and `make test`.

#### Scenario: The check jobs show the hooks and the targets
- **WHEN** a person opens the run of `ci.yml` on a pull request
- **THEN** the `Static Analysis` log shows `pre-commit run --all-files`, and the test jobs show `make test`

## REMOVED Requirements

### Requirement: No hook calls `devops ci`
**Reason**: The requirement names `devops ci`, which is deleted (#8042).
**Migration**: Each static check is a hook of `.pre-commit-config.yaml`, and each build or test run is a target of the Makefile.
