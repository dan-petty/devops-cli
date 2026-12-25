# Spec Delta

## ADDED Requirements

### Requirement: kubeconform keeps its default schema location beside extra locations
When `schema_locations` is empty, the kubeconform adapter SHALL pass no `-schema-location` argument. When `schema_locations` is non-empty, the adapter SHALL pass `-schema-location default` first and then each distinct given value in the given order.

#### Scenario: No extra schema location
- **WHEN** `run_kubeconform_validation` runs with empty `schema_locations`
- **THEN** the constructed kubeconform command contains no `-schema-location` argument

#### Scenario: One custom schema location beside the default
- **WHEN** `run_kubeconform_validation` runs with `schema_locations=("https://schema-a.example",)`
- **THEN** the constructed kubeconform command contains `-schema-location default` before `-schema-location https://schema-a.example`

#### Scenario: Two custom locations
- **WHEN** `run_kubeconform_validation` runs with `schema_locations=("https://schema-a.example", "https://schema-b.example")`
- **THEN** the command contains `-schema-location default`, `-schema-location https://schema-a.example` and `-schema-location https://schema-b.example` in that order

#### Scenario: The default is named twice
- **WHEN** `run_kubeconform_validation` runs with `schema_locations=("default", "https://schema-a.example")`
- **THEN** the command contains one `-schema-location default` followed by `-schema-location https://schema-a.example`

### Requirement: kubeconform ignores kustomization files
The kubeconform adapter SHALL pass `-ignore-filename-pattern` with a regular expression that matches the file names `kustomization.yaml`, `kustomization.yml` and `Kustomization`, so kubeconform does not report a kustomization document as a cluster object.

#### Scenario: A target holds a kustomization file beside a manifest
- **WHEN** `run_kubeconform_validation` builds the kubeconform command for a target with a Pod manifest and a `kustomization.yaml`
- **THEN** the command contains `-ignore-filename-pattern` with a regular expression that matches `kustomization.yaml`, `kustomization.yml` and `Kustomization`
