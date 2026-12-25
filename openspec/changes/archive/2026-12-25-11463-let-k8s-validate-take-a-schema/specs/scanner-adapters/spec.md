# Spec Delta

## ADDED Requirements

### Requirement: kubeconform keeps its default schema location beside extra locations
When `schema_locations` is empty, the kubeconform adapter SHALL pass no `-schema-location` argument. When `schema_locations` holds `default`, the adapter SHALL pass each distinct value in the given order. When it holds values but no `default`, the adapter SHALL pass `-schema-location default` first and then each distinct value in the given order.

#### Scenario: No extra schema location
- **WHEN** `run_kubeconform_validation` runs with empty `schema_locations`
- **THEN** the constructed kubeconform command contains no `-schema-location` argument

#### Scenario: One custom schema location beside the default
- **WHEN** `run_kubeconform_validation` runs with `schema_locations=("https://schema-a.example",)`
- **THEN** the constructed kubeconform command contains `-schema-location default` before `-schema-location https://schema-a.example`

#### Scenario: Two custom locations
- **WHEN** `run_kubeconform_validation` runs with `schema_locations=("https://schema-a.example", "https://schema-b.example")`
- **THEN** the command contains `-schema-location default`, `-schema-location https://schema-a.example` and `-schema-location https://schema-b.example` in that order

#### Scenario: The default is given first
- **WHEN** `run_kubeconform_validation` runs with `schema_locations=("default", "https://schema-a.example")`
- **THEN** the command contains one `-schema-location default` followed by `-schema-location https://schema-a.example`

#### Scenario: The default is given last
- **WHEN** `run_kubeconform_validation` runs with `schema_locations=("https://schema-a.example", "default")`
- **THEN** the command contains `-schema-location https://schema-a.example` followed by one `-schema-location default`

#### Scenario: A location is given twice
- **WHEN** `run_kubeconform_validation` runs with `schema_locations=("https://schema-a.example", "https://schema-a.example")`
- **THEN** the command contains `-schema-location default` followed by one `-schema-location https://schema-a.example`

### Requirement: kubeconform leaves out kustomization documents by API group
The kubeconform adapter SHALL leave out a file whose Kubernetes manifest documents all have the API group `kustomize.config.k8s.io`, whatever its file name and also when a document has no `kind`. A file that also holds a manifest document of another group SHALL stay in the command, and the adapter SHALL pass `-skip <apiVersion>/<Kind>` for each kustomization document of that file that has a `kind` and no comma in its `apiVersion` or `kind`.

#### Scenario: A target holds a kustomization file beside a manifest
- **WHEN** `run_kubeconform_validation` builds the kubeconform command for a target with a Pod manifest and a `kustomization.yaml` holding `apiVersion: kustomize.config.k8s.io/v1beta1` and `kind: Kustomization`
- **THEN** the command contains the path of the Pod manifest and no path of the kustomization file

#### Scenario: A kustomization document has another file name
- **WHEN** `run_kubeconform_validation` builds the kubeconform command for a target with a Pod manifest and `base.yaml` holding `apiVersion: kustomize.config.k8s.io/v1beta1` and `kind: Kustomization`
- **THEN** the command contains the path of the Pod manifest and no path of `base.yaml`

#### Scenario: A kustomization document has no kind
- **WHEN** `run_kubeconform_validation` builds the kubeconform command for a target with a Pod manifest and a `kustomization.yaml` that holds `apiVersion: kustomize.config.k8s.io/v1beta1` and no `kind`
- **THEN** the command contains the path of the Pod manifest and no path of the kustomization file

#### Scenario: A file holds a kustomization document beside a Pod
- **WHEN** `run_kubeconform_validation` builds the kubeconform command for a target with `mixed.yaml` holding a Pod and a kustomization document with `apiVersion: kustomize.config.k8s.io/v1beta1` and `kind: Kustomization`
- **THEN** the command contains the path of `mixed.yaml` and `-skip kustomize.config.k8s.io/v1beta1/Kustomization`

