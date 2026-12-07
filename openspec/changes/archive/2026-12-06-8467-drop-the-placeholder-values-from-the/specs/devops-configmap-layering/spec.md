## ADDED Requirements

### Requirement: The base ConfigMaps set both repository lists to an empty list
`k8s/devops/configmap.yaml` and `k8s/devops/configmap-sandbox.yaml` SHALL set `service.repos` and `roadmap.resolve.repos` to an empty list, so the two lists stay equal.

#### Scenario: The repository placeholder leaves the base
- **WHEN** `git grep -n -F -e 'owner/repo' -- k8s/devops/configmap.yaml k8s/devops/configmap-sandbox.yaml` runs
- **THEN** it prints no line and exits 1

#### Scenario: Both lists are empty in both files
- **WHEN** `git grep -n -F 'repos: []' -- k8s/devops/configmap.yaml k8s/devops/configmap-sandbox.yaml` runs
- **THEN** it prints 4 lines, one under `service` and one under `roadmap.resolve` in each file, and exits 0

### Requirement: The base ConfigMaps set no App id
`k8s/devops/configmap.yaml` and `k8s/devops/configmap-sandbox.yaml` SHALL NOT set `service.github_app.app_id` or `service.github_app.installation_id`, and SHALL keep `service.github_app.installation_ids` as an empty map and `service.github_app.slug`.

#### Scenario: The App id placeholder leaves the base
- **WHEN** `git grep -n -E 'app_id: 1$|installation_id: 1$' -- k8s/devops/configmap.yaml k8s/devops/configmap-sandbox.yaml` runs
- **THEN** it prints no line and exits 1

#### Scenario: The slug and the empty owner map stay
- **WHEN** `git grep -n -F -e 'installation_ids: {}' -e 'slug: devops-cli-service' -- k8s/devops/configmap.yaml k8s/devops/configmap-sandbox.yaml` runs
- **THEN** it prints 4 lines, one of each key in each file, and exits 0

### Requirement: The Cluster overrides row states that the base holds no value
The `Cluster overrides` row of `k8s/README.md` SHALL state that the base holds no value for `service.repos`, `service.github_app.app_id` and `service.github_app.installation_ids`, and that a deploy with no override stops at the Service start check with an error that names the missing setting.

#### Scenario: The row names the settings and the stop
- **WHEN** `git grep -n -A 4 -F 'Cluster overrides' -- k8s/README.md` runs
- **THEN** the output names `service.repos`, `service.github_app.app_id`, `service.github_app.installation_ids` and the Service start check

#### Scenario: The changed Markdown passes its lint
- **WHEN** `uv run pre-commit run rumdl-check --files k8s/README.md` runs
- **THEN** it exits 0
