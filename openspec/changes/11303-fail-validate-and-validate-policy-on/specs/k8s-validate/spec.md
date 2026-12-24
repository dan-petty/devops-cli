## ADDED Requirements

### Requirement: Unparseable YAML is reported as a finding
When a target holds a YAML file that does not parse and is not a Helm template, `devops k8s validate` SHALL give that file to kubeconform and SHALL report each finding that kubeconform returns for it. It SHALL keep Helm templates out of the kubeconform arguments.

#### Scenario: Valid manifest beside an unparseable YAML file and a Helm template
- **WHEN** a test runs `devops k8s validate` on a folder with a valid ConfigMap in `ok.yaml`, `broken.yaml` holding `bad: [unclosed`, and a Helm template in `chart/templates/deploy.yaml` holding `{{ .Release.Name }}`, and the kubeconform fake reports `statusError` for `broken.yaml`
- **THEN** the command prints the finding for `broken.yaml`, prints no finding for `chart/templates/deploy.yaml`, and exits 1

#### Scenario: A target with only an unparseable YAML file
- **WHEN** a test runs `devops k8s validate` on a folder that holds only `broken.yaml` with `bad: [unclosed`, and the kubeconform fake reports `statusError` for it
- **THEN** kubeconform starts with `broken.yaml` in its arguments, the command prints the finding, and the command exits 1

### Requirement: A finding exits with code 1 in each output format
`devops k8s validate` SHALL exit with code 1 after it prints at least one finding, in table output and in each serialized output format. It SHALL exit 0 only when kubeconform ran and reported no finding.

#### Scenario: A finding in table output and in each serialized format
- **WHEN** a test runs `devops k8s validate` on a manifest that has a schema finding with `--format table`, with `--json`, and with each of `--format json`, `--format yaml` and `--format yml`
- **THEN** each run prints the finding and exits with code 1