#### Scenario: A mixed file holds two kustomization document versions
- **WHEN** `run_kubeconform_validation` builds the kubeconform command for a target with `mixed.yaml` holding a Pod and kustomization documents with `apiVersion: kustomize.config.k8s.io/v1beta1` and `apiVersion: kustomize.config.k8s.io/v1alpha1`, both with `kind: Kustomization`
- **THEN** the `-skip` value names `kustomize.config.k8s.io/v1beta1/Kustomization` and `kustomize.config.k8s.io/v1alpha1/Kustomization`

#### Scenario: A kustomization document names another kind after a comma
- **WHEN** `run_kubeconform_validation` builds the kubeconform command for a target with `mixed.yaml` holding a Pod and a document with `apiVersion: kustomize.config.k8s.io/v1beta1` and `kind: "a,Pod"`
- **THEN** the command contains the path of `mixed.yaml` and no `-skip`, so kubeconform validates the Pod

## MODIFIED Requirements

### Requirement: kubeconform validates only the manifests of the target
The kubeconform adapter SHALL give kubeconform only the path of each Kubernetes manifest of the target, and of each YAML file of the target that does not parse and is not a Helm template. Each file SHALL be one that git lists and does not ignore. The adapter SHALL leave out a file whose manifest documents all have the API group `kustomize.config.k8s.io`. If no file remains, the scan SHALL be `not_applicable` and kubeconform SHALL NOT start.

#### Scenario: A directory holds manifests and other YAML and JSON files
- **WHEN** the adapter validates a directory with a manifest and other YAML and JSON files. The other files are a Helm values file, a Helm template, a dashboard, a workflow, a package file, and a manifest that git ignores
- **THEN** kubeconform starts once, and its command names only the manifest

#### Scenario: A directory holds no manifest
- **WHEN** the adapter validates a directory that holds no manifest and no YAML file that does not parse, other than a Helm template
- **THEN** the outcome status is `not_applicable`, the reason is `No Kubernetes manifest in the target`, and kubeconform does not start

#### Scenario: A directory holds YAML files that devops-cli cannot load
- **WHEN** the adapter validates a directory with `broken.yaml` that holds `bad: [unclosed`, a ConfigMap with the value `op: =`, an `mkdocs.yml` with a `!!python/name:` tag, a `.gitlab-ci.yml` with a `!reference` tag whose script text holds `apiVersion: v1`, and a Helm template with `name: {{ .Release.Name }}`
- **THEN** kubeconform starts once, and its command names only `broken.yaml` and the ConfigMap

#### Scenario: A directory holds a kustomization file beside a manifest
- **WHEN** the adapter validates a directory with a Pod manifest and `base.yaml` whose documents all have the API group `kustomize.config.k8s.io`
- **THEN** kubeconform starts once, and its command names only the Pod manifest and no `base.yaml`

#### Scenario: A file holds a kustomization document beside a Pod
- **WHEN** the adapter validates a `mixed.yaml` that holds a Pod and a kustomization document with `apiVersion: kustomize.config.k8s.io/v1beta1` and `kind: Kustomization`
- **THEN** kubeconform starts once, and its command names `mixed.yaml` and `-skip kustomize.config.k8s.io/v1beta1/Kustomization`

### Requirement: kubeconform accepts extra schema locations
The kubeconform runner in `src/devops_cli/security/kubeconform.py` (`KubeconformScanner.build_command` and `run_kubeconform_validation`) SHALL accept extra `schema_locations` values and SHALL append one `-schema-location <value>` argument for each distinct value, in the order of the requirement "kubeconform keeps its default schema location beside extra locations".

#### Scenario: The runner passes the default and a pinned catalog
- **WHEN** the runner is called with `schema_locations=("default", "https://raw.githubusercontent.com/datreeio/CRDs-catalog/<40-char-sha>/{{.Group}}/{{.ResourceKind}}_{{.ResourceAPIVersion}}.json")`
- **THEN** the constructed kubeconform command contains `-strict`, `-schema-location default`, and `-schema-location` with the pinned catalog URL
