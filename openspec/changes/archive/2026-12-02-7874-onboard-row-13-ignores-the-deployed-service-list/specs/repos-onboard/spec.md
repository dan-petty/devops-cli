## ADDED Requirements

### Requirement: Row 13 reads the rendered Service list
Row 13 SHALL decide `present` from the rendered `devops-cli-config-overrides` ConfigMap of the environment tree, not from `service.repos` alone, and SHALL accept `--k8s-dir` on `devops repos onboard` alongside `infra.repos` and the repository profile.

#### Scenario: Local list holds but rendered list lacks
- **WHEN** local `service.repos` holds the repository and the rendered `devops-cli-config-overrides` ConfigMap of the environment tree does not hold it during `--plan`
- **THEN** `service_row` returns `RowState.PENDING` with a change line that names `devops-cli-config-overrides`

### Requirement: Row 13 reports present only when both lists hold
Row 13 SHALL return `present` only when local `service.repos` and the rendered `devops-cli-config-overrides` ConfigMap both hold the repository.

#### Scenario: Both lists hold the repository
- **WHEN** local `service.repos` and the rendered `devops-cli-config-overrides` ConfigMap both hold the repository
- **THEN** `service_row` returns `RowState.PRESENT` with no changes and no person step

### Requirement: Row 13 gives a person step for the overrides file
Row 13 MUST name `devops-cli-config-overrides` in a person step when local `service.repos` holds the repository, the rendered ConfigMap lacks it, and `--confirm` runs, and SHALL run no deploy command.

#### Scenario: Confirm with missing rendered entry
- **WHEN** `service_row` runs with `writer.confirm=True`, local `service.repos` holding the repository, and an environment tree whose rendered ConfigMap lacks it
- **THEN** row 13 returns `RowState.PERSON` with a step naming `devops-cli-config-overrides` and runs no `push-secrets` or `deploy-stack`

### Requirement: Row 13 does not report present without the rendered list
Row 13 MUST NOT return `present` when it cannot read an environment tree or the rendered `devops-cli-config-overrides` ConfigMap.

#### Scenario: No environment tree
- **WHEN** local `service.repos` holds the repository and no environment tree or rendered `devops-cli-config-overrides` ConfigMap can be read
- **THEN** `service_row` returns `RowState.PERSON` with a step naming `infra.repos` or `--k8s-dir`

### Requirement: Onboard document names the deployed Service list
The row 13 section of `docs/repos/onboard.md` SHALL name the rendered `devops-cli-config-overrides` ConfigMap of the rendered environment tree as the list that row 13 reads.

#### Scenario: Docs inventory check
- **WHEN** a test reads the row 13 text of `docs/repos/onboard.md`
- **THEN** the text names `devops-cli-config-overrides` and the rendered environment tree
