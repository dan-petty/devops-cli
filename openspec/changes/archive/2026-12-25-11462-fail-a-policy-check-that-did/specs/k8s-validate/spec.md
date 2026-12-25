# k8s-validate Delta

## MODIFIED Requirements

### Requirement: Unparseable YAML is reported as a finding
`devops k8s validate` SHALL give kubeconform each YAML file of the target that does not parse, and SHALL report each finding that kubeconform returns for it. A file that does not parse, holds `{{` and `}}` and lies below the `templates` directory of a chart (a directory with a `Chart.yaml`) is a Helm template, and the command SHALL NOT give it to kubeconform. The result SHALL be the same when the target is that chart or its `templates` directory.

#### Scenario: Valid manifest beside an unparseable YAML file and a Helm template
- **WHEN** a test runs `devops k8s validate` on a folder with a valid ConfigMap in `ok.yaml`, `broken.yaml` holding `bad: [unclosed`, and a chart with `chart/Chart.yaml` and a Helm template in `chart/templates/deploy.yaml` holding `apiVersion: apps/v1` and `name: {{ .Release.Name }}`, and the kubeconform fake reports `statusError` for `broken.yaml`
- **THEN** the command prints the finding for `broken.yaml`, prints no finding for `chart/templates/deploy.yaml`, and exits 1

#### Scenario: A target with only an unparseable YAML file
- **WHEN** a test runs `devops k8s validate` on a folder that holds only `broken.yaml` with `bad: [unclosed`, and the kubeconform fake reports `statusError` for it
- **THEN** kubeconform starts with `broken.yaml` in its arguments, the command prints the finding, and the command exits 1

#### Scenario: A broken manifest with template brackets outside a templates directory
- **WHEN** a test runs `devops k8s validate` on a folder with a valid ConfigMap in `ok.yaml` and `alerts/alert.yaml` holding `name: {{ x }}` and `broken: [unclosed`, and the kubeconform fake reports `statusError` for `alerts/alert.yaml`
- **THEN** kubeconform starts with `alerts/alert.yaml` in its arguments, the command prints the finding for it, and the command exits 1

#### Scenario: The target is the templates directory of a chart
- **WHEN** a test reads the manifests of `chart/templates`, which holds a Helm template, and `chart` holds a `Chart.yaml`
- **THEN** the set holds no Helm template

#### Scenario: A broken file below a templates directory is no Helm template
- **WHEN** a test reads the manifests of a tree with a broken file below `chart/templates` that holds no `{{`, or a broken file with `{{` below a `templates` directory with no `Chart.yaml` beside it
- **THEN** the set holds the broken file
