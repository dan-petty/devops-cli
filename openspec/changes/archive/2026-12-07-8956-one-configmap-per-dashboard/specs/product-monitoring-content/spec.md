## MODIFIED Requirements

### Requirement: The product dashboards have their own generator
`k8s/devops/dashboards/kustomization.yaml` SHALL generate one ConfigMap per dashboard JSON file in namespace `monitoring`, each named `grafana-devops-cli-<file stem>`, with no content hash, with the label `grafana_dashboard: "1"` and with the annotation `grafana_folder: "dan-petty/devops-cli"`, holding the JSON filename as its single data key. The environment repository applies that folder.

#### Scenario: The generators of the dashboards
- **WHEN** `kubectl kustomize k8s/devops/dashboards` renders the folder
- **THEN** the output has one ConfigMap `grafana-devops-cli-<file stem>` for each JSON file of the folder, each with one key for its JSON file, namespace `monitoring`, the sidecar label and folder annotation, no content hash, and encoded JSON size under 245,760 bytes

### Requirement: Application devops does not own the product dashboards
`k8s/devops/kustomization.yaml` SHALL NOT reach `k8s/devops/dashboards`, because then two Applications own the dashboard ConfigMaps and sync them in turn.

#### Scenario: Application devops leaves the ConfigMap to Application monitoring
- **WHEN** `kubectl kustomize k8s/devops` renders the product base
- **THEN** the render holds no ConfigMap with the label `grafana_dashboard: "1"`
