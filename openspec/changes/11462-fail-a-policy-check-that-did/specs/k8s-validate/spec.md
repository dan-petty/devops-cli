# k8s-validate Delta

## MODIFIED Requirements

### Requirement: Unparseable YAML is reported as a finding
`devops k8s validate` SHALL give kubeconform each YAML file of the target that does not parse, and SHALL report each finding that kubeconform returns for it. A file that does not parse and whose path holds a directory named `templates` is a Helm template, and the command SHALL NOT give it to kubeconform. A file that does not parse and whose path holds no `templates` directory goes to kubeconform, also when its text holds `{{` and `}}`.

#### Scenario: Valid manifest beside an unparseable YAML file and a Helm template
- **WHEN** a test runs `devops k8s validate` on a folder with a valid ConfigMap in `ok.yaml`, `broken.yaml` holding `bad: [unclosed`, and a Helm template in `chart/templates/deploy.yaml` holding `apiVersion: apps/v1` and `name: {{ .Release.Name }}`, and the kubeconform fake reports `statusError` for `broken.yaml`
- **THEN** the command prints the finding for `broken.yaml`, prints no finding for `chart/templates/deploy.yaml`, and exits 1

#### Scenario: A target with only an unparseable YAML file
- **WHEN** a test runs `devops k8s validate` on a folder that holds only `broken.yaml` with `bad: [unclosed`, and the kubeconform fake reports `statusError` for it
- **THEN** kubeconform starts with `broken.yaml` in its arguments, the command prints the finding, and the command exits 1

#### Scenario: A broken manifest with template brackets outside a templates directory
- **WHEN** a test runs `devops k8s validate` on a folder with a valid ConfigMap in `ok.yaml` and `alerts/alert.yaml` holding `name: {{ x }}` and `broken: [unclosed`, and the kubeconform fake reports `statusError` for `alerts/alert.yaml`
- **THEN** kubeconform starts with `alerts/alert.yaml` in its arguments, the command prints the finding for it, and the command exits 1
