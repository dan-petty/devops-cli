# Spec Delta

## ADDED Requirements

### Requirement: Helm Chart.yaml gives no finding
`devops k8s validate` SHALL report no finding for a file named `Chart.yaml` when each manifest document in it holds no `kind`. It SHALL exit 0 when the remaining manifests are valid. When no manifest remains, it SHALL say that the validation is `not_applicable` and SHALL exit 1. A YAML document with `apiVersion` and no `kind` in another file SHALL stay a finding.

#### Scenario: A correct manifest beside a Helm Chart.yaml
- **WHEN** a test runs `devops k8s validate` on a folder with a valid ConfigMap in `ok.yaml` and `chart/Chart.yaml` holding `apiVersion: v2`, `name: web` and `version: 1.0.0`, and the kubeconform fake writes `{"resources": []}` and exits 0
- **THEN** the command exits 0, prints no finding for `chart/Chart.yaml`, and the kubeconform command contains the path of `ok.yaml` and no item that ends with `Chart.yaml`

#### Scenario: A target with only a Helm Chart.yaml
- **WHEN** a test runs `devops k8s validate` on a folder that holds only `chart/Chart.yaml` with `apiVersion: v2`, `name: web` and `version: 1.0.0` and no `kind`
- **THEN** the command says that the validation is `not_applicable` because `No Kubernetes manifest in the target`, says no pass, starts no kubeconform, and exits 1

#### Scenario: A document with apiVersion and no kind in another file
- **WHEN** a test runs `devops k8s validate` on a folder with `ok.yaml` holding a valid ConfigMap and `other.yaml` holding `apiVersion: v1` and no `kind`, and the kubeconform fake reports `statusError` for `other.yaml`
- **THEN** the kubeconform command contains the path of `other.yaml`, the command prints the finding for `other.yaml`, and exits 1
