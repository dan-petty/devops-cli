# Spec Delta

## ADDED Requirements

### Requirement: The base ConfigMaps set the repository list to an empty list
`k8s/devops/configmap.yaml` and `k8s/devops/configmap-sandbox.yaml` SHALL set `service.repos` to an empty list and SHALL hold no `roadmap.resolve.repos` key, so one repository list serves the Service and the resolve row.

#### Scenario: The repository placeholder leaves the base
- **WHEN** `git grep -n -F -e 'owner/repo' -- k8s/devops/configmap.yaml k8s/devops/configmap-sandbox.yaml` runs
- **THEN** it prints no line and exits 1

#### Scenario: One list is empty in both files
- **WHEN** `git grep -n -F 'repos: []' -- k8s/devops/configmap.yaml k8s/devops/configmap-sandbox.yaml` runs
- **THEN** it prints 2 lines, one under `service` in each file, and exits 0

## REMOVED Requirements

### Requirement: The base ConfigMaps set both repository lists to an empty list
**Reason**: `roadmap.resolve.repos` leaves the settings, so the two lists cannot stay equal: `service.repos` is the one repository list of the base, and the ConfigMap render refuses a key that no setting declares.
**Migration**: None. A configuration file that still holds `roadmap.resolve.repos` loads and ignores the key.
