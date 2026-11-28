## ADDED Requirements

### Requirement: Active settings reach the renderer
`render_active_devops_configmap` SHALL pass the `infra.repos` entries of the active settings to `render_devops_configmap_content`.

#### Scenario: Deploy-stack render holds the infra repos
- **WHEN** the settings hold one infra repo at `agent_access: full` and `render_active_devops_configmap` renders `k8s/devops/configmap.example.yaml`
- **THEN** the rendered `devops-cli.yaml` holds an `infra.repos` list with that repo name and access level

### Requirement: The renderer writes the infra section
The renderer SHALL replace the `infra.repos` list of the template with the entries passed by the caller.

#### Scenario: The template's own repo name leaves the render
- **WHEN** the template's config holds `infra.repos` with `example/one` and the caller passes `example/two` at `agent_access: plan`
- **THEN** the rendered config holds `example/two` at `plan`, holds no `example/one`, and validates against `Settings`

### Requirement: A template with no infra section
The renderer MUST render a template whose config holds no `infra` section when the settings hold no infra repo.

#### Scenario: A cluster with no infra repo renders
- **WHEN** the settings hold no `infra.repos` entry and the template holds no `infra` section
- **THEN** the rendered `devops-cli.yaml` holds no `infra` key and validates against `Settings`

### Requirement: Drift exit code with no eligible repo
`run_drift_all` SHALL return exit code `1` when no entry of `infra.repos` has `agent_access` of `plan` or higher.

#### Scenario: No eligible infra repo
- **WHEN** `devops infra drift --all` runs with empty `infra.repos` or every entry at `agent_access: none`
- **THEN** the command exits `1` and prints `No repo in infra.repos has agent access level plan or higher.`
