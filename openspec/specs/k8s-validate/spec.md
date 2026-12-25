# k8s-validate Specification

## Purpose
The `devops k8s validate` command validates Kubernetes manifests against their JSON schemas with the kubeconform on PATH. It never reports a pass when kubeconform did not run.

## Requirements

### Requirement: A validation that did not run is no pass
When kubeconform did not run, the `devops k8s validate` command SHALL exit 1 and say that the validation did not run. It SHALL give the status and the reason of the scan. It SHALL NOT say that the manifests are valid.

#### Scenario: kubeconform is not on the path
- **WHEN** `devops k8s validate <manifest>` runs and no directory of PATH holds kubeconform
- **THEN** the command says that the kubeconform validation is `unavailable` because `Binary 'kubeconform' not found on PATH`, says no pass, and exits 1

#### Scenario: The target holds no manifest
- **WHEN** `devops k8s validate <directory>` runs over a directory that holds no Kubernetes manifest and no YAML file that does not parse, other than a Helm template
- **THEN** the command says that the kubeconform validation is `not_applicable` because `No Kubernetes manifest in the target`, says no pass, and exits 1

### Requirement: A clean validation passes
The `devops k8s validate` command SHALL say that the manifests are valid only when kubeconform ran and reported no invalid resource, and SHALL then exit 0.

#### Scenario: kubeconform finds nothing
- **WHEN** `devops k8s validate <manifest>` runs, and kubeconform writes `{"resources": []}` and exits 0
- **THEN** the command says that the manifests are valid and exits 0

### Requirement: Unparseable YAML is reported as a finding
`devops k8s validate` SHALL give kubeconform each YAML file of the target that does not parse, and SHALL report each finding that kubeconform returns for it. A file that does not parse and that holds `{{` and `}}` is a Helm template, and the command SHALL NOT give it to kubeconform.

#### Scenario: Valid manifest beside an unparseable YAML file and a Helm template
- **WHEN** a test runs `devops k8s validate` on a folder with a valid ConfigMap in `ok.yaml`, `broken.yaml` holding `bad: [unclosed`, and a Helm template in `chart/templates/deploy.yaml` holding `apiVersion: apps/v1` and `name: {{ .Release.Name }}`, and the kubeconform fake reports `statusError` for `broken.yaml`
- **THEN** the command prints the finding for `broken.yaml`, prints no finding for `chart/templates/deploy.yaml`, and exits 1

#### Scenario: A target with only an unparseable YAML file
- **WHEN** a test runs `devops k8s validate` on a folder that holds only `broken.yaml` with `bad: [unclosed`, and the kubeconform fake reports `statusError` for it
- **THEN** kubeconform starts with `broken.yaml` in its arguments, the command prints the finding, and the command exits 1

### Requirement: A finding exits with code 1 in each output format
`devops k8s validate` SHALL exit with code 1 after it prints at least one finding, in table output and in each serialized output format. It SHALL exit 0 only when kubeconform ran and reported no finding.

#### Scenario: A finding in table output and in each serialized format
- **WHEN** a test runs `devops k8s validate` on a manifest that has a schema finding with `--format table`, with `--json`, and with each of `--format json`, `--format yaml` and `--format yml`
- **THEN** each run prints the finding and exits with code 1
