## ADDED Requirements

### Requirement: The manual pint hook passes
The repository SHALL hold `.pint.hcl` with a relaxed parser matching `k8s/devops/monitoring/prometheus-rules-values.yaml` and a `repo: local` pre-commit hook `pint` that runs `pint --offline lint k8s/devops/monitoring/prometheus-rules-values.yaml` in the stage `manual`, with `pass_filenames: false` and a `files` pattern that matches the values file and `.pint.hcl`.

#### Scenario: Offline pint hook runs on the product alert rules
- **WHEN** `uv run pre-commit run pint --hook-stage manual --all-files` runs with the devtools `pint` on PATH
- **THEN** the command exits 0 on a valid rule file and exits non-zero naming the rule when an `expr` is broken

### Requirement: The devtools-bin stage and Static Analysis copy pint
The `devtools-bin` stage of `.devcontainer/Dockerfile` MUST copy `/usr/local/bin/pint` from `devtools`, and the `Static Analysis` job in `.github/workflows/ci.yml` MUST list `pint` in the `commands` of the step that copies the devtools tools.

#### Scenario: Workflow and Dockerfile lint pass
- **WHEN** `actionlint` and `zizmor` validate `.github/workflows/ci.yml` and `Static Analysis` runs `make lint`
- **THEN** all checks exit 0 and the `Static Analysis` log shows the `pint` hook passed
