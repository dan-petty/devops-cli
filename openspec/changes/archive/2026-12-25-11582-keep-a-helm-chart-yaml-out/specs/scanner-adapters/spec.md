# Spec Delta

## ADDED Requirements

### Requirement: kubeconform leaves out a Helm Chart.yaml without a kind
The kubeconform adapter SHALL leave out a file named `Chart.yaml` when each manifest document in it holds no `kind` key. It SHALL keep a document with `apiVersion` and no `kind` in a file with another name. A `Chart.yaml` that holds a manifest document with a `kind` SHALL stay. If no manifest remains, the scan SHALL be `not_applicable` and kubeconform SHALL NOT start.

#### Scenario: A manifest beside a Helm Chart.yaml
- **WHEN** a test calls `kubernetes_manifests` on a folder with a valid ConfigMap in `ok.yaml` and `chart/Chart.yaml` holding `apiVersion: v2`, `name: web` and `version: 1.0.0`
- **THEN** the returned list contains the path of `ok.yaml` and no path of `chart/Chart.yaml`

#### Scenario: A command built for a manifest and a Helm Chart.yaml
- **WHEN** a test calls `KubeconformScanner().build_command` on that folder
- **THEN** the command list contains the path of `ok.yaml` and no item that ends with `Chart.yaml`

#### Scenario: A target that holds only a Helm Chart.yaml
- **WHEN** a folder holds only `chart/Chart.yaml` with `apiVersion: v2`, `name: web` and `version: 1.0.0` and no `kind`, and a test calls `KubeconformScanner().is_applicable` on it
- **THEN** the call returns `False` with the message `No Kubernetes manifest in the target`

#### Scenario: A document with apiVersion and no kind in another file
- **WHEN** a folder holds `other.yaml` with `apiVersion: v1` and no `kind`, and a test calls `kubernetes_manifests` on it
- **THEN** the returned list contains the path of `other.yaml`

#### Scenario: A Chart.yaml that holds a manifest document with a kind
- **WHEN** a folder holds `Chart.yaml` with `apiVersion: v1`, `kind: ConfigMap` and `metadata.name`, and a test calls `kubernetes_manifests` on it
- **THEN** the returned list contains the path of `Chart.yaml`
