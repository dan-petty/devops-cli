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

### Requirement: kubeconform leaves out kustomization documents by API group
The kubeconform adapter SHALL leave out a file whose Kubernetes manifest documents all have the API group `kustomize.config.k8s.io`, whatever its file name, so kubeconform does not report a kustomization document as a cluster object. A file that also holds a manifest document of another group SHALL stay in the command.

#### Scenario: A target holds a kustomization file beside a manifest
- **WHEN** `run_kubeconform_validation` builds the kubeconform command for a target with a Pod manifest and a `kustomization.yaml` holding `apiVersion: kustomize.config.k8s.io/v1beta1` and `kind: Kustomization`
- **THEN** the command contains the path of the Pod manifest and no path of the kustomization file

#### Scenario: A kustomization document has another file name
- **WHEN** `run_kubeconform_validation` builds the kubeconform command for a target with a Pod manifest and `base.yaml` holding `apiVersion: kustomize.config.k8s.io/v1beta1` and `kind: Kustomization`
- **THEN** the command contains the path of the Pod manifest and no path of `base.yaml`

#### Scenario: A file holds a kustomization document beside a Pod
- **WHEN** `kubernetes_manifests` lists a target with `mixed.yaml` holding a Pod and a kustomization document
- **THEN** the list contains `mixed.yaml`
