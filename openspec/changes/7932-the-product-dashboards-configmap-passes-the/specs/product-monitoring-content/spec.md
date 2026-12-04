## MODIFIED Requirements

### Requirement: The product dashboards have their own generator
`k8s/devops/dashboards/kustomization.yaml` SHALL generate two ConfigMaps in namespace `monitoring` from the dashboard files, with no content hash, with the label `grafana_dashboard: "1"` and with the annotation `grafana_folder: "dan-petty/devops-cli"`: `grafana-devops-cli-dashboards` from `devops-cli.json`, `roadmap-pipeline.json` and `roadmap-service-telemetry.json`, and `grafana-devops-cli-dashboards-2` from the other three files. The environment repository applies that folder.

#### Scenario: The generators of the dashboards
- **WHEN** `kubectl kustomize k8s/devops/dashboards` renders the folder
- **THEN** the output is the two ConfigMaps `grafana-devops-cli-dashboards` and `grafana-devops-cli-dashboards-2`, with a key for each JSON file of the folder, and its namespace, label and annotation on each
