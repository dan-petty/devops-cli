## ADDED Requirements

### Requirement: The devops ConfigMaps hold the Loki address
ConfigMap `devops-cli-config` and its credential-free copy `devops-cli-config-sandbox` of `k8s/devops/` SHALL set `loki.url` to `http://loki.logging.svc.cluster.local:3100`, beside `grafana.url`, so each Loki reader in a cluster Job reads the address from one place.

#### Scenario: The render of the devops stack holds the key
- **WHEN** `kubectl kustomize k8s/devops` renders the product base
- **THEN** the `devops-cli.yaml` of ConfigMap `devops-cli-config` and of ConfigMap `devops-cli-config-sandbox` each holds `loki.url` with the value `http://loki.logging.svc.cluster.local:3100`, beside `grafana.url`

#### Scenario: The base passes the manifest check
- **WHEN** `uv run pre-commit run kube-linter --hook-stage manual --all-files` runs on the base that holds the key
- **THEN** the hook exits 0
