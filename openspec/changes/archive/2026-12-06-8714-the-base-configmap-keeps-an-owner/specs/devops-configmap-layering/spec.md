## ADDED Requirements

### Requirement: The base ConfigMaps set an empty installation_ids map

`k8s/devops/configmap.yaml` and `k8s/devops/configmap-sandbox.yaml` SHALL set `service.github_app.installation_ids` to an empty map and SHALL hold no owner entry.

#### Scenario: The base ConfigMaps validate with no owner entry
- **WHEN** `uv run devops k8s lint k8s/devops` and `uv run pre-commit run kubeconform --hook-stage manual --all-files` validate the product base
- **THEN** both exit 0, and `git grep -n -F "owner: 1" -- k8s/devops/configmap.yaml k8s/devops/configmap-sandbox.yaml` prints nothing

### Requirement: A cluster override adds its owner to the empty base map

The settings loader SHALL give a map with exactly the owner that the cluster override names when the base layer sets `service.github_app.installation_ids` to an empty map and the override file names one owner.

#### Scenario: One owner override over the empty base map
- **WHEN** `DEVOPS_CLI_CONFIG` names a file with `service.github_app.installation_ids: {}` and `DEVOPS_CLI_CONFIG_OVERRIDE` names a file with `{"example": 123456}`, and the settings load
- **THEN** `load_settings().service.github_app.installation_ids` is exactly `{"example": 123456}`

### Requirement: The cluster document states that the override sets the owner map

`docs/CLUSTER.md` SHALL state that the base ConfigMaps set `service.github_app.installation_ids` to an empty map and that the cluster override must set it, with an example in `example` form.

#### Scenario: The document names the setting and the example
- **WHEN** `git grep -n -F '{"example": 123456}' docs/CLUSTER.md` runs
- **THEN** it prints the line of the Go-live check and exits 0

#### Scenario: The Markdown of the changed document passes its lint
- **WHEN** `uv run pre-commit run rumdl-check --files docs/CLUSTER.md` runs
- **THEN** it exits 0
